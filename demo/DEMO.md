# FlagStrata demo script

A presenter guide. No prior knowledge needed — follow it top to bottom.
Everything here has been tested end-to-end; the timings in brackets are what
you should expect.

**Hosted demo:** the live deployment is at **http://34.220.123.221:18080/** —
replace every `localhost:18080` below with it, and `localhost:8000` with
`34.220.123.221:8000` for the Flagsmith console. The pinned-identity URLs become
`http://34.220.123.221:18080/?identity=demo-presenter` and
`http://34.220.123.221:18080/?identity=demo-contrast`. Skip step 1 of the
pre-demo checklist (the stack is already running).

## What you are showing (one paragraph to memorize)

FlagStrata answers plain-language questions about a marketing experiment with
numbers a data team can trust. Every answer comes with the exact SQL, the
operators applied, and an audit trail — and questions that cannot be answered
safely are **refused, not guessed**. Behind the scenes, two pipelines compete
inside a Flagsmith experiment: a constrained compiler (variant) versus raw
text-to-SQL (control), and Flagsmith itself measures which one produces more
valid insights.

## Before the demo (5 minutes, once)

1. **The stack must be running.** Check: open http://localhost:18080/ — you
   should see the FlagStrata screen. If not, run `bash scripts/up.sh` in the
   repository root and wait two minutes.
2. **Log into Flagsmith once:** open http://localhost:8000/ and log in with
   - email `flagstrata-admin@localhost`
   - password: the value of `FLAGSMITH_ADMIN_PASSWORD` in `.env`
   Stay logged in; you will need it in act 3.
3. **Open the app with the demo identity:**
   http://localhost:18080/?identity=demo-presenter
   The `?identity=demo-presenter` part matters: it pins you to the **variant**
   pipeline so the demo is deterministic. Without it you get a random arm.
   Check the serving pill at the top reads `variation variant`.

## Act 1 — a question answered (about 30 seconds)

1. Click the **visit rate** suggestion button (or type: `What was the visit
   rate in the mens arm?`) and press **Ask**.
2. In about **3 seconds** the answer appears: **17.6%** with n=2637, a 95%
   interval bar, and the model that produced it.
3. Scroll the SQL block. Say: *"Every number carries its workings — the exact
   SQL, the operators the compiler applied, and a correlation id you can look
   up in the audit log."*
4. Point at the serving pill: *"This answer came through the compiler
   pipeline — the variant arm of a Flagsmith experiment running on the
   application itself."*

## Act 2 — refusals are the feature (about 1 minute)

1. Clear the box and ask: `What was the clickthrough rate in the mens arm?`
2. In a few seconds: **No number is shown** — refused as
   `UNKNOWN_METRIC`. Say: *"Clickthrough was never collected in this
   experiment. A text-to-SQL system would happily invent a plausible column.
   This one refuses."*
3. Now ask: `Among visitors, what was the purchase rate in the mens arm?`
4. Refused again — `POST_EXPOSURE_COVARIATE`. This is the best moment of the
   demo. Say: *"This sounds like a reasonable question, but it conditions on
   visiting — which happens after the e-mail. That's the collider trap: the
   answer would look rigorous and be wrong. The compiler knows the experiment's
   structure and refuses to compute it."*

## Act 3 — the experiment proves it (about 2 minutes)

1. Click **Open the experiment page** in the header (or open
   http://localhost:8000/ and navigate: Projects → flagstrata → Environment
   `meta` → Experiments → `compiler-vs-text-to-sql`).
2. The results page shows: **variant is outperforming control by +38.5% with
   99% probability of being the best variant**. Say: *"We ran 320 analyst
   sessions through both pipelines. The compiler produced significantly more
   valid insights — and Flagsmith, the same system serving the flags, is what
   measures it."*
3. Optional contrast beat — show the control arm live: open
   http://localhost:18080/?identity=demo-contrast in a new tab (this identity
   is pinned to **control**) and ask the same visit-rate question. Expect a
   **15–30 second wait**, and typically either an error (`the control arm's
   SQL returned no numeric answer`) or a number with no audit guarantees.
   Say: *"Same model, same question — the only difference is the constrained
   compiler versus raw text-to-SQL."* (Because this arm is live AI, the exact
   failure varies; the slowness and unreliability are the point.)
4. Switch the environment dropdown to `hillstrom`, open Experiments →
   `hillstrom_arm_test`: **mens is outperforming control by +63.4% with >99%
   probability**, 8,000 users enrolled. Say: *"And this is the experiment the
   app answers questions about — the ground truth lives in Flagsmith, measured
   from real exposure and outcome events."*

## Closing line

*"The compiler doesn't just answer questions — it knows which questions not
to answer, and the experiment proves it produces more valid insights than raw
text-to-SQL."*

## Troubleshooting

| symptom | fix |
| --- | --- |
| app doesn't load | `bash scripts/up.sh` in repo root, wait 2 min |
| pill doesn't say `variant` | check the URL has `?identity=demo-presenter` |
| answer takes >15s | you lost the pinned identity — re-open the exact URL |
| Flagsmith login fails | password is `FLAGSMITH_ADMIN_PASSWORD` in `.env` |
| experiment page shows stale numbers | click **Refresh** on the results page (rate-limited to once per minute) |
| control arm occasionally answers | normal — it's a live model; the contrast beat still lands on speed and audit |

## What not to do

- Don't use the app without `?identity=demo-presenter` — arm assignment is
  random per session and you may land on the slow control arm mid-demo.
- Don't ask questions outside the experiment's scope expecting an answer —
  but do it deliberately if you want to improvise a refusal: any metric that
  isn't visit/purchase rate (`revenue`, `clickthrough`, `frobnicate`…) is
  refused in a few seconds.
