import httpx

from app.config import get_settings


def as_list(payload):
    if isinstance(payload, dict):
        return payload.get("results", [])
    return payload or []


def test_experiment_setup_readback():
    settings = get_settings()
    headers = {"Authorization": f"Token {settings.flagsmith_admin_token}"}
    with httpx.Client(base_url=settings.flagsmith_api_url, headers=headers, timeout=15.0) as client:
        projects = as_list(client.get("/api/v1/projects/").json())
        project = next(p for p in projects if p["name"] == settings.flagsmith_project_name)
        features = as_list(client.get(f"/api/v1/projects/{project['id']}/features/").json())
        feature = next(f for f in features if f["name"] == settings.compiler_mode_flag_name)
        assert feature["type"] == "MULTIVARIATE"
        assert feature["initial_value"] == "control"

        options = as_list(client.get(f"/api/v1/projects/{project['id']}/features/{feature['id']}/mv-options/").json())
        by_key = {o.get("key") or o.get("string_value"): o for o in options}
        assert "variant" in by_key
        assert "control" not in by_key  # control is Flagsmith's reserved base variation

        envs = as_list(client.get(f"/api/v1/projects/{project['id']}/environments/").json())
        meta = next(e for e in envs if e["name"] == "meta")
        for env in envs:
            connections = as_list(client.get(f"/api/v1/environments/{env['api_key']}/warehouse-connections/").json())
            assert connections[0]["status"] == "connected"

        metrics = as_list(client.get(f"/api/v1/environments/{meta['api_key']}/experiment-metrics/").json())
        metric_by_name = {m["name"]: m for m in metrics}
        assert metric_by_name["valid_cohort_insight"]["aggregation"] == "occurrence"
        assert metric_by_name["sql_retry_count"]["aggregation"] == "count"
        assert metric_by_name["query_latency_ms"]["aggregation"] == "mean"

        experiments = as_list(client.get(f"/api/v1/environments/{meta['api_key']}/experiments/").json())
        experiment_summary = next(e for e in experiments if e["name"] == "compiler-vs-text-to-sql")
        experiment = client.get(f"/api/v1/environments/{meta['api_key']}/experiments/{experiment_summary['id']}/").json()
        assert experiment["hypothesis"]
        assert experiment["status"] == "running"
        rollout = experiment["experiment_rollout"]
        assert rollout["enabled"] is True
        assert rollout["rollout_percentage"] == 100
        allocations = sorted(
            (row["multivariate_feature_option"], row["percentage_allocation"])
            for row in rollout["multivariate_feature_state_values"]
        )
        assert len(allocations) == 1
        assert allocations[0][1] == 50.0  # the implicit control arm receives the other 50%
        attached = {row["metric"]: row for row in experiment["metrics"]}
        assert attached[metric_by_name["valid_cohort_insight"]["id"]]["expected_direction"] == "increase"
        assert attached[metric_by_name["sql_retry_count"]["id"]]["expected_direction"] == "decrease"
        assert attached[metric_by_name["query_latency_ms"]["id"]]["expected_direction"] == "decrease"
