"""신규 사업보고서 자동 감지 및 갱신."""

from __future__ import annotations

import argparse
import datetime as dt
import os

from ai.common.db import read_sql
from ai.ingestion.business import collect
from ai.ingestion.opendart_filing import _BASE
from ai.ingestion.common.client import request_json


def fetch_recent_reports(start, end):

    reports = []
    page = 1

    while True:

        response = request_json(
            "GET",
            f"{_BASE}/list.json",
            params={
                "crtfc_key": os.environ["OPENDART_API_KEY"],
                "bgn_de": start.strftime("%Y%m%d"),
                "end_de": end.strftime("%Y%m%d"),
                "pblntf_ty": "A",
                "corp_cls": "Y",
                "sort": "date",
                "sort_mth": "desc",
                "page_count": 100,
                "page_no": page,
            },
        )

        status = response.get("status")

        if status == "013":
            break

        if status != "000":
            raise RuntimeError(
                f"OpenDART list failed: {status}"
            )

        for item in response.get("list", []):

            name = item.get("report_nm", "")

            if any(
                keyword in name
                for keyword in (
                    "사업보고서",
                    "반기보고서",
                    "분기보고서",
                )
            ):
                reports.append(item)

        if page >= int(response.get("total_page", 1)):
            break

        page += 1

    print("공시 목록 조회 페이지:", page)

    return reports


def find_updates(reports):

    from ai.common.data import (
        load_stock_names,
        is_common_stock,
    )

    universe = {
        code for code in load_stock_names()
        if is_common_stock(code)
    }

    existing = {
        row["code"]: str(row["rcept_no"])
        for row in read_sql("""
            SELECT code, rcept_no
            FROM stock_business
        """).to_dict(orient="records")
    }

    latest = {}

    for report in reports:

        code = str(
            report.get("stock_code") or ""
        ).strip()

        if code not in universe:
            continue

        receipt = str(report["rcept_no"])

        if (
            code not in latest
            or receipt > str(latest[code]["rcept_no"])
        ):
            latest[code] = report

    updates = []

    for code, report in latest.items():

        receipt = str(report["rcept_no"])
        previous = existing.get(code, "")

        if receipt > previous:

            updates.append({
                "code": code,
                "rcept_no": receipt,
                "report_name": report["report_nm"],
                "previous": previous,
                "corp_code": report["corp_code"],
                "submitted_at": dt.datetime.strptime(
                    report["rcept_dt"], "%Y%m%d"
                ).date(),
            })

    return sorted(
        updates,
        key=lambda x: x["code"]
    )


def run(days=30, as_of=None, apply=False):

    if not 1 <= days <= 60:
        raise ValueError("days must be between 1 and 60")

    end = (
        dt.date.fromisoformat(as_of)
        if as_of
        else dt.date.today()
    )

    start = end - dt.timedelta(days=days - 1)

    print("조회 기간:", start, "~", end)

    reports = fetch_recent_reports(start, end)

    print("전체 정기보고서:", len(reports))

    updates = find_updates(reports)

    print("신규 갱신 대상:", len(updates))

    counts = {}

    for item in updates:

        code = item["code"]

        print(
            code,
            item["previous"] or "미수집",
            "->",
            item["rcept_no"],
            item["report_name"],
        )

        if not apply:
            continue

        try:

            report = {
                "code": code,
                "corp_code": item["corp_code"],
                "rcept_no": item["rcept_no"],
                "report_name": item["report_name"],
                "submitted_at": item["submitted_at"],
                "source_url": (
                    "https://dart.fss.or.kr/dsaf001/main.do"
                    f"?rcpNo={item['rcept_no']}"
                ),
            }

            status = collect(
                code,
                end.isoformat(),
                report=report,
            )

        except Exception as e:

            status = "failed"

            print(
                f"[warn] {code}: "
                f"{type(e).__name__}: {e}"
            )

        counts[status] = counts.get(status, 0) + 1

    if apply:
        print("갱신 결과:", counts)
    else:
        print("Preview only: DB not changed")

    return counts


def main():

    ap = argparse.ArgumentParser()

    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--as-of")
    ap.add_argument("--apply", action="store_true")

    args = ap.parse_args()

    run(
        days=args.days,
        as_of=args.as_of,
        apply=args.apply,
    )


if __name__ == "__main__":
    main()
