import math

from app.bm25 import build_index, query_vector, to_sql, tokenize


def score(question: str, documents: list[str]) -> list[float]:
    vectors, terms = build_index(documents)
    query = query_vector(question, terms)
    return [sum(v.get(i, 0) * w for i, w in query.items()) for v in vectors]


def test_tokens_fold_plurals_numbers_and_possessives() -> None:
    assert tokenize("Apple’s Revenues were $478,834 and 4.5%") == [
        "apple",
        "revenue",
        "478834",
        "4.5",
    ]


def test_score_matches_the_bm25_formula() -> None:
    documents = ["cash cash debt", "debt"]
    idf = math.log(1 + (2 - 1 + 0.5) / (1 + 0.5))
    expected = idf * 2 * 2.2 / (2 + 1.2 * (1 - 0.75 + 0.75 * 3 / 2))
    assert math.isclose(score("cash", documents)[0], expected)


def test_rare_word_beats_common_word() -> None:
    documents = ["company sales", "company profit", "company goodwill"]
    scores = score("company goodwill", documents)
    assert scores.index(max(scores)) == 2


def test_unknown_words_give_an_empty_vector() -> None:
    _, terms = build_index(["net sales"])
    assert query_vector("zebra", terms) == {}


def test_sql_text_is_sorted() -> None:
    assert to_sql({5: 0.25, 2: 1.0}) == "{2:1,5:0.25}/1000000"
