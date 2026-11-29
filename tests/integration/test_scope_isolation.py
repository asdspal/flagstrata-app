import pytest

from app.config import get_settings
from app.executor import fetch_readonly


@pytest.mark.asyncio
async def test_wrong_environment_scope_reads_zero_rows_for_requested_scope():
    settings = get_settings()
    rows = await fetch_readonly(
        """
        SELECT COUNT(*) AS n
        FROM flagsmith_events
        WHERE environment_key = $1
          AND event = '$flag_exposure'
          AND feature_name = $2
        """,
        ("wrong-environment", settings.hillstrom_flag_name),
    )
    assert rows[0]["n"] == 0

    rows = await fetch_readonly(
        """
        SELECT COUNT(*) AS n
        FROM flagsmith_events
        WHERE environment_key = $1
          AND event = '$flag_exposure'
          AND feature_name = $2
        """,
        (settings.flagsmith_hillstrom_env_key, settings.hillstrom_flag_name),
    )
    assert rows[0]["n"] > 0
