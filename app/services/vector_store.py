"""Section vectors of the knowledge base: one matrix in memory, one file on disk.

Vectors are keyed by the hash of the text they were computed from. So a passage that sits in
two collections is embedded once, an edited section gets a new vector by itself, and a file
computed on a fast machine can be copied to a slow one.
"""

from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING

import numpy as np


if TYPE_CHECKING:
    from pathlib import Path


logger = logging.getLogger(__name__)


class VectorStore:
    def __init__(self, path: Path, model: str, dimension: int):
        self.path = path
        self.model = model
        self._dim = dimension
        self._rows: dict[str, int] = {}
        self._matrix = np.zeros((0, dimension), np.float32)
        # Grows on every change; lets callers cache row lookups.
        self.version = 0
        self._lock = threading.Lock()

    def __len__(self) -> int:
        return len(self._rows)

    def __contains__(self, key: str) -> bool:
        return key in self._rows

    def load(self) -> None:
        """Read the file; a missing, broken or other-model file means an empty store."""
        if not self.path.exists():
            return
        try:
            with np.load(self.path, allow_pickle=False) as data:
                if str(data["model"]) != self.model:
                    logger.info(
                        "Knowledge embeddings: %s is of another model, rebuilding", self.path
                    )
                    return
                keys = [k.decode() for k in data["keys"].tolist()]
                matrix = data["vectors"].astype(np.float32)
            if matrix.shape != (len(keys), self._dim):
                raise ValueError(f"unexpected shape {matrix.shape} for {len(keys)} keys")
        except Exception as e:
            logger.warning("Knowledge embeddings: can't read %s: %s", self.path, e)
            return
        with self._lock:
            self._rows = {k: i for i, k in enumerate(keys)}
            self._matrix = matrix
            self.version += 1
        logger.info("📦 Knowledge embeddings: %d vectors loaded", len(keys))

    def save(self) -> None:
        with self._lock:
            keys, matrix = list(self._rows), self._matrix
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        with tmp.open("wb") as f:
            np.savez(
                f,
                model=np.array(self.model),
                keys=np.array(keys, dtype="S32"),
                vectors=matrix.astype(np.float16),  # half the size, same ranking
            )
        tmp.replace(self.path)

    def add(self, keys: list[str], vectors: np.ndarray) -> None:
        with self._lock:
            new = [i for i, k in enumerate(keys) if k not in self._rows]
            base = len(self._rows)
            # New objects instead of in-place changes: a search running now keeps its own.
            self._matrix = np.concatenate([self._matrix, vectors[new]])
            self._rows = {**self._rows, **{keys[i]: base + n for n, i in enumerate(new)}}
            self.version += 1

    def keep_only(self, keys: set[str]) -> int:
        """Drop vectors whose text is gone. Returns how many were dropped."""
        with self._lock:
            kept = [(k, row) for k, row in self._rows.items() if k in keys]
            dropped = len(self._rows) - len(kept)
            self._matrix = self._matrix[[row for _, row in kept]]
            self._rows = {k: n for n, (k, _) in enumerate(kept)}
            self.version += 1
        return dropped

    def clear(self) -> None:
        self.keep_only(set())

    def snapshot(self) -> tuple[int, dict[str, int], np.ndarray]:
        """(version, key → row, matrix) that belong together."""
        with self._lock:
            return self.version, self._rows, self._matrix
