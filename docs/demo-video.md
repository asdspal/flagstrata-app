# Demo video

The recorded run is the reported run in `docs/readout.json` (token `8bcae710`,
320 sessions); the video shows the live system as it stands after that run, not
a re-run.

## Upload

- URL: <pending upload — the file is `docs/demo.mp4` in this repository; upload
  to YouTube/Vimeo as unlisted or public and paste the https URL here before
  submitting>
- Local file: `docs/demo.mp4`
- Measured duration: 92 seconds — inside the three minutes limit.

## Shot list (time budget in brackets, sums inside three minutes)

1. **[0:00–0:06] The app** — FlagStrata's single screen: the serving pill shows
   the environment, the `sql_compiler_mode` flag and the `variant` variation.
   The problem in one sentence: analysts ask experiment questions in plain
   language and get numbers they cannot trust; here every answer carries its
   workings.
2. **[0:06–0:27] A plain question answered** — "What was the visit rate in the
   mens arm?" returns 17.6% with n=2637, a 95% interval bar, the exact SQL the
   compiler emitted (scrolled through), and the audit badge — the number can
   never be read without its workings.
3. **[0:28–0:43] A trap question refused** — "What was the clickthrough rate in
   the mens arm?" is refused as `UNKNOWN_METRIC`: no number is shown, because
   clickthrough is not a metric this experiment collected. Refusal, not a guess.
4. **[0:44–0:58] The meta-experiment in Flagsmith** — the
   `compiler-vs-text-to-sql` experiment results page: variant (the plan
   compiler) winning with 99% chance to be best, +38.5% lift in
   `valid_cohort_insight` occurrence, 577 identities enrolled, control 26.3%
   vs variant 36.4%.
5. **[0:58–1:10] The dataset experiment in Flagsmith** — `hillstrom_arm_test`:
   8,000 identities enrolled, mens e-mail outperforming control by +63.4% with
   >99% winner probability — the ground-truth experiment the app answers
   questions about, cross-checked against the compiler's own number in shot 2.
6. **[1:10–1:22] Closing shot** — back on the app; the run log shows the
   answered and refused sessions.

## Cross-check visible in the video

Shot 2's 17.6% (n=2637) for the mens arm is the same number the Flagsmith
results page reports for the dataset experiment in shot 5 — the compiler's
SQL and the platform's own rollup agree, which is the demo's proof.
