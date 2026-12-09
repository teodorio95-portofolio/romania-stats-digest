from __future__ import annotations

import json

import pytest
from conftest import ecb_csv, jsonstat

from rostats import sources
from rostats.registry import BY_ID


def test_eurostat_dict_and_list_values_parse_the_same():
    series = BY_ID["inflatie"]
    panel = {"RO": {"2026-09": 7.4, "2026-10": 7.0}, "EU27_2020": {"2026-10": 4.0}, "EA20": {"2026-10": 2.1}}
    for as_list in (False, True):
        out = sources.parse_eurostat(jsonstat(series, panel, as_list=as_list))
        assert out["RO"] == {"2026-09": 7.4, "2026-10": 7.0}
        assert out["EU27_2020"] == {"2026-10": 4.0}
        assert "EA20" not in out  # aggregates other than EU27 are dropped


def test_eurostat_rejects_an_unpinned_dimension():
    body = json.loads(jsonstat(BY_ID["inflatie"], {"RO": {"2026-10": 7.0}}))
    body["size"][1] = 2
    with pytest.raises(sources.SourceError, match="pin it"):
        sources.parse_eurostat(json.dumps(body))


def test_eurostat_without_romania_is_an_error():
    with pytest.raises(sources.SourceError, match="no Romanian value"):
        sources.parse_eurostat(jsonstat(BY_ID["inflatie"], {"BG": {"2026-10": 3.0}}))


def test_eurostat_error_body():
    with pytest.raises(sources.SourceError, match="eurostat error"):
        sources.parse_eurostat(json.dumps({"error": [{"status": 400, "label": "bad filter"}]}))


def test_eurostat_url_pins_every_filter():
    url = sources.eurostat_url(BY_ID["somaj_tineri"])
    assert url.startswith("https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/une_rt_m?")
    assert "age=Y_LT25" in url and "s_adj=SA" in url and "sinceTimePeriod=2015-01" in url


def test_ecb_csv_skips_empty_observations():
    body = ecb_csv({"2026-09": 7.12, "2026-10": 7.05}) + "MIR.X,M,2026-11,\n"
    assert sources.parse_ecb_csv(body) == {"2026-09": 7.12, "2026-10": 7.05}
    with pytest.raises(sources.SourceError):
        sources.parse_ecb_csv("KEY,TIME_PERIOD,OBS_VALUE\n")


def test_eurostat_list_index():
    body = json.loads(jsonstat(BY_ID["inflatie"], {"RO": {"2026-10": 7.0}, "BG": {"2026-10": 3.0}}))
    body["dimension"]["geo"]["category"]["index"] = ["BG", "RO"]
    assert sources.parse_eurostat(json.dumps(body))["RO"] == {"2026-10": 7.0}
