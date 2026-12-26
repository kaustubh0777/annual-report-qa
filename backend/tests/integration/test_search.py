from collections.abc import AsyncIterator, Iterator

import psycopg
import pytest
from ingestion.chunk import Chunk
from ingestion.upload import upload
from pydantic import SecretStr

from app.config import Settings
from app.db import Connection, connect
from app.search import search
from tests.unit.test_extract import report

pytestmark = pytest.mark.integration


def axis(*weights: float) -> list[float]:
    return [*weights, *[0.0] * (768 - len(weights))]


@pytest.fixture(scope="module")
def settings(postgres_uri: str) -> Iterator[Settings]:
    values = Settings(_env_file=None, database_url=SecretStr(postgres_uri))
    acme, beta = report(), report(id="beta-2025", company="Beta", ticker="BETA")
    rows = [
        (acme.id, "Net sales were strong.", axis(1.0)),
        (acme.id, "Goodwill was impaired.", axis(0.9, 0.4)),
        (acme.id, "Employees work worldwide.", axis(0, 1.0)),
        (beta.id, "Goodwill stayed flat.", axis(0, 0, 1.0)),
    ]
    chunks = [
        Chunk(f"00000000-0000-0000-0000-00000000000{i}", rid, i, None, "Item 1", "text", text)
        for i, (rid, text, _) in enumerate(rows, start=1)
    ]
    with psycopg.connect(postgres_uri) as db:
        upload(db, values, [acme, beta], chunks, [v for _, _, v in rows])
    yield values
    with psycopg.connect(postgres_uri) as db:
        db.execute("DROP TABLE chunks, reports, terms, index_info")


@pytest.fixture
async def db(settings: Settings) -> AsyncIterator[Connection]:
    async with connect(settings) as connection:
        yield connection


async def test_dense_only_uses_meaning(db: Connection) -> None:
    found = await search(db, "goodwill", axis(1.0), mode="dense")
    assert [p.page for p in found][:2] == [1, 2]
    assert found[0].similarity == pytest.approx(1.0)
    assert all(p.sparse_rank is None for p in found)


async def test_hybrid_rewards_agreement(db: Connection) -> None:
    found = await search(db, "goodwill", axis(1.0))
    assert found[0].page == 2  # second by meaning, but also a keyword match
    assert found[0].dense_rank == 2
    assert found[0].sparse_rank is not None
    assert found[0].score == pytest.approx(1 / 62 + 1 / (60 + found[0].sparse_rank))


async def test_company_filter_applies_to_both_lists(db: Connection) -> None:
    found = await search(db, "goodwill", axis(1.0), reports=["beta-2025"])
    assert {p.report_id for p in found} == {"beta-2025"}


async def test_keyword_only_works_without_an_embedding(db: Connection) -> None:
    found = await search(db, "goodwill", None)
    assert {p.page for p in found} == {2, 4}


async def test_no_shared_words_and_no_embedding_finds_nothing(db: Connection) -> None:
    assert await search(db, "zebra", None) == []
