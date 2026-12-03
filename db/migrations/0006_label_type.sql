-- 0006_label_type.sql
-- 급락 기준을 두 가지로 만들어 비교하려고 label_type 추가
--   abs : 기준일 종가 대비 5거래일 안에 종가 -10% 이하 (기존 기준)
--   mkt : 같은 기간 KOSPI보다 10%p 이상 더 떨어짐 (시장 전체 하락은 빼고 종목 고유 급락만)
-- 기존 행은 전부 abs. 여러 번 실행해도 안전.

ALTER TABLE label_crash ADD COLUMN IF NOT EXISTS label_type VARCHAR(10) NOT NULL DEFAULT 'abs';
ALTER TABLE label_crash DROP CONSTRAINT IF EXISTS label_crash_code_base_date_horizon_days_key;
CREATE UNIQUE INDEX IF NOT EXISTS uq_label_crash_type ON label_crash (code, base_date, horizon_days, label_type);
