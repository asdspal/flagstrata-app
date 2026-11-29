import asyncio

import asyncpg
import pytest

from app.config import get_settings


def test_compiler_role_can_select_but_cannot_write():
    settings = get_settings()
    dsn = (
        f"postgresql://{settings.pguser}:{settings.pgpassword}"
        f"@{settings.pghost}:{settings.pgport}/{settings.pgdatabase}"
    )

    async def check():
        conn = await asyncpg.connect(dsn)
        try:
            rows = await conn.fetch("SELECT * FROM flagsmith_events LIMIT 1")
            assert isinstance(rows, list)
            for statement in (
                "INSERT INTO flagsmith_events (environment_key, event, timestamp, collected_at, identifier) VALUES ('e','x',now(),now(),'i')",
                "UPDATE flagsmith_events SET identifier = 'x'",
                "DELETE FROM flagsmith_events",
            ):
                with pytest.raises(asyncpg.exceptions.InsufficientPrivilegeError):
                    await conn.execute(statement)
        finally:
            await conn.close()

    asyncio.run(check())
