"""rostats: deterministic half of the digest. Claude never writes state; this does.

rostats collect     --state-dir out/state --out report.json
rostats prompt      prompt/explain.md --report report.json   # filled prompt on stdout
rostats should-send report.json [--force]                    # prints true/false
rostats render      --report report.json [--prose why.json] --out-dir out [--link URL]
rostats send        --root out                               # every pending outbox entry
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, date, datetime
from pathlib import Path

import httpx

from rostats import outbox, prose, sources, stories
from rostats.email import render
from rostats.http import Fetcher
from rostats.registry import BY_ID, SERIES, TOPICS
from rostats.state import ALERT_STREAK, State

MAX_CARDS = 8  # the rest waits for next week (still fresh: the window is months long)
MIN_STORIES = 2  # one lone statistic is not worth an email; it waits for company


def now_utc(args: argparse.Namespace) -> datetime:
    return datetime.fromisoformat(args.now).astimezone(UTC) if args.now else datetime.now(UTC)


def read_json(path: str | Path) -> dict:
    return json.loads(Path(path).read_text())


def write_json(path: str | Path, data: dict) -> None:
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n")


def collect(get: sources.Get, state: State, today: date) -> dict:
    found, checked, failed = [], [], []
    for series in SERIES:
        try:
            panel = sources.fetch(get, series)
            story = stories.build(series, panel, today, state.was_reported(series.id))
        except (httpx.HTTPError, sources.SourceError, ValueError, KeyError) as exc:
            streak = state.failed(series.id)
            failed.append(
                {"source": series.id, "error": f"{type(exc).__name__}: {str(exc)[:160]}", "streak": streak}
            )
            continue
        state.ok(series.id)
        if story is None:
            continue
        state.latest[series.id] = {
            "period": story["period"],
            "value": story["value"],
            "seen": today.isoformat(),
        }
        checked.append({"id": series.id, "period": story["period"], "fresh": story["fresh"]})
        if story["fresh"]:
            found.append(story)
    order = list(TOPICS)
    found.sort(key=lambda s: (-s["score"], order.index(BY_ID[s["id"]].topic)))
    return {
        "date": today.isoformat(),
        "stories": found[:MAX_CARDS],
        "carried": max(0, len(found) - MAX_CARDS),
        "checked": checked,
        "failed": failed,
        "alerts": [f for f in failed if f["streak"] >= ALERT_STREAK],
    }


def cmd_collect(args: argparse.Namespace) -> int:
    state = State.load(args.state_dir)
    fetcher = Fetcher(delay=args.delay)
    try:
        report = collect(fetcher.get, state, now_utc(args).date())
    finally:
        fetcher.close()
    state.save()
    write_json(args.out, report)
    ids = ", ".join(s["id"] for s in report["stories"]) or "none"
    print(f"collect: {len(report['checked'])} series, fresh: {ids}; {len(report['failed'])} failed")
    return 0


def prompt_data(report: dict) -> str:
    """The facts Claude may build on: labels, periods and the numbers, rounded."""
    rows = []
    for s in report["stories"]:
        series = BY_ID[s["id"]]
        rows.append(
            {
                "id": s["id"],
                "label": series.label,
                "period": render.period_text(s["period"]),
                "value": render.value_text(series, s["value"]),
                "change_vs_previous": render.move_text(series, s["prev"]) if s["prev"] is not None else None,
                "comparison": render.gap_text(series, s),
                "rank": render.rank_text(s["rank"]),
                "record": render.record_text(s["record"]),
                "source": series.link,
            }
        )
    return json.dumps({"date": report["date"], "rows": rows}, ensure_ascii=False, indent=1)


def cmd_prompt(args: argparse.Namespace) -> int:
    today = now_utc(args).date()
    report = read_json(args.report)
    text = Path(args.template).read_text()
    print(text.replace("{{TODAY}}", today.isoformat()).replace("{{DATA}}", prompt_data(report)))
    return 0


def cmd_should_send(args: argparse.Namespace) -> int:
    report = read_json(args.report)
    print("true" if args.force or len(report["stories"]) >= MIN_STORIES else "false")
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    report = read_json(args.report)
    raw = Path(args.prose).read_text() if args.prose and Path(args.prose).exists() else ""
    explained = prose.load(raw, {s["id"] for s in report["stories"]})
    if raw and not explained:
        print("render: Claude's context was malformed; sending numbers only", file=sys.stderr)
    digest = render.build(report, explained, args.link)
    html, text = render.html(digest), render.text(digest)
    if args.preview:
        Path(args.preview).write_text(html)
        Path(args.preview).with_suffix(".txt").write_text(text)
        print(f"preview: {args.preview}")
        return 0
    out = Path(args.out_dir)
    folder = out / "digests"
    folder.mkdir(parents=True, exist_ok=True)
    name = report["date"]
    if (out / "outbox" / f"{name}.json").exists():  # one immutable issue per day; keep it for retries
        print(f"render: {name} already queued; not replacing it")
        return 0
    (folder / f"{name}.html").write_text(html)
    (folder / f"{name}.txt").write_text(text)
    write_json(
        folder / f"{name}.json", {"subject": digest["subject"], "tldr": digest["tldr"], "report": report}
    )
    outbox.enqueue(out, date.fromisoformat(name), digest["subject"], stem=name)
    state = State.load(out / "state")
    for s in report["stories"]:
        state.mark_reported(s["id"], s["period"])
    state.save()
    print(f"render: {name} queued: {digest['subject']}")
    return 0


def cmd_send(args: argparse.Namespace) -> int:
    return outbox.send_pending(Path(args.root), args.to)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="rostats", description="romania-stats-digest: deterministic half")
    parser.add_argument("--now", help="pretend it is this ISO datetime (tests, replays)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("collect")
    p.add_argument("--state-dir", type=Path, required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--delay", type=float, default=1.0)
    p.set_defaults(func=cmd_collect)

    p = sub.add_parser("prompt")
    p.add_argument("template")
    p.add_argument("--report", required=True)
    p.set_defaults(func=cmd_prompt)

    p = sub.add_parser("should-send")
    p.add_argument("report")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_should_send)

    p = sub.add_parser("render")
    p.add_argument("--report", required=True)
    p.add_argument("--prose")
    p.add_argument("--out-dir", default="out")
    p.add_argument("--link")
    p.add_argument("--preview", help="write HTML (+ .txt) here instead of queueing")
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("send")
    p.add_argument("--root", default="out")
    p.add_argument("--to")
    p.set_defaults(func=cmd_send)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
