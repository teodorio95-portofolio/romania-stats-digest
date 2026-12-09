from __future__ import annotations

import json
from datetime import date

from conftest import FakeFetcher, ecb_csv, history, jsonstat

from rostats import cli, sources
from rostats.registry import SERIES
from rostats.state import State

TODAY = date(2026, 12, 11)
LATEST = {"M": "2026-10", "Q": "2026-Q2", "S": "2026-S1"}


def pages(skip: str | None = None) -> dict[str, str]:
    out = {}
    for series in SERIES:
        if series.id == skip:
            continue
        panel = history(series, LATEST[series.freq], ro=8.0, eu=4.0)
        if series.source == "ecb":
            out[sources.ecb_url(series.filters["key"], series)] = ecb_csv(panel["RO"])
            out[sources.ecb_url(series.eu_key, series)] = ecb_csv(panel["EU27_2020"])
        else:
            out[sources.eurostat_url(series)] = jsonstat(series, panel)
    return out


def test_collect_render_and_no_repeat(tmp_path):
    state = State.load(tmp_path / "out" / "state")
    report = cli.collect(FakeFetcher(pages()).get, state, TODAY)
    state.save()
    assert len(report["checked"]) == len(SERIES)
    assert len(report["stories"]) == cli.MAX_CARDS
    assert report["carried"] == len(SERIES) - cli.MAX_CARDS
    assert not report["failed"]

    path = tmp_path / "report.json"
    path.write_text(json.dumps(report))
    assert cli.main(["render", "--report", str(path), "--out-dir", str(tmp_path / "out")]) == 0
    html = (tmp_path / "out" / "digests" / "2026-12-11.html").read_text()
    assert "România în cifre" in html and "Eurostat" in html
    outbox = json.loads((tmp_path / "out" / "outbox" / "2026-12-11.json").read_text())
    assert outbox["status"] == "pending" and outbox["subject"].startswith("România în cifre, 11.12")

    # next week: the reported ones are gone, the carried ones come out
    state = State.load(tmp_path / "out" / "state")
    again = cli.collect(FakeFetcher(pages()).get, state, TODAY)
    assert {s["id"] for s in again["stories"]}.isdisjoint({s["id"] for s in report["stories"]})
    assert len(again["stories"]) == len(SERIES) - cli.MAX_CARDS


def test_failures_count_up_to_an_alert(tmp_path):
    state = State.load(tmp_path)
    for streak in (1, 2, 3):
        report = cli.collect(FakeFetcher(pages(skip="gaz")).get, state, TODAY)
        assert report["failed"] == [
            {"source": "gaz", "error": report["failed"][0]["error"], "streak": streak}
        ]
    assert [a["source"] for a in report["alerts"]] == ["gaz"]
    cli.collect(FakeFetcher(pages()).get, state, TODAY)
    assert state.failures == {}


def test_should_send_needs_two_stories(tmp_path, capsys):
    path = tmp_path / "r.json"
    for n, expected in ((0, "false"), (1, "false"), (2, "true")):
        path.write_text(json.dumps({"stories": [{}] * n}))
        cli.main(["should-send", str(path)])
        assert capsys.readouterr().out.strip() == expected
    path.write_text(json.dumps({"stories": []}))
    cli.main(["should-send", str(path), "--force"])
    assert capsys.readouterr().out.strip() == "true"


def test_second_render_same_day_keeps_the_first_issue(tmp_path):
    report = cli.collect(FakeFetcher(pages()).get, State.load(tmp_path / "out" / "state"), TODAY)
    path = tmp_path / "r.json"
    path.write_text(json.dumps(report))
    cli.main(["render", "--report", str(path), "--out-dir", str(tmp_path / "out")])
    first = (tmp_path / "out" / "digests" / "2026-12-11.html").read_text()
    report["stories"] = report["stories"][:2]
    path.write_text(json.dumps(report))
    cli.main(["render", "--report", str(path), "--out-dir", str(tmp_path / "out")])
    assert (tmp_path / "out" / "digests" / "2026-12-11.html").read_text() == first
