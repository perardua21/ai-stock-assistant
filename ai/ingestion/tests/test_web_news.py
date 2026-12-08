"""OpenAI 웹 뉴스 검색 테스트. 실제로 부르지 않고 Responses API 응답 모양만 흉내 낸다."""
import datetime as dt
import json
from types import SimpleNamespace as NS

from ai.common.trading_days import default_base_date, label, next_trading_day
from ai.ingestion import web_news as wn

AS_OF = dt.date(2026, 12, 7)

ARTICLES = [
    {"title": "목표가 하향", "source": "A일보", "published": "2026-12-05", "url": "https://a.com/1?utm_source=x",
     "summary": "증권사 목표가 하향", "risk": "중", "reason": "실적 전망 하향"},
    {"title": "횡령 혐의 공시", "source": "B경제", "published": "2026-12-07", "url": "https://b.com/2",
     "summary": "전 대표 횡령 혐의", "risk": "상", "reason": "거래정지 가능성"},
    {"title": "내일 기사", "published": "2026-12-08", "url": "https://c.com/3", "risk": "하"},
    {"title": "목표가 하향 (중복)", "published": "2026-12-05", "url": "https://a.com/1", "risk": "중"},
    {"title": "이상한 등급", "published": "2026-12-01", "url": "https://d.com/4", "risk": "매우 높음"},
    {"no_title": True},
]


class FakeResponses:
    def __init__(self, text, cited):
        self.text, self.cited, self.calls = text, cited, []

    def create(self, **kw):
        self.calls.append(kw)
        ann = [NS(type="url_citation", url=u) for u in self.cited]
        return NS(output_text=self.text,
                  output=[NS(type="web_search_call"), NS(type="message", content=[NS(type="output_text", annotations=ann)])])


def fake_client(text, cited=()):
    return NS(responses=FakeResponses(text, cited))


def test_search_parses_filters_and_sorts():
    text = "검색 결과입니다.\n```json\n" + json.dumps(ARTICLES, ensure_ascii=False) + "\n```"
    client = fake_client(text, cited=["https://b.com/2/", "https://a.com/1"])
    items = wn.search_stock_news("000001", "테스트전자", AS_OF, limit=8, client=client, model="m")

    call = client.responses.calls[0]
    assert call["model"] == "m" and call["tools"][0]["type"] == "web_search"
    assert "테스트전자" in call["input"] and "2026-12-07" in call["input"]

    assert [i["title"] for i in items] == ["횡령 혐의 공시", "목표가 하향", "이상한 등급"]  # 상 → 중 → 하, 미래·중복 제외
    assert items[0]["cited"] and items[1]["cited"] and not items[2]["cited"]
    assert items[2]["risk"] == "하"  # 모르는 등급은 하
    assert wn.news_risk(items) == "상" and wn.news_risk([]) is None


def test_bad_output_gives_empty():
    assert wn.search_stock_news("000001", "x", AS_OF, client=fake_client("기사를 찾지 못했습니다")) == []
    assert wn.search_stock_news("000001", "x", AS_OF, client=fake_client("[]")) == []


def test_cache_searches_once_and_survives_errors():
    calls, saved = [], []

    def search(code, name, as_of, limit):
        calls.append(code)
        if code == "BAD":
            raise TimeoutError("느림")
        return [{"title": f"{name} 기사", "risk": "중", "published": "2026-12-07"}]

    cache = wn.NewsCache(AS_OF, {"000001": "테스트전자"}, search=search, save=lambda c, d, i: saved.append(c))
    assert cache.get("000001")[0]["title"] == "테스트전자 기사"
    cache.get("000001")
    assert cache.get("BAD") == []
    assert calls == ["000001", "BAD"] and saved == ["000001"]


def test_trading_days():
    assert next_trading_day("2026-12-07") == dt.date(2026, 12, 8)
    assert next_trading_day("2026-12-04") == dt.date(2026, 12, 7)       # 금 → 월
    assert next_trading_day("2026-12-30") == dt.date(2027, 1, 4)        # 연말 휴장, 신정
    kst = dt.timezone(dt.timedelta(hours=9))
    assert default_base_date(dt.datetime(2026, 12, 8, 6, 0, tzinfo=kst)) == dt.date(2026, 12, 7)   # 06시 → 어제 종가
    assert default_base_date(dt.datetime(2026, 12, 7, 20, 0, tzinfo=kst)) == dt.date(2026, 12, 7)
    assert default_base_date(dt.datetime(2026, 12, 7, 9, 0, tzinfo=kst)) == dt.date(2026, 12, 4)   # 월요일 아침 → 금요일
    assert label("2026-12-08") == "12월 8일(화)"


def test_search_theme_stocks(monkeypatch):
    valid = {
        "name": "가공조",
        "code": "001230",
        "reason": "에어컨 제조",
        "evidence": "냉방기기 제조 사업",
        "url": "https://example.com/hvac",
        "relevance": "direct",
    }

    arts = [
        valid,
        dict(valid),
        {
            **valid,
            "name": "나냉동",
            "code": "004560",
            "url": "https://example.com/cooling",
        },
        {
            **valid,
            "code": "1230",
        },
        {
            **valid,
            "code": "A004560",
        },
        {
            **valid,
            "code": "007890",
            "url": "https://example.com/uncited",
        },
        {
            **valid,
            "code": "007891",
            "relevance": "indirect",
        },
        {
            **valid,
            "code": "007892",
            "evidence": "",
        },
        {"code": "x"},
    ]

    monkeypatch.setattr(
        wn,
        "_citations",
        lambda resp: {
            "https://example.com/hvac",
            "https://example.com/cooling",
        },
    )

    client = fake_client(json.dumps(arts, ensure_ascii=False))
    out = wn.search_theme_stocks(
        "에어컨", client=client, model="m"
    )

    assert [(o["name"], o["code"]) for o in out] == [
        ("가공조", "001230"),
        ("나냉동", "004560"),
    ]

    assert all(o["cited"] for o in out)
    assert all(o["relevance"] == "direct" for o in out)
    assert all(o["evidence"] for o in out)


