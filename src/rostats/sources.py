"""Fetch and parse: Eurostat JSON-stat 2.0 and ECB SDMX CSV, into one panel shape.

A panel is {geo: {period: value}} with periods as the sources print them:
'2026-10' (month), '2026-Q2' (quarter), '2026-S1' (half-year).
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Callable
from urllib.parse import urlencode

import httpx

from rostats.registry import ECB_API, EU27, EU_AGGREGATE, EUROSTAT_API, HISTORY_START, Series

Panel = dict[str, dict[str, float]]
Get = Callable[[str], httpx.Response]
GEOS = (*EU27, EU_AGGREGATE)


class SourceError(Exception):
    pass


def eurostat_url(series: Series) -> str:
    params = [("format", "JSON"), ("lang", "en"), ("sinceTimePeriod", HISTORY_START[series.freq])]
    params += sorted(series.filters.items())
    return f"{EUROSTAT_API.format(dataset=series.dataset)}?{urlencode(params)}"


def parse_eurostat(body: bytes | str) -> Panel:
    """JSON-stat 2.0: values are keyed by the flat position over every dimension.

    Every dimension except geo and time must be pinned to one category by the query,
    otherwise two different slices would land on the same (geo, period) cell.
    """
    data = json.loads(body)
    if "error" in data:
        raise SourceError(f"eurostat error: {str(data['error'])[:160]}")
    ids, sizes = data["id"], data["size"]
    for dim, size in zip(ids, sizes, strict=True):
        if dim not in ("geo", "time") and size != 1:
            raise SourceError(f"dimension {dim} has {size} categories; pin it in the filters")
    strides = [1] * len(ids)
    for i in range(len(ids) - 2, -1, -1):
        strides[i] = strides[i + 1] * sizes[i + 1]
    geo_index = _index(data["dimension"]["geo"]["category"])
    time_index = _index(data["dimension"]["time"]["category"])
    g, t = ids.index("geo"), ids.index("time")
    values = data.get("value") or {}
    if isinstance(values, list):
        values = {str(i): v for i, v in enumerate(values) if v is not None}
    panel: Panel = {}
    for geo, gi in geo_index.items():
        if geo not in GEOS:
            continue
        for period, ti in time_index.items():
            value = values.get(str(gi * strides[g] + ti * strides[t]))
            if value is not None:
                panel.setdefault(geo, {})[period] = float(value)
    if "RO" not in panel:
        raise SourceError("no Romanian value in the response")
    return panel


def _index(category: dict) -> dict[str, int]:
    """JSON-stat allows the index as a map or an ordered list."""
    index = category.get("index")
    if isinstance(index, list):
        return {code: i for i, code in enumerate(index)}
    if isinstance(index, dict):
        return index
    raise SourceError("unsupported JSON-stat category index")


def ecb_url(key: str, series: Series) -> str:
    return ECB_API.format(flow=series.dataset, key=key, start=HISTORY_START[series.freq])


def parse_ecb_csv(body: bytes | str) -> dict[str, float]:
    text = body.decode() if isinstance(body, bytes) else body
    out = {}
    for row in csv.DictReader(io.StringIO(text)):
        value = (row.get("OBS_VALUE") or "").strip()
        if value:
            out[row["TIME_PERIOD"]] = float(value)
    if not out:
        raise SourceError("ECB response has no observations")
    return out


def fetch(get: Get, series: Series) -> Panel:
    if series.source == "ecb":
        panel = {"RO": parse_ecb_csv(get(ecb_url(series.filters["key"], series)).content)}
        if series.eu_key:
            panel[EU_AGGREGATE] = parse_ecb_csv(get(ecb_url(series.eu_key, series)).content)
        return panel
    return parse_eurostat(get(eurostat_url(series)).content)
