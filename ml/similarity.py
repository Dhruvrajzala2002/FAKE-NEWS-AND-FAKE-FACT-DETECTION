"""TF-IDF + Multilingual Embedding brute-force NumPy cosine similarity and hybrid ranking."""

from __future__ import annotations

import os
from typing import Any, Optional

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from ml.embeddings import MultilingualEmbedder
from ml.preprocessing import clean_text

DEFAULT_THRESHOLD = float(os.getenv("SIMILARITY_THRESHOLD", "0.65"))


def cosine_similarity_matrix(corpus_vectors: np.ndarray, query_vector: np.ndarray) -> np.ndarray:
    """
    Compute brute-force cosine similarity between a matrix of corpus vectors (N x D)
    and a single query vector (D,) using pure NumPy.
    """
    if corpus_vectors.size == 0 or query_vector.size == 0:
        return np.zeros((0,), dtype=np.float32)

    corpus_norms = np.linalg.norm(corpus_vectors, axis=1, keepdims=True)
    corpus_norms = np.where(corpus_norms == 0, 1.0, corpus_norms)
    normed_corpus = corpus_vectors / corpus_norms

    query_norm = float(np.linalg.norm(query_vector))
    if query_norm == 0.0:
        return np.zeros((corpus_vectors.shape[0],), dtype=np.float32)
    normed_query = query_vector / query_norm

    scores = np.dot(normed_corpus, normed_query)
    return np.clip(scores, 0.0, 1.0)


class HybridFactCheckRetriever:
    """Brute-force hybrid retriever combining TF-IDF lexical similarity and MiniLM semantic embeddings."""

    def __init__(
        self,
        embedder: Optional[MultilingualEmbedder] = None,
        similarity_threshold: float = DEFAULT_THRESHOLD,
        semantic_weight: float = 0.78,
        tfidf_weight: float = 0.22,
    ) -> None:
        self.embedder = embedder or MultilingualEmbedder()
        self.similarity_threshold = similarity_threshold
        self.semantic_weight = semantic_weight
        self.tfidf_weight = tfidf_weight

        self.records: list[dict[str, Any]] = []
        self.cleaned_claims: list[str] = []
        self.dense_embeddings: np.ndarray = np.zeros((0, 384), dtype=np.float32)
        self.dense_available: bool = False
        self.tfidf_vectorizer: Optional[TfidfVectorizer] = None
        self.tfidf_matrix: np.ndarray = np.zeros((0, 0), dtype=np.float32)

    def build_index(self, fact_checks: list[dict[str, Any]]) -> int:
        """Index all fact-check claims into TF-IDF vectors and multilingual sentence embeddings."""
        self.records = list(fact_checks)
        self.cleaned_claims = [clean_text(rec["claim_text"]) for rec in self.records]

        if not self.cleaned_claims:
            self.dense_embeddings = np.zeros((0, 384), dtype=np.float32)
            self.dense_available = False
            self.tfidf_matrix = np.zeros((0, 0), dtype=np.float32)
            return 0

        # TF-IDF feature extraction (character n-grams support multilingual scripts)
        self.tfidf_vectorizer = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=(3, 5),
            sublinear_tf=True,
        )
        sparse_tfidf = self.tfidf_vectorizer.fit_transform(self.cleaned_claims)
        self.tfidf_matrix = normalize(sparse_tfidf, norm="l2").toarray().astype(np.float32)

        # Multilingual SentenceTransformer embeddings (if available locally or via HF API)
        self.dense_embeddings = self.embedder.encode(self.cleaned_claims)
        self.dense_available = (
            self.dense_embeddings.ndim == 2
            and self.dense_embeddings.shape[0] == len(self.records)
            and self.dense_embeddings.size > 0
        )
        return len(self.records)

    def search(
        self,
        query_text: str,
        top_k: int = 5,
        threshold: Optional[float] = None,
    ) -> dict[str, Any]:
        """
        Rank indexed fact-checks against query_text using NumPy cosine similarity and hybrid ranking.
        """
        active_threshold = threshold if threshold is not None else self.similarity_threshold
        cleaned_query = clean_text(query_text)

        if not self.records or not cleaned_query:
            return {
                "matched": False,
                "best_match": None,
                "candidates": [],
                "threshold": active_threshold,
            }

        # 1. TF-IDF query vector & NumPy cosine similarity
        assert self.tfidf_vectorizer is not None
        q_sparse = self.tfidf_vectorizer.transform([cleaned_query])
        q_tfidf = normalize(q_sparse, norm="l2").toarray().astype(np.float32)[0]
        lexical_scores = cosine_similarity_matrix(self.tfidf_matrix, q_tfidf)

        # 2. Multilingual dense embedding & NumPy cosine similarity
        use_dense = False
        semantic_scores = np.zeros_like(lexical_scores)
        if self.dense_available:
            q_dense_batch = self.embedder.encode([cleaned_query])
            if q_dense_batch.ndim == 2 and q_dense_batch.shape[0] == 1 and q_dense_batch.size > 0:
                semantic_scores = cosine_similarity_matrix(self.dense_embeddings, q_dense_batch[0])
                use_dense = True

        # 3. Hybrid ranking score (or pure TF-IDF cosine fallback in slim serverless mode)
        if use_dense:
            hybrid_scores = self.semantic_weight * semantic_scores + self.tfidf_weight * lexical_scores
        else:
            hybrid_scores = lexical_scores
            if threshold is None:
                active_threshold = min(active_threshold, 0.36)
        hybrid_scores = np.clip(hybrid_scores, 0.0, 1.0)

        ranked_indices = np.argsort(-hybrid_scores)[: max(1, top_k)]
        candidates: list[dict[str, Any]] = []
        for idx in ranked_indices:
            rec = self.records[int(idx)]
            score = float(hybrid_scores[int(idx)])
            candidates.append(
                {
                    "fact_check_id": rec.get("id"),
                    "claim_text": rec["claim_text"],
                    "publisher_name": rec["publisher_name"],
                    "original_verdict": rec["original_verdict"],
                    "review_date": rec.get("review_date") or "",
                    "source_url": rec.get("source_url") or "",
                    "language": rec["language"],
                    "explanation": rec.get("explanation") or "",
                    "is_demo": bool(rec.get("is_demo", 1)),
                    "matching_score": round(score, 4),
                    "matching_percentage": round(score * 100.0, 1),
                    "semantic_similarity": round(float(semantic_scores[int(idx)]), 4),
                    "lexical_similarity": round(float(lexical_scores[int(idx)]), 4),
                }
            )

        best = candidates[0] if candidates else None
        matched = bool(best and best["matching_score"] >= active_threshold)

        return {
            "matched": matched,
            "best_match": best if matched else None,
            "top_candidate": best,
            "candidates": candidates,
            "threshold": active_threshold,
        }
