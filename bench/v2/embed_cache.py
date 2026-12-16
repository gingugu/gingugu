"""An on-disk embedding cache for track E (LongMemEval).

Each LongMemEval question ships its own haystack, and the adapter builds a fresh
brain per question, so the same session text is embedded again and again: on M,
237,655 session slots hold 49,018 unique texts, and embedding is 99% of the run
time (one question: 216 s of 222 s in ONNX). This wrapper encodes each text once,
across questions and across runs, keyed by (model name, sha256 of the text).

Vectors are stored as the same little-endian float32 bytes the brain stores, and
every call returns the decoded form, so a hit and a miss are bit-identical. A
failed encode (None) is never cached. Bench-only: production never sees this.
"""

from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path
from typing import Any

from gingugu.embeddings import EmbeddingProvider, pack, unpack


class CachedEmbedder:
    def __init__(self, inner: EmbeddingProvider, path: str | Path) -> None:
        self._inner = inner
        self._conn = sqlite3.connect(str(path))
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("CREATE TABLE IF NOT EXISTS vec (key TEXT PRIMARY KEY, blob BLOB)")
        self._conn.commit()

    def __getattr__(self, name: str) -> Any:
        # Only reached for attributes not defined here: model_name, dim, max_tokens,
        # enabled, token_offsets - whatever storage and chunking read off the provider.
        if name.startswith("_"):
            raise AttributeError(name)
        return getattr(self._inner, name)

    def _key(self, text: str) -> str:
        raw = f"{self._inner.model_name}\0{text}".encode()
        return hashlib.sha256(raw).hexdigest()

    def encode(self, text: str) -> list[float] | None:
        return self.encode_many([text])[0]

    def encode_many(self, texts: list[str]) -> list[list[float] | None]:
        keys = [self._key(t) for t in texts]
        found: dict[str, bytes] = {}
        for key in set(keys):
            row = self._conn.execute("SELECT blob FROM vec WHERE key = ?", (key,)).fetchone()
            if row:
                found[key] = row[0]
        misses: dict[str, str] = {}
        for key, text in zip(keys, texts, strict=True):
            if key not in found:
                misses.setdefault(key, text)
        if misses:
            vecs = self._inner.encode_many(list(misses.values()))
            rows = [(k, pack(v)) for k, v in zip(misses, vecs, strict=True) if v is not None]
            self._conn.executemany("INSERT OR REPLACE INTO vec VALUES (?, ?)", rows)
            self._conn.commit()
            found.update(rows)
        return [unpack(found[k]) if k in found else None for k in keys]

    def close(self) -> None:
        self._conn.close()
