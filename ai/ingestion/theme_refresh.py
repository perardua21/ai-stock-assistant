"""기업 사업 정보 및 테마 자동 갱신."""

from __future__ import annotations

import argparse

from ai.ingestion import business_update
from ai.ingestion import business_theme_batch
from ai.ingestion.business_themes import pending


def run(as_of=None, days=30, limit=50):

    print("\n=== 신규 사업보고서 감지 및 수집 ===")

    collected = business_update.run(
        days=days,
        as_of=as_of,
        apply=True,
    )

    print("사업보고서 수집 결과:", collected)

    df = pending()

    print("\n자동 재분류 대상:", len(df))

    if df.empty:
        print("변경된 사업 정보 없음: LLM 호출 생략")

        return {
            "collection": collected,
            "classification": {},
        }

    print("\n=== 사업보고서 기반 테마 재분류 ===")

    classified = business_theme_batch.run(
        limit=limit,
        batch=5,
        apply=True,
    )

    return {
        "collection": collected,
        "classification": classified,
    }


def main():

    ap = argparse.ArgumentParser()

    ap.add_argument("--as-of")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--limit", type=int, default=50)

    args = ap.parse_args()

    result = run(
        as_of=args.as_of,
        days=args.days,
        limit=args.limit,
    )

    print("\nTheme refresh result:", result)


if __name__ == "__main__":
    main()
