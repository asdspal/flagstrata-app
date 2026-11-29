# FlagStrata

**Live demo:** https://flagstrata.tantragya.in/ (direct IP: http://34.220.123.221:18080/) —
a throwaway cloud VM running exactly what `bash scripts/acceptance.sh --full`
produces locally, including its own fresh 320-session harness run. For the
deterministic variant path use `https://flagstrata.tantragya.in/?identity=demo-presenter`
(or `?identity=demo-contrast` for the control arm).

**Demo video (2:59):** https://www.youtube.com/watch?v=1kr5wR2fpfM

The Flagsmith console is at http://flagstrata.tantragya.in:8000/ — log in with
`flagstrata-admin@localhost` / `xXdRxBFqJSpjZqqj0yFl1JIMujWRzqU1` to see both experiment results
pages (Environment `meta` → `compiler-vs-text-to-sql` for the pipeline experiment,
`hillstrom` → `hillstrom_arm_test` for the dataset experiment). These credentials
are published because the VM is a ephemeral demo host with no real data; the
experiment results auto-refresh every 15 minutes.

**One command:** `bash scripts/acceptance.sh --full`

FlagStrata answers natural-language questions about a marketing experiment
(the Hillstrom e-mail dataset) with numbers a data team can trust. Questions go
through one of two pipelines behind a Flagsmith feature flag — a constrained
semantic-plan compiler (variant) or free-form text-to-SQL (control) — and
Flagsmith itself runs the meta-experiment that measures which pipeline produces
more valid insights.

## Prerequisites

- Docker with the compose plugin
- Python 3.14 and `uv` (the virtualenv is created by the acceptance script when missing)
- An OpenAI-compatible LLM endpoint key in `.env` (see `.env.example`; Fireworks `glm-5p3-flash` was used for the reported run)
- Node/`npx` only for the optional accessibility scan

## What the one command does

`bash scripts/acceptance.sh --full` brings up the local Flagsmith stack
(postgres + API + task processor), creates the experiment schema, installs the
events view, provisions the flags/segments/experiments idempotently, loads the
pinned Hillstrom cohort as re-dated exposure and outcome events, validates the
oracle question set, starts the analyst API and single-screen UI on
`http://127.0.0.1:18080/`, and prints `ACCEPTANCE OK` as its last line.
`--smoke` is the fast path that skips the cohort load.

## How Flagsmith is used

### Why Flagsmith is core (not a bolt-on flag)

- **Built directly on Flagsmith's event contract:** Flagsmith deliberately keeps
  its core UI lean (safe feature flags + Bayesian business metrics rather than a
  full BI suite) while storing raw exposures and outcomes in its event
  warehouse (`experimentation_sdkexperimentationevent`). FlagStrata encodes
  **Flagsmith's exact attribution invariants** — earliest `$flag_exposure`,
  cross-variation quarantine, inclusive post-exposure attribution, and
  pre-treatment `traits` anchoring — straight into its deterministic SQL
  compiler. That is why the compiler's `17.6%` matches Flagsmith's own results
  page to the decimal.
- **Closed-loop AI architecture rollout:** Swapping raw text-to-SQL for a
  constrained semantic compiler carries a real accuracy-vs-latency trade-off
  that shouldn't be shipped on vibes. Flagsmith's `sql_compiler_mode` flag +
  Bayesian engine (`valid_cohort_insight` Occurrence + `query_latency_ms` Mean
  guardrail + SRM check) turns that architecture decision into a measurable,
  reversible rollout backed by 99% win probability.

FlagStrata uses **two separate environments** in one Flagsmith project so the
Track 01 experiment never collides with the dataset being queried:

1. **The Track 01 Experiment (`meta` environment — what we are submitting):**
   Every analyst session is assigned 50/50 to `control` (raw text-to-SQL) or
   `variant` (semantic-plan compiler) by the multivariate flag
   `sql_compiler_mode` inside the running experiment `compiler-vs-text-to-sql`.
   Both arms run the **exact same LLM at temperature 0** with identical rules
   and table DDL. The harness tracks `valid_cohort_insight` (`Occurrence`,
   primary) and `query_latency_ms` (`Mean`, guardrail) through the Flagsmith
   Python SDK, so Flagsmith's Bayesian engine measures which architecture
   produces more valid cohort insights.
2. **The Workload Dataset (`hillstrom` environment — the subject matter):**
   To avoid synthetic rigged puzzles, we ingest 8,000 real customers from the
   published Hillstrom e-mail experiment (8,000 exposures + 1,221 visit/purchase
   outcomes) through the Flagsmith SDK on multivariate flag `hillstrom_arm`
   (`mens` / `womens` / `control`) via three segment overrides. Its Flagsmith
   results page (`hillstrom_arm_test`) serves as an independent ground-truth
   cross-check: the compiler's SQL answers match Flagsmith's own rollup.

## The experiment result

### Track 01 experiment: `compiler-vs-text-to-sql` (`sql_compiler_mode`)

Reported run of the harness: **320 analyst sessions**, token `8bcae710` (see
`docs/readout.md` and `docs/readout.json`):

| arm | sessions | valid-insight rate | 95% CI | median latency |
| --- | --- | --- | --- | --- |
| control (raw text-to-SQL) | 176 | 0.307 | [0.243, 0.378] | 8.3 s |
| variant (plan compiler) | 144 | **0.444** | [0.366, 0.526] | **5.4 s** |

- **Lift (variant − control): +0.138 (+13.8 percentage points), 95% CI [+0.032, +0.244]** — statistically significant; sample-ratio check passed (176/144).
- **Flagsmith results page agrees:** **99% chance to be best**, +38.5% relative lift.
- **Independent cloud replication (live VM):** a fresh 320-session run on the hosted EC2 instance replicated the direction and significance — **variant 52.4% (86/164) vs control 39.7% (62/156), +12.7 pp** (and faster: ~6.9 s vs ~10.0 s average).
- **Where the lift comes from:** on plain rate questions, variant answered **24/24** correctly while control hit `CONTROL_SQL_INVALID` on **36/36** (writing invalid Postgres SQL against the single-table exposure/conversion event schema with JSON `traits`), even though control refused trap questions correctly 54 times under the same model and rules.

### Dataset ground-truth cross-check (`hillstrom_arm_test`)

Measured by Flagsmith from the ingested Hillstrom events and matched to the
decimal by the compiler's SQL: visit rate **10.8%** in `control` (n=2636),
**17.6%** in `mens` (n=2637, +63.4% vs control, >99% win probability), and
**14.9%** in `womens` (n=2637). Conditioning on post-treatment `visit` flips
this ranking (the collider trap); the compiler refuses such questions as
`POST_EXPOSURE_COVARIATE`.

## Cost

Total measured LLM spend for the reported run plus the discarded warmup run:
**$1.99** against a hard spend cap of $5.00 enforced per process
(294k prompt tokens, 424k completion tokens on `glm-5p3-flash`). That is about
$0.004 per analyst session. See `docs/cost_report.md`.

## Repository layout

- `app/` — FastAPI service, plan compiler, SQL emitters, oracle, harness, UI endpoints
- `ui/static/` — the single-screen analyst UI (no build step)
- `app/oracle/questions.yaml` — 64 oracle questions in six families, one family held back
- `data/` — pinned dataset loader and deterministic sampling
- `scripts/` — acceptance, schema/view installers, stack control
- `docs/` — run log, readout, cost report, demo-video notes, `flagsmith-feedback.md` (Experimentation Beta DX notes)
- `tests/` — unit / integration / e2e gates per milestone

## Limitations

- No authentication or multi-tenancy: this is a single-operator demo deployment.
- The dataset-derived events are synthetic re-dated ingestions into a local
  Flagsmith, not production traffic; the dataset itself and the derived export
  are not vendored (the loader regenerates them; the Hillstrom dataset licence
  for redistribution is unresolved, so only the loader ships).
- The control arm's failures are measurement, not a rigged baseline: both arms
  use the same model with the same retry and budget policy, and the control
  prompt is a reasonable text-to-SQL instruction.
- The local reported run split 176/144 (strictly below the 160-per-arm power
  target, though well above Flagsmith's 50-identity floor and SRM-clean); the
  independent cloud replication split 156/164 and reproduced the lift (+12.7 pp).
- Subgroup-rate questions exceed the compiler's current surface in some cases;
  those sessions surface as honest errors rather than guessed numbers.
- The dataset plane's sample is 8,000 of the 64,000-row cohort (deterministic,
  seed-pinned); the full-cohort digest path exists but the reported run uses
  the 8,000-identity sample.
