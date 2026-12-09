CREATE TABLE IF NOT EXISTS stock_theme_attempt (
    code VARCHAR(10) NOT NULL
        REFERENCES stock_master(code),
    content_hash VARCHAR(64) NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    status VARCHAR(30) NOT NULL,
    last_attempt_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (code, content_hash),
    CHECK (attempts >= 0)
);
