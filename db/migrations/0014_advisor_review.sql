-- Portfolio consultation review cache.
-- Keep daily research decisions separate.

CREATE TABLE IF NOT EXISTS advisor_review (
    id BIGSERIAL PRIMARY KEY,

    code VARCHAR(10) NOT NULL
        REFERENCES stock_master(code),

    run_date DATE NOT NULL,

    model_version VARCHAR(60) NOT NULL,

    model_probability NUMERIC(6,5) NOT NULL
        CHECK (model_probability BETWEEN 0 AND 1),

    agent_probability NUMERIC(6,5) NOT NULL
        CHECK (agent_probability BETWEEN 0 AND 1),

    judgment VARCHAR(10) NOT NULL
        CHECK (judgment IN ('high', 'medium', 'low')),

    reasons JSONB NOT NULL DEFAULT '[]'::jsonb,

    evidence JSONB NOT NULL DEFAULT '{}'::jsonb,

    news JSONB NOT NULL DEFAULT '[]'::jsonb,

    disclosures JSONB NOT NULL DEFAULT '[]'::jsonb,

    news_risk VARCHAR(2)
        CHECK (news_risk IN ('상', '중', '하')),

    news_status VARCHAR(20) NOT NULL
        CHECK (news_status IN ('found', 'no_results')),

    disclosure_status VARCHAR(20) NOT NULL
        CHECK (disclosure_status IN ('found', 'no_results')),

    prompt_version VARCHAR(40) NOT NULL,

    skill_version VARCHAR(40) NOT NULL,

    llm_model VARCHAR(60) NOT NULL,

    review_policy_version VARCHAR(40) NOT NULL,

    source VARCHAR(20) NOT NULL DEFAULT 'advisor'
        CHECK (source IN ('advisor', 'daily')),

    reviewed_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    UNIQUE (
        code,
        run_date,
        model_version,
        prompt_version,
        skill_version,
        llm_model,
        review_policy_version
    )
);

CREATE INDEX IF NOT EXISTS idx_advisor_review_date
    ON advisor_review (run_date);

CREATE INDEX IF NOT EXISTS idx_advisor_review_code
    ON advisor_review (code, run_date DESC);
