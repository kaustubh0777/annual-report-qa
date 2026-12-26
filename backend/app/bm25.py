"""Keyword (sparse) vectors using the BM25 formula, in plain Python.

A document vector holds how strongly each word appears. A query vector holds how rare each
word is. Their dot product is the BM25 score, so Postgres can rank with a single operator.
"""

import math
import re
from collections import Counter
from collections.abc import Iterable, Mapping

SPARSE_DIMENSIONS = 1_000_000
K1 = 1.2
B = 0.75

_TOKEN = re.compile(r"\d+(?:[.,]\d+)*|[a-z]+(?:'[a-z]+)?")
STOPWORDS = frozenset(
    "a an and are as at be been but by can did do does for from had has have how i if in into is "
    "it its me my of on or our s such than that the their them then there these they this those to "
    "was we were what when where which who whom why will with would you your".split()
)


def _stem(word: str) -> str:
    """Fold simple plurals: 'revenues' and 'revenue' should match."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def tokenize(text: str) -> list[str]:
    tokens = []
    for raw in _TOKEN.findall(text.lower().replace("’", "'")):
        if raw[0].isdigit():
            tokens.append(raw.replace(",", ""))
            continue
        word = raw.removesuffix("'s").replace("'", "")
        if word not in STOPWORDS:
            tokens.append(_stem(word))
    return tokens


def build_index(
    documents: list[str],
) -> tuple[list[dict[int, float]], dict[str, tuple[int, float]]]:
    """Return one sparse vector per document, plus {term: (position, idf)}."""
    counts = [Counter(tokenize(d)) for d in documents]
    lengths = [sum(c.values()) for c in counts]
    average = (sum(lengths) / len(lengths) if lengths else 0) or 1
    frequency = Counter(term for c in counts for term in c)
    total = len(documents)
    terms = {
        term: (position, math.log(1 + (total - n + 0.5) / (n + 0.5)))
        for position, (term, n) in enumerate(sorted(frequency.items()), start=1)
    }
    vectors = [
        {
            terms[t][0]: n * (K1 + 1) / (n + K1 * (1 - B + B * length / average))
            for t, n in count.items()
        }
        for count, length in zip(counts, lengths, strict=True)
    ]
    return vectors, terms


def query_vector(question: str, terms: Mapping[str, tuple[int, float]]) -> dict[int, float]:
    return dict(terms[t] for t in set(tokenize(question)) if t in terms)


def to_sql(vector: Mapping[int, float]) -> str:
    """pgvector's text form: {position:value,...}/dimensions."""
    items: Iterable[str] = (f"{i}:{v:.6g}" for i, v in sorted(vector.items()))
    return "{" + ",".join(items) + "}/" + str(SPARSE_DIMENSIONS)
