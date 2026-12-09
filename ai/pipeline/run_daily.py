"""
매일 돌리는 전체 파이프라인. 전날 장 마감 데이터로 다음 거래일을 예측함

    python -m ai.pipeline.run_daily                       (06시에 돌리면 어제 종가 기준 → 오늘 예측)
    python -m ai.pipeline.run_daily --date 2026-12-07     (12월 7일 종가 기준 → 12월 8일 예측)
    python -m ai.pipeline.run_daily --date 2026-11-20 --skip-ingest --no-llm

1 수집, 2 라벨 갱신, 3 지난 판단 채점, 4 Chronos-2, 5 분류기,
6 에이전트 검토 (위험 상위 + 추천 후보), 7 포트폴리오
"""
from __future__ import annotations

import argparse
import json
import os

import pandas as pd

from ai.common.db import ROOT

REPORT_DIR = ROOT / "data" / "reports"


def step(msg: str):
    print(f"\n=== {msg}")


def run(date: str | None = None, skip_ingest=False, ingest_days=10, top_k=10, n_candidates=60, use_llm=True,
        chronos_model_id="amazon/chronos-2", agent_variant="full"):
    """agent_variant: full / search / signal / all (all은 같은 종목을 세 방식으로 다 돌려서 비교용으로 저장)"""
    from ai.classification import predict
    from ai.common.data import load_forecast_features, load_index, load_price_panel, load_stock_names
    from ai.common.db import execute, upsert_rows
    from ai.forecasting import run_forecast
    from ai.harness import scoring
    from ai.harness.tools import MarketSnapshot
    from ai.labeling.build_crash_label import build_labels_panel, save_labels
    from ai.common.trading_days import default_base_date, label, next_trading_day
    from ai.optimization.portfolio import PortfolioParams, params_dict, recommend

    d = pd.Timestamp(date or default_base_date())
    target = next_trading_day(d)
    print(f"{label(d)} 장 마감 기준 → {label(target)} 예측")
    if not skip_ingest and date is None:

        step("0. 신규 상장 종목 갱신")

        try:
            from ai.ingestion import stock_master_update

            stock_master_update.run(
                date=d.strftime("%Y%m%d"),
                apply=True,
            )

        except Exception as e:
            print(
                f"[warn] Stock master update failed: "
                f"{type(e).__name__}: {e}"
            )

    if not skip_ingest:
        step("1. 수집")
        from ai.ingestion import pykrx_market
        from ai.ingestion.run_ingest import load_codes
        start = (d - pd.Timedelta(days=ingest_days)).strftime("%Y%m%d")
        if os.environ.get("DAILY_INGEST_MODE") == "fast":
            from ai.ingestion import daily_market
            daily_market.run(start, d.strftime("%Y%m%d"))
        else:
            pykrx_market.fetch_all([s["code"] for s in load_codes()], start, d.strftime("%Y%m%d"))

    if (
        not skip_ingest
        and use_llm
        and date is None
        and os.environ.get("AUTO_THEME_UPDATE", "1") == "1"
    ):
        step("1-1. 기업 사업 정보 및 테마 갱신")

        try:
            from ai.ingestion import theme_refresh

            theme_refresh.run(limit=50)

        except Exception as e:
            print(
                f"[warn] Theme refresh failed: "
                f"{type(e).__name__}"
            )

    step("2. 라벨 갱신")
    recent = load_price_panel(start=(d - pd.Timedelta(days=40)).date().isoformat(), end=d.date().isoformat())
    recent_idx = load_index(start=(d - pd.Timedelta(days=40)).date().isoformat(), end=d.date().isoformat())
    n = save_labels(build_labels_panel(recent)) + save_labels(build_labels_panel(recent, index_df=recent_idx))
    print(f"label_crash {n}행 (abs + mkt)")

    step("3. 지난 판단 채점")
    scoring.run()

    step("4. Chronos-2 예측")
    booster, meta = predict.load_model()
    fm = meta.get("forecast_model")
    if fm:
        run_forecast.run(date=d.date().isoformat(), use_covariates="+cov" in fm,
                         tag=fm.split(":", 1)[1] if ":" in fm else None, model_id=chronos_model_id)
    else:
        print("분류기가 Chronos 피처를 쓰지 않아 건너뜀")

    step("5. 급락 분류기")
    scored = predict.run(d.date().isoformat())
    if scored.empty:
        print("오늘 데이터가 없습니다 (휴장일이거나 수집 전).")
        return None

    snap = MarketSnapshot(
        run_date=d,
        scores=scored[["code", "crash_probability", "top_features"]],
        tabular=scored,
        forecast=load_forecast_features(fm, d.date().isoformat()) if fm else None,
        names=load_stock_names(),
        base_rate=meta.get("metrics", {}).get("base_rate"),
    )

    # 포트폴리오 후보: 유동성 상위 종목 (거래대금이 너무 작은 종목 제외)
    price_hist = load_price_panel(start=(d - pd.Timedelta(days=120)).date().isoformat(), end=d.date().isoformat())
    pool = scored.nlargest(n_candidates, "log_trading_value_20")[["code", "crash_probability"]].copy()
    if snap.forecast is not None and len(snap.forecast):
        pool = pool.merge(snap.forecast[["code", "q50_ret"]], on="code", how="left")
    adjusted: dict[str, float] = {}
    params = PortfolioParams()

    def portfolio_fn(overrides: dict) -> list[dict]:
        p = PortfolioParams(**{**params_dict(params), **overrides})
        c = pool.copy()
        c["crash_probability"] = [adjusted.get(code, prob) for code, prob in zip(c["code"], c["crash_probability"])]
        out = recommend(c, price_hist, p)
        out["name"] = out["code"].map(snap.names)
        return out.round(5).to_dict(orient="records")

    decisions = []
    if use_llm:
        step("6. 하네스 에이전트 검토")
        from ai.harness.agent import HarnessAgent
        from ai.harness.llm import OpenAILLM
        from ai.harness.memory import recall, save_decision
        from ai.harness.tools import Toolbox
        from ai.ingestion.opendart_filing import fetch_disclosures
        from ai.ingestion.web_news import NewsCache

        news = NewsCache(d.date(), snap.names) if os.environ.get("NEWS_PROVIDER", "openai") != "off" else None
        tb = Toolbox(
            snapshot=snap,
            news_fn=news.get if news else None,
            disclosure_fn=fetch_disclosures,
            memory_fn=lambda code, n: recall(code, n, before=d),
            portfolio_fn=portfolio_fn,
        )
        llm = OpenAILLM()
        variants = ["signal", "search", "full"] if agent_variant == "all" else [agent_variant]
        main_variant = "full" if agent_variant == "all" else agent_variant
        agents = {v: HarnessAgent(llm, tb, variant=v) for v in variants}
        agent = agents[main_variant]
        prelim = pd.DataFrame(portfolio_fn({}))
        targets = list(dict.fromkeys(list(scored["code"].head(top_k)) + list(prelim["code"].head(top_k))))
        for code in targets:
            for v, ag in agents.items():
                dec = ag.review_stock(code)
                save_decision(dec)
                print(f"  [{v}] {code} {snap.names.get(code, ''):<12} model {dec['model_probability']:.3f} "
                      f"→ agent {dec['agent_probability']:.3f} [{dec['judgment']}]")
                if v == main_variant:  # 포트폴리오에는 기본 방식 판단만 반영
                    adjusted[code] = dec["agent_probability"]
                    decisions.append(dec)
        if news:  # signal 방식만 돌려서 검색을 안 한 종목도 화면에 뉴스 등급이 나오게
            for code in targets:
                news.get(code)
            print(f"  뉴스 검색 {len(news.cache)}종목")
        step("7. 포트폴리오 (에이전트 검토)")
        port = agent.review_portfolio(decisions)
    else:
        step("7. 포트폴리오 (LLM 없이)")
        port = {"summary": "", "warnings": [], "weights": portfolio_fn({})}

    weights = port.get("weights") or portfolio_fn({})
    rows = [{"run_date": d.date(), "code": w["code"], "weight": w["weight"], "expected_return": w.get("expected_return"),
             "crash_probability": w.get("crash_probability"), "params": params_dict(params)} for w in weights]
    execute("DELETE FROM portfolio_result WHERE run_date = :d", {"d": d.date()})  # 다시 돌릴 때 예전 비중 제거
    upsert_rows("portfolio_result", rows, ["run_date", "code"])
    for w in weights[:15]:
        print(f"  {w['code']} {w.get('name') or '':<12} {w['weight']:.1%}  (급락 {w['crash_probability']:.3f})")
    if port.get("summary"):
        print("\n추천 사유:", port["summary"])

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    report = {
        "run_date": str(d.date()),
        "target_date": str(target),
        "model_version": meta["version"],
        "top_risk": scored.head(20)[["code", "crash_probability"]].assign(name=lambda x: x["code"].map(snap.names)).to_dict(orient="records"),
        "decisions": [{k: v for k, v in x.items() if k != "evidence"} for x in decisions],
        "portfolio": port,
    }
    path = REPORT_DIR / f"{d.date()}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    upsert_rows("daily_report", [{
        "run_date": d.date(), "model_version": meta["version"], "summary": port.get("summary") or "",
        "warnings": port.get("warnings") or [], "report": json.loads(json.dumps(report, default=str)),
    }], ["run_date"])
    print(f"\n리포트: {path}")
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="기준일 YYYY-MM-DD (이날 종가로 다음 거래일 예측). 비우면 18시 전엔 어제, 후엔 오늘")
    ap.add_argument("--skip-ingest", action="store_true")
    ap.add_argument("--ingest-days", type=int, default=10)
    ap.add_argument("--top-k", type=int, default=10, help="에이전트가 검토할 위험 상위·추천 상위 종목 수")
    ap.add_argument("--no-llm", action="store_true", help="에이전트 없이 분류기+최적화만")
    ap.add_argument("--chronos-model-id", default="amazon/chronos-2", help="추가 학습한 모델이면 그 폴더 경로")
    ap.add_argument("--agent-variant", default="full", choices=["full", "search", "signal", "all"],
                    help="에이전트 비교: signal(분류기 결과만) / search(+뉴스·공시) / full(+스킬·메모리) / all(셋 다)")
    args = ap.parse_args()
    run(args.date, args.skip_ingest, args.ingest_days, args.top_k, use_llm=not args.no_llm,
        chronos_model_id=args.chronos_model_id, agent_variant=args.agent_variant)


if __name__ == "__main__":
    main()
