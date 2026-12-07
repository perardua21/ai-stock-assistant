-- 0009_stock_theme.sql
-- 종목별 테마 태그. 포트폴리오 상담에서 "반도체, 배터리 위주로" 같은 요청을 종목으로 바꿀 때 씀
-- source: krx (KRX 테마·업종 지수 구성종목) / openai (지수에 없는 종목을 이름 보고 분류) / manual (사람이 고친 것)
CREATE TABLE IF NOT EXISTS stock_theme (
    code            VARCHAR(10) NOT NULL REFERENCES stock_master(code),
    theme           VARCHAR(30) NOT NULL,
    source          VARCHAR(10) NOT NULL CHECK (source IN ('krx', 'openai', 'manual')),
    index_name      VARCHAR(100),               -- krx일 때 어느 지수에서 왔는지
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (code, theme)
);
CREATE INDEX IF NOT EXISTS idx_stock_theme_theme ON stock_theme (theme);
