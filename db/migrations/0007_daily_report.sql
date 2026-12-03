-- 0007_daily_report.sql
-- 매일 실행 결과 요약 (포트폴리오 추천 사유 등). 화면(API)에서 읽음
CREATE TABLE IF NOT EXISTS daily_report (
    run_date        DATE PRIMARY KEY,
    model_version   VARCHAR(50),
    summary         TEXT,
    warnings        JSONB,
    report          JSONB,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
