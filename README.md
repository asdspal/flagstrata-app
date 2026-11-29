# FlagStrata

**Live demo:** http://34.220.123.221:18080/ — a throwaway cloud VM running exactly
what `bash scripts/acceptance.sh --full` produces locally, including its own fresh
320-session harness run. For the scripted presenter path use
`http://34.220.123.221:18080/?identity=demo-presenter` (see `demo/DEMO.md`).

The Flagsmith console is at http://34.220.123.221:8000/ — log in with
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

- **Two environments** in one project: `hillstrom` (the dataset plane) and
  `meta` (the meta-experiment plane).
- **Dataset plane:** the multivariate flag `hillstrom_arm` (mens / womens /
  control) is served per Hillstrom identity through three segment overrides.
  8,000 exposure events and 1,221 outcome events (visits / purchases) are
  ingested through the Flagsmith SDK with re-dated timestamps, and the
  experiment `hillstrom_arm_test` measures `visit_rate` and `purchase_rate`
  per arm on the Flagsmith results page — this is the ground truth the app
  answers questions about.
- **Meta-experiment plane:** each analyst session is assigned to `control` or
  `variant` by the multivariate flag `sql_compiler_mode` inside the running
  experiment `compiler-vs-text-to-sql`. The harness tracks `valid_cohort_insight`
  and `query_latency_ms` outcome events per session identity, so the same
  Flagsmith results machinery that hosts the dataset experiment also measures
  whether the compiler pipeline outperforms raw text-to-SQL.

## The experiment result

**Headline — the dataset-plane experiment** (the A/B test the app answers
questions about), measured by Flagsmith from the ingested exposure and outcome
events and cross-checked against the compiler's own SQL: visit rate **10.8%**
in the control arm (n=2636), **17.6%** with the mens e-mail (n=2637) and
**14.9%** with the womens e-mail (n=2637) — both e-mail treatments lift visits
significantly over control, and the mens e-mail beats the womens e-mail, the
opposite of the naive reading you get if you condition on post-treatment
visits (the collider trap this dataset is known for).

**The meta-experiment** — which pipeline produces more valid insights — is the
reported run of the harness: 320 sessions, token `8bcae710` (see
`docs/readout.md` / `docs/readout.json`).

| arm | sessions | valid-insight rate | 95% CI |
| --- | --- | --- | --- |
| control (text-to-SQL) | 176 | 0.307 | [0.243, 0.378] |
| variant (plan compiler) | 144 | 0.444 | [0.366, 0.526] |

**Lift (variant − control): +0.138, 95% CI [+0.032, +0.244]** — the compiler
pipeline produced significantly more valid insights. It was also faster
(p50 5.4 s vs 8.3 s per session). The sample-ratio check passed (176/144).
On plain rate questions the effect is starkest: the variant answered 24 of 24
correctly while the control arm errored on all 36.

## Cost

Total measured LLM spend for the reported run plus the discarded warmup run:
**$1.99** against a hard spend cap of $5.00 enforced per process
(294k prompt tokens, 424k completion tokens on `glm-5p3-flash`). That is about
$0.004 per analyst session. See `docs/cost_report.md`.

## Repository layout

- `app/` — FastAPI service, plan compiler, SQL emitters, oracle, harness, UI endpoints
- `app/static/` — the single-screen analyst UI (no build step)
- `app/oracle/questions.yaml` — 64 oracle questions in six families, one family held back
- `data/` — pinned dataset loader and deterministic sampling
- `scripts/` — acceptance, schema/view installers, stack control
- `docs/` — run log, readout, cost report, demo-video notes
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
- Subgroup-rate questions exceed the compiler's current surface in some cases;
  those sessions surface as honest errors rather than guessed numbers.
- The dataset plane's sample is 8,000 of the 64,000-row cohort (deterministic,
  seed-pinned); the full-cohort digest path exists but the reported run uses
  the 8,000-identity sample.
