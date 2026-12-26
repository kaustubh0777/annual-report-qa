from collections.abc import Iterator
from typing import Any

import psycopg
import pytest
from ingestion.chunk import Chunk, chunk_report
from ingestion.extract import Line, Page
from ingestion.upload import upload

from app.bm25 import query_vector, to_sql
from app.config import Settings
from tests.unit.test_extract import report

pytestmark = pytest.mark.integration
SETTINGS = Settings(_env_file=None)
REPORT = report()


@pytest.fixture
def db(postgres_uri: str) -> Iterator[psycopg.Connection[Any]]:
    with psycopg.connect(postgres_uri, autocommit=True) as connection:
        yield connection
        connection.execute("DROP TABLE IF EXISTS chunks, reports, terms, index_info")


def chunks_for(*texts: str) -> list[Chunk]:
    pages = [Page(i, str(i), [Line([t], False)]) for i, t in enumerate(texts, start=1)]
    return chunk_report(REPORT, pages)


def vectors(count: int) -> list[list[float]]:
    return [[1.0 if i == j else 0.0 for j in range(768)] for i in range(count)]


def test_running_twice_changes_nothing(db: psycopg.Connection[Any]) -> None:
    chunks = chunks_for("Net sales rose.", "Goodwill fell.")
    first = upload(db, SETTINGS, [REPORT], chunks, vectors(2))
    second = upload(db, SETTINGS, [REPORT], chunks, vectors(2))
    assert (first["added"], second["added"], second["removed"]) == (2, 0, 0)
    assert db.execute("SELECT count(*) FROM chunks").fetchone() == (2,)


def test_removed_content_disappears(db: psycopg.Connection[Any]) -> None:
    upload(db, SETTINGS, [REPORT], chunks_for("Old page.", "Kept page."), vectors(2))
    result = upload(db, SETTINGS, [REPORT], chunks_for("New page."), vectors(1))
    assert (result["added"], result["removed"]) == (1, 2)
    assert db.execute("SELECT body FROM chunks").fetchall() == [("New page.",)]


def test_failed_upload_keeps_the_old_index(db: psycopg.Connection[Any]) -> None:
    upload(db, SETTINGS, [REPORT], chunks_for("Good data."), vectors(1))
    with pytest.raises(psycopg.Error):
        upload(db, SETTINGS, [REPORT], chunks_for("Bad data."), [[1.0, 2.0]])
    assert db.execute("SELECT body FROM chunks").fetchall() == [("Good data.",)]


def test_postgres_ranks_with_bm25(db: psycopg.Connection[Any]) -> None:
    chunks = chunks_for("Net sales rose.", "Goodwill fell.")
    upload(db, SETTINGS, [REPORT], chunks, vectors(2))
    terms = {t: (i, w) for t, i, w in db.execute("SELECT term, id, idf FROM terms").fetchall()}
    query = to_sql(query_vector("goodwill", terms))
    row = db.execute(
        "SELECT body FROM chunks ORDER BY sparse <#> %s::sparsevec LIMIT 1", (query,)
    ).fetchone()
    assert row == ("Goodwill fell.",)
