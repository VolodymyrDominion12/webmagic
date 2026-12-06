import json
import re
from typing import Any, Protocol

import httpx

from webmagic.core.config import settings


class AiProviderError(RuntimeError):
    """Raised when an AI provider fails or returns invalid structured output."""


class AiJsonProvider(Protocol):
    async def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]: ...


def extract_json_object(raw_text: str) -> dict[str, Any]:
    cleaned = raw_text.strip()
    fence_match = re.match(
        r"^```(?:json)?\s*(.*?)\s*```$", cleaned, flags=re.DOTALL | re.IGNORECASE
    )
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise AiProviderError("AI повернув невалідний JSON. Спробуйте ще раз.") from exc

    if not isinstance(parsed, dict):
        raise AiProviderError("AI-відповідь має бути JSON-об'єктом.")
    return parsed


class GeminiJsonProvider:
    """Google Gemini REST API adapter with enforced application/json output."""

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-2.5-flash",
        timeout: float = 35.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout = timeout
        self._http_client = http_client

    async def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        if not self._api_key.strip():
            raise AiProviderError(
                "Не задано AI_API_KEY у .env. Додайте ключ Gemini або скористайтеся "
                "локальним режимом шаблону."
            )

        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/{self._model}:generateContent"
        )
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.4,
            },
        }

        own_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(timeout=self._timeout)
        try:
            resp = await client.post(
                url,
                headers={"x-goog-api-key": self._api_key, "Content-Type": "application/json"},
                json=payload,
            )
            if resp.status_code != 200:
                raise AiProviderError(f"Gemini API повернув помилку HTTP {resp.status_code}.")
            body = resp.json()
        except httpx.HTTPError as exc:
            raise AiProviderError(f"Помилка з'єднання з Gemini API: {exc}") from exc
        finally:
            if own_client:
                await client.aclose()

        try:
            text = body["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AiProviderError("Неочікувана структура відповіді від Gemini API.") from exc

        return extract_json_object(str(text))


class OpenAiCompatibleProvider:
    """OpenAI / OpenRouter / DeepSeek / Ollama compatible chat completions adapter."""

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str = "https://api.openai.com/v1",
        timeout: float = 35.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._http_client = http_client

    async def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        if not self._api_key.strip():
            raise AiProviderError(
                "Не задано AI_API_KEY у .env. Додайте API-ключ або скористайтеся "
                "локальним режимом шаблону."
            )

        url = f"{self._base_url}/chat/completions"
        payload = {
            "model": self._model,
            "response_format": {"type": "json_object"},
            "temperature": 0.4,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }

        own_client = self._http_client is None
        client = self._http_client or httpx.AsyncClient(timeout=self._timeout)
        try:
            resp = await client.post(
                url,
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
            if resp.status_code != 200:
                raise AiProviderError(f"AI API повернув помилку HTTP {resp.status_code}.")
            body = resp.json()
        except httpx.HTTPError as exc:
            raise AiProviderError(f"Помилка з'єднання з AI API: {exc}") from exc
        finally:
            if own_client:
                await client.aclose()

        try:
            text = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AiProviderError(
                "Неочікувана структура відповіді від OpenAI-сумісного API."
            ) from exc

        return extract_json_object(str(text))


def get_configured_provider() -> AiJsonProvider:
    provider_name = settings.ai_provider.strip().lower()
    api_key = settings.ai_api_key.get_secret_value()
    if provider_name == "gemini":
        return GeminiJsonProvider(
            api_key=api_key,
            model=settings.ai_model,
            timeout=settings.ai_timeout_seconds,
        )
    if provider_name in {"openai", "openrouter", "deepseek", "ollama"}:
        return OpenAiCompatibleProvider(
            api_key=api_key,
            model=settings.ai_model,
            base_url=settings.ai_base_url,
            timeout=settings.ai_timeout_seconds,
        )
    raise AiProviderError(f"Непідтримуваний AI_PROVIDER: {settings.ai_provider!r}")
