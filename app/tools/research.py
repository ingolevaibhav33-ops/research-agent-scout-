from dataclasses import dataclass

import httpx
from urllib.parse import urlsplit

from app.config.settings import Settings
from app.tools.errors import (
    PermanentProviderError,
    ProviderConfigurationError,
    TransientProviderError,
)


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    content: str
    published_at: str | None = None


class TavilySearch:
    """Tavily web search adapter. Fails closed when no real API key is configured."""

    endpoint = "https://api.tavily.com/search"

    def __init__(self, settings: Settings, client: httpx.Client | None = None):
        self.settings = settings
        self.client = client or httpx.Client(timeout=25)

    def search(self, query: str, limit: int) -> list[SearchResult]:
        key = self.settings.tavily_api_key.get_secret_value()
        if not key:
            raise ProviderConfigurationError("TAVILY_API_KEY is required for web research")
        try:
            response = self.client.post(
                self.endpoint,
                json={
                    "api_key": key,
                    "query": query,
                    "max_results": limit,
                    "include_raw_content": True,
                    "search_depth": "basic",
                },
            )
        except httpx.TimeoutException as exc:
            raise TransientProviderError("Tavily search timed out") from exc
        except httpx.HTTPError as exc:
            raise TransientProviderError("Tavily search request failed") from exc
        if response.status_code == 429 or response.status_code >= 500:
            raise TransientProviderError(f"Tavily returned HTTP {response.status_code}")
        if response.status_code in (401, 403):
            raise PermanentProviderError("Tavily rejected the configured credentials")
        if response.is_error:
            raise PermanentProviderError(f"Tavily returned HTTP {response.status_code}")
        try:
            payload = response.json()
            results = []
            for item in payload.get("results", [])[:limit]:
                if not item.get("url"):
                    continue
                url = str(item["url"])
                if urlsplit(url).scheme not in {"http", "https"} or not urlsplit(url).netloc:
                    continue
                results.append(SearchResult(
                    title=str(item.get("title") or "Untitled")[:1000],
                    url=url,
                    content=str(item.get("raw_content") or item.get("content") or "")[:12000],
                    published_at=item.get("published_date"),
                ))
            return results
        except (ValueError, TypeError, KeyError) as exc:
            raise PermanentProviderError("Tavily returned an invalid response") from exc


class OpenAICompatibleLLM:
    """Configurable chat-completions API. Supports OpenAI-compatible providers."""

    def __init__(self, settings: Settings, client: httpx.Client | None = None):
        self.settings = settings
        self.client = client or httpx.Client(timeout=60)

    def analyze(self, system_prompt: str, user_prompt: str, response_schema: dict) -> dict:
        key = self.settings.llm_api_key.get_secret_value()
        if not key:
            raise ProviderConfigurationError("LLM_API_KEY is required for research analysis")
        try:
            response = self.client.post(
                f"{self.settings.llm_base_url}/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json={
                    "model": self.settings.llm_model,
                    "temperature": 0,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
        except httpx.TimeoutException as exc:
            raise TransientProviderError("LLM request timed out") from exc
        except httpx.HTTPError as exc:
            raise TransientProviderError("LLM request failed") from exc
        if response.status_code == 429 or response.status_code >= 500:
            raise TransientProviderError(f"LLM provider returned HTTP {response.status_code}")
        if response.status_code in (401, 403):
            raise PermanentProviderError("LLM provider rejected the configured credentials")
        if response.is_error:
            raise PermanentProviderError(f"LLM provider returned HTTP {response.status_code}")
        try:
            content = response.json()["choices"][0]["message"]["content"]
            import json

            data = json.loads(content)
            if not isinstance(data, dict):
                raise ValueError("Expected JSON object")
            return data
        except (ValueError, KeyError, TypeError, IndexError) as exc:
            raise PermanentProviderError("LLM returned invalid structured output") from exc
