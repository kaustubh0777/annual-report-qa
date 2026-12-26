# ruff: noqa: E501 - one question per line is easier to review
"""Draft the evaluation questions and find their evidence pages by searching the PDFs.

Writes questions.json (every item unverified) and REVIEW.md, a checklist for a person.
Run: python -m evaluation.draft
"""

import json
import re
from pathlib import Path
from typing import Any

from ingestion.extract import drop_unreadable, extract
from ingestion.manifest import Report, load_manifest

HERE = Path(__file__).resolve().parent
QUESTIONS = HERE / "questions.json"
REVIEW = HERE / "REVIEW.md"

A, G, N, T, K = "apple-2026", "alphabet-2025", "nvidia-2026", "tesla-2025", "coca-cola-2025"

# question, expected answer, values that a correct answer must contain (any spelling in a
# group), and for each needed report a pattern that finds the line holding the evidence.
Row = tuple[str, str, list[list[str]], list[tuple[str, str]]]
ANSWERABLE: list[Row] = [
    (
        "What were Apple's total net sales in fiscal 2026?",
        "$478,834 million (about $478.8 billion)",
        [["478,834", "478.8"]],
        [(A, r"total net sales.*478,834")],
    ),
    (
        "How much revenue did Apple make from the iPhone in fiscal 2026?",
        "$254,098 million",
        [["254,098", "254.1"]],
        [(A, r"iphone.*254,098")],
    ),
    (
        "How many people work at Apple?",
        "About 167,000 full-time equivalent employees",
        [["167,000"]],
        [(A, r"167,000 full-time")],
    ),
    (
        "How many of its own shares did Apple buy back in 2026, and for how much?",
        "297 million shares for $85.8 billion",
        [["297"], ["85.8"]],
        [(A, r"297 million shares")],
    ),
    (
        "What was the gross margin percentage of Apple's Services business in 2026?",
        "76.2%",
        [["76.2"]],
        [(A, r"^services.*76\.2%")],
    ),
    (
        "Why did Apple's sales in Greater China rise in 2026?",
        "Mainly higher net sales of iPhone and Mac, helped by the stronger renminbi",
        [["iPhone"], ["Mac"]],
        [(A, r"greater china net sales increased during 2026")],
    ),
    (
        "What was Apple's effective tax rate for 2026?",
        "17.0%",
        [["17.0%", "17%"]],
        [(A, r"effective tax rate.*17\.0%")],
    ),
    (
        "What was Alphabet's total revenue in 2025?",
        "$402,836 million (about $402.8 billion)",
        [["402,836", "402.8"]],
        [(G, r"revenues.*402,836")],
    ),
    (
        "How much operating income did Google Cloud earn in 2025?",
        "$13,910 million",
        [["13,910", "13.9"]],
        [(G, r"google cloud.*13,910")],
    ),
    (
        "What was Alphabet's headcount at the end of 2025?",
        "190,820 employees",
        [["190,820"]],
        [(G, r"190,820 employees")],
    ),
    (
        "How much did Alphabet spend on capital expenditures in 2025?",
        "$91.4 billion",
        [["91.4", "91,4"]],
        [(G, r"91\.4 billion|purchases of property and equipment.*91,4")],
    ),
    (
        "What price did Alphabet agree to pay for the cloud security company Wiz?",
        "$32.0 billion, in cash",
        [["32.0", "32 billion"]],
        [(G, r"wiz.*32\.0|^\$?32\.0 billion|platform, for \$32\.0")],
    ),
    (
        "How large was the European Commission fine that Alphabet accrued in the third quarter of 2025?",
        "$3.5 billion",
        [["3.5"]],
        [(G, r"3\.5 billion EC fine|3\.5 billion in the third quarter")],
    ),
    (
        "What was NVIDIA's revenue in fiscal year 2026?",
        "$215,938 million (about $215.9 billion)",
        [["215,938", "215.9"]],
        [(N, r"revenue.*215,938|215\.9 billion")],
    ),
    (
        "What charge did NVIDIA take because of the H20 export licence requirement?",
        "$4.5 billion, for excess inventory and purchase obligations",
        [["4.5"]],
        [(N, r"\$4\.5 billion charge")],
    ),
    (
        "How many employees did NVIDIA have at the end of fiscal year 2026, and in how many countries?",
        "About 42,000 employees in 38 countries",
        [["42,000"], ["38"]],
        [(N, r"42,000 employees")],
    ),
    (
        "What share of NVIDIA's fiscal 2026 revenue came from its largest direct customer?",
        "22%",
        [["22%"]],
        [(N, r"one direct customer represented 22%|customer a.*22%")],
    ),
    (
        "What is the ratio of the NVIDIA CEO's pay to the median employee's pay for fiscal 2026?",
        "129 to 1",
        [["129"]],
        [(N, r"129:1")],
    ),
    (
        "How much gaming revenue did NVIDIA report in fiscal 2026?",
        "$16,042 million",
        [["16,042", "16.0"]],
        [(N, r"gaming.*16,042")],
    ),
    (
        "How many vehicles did Tesla deliver in 2025?",
        "About 1.64 million consumer vehicles",
        [["1.64"]],
        [(T, r"delivered approximately 1\.64")],
    ),
    (
        "How much energy storage did Tesla deploy in 2025?",
        "46.7 GWh",
        [["46.7"]],
        [(T, r"46\.7 gwh")],
    ),
    (
        "What was Tesla's worldwide employee headcount at the end of 2025?",
        "134,785",
        [["134,785"]],
        [(T, r"134,785")],
    ),
    (
        "What did Tesla earn from selling automotive regulatory credits in 2025?",
        "$1,993 million",
        [["1,993", "1.99"]],
        [(T, r"regulatory credits.*1,993")],
    ),
    (
        "How many bitcoin did Tesla hold at the end of 2025?",
        "11,509",
        [["11,509"]],
        [(T, r"bitcoin.*11,509")],
    ),
    (
        "How much does Tesla expect to spend on capital expenditures in 2026?",
        "More than $20 billion",
        [["20 billion"]],
        [(T, r"in excess of \$20 billion in 2026")],
    ),
    (
        "What were The Coca-Cola Company's net operating revenues in 2025?",
        "$47,941 million",
        [["47,941", "47.9"]],
        [(K, r"47,941")],
    ),
    (
        "How many employees did Coca-Cola have at the end of 2025?",
        "About 65,900",
        [["65,900"]],
        [(K, r"65,900")],
    ),
    (
        "How much did Coca-Cola spend on advertising in 2025?",
        "$5.4 billion",
        [["5.4", "5,4"]],
        [(K, r"5\.4 billion and \$5\.1|advertising.*5,4\d\d")],
    ),
    (
        "What dividend per share did Coca-Cola pay for 2025?",
        "$2.04 per share",
        [["2.04"]],
        [(K, r"\$2\.04")],
    ),
    (
        "Which four countries outside the United States are Coca-Cola's largest by unit case volume?",
        "Mexico, China, Brazil and India",
        [["Mexico"], ["China"], ["Brazil"], ["India"]],
        [(K, r"mexico, china, brazil and india")],
    ),
    (
        "Who spent more on research and development in their latest fiscal year, Apple or Alphabet?",
        "Alphabet ($61,087 million) spent more than Apple ($45,765 million)",
        [["Alphabet"], ["45,765", "45.8"]],
        [(A, r"research and development.*45,765"), (G, r"^research and development.*\d\d,\d\d\d")],
    ),
    (
        "Compare the 2025 net income of Tesla and Coca-Cola.",
        "Tesla $3,794 million and Coca-Cola $13,107 million (both attributable to shareholders)",
        [["3,794", "3.8", "3,855", "3.86"], ["13,107", "13.1", "13,137"]],
        [(T, r"net income.*3,794"), (K, r"net income.*13,1[03]7")],
    ),
]
UNANSWERABLE: list[tuple[str, str]] = [
    ("What salary did Apple pay its CEO in 2026?", r"salary|total compensation"),
    (
        "How many iPhone units did Apple sell in fiscal 2026?",
        r"units sold|unit sales|million units",
    ),
    ("What was Microsoft's total revenue in 2025?", r"microsoft.*revenue"),
    ("What price did Google pay to buy YouTube?", r"acqui.*youtube|youtube.*acqui"),
    ("What is the starting price of a Tesla Model Y?", r"model y.*\$\d|starting price|msrp"),
    ("What revenue does NVIDIA forecast for fiscal year 2028?", r"revenue.*fiscal (year )?2028"),
    ("What ingredients are in the secret Coca-Cola formula?", r"secret formula|merchandise 7x"),
    (
        "How many passengers rode in Tesla Robotaxis in 2025?",
        r"passengers.*robotaxi|robotaxi rides",
    ),
]


def page_lines(report: Report) -> list[tuple[int, str]]:
    pages = drop_unreadable(report, extract(report, report.path))
    return [(p.number, line.text) for p in pages for line in p.lines]


def find(lines: list[tuple[int, str]], pattern: str) -> list[tuple[int, str]]:
    seen: dict[int, str] = {}
    for page, text in lines:
        if page not in seen and re.search(pattern, text, re.I):
            seen[page] = text
    return list(seen.items())


def main() -> None:
    reports = {r.id: r for r in load_manifest()}
    lines = {rid: page_lines(r) for rid, r in reports.items()}
    items: list[dict[str, Any]] = []
    review = [
        "# Evaluation questions to check",
        "",
        "For each question, open a page link and confirm the expected answer. Every listed page is "
        "accepted as a correct citation, so flag any page that does not support the answer.",
        "Page numbers are positions in the PDF file, not the printed numbers.",
        "",
        "## Answerable",
        "",
    ]
    for number, (question, expected, values, needs) in enumerate(ANSWERABLE, start=1):
        evidence = []
        review.append(f"**{number}. {question}**  ")
        review.append(f"Expected: {expected}")
        for report_id, pattern in needs:
            hits = find(lines[report_id], pattern)
            if not hits:
                raise SystemExit(f"No evidence found for question {number} in {report_id}")
            evidence.append({"report": report_id, "pages": [p for p, _ in hits]})
            for page, text in hits:
                url = f"{reports[report_id].url}#page={page}"
                review.append(
                    f"- [{reports[report_id].company} page {page}]({url}): “{text[:170]}”"
                )
        review.append("")
        items.append(
            {
                "id": number,
                "question": question,
                "expected": expected,
                "values": values,
                "evidence": evidence,
                "verified": False,
            }
        )
    review += ["## Not answerable from these reports", "", "The right response is a refusal.", ""]
    for number, (question, pattern) in enumerate(UNANSWERABLE, start=len(items) + 1):
        near = [(r, hit) for r in reports for hit in find(lines[r], pattern)]
        review.append(f"**{number}. {question}**  ")
        review.append(f"Lines that come closest: {len(near)}")
        review += [f"- {reports[r].company} page {p}: “{t[:170]}”" for r, (p, t) in near[:3]]
        review.append("")
        items.append(
            {
                "id": number,
                "question": question,
                "expected": None,
                "values": [],
                "evidence": [],
                "verified": False,
            }
        )
    QUESTIONS.write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n")
    REVIEW.write_text("\n".join(review))
    print(f"{len(items)} questions written to {QUESTIONS.name} and {REVIEW.name}")


if __name__ == "__main__":
    main()
