"""
DB에서 pandas로 읽어오는 함수들. 컬럼 이름은 여기서 맞춰 둠

price panel: code, trade_date, open, high, low, close, volume,
             trading_value, market_cap, foreign_net_buy, inst_net_buy
index: trade_date, close
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ai.common.db import read_sql

KOSPI_INDEX_CODE = "1001"


def is_common_stock(code: str) -> bool:
    """보통주만. 우선주는 종목코드 끝자리가 0이 아님 (005935, 33637L 등).
    우선주는 거래가 적고 가격이 튀는 경우가 많아서 (품질 플래그 9건 중 3건) 뺌"""
    return str(code)[-1] == "0"


def load_price_panel(start: str | None = None, end: str | None = None, codes: list[str] | None = None,
                     common_only: bool = True) -> pd.DataFrame:
    sql = """
        SELECT code, trade_date,
               open_price AS open, high_price AS high, low_price AS low, close_price AS close,
               volume, trading_value, market_cap, foreign_net_buy, inst_net_buy
        FROM price_daily
        WHERE (:start IS NULL OR trade_date >= CAST(:start AS DATE))
          AND (:end IS NULL OR trade_date <= CAST(:end AS DATE))
    """
    params = {"start": start, "end": end}
    if codes:
        sql += " AND code = ANY(:codes)"
        params["codes"] = list(codes)
    df = read_sql(sql + " ORDER BY code, trade_date", params)
    if common_only:
        df = df[df["code"].map(is_common_stock)]
    return normalize_panel(df)


def normalize_panel(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    num = ["open", "high", "low", "close", "volume", "trading_value", "market_cap", "foreign_net_buy", "inst_net_buy"]
    for c in num:
        if c not in df.columns:
            df[c] = np.nan
        df[c] = pd.to_numeric(df[c], errors="coerce").astype("float64")
    # 거래대금이 비어 있으면 종가×거래량으로 근사
    df["trading_value"] = df["trading_value"].fillna(df["close"] * df["volume"])
    return df.sort_values(["code", "trade_date"]).reset_index(drop=True)


def load_index(start: str | None = None, end: str | None = None, index_code: str = KOSPI_INDEX_CODE) -> pd.DataFrame:
    df = read_sql(
        """
        SELECT trade_date, close_price AS close
        FROM index_daily
        WHERE index_code = :ic
          AND (:start IS NULL OR trade_date >= CAST(:start AS DATE))
          AND (:end IS NULL OR trade_date <= CAST(:end AS DATE))
        ORDER BY trade_date
        """,
        {"ic": index_code, "start": start, "end": end},
    )
    df["trade_date"] = pd.to_datetime(df["trade_date"])
    df["close"] = df["close"].astype("float64")
    return df


def load_labels(horizon: int = 5, exclude_flagged: bool = True, label_type: str = "abs") -> pd.DataFrame:
    """label_type: abs(절대 -10%) / mkt(시장 대비 -10%p)
    exclude_flagged: label_quality_flags에 있는 라벨은 뺌 (review_status가 keep인 것만 남김)"""
    sql = ("SELECT l.code, l.base_date, l.is_crash, l.min_return FROM label_crash l "
           "WHERE l.horizon_days = :h AND l.label_type = :t")
    if exclude_flagged and has_table("label_quality_flags"):
        sql += (" AND NOT EXISTS (SELECT 1 FROM label_quality_flags f WHERE f.code = l.code"
                " AND f.base_date = l.base_date AND f.review_status <> 'keep')")
    df = read_sql(sql, {"h": horizon, "t": label_type})
    df["base_date"] = pd.to_datetime(df["base_date"])
    return df


def load_forecast_features(model_name: str, date: str | None = None) -> pd.DataFrame:
    sql = "SELECT * FROM forecast_feature WHERE model_name = :m"
    if date:
        sql += " AND base_date = CAST(:d AS DATE)"
    df = read_sql(sql, {"m": model_name, "d": date})
    df["base_date"] = pd.to_datetime(df["base_date"])
    return df.drop(columns=["created_at", "raw_quantiles"], errors="ignore")


def has_table(name: str) -> bool:
    df = read_sql("SELECT to_regclass(:n) IS NOT NULL AS ok", {"n": f"public.{name}"})
    return bool(df["ok"].iloc[0])


def load_stock_names() -> dict[str, str]:
    df = read_sql("SELECT code, name FROM stock_master")
    return dict(zip(df["code"], df["name"]))
