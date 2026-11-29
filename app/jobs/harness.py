"""The scripted experiment run: sessions, exposures, verdicts and the JSONL log."""

from __future__ import annotations

import argparse
import asyncio
import json
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

import asyncpg
import flagsmith.analytics
import httpx
from flagsmith import Flagsmith

from app.config import Settings, get_settings
from app.llm import PRICE_PER_MILLION
from app.oracle import OracleQuestion, load, score
from app.state import state_dsn


def _append_line(path: str, line: str) -> None:
    with Path(path).open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


async def oracle_answers(settings: Settings) -> dict[str, float]:
    conn = await asyncpg.connect(state_dsn(settings))
    try:
        rows = await conn.fetch("SELECT question_text, validated_answer FROM oracle_question WHERE validation_status = 'ok'")
        return {row["question_text"]: float(row["validated_answer"]) for row in rows if row["validated_answer"] is not None}
    finally:
        await conn.close()


def make_meta_client(settings: Settings) -> Flagsmith:
    from flagsmith import EventProcessorConfig

    flagsmith.analytics.EVENTS_REQUEST_TIMEOUT_SECONDS = 30.0  # type: ignore[misc]

    return Flagsmith(
        environment_key=settings.flagsmith_meta_env_key,
        api_url=f"{settings.flagsmith_api_url}/api/v1/",
        enable_events=True,
        event_processor_config=EventProcessorConfig(
            events_api_url=f"{settings.flagsmith_api_url}/api/",
            max_buffer_items=100,
        ),
    )


def serve_arm(client: Flagsmith, identity: str) -> str:
    flag = client.get_experiment_flag("sql_compiler_mode", identifier=identity)
    value = str(getattr(flag, "value", "control"))
    return value if value in ("control", "variant") else "control"


def _answer_value(response_body: dict[str, object] | None) -> object:
    if not isinstance(response_body, dict):
        return None
    answer = response_body.get("answer")
    if isinstance(answer, dict):
        return answer.get("value")
    return None


async def run_session(
    session_index: int,
    question: OracleQuestion,
    reference: float | None,
    settings: Settings,
    run_token: str,
    client: httpx.AsyncClient,
    meta_client: Flagsmith,
    semaphore: asyncio.Semaphore,
) -> dict[str, object]:
    identity = f"session-{run_token}-{session_index:04d}"
    async with semaphore:
        started = datetime.now(UTC)
        try:
            arm = await asyncio.to_thread(serve_arm, meta_client, identity)
        except Exception as exc:  # noqa: BLE001 - a failing session must not kill the run
            return {
                "run_token": run_token,
                "session_index": session_index,
                "identity": identity,
                "arm": "unknown",
                "family": question.family,
                "held_back": question.held_back,
                "question": question.question_text,
                "verdict": "error",
                "http_status": 0,
                "latency_ms": 0,
                "reference_value": reference,
                "answer_value": None,
                "reason_code": f"arm serve failed: {exc}"[:200],
                "model_id": None,
                "started_at": started.isoformat(),
            }
        started_perf = time.perf_counter()
        response_body: dict[str, object] | None = None
        http_status = 0
        try:
            response = await client.post(
                "/ask",
                json={
                    "environment_key": settings.flagsmith_hillstrom_env_key,
                    "feature_name": settings.hillstrom_flag_name,
                    "question": question.question_text,
                    "identity_key": identity,
                    "arm": arm,
                },
                timeout=60,
            )
            http_status = response.status_code
            response_body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            response_body = {"verdict": "error", "error": str(exc)[:200]}
        latency_ms = int((time.perf_counter() - started_perf) * 1000)

        scoring_input: dict[str, object] | None = dict(response_body) if response_body else None
        if scoring_input is not None and reference is not None:
            scoring_input["reference_value"] = reference
        verdict = score(question, scoring_input)
        try:
            if verdict.value in ("correct", "refused_correct"):
                await asyncio.to_thread(meta_client.track_event, "valid_cohort_insight", identifier=identity, value=1)
            await asyncio.to_thread(meta_client.track_event, "query_latency_ms", identifier=identity, value=latency_ms)
        except Exception:  # noqa: BLE001,S110 - metric delivery is best-effort; the run log is authoritative
            pass
        record: dict[str, object] = {
            "run_token": run_token,
            "session_index": session_index,
            "identity": identity,
            "arm": arm,
            "family": question.family,
            "held_back": question.held_back,
            "question": question.question_text,
            "verdict": verdict.value,
            "http_status": http_status,
            "latency_ms": latency_ms,
            "reference_value": reference,
            "answer_value": _answer_value(response_body),
            "reason_code": (response_body.get("reason_code") or response_body.get("error")) if isinstance(response_body, dict) else None,
            "model_id": None,
            "started_at": started.isoformat(),
        }
        return record


async def run(sessions: int, concurrency: int, settings: Settings) -> list[dict[str, object]]:
    oracle = load()
    references = await oracle_answers(settings)
    questions = list(oracle.questions)
    run_token = uuid.uuid4().hex[:8]
    semaphore = asyncio.Semaphore(concurrency)
    records: list[dict[str, object]] = []
    meta_client = make_meta_client(settings)
    try:
        async with httpx.AsyncClient(base_url=f"http://{settings.app_host}:{settings.app_port}") as client:
            tasks = []
            for index in range(sessions):
                question = questions[index % len(questions)]
                reference = references.get(question.question_text)
                tasks.append(run_session(index, question, reference, settings, run_token, client, meta_client, semaphore))
            for batch in asyncio.as_completed(tasks):
                record = await batch
                records.append(record)
                line = json.dumps(record, sort_keys=True)
                await asyncio.to_thread(_append_line, settings.run_log_path, line)
    finally:
        await asyncio.to_thread(meta_client.flush_events)
        await asyncio.to_thread(meta_client.close, 60)
    return records


def extrapolate(records: list[dict[str, object]], settings: Settings) -> dict[str, object]:
    # per-turn tokens come from the spend tracker inside the service; approximate
    # extrapolation from measured smoke turns when the log lines lack usage.
    per_turn_cost = (550 * PRICE_PER_MILLION["default"]["prompt"] + 300 * PRICE_PER_MILLION["default"]["completion"]) / 1_000_000
    estimated = per_turn_cost * settings.session_count
    return {
        "sessions": len(records),
        "per_turn_cost_estimate_usd": round(per_turn_cost, 6),
        "extrapolated_full_run_usd": round(estimated, 4),
        "cap_usd": settings.run_spend_cap_usd,
        "within_cap": estimated < settings.run_spend_cap_usd,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sessions", type=int, default=4)
    parser.add_argument("--concurrency", type=int, default=2)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = get_settings()
    records = asyncio.run(run(args.sessions, args.concurrency, settings))
    verdicts: dict[str, int] = {}
    exposures = {"control": 0, "variant": 0}
    for record in records:
        verdicts[str(record["verdict"])] = verdicts.get(str(record["verdict"]), 0) + 1
        exposures[str(record["arm"])] = exposures.get(str(record["arm"]), 0) + 1
    print(json.dumps({
        "verdicts": verdicts,
        "arms": exposures,
        **extrapolate(records, settings),
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
