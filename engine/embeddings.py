import numpy as np
from sentence_transformers import SentenceTransformer

from engine.config import settings

_model = None


def _get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer(settings.embedding_model)
    return _model


def embed_texts(texts: list[str]) -> np.ndarray:
    vec = _get_model().encode(texts, normalize_embeddings=True)
    return np.asarray(vec)


def embed_query(text: str) -> np.ndarray:
    return embed_texts([text])[0]