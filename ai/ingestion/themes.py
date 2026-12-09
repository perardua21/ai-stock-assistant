"""
종목 테마 태그 (stock_theme)

1. KRX 테마·업종 지수 구성종목으로 먼저 태그를 닮 (pykrx, KRX 로그인 필요)
2. 태그가 하나도 없는 종목은 OpenAI에 이름을 50개씩 보내서 정해진 테마 안에서 고르게 함
3. 사람이 고친 태그(source=manual)는 건드리지 않음

    python -m ai.ingestion.themes                (둘 다)
    python -m ai.ingestion.themes --skip-llm     (KRX 지수만)
    python -m ai.ingestion.themes --skip-krx     (OpenAI만)
    python -m ai.ingestion.themes --show-indexes (어떤 지수가 어느 테마로 가는지 보기만)

한 달에 한 번 정도 다시 돌리면 됨.
"""
from __future__ import annotations

import argparse
import json

# 화면과 상담에서 쓰는 테마. 이 목록 밖의 이름은 저장하지 않음
THEMES = [
    "반도체", "2차전지", "디스플레이", "IT부품·하드웨어", "자동차", "조선", "방산·우주", "기계", "건설",
    "철강·금속", "화학", "정유·에너지", "전력·유틸리티", "바이오·제약", "은행", "증권", "보험", "지주사",
    "인터넷·게임", "통신", "미디어·엔터", "유통·소비재", "음식료", "운송·물류", "기타",
]

# 사람들이 흔히 쓰는 말 → 테마
ALIASES = {
    "배터리": "2차전지", "이차전지": "2차전지", "2차 전지": "2차전지", "전지": "2차전지",
    "반도체주": "반도체", "메모리": "반도체", "칩": "반도체",
    "자동차부품": "자동차", "완성차": "자동차",
    "방산": "방산·우주", "방위산업": "방산·우주", "우주항공": "방산·우주", "항공우주": "방산·우주",
    "바이오": "바이오·제약", "제약": "바이오·제약", "헬스케어": "바이오·제약",
    "게임": "인터넷·게임", "인터넷": "인터넷·게임", "플랫폼": "인터넷·게임", "소프트웨어": "인터넷·게임",
    "엔터": "미디어·엔터", "미디어": "미디어·엔터", "콘텐츠": "미디어·엔터",
    "철강": "철강·금속", "금속": "철강·금속", "정유": "정유·에너지", "에너지": "정유·에너지",
    "전력": "전력·유틸리티", "유틸리티": "전력·유틸리티", "가스": "전력·유틸리티",
    "유통": "유통·소비재", "소비재": "유통·소비재", "화장품": "유통·소비재", "식품": "음식료",
    "운송": "운송·물류", "물류": "운송·물류", "해운": "운송·물류", "항공": "운송·물류",
    "지주": "지주사", "지주회사": "지주사", "부품": "IT부품·하드웨어", "전자부품": "IT부품·하드웨어",
}

# 금융은 은행·증권·보험을 한꺼번에
GROUPS = {"금융": ["은행", "증권", "보험"], "금융주": ["은행", "증권", "보험"]}


def normalize(names) -> list[str]:
    """사용자나 모델이 쓴 테마 이름을 THEMES 안의 이름으로. 모르는 건 버림"""
    out = []
    for n in names or []:
        n = str(n).strip()
        for t in GROUPS.get(n, [ALIASES.get(n, n)]):
            if t in THEMES and t not in out:
                out.append(t)
    return out


# KRX 지수 이름에 이 말이 들어가면 그 테마. 이름이 여러 개에 걸리면 테마도 여러 개
INDEX_KEYWORDS = [
    ("2차전지", "2차전지"), ("반도체", "반도체"), ("디스플레이", "디스플레이"), ("자동차", "자동차"),
    ("조선", "조선"), ("방산", "방산·우주"), ("우주", "방산·우주"), ("기계", "기계"), ("건설", "건설"),
    ("철강", "철강·금속"), ("화학", "화학"), ("에너지", "정유·에너지"), ("전기가스", "전력·유틸리티"),
    ("유틸리티", "전력·유틸리티"), ("의약품", "바이오·제약"), ("헬스케어", "바이오·제약"), ("바이오", "바이오·제약"),
    ("은행", "은행"), ("증권", "증권"), ("보험", "보험"), ("인터넷", "인터넷·게임"), ("게임", "인터넷·게임"),
    ("소프트웨어", "인터넷·게임"), ("통신", "통신"), ("미디어", "미디어·엔터"), ("엔터", "미디어·엔터"),
    ("음식료", "음식료"), ("필수소비재", "유통·소비재"), ("경기소비재", "유통·소비재"), ("유통", "유통·소비재"),
    ("운송", "운송·물류"), ("운수창고", "운송·물류"),
]
# 너무 넓은 지수는 안 씀 (KOSPI 200, 전기전자처럼 반도체와 가전이 섞인 것)
INDEX_SKIP = ["200", "300", "100", "대형", "중형", "소형", "배당", "ESG", "레버리지", "인버스", "동일가중", "선물",
              "변동성", "커버드", "정보기술", "전기전자", "전기·전자", "서비스업", "제조업", "종합"]


def index_themes(index_name: str) -> list[str]:
    if any(s in index_name for s in INDEX_SKIP):
        return []
    return list(dict.fromkeys(t for k, t in INDEX_KEYWORDS if k in index_name))


def krx_tags(universe: set[str], date: str | None = None, markets=("KRX", "테마", "KOSPI")) -> list[dict]:
    """KRX 지수 구성종목으로 태그. 반환: [{code, theme, source, index_name}]"""
    from pykrx import stock

    rows, seen = [], set()
    for market in markets:
        try:
            tickers = stock.get_index_ticker_list(date, market=market)
        except Exception as e:  # 시장 하나가 안 돼도 나머지는 계속
            print(f"  [warn] {market} 지수 목록 실패: {type(e).__name__}: {e}")
            continue
        for t in tickers:
            name = stock.get_index_ticker_name(t)
            themes = index_themes(name)
            if not themes:
                continue
            try:
                codes = stock.get_index_portfolio_deposit_file(t, date) if date else stock.get_index_portfolio_deposit_file(t)
            except Exception as e:
                print(f"  [warn] {name} 구성종목 실패: {type(e).__name__}: {e}")
                continue
            n = 0
            for code in codes:
                for th in themes:
                    if code in universe and (code, th) not in seen:
                        seen.add((code, th))
                        rows.append({"code": code, "theme": th, "source": "krx", "index_name": name})
                        n += 1
            print(f"  {name} → {', '.join(themes)}: {n}건")
    return rows


PROMPT = """아래 한국 상장 종목들을 테마로 분류해. 테마는 이 목록 안에서만 골라:
{themes}

- 종목마다 1~3개. 주력 사업 기준으로 고르고, 잘 모르겠으면 "기타" 하나만
- 지주회사는 "지주사"와 주력 자회사 업종을 같이
- JSON 하나만 출력: {{"items": [{{"code": "005930", "themes": ["반도체", "IT부품·하드웨어"]}}]}}

종목:
{stocks}"""


def llm_tags(stocks: dict[str, str], llm=None, batch: int = 50) -> list[dict]:
    """stocks: {code: name}. 정해진 테마 밖의 답은 버리고, 아무것도 안 남으면 기타"""
    from ai.harness.guards import parse_json

    if llm is None:
        from ai.harness.llm import OpenAILLM
        llm = OpenAILLM()
    codes = list(stocks)
    rows = []
    for i in range(0, len(codes), batch):
        part = codes[i:i + batch]
        text = "\n".join(f"{c} {stocks[c]}" for c in part)
        msg = PROMPT.format(themes=", ".join(THEMES), stocks=text)
        try:
            resp = llm.chat([{"role": "user", "content": msg}], json_mode=True)
            got = {str(x.get("code")): x.get("themes") for x in (parse_json(resp.get("content")) or {}).get("items", [])
                   if isinstance(x, dict)}
        except Exception as e:
            print(f"  [warn] {i}번째 묶음 실패: {type(e).__name__}: {e}")
            got = {}
        for c in part:
            themes = normalize(got.get(c)) or ["기타"]
            rows += [{"code": c, "theme": t, "source": "openai", "index_name": None} for t in themes[:3]]
        print(f"  OpenAI 분류 {min(i + batch, len(codes))}/{len(codes)}")
    return rows


def load_themes() -> dict[str, list[str]]:
    from ai.common.db import read_sql

    df = read_sql("SELECT code, theme FROM stock_theme ORDER BY code, theme")
    return df.groupby("code")["theme"].apply(list).to_dict() if len(df) else {}


def run(skip_krx=False, skip_llm=False, date=None):
    from ai.common.data import is_common_stock, load_stock_names
    from ai.common.db import execute, read_sql, upsert_rows

    names = {c: n for c, n in load_stock_names().items() if is_common_stock(c)}
    manual = set(read_sql("SELECT DISTINCT code FROM stock_theme WHERE source IN ('manual', 'dart')")["code"])

    if not skip_krx:
        print("KRX 지수 구성종목")
        rows = [r for r in krx_tags(set(names), date) if r["code"] not in manual]
        if rows:  # 받아온 게 있을 때만 예전 krx 태그를 갈아엎음
            execute("DELETE FROM stock_theme WHERE source = 'krx'")
            upsert_rows("stock_theme", rows, ["code", "theme"])
        print(f"krx 태그 {len(rows)}건")

    if not skip_llm:
        tagged = set(read_sql("SELECT DISTINCT code FROM stock_theme WHERE source IN ('krx', 'manual', 'dart')")["code"])
        left = {c: n for c, n in names.items() if c not in tagged}
        print(f"OpenAI 분류 대상 {len(left)}종목")
        if left:
            rows = llm_tags(left)
            execute("DELETE FROM stock_theme WHERE source = 'openai' AND code = ANY(:c)", {"c": list(left)})
            upsert_rows("stock_theme", rows, ["code", "theme"])

    df = read_sql("SELECT theme, source, count(*) n FROM stock_theme GROUP BY theme, source ORDER BY theme, source")
    print(df.pivot(index="theme", columns="source", values="n").fillna(0).astype(int).to_string())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-krx", action="store_true")
    ap.add_argument("--skip-llm", action="store_true")
    ap.add_argument("--date", help="KRX 지수 기준일 YYYYMMDD (비우면 최근 영업일)")
    ap.add_argument("--show-indexes", action="store_true", help="지수 이름과 매핑만 출력")
    args = ap.parse_args()
    if args.show_indexes:
        import ai.common.db  # noqa: F401  .env 먼저
        from pykrx import stock

        for m in ("KRX", "테마", "KOSPI"):
            for t in stock.get_index_ticker_list(args.date, market=m):
                name = stock.get_index_ticker_name(t)
                print(f"{m:5} {t} {name:30} → {json.dumps(index_themes(name), ensure_ascii=False)}")
        return
    run(args.skip_krx, args.skip_llm, args.date)


if __name__ == "__main__":
    main()
