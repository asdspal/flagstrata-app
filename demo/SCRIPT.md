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

## Exact Time-Coded Voiceover Script (calibrated to ~1.9 words/sec — calm, unhurried pace)

### Cut 1 — [0:00–0:22] `00_intro_story.mp4` (Kinetic Motion · 22s)
- **[0:00–0:11 — Part 1: The Problem · 20 words]**
  > "Point raw AI text-to-SQL at experiment logs, and it returns confident numbers — even when the math underneath is silently broken."
- **[0:11–0:22 — Part 2: How We Solve It · 21 words]**
  > "FlagStrata never lets AI write SQL. It compiles a typed causal plan, refuses traps — and we A/B tested it inside Flagsmith."

### Cut 2 — [0:22–0:42] `02_architecture.mp4` (Presentation · 20s · 36 words)
> "Flagsmith is core on both sides. Our compiler encodes Flagsmith's event attribution rules, while flag `sql_compiler_mode` splits sessions 50/50 on the same model: raw SQL control versus compiled plan variant, measured on valid cohort insights."

### Cut 3 — [0:42–1:14] `D1_side_by_side.mp4` (Live Side-by-Side · 32.6s · 49 words)
> "Watch both arms race side by side on the 8,000-customer Hillstrom dataset — variant left, control right. Same question: mens arm visit rate. In three seconds, the compiler returns 17.6% with a 95% interval, clean read-only SQL, and audited operators. Control keeps spinning — and fails with `CONTROL_SQL_INVALID`."

### Cut 4 — [1:14–1:30] `03_causal_refusal.mp4` (Presentation · 16s · 29 words)
> "Beyond syntax is causal safety. Filtering purchases among visitors conditions on a post-treatment event — a collider trap that biases lift five-fold. Our validator blocks it before any SQL runs."

### Cut 5 — [1:30–1:55] `D2_refusals.mp4` (Live Refusals · 25.1s · 40 words)
> "Live in the app: asking for purchase rate among visitors returns no number — refused as `POST_EXPOSURE_COVARIATE` naming `visit`, zero SQL executed. Asking for an uncollected metric like clickthrough is cleanly refused as `UNKNOWN_METRIC`, clearly distinct from an error."

### Cut 6 — [1:55–2:25] `D3_flagsmith_results.mp4` (Live Flagsmith Console · 29.8s · 49 words)
> "Now our Track 01 experiment in Flagsmith: `compiler-vs-text-to-sql`. Across 320 sessions against a 64-question oracle, Flagsmith confirms 99% winner probability for the compiler — +38.5% relative lift on `valid_cohort_insight`, with lower latency. Switching to the Hillstrom dataset confirms our compiler's 17.6% matches Flagsmith's own rollup."

### Cut 7 — [2:25–2:43] `04_results.mp4` (Presentation · 18s · 34 words)
> "Both our local run — +13.8 percentage points, cutting median latency from 8.3 to 5.4 seconds — and our cloud replication at +12.7 points agree. On plain rates: 24 of 24 versus zero of 36."

### Cut 8 — [2:43–2:56] `05_closing.mp4` (Presentation · 13s · 23 words)
> "Total LLM spend: $1.99. One command reproduces everything, it's live at the URL on screen, plus six Flagsmith Beta DX notes. That's FlagStrata."

---

## Fast mux command (once you record your voiceover `voiceover.wav` or `.mp3`)

If you record one clean audio track over `demo/interleaved_silent.mp4` (or export your mixed audio from Shotcut / Kdenlive / Audacity), you can mux it losslessly in 1 second:

```bash
ffmpeg -y -i demo/interleaved_silent.mp4 -i voiceover.wav \
  -c:v copy -c:a aac -b:a 192k -shortest docs/demo_final.mp4
```
