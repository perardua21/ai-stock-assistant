"""API 테스트. DB 대신 read_sql을 가짜로 바꿔서 응답 모양만 확인"""
import datetime as dt

import pandas as pd
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402

import backend.app.main as m  # noqa: E402


def fake_read_sql(sql, params=None):
    if "max(run_date)" in sql:
        return pd.DataFrame({"d": [dt.date(2026, 11, 25)]})
    if "DISTINCT run_date" in sql:
        return pd.DataFrame({"run_date": [dt.date(2026, 11, 25), dt.date(2026, 11, 24)]})
    if "FROM index_daily" in sql:
        return pd.DataFrame({"trade_date": [dt.date(2026, 11, 25), dt.date(2026, 11, 26)]})
    if "FROM news_signal WHERE run_date" in sql:
        return pd.DataFrame({"code": ["000001"], "news_risk": ["상"], "news_count": [3]})
    if "avg(crash_probability)" in sql:
        return pd.DataFrame({"m": [0.05], "n": [800]})
    if "FROM classification_result c" in sql:
        return pd.DataFrame({"code": ["000001"], "name": ["테스트"], "crash_probability": [0.4], "model_version": ["v"],
                             "judgment": ["high"], "agent_probability": [0.45], "reasons": [["이유"]],
                             "close_price": [1000.0], "volume": [10]})
    return pd.DataFrame()


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(m, "read_sql", fake_read_sql)
    return TestClient(m.app)


def test_health_dates_risk(client):
    assert client.get("/api/health").json() == {"ok": True}
    d = client.get("/api/dates").json()
    # 11-24 다음 거래일은 실제 데이터(11-25), 11-25 다음은 데이터에 있는 11-26
    assert d["items"] == [{"date": "2026-11-25", "target": "2026-11-26"}, {"date": "2026-11-24", "target": "2026-11-25"}]
    assert d["expected_target"] > d["expected_date"]
    r = client.get("/api/risk?limit=5").json()
    assert r["date"] == "2026-11-25" and r["target_date"] == "2026-11-26" and r["n_stocks"] == 800
    item = r["items"][0]
    assert item["judgment"] == "high" and item["reasons"] == ["이유"]
    assert item["news_risk"] == "상" and item["news_count"] == 3


def test_targets_use_calendar_for_future(monkeypatch):
    monkeypatch.setattr(m, "read_sql", lambda sql, params=None: pd.DataFrame({"trade_date": []}))
    # 12-24(목) 다음은 성탄절 건너뛰고 12-28(월)
    assert m.targets(["2026-12-07", "2026-12-24"]) == {"2026-12-07": "2026-12-08", "2026-12-24": "2026-12-28"}


def test_rows_formats_dates():
    df = pd.DataFrame({"trade_date": [dt.date(2026, 1, 2)], "v": [float("nan")]})
    assert m.rows(df) == [{"trade_date": "2026-01-02", "v": None}]


def test_advisor_endpoint(client, monkeypatch):
    import ai.harness.advisor as adv

    seen = {}

    def fake_advise(message, spec, date):
        seen.update(message=message, spec=spec)
        return {"reply": "ok", "spec": {"themes": ["반도체"]}, "items": [], "excluded": [], "warnings": []}

    monkeypatch.setattr(adv, "advise", fake_advise)
    r = client.post("/api/advisor", json={"message": " 반도체 위주 ", "spec": {"risk": "안정형"}})
    assert r.status_code == 200 and r.json()["reply"] == "ok"
    assert seen == {"message": "반도체 위주", "spec": {"risk": "안정형"}}
    assert client.post("/api/advisor", json={"message": "  "}).status_code == 400
