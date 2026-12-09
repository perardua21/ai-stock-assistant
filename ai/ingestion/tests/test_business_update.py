import pandas as pd

from ai.ingestion import business_update
from ai.ingestion import business_search
from ai.ingestion import theme_refresh
from ai.ingestion import run_ingest
from ai.common import data
from ai.common import db


def test_find_new_report(monkeypatch):

    monkeypatch.setattr(
        data, "load_stock_names",
        lambda: {"005930": "삼성전자"}
    )

    monkeypatch.setattr(
        business_update, "read_sql",
        lambda *a, **k: pd.DataFrame([
            {
                "code": "005930",
                "rcept_no": "20260814000001"
            }
        ])
    )

    reports = [{
        "stock_code": "005930",
        "corp_code": "00126380",
        "rcept_no": "20261116000001",
        "report_nm": "분기보고서 (2026.09)",
        "rcept_dt": "20261116",
    }]

    result = business_update.find_updates(reports)

    assert len(result) == 1
    assert result[0]["code"] == "005930"
    assert result[0]["rcept_no"] == "20261116000001"


def test_skip_existing_report(monkeypatch):

    monkeypatch.setattr(
        data, "load_stock_names",
        lambda: {"005930": "삼성전자"}
    )

    monkeypatch.setattr(
        business_update, "read_sql",
        lambda *a, **k: pd.DataFrame([
            {
                "code": "005930",
                "rcept_no": "20261116000001"
            }
        ])
    )

    reports = [{
        "stock_code": "005930",
        "corp_code": "00126380",
        "rcept_no": "20261116000001",
        "report_nm": "분기보고서 (2026.09)",
        "rcept_dt": "20261116",
    }]

    assert business_update.find_updates(reports) == []


def test_search_aliases():

    terms = business_search.get_terms("에어컨")

    assert "에어컨" in terms
    assert "HVAC" in terms
    assert "냉방" in terms


def test_search_cache_hit(monkeypatch):

    expected = [{
        "code": "066570",
        "name": "LG전자",
        "source": "dart",
    }]

    monkeypatch.setattr(
        business_search, "corpus_hash",
        lambda date: "test_hash"
    )

    monkeypatch.setattr(
        business_search, "load_cache",
        lambda *a: expected
    )

    def fail(*a, **k):
        raise AssertionError(
            "캐시 적중 시 신규 검색 금지"
        )

    monkeypatch.setattr(
        business_search, "find_candidates", fail
    )

    assert business_search.search(
        "에어컨", "2026-12-08"
    ) == expected


def test_refresh_without_changes(monkeypatch):

    monkeypatch.setattr(
        theme_refresh.business_update, "run",
        lambda **k: {"unchanged": 1}
    )

    monkeypatch.setattr(
        theme_refresh, "pending",
        lambda: pd.DataFrame()
    )

    def fail(*a, **k):
        raise AssertionError(
            "변경 없을 때 LLM 호출 금지"
        )

    monkeypatch.setattr(
        theme_refresh.business_theme_batch,
        "run", fail
    )

    result = theme_refresh.run()

    assert result["classification"] == {}


def test_load_codes_from_database(monkeypatch):

    rows = [{
        "code": "123450",
        "name": "신규상장테스트",
        "market": "KOSPI",
        "listed_date": None,
    }]

    monkeypatch.setattr(
        db, "read_sql",
        lambda *a, **k: pd.DataFrame(rows)
    )

    result = run_ingest.load_codes()

    assert len(result) == 1
    assert result[0]["code"] == "123450"
