"""Command line: `ingest` rebuilds the search index, `inspect` only shows the passages."""

import argparse
import asyncio
import sys
from collections import Counter

import httpx
import psycopg

from app.config import get_settings
from app.embeddings import document_text
from app.retry import ProviderError, QuotaError
from ingestion.chunk import Chunk, chunk_report
from ingestion.embed import EmbeddingCache, embed_all
from ingestion.extract import drop_unreadable, extract, label_offsets
from ingestion.manifest import Report, ReportFileError, ensure_pdf, load_manifest
from ingestion.upload import context, upload


def http_client() -> httpx.Client:
    return httpx.Client(
        follow_redirects=True,
        timeout=httpx.Timeout(60, connect=10),
        headers={"User-Agent": "Mozilla/5.0 (compatible; annual-report-qa)"},
    )


def inspect(reports: list[Report], page: str | None) -> None:
    with http_client() as client:
        for report in reports:
            pages = drop_unreadable(report, extract(report, ensure_pdf(report, client)))
            chunks: list[Chunk] = chunk_report(report, pages)
            if page:
                wanted_id, _, number = page.partition(":")
                for chunk in chunks:
                    if chunk.report_id == wanted_id and chunk.page == int(number):
                        print(f"--- {chunk.kind} | {chunk.section} | printed {chunk.page_label}")
                        print(chunk.text)
                continue
            kinds = Counter(c.kind for c in chunks)
            empty = sorted({p.number for p in pages} - {c.page for c in chunks})
            print(
                f"{report.id}: {len(pages)} pages, {len(chunks)} chunks {dict(kinds)}, "
                f"{sum(len(c.text) for c in chunks)} characters, "
                f"longest {max(len(c.text) for c in chunks)}, "
                f"sections {len({c.section for c in chunks})}, pages without chunks {empty}, "
                f"page offsets {dict(label_offsets(pages))}"
            )


def ingest(reports: list[Report]) -> None:
    settings = get_settings()
    if (
        not settings.gemini_api_key.get_secret_value()
        or not settings.database_url.get_secret_value()
    ):
        raise ReportFileError("Set GEMINI_API_KEY and DATABASE_URL in .env first")
    chunks: list[Chunk] = []
    with http_client() as client:
        for report in reports:
            pages = drop_unreadable(report, extract(report, ensure_pdf(report, client)))
            chunks.extend(chunk_report(report, pages))
    print(f"{len(chunks)} chunks from {len(reports)} reports")
    by_id = {r.id: r for r in reports}
    texts = [document_text(context(by_id[c.report_id], c), c.text) for c in chunks]

    async def run() -> list[list[float]]:
        cache = EmbeddingCache()
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                return await embed_all(
                    client,
                    settings,
                    cache,
                    texts,
                    lambda done, total: print(f"embedded {done}/{total}", flush=True),
                )
        finally:
            cache.close()

    vectors = asyncio.run(run())
    with psycopg.connect(settings.database_url.get_secret_value(), connect_timeout=20) as db:
        print("uploaded", upload(db, settings, reports, chunks, vectors))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    inspect_parser = commands.add_parser("inspect", help="extract and chunk without uploading")
    inspect_parser.add_argument("--page", help="print the chunks of one page, e.g. apple-2026:35")
    ingest_parser = commands.add_parser(
        "ingest", help="download, extract, embed and upload; safe to re-run"
    )
    ingest_parser.add_argument(
        "--only", nargs="+", metavar="REPORT", help="index just these reports, removing the others"
    )
    args = parser.parse_args()
    try:
        if args.command == "ingest":
            reports = load_manifest()
            if args.only:
                if unknown := set(args.only) - {r.id for r in reports}:
                    parser.error(f"unknown reports: {', '.join(sorted(unknown))}")
                reports = [r for r in reports if r.id in args.only]
            ingest(reports)
        else:
            inspect(load_manifest(), args.page)
    except QuotaError as error:
        print(f"Daily limit reached: {error}", file=sys.stderr)
        print("Progress is saved. Run it again after midnight Pacific time.", file=sys.stderr)
        return 2
    except ProviderError as error:
        print(f"error: {error}. Progress is saved; run it again.", file=sys.stderr)
        return 1
    except ReportFileError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
