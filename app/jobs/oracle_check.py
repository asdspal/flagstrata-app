"""Validate every oracle reference against the same view the arms query."""

from __future__ import annotations

import asyncio
import json
import sys
from collections import Counter

import asyncpg

from app.config import get_settings
from app.oracle import load
from app.state import state_dsn


async def run() -> int:
    settings = get_settings()
    conn = await asyncpg.connect(state_dsn(settings))
    oracle = load()
    summary: Counter[str] = Counter()
    broken: list[str] = []
    try:
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS oracle_question (
                id BIGSERIAL PRIMARY KEY,
                family TEXT NOT NULL,
                question_text TEXT NOT NULL,
                reference_sql TEXT NOT NULL,
                expected_kind TEXT NOT NULL,
                tolerance_abs DOUBLE PRECISION,
                tolerance_rel DOUBLE PRECISION,
                held_back INTEGER NOT NULL DEFAULT 0,
                validated_at TIMESTAMPTZ,
                validated_answer DOUBLE PRECISION,
                validation_status TEXT
            )
            """
        )
        await conn.execute("DELETE FROM oracle_question")
        for question in oracle.questions:
            status = "ok"
            answer = None
            if question.expected_kind == "number":
                try:
                    answer = await conn.fetchval(question.reference_sql)
                    if answer is None:
                        status = "broken"
                except Exception:
                    status = "broken"
            else:
                status = "ok" if "refusal" in question.reference_sql else "broken"
            summary[f"{question.family}:{status}"] += 1
            if status == "broken":
                broken.append(question.question_text)
            await conn.execute(
                """
                INSERT INTO oracle_question
                    (family, question_text, reference_sql, expected_kind, tolerance_abs, tolerance_rel,
                     held_back, validated_at, validated_answer, validation_status)
                VALUES ($1,$2,$3,$4,$5,$6,$7,now(),$8,$9)
                """,
                question.family,
                question.question_text,
                question.reference_sql,
                question.expected_kind,
                question.tolerance_abs,
                question.tolerance_rel,
                1 if question.held_back else 0,
                answer,
                status,
            )
    finally:
        await conn.close()
    per_family: dict[str, Counter[str]] = {}
    for key, count in sorted(summary.items()):
        family, status = key.rsplit(":", 1)
        per_family.setdefault(family, Counter())[status] += count
    for family, counts in sorted(per_family.items()):
        print(f"{family}: {dict(counts)}")
    print(json.dumps({"total": len(oracle.questions), "broken": len(broken), "held_back_family": oracle.held_back_family}))
    if broken:
        print("broken references:")
        for text in broken:
            print(" -", text)
        return 1
    return 0


def main() -> int:
    return asyncio.run(run())


if __name__ == "__main__":
    sys.exit(main())
