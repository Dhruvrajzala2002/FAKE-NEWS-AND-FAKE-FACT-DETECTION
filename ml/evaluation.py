"""Retrieval and classification evaluation metrics for FactMatch India."""

from __future__ import annotations

from typing import Any, Callable


def recall_at_k(ranked_ids_per_query: list[list[Any]], expected_ids: list[Any], k: int) -> float:
    """Compute Recall@K across positive queries."""
    if not expected_ids:
        return 0.0
    hits = 0
    for ranked, expected in zip(ranked_ids_per_query, expected_ids):
        if expected in ranked[:k]:
            hits += 1
    return round(hits / len(expected_ids), 4)


def mean_reciprocal_rank(ranked_ids_per_query: list[list[Any]], expected_ids: list[Any]) -> float:
    """Compute Mean Reciprocal Rank (MRR) across positive queries."""
    if not expected_ids:
        return 0.0
    total_rr = 0.0
    for ranked, expected in zip(ranked_ids_per_query, expected_ids):
        if expected in ranked:
            rank = ranked.index(expected) + 1
            total_rr += 1.0 / rank
    return round(total_rr / len(expected_ids), 4)


def false_match_rate(negative_match_flags: list[bool]) -> float:
    """Compute false-match rate on unrelated / unindexed negative queries."""
    if not negative_match_flags:
        return 0.0
    false_positives = sum(1 for matched in negative_match_flags if matched)
    return round(false_positives / len(negative_match_flags), 4)


def evaluate_retrieval(
    search_fn: Callable[[str], dict[str, Any]],
    positive_queries: list[tuple[str, Any]],
    negative_queries: list[str],
) -> dict[str, float]:
    """
    Evaluate retrieval using Recall@1, Recall@5, MRR, and false-match rate.
    positive_queries: list of (query_text, expected_fact_check_id)
    negative_queries: list of unrelated query_text strings expected to return no match
    """
    ranked_ids: list[list[Any]] = []
    expected_ids: list[Any] = []

    for query_text, expected_id in positive_queries:
        res = search_fn(query_text)
        candidates = res.get("candidates", [])
        ranked_ids.append([c.get("fact_check_id") for c in candidates])
        expected_ids.append(expected_id)

    neg_flags: list[bool] = []
    for query_text in negative_queries:
        res = search_fn(query_text)
        neg_flags.append(bool(res.get("matched", False)))

    return {
        "recall_at_1": recall_at_k(ranked_ids, expected_ids, k=1),
        "recall_at_5": recall_at_k(ranked_ids, expected_ids, k=5),
        "mrr": mean_reciprocal_rank(ranked_ids, expected_ids),
        "false_match_rate": false_match_rate(neg_flags),
    }
