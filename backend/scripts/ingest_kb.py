"""Ingest the AVJNS knowledge base into Supabase pgvector (SUPER PROMPT §6).

Reads data/avjns_knowledge_base.jsonl, embeds the configured fields with
all-MiniLM-L6-v2, and upserts rows into kb_entries.

Usage (from backend/):
    python -m scripts.ingest_kb
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

# Allow running as a script: ensure backend/ is on the path.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.rag import build_embedding_input, embed_batch, upsert_entries  # noqa: E402

KB_PATH = Path(__file__).resolve().parents[1] / "data" / "avjns_knowledge_base.jsonl"


def load_entries(path: Path) -> list[dict]:
    entries: list[dict] = []
    with path.open("r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise ValueError(f"Bad JSON on line {lineno}: {e}") from e
    return entries


def to_row(entry: dict, embedding: list[float]) -> dict:
    """Map a KB entry to a kb_entries row. Full entry kept in `content` jsonb."""
    return {
        "id": entry["id"],
        "category_code": entry.get("category_code"),
        "category": entry.get("category"),
        "topic": entry.get("topic"),
        "instrument": entry.get("instrument"),
        "summary": entry.get("summary"),
        "content": entry,  # whole entry, so guidance can use key_points etc.
        "sources": entry.get("sources", []),
        "embedding": embedding,
    }


def ingest() -> int:
    entries = load_entries(KB_PATH)
    if not entries:
        print("No KB entries found.")
        return 0
    print(f"Loaded {len(entries)} entries. Embedding...")
    inputs = [build_embedding_input(e) for e in entries]
    embeddings = embed_batch(inputs)
    rows = [to_row(e, emb) for e, emb in zip(entries, embeddings)]
    print("Upserting to Supabase...")
    n = upsert_entries(rows)
    print(f"Upserted {n} entries.")
    return n


if __name__ == "__main__":
    ingest()
