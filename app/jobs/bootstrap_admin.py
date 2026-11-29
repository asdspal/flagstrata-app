"""Create or log in the first local Flagsmith superuser and store its API token in .env."""

from __future__ import annotations

import os
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = ROOT / ".env"


def read_env() -> dict[str, str]:
    values: dict[str, str] = {}
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                values[key] = value
    values.update({key: value for key, value in os.environ.items() if key.isupper()})
    return values


def write_env_token(token: str) -> None:
    lines = ENV_PATH.read_text(encoding="utf-8").splitlines() if ENV_PATH.exists() else []
    replacement = f"FLAGSMITH_ADMIN_TOKEN={token}"
    for index, line in enumerate(lines):
        if line.startswith("FLAGSMITH_ADMIN_TOKEN="):
            lines[index] = replacement
            break
    else:
        lines.append(replacement)
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    env = read_env()
    base_url = env.get("FLAGSMITH_API_URL", "http://localhost:8000").rstrip("/")
    email = env["FLAGSMITH_ADMIN_EMAIL"]
    password = env["FLAGSMITH_ADMIN_PASSWORD"]
    with httpx.Client(base_url=base_url, timeout=15.0) as client:
        version = client.get("/version/")
        version.raise_for_status()
        has_users = version.json().get("self_hosted_data", {}).get("has_users", False)
        if has_users:
            response = client.post("/api/v1/auth/login/", json={"email": email, "password": password})
        else:
            response = client.post(
                "/api/v1/auth/users/",
                json={
                    "email": email,
                    "password": password,
                    "re_password": password,
                    "first_name": "FlagStrata",
                    "last_name": "Admin",
                    "superuser": True,
                },
            )
        response.raise_for_status()
        token = response.json()["key"]
    write_env_token(token)
    print("Flagsmith admin token written to .env (value not printed)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
