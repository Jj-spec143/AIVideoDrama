"""Provider-neutral structured text generation contract."""

from collections.abc import Mapping
from typing import Protocol, TypeVar

from pydantic import BaseModel

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class TextGenerationProvider(Protocol):
    """Generate validated structured content without exposing vendor SDK types."""

    async def generate_structured(
        self,
        output_schema: type[SchemaT],
        prompt: str,
        *,
        context: Mapping[str, object] | None = None,
    ) -> SchemaT:
        """Return an instance of output_schema or raise a provider/validation error."""
        ...
