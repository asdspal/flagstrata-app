"""Seed the small synthetic fixture used only by the M0 walking skeleton."""

from __future__ import annotations

import asyncio
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import asyncpg

ROOT = Path(__file__).resolve().parents[2]


def read_env() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key] = value
    values.update({key: value for key, value in os.environ.items() if key.isupper()})
    return values


async def seed() -> int:
    env = read_env()
    conn = await asyncpg.connect(
        host=env.get("PGHOST", "localhost"),
        port=int(env.get("PGPORT", "5432")),
        database=env.get("PGDATABASE", "flagsmith"),
        user="postgres",
        password=env.get("POSTGRES_PASSWORD", "password"),
    )
    try:
        environment_key = env["FLAGSMITH_HILLSTROM_ENV_KEY"]
        now = datetime.now(UTC).replace(microsecond=0)
        await conn.execute(
            "DELETE FROM public.experimentation_sdkexperimentationevent "
            "WHERE environment_key = $1 AND identifier LIKE 'm0-skeleton-%'",
            environment_key,
        )
        rows: list[tuple[object, ...]] = []
        for index in range(4):
            identifier = f"m0-skeleton-{index:02d}"
            exposure_at = now - timedelta(hours=2, minutes=index)
            rows.append(
                (
                    environment_key,
                    "$flag_exposure",
                    "hillstrom_arm",
                    exposure_at,
                    exposure_at,
                    identifier,
                    "mens",
                    "{}",
                    "{}",
                    "python",
                    "m0-seed",
                )
            )
            if index < 3:
                visit_at = exposure_at + timedelta(hours=1)
                rows.append(
                    (
                        environment_key,
                        "visit",
                        None,
                        visit_at,
                        visit_at,
                        identifier,
                        "1",
                        None,
                        "{}",
                        "python",
                        "m0-seed",
                    )
                )
        await conn.executemany(
            """
            INSERT INTO public.experimentation_sdkexperimentationevent
                (environment_key, event, feature_name, timestamp, collected_at, identifier,
                 value, traits, metadata, sdk_language, sdk_version)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)
            """,
            rows,
        )
        return len(rows)
    finally:
        await conn.close()


def main() -> int:
    count = asyncio.run(seed())
    print(f"seeded {count} synthetic skeleton event rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
