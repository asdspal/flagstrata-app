# Flagsmith Experimentation (Beta) — Builder DX & Bug Notes

Concrete friction points and edge cases encountered while building FlagStrata
against self-hosted `flagsmith:2.295.2` and the Python SDK (`flagsmith 6.x`).
Recorded for the Flagsmith engineering team.

## 1. `max_buffer_items=1` silently drops exposure events

When configuring `EventProcessorConfig(max_buffer_items=1)` during early
harness spikes to force immediate delivery, exposure events were silently
dropped rather than flushed synchronously. Raising `max_buffer_items` (e.g.
`100`) and calling `flush_events()` + `close(timeout_seconds=...)` fixed
delivery completely. A validation error or warning on `max_buffer_items <= 1`
(or an explicit sync/immediate mode for CLI/batch scripts) would prevent
silent data loss in scripted harnesses.

## 2. Events API returns HTTP 404 on fresh environments without a warehouse connection

On a newly created environment, posting to `/api/v1/events/` returns `404`
with `"This environment does not store events in Flagsmith"` until a warehouse
connection is created for that environment. In self-hosted automation, a more
specific status/error or an opt-in default local-Postgres storage toggle on
environment creation would make headless setup much cleaner.

## 3. SDK `EVENTS_REQUEST_TIMEOUT_SECONDS` (3s default) causes duplicate writes under batch load

During bulk ingestion (8,000 exposures + 1,221 outcomes) against local
Postgres, the events endpoint occasionally took slightly over 3 seconds to
commit a batch. The Python SDK timed out at 3s and retried the batch after the
server had already committed the first request — doubling row counts for that
batch. Raising `EVENTS_REQUEST_TIMEOUT_SECONDS` (to 30s) and using smaller
chunked flushes eliminated duplicates. Idempotency keys on event batches or a
higher default timeout for batch flushes would make SDK retries safe.

## 4. `started_at` is read-only on experiments when replaying historical datasets

Flagsmith's attribution window excludes exposures older than
`experiment.started_at`, and the Events API accepts timestamps up to 10 days
old — which is great for replaying real datasets. However, `started_at` is
read-only in the experiment serializer, so re-dated events placed 1–8 days in
the past fall outside a newly started experiment unless `started_at` is
adjusted in Postgres. Allowing an optional `started_at` (within the accepted
10-day window) on experiment creation/start would make historical dataset
replays and automated test suites work purely through the REST API.

## 5. `timestamp` vs `collected_at` and same-batch attribution

When exposure and conversion events are buffered in the same SDK batch, client
timestamps can collide (`conversion.timestamp == exposure.timestamp`). The
platform's attribution uses `>=` (which matches our compiler's
`o.timestamp >= c.first_exposure_at`), and two-phase flushing (exposures ->
flush -> outcomes -> flush) ensures clean causal ordering. Documenting the
inclusive `>=` boundary and recommending two-phase flushes for batch scripts
in the Experimentation troubleshooting guide would save builders debugging
time.

## 6. Event table discovery on self-hosted Postgres

Self-hosted Flagsmith stores SDK experimentation events in
`public.experimentation_sdkexperimentationevent` rather than the ClickHouse
docs' `flagsmith_exp.events`. We bridged this cleanly with a canonical SQL
view (`compose/events_view.sql`) so compiler queries stay warehouse-agnostic.
Documenting the self-hosted Postgres table schema alongside the ClickHouse DDL
would help self-hosted BYO-warehouse builders adopt Experimentation faster.
