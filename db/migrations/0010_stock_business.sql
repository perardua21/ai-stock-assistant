CREATE TABLE IF NOT EXISTS stock_business (
    code VARCHAR(10) PRIMARY KEY
        REFERENCES stock_master(code),
    corp_code VARCHAR(8) NOT NULL,
    rcept_no VARCHAR(20) NOT NULL,
    report_name TEXT NOT NULL,
    submitted_at DATE NOT NULL,
    business_text TEXT NOT NULL,
    content_hash VARCHAR(64) NOT NULL,
    source_url TEXT NOT NULL,
    classified_hash VARCHAR(64),
    collected_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    classified_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS stock_theme_history (
    id BIGSERIAL PRIMARY KEY,
    code VARCHAR(10) NOT NULL
        REFERENCES stock_master(code),
    rcept_no VARCHAR(20) NOT NULL,
    old_themes JSONB NOT NULL,
    new_themes JSONB NOT NULL,
    reason TEXT,
    source_url TEXT NOT NULL,
    changed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_theme_history_code
    ON stock_theme_history(code, changed_at);

CREATE INDEX IF NOT EXISTS idx_stock_business_hash
    ON stock_business(content_hash);
