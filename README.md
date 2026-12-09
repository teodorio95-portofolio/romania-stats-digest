# romania-stats-digest

> Weekly email with fresh official statistics about Romania compared with the EU: inflation, jobs, growth, house prices, mortgage costs, public finances and energy prices. Only periods from the last few months make it in, each one at most once. The email is in Romanian.

| Sources | Schedule | Delivery | State | Auth |
|---|---|---|---|---|
| Eurostat Statistics API (JSON-stat 2.0), ECB Data API (MIR), Claude web search for context | Friday 07:00 UTC, dispatched by [gh-workflow-scheduler](../gh-workflow-scheduler); sent only with at least 2 new statistics | Gmail SMTP | `data` branch: `state/`, `digests/`, `outbox/` | `CLAUDE_CODE_OAUTH_TOKEN` (subscription), Gmail app password |

```mermaid
flowchart LR
  W[Cloudflare Worker cron] -->|workflow_dispatch| A[digest.yml]
  A --> C[rostats collect<br>Eurostat · ECB]
  C --> S[(state/series.json<br>reported periods)]
  C --> D{>= 2 fresh<br>statistics?}
  D -->|yes| E[claude -p explain.md<br>WebSearch: context]
  E -->|JSON| R[rostats render]
  R --> Q[(outbox/ + digests/)]
  Q --> G[Gmail SMTP]
```

## What it shows

Each statistic is one card: Romania's newest value and period, the change against the previous period, the EU27 average and the gap to it, Romania's place among EU members, and a record line when one applies (for example "highest since March 2021"). Claude adds one or two sentences of context with links, a TL;DR and up to four articles worth reading.

| Topic | Series (source code) |
|---|---|
| Prices | HICP inflation (`prc_hicp_minr`) |
| Labour | unemployment, youth unemployment (`une_rt_m`), hourly labour cost (`lc_lci_r2_q`) |
| Economy | real GDP (`namq_10_gdp`), retail volume (`sts_trtu_m`), industrial production (`sts_inpr_m`), tourist nights (`tour_occ_nim`) |
| Housing and credit | house prices (`prc_hpi_q`), residential building permits (`sts_cobp_m`), APRC of new RON housing loans (ECB MIR) |
| Public finances | deficit (`gov_10q_ggnfa`), debt (`gov_10q_ggdebt`) |
| Energy | household electricity (`nrg_pc_204`) and gas (`nrg_pc_202`) prices |

**Freshness rule:** Romania's newest period must have ended within 125 days for monthly series, 200 for quarterly ones and 250 for half-yearly ones. A period is reported once (`state/series.json`). There are no annual series. An email carries at most 8 cards, ranked by records, EU top or bottom 3 and big moves. The rest wait for the next Friday.

The series overlap with [finance-digest](../finance-digest) (FX, ECB rates, ETFs, Fidelis) and [residential-digest](../residential-digest) (individual projects and permits) on purpose: only through the Romania-versus-EU angle.

## Prerequisites

- [uv](https://docs.astral.sh/uv/) and `gh` (authenticated)
- Repo secrets: `CLAUDE_CODE_OAUTH_TOKEN` (`claude setup-token`), `MAIL_USERNAME`, `MAIL_PASSWORD` (Gmail app password)

```bash
pbpaste | tr -d ' \n\r' | gh secret set CLAUDE_CODE_OAUTH_TOKEN
```

## Quick start

```bash
make install
make test          # synthetic JSON-stat fixtures, no network
make preview       # renders tests/fixtures/preview_*.json into preview.html
make probe         # probe.yml: every series from a runner IP, parsed, with EU coverage
make run FORCE=true
```

## Layout

```text
src/rostats/
  registry.py   every series: dataset, pinned filters, frequency, how to read it
  sources.py    Eurostat JSON-stat and ECB CSV parsers -> {geo: {period: value}}
  stories.py    newest RO period, changes, EU gap, rank, records, freshness, score
  state.py      reported periods and failure streaks (state/series.json)
  prose.py      validate Claude's context (no link, no claim)
  outbox.py     pending -> sent, retried up to 5 times
  email/        Jinja2 templates + CSS (inlined for Gmail)
prompt/         explain.md (context with links)
scripts/        probe.py, commit-data.sh
```

## ⚠️ Notes

- Every number comes from Eurostat or the ECB. Claude only writes context, and context without a source link is dropped.
- Eurostat revises data. The digest reports a period once and does not re-send revisions.
- The filters for `sts_cobp_m`, `lc_lci_r2_q` and `tour_occ_nim` come from research, not from a runner. Run `make probe` before relying on them. A wrong filter fails only that series. Three failures in a row put a "surse degradate" banner in the email.
- On the Mac, a local egress hook blocks `ec.europa.eu`, so `make collect` may fail locally. Use `make probe` or `make run`.
- Known gaps from review: a quiet week with every source failing still ends green (only the run summary shows it); a card carried to next Friday is recomputed, so a newer period supersedes it; record lines do not account for series breaks.
