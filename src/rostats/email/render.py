"""Turn report.json (+ Claude's context) into the digest: data dict, HTML and plain text.

Every number comes from the report (Eurostat, ECB). Claude only supplies the TL;DR,
one line of context per statistic and a short news list, each with links.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import css_inline
from jinja2 import Environment, FileSystemLoader, StrictUndefined

from rostats.registry import BY_ID, TOPICS, Series
from rostats.stories import PERIOD
from rostats.text import MINUS, MONTHS, ro_date, ro_number, ro_signed

HERE = Path(__file__).parent
PREV = {"M": "luna precedentă", "Q": "trimestrul precedent", "S": "semestrul precedent"}
SUBJECT_ITEMS = 3
EDGE = 5  # ranks this close to the top or bottom are spelled out


def period_text(period: str) -> str:
    """'2026-10' -> 'octombrie 2026', '2026-Q2' -> 'T2 2026', '2026-S1' -> 'semestrul 1 2026'."""
    m = PERIOD.match(period)
    if not m:
        return period
    if m[2]:
        return f"{MONTHS[int(m[2]) - 1]} {m[1]}"
    if m[3]:
        return f"T{m[3]} {m[1]}"
    return f"semestrul {m[4]} {m[1]}"


def value_text(series: Series, value: float) -> str:
    if series.signed:
        return ro_signed(value, series.decimals)
    return f"{ro_number(value, series.decimals)}{series.unit}".replace("-", MINUS, 1)


def move_text(series: Series, value: float | None) -> str:
    if series.kind == "rate":
        return ro_signed(value, series.decimals, " pp")
    return ro_signed(value, 1)


def tone(series: Series, move: float | None) -> str:
    if move is None or series.higher is None or round(move, series.decimals) == 0:
        return ""
    better = (move > 0) == (series.higher == "good")
    return "pos" if better else "neg"


def ordinal(n: int) -> str:
    return "" if n == 1 else f"a {n}-a "


def rank_text(rank: dict[str, int] | None) -> str | None:
    """Top or bottom 5 in words; anything in the middle as a plain place."""
    if not rank:
        return None
    place, of = rank["place"], rank["of"]
    if place <= EDGE:
        text = f"{ordinal(place)}cea mai mare valoare din UE ({of} de țări cu date)"
    elif rank.get("low", of - place + 1) <= EDGE:
        text = f"{ordinal(rank.get('low', of - place + 1))}cea mai mică valoare din UE ({of} de țări cu date)"
    else:
        return f"Locul {place} din {of} în UE (1 = cea mai mare valoare)"
    return text[0].upper() + text[1:]


def record_text(rec: dict[str, Any] | None) -> str | None:
    if not rec:
        return None
    word = "mare" if rec["dir"] == "max" else "mic"
    if rec["since"]:
        return f"Cel mai {word} nivel din {period_text(rec['since'])} încoace"
    return f"Cel mai {word} nivel din seria disponibilă (din {period_text(rec['start'])})"


def gap_text(series: Series, s: dict[str, Any]) -> str | None:
    if s["eu"] is None:
        return None
    eu = f"{series.eu_label}: {value_text(series, s['eu'])}"
    if s["gap"] is None or round(s["gap"], series.decimals) == 0:
        return f"{eu}, la fel ca România"
    side = "peste" if s["gap"] > 0 else "sub"
    return f"{eu}; România e cu {move_text(series, abs(s['gap'])).lstrip('+')} {side} medie"


def card(s: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    series = BY_ID[s["id"]]
    facts = []
    if s["prev"] is not None:
        facts.append(
            {
                "text": f"Față de {PREV[series.freq]}: {move_text(series, s['prev'])}",
                "tone": tone(series, s["prev"]),
            }
        )
    if s.get("yoy") is not None:
        facts.append(
            {"text": f"Față de acum un an: {ro_signed(s['yoy'], 1)}", "tone": tone(series, s["yoy"])}
        )
    for line in (gap_text(series, s), rank_text(s["rank"]), record_text(s["record"])):
        if line:
            facts.append({"text": line, "tone": ""})
    return {
        "id": s["id"],
        "topic": series.topic,
        "label": series.label,
        "period": period_text(s["period"]),
        "value": value_text(series, s["value"]),
        "facts": facts,
        "note": series.why or None,
        "context": context.get(s["id"]),
        "link": series.link,
        "source": series.source_name,
    }


def subject(report: dict[str, Any]) -> str:
    day = date.fromisoformat(report["date"])
    head = f"România în cifre, {day.day:02d}.{day.month:02d}"
    parts = []
    for s in report["stories"][:SUBJECT_ITEMS]:
        series = BY_ID[s["id"]]
        parts.append(f"{series.short} {value_text(series, s['value'])}")
    if report.get("alerts"):
        parts.append("surse degradate")
    return f"{head}: {' · '.join(parts)}" if parts else head


def fallback_tldr(report: dict[str, Any]) -> list[str]:
    out = []
    for s in report["stories"][:SUBJECT_ITEMS]:
        series = BY_ID[s["id"]]
        line = f"{series.label}: {value_text(series, s['value'])} în {period_text(s['period'])}"
        if s["eu"] is not None:
            line += f" ({series.eu_label}: {value_text(series, s['eu'])})"
        out.append(line + ".")
    return out or ["Nicio statistică nouă săptămâna aceasta."]


def build(report: dict[str, Any], prose: dict[str, Any], link: str | None = None) -> dict[str, Any]:
    cards = [card(s, prose.get("why", {})) for s in report["stories"]]
    sections = [
        {"title": title, "cards": [c for c in cards if c["topic"] == topic]}
        for topic, title in TOPICS.items()
    ]
    day = date.fromisoformat(report["date"])
    return {
        "date": report["date"],
        "date_human": ro_date(day),
        "subject": subject(report),
        "tldr": prose.get("tldr") or fallback_tldr(report),
        "sections": [s for s in sections if s["cards"]],
        "news": prose.get("news", []),
        "explained": bool(prose.get("why") or prose.get("tldr")),
        "carried": report.get("carried", 0),
        "alerts": report.get("alerts", []),
        "failed": report.get("failed", []),
        "link": link,
    }


def _env() -> Environment:
    return Environment(
        loader=FileSystemLoader(HERE / "templates"),
        autoescape=lambda name: bool(name and name.endswith(".html.j2")),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )


def html(digest: dict[str, Any]) -> str:
    css = (HERE / "digest.css").read_text()
    page = _env().get_template("digest.html.j2").render(d=digest, css=css)
    return css_inline.CSSInliner(keep_style_tags=True).inline(page)


def text(digest: dict[str, Any]) -> str:
    return _env().get_template("digest.txt.j2").render(d=digest).strip() + "\n"
