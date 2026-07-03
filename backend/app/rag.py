"""Embeddings + Supabase pgvector access (SUPER PROMPT §6).

The same embedding model (all-MiniLM-L6-v2, 384-d) is used for ingest and query.
Real services only: this module raises if Supabase is not configured.
"""
from __future__ import annotations

import threading
from typing import Any

from .config import get_settings

# ---------------------------------------------------------------------------
# Embedding model (lazy singleton, loading is slow, ~80MB download once).
# ---------------------------------------------------------------------------
_model_lock = threading.Lock()
_model: Any = None


def get_embedder() -> Any:
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                from sentence_transformers import SentenceTransformer

                _model = SentenceTransformer(get_settings().embed_model)
    return _model


def embed_text(text: str) -> list[float]:
    """Embed a single string into a 384-d vector (Python floats)."""
    vec = get_embedder().encode(text, normalize_embeddings=True)
    return [float(x) for x in vec.tolist()]


def embed_batch(texts: list[str]) -> list[list[float]]:
    vecs = get_embedder().encode(texts, normalize_embeddings=True)
    return [[float(x) for x in v.tolist()] for v in vecs]


def build_embedding_input(entry: dict) -> str:
    """Concatenate the fields specified for ingestion (§6 ingestion rule)."""
    key_points = " ".join(entry.get("key_points", []) or [])
    return " ".join(
        filter(
            None,
            [
                entry.get("topic", ""),
                entry.get("instrument", ""),
                entry.get("summary", ""),
                key_points,
                entry.get("victim_relevance", ""),
            ],
        )
    ).strip()


# ---------------------------------------------------------------------------
# Supabase client (lazy singleton).
# ---------------------------------------------------------------------------
_sb_lock = threading.Lock()
_sb: Any = None


def get_supabase() -> Any:
    global _sb
    if _sb is None:
        settings = get_settings()
        if not settings.supabase_configured:
            raise RuntimeError(
                "Supabase is not configured. Set SUPABASE_URL and "
                "SUPABASE_SERVICE_KEY (see .env.example)."
            )
        with _sb_lock:
            if _sb is None:
                from supabase import create_client

                _sb = create_client(
                    settings.supabase_url, settings.supabase_service_key
                )
    return _sb


def match_kb_entries(
    query: str, k: int, filter_category: int | None
) -> list[dict]:
    """Embed the query and call the match_kb_entries RPC. Returns raw rows."""
    embedding = embed_text(query)
    payload = {
        "query_embedding": embedding,
        "match_count": k,
        "filter_category": filter_category if filter_category else None,
    }
    resp = get_supabase().rpc("match_kb_entries", payload).execute()
    return resp.data or []


def upsert_entries(rows: list[dict]) -> int:
    """Upsert KB rows (with embeddings) into Supabase. Returns count."""
    if not rows:
        return 0
    get_supabase().table("kb_entries").upsert(rows).execute()
    return len(rows)
