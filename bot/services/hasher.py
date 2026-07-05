from __future__ import annotations

import asyncio
import hashlib
import logging
import pickle
from typing import Optional

import numpy as np

from db.storage import Storage

logger = logging.getLogger(__name__)

try:
    from sentence_transformers import SentenceTransformer
    _model = SentenceTransformer("paraphrase-multilingual-MiniLM-L12-v2")
    HAS_EMBEDDINGS = True
except Exception:
    _model = None
    HAS_EMBEDDINGS = False


def _text_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _get_embedding(text: str) -> bytes | None:
    if not HAS_EMBEDDINGS or not _model:
        return None
    try:
        vec = _model.encode(text[:1000])
        return pickle.dumps(vec)
    except Exception:
        return None


def _cosine_similarity(vec1: np.ndarray, vec2: np.ndarray) -> float:
    return float(np.dot(vec1, vec2) / (np.linalg.norm(vec1) * np.linalg.norm(vec2)))


async def check_duplicate(storage: Storage, user_id: int, new_text: str) -> tuple[bool, float]:
    """Проверяет, не является ли новый текст дубликатом существующих.
    Возвращает (is_duplicate, max_similarity)."""
    text_hash = _text_hash(new_text)

    if not HAS_EMBEDDINGS:
        # Без эмбеддингов — только по хэшу
        existing = await storage.get_embeddings(user_id)
        for emb in existing:
            if emb.text_hash == text_hash:
                return True, 1.0
        return False, 0.0

    new_emb = _get_embedding(new_text)
    if new_emb is None:
        return False, 0.0

    new_vec = pickle.loads(new_emb)
    existing = await storage.get_embeddings(user_id)
    max_sim = 0.0

    for emb in existing:
        if emb.embedding:
            try:
                old_vec = pickle.loads(emb.embedding)
                sim = _cosine_similarity(new_vec, old_vec)
                max_sim = max(max_sim, sim)
            except Exception:
                pass

    return max_sim > 0.85, max_sim


async def save_embedding(storage: Storage, user_id: int, post_id: int, text: str):
    text_hash = _text_hash(text)
    emb_bytes = _get_embedding(text)
    await storage.save_embedding(user_id, post_id, text_hash + text[:50], emb_bytes or b"")
