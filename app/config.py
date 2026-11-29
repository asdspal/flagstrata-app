"""Typed application configuration."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    flagsmith_api_url: str = "http://localhost:8000"
    flagsmith_hillstrom_env_key: str = ""
    flagsmith_meta_env_key: str = ""
    flagsmith_admin_token: str = ""
    flagsmith_org_name: str = "flagstrata"
    flagsmith_project_name: str = "flagstrata"
    hillstrom_flag_name: str = "hillstrom_arm"
    compiler_mode_flag_name: str = "sql_compiler_mode"

    warehouse_adapter: str = "flagsmith_db"
    events_view: str = "flagsmith_events"
    pghost: str = "localhost"
    pgport: int = 5432
    pgdatabase: str = "flagsmith"
    pguser: str = "flagstrata_reader"
    pgpassword: str = ""
    postgres_user: str = "postgres"
    postgres_password: str = "password"
    compiler_db_role: str = "flagstrata_reader"
    sql_statement_timeout_ms: int = 10_000
    sql_row_cap: int = 5_000

    llm_base_url: str = "https://api.fireworks.ai/inference/v1"
    llm_model: str = "accounts/fireworks/models/glm-5p3-flash"
    llm_model_fallback: str = "accounts/fireworks/models/deepseek-v4p1-flash"
    llm_api_key: str = ""
    llm_max_completion_budget: int = 2_600
    llm_turn_timeout_s: int = 25
    llm_max_retries: int = 2
    run_spend_cap_usd: float = 5.0

    dataset_url: str = "https://hillstorm1.s3.us-east-2.amazonaws.com/hillstorm_no_indices.csv.gz"
    dataset_cache_path: str = "./data/cache/hillstorm_no_indices.csv.gz"
    dataset_sha256: str = "bab6578f60db5d792f1c2372c502f029152a5249cf5ea84390f3b7f885d7234f"
    sample_size: int = 8_000
    sample_seed: int = 20_261_128
    event_window_days: int = 3

    session_count: int = 320
    session_concurrency: int = 8

    app_host: str = "127.0.0.1"
    app_port: int = 8_080
    ui_origin: str = "http://127.0.0.1:5173"
    run_log_path: str = "./docs/run_log.jsonl"
    log_level: str = "INFO"


def get_settings() -> Settings:
    return Settings()
