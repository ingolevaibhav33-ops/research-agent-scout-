import httpx
import pytest

from app.config.settings import Settings
from app.tools.errors import ProviderConfigurationError
from app.tools.research import OpenAICompatibleLLM, TavilySearch


def test_search_fails_closed_without_real_key():
    with pytest.raises(ProviderConfigurationError):
        TavilySearch(Settings(_env_file=None)).search("test", 3)


def test_tavily_adapter_parses_provider_contract():
    def handler(request):
        assert request.url.host == "api.tavily.com"
        return httpx.Response(200, json={"results": [{"title": "Example", "url": "https://example.org/a", "raw_content": "Verified text"}]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    settings = Settings(_env_file=None, tavily_api_key="test-secret")
    result = TavilySearch(settings, client).search("topic", 2)
    assert result[0].title == "Example"
    assert result[0].content == "Verified text"


def test_openai_compatible_llm_parses_json_response():
    def handler(request):
        assert request.url.path.endswith("/chat/completions")
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"findings": []}'}}]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    settings = Settings(_env_file=None, llm_api_key="test-secret")
    assert OpenAICompatibleLLM(settings, client).analyze("system", "user", {}) == {"findings": []}
