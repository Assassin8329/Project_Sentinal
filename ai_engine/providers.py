"""Multi-provider LLM client abstraction for Project Sentinel.

Supports all major API providers via environment variables (never hardcoded):
- Gemini (GEMINI_API_KEY / GOOGLE_API_KEY) - primary per master-plan.md
- OpenAI (OPENAI_API_KEY)
- Anthropic (ANTHROPIC_API_KEY)
- Groq (GROQ_API_KEY)
- OpenRouter (OPENROUTER_API_KEY)
- Mistral (MISTRAL_API_KEY)
- DeepSeek (DEEPSEEK_API_KEY)
- Together (TOGETHER_API_KEY)
- Ollama / Local OpenAI-compatible (OLLAMA_BASE_URL)
- Deterministic offline MockLLMProvider for tests or explicit offline mode
"""

from __future__ import annotations

import json
import os
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass(frozen=True)
class LLMResponse:
    """Normalized JSON-capable response from any LLM provider."""

    provider: str
    model: str
    raw_text: str
    parsed_json: dict[str, Any]
    usage: dict[str, Any] = field(default_factory=dict)


class LLMProviderError(RuntimeError):
    """Raised when an LLM provider call or response parse fails."""


def extract_json_object(text: str) -> dict[str, Any]:
    """Extract a JSON object from raw model output (handles code fences)."""
    stripped = text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", stripped, re.IGNORECASE)
    if fence_match:
        stripped = fence_match.group(1).strip()

    try:
        loaded = json.loads(stripped)
        if isinstance(loaded, dict):
            return loaded
    except json.JSONDecodeError:
        pass

    start = stripped.find("{")
    end = stripped.rfind("}")
    if start != -1 and end > start:
        candidate = stripped[start : end + 1]
        try:
            loaded = json.loads(candidate)
            if isinstance(loaded, dict):
                return loaded
        except json.JSONDecodeError as exc:
            raise LLMProviderError(f"Failed to parse JSON object from output: {exc}") from exc

    raise LLMProviderError("Model response did not contain a valid JSON object.")


class BaseLLMProvider(ABC):
    """Abstract base class for all LLM providers."""

    name: str
    default_model: str

    def __init__(self, model: Optional[str] = None, timeout_seconds: float = 30.0) -> None:
        self.model = model or self.default_model
        self.timeout_seconds = timeout_seconds

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if required credentials/endpoints are present."""

    @abstractmethod
    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: Optional[dict[str, Any]] = None,
    ) -> LLMResponse:
        """Generate a structured JSON response."""


class GeminiProvider(BaseLLMProvider):
    """Google Gemini API provider using google-genai SDK."""

    name = "gemini"
    default_model = "gemini-2.5-flash"

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout_seconds: float = 30.0,
    ) -> None:
        super().__init__(model=model, timeout_seconds=timeout_seconds)
        self.api_key = (
            api_key
            or os.getenv("GEMINI_API_KEY")
            or os.getenv("GOOGLE_API_KEY")
            or ""
        ).strip()

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: Optional[dict[str, Any]] = None,
    ) -> LLMResponse:
        if not self.is_configured():
            raise LLMProviderError("GEMINI_API_KEY / GOOGLE_API_KEY is not set.")
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:
            raise LLMProviderError("google-genai package is not installed.") from exc

        client = genai.Client(api_key=self.api_key)
        config_kwargs: dict[str, Any] = {
            "system_instruction": system_prompt,
            "response_mime_type": "application/json",
            "temperature": 0.1,
        }
        if json_schema:
            config_kwargs["response_schema"] = json_schema

        try:
            response = client.models.generate_content(
                model=self.model,
                contents=user_prompt,
                config=types.GenerateContentConfig(**config_kwargs),
            )
            raw_text = getattr(response, "text", "") or ""
            parsed = extract_json_object(raw_text)
            return LLMResponse(
                provider=self.name,
                model=self.model,
                raw_text=raw_text,
                parsed_json=parsed,
            )
        except Exception as exc:
            raise LLMProviderError(f"Gemini call failed: {exc}") from exc


class OpenAICompatibleProvider(BaseLLMProvider):
    """Reusable provider for OpenAI and OpenAI-compatible APIs."""

    def __init__(
        self,
        name: str,
        default_model: str,
        api_key_env: str,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        require_api_key: bool = True,
        timeout_seconds: float = 30.0,
    ) -> None:
        self.name = name
        self.default_model = default_model
        self.api_key_env = api_key_env
        self.base_url = base_url
        self.require_api_key = require_api_key
        super().__init__(model=model, timeout_seconds=timeout_seconds)
        self.api_key = (api_key if api_key is not None else os.getenv(api_key_env, "")).strip()

    def is_configured(self) -> bool:
        if not self.require_api_key:
            return bool(self.base_url)
        return bool(self.api_key)

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: Optional[dict[str, Any]] = None,
    ) -> LLMResponse:
        if not self.is_configured():
            raise LLMProviderError(f"{self.name} is not configured ({self.api_key_env}).")
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise LLMProviderError("openai package is not installed.") from exc

        client_kwargs: dict[str, Any] = {
            "api_key": self.api_key or "ollama",
            "timeout": self.timeout_seconds,
        }
        if self.base_url:
            client_kwargs["base_url"] = self.base_url

        client = OpenAI(**client_kwargs)
        try:
            completion = client.chat.completions.create(
                model=self.model,
                temperature=0.1,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            raw_text = completion.choices[0].message.content or ""
            parsed = extract_json_object(raw_text)
            usage = (
                completion.usage.model_dump()
                if getattr(completion, "usage", None) is not None
                else {}
            )
            return LLMResponse(
                provider=self.name,
                model=self.model,
                raw_text=raw_text,
                parsed_json=parsed,
                usage=usage,
            )
        except Exception as exc:
            raise LLMProviderError(f"{self.name} call failed: {exc}") from exc


class AnthropicProvider(BaseLLMProvider):
    """Anthropic Claude API provider."""

    name = "anthropic"
    default_model = "claude-3-5-haiku-latest"

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout_seconds: float = 30.0,
    ) -> None:
        super().__init__(model=model, timeout_seconds=timeout_seconds)
        self.api_key = (api_key or os.getenv("ANTHROPIC_API_KEY", "")).strip()

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: Optional[dict[str, Any]] = None,
    ) -> LLMResponse:
        if not self.is_configured():
            raise LLMProviderError("ANTHROPIC_API_KEY is not set.")
        try:
            import anthropic
        except ImportError as exc:
            raise LLMProviderError("anthropic package is not installed.") from exc

        client = anthropic.Anthropic(api_key=self.api_key, timeout=self.timeout_seconds)
        try:
            message = client.messages.create(
                model=self.model,
                max_tokens=1500,
                temperature=0.1,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
            )
            text_chunks = [
                block.text for block in message.content if getattr(block, "type", "") == "text"
            ]
            raw_text = "\n".join(text_chunks)
            parsed = extract_json_object(raw_text)
            return LLMResponse(
                provider=self.name,
                model=self.model,
                raw_text=raw_text,
                parsed_json=parsed,
            )
        except Exception as exc:
            raise LLMProviderError(f"Anthropic call failed: {exc}") from exc


class MockLLMProvider(BaseLLMProvider):
    """Deterministic offline provider for unit tests and local dry-runs."""

    name = "mock"
    default_model = "sentinel-heuristic-v1"

    def __init__(
        self,
        canned_response: Optional[dict[str, Any]] = None,
        model: Optional[str] = None,
    ) -> None:
        super().__init__(model=model)
        self.canned_response = canned_response
        self.last_system_prompt: Optional[str] = None
        self.last_user_prompt: Optional[str] = None

    def is_configured(self) -> bool:
        return True

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: Optional[dict[str, Any]] = None,
    ) -> LLMResponse:
        self.last_system_prompt = system_prompt
        self.last_user_prompt = user_prompt

        if self.canned_response is not None:
            raw = json.dumps(self.canned_response)
            return LLMResponse(
                provider=self.name,
                model=self.model,
                raw_text=raw,
                parsed_json=dict(self.canned_response),
            )

        # Focus heuristic classification on actual incident telemetry/logs, excluding RAG text
        focus_text = re.sub(
            r"Knowledge Base Matches \(RAG\):[\s\S]*?(?=<untrusted_logs>)",
            "",
            user_prompt,
        )
        lowered = focus_text.lower()
        if "connection timeout" in lowered or "connection pool" in lowered or "db " in lowered or "db-" in lowered:
            payload = {
                "summary": "Elevated latency and database connection timeout signals observed.",
                "hypotheses": [
                    {
                        "cause": "Database connection pool exhaustion or downstream DB timeout",
                        "confidence": 0.72,
                        "evidence": [
                            "Log lines reference DB connection timeout / pool pressure",
                            "Elevated memory or error rate in incident metrics",
                        ],
                        "five_whys": [
                            {
                                "level": 1,
                                "question": "Why did response time increase?",
                                "answer": "Requests stalled waiting for database connections.",
                                "evidence": ["DB connection timeout log entries"],
                            },
                            {
                                "level": 2,
                                "question": "Why did database connections time out?",
                                "answer": "Connection pool saturation or stalled DB queries.",
                                "evidence": ["Latency spike paired with timeout errors"],
                            },
                        ],
                    },
                    {
                        "cause": "Transient host resource pressure (CPU/memory contention)",
                        "confidence": 0.28,
                        "evidence": ["Elevated resource utilization metrics in incident window"],
                        "five_whys": [],
                    },
                ],
                "confidence": 0.72,
                "uncertainty": "Live DB pool saturation counters and query-lock telemetry are missing from this window.",
                "next_step": "Inspect active DB connection pool metrics and slow query logs before restarting or draining connections.",
                "suggested_action_id": "drain_connections",
                "suggested_params": {"grace_period_seconds": 15},
            }
        elif "503" in lowered or "unavailable" in lowered or "crash" in lowered or "health" in lowered:
            payload = {
                "summary": "Service availability degraded with failing health checks or 503 responses.",
                "hypotheses": [
                    {
                        "cause": "Service worker process hung or crashed",
                        "confidence": 0.76,
                        "evidence": ["HTTP 503 / service unavailable signals in logs"],
                        "five_whys": [
                            {
                                "level": 1,
                                "question": "Why is the service returning 503?",
                                "answer": "Upstream workers are unresponsive to health probes.",
                                "evidence": ["Health check failures / 503 log lines"],
                            }
                        ],
                    },
                    {
                        "cause": "Recent deployment regression",
                        "confidence": 0.24,
                        "evidence": ["Requires deploy metadata check to rule out"],
                        "five_whys": [],
                    },
                ],
                "confidence": 0.76,
                "uncertainty": "Process exit code and recent deployment SHA are not present in the incident window.",
                "next_step": "Inspect service container logs and recent deployment history before executing a restart.",
                "suggested_action_id": "restart_service",
                "suggested_params": {"graceful": True},
            }
        elif "cpu" in lowered or "memory" in lowered or "traffic" in lowered or "latency" in lowered:
            payload = {
                "summary": "Sustained resource saturation and elevated request latency detected.",
                "hypotheses": [
                    {
                        "cause": "Horizontal capacity exhaustion under elevated load",
                        "confidence": 0.68,
                        "evidence": ["High CPU/memory utilization and latency metrics"],
                        "five_whys": [],
                    }
                ],
                "confidence": 0.68,
                "uncertainty": "Request-rate breakdown by endpoint is not included in the window.",
                "next_step": "Inspect per-instance CPU/memory distribution and request concurrency before scaling.",
                "suggested_action_id": "scale_container",
                "suggested_params": {"replicas": 2},
            }
        else:
            payload = {
                "summary": "Anomalous telemetry observed with insufficient root-cause specificity.",
                "hypotheses": [
                    {
                        "cause": "Undetermined transient application or dependency degradation",
                        "confidence": 0.45,
                        "evidence": ["Anomalous metric or log pattern reported in incident window"],
                        "five_whys": [],
                    }
                ],
                "confidence": 0.45,
                "uncertainty": "Telemetry window lacks distributed trace spans and dependency status.",
                "next_step": "Inspect recent service logs, dependency health, and trace spans before taking any recovery action.",
                "suggested_action_id": "inspect_logs",
                "suggested_params": {"tail_lines": 200},
            }

        return LLMResponse(
            provider=self.name,
            model=self.model,
            raw_text=json.dumps(payload),
            parsed_json=payload,
        )


def build_provider_registry(model_override: Optional[str] = None) -> dict[str, BaseLLMProvider]:
    """Instantiate all supported API providers from environment variables."""
    ollama_url = os.getenv("OLLAMA_BASE_URL", "").strip()
    ollama_model = os.getenv("OLLAMA_MODEL", "llama3.1").strip() or "llama3.1"

    return {
        "gemini": GeminiProvider(model=model_override),
        "openai": OpenAICompatibleProvider(
            name="openai",
            default_model="gpt-4o-mini",
            api_key_env="OPENAI_API_KEY",
            model=model_override,
        ),
        "anthropic": AnthropicProvider(model=model_override),
        "groq": OpenAICompatibleProvider(
            name="groq",
            default_model="llama-3.3-70b-versatile",
            api_key_env="GROQ_API_KEY",
            base_url="https://api.groq.com/openai/v1",
            model=model_override,
        ),
        "openrouter": OpenAICompatibleProvider(
            name="openrouter",
            default_model="google/gemini-2.0-flash-001",
            api_key_env="OPENROUTER_API_KEY",
            base_url="https://openrouter.ai/api/v1",
            model=model_override,
        ),
        "mistral": OpenAICompatibleProvider(
            name="mistral",
            default_model="mistral-small-latest",
            api_key_env="MISTRAL_API_KEY",
            base_url="https://api.mistral.ai/v1",
            model=model_override,
        ),
        "deepseek": OpenAICompatibleProvider(
            name="deepseek",
            default_model="deepseek-chat",
            api_key_env="DEEPSEEK_API_KEY",
            base_url="https://api.deepseek.com/v1",
            model=model_override,
        ),
        "together": OpenAICompatibleProvider(
            name="together",
            default_model="meta-llama/Llama-3.3-70B-Instruct-Turbo",
            api_key_env="TOGETHER_API_KEY",
            base_url="https://api.together.xyz/v1",
            model=model_override,
        ),
        "ollama": OpenAICompatibleProvider(
            name="ollama",
            default_model=ollama_model,
            api_key_env="OLLAMA_API_KEY",
            base_url=ollama_url or None,
            require_api_key=False,
            model=model_override,
        ),
        "mock": MockLLMProvider(model=model_override),
    }


DEFAULT_PROVIDER_ORDER = (
    "gemini",
    "openai",
    "anthropic",
    "groq",
    "openrouter",
    "mistral",
    "deepseek",
    "together",
    "ollama",
)


class MultiProviderRouter:
    """Routes structured JSON requests across configured LLM providers with failover."""

    def __init__(
        self,
        providers: Optional[list[BaseLLMProvider]] = None,
        allow_fallback: Optional[bool] = None,
        allow_mock_fallback: bool = False,
    ) -> None:
        self.allow_fallback = (
            allow_fallback
            if allow_fallback is not None
            else os.getenv("SENTINEL_LLM_FALLBACK", "true").lower() in {"1", "true", "yes"}
        )
        self.allow_mock_fallback = allow_mock_fallback

        if providers is not None:
            self.providers = providers
        else:
            self.providers = self._resolve_from_env()

    def _resolve_from_env(self) -> list[BaseLLMProvider]:
        model_override = os.getenv("SENTINEL_LLM_MODEL", "").strip() or None
        registry = build_provider_registry(model_override=model_override)
        spec = os.getenv("SENTINEL_LLM_PROVIDER", "auto").strip().lower()

        selected: list[BaseLLMProvider] = []
        if spec in {"", "auto"}:
            for name in DEFAULT_PROVIDER_ORDER:
                provider = registry[name]
                if provider.is_configured():
                    selected.append(provider)
        else:
            for raw_name in spec.split(","):
                name = raw_name.strip()
                if name in registry:
                    provider = registry[name]
                    if provider.is_configured() or name == "mock":
                        selected.append(provider)

        if not selected and self.allow_mock_fallback:
            selected.append(registry["mock"])
        return selected

    def configured_provider_names(self) -> list[str]:
        """List active provider names in priority order."""
        return [p.name for p in self.providers]

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        json_schema: Optional[dict[str, Any]] = None,
    ) -> LLMResponse:
        if not self.providers:
            raise LLMProviderError(
                "No LLM API providers are configured. Set GEMINI_API_KEY (or OPENAI_API_KEY / ANTHROPIC_API_KEY / GROQ_API_KEY / OPENROUTER_API_KEY / MISTRAL_API_KEY / DEEPSEEK_API_KEY / TOGETHER_API_KEY / OLLAMA_BASE_URL) or enable mock provider."
            )

        errors: list[str] = []
        for idx, provider in enumerate(self.providers):
            if not provider.is_configured():
                errors.append(f"{provider.name}: not configured")
                continue
            try:
                return provider.generate_json(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    json_schema=json_schema,
                )
            except Exception as exc:
                errors.append(f"{provider.name}: {exc}")
                if not self.allow_fallback and idx == 0:
                    break

        raise LLMProviderError("All configured LLM providers failed: " + "; ".join(errors))
