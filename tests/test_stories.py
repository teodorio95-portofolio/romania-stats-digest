from __future__ import annotations

from datetime import date

import pytest
from conftest import history

from rostats import stories
from rostats.email import render
from rostats.registry import BY_ID

TODAY = date(2026, 12, 11)


@pytest.mark.parametrize(
    ("period", "end"),
    [("2026-10", date(2026, 10, 31)), ("2026-12", date(2026, 12, 31)), ("2026-Q2", date(2026, 6, 30)),
     ("2026-Q4", date(2026, 12, 31)), ("2026-S1", date(2026, 6, 30)), ("2026-02", date(2026, 2, 28))],
)  # fmt: skip
def test_period_end(period, end):
    assert stories.period_end(period) == end


def test_shift_wraps_years():
    assert stories.shift("2026-01", 1) == "2025-12"
    assert stories.shift("2026-10", 12) == "2025-10"
    assert stories.shift("2026-Q1", 1) == "2025-Q4"
    assert stories.shift("2026-S1", 2) == "2025-S1"


def test_fresh_story_with_gap_rank_and_record():
    series = BY_ID["preturi_locuinte"]
    panel = history(series, "2026-Q2", ro=12.1, eu=4.7)
    s = stories.build(series, panel, TODAY, reported=set())
    assert s["period"] == "2026-Q2" and s["fresh"]
    assert s["gap"] == pytest.approx(7.4)
    assert s["rank"] == {"place": 1, "low": 27, "of": 27}
    assert s["record"]["dir"] == "max" and s["record"]["since"] is None
    assert s["score"] >= 5
    assert render.rank_text(s["rank"]) == "Cea mai mare valoare din UE (27 de țări cu date)"


def test_old_or_reported_period_is_not_fresh():
    series = BY_ID["preturi_locuinte"]
    panel = history(series, "2025-Q4", ro=6.7, eu=5.0)
    assert not stories.build(series, panel, TODAY, reported=set())["fresh"]  # ended 345 days ago
    panel = history(series, "2026-Q2", ro=12.1, eu=4.7)
    assert not stories.build(series, panel, TODAY, reported={"2026-Q2"})["fresh"]


def test_record_since_a_past_period():
    series = BY_ID["somaj"]
    hist = {stories.shift("2026-10", n): 5.0 for n in range(60)}
    hist["2021-03"] = 7.5  # the last time it was this high
    hist["2026-10"] = 7.2
    rec = stories.record(series, hist, "2026-10")
    assert rec == {"dir": "max", "since": "2021-03", "start": min(hist)}
    assert render.record_text(rec) == "Cel mai mare nivel din martie 2021 încoace"


def test_no_record_inside_the_recent_range():
    series = BY_ID["somaj"]
    hist = {stories.shift("2026-10", n): 5.0 + (n % 3) * 0.1 for n in range(60)}
    hist["2026-10"] = 5.1
    assert stories.record(series, hist, "2026-10") is None


def test_rank_from_the_bottom_and_too_few_countries():
    series = BY_ID["pib"]
    panel = history(series, "2026-Q3", ro=-2.0, eu=1.5)
    s = stories.build(series, panel, TODAY, reported=set())
    assert s["rank"] == {"place": 27, "low": 1, "of": 27}
    assert render.rank_text(s["rank"]) == "Cea mai mică valoare din UE (27 de țări cu date)"
    thin = {geo: v for geo, v in panel.items() if geo in ("RO", "BG", "EU27_2020")}
    assert stories.build(series, thin, TODAY, reported=set())["rank"] is None


def test_level_series_changes_are_relative():
    series = BY_ID["curent"]
    panel = {
        "RO": {"2025-S2": 0.2893, "2026-S1": 0.2836, "2025-S1": 0.1918},
        "EU27_2020": {"2026-S1": 0.2832},
    }
    s = stories.build(series, panel, TODAY, reported=set())
    assert s["prev"] == pytest.approx(-1.97, abs=0.01)
    assert s["yoy"] == pytest.approx(47.86, abs=0.01)
    assert render.value_text(series, s["value"]) == "0,2836 €/kWh"
    assert render.gap_text(series, s) == "UE27: 0,2832 €/kWh; România e cu 0,1% peste medie"


def test_unfinished_period_is_ignored():
    series = BY_ID["somaj"]
    panel = history(series, "2026-12", ro=6.0, eu=6.0)
    assert stories.build(series, panel, TODAY, reported=set())["period"] == "2026-11"


def test_tied_bottom_rank():
    assert render.rank_text({"place": 26, "low": 1, "of": 27}).startswith("Cea mai mică")
