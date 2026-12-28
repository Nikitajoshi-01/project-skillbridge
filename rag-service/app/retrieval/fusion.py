"""Rank fusion (RRF) and Maximal Marginal Relevance (MMR) utilities."""
from __future__ import annotations

from typing import Optional, Sequence

import numpy as np


def rrf_fuse(rankings: Sequence[Sequence[str]], weights: Optional[Sequence[float]] = None, k: int = 60) -> dict[str, float]:
    """Weighted Reciprocal Rank Fusion: score(d) = sum_i w_i / (k + rank_i(d)), ranks starting at 1."""
    weights = list(weights) if weights is not None else [1.0] * len(rankings)
    scores: dict[str, float] = {}
    for ranking, w in zip(rankings, weights):
        for rank, doc_id in enumerate(ranking, start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + w / (k + rank)
    return scores


def _unit(m: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(m, axis=-1, keepdims=True)
    norms[norms == 0] = 1.0
    return m / norms


def mmr_select(query_vec: np.ndarray, doc_vecs: np.ndarray, k: int, lambda_mult: float = 0.6,
               prior: Optional[np.ndarray] = None) -> list[int]:
    """Maximal Marginal Relevance.

    Greedily picks docs maximising  lambda * relevance - (1 - lambda) * max_sim_to_selected.
    `prior` (optional, same length as docs) is blended into relevance so that fusion rank still matters.
    Returns indices into doc_vecs in selection order.
    """
    n = len(doc_vecs)
    if n == 0 or k <= 0:
        return []
    q = _unit(np.asarray(query_vec, dtype=np.float64).reshape(1, -1))[0]
    d = _unit(np.asarray(doc_vecs, dtype=np.float64))
    rel = d @ q
    if prior is not None:
        p = np.asarray(prior, dtype=np.float64)
        if p.max() > p.min():
            p = (p - p.min()) / (p.max() - p.min())
        rel = 0.7 * rel + 0.3 * p
    selected: list[int] = []
    remaining = list(range(n))
    while remaining and len(selected) < min(k, n):
        if not selected:
            best = max(remaining, key=lambda i: rel[i])
        else:
            sel = d[selected]
            best = max(remaining, key=lambda i: lambda_mult * rel[i] - (1 - lambda_mult) * float(np.max(sel @ d[i])))
        selected.append(best)
        remaining.remove(best)
    return selected
