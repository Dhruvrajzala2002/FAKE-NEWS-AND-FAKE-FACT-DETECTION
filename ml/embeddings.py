"""Multilingual sentence embedding generator using paraphrase-multilingual-MiniLM-L12-v2."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

import numpy as np
from sentence_transformers import SentenceTransformer

DEFAULT_MODEL_NAME = os.getenv("EMBEDDING_MODEL_NAME", "paraphrase-multilingual-MiniLM-L12-v2")


def _resolve_cached_snapshot(model_name: str) -> Optional[str]:
    """Return local HuggingFace snapshot directory if already cached on disk."""
    repo_id = model_name if "/" in model_name else f"sentence-transformers/{model_name}"
    cache_dir_name = "models--" + repo_id.replace("/", "--")
    hf_home = Path(os.getenv("HF_HOME", str(Path.home() / ".cache" / "huggingface")))
    snapshots_dir = hf_home / "hub" / cache_dir_name / "snapshots"
    if snapshots_dir.exists():
        candidates = [p for p in snapshots_dir.iterdir() if p.is_dir() and (p / "modules.json").exists()]
        if candidates:
            return str(candidates[0])
    return None


class MultilingualEmbedder:
    """Wrapper around SentenceTransformer for normalized multilingual vector embeddings."""

    def __init__(self, model_name: str = DEFAULT_MODEL_NAME) -> None:
        self.model_name = model_name
        self._model: Optional[SentenceTransformer] = None
        self._load_error: Optional[str] = None

    def load(self) -> SentenceTransformer:
        """Lazy-load the SentenceTransformer model (prefers local cached snapshot to avoid network stalls)."""
        if self._model is None:
            try:
                local_snapshot = _resolve_cached_snapshot(self.model_name)
                if local_snapshot:
                    self._model = SentenceTransformer(local_snapshot, local_files_only=True)
                else:
                    self._model = SentenceTransformer(self.model_name)
                self._load_error = None
            except Exception as exc:
                self._load_error = str(exc)
                raise
        return self._model

    def encode(self, texts: list[str]) -> np.ndarray:
        """Encode a list of texts into L2-normalized NumPy float32 embeddings."""
        if not texts:
            return np.zeros((0, 384), dtype=np.float32)
        model = self.load()
        vectors = model.encode(
            texts,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return np.asarray(vectors, dtype=np.float32)

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    @property
    def load_error(self) -> Optional[str]:
        return self._load_error
