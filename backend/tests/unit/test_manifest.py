from pathlib import Path

import httpx
import pytest
from ingestion import manifest
from ingestion.manifest import ReportFileError, ensure_pdf, load_manifest

from tests.unit.test_extract import report

HELLO_SHA = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824"


def client(status: int = 200) -> httpx.Client:
    return httpx.Client(
        transport=httpx.MockTransport(lambda _: httpx.Response(status, content=b"hello"))
    )


@pytest.fixture(autouse=True)
def pdf_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(manifest, "PDF_DIR", tmp_path)
    return tmp_path


def test_real_manifest_is_valid() -> None:
    assert load_manifest()


def test_download_is_verified_and_reused() -> None:
    wanted = report(sha256=HELLO_SHA)
    path = ensure_pdf(wanted, client())
    assert path.read_bytes() == b"hello"
    assert ensure_pdf(wanted, client(500)) == path  # already here, so no request is made


def test_changed_file_is_rejected() -> None:
    with pytest.raises(ReportFileError, match="does not match"):
        ensure_pdf(report(), client())


def test_blocked_download_explains_the_manual_step(pdf_dir: Path) -> None:
    with pytest.raises(ReportFileError, match="in a browser"):
        ensure_pdf(report(), client(403))
    assert list(pdf_dir.iterdir()) == []
