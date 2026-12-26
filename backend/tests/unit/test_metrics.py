import json
from pathlib import Path

import pytest
from evaluation import run
from evaluation.metrics import Score, has_values, is_hit, reciprocal_rank, summarize

TWO = [{"report": "a", "pages": [3, 4]}, {"report": "b", "pages": [9]}]


def test_hit_needs_every_report() -> None:
    assert is_hit(TWO, [("a", 4), ("x", 1), ("b", 9)])
    assert not is_hit(TWO, [("a", 3), ("a", 4)])
    assert not is_hit(TWO, [("b", 3), ("a", 9)])


def test_reciprocal_rank() -> None:
    assert reciprocal_rank(TWO, [("x", 1), ("b", 9)]) == 0.5
    assert reciprocal_rank(TWO, [("x", 1)]) == 0


def test_values_accept_any_spelling_but_need_every_group() -> None:
    groups = [["478,834", "478.8"], ["iPhone"]]
    assert has_values(groups, "The iphone helped sales reach $478.8 billion.")
    assert not has_values(groups, "Sales reached $478.8 billion.")


def test_summary_separates_the_two_kinds_of_question() -> None:
    scores = [
        Score(True, 1.0, True, 2, 2, True),
        Score(False, 0.0, False, 0, 0, False),
        Score(None, None, None, 0, 1, False),
        Score(None, None, None, 0, 0, True),
    ]
    result = summarize(scores, [True, True, False, False])
    assert result["hit_rate_at_5"] == 0.5
    assert result["mrr_at_5"] == 0.5
    assert result["answer_correctness"] == 0.5
    assert result["citation_accuracy"] == pytest.approx(2 / 3)
    assert result["refusal_accuracy"] == 0.5
    assert result["wrongly_refused"] == 1


def test_unverified_questions_are_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "questions.json").write_text(json.dumps([{"id": 1, "verified": False}]))
    monkeypatch.setattr(run, "HERE", tmp_path)
    with pytest.raises(SystemExit, match="not been verified"):
        run.load_questions()


def test_question_file_has_the_promised_shape() -> None:
    items = json.loads((Path(run.__file__).parent / "questions.json").read_text())
    assert len(items) == 40
    assert sum(not i["evidence"] for i in items) == 8
