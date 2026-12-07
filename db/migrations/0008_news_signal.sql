-- 0008_news_signal.sql
-- 에이전트가 웹 검색으로 찾은 종목 뉴스와 기사별 급락 위험 등급(상/중/하)
CREATE TABLE IF NOT EXISTS news_signal (
    id              BIGSERIAL PRIMARY KEY,
    code            VARCHAR(10) NOT NULL REFERENCES stock_master(code),
    run_date        DATE NOT NULL,              -- 어느 날 예측할 때 찾은 뉴스인지
    url             TEXT NOT NULL,
    title           TEXT NOT NULL,
    source          VARCHAR(100),
    published       DATE,
    summary         TEXT,
    risk_level      VARCHAR(2) NOT NULL CHECK (risk_level IN ('상', '중', '하')),
    reason          TEXT,
    cited           BOOLEAN NOT NULL DEFAULT FALSE,   -- 검색 출처 링크에 실제로 있던 기사인지
    provider        VARCHAR(20) NOT NULL DEFAULT 'openai',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (code, run_date, url)
);
CREATE INDEX IF NOT EXISTS idx_news_signal_date ON news_signal (run_date);
