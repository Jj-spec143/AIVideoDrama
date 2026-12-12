"""Tests for the Hugging Face structured text-generation adapter."""

import json

import httpx
import pytest
from pydantic import BaseModel, ConfigDict, Field

from app.services.huggingface_text_provider import HuggingFaceTextGenerationProvider


class StoryFixture(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1)
    characters: list[str] = Field(min_length=1)


@pytest.mark.anyio
async def test_provider_sends_json_schema_request_and_validates_response() -> None:
    captured: dict[str, object] = {}

    async def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["authorization"] = request.headers["Authorization"]
        captured["payload"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {"title": "Glass Harbor", "characters": ["Mara"]}
                            )
                        }
                    }
                ]
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = HuggingFaceTextGenerationProvider(
        api_token="test-token",
        model="Qwen/Qwen3-32B",
        client=client,
    )
    try:
        result = await provider.generate_structured(
            StoryFixture,
            "Create a series bible.",
            context={"genre": "mystery"},
        )
    finally:
        await client.aclose()

    assert result.title == "Glass Harbor"
    assert result.characters == ["Mara"]
    assert captured["url"] == "https://router.huggingface.co/v1/chat/completions"
    assert captured["authorization"] == "Bearer test-token"
    payload = captured["payload"]
    assert payload["model"] == "Qwen/Qwen3-32B"
    assert payload["response_format"]["type"] == "json_schema"
    assert payload["response_format"]["json_schema"]["strict"] is True
    assert payload["messages"][1]["content"].endswith('{"genre": "mystery"}')


@pytest.mark.anyio
async def test_provider_rejects_schema_invalid_model_output() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"title": "", "characters": []}'}}]},
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = HuggingFaceTextGenerationProvider(
        api_token="test-token",
        model="Qwen/Qwen3-32B",
        client=client,
    )
    try:
        with pytest.raises(ValueError, match="invalid StoryFixture"):
            await provider.generate_structured(StoryFixture, "Create a bible.")
    finally:
        await client.aclose()


@pytest.mark.anyio
async def test_provider_surfaces_http_failures_without_retrying() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="rate limited")

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = HuggingFaceTextGenerationProvider(
        api_token="test-token",
        model="Qwen/Qwen3-32B",
        client=client,
    )
    try:
        with pytest.raises(RuntimeError, match="HTTP 429"):
            await provider.generate_structured(StoryFixture, "Create a bible.")
    finally:
        await client.aclose()


def test_provider_requires_token_and_model() -> None:
    with pytest.raises(ValueError, match="token"):
        HuggingFaceTextGenerationProvider(api_token=" ", model="Qwen/Qwen3-32B")
    with pytest.raises(ValueError, match="model"):
        HuggingFaceTextGenerationProvider(api_token="token", model=" ")
