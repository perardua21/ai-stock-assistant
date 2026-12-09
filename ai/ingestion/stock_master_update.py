"""KRX 신규 상장 종목 자동 등록."""

from __future__ import annotations

import argparse
import datetime as dt
import re

from ai.common.db import read_sql, get_engine
from sqlalchemy import text


def run(date=None, apply=False):

    from pykrx import stock

    if date is None:
        date = stock.get_nearest_business_day_in_a_week()

    date = str(date).replace("-", "")

    codes = sorted(set(
        str(code)
        for code in stock.get_market_ticker_list(
            date,
            market="KOSPI",
        )
    ))

    if len(codes) < 500:
        raise RuntimeError(
            f"KRX 종목 목록 불완전: {len(codes)}개"
        )

    if any(
        not re.fullmatch(r"[0-9A-Z]{6}", code)
        for code in codes
    ):
        raise RuntimeError("잘못된 종목코드 발견")

    existing = {
        str(row["code"]): row["name"]
        for row in read_sql("""
            SELECT code, name
            FROM stock_master
        """).to_dict(orient="records")
    }

    new_codes = [
        code for code in codes
        if code not in existing
    ]

    print("KRX 기준일:", date)
    print("현재 KRX 종목:", len(codes))
    print("기존 DB 종목:", len(existing))
    print("신규 종목:", len(new_codes))

    rows = []

    for code in new_codes:

        name = stock.get_market_ticker_name(code)

        if not isinstance(name, str) or not name.strip():
            print(f"[warn] {code}: 종목명 조회 실패")
            continue

        rows.append({
            "code": code,
            "name": name.strip(),
            "market": "KOSPI",
        })

        print(code, name)

    if apply and rows:

        with get_engine().begin() as conn:

            conn.execute(text("""
                INSERT INTO stock_master (
                    code, name, market,
                    is_active, updated_at
                )
                VALUES (
                    :code, :name, :market,
                    TRUE, now()
                )
                ON CONFLICT (code) DO NOTHING
            """), rows)

        print("신규 종목 등록 처리:", len(rows))

    elif not apply:
        print("Preview only: DB not changed")

    if apply and rows:

        try:
            from ai.ingestion.opendart_filing import corp_code_of
            from ai.ingestion.business import run as collect_business
            from ai.common.data import is_common_stock

            common_codes = [
                r["code"] for r in rows
                if is_common_stock(r["code"])
            ]

            if common_codes:

                corp_code_of(
                    common_codes[0],
                    refresh=True,
                )

                print("신규 종목 사업보고서 수집")

                collect_business(
                    common_codes,
                    as_of=dt.datetime.strptime(
                        date, "%Y%m%d"
                    ).date().isoformat(),
                )

        except Exception as e:
            print(
                f"[warn] 신규 종목 사업보고서 수집 실패: "
                f"{type(e).__name__}: {e}"
            )

    return {
        "krx_count": len(codes),
        "new_codes": [r["code"] for r in rows],
    }


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument("--date")
    parser.add_argument(
        "--apply",
        action="store_true",
    )

    args = parser.parse_args()

    print(run(
        date=args.date,
        apply=args.apply,
    ))


if __name__ == "__main__":
    main()
