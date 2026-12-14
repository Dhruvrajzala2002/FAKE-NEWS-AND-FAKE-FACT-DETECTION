"""End-to-end FactMatch India verification pipeline."""

from __future__ import annotations

import time
from typing import Any, Optional

from ml.claim_classifier import ClaimClassifier
from ml.embeddings import MultilingualEmbedder
from ml.language_detection import detect_language
from ml.preprocessing import clean_text, extract_text_from_image, extract_text_from_url
from ml.similarity import DEFAULT_THRESHOLD, HybridFactCheckRetriever

NO_MATCH_MESSAGE = "No published fact-check found. This does not mean the claim is true or false."


class FactMatchPipeline:
    """
    Orchestrates the FactMatch India ML pipeline:
    User Input -> Text Extraction -> Language Detection -> Text Cleaning ->
    Claim / Not-a-Claim Classification -> TF-IDF + Multilingual Embeddings ->
    NumPy Cosine Similarity -> Hybrid Ranking -> Fact-check Result.
    """

    def __init__(self, similarity_threshold: float = DEFAULT_THRESHOLD) -> None:
        self.embedder = MultilingualEmbedder()
        self.classifier = ClaimClassifier()
        self.retriever = HybridFactCheckRetriever(
            embedder=self.embedder,
            similarity_threshold=similarity_threshold,
        )
        self.indexed_count = 0

    def index_fact_checks(self, fact_checks: list[dict[str, Any]]) -> int:
        """Build or refresh the in-memory vector + TF-IDF index from SQLite records."""
        self.indexed_count = self.retriever.build_index(fact_checks)
        return self.indexed_count

    def run(
        self,
        *,
        text: Optional[str] = None,
        url: Optional[str] = None,
        image_bytes: Optional[bytes] = None,
        image_filename: Optional[str] = None,
        selected_language: Optional[str] = None,
        top_k: int = 5,
    ) -> dict[str, Any]:
        """Run the full verification pipeline for text, URL, or image input."""
        start_time = time.perf_counter()

        # 1. Text Extraction
        input_type = "text"
        extraction_method = "direct_text"
        raw_text = (text or "").strip()

        if image_bytes is not None:
            input_type = "image"
            ocr_result = extract_text_from_image(image_bytes, image_filename or "upload.png")
            raw_text = ocr_result["extracted_text"]
            extraction_method = ocr_result["method"]
        elif url and url.strip():
            input_type = "url"
            url_result = extract_text_from_url(url.strip())
            raw_text = url_result["extracted_text"]
            extraction_method = "url_html_parser"

        if not raw_text:
            raise ValueError("Please provide news text, a valid article URL, or an image containing text.")

        # 2. Language Detection
        lang_info = detect_language(raw_text, user_selected=selected_language)

        # 3. Text Cleaning
        cleaned_query = clean_text(raw_text)
        if len(cleaned_query) < 5:
            raise ValueError("Input text is too short after cleaning to verify.")

        # 4. Supporting Claim / Not-a-Claim Classification
        # (Does NOT decide true/false; only distinguishes factual claim vs non-claim chatter.)
        claim_pred = self.classifier.predict(cleaned_query)

        # 5-8. TF-IDF + Multilingual Embeddings + NumPy Cosine Similarity + Hybrid Ranking
        retrieval = self.retriever.search(cleaned_query, top_k=top_k)

        elapsed_ms = round((time.perf_counter() - start_time) * 1000.0, 2)

        if retrieval["matched"] and retrieval["best_match"] is not None:
            match_status = "Matched"
            best = retrieval["best_match"]
            message = "Matching published fact-check record found."
            similarity_score = best["matching_score"]
        elif not claim_pred.is_claim:
            match_status = "Not a Claim"
            best = None
            top_cand = retrieval.get("top_candidate")
            similarity_score = top_cand["matching_score"] if top_cand else 0.0
            message = (
                "Input appears to be conversational text, a greeting, or a general opinion rather than a checkable factual claim. "
                + NO_MATCH_MESSAGE
            )
        else:
            match_status = "No Match"
            best = None
            top_cand = retrieval.get("top_candidate")
            similarity_score = top_cand["matching_score"] if top_cand else 0.0
            message = NO_MATCH_MESSAGE

        return {
            "input_type": input_type,
            "extraction_method": extraction_method,
            "submitted_claim": raw_text,
            "cleaned_claim": cleaned_query,
            "language": lang_info["language"],
            "detected_language": lang_info["detected_language"],
            "language_source": lang_info["source"],
            "is_claim": claim_pred.is_claim,
            "claim_label": claim_pred.label,
            "claim_confidence": claim_pred.confidence,
            "match_status": match_status,
            "message": message,
            "similarity_score": similarity_score,
            "similarity_label": "Matching Score (Semantic + Lexical Similarity, not truth probability)",
            "threshold": retrieval["threshold"],
            "matched_fact_check": best,
            "candidates": retrieval["candidates"],
            "processing_time_ms": elapsed_ms,
        }
