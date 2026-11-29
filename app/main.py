"""FlagStrata API application."""

from __future__ import annotations

import asyncio
import hashlib
import json
import math
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import asyncpg
import httpx
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.audit import build_audit
from app.config import Settings, get_settings
from app.emit import EMITTER_VERSION, compile_plan
from app.executor import SqlExecutionError, fetch_readonly
from app.llm import ModelCallError, ModelClient, SpendTracker
from app.log import append_run_log
from app.plan import SemanticPlan, parse_plan
from app.prompts import build_prompt
from app.semantics import load_hillstrom_context
from app.state import json_text, state_fetchrow, utcnow
from app.validate import RequestScope, validate

app = FastAPI(title="FlagStrata")

FIXED_QUESTION = "What was the visit rate in the mens arm?"
SKELETON_SQL = """
SELECT 1.0 * COUNT(DISTINCT CASE WHEN e.event = $4 THEN e.identifier END)
       / COUNT(DISTINCT x.identifier) AS value,
       COUNT(DISTINCT x.identifier) AS n_identities,
       MAX(e.timestamp) AS data_as_of
FROM (
    SELECT identifier, MIN(timestamp) AS t0
    FROM flagsmith_events
    WHERE environment_key = $1
      AND event = '$flag_exposure'
      AND feature_name = $2
      AND value = $3
    GROUP BY identifier
) x
LEFT JOIN flagsmith_events e
  ON e.identifier = x.identifier
 AND e.environment_key = $1
 AND e.event = $4
 AND e.timestamp >= x.t0
"""


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment_key: str = Field(min_length=1, max_length=64)
    feature_name: str = Field(min_length=1, max_length=128)
    question: str = Field(min_length=4, max_length=500)
    identity_key: str = Field(min_length=1, max_length=128)
    arm: str = "auto"


def correlation_id(request: Request) -> str:
    value = getattr(request.state, "correlation_id", None)
    return str(value) if value else uuid.uuid4().hex[:8]


@app.middleware("http")
async def add_correlation_id(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    supplied = request.headers.get("x-correlation-id")
    request.state.correlation_id = supplied[:64] if supplied else uuid.uuid4().hex[:8]
    response = await call_next(request)
    response.headers["X-Correlation-Id"] = request.state.correlation_id
    return response


def error_response(status_code: int, code: str, message: str, request: Request, details: dict[str, Any] | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "correlation_id": correlation_id(request),
                "details": details or {},
            }
        },
    )


@app.exception_handler(SqlExecutionError)
async def sql_execution_error_handler(request: Request, exc: SqlExecutionError) -> JSONResponse:
    return error_response(503, "WAREHOUSE_UNAVAILABLE", str(exc), request)


def rate_interval(value: float, n: int) -> dict[str, float | str]:
    if n <= 0:
        return {"level": 0.95, "low": 0.0, "high": 1.0, "method": "normal_approx"}
    margin = 1.96 * math.sqrt(max(value * (1 - value), 0.0) / n)
    return {
        "level": 0.95,
        "low": max(0.0, value - margin),
        "high": min(1.0, value + margin),
        "method": "normal_approx",
    }


def plan_hash(plan: SemanticPlan) -> str:
    return hashlib.sha256(json_text(plan.model_dump(mode="json")).encode()).hexdigest()


def audit_block(plan: SemanticPlan, data_as_of: str, model_id: str = "deterministic-stub") -> dict[str, Any]:
    return build_audit(plan, "", [], data_as_of, model_id)


async def run_skeleton_query(
    environment_key: str,
    feature_name: str,
    variation: str = "mens",
    metric_event: str = "visit",
) -> tuple[dict[str, Any], str]:
    rows = await fetch_readonly(SKELETON_SQL, (environment_key, feature_name, variation, metric_event))
    row = rows[0] if rows else None
    value = float(row["value"]) if row is not None and row["value"] is not None else 0.0
    n = int(row["n_identities"]) if row is not None else 0
    data_as_of = row["data_as_of"] if row is not None else None
    if isinstance(data_as_of, datetime):
        data_as_of_text = data_as_of.isoformat()
    else:
        data_as_of_text = datetime.now(UTC).isoformat()
    sql_hash = hashlib.sha256(SKELETON_SQL.encode()).hexdigest()
    body: dict[str, Any] = {
        "verdict": "answered",
        "arm": variation,
        "answer": {"metric": f"{metric_event}_rate", "value": value, "unit": "rate", "n_identities": n},
        "lift": None,
        "interval": rate_interval(value, n),
        "sql": SKELETON_SQL.strip(),
        "rows_returned": len(rows),
        "data_as_of": data_as_of_text,
    }
    return body, sql_hash


async def run_compiled_query(plan: SemanticPlan) -> tuple[dict[str, Any], str, str]:
    sql, params = compile_plan(plan)
    rows = await fetch_readonly(sql, params)
    requested_variation = plan.variations[0]
    row = next((item for item in rows if item["variation"] == requested_variation), rows[0] if rows else None)
    value = float(row["value"]) if row is not None and row["value"] is not None else 0.0
    n = int(row["n_identities"]) if row is not None else 0
    variance = float(row["adjusted_variance"]) if row is not None and row["adjusted_variance"] is not None else 0.0
    data_as_of = row["data_as_of"] if row is not None else None
    if isinstance(data_as_of, datetime):
        data_as_of_text = data_as_of.isoformat()
    else:
        data_as_of_text = datetime.now(UTC).isoformat()
    sql_hash = hashlib.sha256(sql.encode()).hexdigest()
    if plan.metric.aggregation.value == "rate":
        interval = rate_interval(value, n)
    else:
        margin = 1.96 * math.sqrt(max(variance, 0.0) / n) if n else 0.0
        interval = {"level": 0.95, "low": value - margin, "high": value + margin, "method": "normal_approx"}
    body: dict[str, Any] = {
        "verdict": "answered",
        "arm": requested_variation,
        "answer": {
            "metric": plan.metric.event,
            "value": value,
            "unit": plan.metric.aggregation.value,
            "n_identities": n,
        },
        "lift": None,
        "interval": interval,
        "sql": sql,
        "rows_returned": len(rows),
        "data_as_of": data_as_of_text,
    }
    if row is not None and row["variance_reduction"] is not None:
        body["variance_reduction"] = float(row["variance_reduction"])
    return body, sql, sql_hash


VOCABULARY: dict[str, Any] = {
    "events": ["$flag_exposure", "visit", "purchase"],
    "traits": ["channel", "zip_code", "newbie", "history_segment", "history", "recency"],
    "variations": ["control", "mens", "womens"],
    "feature_name": "hillstrom_arm",
}

SPEND_TRACKER = SpendTracker(cap_usd=get_settings().run_spend_cap_usd)


def evaluate_arm(identity_key: str) -> str:
    """Serve the meta-experiment arm; the SDK records the exposure (R-010)."""
    from flagsmith import Flagsmith

    settings = get_settings()
    client = Flagsmith(environment_key=settings.flagsmith_meta_env_key, api_url=f"{settings.flagsmith_api_url}/api/v1/")
    flags = client.get_identity_flags(identity_key, transient=True)
    value = flags.get_feature_value("sql_compiler_mode")
    return str(value) if value in ("control", "variant") else "control"


def refusal_text(text: str) -> tuple[str, str | None] | None:
    stripped = text.strip()
    upper = stripped.upper()
    if not upper.startswith("REFUSE"):
        return None
    tokens = stripped.split()
    variable = None
    if len(tokens) >= 3:
        candidate = tokens[2].strip('`".,;:').lower()
        if candidate != "none" and candidate.replace("_", "").replace("-", "").isalnum():
            variable = candidate.removesuffix("_rate")
    for code in ("POST_EXPOSURE_COVARIATE", "SCOPE_MISMATCH", "UNSUPPORTED_OPERATOR", "UNKNOWN_METRIC"):
        if code in upper:
            return (code, variable)
    return ("SCOPE_MISMATCH", variable)


def first_numeric(rows: list[Any]) -> float | None:
    if not rows:
        return None
    row = rows[0]
    for value in dict(row).values():
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value)
    return None


async def insert_question(request_body: AskRequest) -> int:
    row = await state_fetchrow(
        """
        INSERT INTO cohort_question (environment_key, feature_name, question_text, session_identity, created_at)
        VALUES ($1,$2,$3,$4,$5)
        RETURNING id
        """,
        (
            request_body.environment_key,
            request_body.feature_name,
            request_body.question,
            request_body.identity_key,
            utcnow(),
        ),
    )
    if row is None:
        raise RuntimeError("cohort_question insert returned no id")
    return int(row["id"])


async def insert_plan(question_id: int, plan: SemanticPlan, verdict_status: str, refusal_reason: str | None) -> int:
    row = await state_fetchrow(
        """
        INSERT INTO semantic_plan
            (question_id, environment_key, schema_version, plan_json, operators_json,
             validator_verdict, refusal_reason, created_at)
        VALUES ($1,$2,$3,$4,$5,$6,$7,$8)
        RETURNING id
        """,
        (
            question_id,
            plan.scope.environment_key,
            plan.schema_version,
            json_text(plan.model_dump(mode="json")),
            json_text([str(operator) for operator in plan.operators]),
            verdict_status,
            refusal_reason,
            utcnow(),
        ),
    )
    if row is None:
        raise RuntimeError("semantic_plan insert returned no id")
    return int(row["id"])


async def insert_compiled_query(plan_id: int, environment_key: str, sql: str, sql_hash: str) -> int:
    row = await state_fetchrow(
        """
        INSERT INTO compiled_query
            (plan_id, environment_key, dialect, sql_text, sql_sha256, emitter_version, created_at)
        VALUES ($1,$2,'postgresql',$3,$4,$5,$6)
        RETURNING id
        """,
        (plan_id, environment_key, sql, sql_hash, EMITTER_VERSION, utcnow()),
    )
    if row is None:
        raise RuntimeError("compiled_query insert returned no id")
    return int(row["id"])


async def insert_session_run(
    request_body: AskRequest,
    *,
    arm: str,
    question_id: int,
    plan_id: int | None,
    compiled_query_id: int | None,
    started_at: datetime,
    latency_ms: int,
    model_id: str,
) -> None:
    await state_fetchrow(
        """
        INSERT INTO session_run
            (identity_key, environment_key, arm, question_id, plan_id, compiled_query_id,
             retry_count, latency_ms, model_id, started_at, ended_at)
        VALUES ($1,$2,$3,$4,$5,$6,0,$7,$8,$9,$10)
        RETURNING id
        """,
        (
            request_body.identity_key,
            request_body.environment_key,
            arm,
            question_id,
            plan_id,
            compiled_query_id,
            latency_ms,
            model_id,
            started_at,
            utcnow(),
        ),
    )


@app.post("/ask")
async def ask(request_body: AskRequest, request: Request) -> Response:
    settings = get_settings()
    started_at = utcnow()
    question_id = await insert_question(request_body)
    scope = RequestScope(request_body.environment_key.strip(), request_body.feature_name.strip())
    arm = request_body.arm if request_body.arm in ("control", "variant") else await asyncio.to_thread(evaluate_arm, request_body.identity_key)
    settings_for_prompt = get_settings()
    prompt = build_prompt(arm, request_body.question, VOCABULARY, environment_key=request_body.environment_key)
    client = ModelClient(settings=settings_for_prompt, tracker=SPEND_TRACKER)
    try:
        turn = await asyncio.to_thread(client.call_arm, arm, prompt)
    except ModelCallError as exc:
        return error_response(504, "MODEL_TURN_FAILED", "the model turn exhausted its counted retries", request, {"detail": str(exc)})

    refusal = refusal_text(turn.text)
    if refusal is not None:
        refusal_code, refusal_variable = refusal
        ended_at = utcnow()
        latency_ms = max(0, int((ended_at - started_at).total_seconds() * 1000))
        refusal_body: dict[str, Any] = {
            "verdict": "refused",
            "reason_code": refusal_code,
            "reason": f"the {arm} arm refused the question as {refusal_code}",
            "named_variable": refusal_variable,
            "audit": {"operators": [], "instruction_version": "flagstrata-instructions-v1"},
            "correlation_id": correlation_id(request),
        }
        await insert_session_run(
            request_body,
            arm=arm,
            question_id=question_id,
            plan_id=None,
            compiled_query_id=None,
            started_at=started_at,
            latency_ms=latency_ms,
            model_id=turn.model_id,
        )
        append_run_log(
            settings.run_log_path,
            {
                "correlation_id": refusal_body["correlation_id"],
                "question": request_body.question,
                "arm": arm,
                "rows": 0,
                "verdict": "refused",
                "reason_code": refusal_code,
                "model_id": turn.model_id,
                "latency_ms": latency_ms,
            },
        )
        return JSONResponse(status_code=409, content=refusal_body)

    if arm == "control":
        from app.plan import strip_code_fence as strip_fence

        sql_text = strip_fence(turn.text)
        try:
            rows = await fetch_readonly(sql_text)
        except SqlExecutionError as exc:
            return error_response(422, "CONTROL_SQL_INVALID", "the control arm's SQL failed the read-only guards", request, {"detail": str(exc)})
        except asyncpg.PostgresError as exc:
            return error_response(422, "CONTROL_SQL_INVALID", "the control arm's SQL did not execute", request, {"detail": str(exc)[:300]})
        value = first_numeric(rows)
        if value is None:
            return error_response(422, "CONTROL_SQL_INVALID", "the control arm's SQL returned no numeric answer", request)
        ended_at = utcnow()
        latency_ms = max(0, int((ended_at - started_at).total_seconds() * 1000))
        control_body: dict[str, Any] = {
            "verdict": "answered",
            "arm": arm,
            "answer": {"metric": "custom_sql", "value": value, "unit": "number", "n_identities": len(rows)},
            "lift": None,
            "interval": None,
            "sql": sql_text,
            "rows_returned": len(rows),
            "audit": {"operators": ["text_to_sql"], "instruction_version": "flagstrata-instructions-v1"},
            "correlation_id": correlation_id(request),
        }
        await insert_session_run(
            request_body,
            arm=arm,
            question_id=question_id,
            plan_id=None,
            compiled_query_id=None,
            started_at=started_at,
            latency_ms=latency_ms,
            model_id=turn.model_id,
        )
        append_run_log(
            settings.run_log_path,
            {
                "correlation_id": control_body["correlation_id"],
                "question": request_body.question,
                "arm": arm,
                "rows": len(rows),
                "verdict": "answered",
                "model_id": turn.model_id,
                "latency_ms": latency_ms,
            },
        )
        return JSONResponse(status_code=200, content=control_body)

    raw_plan = turn.text

    try:
        plan = parse_plan(raw_plan)
    except (ValidationError, json.JSONDecodeError) as exc:
        return error_response(422, "PLAN_INVALID", "the model output did not satisfy the closed plan schema", request, {"detail": str(exc)})

    context = load_hillstrom_context()
    verdict = validate(plan, scope, context)
    plan_id = await insert_plan(
        question_id,
        plan,
        verdict.status,
        verdict.reason_code if verdict.status == "refused" else None,
    )

    if verdict.status == "refused":
        ended_at = utcnow()
        latency_ms = max(0, int((ended_at - started_at).total_seconds() * 1000))
        await insert_session_run(
            request_body,
            arm=arm,
            question_id=question_id,
            plan_id=plan_id,
            compiled_query_id=None,
            started_at=started_at,
            latency_ms=latency_ms,
            model_id=turn.model_id,
        )
        body: dict[str, Any] = {
            "verdict": "refused",
            "reason_code": verdict.reason_code,
            "reason": verdict.reason,
            "named_variable": verdict.named_variable,
            "audit": audit_block(plan, ended_at.isoformat(), model_id=turn.model_id),
            "correlation_id": correlation_id(request),
        }
        append_run_log(
            settings.run_log_path,
            {
                "correlation_id": body["correlation_id"],
                "question": request_body.question,
                "arm": "refused",
                "plan_sha256": cast(dict[str, Any], body["audit"])["plan_sha256"],
                "rows": 0,
                "verdict": "refused",
                "reason_code": verdict.reason_code,
            },
        )
        return JSONResponse(status_code=409, content=body)

    answer_body, sql, sql_hash = await run_compiled_query(plan)
    answer_body["audit"] = audit_block(plan, str(answer_body["data_as_of"]), model_id=turn.model_id)
    del answer_body["data_as_of"]
    answer_body["correlation_id"] = correlation_id(request)
    compiled_query_id = await insert_compiled_query(plan_id, request_body.environment_key, sql, sql_hash)
    ended_at = utcnow()
    latency_ms = max(0, int((ended_at - started_at).total_seconds() * 1000))
    await insert_session_run(
        request_body,
        arm=arm,
        question_id=question_id,
        plan_id=plan_id,
        compiled_query_id=compiled_query_id,
        started_at=started_at,
        latency_ms=latency_ms,
        model_id=turn.model_id,
    )
    answer_body["arm"] = arm
    append_run_log(
        settings.run_log_path,
        {
            "correlation_id": answer_body["correlation_id"],
            "question": request_body.question,
            "arm": arm,
            "plan_sha256": cast(dict[str, Any], answer_body["audit"])["plan_sha256"],
            "sql_sha256": sql_hash,
            "rows": answer_body["rows_returned"],
            "verdict": answer_body["verdict"],
        },
    )
    return JSONResponse(status_code=200, content=answer_body)


@app.get("/healthz")
async def healthz(request: Request) -> JSONResponse:
    settings = get_settings()
    warehouse_ok = True
    warehouse_detail = None
    try:
        await fetch_readonly("SELECT 1 FROM flagsmith_events LIMIT 1", settings=settings)
    except (SqlExecutionError, asyncpg.PostgresError, OSError) as exc:  # health must report rather than raise
        warehouse_ok = False
        warehouse_detail = str(exc)

    model_ok = False
    model_detail: str | None = "LLM_API_KEY is not configured"
    if settings.llm_api_key:
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                response = await client.get(settings.llm_base_url.rstrip("/") + "/models")
            model_ok = response.status_code < 500
            model_detail = None if model_ok else f"HTTP {response.status_code}"
        except httpx.HTTPError as exc:
            model_detail = str(exc)

    status = "ok" if warehouse_ok and model_ok else "degraded" if warehouse_ok else "down"
    payload = {
        "status": status,
        "warehouse": {"ok": warehouse_ok, "view": settings.events_view, "detail": warehouse_detail},
        "model": {"ok": model_ok, "model_id": settings.llm_model, "detail": model_detail},
        "version": "m1-refusals",
        "correlation_id": correlation_id(request),
    }
    return JSONResponse(status_code=200 if warehouse_ok else 503, content=payload)


UI_DIR = Path(__file__).resolve().parents[1] / "ui" / "static"


@app.get("/", response_class=HTMLResponse)
async def index() -> HTMLResponse:
    return HTMLResponse((UI_DIR / "index.html").read_text(encoding="utf-8"))


_META_EXPERIMENT_ID: int | None = None


async def _resolve_meta_experiment_id(settings: Settings) -> int | None:
    global _META_EXPERIMENT_ID
    if _META_EXPERIMENT_ID is not None:
        return _META_EXPERIMENT_ID
    if not settings.flagsmith_admin_token or not settings.flagsmith_meta_env_key:
        return None
    try:
        async with httpx.AsyncClient(base_url=settings.flagsmith_api_url, timeout=3.0) as client:
            response = await client.get(
                f"/api/v1/environments/{settings.flagsmith_meta_env_key}/experiments/",
                headers={"Authorization": f"Token {settings.flagsmith_admin_token}"},
            )
            if response.status_code == 200:
                payload = response.json()
                items = payload.get("results", payload) if isinstance(payload, dict) else payload
                for item in items:
                    if item.get("name") == "compiler-vs-text-to-sql":
                        _META_EXPERIMENT_ID = int(item["id"])
                        return _META_EXPERIMENT_ID
    except (httpx.HTTPError, ValueError, KeyError):
        return None
    return None


@app.get("/api/config")
async def ui_config(request: Request) -> JSONResponse:
    settings = get_settings()
    # derive the Flagsmith console URL from the caller's host so remote judges
    # reach the deployment rather than their own localhost
    host = request.headers.get("host", "localhost").split(":")[0]
    console_base = f"http://{host}:8000"
    exp_id = await _resolve_meta_experiment_id(settings)
    suffix = f"/{exp_id}" if exp_id is not None else ""
    return JSONResponse(
        {
            "environment_key": settings.flagsmith_hillstrom_env_key,
            "meta_environment_key": settings.flagsmith_meta_env_key,
            "experiment_url": f"{console_base}/project/1/environment/{settings.flagsmith_meta_env_key}/experiments{suffix}",
        }
    )


@app.get("/api/session")
async def session_pill(identity_key: str = "ui-anonymous") -> JSONResponse:
    arm = await asyncio.to_thread(evaluate_arm, identity_key)
    return JSONResponse(
        {
            "identity_key": identity_key,
            "environment": "meta",
            "flag": "sql_compiler_mode",
            "variation": arm,
        }
    )


@app.get("/api/spend")
async def spend_report() -> JSONResponse:
    return JSONResponse(
        {
            "spent_usd": SPEND_TRACKER.spent_usd,
            "cap_usd": SPEND_TRACKER.cap_usd,
            "prompt_tokens": SPEND_TRACKER.prompt_tokens,
            "completion_tokens": SPEND_TRACKER.completion_tokens,
        }
    )


@app.get("/api/runs")
async def run_log_rows() -> JSONResponse:
    settings = get_settings()
    rows: list[dict[str, Any]] = []
    path = Path(settings.run_log_path)
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines()[-200:]:
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    rows.reverse()
    return JSONResponse(rows[:40])


if UI_DIR.exists():
    from fastapi.staticfiles import StaticFiles

    app.mount("/static", StaticFiles(directory=UI_DIR), name="static")
