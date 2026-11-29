# FlagStrata — Interleaved Presentation + Demo Production Guide (~2:45)

Everything you need to produce the two tracks (motion-design presentation +
OBS live demo), record synced voiceover per segment, and cut/merge the final
under-3-minute submission video (Shotcut / Kdenlive — note: Shotwell is an
image manager, use Shotcut or Kdenlive for video cutting).

## Assets already rendered for you (1920×1080, 30 fps)

- **Combined presentation video:** `demo/presentation.mp4` (85s total)
- **Individual presentation clips (ready to interleave):**
  1. `demo/clips/01_hook.mp4` (18s) — The Problem (`flagsmith_events` traps)
  2. `demo/clips/02_architecture.mp4` (20s) — The Track 01 Experiment (`sql_compiler_mode`)
  3. `demo/clips/03_causal_refusal.mp4` (16s) — The Collider Trap DAG + HTTP 409 refusal
  4. `demo/clips/04_results.mp4` (18s) — Local + Cloud replicated results (+13.8 pp / +12.7 pp)
  5. `demo/clips/05_closing.mp4` (13s) — $1.99 cost, 64/64 oracle, 1-cmd repro, Beta DX notes

---

## Step 1 — Record the Live Demo Video in OBS (~80s raw across 3 beats)

**OBS setup (1920×1080, 30 fps, MP4/MKV):**
Pre-open three windows before hitting Record (zoom 100%, bookmarks bar hidden):

- **Side-by-side pair (tile Left 960×1080 + Right 960×1080):**
  - **Left window (Variant):** `http://34.220.123.221:18080/?identity=demo-presenter`
    Confirm the pill reads `Track 01 experiment: environment meta, flag sql_compiler_mode, variation variant`.
  - **Right window (Control):** `http://34.220.123.221:18080/?identity=demo-contrast`
    Confirm the pill reads `variation control`.
- **Full-screen window (1920×1080) with 2 tabs:**
  - **Tab A:** `http://34.220.123.221:18080/?identity=demo-presenter`
  - **Tab B:** Flagsmith Console `http://34.220.123.221:8000/` (logged in with `flagstrata-admin@localhost` + password from `.env`), open on **`meta` → Experiments → `compiler-vs-text-to-sql`**.

### Record these 3 live demo clips in OBS:

- **Clip D1 — Side-by-Side Race (30s):**
  Show the tiled Left (`variant`) + Right (`control`) windows. Click **visit rate** in both, then click **Ask** on Right (`control`) first, and half a second later click **Ask** on Left (`variant`).
  - Left finishes in ~3s: **`17.7%`**, interval bar, parameterized SQL, audit operators. Scroll Left's SQL slowly while Right keeps spinning.
  - Right finishes ~15s later: **`The question could not be answered — the control arm's SQL did not execute`** (`CONTROL_SQL_INVALID`). Pause 3 seconds so both outcomes sit side by side cleanly.

- **Clip D2 — Refusals Full-Screen (22s):**
  Switch to Full-Screen Tab A (`variant`).
  1. Click **purchase rate among visitors** → **Ask** → ~2s: **`No number is shown`** (`POST_EXPOSURE_COVARIATE · named variable visit`). Pause 4s.
  2. Click **unknown metric** (`clickthrough rate`) → **Ask** → ~2s: **`No number is shown`** (`UNKNOWN_METRIC · named variable clickthrough`). Pause 3s.

- **Clip D3 — Flagsmith Results Page Full-Screen (28s):**
  Switch to Tab B (`meta` → `compiler-vs-text-to-sql`).
  1. Hold 6s on the top summary card (**Users enrolled**, **Winning variation: variant**, **Chance to be best**, **Lift vs control**).
  2. Scroll slowly down to show `valid_cohort_insight` (primary Occurrence) and `query_latency_ms` (Mean guardrail).
  3. *(Optional 6s sanity check)* Switch environment dropdown to `hillstrom` → `hillstrom_arm_test` showing 8,000 enrolled and `mens` winning (+63.4%, matching our compiler's 17.7%).

---

## Step 2 — Interleaved Assembly & Voiceover Script (Total: ~2:45)

Record audio per block in order, then interleave Presentation (P) and Demo (D) clips:

### Cut 1 — [0:00–0:18] `01_hook.mp4` (Presentation · 18s)
> "Flagsmith Experimentation stores raw exposures and outcomes in a single event table. Analysts want to ask plain-English cohort questions over that data — but raw text-to-SQL breaks on self-joins, duplicate at-least-once exposures, and post-treatment collider traps. We built **FlagStrata**, where every answer carries its workings, and unsafe questions are refused, not guessed."

### Cut 2 — [0:18–0:38] `02_architecture.mp4` (Presentation · 20s)
> "Instead of guessing which architecture works better, we tested it as a Track 01 Flagsmith experiment on the app itself. Flag `sql_compiler_mode` in the `meta` environment splits sessions 50/50 on the exact same LLM at temperature zero: **control** writes raw Postgres SQL directly, while **variant** emits a typed semantic plan validated before deterministic SQL compilation — measured by Flagsmith on `valid_cohort_insight` and `query_latency_ms`."

### Cut 3 — [0:38–1:08] `Clip D1` — Side-by-Side Race (OBS Demo · 30s)
> "Here are both arms side by side on the 8,000-customer Hillstrom dataset — variant on the left, control on the right, using pinned identities to illustrate both arms at once. Same question: *what was the visit rate in the mens arm?* In three seconds, the compiler returns **17.7%** with a 95% confidence interval, clean read-only SQL with exposure deduplication and quarantine, and its operator audit trail. Meanwhile, control on the right is still thinking — and fails with `CONTROL_SQL_INVALID`."

### Cut 4 — [1:08–1:24] `03_causal_refusal.mp4` (Presentation · 16s)
> "Even harder than syntax is causal safety. Conditioning on whether a customer visited *after* receiving an email opens a classic collider trap that breaks randomization and biases lift. Our validator catches post-exposure variables before any SQL is emitted and returns a typed HTTP 409 refusal."

### Cut 5 — [1:24–1:46] `Clip D2` — Live Refusals (OBS Demo · 22s)
> "Watch this live. When we ask for purchase rate *among visitors*, FlagStrata displays no number — refused as `POST_EXPOSURE_COVARIATE` naming `visit`, with zero SQL executed. Same for an uncollected metric like clickthrough rate — refused cleanly as `UNKNOWN_METRIC`, clearly distinguished from an error."

### Cut 6 — [1:46–2:14] `Clip D3` — Flagsmith Results Page (OBS Demo · 28s)
> "Now let's open our Track 01 experiment in Flagsmith: `compiler-vs-text-to-sql`. We ran 320 scripted analyst sessions against a 64-question execution-based oracle. Flagsmith's Bayesian engine confirms the **variant** compiler is winning with statistical significance on `valid_cohort_insight`, while cutting session latency. And switching to the Hillstrom dataset environment confirms our compiler's 17.7% matches Flagsmith's own rollup to the decimal."

### Cut 7 — [2:14–2:32] `04_results.mp4` (Presentation · 18s)
> "Across both our local reported run — 44.4% vs 30.7%, a +13.8 percentage point lift, 99% chance to win, and median latency dropping from 8.3 to 5.4 seconds — and our independent 320-session cloud replication at +12.7 points, the compiler wins cleanly. On plain cohort rates, variant scored 24 out of 24 while control errored on all 36."

### Cut 8 — [2:32–2:45] `05_closing.mp4` (Presentation · 13s)
> "The entire 320-session run cost just $1.99 against a hard $5 cap. Everything reproduces from a clean clone with `bash scripts/acceptance.sh --full`, it's live right now at the URL on screen, and we included six concrete Experimentation Beta DX notes in `docs/flagsmith-feedback.md`. That's FlagStrata."
