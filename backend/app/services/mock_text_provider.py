"""Deterministic queued-response provider for tests and local development."""

from collections import deque
from collections.abc import Mapping, Sequence
from typing import TypeVar

from pydantic import BaseModel

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class MockTextGenerationProvider:
    """Return queued fixtures through the same schema-validation path as real providers."""

    def __init__(self, responses: Sequence[BaseModel | Mapping[str, object]]) -> None:
        self._responses = deque(responses)
        self.requests: list[dict[str, object]] = []

    async def generate_structured(
        self,
        output_schema: type[SchemaT],
        prompt: str,
        *,
        context: Mapping[str, object] | None = None,
    ) -> SchemaT:
        if not prompt.strip():
            raise ValueError("Prompt must not be empty")
        self.requests.append({"prompt": prompt, "context": dict(context or {})})
        if not self._responses:
            raise RuntimeError("Mock text provider has no queued response")

        response = self._responses.popleft()
        if isinstance(response, BaseModel):
            response = response.model_dump(mode="python")
        return output_schema.model_validate(response)
