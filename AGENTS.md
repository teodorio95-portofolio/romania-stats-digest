# romania-stats-digest — agent context

Weekly Romanian-language email with fresh official statistics about Romania
compared with the EU27 (Eurostat Statistics API, ECB MIR). Runs on: GitHub Actions,
dispatched on Friday at 07:00 UTC by gh-workflow-scheduler.

## Commands
- `make test` — pytest on synthetic JSON-stat fixtures, no network (safe). `make lint` / `make fmt` — ruff.
- `make preview` — renders `tests/fixtures/preview_*.json` into `preview.html` (offline; `NO_OPEN=1` skips `open`).
- `make probe` — dispatches `probe.yml`: every series from a runner IP, with the newest RO period and EU coverage.
- `make run [FORCE=true]` — dispatches `digest.yml`: a real email and commits to branch `data`.
- CLI `rostats` (`src/rostats/cli.py`): `collect`, `prompt`, `should-send`, `render`, `send`.

## Layout
- `src/rostats/registry.py` — every series: dataset, pinned filters, freq, kind (rate/level), floor, freshness windows.
- `src/rostats/sources.py` — Eurostat JSON-stat 2.0 and ECB CSV -> `{geo: {period: value}}`.
- `src/rostats/stories.py` — newest RO period, change, EU gap, rank among EU27, records, freshness, score.
- `src/rostats/state.py` — `state/series.json`: reported periods, failure streaks, latest values.
- `src/rostats/prose.py`, `outbox.py`, `email/` — Claude-context validation, SMTP outbox, templates.

## How it works
- Freshness: the newest RO period must end within 125 / 200 / 250 days (M / Q / S). No annual series.
  Each period is reported once. At most 8 cards per email; the rest carry to next Friday.
- `should-send` needs at least 2 fresh stories, unless `force`.
- Order: retry pending emails -> collect -> should-send -> Claude context (WebSearch/WebFetch only)
  -> render (marks periods reported) -> commit -> SMTP -> commit delivery status.
- Every number comes from Python. Claude only prints JSON; context without a link is dropped.

## Gotchas
- Every Eurostat dimension except geo/time must be pinned in `filters`, or `parse_eurostat` refuses the body.
- `prc_hicp_manr` stopped at 2025-12 (ECOICOP v2 migration); use `prc_hicp_minr` with `coicop18`.
- The `sts_cobp_m`, `lc_lci_r2_q` and `tour_occ_nim` filters are unverified until `make probe` passes.
- A local egress hook blocks `ec.europa.eu` on the Mac: do not run collectors or the probe locally.

## Related repos
- `gh-workflow-scheduler` — entry `romania-stats-digest` in `src/schedules.ts`.
- `flow-doctor` — `romania_stats` check.
- `finance-digest`, `residential-digest` — sibling digests; this one keeps the Romania-vs-EU angle only.

## Do not
- Do not let Claude write state or files; it only prints JSON.
- Do not edit branch `data` by hand or add a `schedule:` trigger.
- Do not add annual series: the digest promises recent statistics only.
