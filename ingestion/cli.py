"""Command line: python -m ingestion.cli inspect [--page REPORT:PAGE]"""

import argparse
import sys
from collections import Counter

import httpx

from ingestion.chunk import Chunk, chunk_report
from ingestion.extract import drop_unreadable, extract, label_offsets
from ingestion.manifest import Report, ReportFileError, ensure_pdf, load_manifest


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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    inspect_parser = commands.add_parser("inspect", help="extract and chunk without uploading")
    inspect_parser.add_argument("--page", help="print the chunks of one page, e.g. apple-2026:35")
    args = parser.parse_args()
    try:
        inspect(load_manifest(), args.page)
    except ReportFileError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
