"""Phase 0 probe: fetch every series from a GitHub runner, parse it, and report.

Writes raw bodies to probe-out/ (uploaded as a short-lived artifact, the source of
test fixtures) and a Markdown table to $GITHUB_STEP_SUMMARY: HTTP status, size,
time, Romania's newest period and how many EU countries report it, so a 200
block page or a wrong filter is not mistaken for success.

    uv run python scripts/probe.py
"""

from __future__ import annotations

import os
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

from rostats import sources
from rostats.http import UA
from rostats.registry import EU27, SERIES

OUT = Path("probe-out")


def main() -> None:
    OUT.mkdir(exist_ok=True)
    now = datetime.now(UTC)
    rows = ["| series | HTTP | size | time | parsed |", "|---|---|---|---|---|"]
    client = httpx.Client(headers={"User-Agent": UA}, timeout=60, follow_redirects=True)
    for series in SERIES:
        if series.source == "ecb":
            urls = [sources.ecb_url(series.filters["key"], series)]
            if series.eu_key:
                urls.append(sources.ecb_url(series.eu_key, series))
        else:
            urls = [sources.eurostat_url(series)]
        for i, url in enumerate(urls):
            name = series.id if i == 0 else f"{series.id}-eu"
            started = time.monotonic()
            try:
                resp = client.get(url)
            except httpx.HTTPError as exc:
                rows.append(f"| {name} | ERR | - | - | {type(exc).__name__}: {exc} |")
                continue
            took = time.monotonic() - started
            ext = "csv" if series.source == "ecb" else "json"
            (OUT / f"{name}.{ext}").write_bytes(resp.content)
            try:
                if series.source == "ecb":
                    points = sources.parse_ecb_csv(resp.content)
                    last = max(points)
                    parsed = f"{len(points)} points, last {last} = {points[last]}"
                else:
                    panel = sources.parse_eurostat(resp.content)
                    last = max(panel["RO"])
                    peers = sum(last in panel.get(geo, {}) for geo in EU27)
                    eu = panel.get("EU27_2020", {}).get(last)
                    parsed = f"RO {last} = {panel['RO'][last]}, EU27 = {eu}, {peers}/27 countries"
            except Exception as exc:
                parsed = f"FAIL {type(exc).__name__}: {str(exc)[:160]}"
            size = len(resp.content) / 1024
            rows.append(f"| {name} | {resp.status_code} | {size:.0f} KiB | {took:.1f}s | {parsed} |")
            time.sleep(1)  # ~1 req/s, be polite
    client.close()
    text = f"## Probe {now:%Y-%m-%d %H:%M} UTC\n\n" + "\n".join(rows) + "\n"
    print(text)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a") as fh:
            fh.write(text)


if __name__ == "__main__":
    main()
