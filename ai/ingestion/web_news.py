"""
OpenAI 웹 검색으로 종목 뉴스를 찾고 기사마다 급락 위험을 상/중/하로 매김

네이버 뉴스 API 대신 씀. "삼성전자 최근 뉴스 찾아줘"처럼 물어보면 OpenAI가 웹을 검색해서
기사를 가져오고, 같은 호출에서 기사별 위험 등급까지 받음.

  상: 급락으로 이어질 수 있는 큰 악재 (실적 쇼크, 대규모 유상증자, 횡령·배임, 상장폐지·거래정지 사유,
      감사의견 문제, 대주주 대량 매도, 대형 소송·제재 등)
  중: 주가에 부담이 되지만 영향이 제한적인 악재 (목표가 하향, 업황 둔화, 소규모 CB 발행 등)
  하: 위험과 관계없거나 호재·중립

검색 결과는 news_signal 테이블에 저장해서 화면에서도 보여줌.
모델 출처 링크(url_citation)에 없는 기사는 cited=False로 표시함 (지어낸 기사 걸러내기용).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re

LEVELS = ("상", "중", "하")

PROMPT = """{as_of} 기준으로 최근 {days}일 동안 나온 한국 주식 "{name}"(종목코드 {code}) 관련 뉴스를 웹에서 찾아줘.
주가에 영향을 줄 만한 기사 위주로 최대 {limit}건. 같은 사건을 다룬 기사는 하나만.
{as_of} 이후에 나온 기사는 넣지 마.

기사마다 5거래일 안에 주가가 크게 떨어질 위험을 상/중/하로 매겨.
- 상: 급락으로 이어질 수 있는 큰 악재 (실적 쇼크, 대규모 유상증자, 횡령·배임, 거래정지·상장폐지 사유, 감사의견 문제, 대주주 대량 매도, 큰 소송·제재)
- 중: 부담은 되지만 영향이 제한적인 악재 (목표가 하향, 업황 둔화, 소규모 CB 발행 등)
- 하: 위험과 관계없거나 호재·중립

JSON 배열 하나만 출력해. 다른 말은 쓰지 마.
[{{"title": "기사 제목", "source": "언론사", "published": "YYYY-MM-DD", "url": "기사 링크",
   "summary": "한두 문장 요약", "risk": "상|중|하", "reason": "그렇게 매긴 이유 한 문장"}}]
관련 기사가 없으면 [] 만 출력해."""


def _client():
    from openai import OpenAI

    return OpenAI(api_key=os.environ["OPENAI_API_KEY"])


def _citations(resp) -> set[str]:
    """응답 본문에 달린 출처 링크들"""
    urls = set()
    for item in getattr(resp, "output", None) or []:
        for c in getattr(item, "content", None) or []:
            for a in getattr(c, "annotations", None) or []:
                if getattr(a, "type", "") == "url_citation" and getattr(a, "url", None):
                    urls.add(_norm(a.url))
    return urls


def _norm(url: str) -> str:
    u = (url or "").strip()
    u = u.split("?utm_")[0].split("#")[0]
    return u.rstrip("/").lower()


def parse_list(text: str | None):
    """모델 답에서 JSON 배열 꺼내기 (코드블록이나 앞뒤 말이 붙어 와도)"""
    if not text:
        return []
    for cand in (text, *re.findall(r"\[.*\]", text, re.S), *re.findall(r"\{.*\}", text, re.S)):
        try:
            return json.loads(cand)
        except json.JSONDecodeError:
            continue
    return []


def _date(s) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def clean_items(raw, as_of: dt.date, cited: set[str], limit: int) -> list[dict]:
    """모델이 준 JSON을 정리: 형식 맞추고, 기준일 이후 기사 빼고, 위험 등급 순으로"""
    items = raw if isinstance(raw, list) else (raw or {}).get("items", []) if isinstance(raw, dict) else []
    out, seen = [], set()
    for it in items:
        if not isinstance(it, dict) or not it.get("title"):
            continue
        pub = _date(it.get("published"))
        if pub and pub > as_of:
            continue  # 기준일 뒤 기사
        url = (it.get("url") or "").strip()
        key = _norm(url) or it["title"]
        if key in seen:
            continue
        seen.add(key)
        risk = str(it.get("risk", "")).strip()
        out.append({
            "title": str(it["title"]).strip()[:300],
            "source": (it.get("source") or "").strip()[:100],
            "published": pub.isoformat() if pub else None,
            "url": url,
            "summary": (it.get("summary") or "").strip()[:500],
            "risk": risk if risk in LEVELS else "하",
            "reason": (it.get("reason") or "").strip()[:300],
            "cited": bool(url) and _norm(url) in cited,
        })
    out.sort(key=lambda x: LEVELS.index(x["risk"]))
    return out[:limit]


def news_risk(items: list[dict]) -> str | None:
    """종목 하나의 뉴스 위험 = 기사 중 가장 높은 등급"""
    levels = [i["risk"] for i in items]
    for lv in LEVELS:
        if lv in levels:
            return lv
    return None


def search_stock_news(code: str, name: str, as_of, limit: int = 8, days: int = 7,
                      client=None, model: str | None = None) -> list[dict]:
    as_of = as_of if isinstance(as_of, dt.date) else dt.date.fromisoformat(str(as_of)[:10])
    client = client or _client()
    model = model or os.environ.get("NEWS_MODEL") or os.environ.get("LLM_MODEL", "gpt-4o-mini")
    resp = client.responses.create(
        model=model,
        tools=[{"type": "web_search",
                "user_location": {"type": "approximate", "country": "KR", "timezone": "Asia/Seoul"}}],
        input=PROMPT.format(as_of=as_of.isoformat(), days=days, name=name, code=code, limit=limit),
    )
    return clean_items(parse_list(resp.output_text), as_of, _citations(resp), limit)


def save_news(code: str, run_date, items: list[dict], provider: str = "openai") -> int:
    from ai.common.db import upsert_rows

    rows = [{
        "code": code, "run_date": run_date, "url": i["url"] or i["title"], "title": i["title"],
        "source": i["source"], "published": i["published"], "summary": i["summary"],
        "risk_level": i["risk"], "reason": i["reason"], "cited": i["cited"], "provider": provider,
    } for i in items]
    return upsert_rows("news_signal", rows, ["code", "run_date", "url"])


class NewsCache:
    """같은 날 같은 종목은 한 번만 검색 (에이전트 방식 여러 개를 돌려도 검색비가 한 번만 나가게)"""

    def __init__(self, run_date, names: dict[str, str], search=search_stock_news, save=save_news):
        self.run_date = run_date
        self.names = names
        self.search = search
        self.save = save
        self.cache: dict[str, list[dict]] = {}

    def get(self, code: str, limit: int = 8) -> list[dict]:
        if code not in self.cache:
            try:
                items = self.search(code, self.names.get(code, code), self.run_date, limit=limit)
            except Exception as e:  # 검색 실패해도 판단은 계속
                print(f"  [warn] {code} 뉴스 검색 실패: {type(e).__name__}: {e}")
                items = []
            self.cache[code] = items
            if items and self.save:
                self.save(code, self.run_date, items)
        return self.cache[code][:limit]


THEME_PROMPT = """한국 주식 중 "{keyword}" 관련 종목을 웹에서 찾아줘. 코스피(KOSPI) 상장 종목만, 최대 {limit}개.
그 사업을 실제로 하거나 매출 비중이 큰 회사 위주로 고르고, 이름만 비슷한 회사는 빼.

JSON 배열 하나만 출력해. 다른 말은 쓰지 마.
[{{"name": "회사 이름", "code": "6자리 종목코드", "reason": "무슨 사업으로 관련 있는지 한 문장"}}]
찾지 못하면 [] 만 출력해."""


def search_theme_stocks(keyword: str, limit: int = 15, client=None, model: str | None = None) -> list[dict]:
    """목록에 없는 테마(예: 에어컨)를 웹 검색으로 찾은 종목. 우리 DB에 있는지는 부르는 쪽에서 확인"""
    client = client or _client()
    model = model or os.environ.get("NEWS_MODEL") or os.environ.get("LLM_MODEL", "gpt-4o-mini")
    resp = client.responses.create(
        model=model,
        tools=[{"type": "web_search",
                "user_location": {"type": "approximate", "country": "KR", "timezone": "Asia/Seoul"}}],
        input=THEME_PROMPT.format(keyword=keyword, limit=limit),
    )
    out, seen = [], set()
    for it in parse_list(resp.output_text):
        if not isinstance(it, dict) or not it.get("name"):
            continue
        code = re.sub(r"\D", "", str(it.get("code") or ""))
        code = code.zfill(6) if code else ""
        key = code or it["name"]
        if key in seen:
            continue
        seen.add(key)
        out.append({"name": str(it["name"]).strip()[:50], "code": code, "reason": (it.get("reason") or "").strip()[:200]})
    return out[:limit]
