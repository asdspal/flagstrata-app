"""One OpenAI-compatible call site for both arms (R-014, R-018, R-019, R-043)."""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import httpx

from app.config import Settings, get_settings

# Conservative per-million-token prices for budget enforcement (USD).
PRICE_PER_MILLION = {
    "default": {"prompt": 1.0, "completion": 4.0},
}


class SpendCapReached(RuntimeError):
    """The run's accumulated spend crossed RUN_SPEND_CAP_USD; abort rather than warn."""


class ModelCallError(RuntimeError):
    """A turn exhausted its counted retries."""


@dataclass
class SpendTracker:
    cap_usd: float
    spent_usd: float = 0.0
    prompt_tokens: int = 0
    completion_tokens: int = 0

    def estimate(self, prompt_tokens: int, completion_tokens: int, model: str) -> float:
        prices = PRICE_PER_MILLION.get(model, PRICE_PER_MILLION["default"])
        return (prompt_tokens * prices["prompt"] + completion_tokens * prices["completion"]) / 1_000_000

    def add(self, prompt_tokens: int, completion_tokens: int, model: str) -> float:
        cost = self.estimate(prompt_tokens, completion_tokens, model)
        self.spent_usd += cost
        self.prompt_tokens += prompt_tokens
        self.completion_tokens += completion_tokens
        if self.spent_usd > self.cap_usd:
            raise SpendCapReached(f"spend ${self.spent_usd:.4f} crossed cap ${self.cap_usd:.2f}")
        return cost


@dataclass
class ArmResult:
    text: str
    model_id: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int
    fallback_served: bool
    retries: int = 0


@dataclass
class ModelClient:
    settings: Settings = field(default_factory=get_settings)
    tracker: SpendTracker | None = None

    def _post(self, client: httpx.Client, model: str, prompt: str) -> httpx.Response:
        return client.post(
            f"{self.settings.llm_base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.settings.llm_api_key}"},
            json={
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": self.settings.llm_max_completion_budget,
                "temperature": 0,
            },
            timeout=self.settings.llm_turn_timeout_s,
        )

    def call_arm(self, arm: str, prompt: str) -> ArmResult:
        retries = 0
        models = [self.settings.llm_model, self.settings.llm_model_fallback]
        last_error: Exception | None = None
        with httpx.Client() as client:
            for attempt in range(self.settings.llm_max_retries + 2):
                model = models[0] if attempt <= self.settings.llm_max_retries else models[-1]
                fallback = model != models[0]
                started = time.perf_counter()
                try:
                    response = self._post(client, model, prompt)
                    if response.status_code != 200:
                        raise ModelCallError(f"{model} answered {response.status_code}: {response.text[:150]}")
                    payload = response.json()
                    usage = payload.get("usage") or {}
                    text = (payload["choices"][0]["message"].get("content") or "").strip()
                    if not text:
                        raise ModelCallError(f"{model} produced no content within the completion budget")
                    latency_ms = int((time.perf_counter() - started) * 1000)
                    prompt_tokens = int(usage.get("prompt_tokens") or 0)
                    completion_tokens = int(usage.get("completion_tokens") or 0)
                    if self.tracker is not None:
                        self.tracker.add(prompt_tokens, completion_tokens, model)
                    return ArmResult(
                        text=text,
                        model_id=model,
                        prompt_tokens=prompt_tokens,
                        completion_tokens=completion_tokens,
                        latency_ms=latency_ms,
                        fallback_served=fallback,
                        retries=retries,
                    )
                except (httpx.HTTPError, ModelCallError, KeyError, ValueError) as exc:
                    last_error = exc
                    retries += 1
                    if attempt <= self.settings.llm_max_retries:
                        time.sleep(0.5 * (attempt + 1))
                    continue
        raise ModelCallError(f"turn exhausted retries: {last_error}")
