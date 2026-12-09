CREATE TABLE IF NOT EXISTS custom_theme_cache (
    keyword TEXT NOT NULL,
    base_date DATE NOT NULL,
    corpus_hash TEXT NOT NULL,
    results JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (keyword, base_date)
);
