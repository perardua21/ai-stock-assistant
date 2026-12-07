"""
결과 조회 API. DB에 쌓인 결과(분류기, 에이전트 판단, 포트폴리오)를 화면에 넘겨줌

    uvicorn backend.app.main:app --reload --port 8000      (repo 루트에서)

frontend/dist 가 있으면 같은 서버에서 화면도 같이 띄움 (npm run build 한 뒤)
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ai.common.db import ROOT, read_sql
from ai.common.trading_days import KST, default_base_date, next_trading_day

app = FastAPI(title="AI Stock Assistant API")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["GET", "POST"], allow_headers=["*"])


def rows(df: pd.DataFrame) -> list[dict]:
    """NaN은 null로, 날짜는 YYYY-MM-DD 문자열로"""
    df = df.copy()
    for c in df.columns:
        if c.endswith("_date") or c == "base_date":
            df[c] = pd.to_datetime(df[c]).dt.strftime("%Y-%m-%d")
    return json.loads(df.to_json(orient="records", force_ascii=False))


def latest_date() -> str:
    df = read_sql("SELECT max(run_date) d FROM classification_result")
    if df["d"].iloc[0] is None:
        raise HTTPException(404, "아직 결과가 없음. run_daily를 먼저 돌려야 함")
    return str(df["d"].iloc[0])


def pick_date(date: str | None) -> str:
    return date or latest_date()


def targets(bases: list[str]) -> dict[str, str]:
    """기준일 → 예측일(다음 거래일). 지난 날짜는 실제 거래일, 앞으로 날짜는 휴장일 달력으로"""
    if not bases:
        return {}
    days = read_sql("SELECT DISTINCT trade_date FROM index_daily WHERE trade_date > CAST(:d AS DATE) ORDER BY trade_date",
                    {"d": min(bases)})
    days = sorted(str(x) for x in days["trade_date"]) if len(days) else []
    out = {}
    for b in bases:
        later = [x for x in days if x > b]
        out[b] = later[0] if later else next_trading_day(b).isoformat()
    return out


# 같은 날을 다른 모델 버전으로 다시 돌리면 결과가 겹쳐 쌓임. 화면엔 그날 마지막으로 돌린 버전만
LATEST = """(SELECT model_version FROM classification_result WHERE run_date = CAST(:d AS DATE)
              GROUP BY model_version ORDER BY max(created_at) DESC LIMIT 1)"""

NEWS_SQL = """
    SELECT code, (ARRAY['상','중','하'])[min(CASE risk_level WHEN '상' THEN 1 WHEN '중' THEN 2 ELSE 3 END)] AS news_risk,
           count(*) AS news_count
    FROM news_signal WHERE run_date = CAST(:d AS DATE) GROUP BY code
"""


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/dates")
def dates():
    """예측이 있는 날짜들. date = 기준일(이날 종가 사용), target = 예측하는 날"""
    df = read_sql("SELECT DISTINCT run_date FROM classification_result ORDER BY run_date DESC LIMIT 120")
    bases = [str(d) for d in df["run_date"]]
    t = targets(bases)
    expected = default_base_date()
    return {
        "today": dt.datetime.now(KST).date().isoformat(),
        "expected_date": expected.isoformat(),          # 지금 시각이면 이날 종가까지는 있어야 함
        "expected_target": next_trading_day(expected).isoformat(),
        "items": [{"date": b, "target": t[b]} for b in bases],
    }


@app.get("/api/risk")
def risk(date: str | None = None, limit: int = Query(30, le=300)):
    """그날 급락 확률 상위 종목 + 에이전트 판단(있으면)"""
    d = pick_date(date)
    df = read_sql(
        """
        SELECT c.code, s.name, c.crash_probability, c.model_version,
               a.judgment, a.agent_probability, a.reasons,
               p.close_price, p.volume
        FROM classification_result c
        JOIN stock_master s USING (code)
        LEFT JOIN agent_decision a ON a.code = c.code AND a.run_date = c.run_date
                                  AND position(':' in a.prompt_version) = 0
        LEFT JOIN price_daily p ON p.code = c.code AND p.trade_date = c.run_date
        WHERE c.run_date = CAST(:d AS DATE) AND c.model_version = """ + LATEST + """
        ORDER BY c.crash_probability DESC
        LIMIT :n
        """,
        {"d": d, "n": limit},
    )
    news = read_sql(NEWS_SQL, {"d": d})
    if not df.empty:
        df = df.merge(news, on="code", how="left") if not news.empty else df.assign(news_risk=None, news_count=0)
        df["news_count"] = df["news_count"].fillna(0).astype(int)
    base = read_sql("SELECT avg(crash_probability) m, count(*) n FROM classification_result "
                    "WHERE run_date = CAST(:d AS DATE) AND model_version = " + LATEST, {"d": d}).iloc[0]
    return {"date": d, "target_date": targets([d])[d],
            "mean_probability": None if pd.isna(base.m) else float(base.m), "n_stocks": int(base.n),
            "items": rows(df)}


@app.get("/api/stocks/{code}")
def stock(code: str, date: str | None = None):
    d = pick_date(date)
    info = read_sql("SELECT code, name, market FROM stock_master WHERE code = :c", {"c": code})
    if info.empty:
        raise HTTPException(404, f"종목 없음: {code}")
    prices = read_sql(
        "SELECT trade_date, close_price AS close, volume FROM price_daily WHERE code = :c "
        "AND trade_date <= CAST(:d AS DATE) ORDER BY trade_date DESC LIMIT 120", {"c": code, "d": d})
    history = read_sql(
        "SELECT DISTINCT ON (run_date) run_date, crash_probability FROM classification_result WHERE code = :c "
        "AND run_date <= CAST(:d AS DATE) ORDER BY run_date DESC, created_at DESC LIMIT 60", {"c": code, "d": d})
    shap = read_sql(
        """
        SELECT f.feature_name, f.shap_value, f.contribution_pct
        FROM feature_importance f JOIN classification_result c ON c.id = f.classification_id
        WHERE c.code = :c AND c.run_date = CAST(:d AS DATE) AND c.model_version = """ + LATEST + """
        ORDER BY f.contribution_pct DESC
        """, {"c": code, "d": d})
    forecast = read_sql(
        "SELECT model_name, p_crash, q05_ret_min, q10_ret, q50_ret, q90_ret, spread FROM forecast_feature "
        "WHERE code = :c AND base_date = CAST(:d AS DATE)", {"c": code, "d": d})
    decisions = read_sql(
        """
        SELECT a.run_date, a.prompt_version, a.judgment, a.model_probability, a.agent_probability, a.reasons,
               a.evidence -> 'key_evidence' AS key_evidence, a.evidence -> 'watch' AS watch,
               s.is_crash, s.min_return, s.correct
        FROM agent_decision a LEFT JOIN agent_score s ON s.decision_id = a.id
        WHERE a.code = :c AND a.run_date <= CAST(:d AS DATE)
        ORDER BY a.run_date DESC, a.prompt_version LIMIT 20
        """, {"c": code, "d": d})
    news = read_sql(
        "SELECT title, source, published, url, summary, risk_level, reason, cited FROM news_signal "
        "WHERE code = :c AND run_date = CAST(:d AS DATE) "
        "ORDER BY CASE risk_level WHEN '상' THEN 1 WHEN '중' THEN 2 ELSE 3 END, published DESC NULLS LAST",
        {"c": code, "d": d})
    if len(news):
        news["published"] = pd.to_datetime(news["published"]).dt.strftime("%Y-%m-%d")
    return {
        "date": d,
        "target_date": targets([d])[d],
        "code": code,
        "name": info["name"].iloc[0],
        "prices": rows(prices.iloc[::-1]),
        "probability_history": rows(history.iloc[::-1]),
        "shap": rows(shap),
        "forecast": rows(forecast),
        "decisions": rows(decisions),
        "news": rows(news),
    }


@app.get("/api/portfolio")
def portfolio(date: str | None = None):
    d = date
    if d is None:
        last = read_sql("SELECT max(run_date) d FROM portfolio_result")["d"].iloc[0]
        if last is None:
            raise HTTPException(404, "포트폴리오 결과가 없음")
        d = str(last)
    df = read_sql(
        "SELECT p.code, s.name, p.weight, p.expected_return, p.crash_probability, p.params "
        "FROM portfolio_result p JOIN stock_master s USING (code) WHERE p.run_date = CAST(:d AS DATE) "
        "ORDER BY p.weight DESC", {"d": d})
    rep = read_sql("SELECT summary, warnings FROM daily_report WHERE run_date = CAST(:d AS DATE)", {"d": d})
    return {
        "date": d,
        "items": rows(df.drop(columns=["params"])),
        "params": df["params"].iloc[0] if len(df) else None,
        "summary": rep["summary"].iloc[0] if len(rep) else "",
        "warnings": rep["warnings"].iloc[0] if len(rep) else [],
    }


class AdvisorRequest(BaseModel):
    message: str
    spec: dict | None = None     # 이전 조건 (이어서 고칠 때)
    date: str | None = None


@app.post("/api/advisor")
def advisor(req: AdvisorRequest):
    """포트폴리오 상담. 입력 문장 → 조건 해석 → 그날 급락 확률로 비중 계산 → 설명"""
    from ai.harness import advisor as adv

    msg = req.message.strip()
    if not msg:
        raise HTTPException(400, "내용을 입력해 주세요")
    try:
        return adv.advise(msg[:500], req.spec, req.date)
    except LookupError as e:
        raise HTTPException(404, str(e)) from e


@app.get("/api/agent/scores")
def agent_scores():
    """에이전트 채점 결과를 방식별(signal / search / full)로"""
    from ai.harness.scoring import score_frame, summarize_by_variant
    from ai.common.data import load_labels

    dec = read_sql("SELECT d.id, d.code, d.run_date, d.judgment, d.agent_probability, d.model_probability, d.prompt_version "
                   "FROM agent_decision d JOIN agent_score s ON s.decision_id = d.id")
    if dec.empty:
        return {"by_variant": [], "n": 0}
    table = summarize_by_variant(score_frame(dec, load_labels())).reset_index(names="prompt_version")
    return {"by_variant": rows(table), "n": int(len(dec))}


@app.get("/api/experiments")
def experiments():
    """models/experiments*.csv (train.py 결과표)"""
    out = {}
    for p in sorted((ROOT / "models").glob("experiments*.csv")):
        df = pd.read_csv(p, encoding="utf-8-sig").rename(columns={"Unnamed: 0": "model"})
        out[p.stem] = rows(df)
    meta = ROOT / "models" / "crash_lgbm.json"
    return {"tables": out, "model": json.loads(meta.read_text(encoding="utf-8")) if meta.exists() else None}


# 빌드된 화면이 있으면 같이 띄움
_dist = pathlib.Path(os.environ.get("FRONTEND_DIST", ROOT / "frontend" / "dist"))
if _dist.exists():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="frontend")
