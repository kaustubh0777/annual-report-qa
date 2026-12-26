CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS reports (
    id          text PRIMARY KEY,
    company     text NOT NULL,
    ticker      text NOT NULL,
    title       text NOT NULL,
    fiscal_year int  NOT NULL,
    period_end  date NOT NULL,
    url         text NOT NULL,
    sha256      text NOT NULL
);

-- No approximate vector index on purpose: with a few thousand rows an exact scan is fast
-- and never misses a match.
CREATE TABLE IF NOT EXISTS chunks (
    id         uuid PRIMARY KEY,
    report_id  text NOT NULL REFERENCES reports (id) ON DELETE CASCADE,
    page       int  NOT NULL,
    page_label text,
    section    text NOT NULL,
    kind       text NOT NULL CHECK (kind IN ('text', 'table')),
    body       text NOT NULL,
    embedding  vector(768) NOT NULL,
    sparse     sparsevec(1000000) NOT NULL
);
CREATE INDEX IF NOT EXISTS chunks_report_page ON chunks (report_id, page);

-- Vocabulary for BM25: each term's position in the sparse vector and its rarity weight.
CREATE TABLE IF NOT EXISTS terms (
    term text PRIMARY KEY,
    id   int  NOT NULL UNIQUE CHECK (id BETWEEN 1 AND 1000000),
    idf  real NOT NULL
);

-- What the stored vectors were built with, so a query can refuse a mismatched index.
CREATE TABLE IF NOT EXISTS index_info (
    key   text PRIMARY KEY,
    value text NOT NULL
);

-- Questions used per day. The visitor column is '' for the total, otherwise a salted hash.
CREATE TABLE IF NOT EXISTS daily_usage (
    day     date NOT NULL,
    visitor text NOT NULL,
    used    int  NOT NULL,
    PRIMARY KEY (day, visitor)
);

-- One row per question. The question text and the visitor are deliberately not stored.
CREATE TABLE IF NOT EXISTS request_logs (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at    timestamptz NOT NULL DEFAULT now(),
    outcome       text NOT NULL,
    model         text,
    input_tokens  int NOT NULL,
    output_tokens int NOT NULL,
    total_ms      int NOT NULL,
    timings_ms    jsonb NOT NULL,
    reranked      boolean NOT NULL,
    keyword_only  boolean NOT NULL,
    citations     int NOT NULL,
    removed       int NOT NULL
);
CREATE INDEX IF NOT EXISTS request_logs_created ON request_logs (created_at);
