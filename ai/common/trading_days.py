"""
거래일 계산

화면은 "어제 장 마감 데이터로 다음 거래일을 예측"하는 구조라서
기준일(base) = 데이터가 있는 마지막 거래일, 예측일(target) = 그 다음 거래일.
매일 06시에 돌리면 전날 종가 기준으로 그날 예측이 나옴 (장 시작 전에 결과가 나와 있게).

주말 + 아래 휴장일만 빼는 단순 달력. 휴장일은 KRX 공지 보고 추가해야 함.
"""
from __future__ import annotations

import datetime as dt

KST = dt.timezone(dt.timedelta(hours=9))

# 평일 휴장일 (2026년 12월부터). 지난 날짜는 price_daily에 있는 실제 거래일을 쓰니까 앞으로 날짜만 있으면 됨
HOLIDAYS = {
    "2026-12-25", "2026-12-31",
    "2027-01-01", "2027-02-08", "2027-02-09", "2027-03-01", "2027-05-05", "2027-05-13",
    "2027-08-16", "2027-09-14", "2027-09-15", "2027-09-16", "2027-10-04", "2027-10-11",
    "2027-12-27", "2027-12-31",
}

WEEKDAYS = "월화수목금토일"


def _d(x) -> dt.date:
    if isinstance(x, dt.datetime):
        return x.date()
    if isinstance(x, dt.date):
        return x
    return dt.date.fromisoformat(str(x)[:10])


def is_trading_day(day) -> bool:
    day = _d(day)
    return day.weekday() < 5 and day.isoformat() not in HOLIDAYS


def next_trading_day(day) -> dt.date:
    day = _d(day) + dt.timedelta(days=1)
    while not is_trading_day(day):
        day += dt.timedelta(days=1)
    return day


def prev_trading_day(day) -> dt.date:
    """day 당일 포함해서 가장 가까운 지난 거래일"""
    day = _d(day)
    while not is_trading_day(day):
        day -= dt.timedelta(days=1)
    return day


def default_base_date(now: dt.datetime | None = None, close_hour: int = 18) -> dt.date:
    """지금 돌리면 어느 날 종가를 기준으로 할지. 18시 전이면 그날 데이터가 아직 다 안 들어왔다고 봄"""
    now = now or dt.datetime.now(KST)
    day = now.date() if now.hour >= close_hour else now.date() - dt.timedelta(days=1)
    return prev_trading_day(day)


def label(day) -> str:
    """2026-12-08 -> 12월 8일(화)"""
    day = _d(day)
    return f"{day.month}월 {day.day}일({WEEKDAYS[day.weekday()]})"
