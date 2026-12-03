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
    assert client.get("/api/dates").json() == ["2026-11-25", "2026-11-24"]
    r = client.get("/api/risk?limit=5").json()
    assert r["date"] == "2026-11-25" and r["n_stocks"] == 800
    assert r["items"][0]["judgment"] == "high" and r["items"][0]["reasons"] == ["이유"]


def test_rows_formats_dates():
    df = pd.DataFrame({"trade_date": [dt.date(2026, 1, 2)], "v": [float("nan")]})
    assert m.rows(df) == [{"trade_date": "2026-01-02", "v": None}]
