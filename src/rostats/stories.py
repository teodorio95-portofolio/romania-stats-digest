"""Turn a panel into a story: Romania's newest value, its moves, the EU gap, rank and records.

A story is fresh when its period is recent (registry.MAX_AGE_DAYS) and it has not been
reported before. Old periods are never reported, even on the first run, so the digest
only ever talks about the last few months.
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

from rostats.registry import EU27, EU_AGGREGATE, MAX_AGE_DAYS, Series
from rostats.sources import Panel

PERIOD = re.compile(r"^(\d{4})-(?:(\d{2})|Q([1-4])|S([12]))$")
MIN_RANKED = 20  # fewer reporting countries and the rank is not worth printing
MIN_RECORD_YEARS = 3  # "highest since ..." only when the record spans at least this long


def period_end(period: str) -> date:
    m = PERIOD.match(period)
    if not m:
        raise ValueError(f"unknown period {period!r}")
    year = int(m[1])
    month = int(m[2]) if m[2] else int(m[3]) * 3 if m[3] else int(m[4]) * 6
    first_next = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    return first_next - timedelta(days=1)


def shift(period: str, steps: int) -> str:
    """The period `steps` units earlier (steps > 0) in the same frequency."""
    m = PERIOD.match(period)
    if not m:
        raise ValueError(f"unknown period {period!r}")
    year = int(m[1])
    if m[2]:
        n = year * 12 + int(m[2]) - 1 - steps
        return f"{n // 12}-{n % 12 + 1:02d}"
    per, idx, tag = (4, int(m[3]), "Q") if m[3] else (2, int(m[4]), "S")
    n = year * per + idx - 1 - steps
    return f"{n // per}-{tag}{n % per + 1}"


def per_year(series: Series) -> int:
    return {"M": 12, "Q": 4, "S": 2}[series.freq]


def change(series: Series, new: float | None, old: float | None) -> float | None:
    """pp for rates, relative % for levels."""
    if new is None or old is None:
        return None
    if series.kind == "rate":
        return new - old
    return (new / old - 1) * 100 if old else None


def rank(series: Series, panel: Panel, period: str) -> dict[str, int] | None:
    """Romania's place among EU members reporting the same period: 1 = highest value."""
    if not series.eu_rank:
        return None
    peers = {geo: panel[geo][period] for geo in EU27 if period in panel.get(geo, {})}
    if "RO" not in peers or len(peers) < MIN_RANKED:
        return None
    ro = peers["RO"]
    return {
        "place": 1 + sum(v > ro for v in peers.values()),
        "low": 1 + sum(v < ro for v in peers.values()),
        "of": len(peers),
    }


def record(series: Series, history: dict[str, float], period: str) -> dict[str, str | None] | None:
    """{"dir": "max"|"min", "since": <last period as extreme> or None for all-time, "start"}."""
    value = history[period]
    earlier = sorted(p for p in history if p < period)
    span = MIN_RECORD_YEARS * per_year(series)
    if len(earlier) < span:
        return None
    for direction, sign in (("max", 1), ("min", -1)):
        rivals = [p for p in earlier if sign * history[p] >= sign * value]
        if not rivals:
            return {"dir": direction, "since": None, "start": earlier[0]}
        last = max(rivals)
        if sum(p > last for p in earlier) >= span:
            return {"dir": direction, "since": last, "start": earlier[0]}
    return None


def build(series: Series, panel: Panel, today: date, reported: set[str]) -> dict[str, Any] | None:
    """The story for Romania's newest period, or None when there is no Romanian value."""
    ro = {p: v for p, v in panel.get("RO", {}).items() if period_end(p) <= today}  # no unfinished periods
    if not ro:
        return None
    period = max(ro)
    value = ro[period]
    eu = panel.get(EU_AGGREGATE, {}).get(period)
    age = (today - period_end(period)).days
    story = {
        "id": series.id,
        "period": period,
        "value": value,
        "prev": change(series, value, ro.get(shift(period, 1))),
        "yoy": change(series, value, ro.get(shift(period, per_year(series))))
        if series.kind == "level"
        else None,
        "eu": eu,
        "gap": change(series, value, eu),
        "rank": rank(series, panel, period),
        "record": record(series, ro, period),
        "age_days": age,
        "fresh": age <= MAX_AGE_DAYS[series.freq] and period not in reported,
    }
    story["score"] = score(series, story)
    return story


def score(series: Series, s: dict[str, Any]) -> int:
    """Editorial weight: records and EU extremes first, then big moves."""
    points = 0
    if s["record"]:
        points += 3
    if (r := s["rank"]) and (r["place"] <= 3 or r["low"] <= 3):
        points += 2
    if s["prev"] is not None and abs(s["prev"]) >= series.floor:
        points += 2
    if s["gap"] is not None and abs(s["gap"]) >= 2 * series.floor:
        points += 1
    return points
