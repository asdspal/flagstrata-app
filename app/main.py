"""FlagStrata API application."""

from __future__ import annotations

import hashlib
import math
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any

import asyncpg
import httpx
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from app.config import get_settings
from app.executor import SqlExecutionError, fetch_readonly
from app.log import append_run_log

app = FastAPI(title="FlagStrata")

FIXED_QUESTION = "What was the visit rate in the mens arm?"
SKELETON_SQL = """
SELECT 1.0 * COUNT(DISTINCT CASE WHEN e.event = 'visit' THEN e.identifier END)
       / COUNT(DISTINCT x.identifier) AS value,
       COUNT(DISTINCT x.identifier) AS n_identities,
       MAX(e.timestamp) AS data_as_of
FROM (
    SELECT identifier, MIN(timestamp) AS t0
    FROM flagsmith_events
    WHERE environment_key = $1
      AND event = '$flag_exposure'
      AND feature_name = $2
      AND value = 'mens'
    GROUP BY identifier
) x
LEFT JOIN flagsmith_events e
  ON e.identifier = x.identifier
 AND e.environment_key = $1
 AND e.event = 'visit'
 AND e.timestamp >= x.t0
"""


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment_key: str = Field(max_length=64)
    feature_name: str = Field(max_length=128)
    question: str = Field(min_length=4, max_length=500)
    identity_key: str = Field(max_length=128)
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


@app.exception_handler(SqlExecutionError)
async def sql_execution_error_handler(request: Request, exc: SqlExecutionError) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={
            "error": {
                "code": "WAREHOUSE_UNAVAILABLE",
                "message": str(exc),
                "correlation_id": correlation_id(request),
                "details": {},
            }
        },
    )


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


async def run_skeleton_query(environment_key: str, feature_name: str) -> tuple[dict[str, Any], str]:
    rows = await fetch_readonly(SKELETON_SQL, (environment_key, feature_name))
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
        "arm": "control",
        "answer": {"metric": "visit_rate", "value": value, "unit": "rate", "n_identities": n},
        "lift": None,
        "interval": rate_interval(value, n),
        "sql": SKELETON_SQL.strip(),
        "rows_returned": len(rows),
        "audit": {
            "operators_applied": ["clean_exposures", "cohort_aggregate"],
            "covariate": None,
            "plan_sha256": sql_hash,
            "data_as_of": data_as_of_text,
            "model_id": "SKELETON",
            "dialect": "postgresql",
        },
    }
    return body, sql_hash


@app.post("/ask")
async def ask(request_body: AskRequest, request: Request) -> dict[str, Any]:
    settings = get_settings()
    body, sql_hash = await run_skeleton_query(request_body.environment_key, request_body.feature_name)
    body["correlation_id"] = correlation_id(request)
    append_run_log(
        settings.run_log_path,
        {
            "correlation_id": body["correlation_id"],
            "question": request_body.question,
            "arm": body["arm"],
            "sql_sha256": sql_hash,
            "rows": body["rows_returned"],
            "verdict": body["verdict"],
            "skeleton": True,
        },
    )
    return body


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
        "version": "m0-skeleton",
        "correlation_id": correlation_id(request),
    }
    return JSONResponse(status_code=200 if warehouse_ok else 503, content=payload)


@app.get("/", response_class=HTMLResponse)
async def index() -> HTMLResponse:
    settings = get_settings()
    try:
        body, _ = await run_skeleton_query(settings.flagsmith_hillstrom_env_key, settings.hillstrom_flag_name)
        value = body["answer"]["value"]
        content = f"<strong>{value:.3f}</strong>"
    except (SqlExecutionError, asyncpg.PostgresError, OSError) as exc:
        content = f"<em>warehouse unavailable: {exc}</em>"
    html = f"""<!doctype html>
<html><head><title>FlagStrata M0</title></head>
<body><main><h1>FlagStrata walking skeleton</h1>
<p>Question: {FIXED_QUESTION}</p><p>Answer: {content}</p>
</main></body></html>"""
    return HTMLResponse(html)
