from collections.abc import Iterator
from pathlib import Path

import pixeltable_pgserver
import pytest


@pytest.fixture(scope="session")
def postgres_uri(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """A real, temporary Postgres 18 with pgvector: the same versions Neon runs."""
    data: Path = tmp_path_factory.mktemp("pg")
    server = pixeltable_pgserver.get_server(data, cleanup_mode="delete", postgres_version=18)
    yield server.get_uri()
    server.cleanup()
