"""Multilingual sentence embedding generator using paraphrase-multilingual-MiniLM-L12-v2."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

import numpy as np
import requests

try:
    from sentence_transformers import SentenceTransformer
except ImportError:  # Lightweight serverless environments (e.g., Vercel)
    SentenceTransformer = None  # type: ignore[assignment,misc]

DEFAULT_MODEL_NAME = os.getenv("EMBEDDING_MODEL_NAME", "paraphrase-multilingual-MiniLM-L12-v2")
HF_INFERENCE_URL = (
    "https://router.huggingface.co/hf-inference/models/sentence-transformers/"
    "paraphrase-multilingual-MiniLM-L12-v2/pipeline/feature-extraction"
)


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
    """Wrapper around SentenceTransformer with Hugging Face API and serverless TF-IDF fallback."""

    def __init__(self, model_name: str = DEFAULT_MODEL_NAME) -> None:
        self.model_name = model_name
        self._model: Any = None
        self._load_error: Optional[str] = None
        self.backend_mode: str = (
            "local-sentence-transformers"
            if SentenceTransformer is not None
            else ("hf-inference-api" if os.getenv("HF_API_TOKEN", "").strip() else "tfidf-lexical-fallback")
        )

    def load(self) -> Any:
        """Lazy-load the local SentenceTransformer model when installed."""
        if SentenceTransformer is None:
            return None
        if self._model is None:
            try:
                local_snapshot = _resolve_cached_snapshot(self.model_name)
                if local_snapshot:
                    self._model = SentenceTransformer(local_snapshot, local_files_only=True)
                else:
                    self._model = SentenceTransformer(self.model_name)
                self._load_error = None
                self.backend_mode = "local-sentence-transformers"
            except Exception as exc:
                self._load_error = str(exc)
                raise
        return self._model

    def _encode_via_hf_api(self, texts: list[str]) -> Optional[np.ndarray]:
        """Request dense embeddings from Hugging Face Inference API when HF_API_TOKEN is set."""
        token = os.getenv("HF_API_TOKEN", "").strip()
        if not token:
            return None
        try:
            resp = requests.post(
                HF_INFERENCE_URL,
                headers={"Authorization": f"Bearer {token}"},
                json={"inputs": texts, "options": {"wait_for_model": True}},
                timeout=15,
            )
            resp.raise_for_status()
            arr = np.asarray(resp.json(), dtype=np.float32)
            if arr.ndim == 1:
                arr = arr.reshape(1, -1)
            norms = np.linalg.norm(arr, axis=1, keepdims=True)
            norms = np.where(norms == 0, 1.0, norms)
            self.backend_mode = "hf-inference-api"
            return arr / norms
        except Exception as exc:
            self._load_error = str(exc)
            return None

    def encode(self, texts: list[str]) -> np.ndarray:
        """Encode texts into L2-normalized NumPy float32 embeddings, or empty array in lexical fallback."""
        if not texts:
            return np.zeros((0, 384), dtype=np.float32)

        if SentenceTransformer is not None:
            model = self.load()
            vectors = model.encode(
                texts,
                convert_to_numpy=True,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
            return np.asarray(vectors, dtype=np.float32)

        remote_vectors = self._encode_via_hf_api(texts)
        if remote_vectors is not None and remote_vectors.shape[0] == len(texts):
            return remote_vectors

        self.backend_mode = "tfidf-lexical-fallback"
        return np.zeros((0, 384), dtype=np.float32)

    @property
    def is_loaded(self) -> bool:
        return self._model is not None or self.backend_mode == "hf-inference-api"

    @property
    def load_error(self) -> Optional[str]:
        return self._load_error
