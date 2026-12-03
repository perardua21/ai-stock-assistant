"""
급락 라벨 (label_crash)

abs: 기준일 종가 대비 다음 5거래일 중 하루라도 종가가 -10% 이하면 급락
mkt: 같은 기간 KOSPI 수익률보다 10%p 이상 더 떨어지면 급락 (시장 전체 하락 제외)
기준일 뒤 가격을 봐야 하는 값이라 피처 코드(ai/features)랑 파일을 나눠 둠.

    python -m ai.labeling.build_crash_label
"""
from __future__ import annotations

import numpy as np
import pandas as pd

CRASH_WINDOW_DAYS = 5
CRASH_THRESHOLD = -0.10


def build_crash_label(
    price_df: pd.DataFrame,
    window: int = CRASH_WINDOW_DAYS,
    threshold: float = CRASH_THRESHOLD,
) -> pd.DataFrame:
    """
    price_df: 종목 1개의 일별 시세 ['trade_date', 'close'], trade_date 오름차순.
              'mkt_close'(같은 날 KOSPI 종가) 컬럼이 있으면 시장 대비 기준(mkt)으로 계산.
    반환: 기준일별 1행 ['base_date', 'horizon_days', 'threshold', 'is_crash', 'min_return'].
          mkt 기준이면 min_return은 (종목 수익률 - 지수 수익률)의 최솟값.

    마지막 window일은 미래 데이터가 모자라서 라벨을 못 만드니 버린다.
    """
    df = price_df.sort_values("trade_date").reset_index(drop=True)
    closes = df["close"].to_numpy(dtype=float)
    n = len(df)
    if n <= window:
        return pd.DataFrame(columns=["base_date", "horizon_days", "threshold", "is_crash", "min_return"])

    # i+1 ~ i+window 날의 기준일 대비 수익률
    future = np.lib.stride_tricks.sliding_window_view(closes[1:], window)  # (n-window, window)
    rets = future / closes[: n - window, None] - 1.0
    if "mkt_close" in df:
        m = df["mkt_close"].to_numpy(dtype=float)
        mf = np.lib.stride_tricks.sliding_window_view(m[1:], window)
        rets = rets - (mf / m[: n - window, None] - 1.0)  # 시장보다 얼마나 더 떨어졌나
    min_return = rets.min(axis=1)

    return pd.DataFrame({
        "base_date": df["trade_date"].iloc[: n - window].to_numpy(),
        "horizon_days": window,
        "threshold": threshold,
        "is_crash": min_return <= threshold,
        "min_return": min_return,
    })


def build_labels_panel(panel: pd.DataFrame, window: int = CRASH_WINDOW_DAYS, threshold: float = CRASH_THRESHOLD,
                       index_df: pd.DataFrame | None = None) -> pd.DataFrame:
    """전 종목 panel ['code', 'trade_date', 'close'] → 라벨 (code, label_type 컬럼 포함).
    index_df(KOSPI)를 주면 시장 대비 기준(mkt), 안 주면 절대 기준(abs)."""
    label_type = "abs"
    if index_df is not None:
        label_type = "mkt"
        panel = panel.merge(index_df[["trade_date", "close"]].rename(columns={"close": "mkt_close"}),
                            on="trade_date", how="inner")
    cols = ["trade_date", "close"] + (["mkt_close"] if label_type == "mkt" else [])
    out = []
    for code, g in panel.groupby("code", sort=False):
        lab = build_crash_label(g[cols], window, threshold)
        if len(lab):
            lab.insert(0, "code", code)
            out.append(lab)
    if not out:
        return pd.DataFrame()
    labels = pd.concat(out, ignore_index=True)
    labels["label_type"] = label_type
    return labels


LABEL_KEYS = ["code", "base_date", "horizon_days", "label_type"]


def save_labels(labels: pd.DataFrame) -> int:
    from ai.common.db import upsert_rows

    if labels.empty:
        return 0
    labels = labels.copy()
    labels["base_date"] = pd.to_datetime(labels["base_date"]).dt.date
    return upsert_rows("label_crash", labels.to_dict(orient="records"), LABEL_KEYS)


def main():
    from ai.common.data import load_index, load_price_panel

    panel = load_price_panel()
    for name, idx in (("abs", None), ("mkt", load_index())):
        labels = build_labels_panel(panel, index_df=idx)
        n = save_labels(labels)
        rate = labels["is_crash"].mean() if len(labels) else 0
        print(f"label_crash [{name}] {n}행 저장, 급락 비율 {rate:.2%}")


if __name__ == "__main__":
    main()
