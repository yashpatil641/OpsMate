import asyncio
from functools import lru_cache
from typing import Protocol

import httpx
from openai import AsyncOpenAI

from app.core.config import Settings


class EmbeddingConfigError(RuntimeError):
    """Raised when the configured embedding provider is missing credentials or misconfigured."""


class EmbeddingProvider(Protocol):
    dimension: int

    async def embed_texts(self, texts: list[str]) -> list[list[float]]: ...

    async def embed_query(self, text: str) -> list[float]: ...


@lru_cache(maxsize=2)
def _get_fastembed_model(model_name: str):
    from fastembed import TextEmbedding

    return TextEmbedding(model_name=model_name)


class FastEmbedEmbeddingProvider:
    def __init__(self, model_name: str, expected_dimension: int) -> None:
        self.model_name = model_name
        self.dimension = expected_dimension

    def _embed_sync(self, texts: list[str]) -> list[list[float]]:
        model = _get_fastembed_model(self.model_name)
        vectors = [vec.tolist() for vec in model.embed(texts)]
        for vec in vectors:
            if len(vec) != self.dimension:
                raise EmbeddingConfigError(
                    f"Embedding dimension mismatch: model '{self.model_name}' produced "
                    f"{len(vec)} dimensions, but EMBEDDING_DIMENSION={self.dimension}."
                )
        return vectors

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        try:
            return await asyncio.to_thread(self._embed_sync, texts)
        except EmbeddingConfigError:
            raise
        except Exception as exc:
            raise EmbeddingConfigError(
                f"Local FastEmbed embedding failed for model '{self.model_name}': {exc}"
            ) from exc

    async def embed_query(self, text: str) -> list[float]:
        result = await self.embed_texts([text])
        return result[0]


class OpenAIEmbeddingProvider:
    def __init__(
        self,
        *,
        api_key: str,
        model_name: str,
        expected_dimension: int,
        base_url: str | None = None,
    ) -> None:
        if not api_key and not base_url:
            raise EmbeddingConfigError(
                "EMBEDDING_API_KEY is required when EMBEDDING_PROVIDER=openai."
            )
        self.client = AsyncOpenAI(
            api_key=api_key or "not-needed",
            base_url=base_url or None,
            timeout=30.0,
        )
        self.model_name = model_name
        self.dimension = expected_dimension

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        resp = await self.client.embeddings.create(model=self.model_name, input=texts)
        vectors = [list(item.embedding) for item in resp.data]
        for vec in vectors:
            if len(vec) != self.dimension:
                raise EmbeddingConfigError(
                    f"Embedding dimension mismatch: model '{self.model_name}' returned "
                    f"{len(vec)} dimensions, expected EMBEDDING_DIMENSION={self.dimension}."
                )
        return vectors

    async def embed_query(self, text: str) -> list[float]:
        result = await self.embed_texts([text])
        return result[0]


class OllamaEmbeddingProvider:
    def __init__(self, *, base_url: str, model_name: str, expected_dimension: int) -> None:
        self.base_url = (base_url or "http://localhost:11434").rstrip("/")
        self.model_name = model_name
        self.dimension = expected_dimension

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{self.base_url}/api/embed",
                json={"model": self.model_name, "input": texts},
            )
            resp.raise_for_status()
            data = resp.json()
        vectors = data.get("embeddings") or []
        if len(vectors) != len(texts):
            raise EmbeddingConfigError("Ollama embedding response count mismatch.")
        for vec in vectors:
            if len(vec) != self.dimension:
                raise EmbeddingConfigError(
                    f"Embedding dimension mismatch: Ollama returned {len(vec)} dims, "
                    f"expected {self.dimension}."
                )
        return [[float(x) for x in vec] for vec in vectors]

    async def embed_query(self, text: str) -> list[float]:
        result = await self.embed_texts([text])
        return result[0]


def get_embedding_provider(settings: Settings) -> EmbeddingProvider:
    provider = settings.embedding_provider.strip().lower()
    if provider in ("fastembed", "local", "sentence-transformers"):
        model_name = settings.embedding_model.strip() or "sentence-transformers/all-MiniLM-L6-v2"
        if "/" not in model_name and model_name == "all-MiniLM-L6-v2":
            model_name = "sentence-transformers/all-MiniLM-L6-v2"
        return FastEmbedEmbeddingProvider(
            model_name=model_name,
            expected_dimension=settings.embedding_dimension,
        )
    if provider == "openai":
        return OpenAIEmbeddingProvider(
            api_key=settings.embedding_api_key,
            model_name=settings.embedding_model,
            expected_dimension=settings.embedding_dimension,
            base_url=settings.embedding_base_url or None,
        )
    if provider == "ollama":
        return OllamaEmbeddingProvider(
            base_url=settings.embedding_base_url or "http://localhost:11434",
            model_name=settings.embedding_model,
            expected_dimension=settings.embedding_dimension,
        )
    raise EmbeddingConfigError(
        f"Unsupported EMBEDDING_PROVIDER '{settings.embedding_provider}'. "
        "Choose one of: fastembed, sentence-transformers, openai, ollama."
    )
