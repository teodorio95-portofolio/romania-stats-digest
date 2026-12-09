from __future__ import annotations

import json
from pathlib import Path

import httpx

from rostats.registry import EU27, EU_AGGREGATE, Series
from rostats.stories import shift

FIXTURES = Path(__file__).parent / "fixtures"


def jsonstat(series: Series, panel: dict[str, dict[str, float]], as_list: bool = False) -> str:
    """A JSON-stat 2.0 body shaped like Eurostat's: freq + the pinned filters + geo + time."""
    geos = sorted(panel)
    periods = sorted({p for values in panel.values() for p in values})
    dims = ["freq", *series.filters, "geo", "time"]
    dimension = {d: {"category": {"index": {"X": 0}}} for d in dims[:-2]}
    dimension["geo"] = {"category": {"index": {g: i for i, g in enumerate(geos)}}}
    dimension["time"] = {"category": {"index": {p: i for i, p in enumerate(periods)}}}
    values: dict[str, float] = {}
    for gi, geo in enumerate(geos):
        for ti, period in enumerate(periods):
            if period in panel[geo]:
                values[str(gi * len(periods) + ti)] = panel[geo][period]
    body: dict = {
        "version": "2.0",
        "class": "dataset",
        "label": series.label,
        "id": dims,
        "size": [1] * (len(dims) - 2) + [len(geos), len(periods)],
        "dimension": dimension,
    }
    if as_list:
        body["value"] = [values.get(str(i)) for i in range(len(geos) * len(periods))]
    else:
        body["value"] = values
    return json.dumps(body)


def ecb_csv(points: dict[str, float]) -> str:
    lines = ["KEY,FREQ,TIME_PERIOD,OBS_VALUE"]
    lines += [f"MIR.X,M,{p},{v}" for p, v in sorted(points.items())]
    return "\n".join(lines) + "\n"


def history(series: Series, last: str, ro: float, eu: float, years: int = 6) -> dict[str, dict[str, float]]:
    """Romania climbs to `ro` at `last`; every EU member sits around `eu`."""
    per = {"M": 12, "Q": 4, "S": 2}[series.freq]
    periods = [shift(last, n) for n in range(years * per - 1, -1, -1)]
    panel: dict[str, dict[str, float]] = {g: {} for g in (*EU27, EU_AGGREGATE)}
    for i, p in enumerate(periods):
        step = i / (len(periods) - 1)
        for n, geo in enumerate(EU27):
            panel[geo][p] = round(eu + (n - 13) * 0.2, 3)
        panel["RO"][p] = round(ro * (0.6 + 0.4 * step), 4)
        panel[EU_AGGREGATE][p] = eu
    return panel


class FakeFetcher:
    """Serves canned bodies by URL prefix; an unknown URL is a 404, like the real thing would be."""

    def __init__(self, pages: dict[str, bytes | str]) -> None:
        self.pages = pages
        self.calls: list[str] = []

    def get(self, url: str) -> httpx.Response:
        self.calls.append(url)
        request = httpx.Request("GET", url)
        body = next((v for k, v in self.pages.items() if url.startswith(k)), None)
        if body is None:
            raise httpx.HTTPStatusError("404", request=request, response=httpx.Response(404, request=request))
        return httpx.Response(200, content=body.encode() if isinstance(body, str) else body, request=request)
