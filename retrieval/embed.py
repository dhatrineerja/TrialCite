"""Text embeddings (ADR-0003): BAAI/bge-small-en-v1.5, 384 dimensions, on CPU."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol

MODEL = "BAAI/bge-small-en-v1.5"
DIM = 384
# bge models want this prefix on short queries, not on the passages searched.
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class Embedder(Protocol):
    model: str

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class FastEmbedder:
    """fastembed (ONNX) wrapper; the model is downloaded once and cached."""

    def __init__(self, model: str = MODEL, batch_size: int = 64) -> None:
        from fastembed import TextEmbedding

        self.model = model
        self._batch = batch_size
        self._m: Any = TextEmbedding(model_name=model)

    def embed_passages(self, texts: Sequence[str]) -> list[list[float]]:
        return [v.tolist() for v in self._m.embed(list(texts), batch_size=self._batch)]

    def embed_query(self, text: str) -> list[float]:
        return [float(x) for x in next(iter(self._m.embed([QUERY_PREFIX + text])))]
