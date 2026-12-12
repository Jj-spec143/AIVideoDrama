"""Hugging Face Inference Providers adapter for structured text generation."""

import json
from collections.abc import Mapping
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

SchemaT = TypeVar("SchemaT", bound=BaseModel)

DEFAULT_BASE_URL = "https://router.huggingface.co/v1/chat/completions"


class HuggingFaceTextGenerationProvider:
    """Call the Hugging Face OpenAI-compatible router and validate structured output."""

    def __init__(
        self,
        *,
        api_token: str,
        model: str,
        base_url: str = DEFAULT_BASE_URL,
        timeout_seconds: float = 120,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if not api_token.strip():
            raise ValueError("Hugging Face API token must not be empty")
        if not model.strip():
            raise ValueError("Hugging Face model must not be empty")
        if timeout_seconds <= 0:
            raise ValueError("Timeout must be greater than zero")
        self._api_token = api_token
        self._model = model
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds
        self._client = client

    async def generate_structured(
        self,
        output_schema: type[SchemaT],
        prompt: str,
        *,
        context: Mapping[str, object] | None = None,
    ) -> SchemaT:
        """Generate JSON-schema-constrained content and validate it with Pydantic."""
        if not prompt.strip():
            raise ValueError("Prompt must not be empty")

        messages = [
            {
                "role": "system",
                "content": (
                    "You are a professional serialized-drama story editor. "
                    "Follow the task instructions and return only content matching "
                    "the supplied JSON schema."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"{prompt.strip()}\n\n"
                    "Generation context (JSON):\n"
                    f"{json.dumps(dict(context or {}), ensure_ascii=False, default=str)}"
                ),
            },
        ]
        payload = {
            "model": self._model,
            "messages": messages,
            "temperature": 0.4,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": output_schema.__name__,
                    "schema": output_schema.model_json_schema(),
                    "strict": True,
                },
            },
        }
        headers = {
            "Authorization": f"Bearer {self._api_token}",
            "Content-Type": "application/json",
        }

        if self._client is not None:
            response = await self._client.post(
                self._base_url,
                json=payload,
                headers=headers,
                timeout=self._timeout_seconds,
            )
        else:
            async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                response = await client.post(self._base_url, json=payload, headers=headers)

        if response.is_error:
            detail = response.text[:1000]
            raise RuntimeError(
                f"Hugging Face inference request failed (HTTP {response.status_code}): "
                f"{detail}"
            )

        try:
            body = response.json()
            content = body["choices"][0]["message"]["content"]
            if not isinstance(content, str):
                raise TypeError("The provider response content was not text")
            decoded = json.loads(content)
            return output_schema.model_validate(decoded)
        except (KeyError, IndexError, TypeError, ValueError, ValidationError) as exc:
            raise ValueError(
                f"Hugging Face returned an invalid {output_schema.__name__} response"
            ) from exc
