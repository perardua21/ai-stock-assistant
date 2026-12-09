"""포트폴리오 상담 테스트. DB 대신 만든 데이터, OpenAI 대신 FakeLLM"""
import json

import numpy as np
import pandas as pd

from ai.harness import advisor as adv
from ai.harness.llm import FakeLLM

DATE = "2026-12-07"


def _market():
    rows = [
        # code, name, p, themes, 거래대금
        ("000010", "가반도체", 0.03, ["반도체"], 9e10),
        ("000020", "나반도체", 0.05, ["반도체"], 8e10),
        ("000030", "다전지", 0.04, ["2차전지"], 7e10),
        ("000040", "라전지", 0.22, ["2차전지"], 6e10),       # 안정형이면 빠짐 (15% 초과)
        ("000050", "마은행", 0.02, ["은행"], 5e10),
        ("000060", "바반도체", 0.02, ["반도체"], 1e6),         # 거래대금이 너무 작음
        ("000070", "사전지소재", 0.06, ["2차전지", "화학"], 4e10),
        ("000080", "아식품", 0.01, ["음식료"], 3e10),
        ("000090", "자위험", 0.45, ["반도체"], 2e10),          # 중립이어도 빠짐 (30% 초과)
    ]
    table = pd.DataFrame(rows, columns=["code", "name", "crash_probability", "themes", "trading_value"])
    table["q50_ret"] = 0.0
    table["close"] = [50_000, 120_000, 30_000, 20_000, 60_000, 5_000, 900_000, 10_000, 8_000]
    rng = np.random.default_rng(0)
    days = pd.bdate_range(end=DATE, periods=80)
    prices = pd.concat([
        pd.DataFrame({"code": c, "trade_date": days, "close": 100 * np.exp(np.cumsum(rng.normal(0, 0.01 + i * 0.003, len(days))))})
        for i, c in enumerate(table["code"])
    ])
    return adv.Market(DATE, table, prices)


def test_keyword_parse_without_llm():
    s = adv.parse_request("안정성 높은 반도체, 배터리주 위주로 원해")
    assert s["themes"] == ["반도체", "2차전지"] and s["risk"] == "안정형"
    s2 = adv.parse_request("5개로 줄여줘", s)
    assert s2["n_stocks"] == 5 and s2["themes"] == s["themes"]
    s3 = adv.parse_request("은행은 빼줘", s2)
    assert s3["exclude_themes"] == ["은행"]
    assert adv.parse_request("처음부터 다시", s3) == adv.EMPTY


def test_llm_parse_keeps_previous_and_cleans():
    prev = {**adv.EMPTY, "themes": ["반도체"], "risk": "안정형"}
    out = {"themes": ["반도체", "배터리", "우주정거장"], "exclude": ["가반도체"], "risk": "엉뚱함",
           "n_stocks": 100, "max_weight": 30}
    llm = FakeLLM([{"content": json.dumps(out, ensure_ascii=False)}])
    s = adv.parse_request("배터리도 넣고 가반도체는 빼줘", prev, llm)
    assert s["themes"] == ["반도체", "2차전지"]
    assert s["exclude"] == ["가반도체"]
    assert s["risk"] == "안정형"          # 모르는 값이면 이전 값
    assert s["n_stocks"] is None          # 범위 밖이면 이전 값
    assert s["max_weight"] == 0.3         # 30 → 30%
    assert '"안정형"' in llm.calls[0][0]["content"]   # 이전 조건을 모델에 넘김


def test_build_filters_and_weights():
    m = _market()
    spec = {**adv.EMPTY, "themes": ["반도체", "2차전지"], "risk": "안정형"}
    r = adv.build(spec, m)
    codes = [i["code"] for i in r["items"]]
    assert set(codes) <= {"000010", "000020", "000030", "000070"}
    assert sum(i["weight"] for i in r["items"]) <= 0.9 + 1e-6
    assert all(i["weight"] <= 0.2 + 1e-6 for i in r["items"])
    reasons = {e["code"]: e["reason"] for e in r["excluded"]}
    assert "15%" in reasons["000040"] and "거래대금" in reasons["000060"] and "000090" in reasons
    assert "000050" not in codes and "000080" not in codes  # 다른 테마


def test_build_n_stocks_include_exclude():
    m = _market()
    spec = {**adv.EMPTY, "themes": ["반도체", "2차전지"], "n_stocks": 2, "exclude": ["가반도체"], "include": ["아식품", "없는회사"]}
    r = adv.build(spec, m)
    codes = [i["code"] for i in r["items"]]
    assert len(codes) == 2 and "000010" not in codes
    assert any("없는회사" in w for w in r["warnings"])
    assert any("2개뿐" in w for w in r["warnings"])


def test_build_no_candidates():
    spec = {**adv.EMPTY, "themes": ["조선"]}
    r = adv.build(spec, _market())
    assert r["items"] == [] and "후보가 없음" in r["warnings"][-1]


def test_advise_end_to_end_with_fake_llm():
    spec = {"themes": ["반도체", "배터리"], "risk": "안정형"}
    llm = FakeLLM([{"content": json.dumps(spec, ensure_ascii=False)}, {"content": "반도체와 2차전지에서 급락 확률이 낮은 종목 위주로 나눴습니다."}])
    out = adv.advise("안정성 높은 반도체, 배터리주 위주로", llm=llm, market=_market())
    assert out["date"] == DATE and out["target_date"] == "2026-12-08"
    assert out["spec"]["themes"] == ["반도체", "2차전지"] and out["items"]
    assert out["reply"].startswith("반도체와") and out["used_llm"]
    explain_prompt = llm.calls[1][0]["content"]
    assert "가반도체" in explain_prompt or "나반도체" in explain_prompt

    no_llm = adv.advise("안정적인 반도체 위주", llm=None, market=_market())
    assert "반도체에서 안정형 기준으로" in no_llm["reply"] and not no_llm["used_llm"]


def test_parse_budget():
    assert adv.parse_budget("1000만원 내에서") == 10_000_000
    assert adv.parse_budget("천만 원으로") == 10_000_000
    assert adv.parse_budget("3천만") == 30_000_000
    assert adv.parse_budget("1.5억") == 150_000_000
    assert adv.parse_budget("5,000,000원") == 5_000_000
    assert adv.parse_budget("반도체 3개") is None


def test_keyword_parse_budget_and_unknown_theme():
    s = adv.parse_request("1000만원 내에서 에어컨 관련 안전 높게 포트폴리오 짜줘")
    assert s["budget"] == 10_000_000 and s["custom_themes"] == ["에어컨"] and s["risk"] == "안정형"
    assert s["themes"] == []


def test_llm_custom_theme_split():
    out = {"themes": [], "custom_themes": ["에어컨", "배터리"], "budget": "1000만원"}
    s = adv.parse_request("x", None, FakeLLM([{"content": json.dumps(out, ensure_ascii=False)}]))
    assert s["custom_themes"] == ["에어컨"] and s["themes"] == ["2차전지"] and s["budget"] == 10_000_000


def test_build_with_web_search_theme():
    found = [
        {
            "name": "아식품", "code": "000080",
            "reason": "에어컨 부품",
            "evidence": "공조용 부품 제조",
            "url": "https://example.com/a",
            "relevance": "direct", "cited": True,
        },
        {
            "name": "다전지", "code": "000030",
            "reason": "공조",
            "evidence": "냉방기기 부품 공급",
            "url": "https://example.com/b",
            "relevance": "direct", "cited": True,
        },
        {
            "name": "코스닥공조", "code": "123450",
            "reason": "에어컨 제조",
            "evidence": "냉방기기 제조 사업",
            "url": "https://example.com/c",
            "relevance": "direct", "cited": True,
        },
    ]
    spec = {**adv.EMPTY, "custom_themes": ["에어컨"]}
    r = adv.build(spec, _market(), theme_search=lambda kw: found)
    codes = {i["code"]: i for i in r["items"]}
    assert set(codes) <= {"000080", "000030"} and codes
    assert all(i["via"] == "web" and "에어컨" in i["web_reason"] for i in r["items"])
    assert r["web"] == [{"keyword": "에어컨", "found": ["아식품", "다전지"], "not_listed": ["코스닥공조"], "sources": ["web"]}]

    no_key = adv.build(spec, _market(), theme_search=None)
    assert no_key["items"] == [] and any("OpenAI 키가 없음" in w for w in no_key["warnings"])


def test_budget_to_shares():
    spec = {**adv.EMPTY, "themes": ["반도체", "2차전지"], "budget": 1_000_000}
    r = adv.build(spec, _market())
    b = r["budget"]
    total = sum(i["amount"] for i in r["items"])
    assert total == b["invested"] <= 1_000_000 and b["cash"] == 1_000_000 - total
    assert all(i["shares"] >= 1 and i["amount"] == i["shares"] * i["price"] for i in r["items"])
    assert all(i["weight"] <= i["target_weight"] + 1e-4 for i in r["items"])          # 남은 돈으로 더 살 수 있는 종목이 없어야 함
    reasons = {e["code"]: e["reason"] for e in r["excluded"]}
    assert "1주 가격" in reasons["000070"]                           # 90만원짜리는 배정 금액보다 비쌈
    assert any("종가로 계산" in w for w in r["warnings"])


def test_advise_reply_mentions_budget_without_llm():
    out = adv.advise("1000만원으로 반도체, 배터리 안정적으로", llm=None, market=_market(), theme_search=None)
    assert out["budget"]["budget"] == 10_000_000 and "남아요" in out["reply"]


def test_stable_single_stock_keeps_cash():
    spec = {
        **adv.EMPTY,
        "include": ["아식품"],
        "risk": "안정형",
        "budget": 10_000_000,
    }

    result = adv.build(spec, _market())

    assert len(result["items"]) == 1
    assert result["items"][0]["weight"] <= 0.2
    assert result["budget"]["cash"] >= 8_000_000


def test_to_shares_respects_target_weight():
    items = [{"code": "000010", "weight": 0.2}]

    result, cash = adv.to_shares(
        items,
        {"000010": 50_000},
        10_000_000,
    )

    assert result[0]["shares"] == 40
    assert result[0]["amount"] == 2_000_000
    assert cash == 8_000_000


def test_web_rejects_indirect_company():
    hits = [{
        "name": "아식품",
        "code": "000080",
        "reason": "간접 수혜",
        "evidence": "관련 제품을 사용하는 고객사",
        "url": "https://example.com/a",
        "relevance": "indirect",
        "cited": True,
    }]

    spec = {
        **adv.EMPTY,
        "custom_themes": ["에어컨"],
        "budget": 10_000_000,
        "risk": "안정형",
    }

    result = adv.build(spec, _market(), lambda kw: hits)

    assert result["items"] == []
    assert result["cash_weight"] == 1.0
    assert result["budget"]["cash"] == 10_000_000


def test_web_rejects_uncited_company():
    hits = [{
        "name": "아식품",
        "code": "000080",
        "reason": "에어컨 부품",
        "evidence": "관련 제품 생산",
        "url": "https://example.com/a",
        "relevance": "direct",
        "cited": False,
    }]

    spec = {
        **adv.EMPTY,
        "custom_themes": ["에어컨"],
    }

    result = adv.build(spec, _market(), lambda kw: hits)

    assert result["items"] == []


def test_web_rejects_mismatched_stock_code():
    hits = [{
        "name": "아식품",
        "code": "000010",
        "reason": "에어컨 부품",
        "evidence": "관련 제품 생산",
        "url": "https://example.com/a",
        "relevance": "direct",
        "cited": True,
    }]

    spec = {
        **adv.EMPTY,
        "custom_themes": ["에어컨"],
    }

    result = adv.build(spec, _market(), lambda kw: hits)

    assert result["items"] == []
