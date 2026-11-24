import math
from functools import lru_cache

from openai import OpenAI


@lru_cache
def client() -> OpenAI:
    return OpenAI(timeout=25, max_retries=1)


def checked(vector: list[float]) -> list[float]:
    if (
        len(vector) != 1536
        or not all(math.isfinite(v) for v in vector)
        or not any(vector)
    ):
        raise ValueError("invalid embedding")
    return vector


def embed(inputs: list[str]) -> list[list[float]]:
    result = client().embeddings.create(
        model="text-embedding-3-small",
        dimensions=1536,
        input=[s.encode()[:8000].decode(errors="ignore") for s in inputs],
    )
    items = sorted(result.data, key=lambda item: item.index)
    if [item.index for item in items] != list(range(len(inputs))):
        raise ValueError("incomplete embedding batch")
    return [checked(item.embedding) for item in items]
