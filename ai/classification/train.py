"""
급락 분류기 학습 + 기준 모델 비교

    python -m ai.classification.train
    python -m ai.classification.train --forecast chronos-2 --forecast chronos-2+cov

비교하는 것 (전부 같은 test 행에서 평가)
    vol_rule                20일 변동성 큰 순서 (학습 없음)
    logistic(tabular)       정형 피처 로지스틱 회귀
    lgbm(tabular)           정형 피처 LightGBM
    lgbm_weighted(tabular)  급락에 가중치를 준 LightGBM (불균형 처리 비교용)
    chronos[m]              Chronos p_crash 그대로 (학습 없음)
    lgbm(tabular+price)[m]  정형 + Chronos 가격 피처 LightGBM

    python -m ai.classification.train --label mkt     # 시장 대비 급락 기준으로 비교 (모델 저장 안 함)

결과표는 models/experiments.csv (mkt는 experiments_mkt.csv), 모델은 models/crash_lgbm.txt / .json
LightGBM 중 PR-AUC가 가장 높은 것을 저장 (Chronos 피처가 도움이 안 되면 정형 피처만 쓴 모델)
"""
from __future__ import annotations

import argparse
import datetime
import json

import numpy as np
import pandas as pd

from ai.classification.dataset import FEATURE_SETS, build_dataset
from ai.classification.evaluate import evaluate, results_table
from ai.classification.split import TRAIN_END_DATE, train_test_split_by_date
from ai.common.db import ROOT
from ai.labeling.build_crash_label import CRASH_WINDOW_DAYS

MODEL_DIR = ROOT / "models"
LGBM_PARAMS = {
    "objective": "binary",
    "learning_rate": 0.03,
    "num_leaves": 31,
    "min_data_in_leaf": 200,
    "feature_fraction": 0.8,
    "bagging_fraction": 0.8,
    "bagging_freq": 1,
    "lambda_l2": 1.0,
    "metric": "average_precision",
    "verbosity": -1,
    "seed": 42,
}


def _time_valid_split(train_df: pd.DataFrame, valid_frac: float = 0.2):
    dates = np.sort(train_df["base_date"].unique())
    cut = dates[int(len(dates) * (1 - valid_frac))]
    return train_df[train_df["base_date"] < cut], train_df[train_df["base_date"] >= cut]


def fit_lgbm(train_df: pd.DataFrame, features: list[str], params: dict | None = None, rounds: int = 2000):
    """학습 구간 마지막 20%를 검증으로 써서 early stopping. 반환: lightgbm.Booster"""
    import lightgbm as lgb

    tr, va = _time_valid_split(train_df)
    p = {**LGBM_PARAMS, **(params or {})}
    dtr = lgb.Dataset(tr[features], tr["is_crash"])
    dva = lgb.Dataset(va[features], va["is_crash"], reference=dtr)
    booster = lgb.train(p, dtr, rounds, valid_sets=[dva], callbacks=[lgb.early_stopping(100, verbose=False)])
    # 검증 구간까지 포함해 best_iteration 만큼 다시 학습
    full = lgb.Dataset(train_df[features], train_df["is_crash"])
    return lgb.train(p, full, max(booster.best_iteration, 50))


class Clip:
    """학습 데이터 1%/99% 분위수로 자름. 주가 피처는 꼬리가 길어서 로지스틱 회귀가 극단값에 끌려감"""

    def fit(self, X, y=None):
        X = np.asarray(X, dtype=float)
        self.lo_, self.hi_ = np.nanpercentile(X, 1, axis=0), np.nanpercentile(X, 99, axis=0)
        return self

    def transform(self, X):
        return np.clip(np.asarray(X, dtype=float), self.lo_, self.hi_)

    def get_params(self, deep=True):
        return {}

    def set_params(self, **params):
        return self


def fit_logistic(train_df: pd.DataFrame, features: list[str]):
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    model = make_pipeline(Clip(), SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(max_iter=2000, C=0.5))
    return model.fit(train_df[features].to_numpy(dtype=float), train_df["is_crash"])


def run_experiments(tabular: pd.DataFrame, labels: pd.DataFrame, forecasts: dict[str, pd.DataFrame],
                    train_end: str = TRAIN_END_DATE, k: int = 20, use_lgbm: bool = True):
    """반환: (결과표 DataFrame, 최종 모델 정보 dict | None)"""
    split = dict(train_end=train_end, embargo_days=CRASH_WINDOW_DAYS)
    base = build_dataset(tabular, labels)
    base_tr, base_te = train_test_split_by_date(base, **split)

    # 평가 행을 맞춘다: Chronos 피처가 있으면 그 날짜의 test 행만 쓴다
    eval_df = base_te.copy()
    for f in forecasts.values():
        eval_df = eval_df.merge(f[["code", "base_date"]], on=["code", "base_date"], how="inner")
    if eval_df.empty or base_tr.empty:
        raise ValueError(f"학습 {len(base_tr)}행, 평가 {len(eval_df)}행이라 실험을 못 함. "
                         "train_end 날짜와 Chronos 예측 기간(run_forecast --start/--end)이 맞는지 확인")
    print(f"train {len(base_tr):,}행 / 평가 {len(eval_df):,}행 (급락 비율 {eval_df['is_crash'].mean():.2%})")

    results, scores, best = {}, eval_df[["code", "base_date", "is_crash"]].copy(), None

    scores["vol_rule"] = eval_df["vol_20"]
    results["vol_rule"] = evaluate(scores, "vol_rule", k, is_probability=False)

    tab = FEATURE_SETS["tabular"]
    logit = fit_logistic(base_tr, tab)
    scores["logistic(tabular)"] = logit.predict_proba(eval_df[tab].to_numpy(dtype=float))[:, 1]
    results["logistic(tabular)"] = evaluate(scores, "logistic(tabular)", k)

    tab_model = None
    if use_lgbm:
        tab_model = fit_lgbm(base_tr, tab)
        scores["lgbm(tabular)"] = tab_model.predict(eval_df[tab])
        results["lgbm(tabular)"] = evaluate(scores, "lgbm(tabular)", k)
        # 불균형 처리 비교: 급락(양성)에 가중치를 줘서 학습. 확률이 실제보다 크게 나와서 최종 모델 후보에서는 뺌
        pos = float(base_tr["is_crash"].mean())
        bal = fit_lgbm(base_tr, tab, {"scale_pos_weight": (1 - pos) / max(pos, 1e-6)})
        scores["lgbm_weighted(tabular)"] = bal.predict(eval_df[tab])
        results["lgbm_weighted(tabular)"] = evaluate(scores, "lgbm_weighted(tabular)", k)
        # Chronos 피처를 넣어도 PR-AUC가 안 오르면 정형 피처 모델을 최종으로 씀
        best = {"booster": tab_model, "features": tab, "forecast_model": None, "metrics": results["lgbm(tabular)"]}

    for name, f in forecasts.items():
        ds = build_dataset(tabular, labels, f)
        tr, te = train_test_split_by_date(ds, **split)
        te = eval_df[["code", "base_date"]].merge(te, on=["code", "base_date"], how="left")
        key = f"chronos[{name}]"
        scores[key] = te["p_crash"].to_numpy()
        results[key] = evaluate(scores, key, k)
        if use_lgbm:
            feats = FEATURE_SETS["tabular+price"]
            m = fit_lgbm(tr, feats)
            key = f"lgbm(tabular+price)[{name}]"
            scores[key] = m.predict(te[feats])
            results[key] = evaluate(scores, key, k)
            if results[key]["pr_auc"] > best["metrics"]["pr_auc"]:
                best = {"booster": m, "features": feats, "forecast_model": name, "metrics": results[key]}

    return results_table(results), best


def save_model(best: dict, train_end: str) -> str:
    MODEL_DIR.mkdir(exist_ok=True)
    version = f"lgbm-{datetime.date.today():%Y%m%d}"
    best["booster"].save_model(str(MODEL_DIR / "crash_lgbm.txt"))
    meta = {
        "version": version,
        "features": best["features"],
        "forecast_model": best["forecast_model"],
        "train_end": train_end,
        "metrics": best["metrics"],
        "trained_at": datetime.datetime.now().isoformat(timespec="seconds"),
    }
    (MODEL_DIR / "crash_lgbm.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return version


def main():
    from ai.common.data import load_forecast_features, load_index, load_labels, load_price_panel
    from ai.features.tabular import build_tabular_features

    ap = argparse.ArgumentParser()
    ap.add_argument("--forecast", action="append", default=None,
                    help="비교할 forecast_feature.model_name (여러 번 지정 가능)")
    ap.add_argument("--train-end", default=TRAIN_END_DATE)
    ap.add_argument("--k", type=int, default=20)
    ap.add_argument("--label", default="abs", choices=["abs", "mkt"], help="급락 기준: abs(-10%%) / mkt(시장 대비 -10%%p)")
    ap.add_argument("--refit-all", action="store_true",
                    help="평가가 끝난 뒤 test 구간까지 포함한 전체 데이터로 최종 모델을 다시 학습 (운영용)")
    args = ap.parse_args()

    panel, index_df = load_price_panel(), load_index()
    tabular = build_tabular_features(panel, index_df)
    labels = load_labels(label_type=args.label)
    print(f"급락 기준: {args.label}")
    names = args.forecast or ["chronos-2", "chronos-2+cov"]
    forecasts = {n: load_forecast_features(n) for n in names}
    forecasts = {n: f for n, f in forecasts.items() if len(f)}
    if not forecasts:
        print("forecast_feature가 비어 있어 Chronos 없이 정형 피처 실험만 합니다.")

    table, best = run_experiments(tabular, labels, forecasts, args.train_end, args.k)
    print(table.to_string())
    MODEL_DIR.mkdir(exist_ok=True)
    suffix = "" if args.label == "abs" else f"_{args.label}"
    table.to_csv(MODEL_DIR / f"experiments{suffix}.csv", encoding="utf-8-sig")
    if args.label != "abs":
        print("mkt 기준은 비교용이라 운영 모델(crash_lgbm.txt)은 저장 안 함")
        return
    if best and best.get("booster") is not None:
        if args.refit_all:
            ds = build_dataset(tabular, labels, forecasts.get(best["forecast_model"]))
            best["booster"] = fit_lgbm(ds, best["features"])
            print(f"전체 {len(ds):,}행으로 다시 학습")
        print("최종 모델 저장:", save_model(best, args.train_end), "| forecast:", best["forecast_model"])


if __name__ == "__main__":
    main()
