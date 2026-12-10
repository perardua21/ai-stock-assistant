"""Tests for news-aware portfolio consultation."""

import pandas as pd

from ai.harness import advisor as adv
from ai.harness.portfolio_review import build_reviewed_portfolio


def make_market():
    codes = [
        "000010",
        "000020",
        "000030",
        "000040",
        "000050",
        "000060",
    ]

    table = pd.DataFrame({
        "code": codes,
        "name": ["A", "B", "C", "D", "E", "F"],
        "crash_probability": [
            0.01, 0.02, 0.03,
            0.04, 0.05, 0.06,
        ],
        "model_probability": [
            0.01, 0.02, 0.03,
            0.04, 0.05, 0.06,
        ],
        "themes": [["반도체"] for _ in codes],
        "trading_value": [1e10] * len(codes),
        "close": [10000] * len(codes),
        "q50_ret": [0.02] * len(codes),
    })

    dates = pd.bdate_range(
        end="2026-12-09", periods=80
    )

    prices = pd.concat([
        pd.DataFrame({
            "code": code,
            "trade_date": dates,
            "close": [
                10000 + i * 10
                for i in range(len(dates))
            ],
        })
        for code in codes
    ], ignore_index=True)

    return adv.Market(
        "2026-12-09", table, prices
    )


def decision(code, model, agent, judgment="low"):
    return {
        "code": code,
        "model_probability": model,
        "agent_probability": agent,
        "judgment": judgment,
        "reasons": ["테스트 판단 근거"],
        "news": [],
        "news_status": "no_results",
        "disclosures": [],
        "disclosure_status": "no_results",
        "source": "advisor",
        "cached": False,
    }


def spec():
    return {
        **adv.EMPTY,
        "themes": ["반도체"],
        "risk": "안정형",
        "budget": 10_000_000,
        "n_stocks": 3,
    }


class FakeReviewer:
    def __init__(self, results):
        self.results = results
        self.calls = []

    def try_review(self, code):
        self.calls.append(code)
        return self.results.get(code)


def test_review_probability_is_used():
    market = make_market()

    reviews = {
        "000010": decision("000010", 0.01, 0.08),
    }

    result = adv.build(
        spec(), market,
        reviews=reviews,
        reviewed_only=True,
    )

    assert len(result["items"]) == 1

    item = result["items"][0]

    assert item["code"] == "000010"
    assert item["model_probability"] == 0.01
    assert item["agent_probability"] == 0.08
    assert item["crash_probability"] == 0.08
    assert item["review_status"] == "reviewed"


def test_news_risk_above_cutoff_is_excluded():
    reviews = {
        "000010": decision(
            "000010", 0.01, 0.25, "medium"
        ),
    }

    result = adv.build(
        spec(), make_market(),
        reviews=reviews,
        reviewed_only=True,
    )

    assert result["items"] == []
    assert result["cash_weight"] == 1.0


def test_high_judgment_is_excluded():
    reviews = {
        "000010": decision(
            "000010", 0.01, 0.05, "high"
        ),
    }

    result = adv.build(
        spec(), make_market(),
        reviews=reviews,
        reviewed_only=True,
    )

    assert result["items"] == []
    assert any(
        "고위험" in row["reason"]
        for row in result["excluded"]
    )


def test_unreviewed_stocks_are_never_recommended():
    result = adv.build(
        spec(), make_market(),
        reviewed_only=True,
    )

    assert result["items"] == []
    assert result["cash_weight"] == 1.0
    assert result["budget"]["cash"] == 10_000_000


def test_review_limit_and_replacement():
    market = make_market()

    results = {
        row.code: decision(
            row.code,
            row.model_probability,
            row.model_probability,
        )
        for row in market.table.itertuples()
    }

    results["000010"] = decision(
        "000010", 0.01, 0.25, "high"
    )

    reviewer = FakeReviewer(results)

    result = build_reviewed_portfolio(
        spec(),
        market,
        None,
        reviewer,
        max_reviews=4,
    )

    codes = {
        item["code"]
        for item in result["items"]
    }

    assert "000010" not in codes
    assert len(reviewer.calls) <= 4
    assert codes <= set(reviewer.calls)
    assert codes
    assert len(reviewer.calls) == len(set(reviewer.calls))

    assert all(
        item["review_status"] == "reviewed"
        for item in result["items"]
    )


def test_failed_review_returns_cash():
    reviewer = FakeReviewer({})

    result = build_reviewed_portfolio(
        spec(),
        make_market(),
        None,
        reviewer,
        max_reviews=3,
    )

    assert result["items"] == []
    assert result["cash_weight"] == 1.0
    assert result["review_summary"]["failed"] == 3


def test_original_market_is_not_modified():
    market = make_market()
    before = market.table.copy(deep=True)

    adv.build(
        spec(),
        market,
        reviews={
            "000010": decision(
                "000010", 0.01, 0.20
            )
        },
        reviewed_only=True,
    )

    pd.testing.assert_frame_equal(
        before, market.table
    )


def test_cached_review_count():
    market = make_market()

    results = {
        row.code: {
            **decision(
                row.code,
                row.model_probability,
                row.model_probability,
            ),
            "cached": True,
        }
        for row in market.table.itertuples()
    }

    result = build_reviewed_portfolio(
        spec(),
        market,
        None,
        FakeReviewer(results),
        max_reviews=3,
    )

    assert result["review_summary"]["cached"] == 3
    assert result["review_summary"]["completed"] == 3
