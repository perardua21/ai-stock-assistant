-- 0005_label_quality_flags.sql
-- 가격이 하루에 40% 넘게 튀는 등 라벨을 믿기 어려운 구간을 따로 표시해 두는 테이블.
-- 원본 가격과 라벨은 건드리지 않고, 학습/평가할 때 여기 있는 (code, base_date)를 뺀다.
-- review_status: pending(검토 전, 기본은 제외) / keep(확인해 보니 정상, 사용) / exclude(제외)

CREATE TABLE IF NOT EXISTS label_quality_flags (
    code            VARCHAR(20) NOT NULL,
    base_date       DATE NOT NULL,
    event_date      DATE NOT NULL,
    reason          TEXT NOT NULL,
    review_status   VARCHAR(30) NOT NULL DEFAULT 'pending',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (code, base_date, event_date)
);
