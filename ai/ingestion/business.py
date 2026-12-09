"""OpenDART 기업 사업 정보 수집 및 변경 감지."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import os
import re
import zipfile
from lxml import etree as ET

import requests

from ai.common.db import get_engine, read_sql
from ai.ingestion.opendart_filing import (
    corp_code_of,
    _BASE,
)
from ai.ingestion.common.client import request_json


def latest_report(code: str, as_of: str | None = None):
    """기준일 이전의 최신 정기보고서 조회."""

    corp = corp_code_of(code)

    if not corp:
        return None

    end = dt.date.fromisoformat(as_of) if as_of else dt.date.today()
    start = end - dt.timedelta(days=365)

    resp = request_json(
        "GET",
        f"{_BASE}/list.json",
        params={
            "crtfc_key": os.environ["OPENDART_API_KEY"],
            "corp_code": corp,
            "bgn_de": start.strftime("%Y%m%d"),
            "end_de": end.strftime("%Y%m%d"),
            "pblntf_ty": "A",
            "sort": "date",
            "sort_mth": "desc",
            "page_count": 100,
            "page_no": 1,
        },
    )

    status = resp.get("status")

    if status == "013":
        return None

    if status != "000":
        raise RuntimeError(
            f"OpenDART report lookup failed: {status}"
        )

    for item in resp.get("list", []):
        name = item.get("report_nm", "")

        if any(
            x in name for x in
            ("사업보고서", "반기보고서", "분기보고서")
        ):
            return {
                "code": code,
                "corp_code": corp,
                "rcept_no": item["rcept_no"],
                "report_name": name,
                "submitted_at": dt.datetime.strptime(
                    item["rcept_dt"], "%Y%m%d"
                ).date(),
                "source_url": (
                    "https://dart.fss.or.kr/dsaf001/main.do"
                    f"?rcpNo={item['rcept_no']}"
                ),
            }

    return None


def extract_business(xml_bytes: bytes) -> str:
    """공시 XML에서 사업의 내용 부분 추출."""

    parser = ET.XMLParser(
        recover=True,
        resolve_entities=False,
        no_network=True,
        load_dtd=False,
    )
    root = ET.fromstring(xml_bytes, parser=parser)

    if root is None:
        return 

    for section in root.iter():
        if not isinstance(section.tag, str):
            continue
        tag = section.tag.split("}")[-1].upper()

        if tag != "SECTION-1":
            continue

        title = next(
            (
                "".join(child.itertext()).strip()
                for child in section
                if isinstance(child.tag, str)
                and child.tag.split("}")[-1].upper() == "TITLE"
            ),
            "",
        )

        if "사업의내용" not in re.sub(r"\s+", "", title):
            continue

        parts = []

        for text in section.itertext():
            text = re.sub(r"\s+", " ", text).strip()

            if text:
                parts.append(text)

        return "\n".join(parts)

    return ""


def download_business(rcept_no: str) -> str:
    """공시 원본 ZIP 다운로드 및 사업 정보 추출."""

    response = requests.get(
        f"{_BASE}/document.xml",
        params={
            "crtfc_key": os.environ["OPENDART_API_KEY"],
            "rcept_no": rcept_no,
        },
        timeout=90,
    )

    if response.status_code != 200:
        raise RuntimeError(
            f"Document HTTP error: {response.status_code}"
        )

    if not response.content.startswith(b"PK"):
        raise RuntimeError("Document ZIP unavailable")

    candidates = []

    with zipfile.ZipFile(io.BytesIO(response.content)) as zf:
        files = sorted(
            zf.infolist(),
            key=lambda x: x.file_size,
            reverse=True,
        )

        for info in files:
            if not info.filename.lower().endswith(".xml"):
                continue

            if info.file_size > 50_000_000:
                continue

            try:
                text = extract_business(zf.read(info))
            except ET.XMLSyntaxError:
                continue

            if text:
                candidates.append(text)

    if not candidates:
        raise RuntimeError("Business section not found")

    return max(candidates, key=len)


def collect(code: str, as_of: str | None = None, report=None) -> str:
    """변경된 사업보고서만 수집 및 저장."""

    from sqlalchemy import text

    if report is None:
        report = latest_report(code, as_of)

    if report is None:
        return "no_report"

    old = read_sql(
        """
        SELECT rcept_no, submitted_at
        FROM stock_business
        WHERE code = :code
        """,
        {"code": code},
    )

    if not old.empty:
        if str(old.iloc[0]["rcept_no"]) == report["rcept_no"]:
            return "unchanged"

        if old.iloc[0]["submitted_at"] > report["submitted_at"]:
            return "older_report"

    business = download_business(report["rcept_no"])

    content_hash = hashlib.sha256(
        business.encode("utf-8")
    ).hexdigest()

    row = {
        **report,
        "business_text": business,
        "content_hash": content_hash,
    }

    with get_engine().begin() as conn:
        conn.execute(
            text("""
                INSERT INTO stock_business (
                    code, corp_code, rcept_no,
                    report_name, submitted_at,
                    business_text, content_hash, source_url
                )
                VALUES (
                    :code, :corp_code, :rcept_no,
                    :report_name, :submitted_at,
                    :business_text, :content_hash, :source_url
                )
                ON CONFLICT (code) DO UPDATE SET
                    corp_code = EXCLUDED.corp_code,
                    rcept_no = EXCLUDED.rcept_no,
                    report_name = EXCLUDED.report_name,
                    submitted_at = EXCLUDED.submitted_at,
                    business_text = EXCLUDED.business_text,
                    content_hash = EXCLUDED.content_hash,
                    source_url = EXCLUDED.source_url,
                    collected_at = now()
                WHERE stock_business.submitted_at
                    <= EXCLUDED.submitted_at
            """),
            row,
        )

    return "collected"


def run(codes: list[str], as_of: str | None = None):
    counts = {}

    for code in codes:
        try:
            status = collect(code, as_of)
        except Exception as e:
            status = "failed"
            print(f"[warn] {code}: {type(e).__name__}: {e}")

        counts[status] = counts.get(status, 0) + 1
        print(f"{code}: {status}")

    print("Business collection:", counts)
    return counts


def main():
    ap = argparse.ArgumentParser()
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--codes", nargs="+")
    group.add_argument("--all", action="store_true")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--missing-only", action="store_true")
    ap.add_argument("--as-of")
    args = ap.parse_args()

    codes = args.codes

    if args.all:
        from ai.common.data import (
            is_common_stock,
            load_stock_names,
        )

        codes = sorted(
            c for c in load_stock_names()
            if is_common_stock(c)
        )

    if args.missing_only:
        collected = set(
            read_sql("SELECT code FROM stock_business")["code"]
        )
        codes = [c for c in codes if c not in collected]

    if args.limit is not None:
        codes = codes[:args.limit]

    print("수집 대상:", len(codes))
    run(codes, args.as_of)


if __name__ == "__main__":
    main()
