import uuid

import httpx
from flagsmith import Flagsmith

from app.config import get_settings
from app.jobs.setup import as_list


def admin_client():
    settings = get_settings()
    return httpx.Client(
        base_url=settings.flagsmith_api_url,
        headers={"Authorization": f"Token {settings.flagsmith_admin_token}"},
        timeout=20.0,
    )


def test_hillstrom_feature_segments_and_overrides_exist():
    settings = get_settings()
    with admin_client() as client:
        projects = as_list(client.get("/api/v1/projects/").json())
        project = next(item for item in projects if item["name"] == settings.flagsmith_project_name)
        features = as_list(client.get(f"/api/v1/projects/{project['id']}/features/").json())
        feature = next(item for item in features if item["name"] == settings.hillstrom_flag_name)
        assert feature["type"] == "MULTIVARIATE"
        segments = as_list(client.get(f"/api/v1/projects/{project['id']}/segments/").json())
        assert {"arm_mens", "arm_womens", "arm_control"} <= {item["name"] for item in segments}

        experiments = as_list(
            client.get(f"/api/v1/environments/{settings.flagsmith_hillstrom_env_key}/experiments/").json()
        )
        experiment = next(item for item in experiments if item["name"] == "hillstrom_arm_test")
        assert experiment["status"] == "running"


def test_identity_is_served_dataset_arm_from_segment_override():
    settings = get_settings()
    client = Flagsmith(environment_key=settings.flagsmith_hillstrom_env_key, api_url=f"{settings.flagsmith_api_url}/api/v1/")
    suffix = uuid.uuid4().hex[:8]
    for arm in ("mens", "womens", "control"):
        flags = client.get_identity_flags(
            f"segment-check-{arm}-{suffix}",
            traits={"hillstrom_segment": arm},
            transient=True,
        )
        assert flags.get_feature_value(settings.hillstrom_flag_name) == arm


async def _reference_visit_rates(environment_key: str, window_start, window_end) -> dict[str, tuple[int, float]]:
    """Earliest-exposure-wins, quarantine multi-variation, inclusive post-exposure visit."""
    import asyncpg

    from app.state import state_dsn

    conn = await asyncpg.connect(state_dsn(get_settings()))
    try:
        rows = await conn.fetch(
            """
            WITH exposures AS (
                SELECT identifier,
                       CASE WHEN COUNT(DISTINCT coalesce(value, '')) > 1 THEN '' ELSE MAX(value) END AS variant,
                       COUNT(DISTINCT coalesce(value, '')) > 1 AS quarantined,
                       MIN(timestamp) AS first_exposure
                FROM public.experimentation_sdkexperimentationevent
                WHERE environment_key = $1 AND event = '$flag_exposure' AND feature_name = 'hillstrom_arm'
                  AND timestamp >= $2 AND timestamp < $3
                GROUP BY identifier
            ),
            unit_values AS (
                SELECT e.variant,
                       (COUNT(v.identifier) FILTER (WHERE v.timestamp >= e.first_exposure)) > 0 AS converted
                FROM exposures e
                LEFT JOIN public.experimentation_sdkexperimentationevent v
                  ON v.identifier = e.identifier AND v.environment_key = $1 AND v.event = 'visit'
                 AND v.timestamp >= $2 AND v.timestamp < $3
                WHERE NOT e.quarantined AND e.variant <> ''
                GROUP BY e.identifier, e.variant, e.first_exposure
            )
            SELECT variant, COUNT(*) AS n, AVG(converted::int) AS rate
            FROM unit_values GROUP BY variant
            """,
            environment_key,
            window_start,
            window_end,
        )
        return {row["variant"]: (row["n"], float(row["rate"])) for row in rows}
    finally:
        await conn.close()


def test_compiler_reference_agrees_with_platform_payload():
    import asyncio
    import time
    from datetime import datetime

    settings = get_settings()
    env = settings.flagsmith_hillstrom_env_key
    with admin_client() as client:
        experiments = as_list(client.get(f"/api/v1/environments/{env}/experiments/").json())
        experiment = next(item for item in experiments if item["name"] == "hillstrom_arm_test")
        # The refresh endpoint is limited to one call per five minutes; wait it out.
        requested_at = None
        deadline = time.time() + 400
        while time.time() < deadline:
            refresh = client.post(f"/api/v1/environments/{env}/experiments/{experiment['id']}/results/refresh/")
            if refresh.status_code == 202:
                requested_at = time.time()
                break
            time.sleep(15)
        assert requested_at is not None, "platform results refresh stayed rate-limited"
        payload = None
        while time.time() < deadline:
            body = client.get(f"/api/v1/environments/{env}/experiments/{experiment['id']}/results/").json()
            results = body.get("results", {})
            metrics = (results.get("payload") or {}).get("metrics") or []
            as_of = results.get("as_of")
            requested = results.get("refresh_requested_at")
            if metrics and as_of and requested and as_of >= requested:
                payload = results["payload"]
                break
            time.sleep(3)
        assert payload is not None, "platform results never refreshed"
        started_at = datetime.fromisoformat(experiment["started_at"])
        as_of = datetime.fromisoformat(
            client.get(f"/api/v1/environments/{env}/experiments/{experiment['id']}/results/").json()["results"]["as_of"]
        )

    visit_metric = next(m for m in payload["metrics"] if m["metric_id"] == _visit_metric_id(settings, env))
    reference = asyncio.run(_reference_visit_rates(env, started_at, as_of))
    assert reference, "reference query returned no rows"
    for variant, platform_stats in visit_metric["variants"].items():
        assert variant in reference, f"platform variant {variant} missing from reference"
        n, rate = reference[variant]
        assert n == platform_stats["n"], f"{variant}: reference n={n} platform n={platform_stats['n']}"
        platform_rate = platform_stats["sum"] / platform_stats["n"] if platform_stats["n"] else 0.0
        assert abs(rate - platform_rate) <= 0.01, f"{variant}: reference rate={rate} platform rate={platform_rate}"


def _visit_metric_id(settings, env: str) -> int:
    with admin_client() as client:
        metrics = as_list(client.get(f"/api/v1/environments/{env}/experiment-metrics/").json())
        return next(item for item in metrics if item["name"] == "visit_rate")["id"]
