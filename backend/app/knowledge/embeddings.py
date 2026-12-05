from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Protocol

import httpx

from app.config import Settings
from app.providers.http import HttpLimits, ProviderError, SafeHttpProvider


class EmbeddingProvider(Protocol):
    model: str
    version: str
    dimensions: int

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class OllamaEmbeddingProvider:
    """Deployment-configured Ollama embedding adapter; never derives endpoint from content."""

    def __init__(
        self,
        base_url: str,
        model: str,
        version: str,
        dimensions: int,
        allowed_cidrs: Iterable[str] = (),
    ) -> None:
        self.model = model
        self.version = version
        self.dimensions = dimensions
        self._safe = SafeHttpProvider(
            base_url,
            allowed_cidrs=allowed_cidrs,
            limits=HttpLimits(max_response_bytes=2_000_000, max_results=256, retries=1),
        )

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts or len(texts) > 128 or any(not text or len(text) > 8000 for text in texts):
            raise ProviderError("embedding_input_limit", "Embedding input exceeds limits")
        pins = await self._safe._validated_pins()
        transport = self._safe._transport_factory(pins, self._safe._verify, 2)
        url = f"{self._safe.base_url}/api/embed"
        try:
            async with httpx.AsyncClient(
                transport=transport,
                timeout=httpx.Timeout(connect=2, read=30, write=5, pool=2),
                follow_redirects=False,
                trust_env=False,
                max_redirects=0,
            ) as client:
                async with client.stream(
                    "POST", url, json={"model": self.model, "input": texts}
                ) as response:
                    if response.status_code < 200 or response.status_code >= 300:
                        raise ProviderError(
                            "embedding_upstream", "Embedding service returned an error"
                        )
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        body.extend(chunk)
                        if len(body) > 2_000_000:
                            raise ProviderError(
                                "embedding_response_limit", "Embedding response exceeded limit"
                            )
        except httpx.HTTPError as exc:
            raise ProviderError("embedding_transport", "Embedding service request failed") from exc
        try:
            payload = json.loads(body)
        except json.JSONDecodeError as exc:
            raise ProviderError("embedding_invalid_response", "Invalid embedding response") from exc
        vectors = payload.get("embeddings") if isinstance(payload, dict) else None
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise ProviderError("embedding_invalid_response", "Invalid embedding response")
        normalized: list[list[float]] = []
        for vector in vectors:
            if not isinstance(vector, list) or len(vector) != self.dimensions:
                raise ProviderError(
                    "embedding_dimension", "Embedding dimension does not match model"
                )
            if any(
                not isinstance(value, int | float) or not (-1e6 < value < 1e6) for value in vector
            ):
                raise ProviderError(
                    "embedding_invalid_response", "Embedding contains invalid values"
                )
            normalized.append([float(value) for value in vector])
        return normalized


def configured_embedding(settings: Settings) -> EmbeddingProvider:
    if not settings.ollama_url:
        raise ProviderError("embedding_unconfigured", "Embedding service is not configured")
    if settings.embedding_dimensions != 768:
        raise ProviderError(
            "embedding_configuration",
            "Configured embedding dimensions do not match the migrated vector schema",
        )
    return OllamaEmbeddingProvider(
        settings.ollama_url,
        settings.embedding_model,
        settings.embedding_version,
        settings.embedding_dimensions,
        settings.cidr_list(settings.ollama_allowed_cidrs),
    )
