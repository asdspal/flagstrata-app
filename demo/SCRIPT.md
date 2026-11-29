# FlagStrata — Final Interleaved Video & Voiceover Script (2:56.5)

All 1080p 30fps video assets are already rendered and visually verified — no
OBS recording needed unless you want to re-shoot a beat.

## Ready-to-use videos (1920×1080, 30 fps)

- **Pre-interleaved master (silent):** `demo/interleaved_silent.mp4` (**176.5s / 2:56.5** — strictly under 3:00)
- **Full presentation track (silent):** `demo/presentation.mp4` (107.0s)
- **Full live demo track (silent):** `demo/demo_video.mp4` (87.5s)
- **Individual clips** in `demo/clips/` (in case you want to reorder or trim in Shotcut / Kdenlive):
  - `00_intro_story.mp4` (22.0s) — Kinetic motion intro: The Problem + How We Solve It (plain English, zero jargon)
  - `01_hook.mp4` (18.0s) — Optional technical table breakdown (included in `presentation.mp4`, skipped in the 2:56 master so total stays under 3:00)
  - `02_architecture.mp4` (20.0s) — Track 01 experiment (`sql_compiler_mode`, `control` vs `variant`)
  - `D1_side_by_side.mp4` (32.6s) — Live simultaneous side-by-side race (`variant` vs `control`)
  - `03_causal_refusal.mp4` (16.0s) — Causal DAG collider trap + HTTP 409 refusal
  - `D2_refusals.mp4` (25.1s) — Live refusals (`POST_EXPOSURE_COVARIATE` + `UNKNOWN_METRIC`)
  - `D3_flagsmith_results.mp4` (29.8s) — Flagsmith Console (`meta` → `compiler-vs-text-to-sql` 99% winner + `hillstrom_arm_test` cross-check)
  - `04_results.mp4` (18.0s) — Local + Cloud replicated results (+13.8 pp / +12.7 pp)
  - `05_closing.mp4` (13.0s) — $1.99 cost, 64/64 oracle, 1-cmd repro, Beta DX notes

---

## Exact Time-Coded Voiceover Script (for `demo/interleaved_silent.mp4`)

### Cut 1 — [0:00–0:22] `00_intro_story.mp4` (Kinetic Motion · 22s)
- **[0:00–0:11 — Part 1: The Problem]**
  > "Every product team asks the same simple question after a campaign: *did it actually work?* Today, if you point an AI text-to-SQL bot at your experiment logs, it happily hands back a confident number like +38% — even when the math underneath is silently broken by duplicate rows, collider bias, or hallucinated columns."
- **[0:11–0:22 — Part 2: How We Solve It]**
  > "FlagStrata solves this by never letting the AI write SQL directly. The model fills a tiny typed plan; a causal validator checks it — passing safe questions to a deterministic SQL compiler, and deflecting traps into a clean refusal. And we didn't just claim it works — we A/B tested it inside Flagsmith."

### Cut 2 — [0:22–0:42] `02_architecture.mp4` (Presentation · 20s)
> "Flagsmith is core on both sides of the loop: our compiler encodes Flagsmith's exact event-warehouse attribution rules, and we use Flagsmith itself to safely A/B test shipping it. On the 8,000-customer Hillstrom dataset, multivariate flag `sql_compiler_mode` in `meta` splits sessions 50/50 on the exact same LLM at temperature zero — **control** writes raw Postgres SQL, **variant** compiles a verified semantic plan — measured by Flagsmith on `valid_cohort_insight` and `query_latency_ms`."

### Cut 3 — [0:42–1:14] `D1_side_by_side.mp4` (Live Side-by-Side Demo · 32.6s)
> "Watch both arms race side by side on the exact same question: *what was the visit rate in the mens arm?* — variant compiler on the left, raw text-to-SQL control on the right. In three seconds, variant returns **17.6%** with a 95% confidence interval, clean parameterized read-only SQL with exposure deduplication and quarantine, and the exact operators applied. Meanwhile, control on the right keeps spinning — and fails with `CONTROL_SQL_INVALID`."

### Cut 4 — [1:14–1:30] `03_causal_refusal.mp4` (Presentation · 16s)
> "Beyond syntax, the harder trap is causal bias. Filtering purchase rate *among visitors* conditions on an event that happened *after* exposure — opening a collider trap that biases lift roughly five-fold. Our validator catches post-exposure variables before any SQL is emitted and returns a typed HTTP 409 refusal."

### Cut 5 — [1:30–1:55] `D2_refusals.mp4` (Live Refusals Demo · 25.1s)
> "Here it is live. Asking for purchase rate among visitors displays no number at all — refused as `POST_EXPOSURE_COVARIATE` naming `visit`, with zero SQL executed. Asking for an uncollected metric like clickthrough rate is refused cleanly as `UNKNOWN_METRIC` — visually and semantically distinct from a failure."

### Cut 6 — [1:55–2:25] `D3_flagsmith_results.mp4` (Live Flagsmith Console · 29.8s)
> "Now let's look at our Track 01 experiment in Flagsmith: `compiler-vs-text-to-sql`. Across 320 scripted analyst sessions against a 64-question execution-based oracle, Flagsmith confirms **99% winner probability** for the compiler variant — **+38.5% relative lift** on `valid_cohort_insight` while cutting session latency. And switching briefly to the Hillstrom dataset environment confirms our compiler's 17.6% matches Flagsmith's own rollup across all 8,000 customers."

### Cut 7 — [2:25–2:43] `04_results.mp4` (Presentation · 18s)
> "Both our reported local run — 44.4% vs 30.7%, a +13.8 percentage point lift, median latency dropping from 8.3 to 5.4 seconds — and an independent 320-session cloud replication at +12.7 points agree. On plain cohort rates, variant scored 24 out of 24 while control errored on all 36."

### Cut 8 — [2:43–2:56] `05_closing.mp4` (Presentation · 13s)
> "Total LLM spend was $1.99 against a hard $5 cap. Everything reproduces from a clean clone with `bash scripts/acceptance.sh --full`, it's live right now at the URL on screen, and we documented six Experimentation Beta DX findings in `docs/flagsmith-feedback.md`. That's FlagStrata."

---

## Fast mux command (once you record your voiceover `voiceover.wav` or `.mp3`)

If you record one clean audio track over `demo/interleaved_silent.mp4` (or export your mixed audio from Shotcut / Kdenlive / Audacity), you can mux it losslessly in 1 second:

```bash
ffmpeg -y -i demo/interleaved_silent.mp4 -i voiceover.wav \
  -c:v copy -c:a aac -b:a 192k -shortest docs/demo_final.mp4
```
