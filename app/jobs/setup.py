"""Create or reuse the Flagsmith objects FlagStrata depends on."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

import httpx

from app.config import Settings, get_settings

ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = ROOT / ".env"


class FlagsmithApi:
    def __init__(self, settings: Settings) -> None:
        if not settings.flagsmith_admin_token:
            raise RuntimeError("FLAGSMITH_ADMIN_TOKEN is empty; run app.jobs.bootstrap_admin first")
        self.client = httpx.Client(
            base_url=settings.flagsmith_api_url.rstrip("/"),
            headers={"Authorization": f"Token {settings.flagsmith_admin_token}"},
            timeout=30.0,
        )

    def close(self) -> None:
        self.client.close()

    def call(self, method: str, path: str, body: dict[str, Any] | None = None, expect: tuple[int, ...] = (200, 201)) -> Any:
        response = self.client.request(method, path, json=body)
        if response.status_code not in expect:
            detail = response.text[:1200]
            raise RuntimeError(f"{method} {path} -> {response.status_code}: {detail}")
        if not response.text:
            return {}
        try:
            return response.json()
        except json.JSONDecodeError:
            return {"raw": response.text}

    def get(self, path: str) -> Any:
        return self.call("GET", path)

    def post(self, path: str, body: dict[str, Any] | None = None, expect: tuple[int, ...] = (200, 201)) -> Any:
        return self.call("POST", path, body, expect)


def as_list(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, dict):
        return list(payload.get("results", []))
    return list(payload or [])


def first(items: list[dict[str, Any]], key: str, value: Any) -> dict[str, Any] | None:
    return next((item for item in items if item.get(key) == value), None)


def write_env_values(values: dict[str, str]) -> None:
    lines = ENV_PATH.read_text(encoding="utf-8").splitlines() if ENV_PATH.exists() else []
    for key, value in values.items():
        replacement = f"{key}={value}"
        for index, line in enumerate(lines):
            if line.startswith(f"{key}="):
                lines[index] = replacement
                break
        else:
            lines.append(replacement)
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def create_or_reuse(api: FlagsmithApi, path: str, items: list[dict[str, Any]], name: str, body: dict[str, Any]) -> dict[str, Any]:
    existing = first(items, "name", name)
    if existing is not None:
        return existing
    return cast(dict[str, Any], api.post(path, body))


def ensure_hillstrom_plane(api: FlagsmithApi, project_id: int, env_key: str, settings: Settings) -> dict[str, int]:
    """Create or reuse the dataset-plane flag, experiment, metrics, segments and overrides."""
    features = as_list(api.get(f"/api/v1/projects/{project_id}/features/"))
    feature = first(features, "name", settings.hillstrom_flag_name)
    if feature is None:
        feature = api.post(
            f"/api/v1/projects/{project_id}/features/",
            {
                "name": settings.hillstrom_flag_name,
                "type": "MULTIVARIATE",
                "default_enabled": True,
                "initial_value": "control",
                "description": "Hillstrom e-mail arm replayed through Flagsmith",
            },
        )

    options_path = f"/api/v1/projects/{project_id}/features/{feature['id']}/mv-options/"
    options = as_list(api.get(options_path))
    for key in ("mens", "womens"):
        if not any(option.get("key") == key or option.get("string_value") == key for option in options):
            created = api.post(
                options_path,
                {
                    "feature": feature["id"],
                    "type": "unicode",
                    "string_value": key,
                    "key": key,
                    "default_percentage_allocation": 33.0,
                },
            )
            options.append(created)
    options = as_list(api.get(options_path))
    option_ids = {option.get("key") or option.get("string_value"): option["id"] for option in options}

    metrics_path = f"/api/v1/environments/{env_key}/experiment-metrics/"
    metrics = as_list(api.get(metrics_path))
    metric_ids: dict[str, int] = {}
    for name, event in (("visit_rate", "visit"), ("purchase_rate", "purchase")):
        metric = first(metrics, "name", name)
        if metric is None:
            metric = api.post(
                metrics_path,
                {
                    "name": name,
                    "description": f"Hillstrom {event} occurrence per exposed identity",
                    "aggregation": "occurrence",
                    "direction": "up",
                    "definition": {"version": 1, "event": event},
                },
            )
            metrics.append(metric)
        metric_ids[name] = metric["id"]

    experiments_path = f"/api/v1/environments/{env_key}/experiments/"
    experiments = as_list(api.get(experiments_path))
    experiment = first(experiments, "name", "hillstrom_arm_test")
    if experiment is None:
        experiment = api.post(
            experiments_path,
            {
                "feature": feature["id"],
                "name": "hillstrom_arm_test",
                "hypothesis": "Mens and womens e-mail change the visit rate relative to no e-mail.",
                "metrics": [{"metric": metric_ids["visit_rate"], "expected_direction": "increase"}],
                "experiment_rollout": {
                    "enabled": True,
                    "rollout_percentage": 100,
                    "feature_state_value": {"type": "string", "value": "control"},
                    "multivariate_feature_state_values": [
                        {"multivariate_feature_option": option_ids["mens"], "percentage_allocation": 33.0},
                        {"multivariate_feature_option": option_ids["womens"], "percentage_allocation": 33.0},
                    ],
                },
            },
        )
    experiment_metrics_path = f"/api/v1/environments/{env_key}/experiments/{experiment['id']}/metrics/"
    attached = as_list(api.get(experiment_metrics_path))
    for name in ("visit_rate", "purchase_rate"):
        metric_id = metric_ids[name]
        if not any(row.get("metric") == metric_id for row in attached):
            created_row = api.post(experiment_metrics_path, {"metric": metric_id, "expected_direction": "increase"})
            attached.append(created_row)
    api.post(
        f"/api/v1/environments/{env_key}/experiments/{experiment['id']}/start/",
        {"name": experiment["name"], "hypothesis": experiment["hypothesis"]},
        expect=(200, 201, 400),
    )

    segments_path = f"/api/v1/projects/{project_id}/segments/"
    segments = as_list(api.get(segments_path))
    segment_ids: dict[str, int] = {}
    for arm in ("mens", "womens", "control"):
        name = f"arm_{arm}"
        segment = first(segments, "name", name)
        if segment is None:
            segment = api.post(
                segments_path,
                {
                    "name": name,
                    "project": project_id,
                    "rules": [
                        {
                            "type": "ALL",
                            "conditions": [],
                            "rules": [
                                {
                                    "type": "ANY",
                                    "conditions": [
                                        {"property": "hillstrom_segment", "operator": "EQUAL", "value": arm}
                                    ],
                                }
                            ],
                        }
                    ],
                },
            )
            segments.append(segment)
        segment_ids[arm] = segment["id"]

    override_path = f"/api/v1/environments/{env_key}/features/{feature['id']}/create-segment-override/"
    for arm, segment_id in segment_ids.items():
        mv_values = []
        if arm in option_ids:
            mv_values = [{"multivariate_feature_option": option_ids[arm], "percentage_allocation": 100.0}]
        response = api.post(
            override_path,
            {
                "segment": segment_id,
                "enabled": True,
                "feature_state_value": {"type": "unicode", "string_value": arm},
                "feature_segment": {"segment": segment_id, "priority": 0},
                "multivariate_feature_state_values": mv_values,
            },
            expect=(200, 201, 400),
        )
        # Re-running setup can make Flagsmith reject an already-present override as a
        # plain 400. Object existence is verified by the integration test rather than
        # by treating creation as the only success path.
        _ = response

    return {"hillstrom_feature": feature["id"], "hillstrom_experiment": experiment["id"]}


def setup() -> dict[str, int]:
    settings = get_settings()
    api = FlagsmithApi(settings)
    try:
        organisations = as_list(api.get("/api/v1/organisations/"))
        org = create_or_reuse(
            api,
            "/api/v1/organisations/",
            organisations,
            settings.flagsmith_org_name,
            {"name": settings.flagsmith_org_name},
        )

        projects = as_list(api.get("/api/v1/projects/"))
        project = first(projects, "name", settings.flagsmith_project_name)
        if project is None:
            project = api.post(
                "/api/v1/projects/",
                {"name": settings.flagsmith_project_name, "organisation": org["id"]},
            )

        envs = as_list(api.get(f"/api/v1/projects/{project['id']}/environments/"))
        env_keys: dict[str, str] = {}
        for name in ("hillstrom", "meta"):
            env = first(envs, "name", name)
            if env is None:
                env = api.post("/api/v1/environments/", {"name": name, "project": project["id"]})
                envs.append(env)
            env_keys[name] = env["api_key"]
            connections = as_list(api.get(f"/api/v1/environments/{env['api_key']}/warehouse-connections/"))
            if not connections:
                api.post(
                    f"/api/v1/environments/{env['api_key']}/warehouse-connections/",
                    {"warehouse_type": "postgres", "config": {"source": "flagsmith_database"}},
                )

        write_env_values(
            {
                "FLAGSMITH_HILLSTROM_ENV_KEY": env_keys["hillstrom"],
                "FLAGSMITH_META_ENV_KEY": env_keys["meta"],
            }
        )

        hillstrom_ids = ensure_hillstrom_plane(api, project["id"], env_keys["hillstrom"], settings)

        features = as_list(api.get(f"/api/v1/projects/{project['id']}/features/"))
        feature = first(features, "name", settings.compiler_mode_flag_name)
        if feature is None:
            feature = api.post(
                f"/api/v1/projects/{project['id']}/features/",
                {
                    "name": settings.compiler_mode_flag_name,
                    "type": "MULTIVARIATE",
                    "default_enabled": True,
                    "initial_value": "control",
                    "description": "raw text-to-SQL control versus closed-plan compiler variant",
                },
            )

        options_path = f"/api/v1/projects/{project['id']}/features/{feature['id']}/mv-options/"
        options = as_list(api.get(options_path))
        # "control" is the reserved base variation in Flagsmith experiments; only the
        # non-control variation is created as a multivariate option. Its 50% allocation
        # leaves the remaining 50% on the base control value.
        for key in ("variant",):
            existing = next((o for o in options if o.get("key") == key or o.get("string_value") == key), None)
            if existing is not None:
                continue
            created = api.post(
                options_path,
                {
                    "feature": feature["id"],
                    "type": "unicode",
                    "string_value": key,
                    "key": key,
                    "default_percentage_allocation": 50.0,
                },
            )
            options.append(created)
        options = as_list(api.get(options_path))
        option_ids = {o.get("key") or o.get("string_value"): o["id"] for o in options}

        metrics_path = f"/api/v1/environments/{env_keys['meta']}/experiment-metrics/"
        metrics = as_list(api.get(metrics_path))
        metric_specs = {
            "valid_cohort_insight": (
                "answer matched the oracle reference within tolerance",
                "occurrence",
                "up",
                "valid_cohort_insight",
            ),
            "sql_retry_count": (
                "one event per repair attempt before a runnable answer",
                "count",
                "down",
                "sql_retry_count",
            ),
            "query_latency_ms": (
                "wall-clock milliseconds of an arm turn",
                "mean",
                "down",
                "query_latency_ms",
            ),
        }
        metric_ids: dict[str, int] = {}
        for name, (description, aggregation, direction, event) in metric_specs.items():
            metric = first(metrics, "name", name)
            if metric is None:
                metric = api.post(
                    metrics_path,
                    {
                        "name": name,
                        "description": description,
                        "aggregation": aggregation,
                        "direction": direction,
                        "definition": {"version": 1, "event": event},
                    },
                )
                metrics.append(metric)
            metric_ids[name] = metric["id"]

        experiments_path = f"/api/v1/environments/{env_keys['meta']}/experiments/"
        experiments = as_list(api.get(experiments_path))
        experiment = first(experiments, "name", "compiler-vs-text-to-sql")
        if experiment is None:
            experiment = api.post(
                experiments_path,
                {
                    "feature": feature["id"],
                    "name": "compiler-vs-text-to-sql",
                    "hypothesis": (
                        "The closed-plan compiler produces more valid cohort insights than free-form "
                        "text-to-SQL on the same model at temperature 0."
                    ),
                    "metrics": [
                        {"metric": metric_ids["valid_cohort_insight"], "expected_direction": "increase"}
                    ],
                    "experiment_rollout": {
                        "enabled": True,
                        "rollout_percentage": 100,
                        "feature_state_value": {"type": "string", "value": "control"},
                        "multivariate_feature_state_values": [
                            {
                                "multivariate_feature_option": option_ids["variant"],
                                "percentage_allocation": 50.0,
                            },
                        ],
                    },
                },
            )

        experiment_metrics_path = (
            f"/api/v1/environments/{env_keys['meta']}/experiments/{experiment['id']}/metrics/"
        )
        attached = as_list(api.get(experiment_metrics_path))
        expected = {
            "valid_cohort_insight": "increase",
            "sql_retry_count": "decrease",
            "query_latency_ms": "decrease",
        }
        for name, direction in expected.items():
            metric_id = metric_ids[name]
            if not any(row.get("metric") == metric_id for row in attached):
                created_row = api.post(
                    experiment_metrics_path,
                    {"metric": metric_id, "expected_direction": direction},
                )
                attached.append(created_row)

        start = api.post(
            f"/api/v1/environments/{env_keys['meta']}/experiments/{experiment['id']}/start/",
            {"name": experiment["name"], "hypothesis": experiment["hypothesis"]},
            expect=(200, 201, 400),
        )
        return {
            "organisation": org["id"],
            "project": project["id"],
            "feature": feature["id"],
            "experiment": experiment["id"],
            **hillstrom_ids,
            "start_status": 0 if isinstance(start, dict) else 1,
        }
    finally:
        api.close()


def main() -> int:
    ids = setup()
    print(
        "Flagsmith setup complete: "
        f"organisation={ids['organisation']} project={ids['project']} "
        f"feature={ids['feature']} experiment={ids['experiment']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
