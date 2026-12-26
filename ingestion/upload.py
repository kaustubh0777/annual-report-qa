"""Write the whole search index to Postgres in one transaction."""

from pathlib import Path
from typing import Any

import psycopg

from app.bm25 import build_index, to_sql
from app.config import Settings
from ingestion.chunk import Chunk
from ingestion.manifest import ROOT, Report

SCHEMA: Path = ROOT / "backend" / "sql" / "schema.sql"


def search_text(report: Report, chunk: Chunk) -> str:
    """Text used for matching. The context words let 'Apple' match a page that omits the name."""
    return f"{context(report, chunk)}\n{chunk.text}"


def context(report: Report, chunk: Chunk) -> str:
    return f"{report.company} ({report.ticker}) {report.title}, {chunk.section}"


def upload(
    connection: psycopg.Connection[Any],
    settings: Settings,
    reports: list[Report],
    chunks: list[Chunk],
    embeddings: list[list[float]],
) -> dict[str, int]:
    """Make the database match the input exactly. Readers see the old index until it commits."""
    by_id = {r.id: r for r in reports}
    sparse, terms = build_index([search_text(by_id[c.report_id], c) for c in chunks])
    info = {
        "embedding_model": settings.embedding_model,
        "embedding_dimensions": str(settings.embedding_dimensions),
    }
    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext('annual-report-ingest'))")
        cursor.execute(SCHEMA.read_text().encode())
        cursor.execute("SELECT id::text FROM chunks")
        before = {row[0] for row in cursor.fetchall()}
        cursor.execute("DELETE FROM reports WHERE NOT id = ANY(%s)", (list(by_id),))
        cursor.executemany(
            """INSERT INTO reports VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (id) DO UPDATE SET company = excluded.company,
                 ticker = excluded.ticker, title = excluded.title,
                 fiscal_year = excluded.fiscal_year, period_end = excluded.period_end,
                 url = excluded.url, sha256 = excluded.sha256""",
            [
                (
                    r.id,
                    r.company,
                    r.ticker,
                    r.title,
                    r.fiscal_year,
                    r.period_end,
                    str(r.url),
                    r.sha256,
                )
                for r in reports
            ],
        )
        # Rarity weights depend on the whole collection, so all rows are rewritten together.
        cursor.execute("TRUNCATE chunks, terms, index_info")
        with cursor.copy(
            "COPY chunks (id, report_id, page, page_label, section, kind, body, embedding, sparse)"
            " FROM STDIN"
        ) as copy:
            for chunk, vector, weights in zip(chunks, embeddings, sparse, strict=True):
                copy.write_row(
                    (
                        chunk.id,
                        chunk.report_id,
                        chunk.page,
                        chunk.page_label,
                        chunk.section,
                        chunk.kind,
                        chunk.text,
                        "[" + ",".join(f"{x:.7g}" for x in vector) + "]",
                        to_sql(weights),
                    )
                )
        with cursor.copy("COPY terms (term, id, idf) FROM STDIN") as copy:
            for term, (position, idf) in terms.items():
                copy.write_row((term, position, idf))
        cursor.executemany("INSERT INTO index_info VALUES (%s, %s)", list(info.items()))
    after = {c.id for c in chunks}
    return {
        "chunks": len(after),
        "added": len(after - before),
        "removed": len(before - after),
        "terms": len(terms),
    }
