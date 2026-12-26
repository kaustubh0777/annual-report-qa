"""The list of reports, and safe downloading of their PDFs."""

import hashlib
import json
from pathlib import Path

import httpx
from pydantic import BaseModel, HttpUrl

ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = ROOT / "data" / "manifest.json"
PDF_DIR = ROOT / "data" / "pdfs"


class Report(BaseModel):
    id: str
    company: str
    ticker: str
    title: str
    fiscal_year: int
    period_end: str
    url: HttpUrl
    sha256: str
    last_page: int  # later pages are legal exhibits, which are not indexed
    unreadable_pages: list[int] = []  # known pages whose font has no text mapping; skipped

    @property
    def path(self) -> Path:
        return PDF_DIR / f"{self.id}.pdf"


class ReportFileError(RuntimeError):
    """The PDF is missing or is not the exact file recorded in the manifest."""


def load_manifest(path: Path = MANIFEST_PATH) -> list[Report]:
    reports = [Report.model_validate(item) for item in json.loads(path.read_text())]
    if len({r.id for r in reports}) != len(reports):
        raise ValueError("Report ids must be unique")
    return reports


def file_sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def ensure_pdf(report: Report, client: httpx.Client) -> Path:
    """Return the verified local PDF, downloading it only when needed."""
    path = report.path
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        help_text = f"Open {report.url} in a browser and save the PDF as {path}"
        partial = path.with_suffix(".part")
        try:
            with client.stream("GET", str(report.url)) as response:
                response.raise_for_status()
                with partial.open("wb") as handle:
                    for block in response.iter_bytes():
                        handle.write(block)
            partial.replace(path)
        except httpx.HTTPError as error:
            partial.unlink(missing_ok=True)
            raise ReportFileError(
                f"Could not download {report.id}: {error}. {help_text}"
            ) from error
    # A changed file could shift page numbers and silently break every citation.
    if (actual := file_sha256(path)) != report.sha256:
        raise ReportFileError(
            f"{path} does not match the manifest (sha256 {actual}). "
            "Check the file, then delete it or update data/manifest.json."
        )
    return path
