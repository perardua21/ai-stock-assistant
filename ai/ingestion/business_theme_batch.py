"""사업보고서 기반 기업 테마 배치 분류."""

from __future__ import annotations

import argparse
import json

from ai.harness.guards import parse_json
from ai.ingestion.business_themes import (
    SYSTEM_PROMPT,
    THEMES,
    pending,
    make_passages,
    classify,
    apply_classification,
    record_attempt,
)


BATCH_PROMPT = SYSTEM_PROMPT + """
이번 요청에는 여러 기업이 포함되어 있다.

각 기업을 독립적으로 분석한다.
다른 기업의 사업 내용이나 근거 번호를 섞지 않는다.
기업마다 기존 분류 규칙을 동일하게 적용한다.

앞서 제시한 개별 JSON 형식을 각 기업에 사용하되,
최종 응답은 다음 JSON 객체 하나로 반환한다.

{
    "items": [
        {
            "code": "종목코드",
            "themes": ["테마"],
            "products": ["제품"],
            "reason": "분류 근거",
            "evidence_ids": ["P001"],
            "confidence": "high"
        }
    ]
}
"""


def compact_text(text: str) -> str:
    """사업 개요 및 주요 제품 중심으로 압축."""

    overview = text[:2500]
    lines = text.splitlines()

    product_section = ""

    for i, line in enumerate(lines):
        title = line.strip()

        if (
            title.startswith("2.")
            and "주요 제품" in title
        ):
            product_section = "\n".join(
                lines[i:i + 100]
            )[:1400]
            break

    return (
        overview + "\n" + product_section
    )[:4000]


class CachedResponse:
    """배치 응답을 기존 개별 검증 함수에 전달."""

    def __init__(self, item):
        self.item = item

    def chat(self, messages, **kwargs):
        return {
            "content": json.dumps(
                self.item,
                ensure_ascii=False,
            )
        }


def classify_batch(rows, llm):

    payload = {
        "allowed_themes": THEMES,
        "stocks": [],
    }

    prepared = []

    for row in rows:

        item = dict(row)

        item["business_text"] = compact_text(
            row["business_text"]
        )

        prepared.append(item)

        payload["stocks"].append({
            "code": item["code"],
            "name": item["name"],
            "business_report": make_passages(
                item["business_text"]
            ),
        })

    response = llm.chat(
        [
            {
                "role": "system",
                "content": BATCH_PROMPT,
            },
            {
                "role": "user",
                "content": json.dumps(
                    payload,
                    ensure_ascii=False,
                ),
            },
        ],
        json_mode=True,
    )

    result = parse_json(response.get("content"))

    if not isinstance(result, dict):
        raise ValueError("Invalid batch response")

    items = result.get("items")

    if not isinstance(items, list):
        raise ValueError("Invalid batch items")

    got = {}
    duplicates = set()

    for item in items:
        if not isinstance(item, dict):
            continue

        code = item.get("code")

        if not isinstance(code, str):
            continue

        if code in got:
            duplicates.add(code)

        got[code] = item

    results = []

    for row in prepared:

        code = row["code"]

        if code in duplicates or code not in got:
            print(f"[warn] {code}: missing or duplicate")
            continue

        try:
            validated = classify(
                row,
                CachedResponse(got[code]),
            )

            results.append((row, validated))

        except Exception as e:
            print(
                f"[warn] {code}: "
                f"{type(e).__name__}: {e}"
            )

    return results


def run(codes=None, limit=10, batch=10, apply=False):

    from ai.harness.llm import OpenAILLM

    if limit < 1 or not 1 <= batch <= 10:
        raise ValueError("Invalid limit or batch size")

    rows = pending(codes).head(limit).to_dict(
        orient="records"
    )

    if not rows:
        print("No pending classifications")
        return

    llm = OpenAILLM()

    counts = {
        "validated": 0,
        "failed": 0,
        "updated": 0,
        "confirmed": 0,
        "review_required": 0,
        "db_failed": 0,
    }

    for start in range(0, len(rows), batch):

        part = rows[start:start + batch]

        print(
            f"\n=== Batch "
            f"{start // batch + 1} "
            f"({len(part)} stocks) ==="
        )

        try:
            results = classify_batch(part, llm)

        except Exception as e:
            counts["failed"] += len(part)
            if apply:
                for row in part:
                    record_attempt(row, "failed")
            print(f"[warn] Batch failed: {type(e).__name__}")
            continue

        counts["validated"] += len(results)
        counts["failed"] += len(part) - len(results)

        if apply:
            valid_codes = {
                row["code"] for row, _ in results
            }

            for row in part:
                if row["code"] not in valid_codes:
                    record_attempt(row, "failed")

        for row, result in results:

            print(
                row["code"],
                row["name"],
                result["themes"],
                result["confidence"],
            )

            print("Reason:", result["reason"])
            print("Products:", result["products"])

            if not apply:
                continue

            try:
                status = apply_classification(
                    row, result
                )

                counts[status] = (
                    counts.get(status, 0) + 1
                )

                print("DB update:", status)
                record_attempt(row, status)

            except Exception as e:
                counts["db_failed"] += 1

                print(
                    f"[warn] DB update failed: "
                    f"{type(e).__name__}"
                )

        print("Progress:", start + len(part), "/", len(rows))

    print("\nBatch result:", counts)

    if not apply:
        print("Preview only: DB themes not changed")

    return counts


def main():

    ap = argparse.ArgumentParser()

    ap.add_argument("--codes", nargs="+")
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--batch", type=int, default=10)
    ap.add_argument("--apply", action="store_true")

    args = ap.parse_args()

    run(
        codes=args.codes,
        limit=args.limit,
        batch=args.batch,
        apply=args.apply,
    )


if __name__ == "__main__":
    main()
