"""일일 업데이트 전용 KRX 일괄 수집기."""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import pandas as pd

from ai.common.db import read_sql, upsert_rows
from ai.ingestion.pykrx_market import fetch_index, _f
from ai.ingestion.run_ingest import load_codes
from pykrx import stock


def fetch_foreign_total(date):
    parts = []

    for investor in ["외국인", "기타외국인"]:
        df = stock.get_market_net_purchases_of_equities(
            date, date, "KOSPI", investor
        )

        if df.empty or "순매수거래대금" not in df.columns:
            raise ValueError(f"{investor} 조회 실패")

        parts.append(df["순매수거래대금"])

    return parts[0].add(
        parts[1], fill_value=0
    ).to_frame("순매수거래대금")


def fetch_bulk(date):
    result = pd.DataFrame()

    requests = [
        (
            "시가총액",
            lambda: stock.get_market_cap_by_ticker(
                date, market="KOSPI"
            ),
            {
                "시가총액": "market_cap",
                "거래대금": "trading_value",
            },
        ),
        (
            "외국인",
            lambda: fetch_foreign_total(date),
            {"순매수거래대금": "foreign_net_buy"},
        ),
        (
            "기관",
            lambda: stock.get_market_net_purchases_of_equities(
                date, date, "KOSPI", "기관합계"
            ),
            {"순매수거래대금": "inst_net_buy"},
        ),
    ]

    for name, fn, columns in requests:
        started = time.monotonic()

        try:
            df = fn()

            if df.empty or not set(columns).issubset(df.columns):
                raise ValueError("빈 응답 또는 컬럼 누락")

            df = df[list(columns)].rename(columns=columns)
            df.index = df.index.astype(str).str.zfill(6)
            df = df[~df.index.duplicated(keep="last")]

            result = pd.concat([result, df], axis=1)

            print(
                f"  {date} {name}: {len(df)}종목 "
                f"({time.monotonic() - started:.2f}초)",
                flush=True,
            )

        except Exception as e:
            print(f"[warn] {date} {name}: {e}", flush=True)

        time.sleep(0.3)

    return result


def run(start, end, limit=None):

    codes = list(dict.fromkeys(
        str(s["code"]).zfill(6) for s in load_codes()
    ))

    if limit:
        codes = codes[:limit]

    approved_close_fixes = set()

    approval_path = Path("logs/close_mismatch_analysis.json")
    if approval_path.exists():
        approval = json.loads(approval_path.read_text())
        approved_close_fixes = set(
            approval.get("close_only_candidates", [])
        )

    started = time.monotonic()

    print(f"수집 대상: {len(codes)}종목", flush=True)

    index_rows = fetch_index(start, end)

    if not index_rows:
        raise RuntimeError("KOSPI 거래일 조회 실패")

    upsert_rows(
        "index_daily",
        index_rows,
        ["index_code", "trade_date"],
    )

    dates = sorted({
        pd.Timestamp(r["trade_date"]).strftime("%Y%m%d")
        for r in index_rows
    })

    print(f"대상 거래일: {len(dates)}일", flush=True)

    print("\n=== KRX 일괄 수집 ===", flush=True)

    bulk = {date: fetch_bulk(date) for date in dates}

    stored = read_sql(
        """
        SELECT code, trade_date, close_price
        FROM price_daily
        WHERE trade_date BETWEEN CAST(:s AS DATE)
                             AND CAST(:e AS DATE)
        """,
        {
            "s": pd.Timestamp(start).date(),
            "e": pd.Timestamp(end).date(),
        },
    )

    old_closes = {}

    for r in stored.itertuples():
        if pd.notna(r.close_price):
            old_closes[
                (str(r.code), pd.Timestamp(r.trade_date).date())
            ] = float(r.close_price)

    print("\n=== 수정주가 수집 ===", flush=True)

    total = 0
    failed = []
    mismatched = []

    for i, code in enumerate(codes, 1):

        try:
            df = stock.get_market_ohlcv(
                start, end, code, adjusted=True
            )

            required = {"시가", "고가", "저가", "종가", "거래량"}

            if df.empty or not required.issubset(df.columns):
                raise ValueError("수정주가 응답 없음")

            rows = []
            mismatch = False

            for date, r in df.iterrows():

                day = pd.Timestamp(date).date()
                key = pd.Timestamp(date).strftime("%Y%m%d")
                close = _f(r.get("종가"))

                if key not in bulk or not close:
                    continue

                old = old_closes.get((code, day))

                if old and abs(close / old - 1) > 0.005:
                    if (
                        code in approved_close_fixes
                        and key == "20261125"
                    ):
                        pass
                    else:
                        mismatch = True
                        break

                market = bulk[key]

                extra = (
                    market.loc[code].to_dict()
                    if code in market.index
                    else {}
                )

                volume = _f(r.get("거래량"))

                rows.append({
                    "code": code,
                    "trade_date": day,
                    "open_price": _f(r.get("시가")),
                    "high_price": _f(r.get("고가")),
                    "low_price": _f(r.get("저가")),
                    "close_price": close,
                    "volume": int(volume) if volume is not None else None,
                    "market_cap": _f(extra.get("market_cap")),
                    "trading_value": _f(extra.get("trading_value")),
                    "foreign_net_buy": _f(extra.get("foreign_net_buy")),
                    "inst_net_buy": _f(extra.get("inst_net_buy")),
                })

            if mismatch:
                mismatched.append(code)
                print(
                    f"[review] {code}: 수정주가 불일치",
                    flush=True,
                )

            elif rows:
                total += upsert_rows(
                    "price_daily",
                    rows,
                    ["code", "trade_date"],
                )

            else:
                failed.append(code)

        except Exception as e:
            failed.append(code)
            print(f"[warn] {code}: {e}", flush=True)

        if i % 10 == 0 or i == len(codes):
            elapsed = time.monotonic() - started
            print(
                f"[{i}/{len(codes)}] "
                f"{i / len(codes):.1%} | "
                f"저장 {total}행 | "
                f"실패 {len(failed)} | "
                f"검토 {len(mismatched)} | "
                f"{elapsed:.1f}초",
                flush=True,
            )

        time.sleep(0.3)

    report = {
        "start": start,
        "end": end,
        "target_stocks": len(codes),
        "processed_rows": total,
        "failed": failed,
        "adjusted_mismatch": mismatched,
        "elapsed_seconds": round(
            time.monotonic() - started, 2
        ),
    }

    path = Path(f"logs/daily_market_{end}.json")
    path.parent.mkdir(parents=True, exist_ok=True)

    path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("\n=== 수집 결과 ===")
    print(json.dumps(report, ensure_ascii=False, indent=2))

    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument("--limit", type=int)

    args = parser.parse_args()

    run(args.start, args.end, args.limit)
