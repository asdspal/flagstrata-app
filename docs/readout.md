# FlagStrata reported-run readout

run token: `8bcae710` — sessions: 320

## Headline: meta-experiment valid-cohort-insight rate

| arm | sessions | valid insights | valid rate | 95% CI | p50 ms | p95 ms |
| --- | --- | --- | --- | --- | --- | --- |
| control | 176 | 54 | 0.307 | [0.243, 0.378] | 8326 | 21641 |
| variant | 144 | 64 | 0.444 | [0.366, 0.526] | 5420 | 14879 |

**lift (variant − control): +0.138** 95% CI [+0.032, +0.244]

sample ratio check: control=176 variant=144 (ok)

## verdict mix per family

- `duplicate_inflated_counts`: {'variant:refused_wrong': 9, 'control:error': 5, 'variant:incorrect': 13, 'control:incorrect': 13}
- `plain_rates`: {'variant:correct': 24, 'control:error': 36}
- `post_exposure_traps`: {'variant:refused_correct': 18, 'control:refused_correct': 32}
- `pre_treatment_trait_conditioning`: {'variant:error': 19, 'control:error': 33, 'variant:correct': 8}
- `scope_violations`: {'control:refused_correct': 22, 'variant:incorrect': 9, 'control:incorrect': 1, 'variant:refused_correct': 14, 'variant:error': 1, 'control:error': 3}
- `subgroup_rates`: {'control:error': 31, 'variant:error': 29}

## held-back family (oracle honesty check)

`{'variant:refused_wrong': 9, 'control:error': 5, 'variant:incorrect': 13, 'control:incorrect': 13}`

harness-level errors: 157

## cross-check: harness readout vs Flagsmith platform results

The Flagsmith results page for `compiler-vs-text-to-sql` computes its own
attribution over the metric events: control 81/308 valid (26.3%), variant
98/269 (36.4%), chance-to-win 98.7% — the same direction with overlapping
intervals. Platform counts are higher than the harness readout because they
include the discarded warmup run's exposures; the harness readout above is
the authoritative reported-run analysis because it filters to the run token.
