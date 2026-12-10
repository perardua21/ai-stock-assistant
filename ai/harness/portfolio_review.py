"""News-aware Full Agent review for portfolio consultation."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import os

import pandas as pd

from ai.common.db import ROOT, read_sql, upsert_rows
from ai.common.data import (
    load_price_panel,
    load_index,
    load_forecast_features,
)
from ai.features.tabular import build_tabular_features
from ai.harness.agent import HarnessAgent
from ai.harness.context import build_context
from ai.harness.memory import recall
from ai.harness.tools import MarketSnapshot, Toolbox
from ai.ingestion.web_news import search_stock_news_strict
from ai.ingestion.opendart_filing import fetch_disclosures


POLICY_VERSION = "advisor-v3"
MAX_REVIEWS = 15
CACHE_TTL_HOURS = 1

CACHE_KEYS = [
    "code",
    "run_date",
    "model_version",
    "prompt_version",
    "skill_version",
    "llm_model",
    "review_policy_version",
]


def load_model_meta() -> dict:
    path = ROOT / "models" / "crash_lgbm.json"
    return json.loads(path.read_text(encoding="utf-8"))


def json_value(value):
    if isinstance(value, str):
        return json.loads(value)
    return value


class PortfolioReviewer:

    def __init__(self, date: str, llm):
        self.date = str(date)[:10]
        self.llm = llm
        self.meta = load_model_meta()
        self.ctx = build_context()

        self.model_version = self.meta["version"]
        self.llm_model = getattr(llm, "model", "")

        policy = {
            "version": POLICY_VERSION,
            "news_model": (
                os.environ.get("NEWS_MODEL")
                or os.environ.get("LLM_MODEL", "gpt-4o-mini")
            ),
            "prompt": self.ctx.system_prompt,
        }

        digest = hashlib.sha256(
            json.dumps(
                policy, ensure_ascii=False, sort_keys=True
            ).encode("utf-8")
        ).hexdigest()[:16]

        self.policy_version = f"{POLICY_VERSION}-{digest}"

        self.results = {}
        self.failures = {}
        self.index = None
        self.forecast = None
        self.forecast_loaded = False

    def cache_key(self, code: str) -> dict:
        return {
            "code": code,
            "run_date": self.date,
            "model_version": self.model_version,
            "prompt_version": self.ctx.prompt_version,
            "skill_version": self.ctx.skill_version,
            "llm_model": self.llm_model,
            "review_policy_version": self.policy_version,
        }

    def load_signal(self, code: str) -> dict:
        scores = read_sql(
            """
            SELECT c.id, c.code, s.name,
                   c.crash_probability::float AS model_probability
            FROM classification_result c
            JOIN stock_master s USING (code)
            WHERE c.code = :code
              AND c.run_date = CAST(:d AS DATE)
              AND c.model_version = :version
            """,
            {
                "code": code,
                "d": self.date,
                "version": self.model_version,
            },
        )

        if scores.empty:
            raise LookupError("Model prediction not found")

        row = scores.iloc[0].to_dict()

        probability = float(row["model_probability"])

        if not math.isfinite(probability) or not 0 <= probability <= 1:
            raise ValueError("Invalid model probability")

        return row

    def load_cached(self, code: str, model_prob: float):
        key = self.cache_key(code)

        conditions = " AND ".join(
            f"{k} = :{k}" if k != "run_date"
            else "run_date = CAST(:run_date AS DATE)"
            for k in CACHE_KEYS
        )

        df = read_sql(
            "SELECT * FROM advisor_review WHERE "
            + conditions
            + " AND reviewed_at >= "
            + "now() - (:ttl * INTERVAL '1 hour')"
            + " ORDER BY reviewed_at DESC LIMIT 1",
            {**key, "ttl": CACHE_TTL_HOURS},
        )

        if df.empty:
            return None

        row = df.iloc[0].to_dict()

        if abs(float(row["model_probability"]) - model_prob) > 0.00001:
            return None

        if row["news_status"] not in ("found", "no_results"):
            return None

        if row["disclosure_status"] not in ("found", "no_results"):
            return None

        for field in ("reasons", "evidence", "news", "disclosures"):
            row[field] = json_value(row[field])

        for field in ("model_probability", "agent_probability"):
            row[field] = float(row[field])

        row["run_date"] = self.date
        row["reviewed_at"] = str(row["reviewed_at"])
        row["cached"] = True
        row["status"] = "reviewed"

        return row

    def snapshot(self, code: str, row: dict) -> MarketSnapshot:
        shap = read_sql(
            """
            SELECT feature_name AS feature,
                   shap_value::float AS shap_value,
                   contribution_pct::float AS contribution_pct
            FROM feature_importance
            WHERE classification_id = :id
            ORDER BY contribution_pct DESC
            LIMIT 5
            """,
            {"id": int(row["id"])},
        )

        start = (
            pd.Timestamp(self.date) - pd.Timedelta(days=420)
        ).date().isoformat()

        prices = load_price_panel(
            start=start,
            end=self.date,
            codes=[code],
        )

        if prices.empty:
            raise LookupError("Price history missing")

        if self.index is None:
            self.index = load_index(start=start, end=self.date)

        tabular = build_tabular_features(prices, self.index)

        tabular = tabular[
            tabular["base_date"] == pd.Timestamp(self.date)
        ]

        if tabular.empty:
            raise LookupError("Tabular features missing")

        if not self.forecast_loaded:
            model = self.meta.get("forecast_model")

            self.forecast = (
                load_forecast_features(model, self.date)
                if model else None
            )

            self.forecast_loaded = True

        forecast = self.forecast

        if forecast is not None:
            forecast = forecast[forecast["code"] == code]

        return MarketSnapshot(
            run_date=pd.Timestamp(self.date),
            scores=pd.DataFrame([{
                "code": code,
                "crash_probability": row["model_probability"],
                "top_features": shap.to_dict(orient="records"),
            }]),
            tabular=tabular,
            forecast=forecast,
            names={code: row["name"]},
            base_rate=self.meta.get("metrics", {}).get("base_rate"),
        )

    def review(self, code: str) -> dict:
        if code in self.results:
            return self.results[code]

        row = self.load_signal(code)

        cached = self.load_cached(
            code, float(row["model_probability"])
        )

        if cached is not None:
            self.results[code] = cached
            return cached

        snap = self.snapshot(code, row)

        def news_fn(c, limit):
            if c != code:
                raise ValueError("Unexpected stock code")

            return search_stock_news_strict(
                c, row["name"], self.date, limit=limit
            )

        def disclosure_fn(c, start, end):
            if c != code:
                raise ValueError("Unexpected stock code")

            return fetch_disclosures(
                c, start, end, strict=True
            )

        tb = Toolbox(
            snapshot=snap,
            news_fn=news_fn,
            disclosure_fn=disclosure_fn,
            memory_fn=lambda c, n: recall(
                c, n, before=pd.Timestamp(self.date)
            ),
        )

        agent = HarnessAgent(
            self.llm,
            tb,
            context=self.ctx,
            variant="full",
        )

        dec = agent.review_stock_required(code)

        tools = {
            e["tool"]: e["result"]
            for e in dec["evidence"]
        }

        news = tools["search_news"]["items"]
        disclosures = tools["search_disclosures"]["items"]

        saved = {
            **self.cache_key(code),
            "model_probability": float(row["model_probability"]),
            "agent_probability": dec["agent_probability"],
            "judgment": dec["judgment"],
            "reasons": dec["reasons"],
            "evidence": {
                "key_evidence": dec.get("key_evidence", []),
                "watch": dec.get("watch", ""),
                "guard_notes": dec.get("guard_notes", []),
                "tool_log": dec["evidence"],
            },
            "news": news,
            "disclosures": disclosures,
            "news_risk": tools["search_news"].get("news_risk"),
            "news_status": "found" if news else "no_results",
            "disclosure_status": (
                "found" if disclosures else "no_results"
            ),
            "source": "advisor",
            "reviewed_at": dt.datetime.now(dt.timezone.utc),
        }

        upsert_rows(
            "advisor_review", [saved], CACHE_KEYS
        )

        result = {
            **saved,
            "reviewed_at": saved["reviewed_at"].isoformat(),
            "status": "reviewed",
            "cached": False,
        }

        self.results[code] = result

        print(
            f"[advisor review] {code} {row['name']} "
            f"model={result['model_probability']:.3f} "
            f"agent={result['agent_probability']:.3f}"
        )

        return result

    def try_review(self, code: str):
        if code in self.failures:
            return None

        try:
            return self.review(code)
        except Exception as exc:
            self.failures[code] = type(exc).__name__
            print(
                f"[advisor review failed] {code}: "
                f"{type(exc).__name__}"
            )
            return None


def build_reviewed_portfolio(
    spec,
    market,
    theme_search,
    reviewer,
    max_reviews=MAX_REVIEWS,
):
    """Review candidates, then optimize using validated decisions."""

    from ai.harness.advisor import build, Market

    theme_cache = {}

    def cached_theme(keyword):
        if keyword not in theme_cache:
            theme_cache[keyword] = list(theme_search(keyword))
        return theme_cache[keyword]

    search = cached_theme if theme_search else None

    table = market.table.copy()

    if "model_probability" in table.columns:
        table["crash_probability"] = table["model_probability"]

    original = Market(market.date, table, market.prices)

    reviews = {}
    failures = {}
    attempted = set()

    while len(attempted) < max_reviews:
        provisional = build(
            spec,
            original,
            search,
            reviews=reviews,
            review_failures=failures,
        )

        pending = [
            item["code"]
            for item in provisional["items"]
            if item["code"] not in attempted
        ]

        if not pending:
            break

        remaining = max_reviews - len(attempted)

        for code in pending[:remaining]:
            attempted.add(code)
            review = reviewer.try_review(code)

            if review is None:
                failures[code] = "review_failed"
            else:
                reviews[code] = review

    result = build(
        spec,
        original,
        search,
        reviews=reviews,
        reviewed_only=True,
        review_failures=failures,
    )

    result["review_summary"] = {
        "attempted": len(attempted),
        "completed": len(reviews),
        "failed": len(failures),
        "cached": sum(
            bool(r.get("cached")) for r in reviews.values()
        ),
        "recommended": len(result["items"]),
        "max_reviews": max_reviews,
        "mode": "full",
    }

    if failures:
        result["warnings"].append(
            f"뉴스·공시 분석에 실패한 {len(failures)}개 종목은 제외했습니다."
        )

    if len(attempted) >= max_reviews:
        result["warnings"].append(
            f"추가 검토 한도 {max_reviews}개 적용. "
            "검토가 완료된 종목만 추천했습니다."
        )

    requested = spec.get("n_stocks")

    if requested and len(result["items"]) < requested:
        result["warnings"].append(
            "요청한 종목 수보다 검토를 통과한 추천 종목이 적습니다. "
            "남은 금액은 현금으로 유지합니다."
        )

    assert all(
        item["code"] in reviews
        for item in result["items"]
    )

    return result
