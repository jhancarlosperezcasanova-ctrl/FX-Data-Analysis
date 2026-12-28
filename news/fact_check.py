"""
Fact-checking and multi-source corroboration module for News Radar.
Computes confidence_score (0.0 .. 1.0) by comparing headlines across
independent sources within a 4-hour rolling window.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Set, Tuple

import requests

from fx_config import NEWSDATA_API_KEY

_STOPWORDS: Set[str] = {
    "the", "and", "for", "with", "amid", "that", "from", "this", "after", "over",
    "into", "los", "las", "del", "con", "por", "para", "ante", "tras", "que",
    "una", "uno", "sobre", "entre", "rate", "bank", "central", "market",
}


def _tokenize(text: str) -> Set[str]:
    """Extracts normalized content tokens for headline similarity comparison."""
    words = re.findall(r"[a-zA-ZÀ-ÿ0-9]{3,}", text.lower())
    return {w for w in words if w not in _STOPWORDS}


def jaccard_similarity(text_a: str, text_b: str) -> float:
    """Computes Jaccard similarity between two headlines."""
    ta = _tokenize(text_a)
    tb = _tokenize(text_b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _check_newsdata_corroboration(headline: str) -> int:
    """Optional cross-reference via NewsData.io API if NEWSDATA_API_KEY is configured."""
    if not NEWSDATA_API_KEY:
        return 0
    try:
        tokens = list(_tokenize(headline))[:4]
        if not tokens:
            return 0
        q = " ".join(tokens)
        resp = requests.get(
            "https://newsdata.io/api/1/news",
            params={"apikey": NEWSDATA_API_KEY, "q": q},
            timeout=6,
        )
        if resp.status_code == 200:
            results = resp.json().get("results", [])
            return min(len(results), 3)
    except Exception:
        return 0
    return 0


def evaluate_confidence(
    headline: str,
    source_name: str,
    is_official: bool,
    is_rumor: bool,
    recent_articles: List[Dict[str, Any]],
    similarity_threshold: float = 0.25,
) -> Tuple[float, int]:
    """
    Evaluates veracity / confidence_score (0.0 .. 1.0) and corroborating source count.
    Rules:
      - >= 2 independent sources covering the same story in 4h -> confidence >= 0.7
      - 1 source and official -> confidence 0.6
      - 1 source and non-official -> confidence 0.3
      - Penalty if tagged as rumor / unconfirmed
    """
    independent_sources: Set[str] = {source_name}
    for art in recent_articles:
        other_src = art.get("source_name", "")
        if other_src == source_name:
            continue
        sim = jaccard_similarity(headline, art.get("headline", ""))
        if sim >= similarity_threshold:
            independent_sources.add(other_src)

    corroborating_count = len(independent_sources)
    if corroborating_count == 1:
        external_hits = _check_newsdata_corroboration(headline)
        if external_hits > 0:
            corroborating_count += 1

    if corroborating_count >= 2:
        # Escala entre 0.70 y 0.95 según cantidad de fuentes y oficialidad
        confidence = min(0.70 + 0.08 * (corroborating_count - 2) + (0.05 if is_official else 0.0), 0.98)
    elif is_official:
        confidence = 0.60
    else:
        confidence = 0.30

    lower_h = headline.lower()
    if is_rumor or any(tag in lower_h for tag in ("rumor", "unconfirmed", "rumour", "sin confirmar")):
        confidence = max(0.10, confidence - 0.20)

    return round(float(confidence), 2), int(corroborating_count)
