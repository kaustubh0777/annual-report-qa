"""Find candidate passages by meaning, by keyword, or by both merged with RRF."""

from dataclasses import dataclass
from typing import Literal

from app.bm25 import query_vector, to_sql, tokenize
from app.db import Connection

Mode = Literal["dense", "sparse", "hybrid"]
RRF_K = 60  # softens the gap between top ranks, so one list cannot dominate
CANDIDATES = 20


@dataclass(frozen=True)
class Passage:
    id: str
    report_id: str
    company: str
    title: str
    url: str
    page: int
    page_label: str | None
    section: str
    kind: str
    body: str
    score: float
    dense_rank: int | None
    sparse_rank: int | None
    similarity: float | None


# Each list is ranked on its own, then a passage earns 1 / (60 + rank) from each list it is in.
# Ranks are used instead of raw scores because the two scores have unrelated scales.
_SQL = """
WITH dense AS (
    SELECT id, row_number() OVER (ORDER BY distance, id) AS rank, 1 - distance AS similarity
    FROM (
        SELECT id, embedding <=> %(dense)s::vector AS distance
        FROM chunks
        WHERE %(dense)s::text IS NOT NULL
          AND (%(reports)s::text[] IS NULL OR report_id = ANY(%(reports)s))
        ORDER BY distance, id LIMIT %(candidates)s
    ) nearest
), sparse AS (
    SELECT id, row_number() OVER (ORDER BY distance, id) AS rank
    FROM (
        SELECT id, sparse <#> %(sparse)s::sparsevec AS distance
        FROM chunks
        WHERE %(sparse)s::text IS NOT NULL
          AND (%(reports)s::text[] IS NULL OR report_id = ANY(%(reports)s))
        ORDER BY distance, id LIMIT %(candidates)s
    ) matching
    WHERE distance < 0  -- pgvector negates the score, so 0 means no shared words
), fused AS (
    SELECT id, dense.rank AS dense_rank, sparse.rank AS sparse_rank, dense.similarity,
           coalesce(1.0 / (%(k)s + dense.rank), 0) + coalesce(1.0 / (%(k)s + sparse.rank), 0)
               AS score
    FROM dense FULL JOIN sparse USING (id)
)
SELECT c.id::text AS id, c.report_id, r.company, r.title, r.url, c.page, c.page_label, c.section,
       c.kind, c.body, f.score::float8 AS score, f.dense_rank::int AS dense_rank,
       f.sparse_rank::int AS sparse_rank, f.similarity::float8 AS similarity
FROM fused f JOIN chunks c USING (id) JOIN reports r ON r.id = c.report_id
ORDER BY f.score DESC, c.id
LIMIT %(limit)s
"""


async def search(
    db: Connection,
    question: str,
    embedding: list[float] | None,
    *,
    mode: Mode = "hybrid",
    reports: list[str] | None = None,
    limit: int = CANDIDATES,
) -> list[Passage]:
    """Return passages, best first. Without an embedding, only keywords are used."""
    dense = sparse = None
    if mode != "sparse" and embedding is not None:
        dense = "[" + ",".join(f"{x:.7g}" for x in embedding) + "]"
    if mode != "dense":
        cursor = await db.execute(
            "SELECT term, id, idf FROM terms WHERE term = ANY(%s)", (tokenize(question),)
        )
        terms = {row["term"]: (row["id"], row["idf"]) for row in await cursor.fetchall()}
        if weights := query_vector(question, terms):
            sparse = to_sql(weights)
    cursor = await db.execute(
        _SQL,
        {
            "dense": dense,
            "sparse": sparse,
            "reports": reports,
            "candidates": CANDIDATES,
            "k": RRF_K,
            "limit": limit,
        },
    )
    return [Passage(**row) for row in await cursor.fetchall()]
