"""테마 태그 테스트. pykrx와 OpenAI는 가짜로"""
import json
import sys
import types

from ai.harness.llm import FakeLLM
from ai.ingestion import themes as th


def test_normalize_and_index_mapping():
    assert th.normalize(["배터리", "반도체", "없는테마", "반도체"]) == ["2차전지", "반도체"]
    assert th.normalize(["금융"]) == ["은행", "증권", "보험"]
    assert th.index_themes("KRX 반도체") == ["반도체"]
    assert th.index_themes("KRX 2차전지 TOP 10") == ["2차전지"]
    assert th.index_themes("KRX 미디어통신") == ["통신", "미디어·엔터"]
    assert th.index_themes("코스피 200 정보기술") == []      # 너무 넓은 지수
    assert th.index_themes("전기·전자") == []
    assert th.index_themes("KRX 300") == []


def test_krx_tags_with_fake_pykrx(monkeypatch):
    names = {"1": "KRX 반도체", "2": "KRX 2차전지 TOP 10", "3": "코스피 200", "4": "KRX 은행"}
    members = {"1": ["005930", "000660", "999990"], "2": ["373220", "006400"], "3": ["005930"], "4": ["105560"]}

    def ticker_list(date=None, market="KOSPI"):
        if market == "테마":
            raise ConnectionError("막힘")
        return ["1", "2", "3"] if market == "KRX" else ["4"]

    stock = types.SimpleNamespace(
        get_index_ticker_list=ticker_list,
        get_index_ticker_name=lambda t: names[t],
        get_index_portfolio_deposit_file=lambda t, date=None: members[t],
    )
    monkeypatch.setitem(sys.modules, "pykrx", types.SimpleNamespace(stock=stock))
    rows = th.krx_tags({"005930", "000660", "373220", "006400", "105560"})
    got = {(r["code"], r["theme"]) for r in rows}
    assert got == {("005930", "반도체"), ("000660", "반도체"), ("373220", "2차전지"), ("006400", "2차전지"), ("105560", "은행")}
    assert all(r["source"] == "krx" for r in rows)


def test_llm_tags_keeps_only_known_themes():
    answer = {"items": [{"code": "000001", "themes": ["배터리", "우주정거장"]},
                        {"code": "000002", "themes": ["모르는것"]}]}
    llm = FakeLLM([{"content": json.dumps(answer, ensure_ascii=False)}, {"content": "망가진 답"}])
    rows = th.llm_tags({"000001": "가나전지", "000002": "다라상사", "000003": "마바식품"}, llm=llm, batch=2)
    got = {(r["code"], r["theme"]) for r in rows}
    assert got == {("000001", "2차전지"), ("000002", "기타"), ("000003", "기타")}
    assert "가나전지" in llm.calls[0][0]["content"]
