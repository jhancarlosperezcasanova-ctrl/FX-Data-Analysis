"""
NLP scoring pipeline for News Radar:
  1. Financial Sentiment (-1.0 .. +1.0) via multilingual BERT + VADER (< 20 words)
  2. Macro Impact Classification (0, 1, 2, 3) + Topic tagging
  3. Risk / Opportunity Score (-10 .. +10) using configured weights w1..w5
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Tuple

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

from fx_config import ENABLE_HEAVY_NLP, MACRO_TOPIC_KEYWORDS, SCORING_WEIGHTS

logger = logging.getLogger("NewsScorer")

# Palabras clave multilingües de respaldo para cuando no está cargado el modelo pesado
_POS_WORDS = {
    "growth", "rebound", "surge", "strong", "resilient", "surplus", "expand", "expands",
    "cooling", "eases", "easing", "stability", "record", "strengthened", "strengthens",
    "avanza", "fortalece", "récord", "crecimiento", "superávit", "estabilidad",
}
_NEG_WORDS = {
    "crisis", "war", "guerra", "default", "inflation", "inflación", "surge", "spike",
    "deficit", "déficit", "recession", "recesión", "sanctions", "sanciones", "weakness",
    "depreciation", "volatility", "volatilidad", "risk", "riesgo", "damage", "warns",
    "pressure", "caída", "incertidumbre", "uncertain", "tariff", "arancel",
}
_RISK_KEYWORDS = {
    "war", "guerra", "default", "sanctions", "sanciones", "recession", "recesión",
    "crisis", "spike", "surged", "depreciation", "deficit", "déficit", "damage",
    "volatility", "volatilidad", "pressure", "warns", "uncertain", "incertidumbre",
}


class NewsScorer:
    """Computes sentiment, macro impact, topic, and risk/opportunity score."""

    def __init__(self, use_transformers: bool = ENABLE_HEAVY_NLP):
        self.vader = SentimentIntensityAnalyzer()
        self.use_transformers = use_transformers
        self._hf_pipeline = None
        self._hf_attempted = False

    def _get_hf_pipeline(self):
        """Lazy-loads nlptown multilingual sentiment pipeline with graceful fallback."""
        if not self.use_transformers or self._hf_attempted:
            return self._hf_pipeline
        self._hf_attempted = True
        try:
            from transformers import pipeline  # importación perezosa

            self._hf_pipeline = pipeline(
                "sentiment-analysis",
                model="nlptown/bert-base-multilingual-uncased-sentiment",
                truncation=True,
            )
            logger.info("Modelo nlptown/bert-base-multilingual-uncased-sentiment cargado.")
        except Exception as exc:
            logger.warning("Fallback a VADER/léxico financiero (transformers no disponible: %s)", exc)
            self._hf_pipeline = None
        return self._hf_pipeline

    def compute_sentiment(self, headline: str, summary: str = "") -> float:
        """
        Returns normalized sentiment in [-1.0, +1.0].
        Combines multilingual BERT with VADER for short headlines (< 20 words).
        """
        text = f"{headline}. {summary}".strip()
        vader_score = float(self.vader.polarity_scores(text)["compound"])

        hf = self._get_hf_pipeline()
        bert_score = None
        if hf is not None:
            try:
                res = hf(text[:512])[0]
                # nlptown devuelve '1 star' .. '5 stars' -> normalizar a [-1, +1]
                stars = int(res["label"].split()[0])
                bert_score = (stars - 3.0) / 2.0
            except Exception:
                bert_score = None

        # Heurística léxica multilingüe para reforzar cuando BERT no está activo
        tokens = set(text.lower().split())
        pos_hits = len(tokens & _POS_WORDS)
        neg_hits = len(tokens & _NEG_WORDS)
        lex_score = (pos_hits - neg_hits) / max(pos_hits + neg_hits, 1) if (pos_hits + neg_hits) else 0.0

        word_count = len(headline.split())
        if bert_score is not None:
            if word_count < 20:
                combined = 0.5 * bert_score + 0.5 * vader_score
            else:
                combined = bert_score
        else:
            combined = 0.6 * vader_score + 0.4 * lex_score

        return round(max(min(float(combined), 1.0), -1.0), 3)

    def classify_macro_impact(self, headline: str, summary: str = "") -> Tuple[int, str]:
        """
        Classifies macro impact level (0, 1, 2, 3) and primary topic.
        """
        text = f"{headline} {summary}".lower()
        best_topic = "Otros"
        best_impact = 0
        best_hits = 0

        for topic, cfg in MACRO_TOPIC_KEYWORDS.items():
            hits = sum(1 for kw in cfg["keywords"] if kw in text)
            if hits > best_hits or (hits == best_hits and hits > 0 and cfg["impact"] > best_impact):
                best_hits = hits
                best_topic = topic
                best_impact = int(cfg["impact"])

        if best_hits == 0 and len(text.split()) >= 5:
            best_impact = 1
            best_topic = "Sector Privado"

        return best_impact, best_topic

    def compute_risk_opportunity_score(
        self,
        headline: str,
        summary: str,
        sentiment: float,
        macro_impact: int,
        confidence_score: float,
        mentions_6h: int,
        is_official: bool,
    ) -> float:
        """
        Computes Risk / Opportunity score in [-10.0, +10.0] using the specified formula:
          Score = w1 * Sentimiento
                + w2 * Impacto_Macro * dir_sign * Sentimiento * w3 * Confidence
                + w4 * Frecuencia_menciones_normalizada (6h)
                + w5 * Peso_oficialidad
        Scaled cleanly to [-10, +10].
        """
        w1 = SCORING_WEIGHTS["w1_sentiment"]
        w2 = SCORING_WEIGHTS["w2_macro_impact"]
        w3 = SCORING_WEIGHTS["w3_confidence"]
        w4 = SCORING_WEIGHTS["w4_mention_freq"]
        w5 = SCORING_WEIGHTS["w5_official_bonus"]

        text_lower = f"{headline} {summary}".lower()
        has_risk_kw = any(kw in text_lower for kw in _RISK_KEYWORDS)
        direction_sign = -1.0 if (sentiment < 0 or has_risk_kw) else 1.0

        # Normalizar impacto (0..3 -> 0..1) y frecuencia de menciones en 6h (0..10 -> 0..1)
        impact_norm = macro_impact / 3.0
        freq_norm = min(mentions_6h / 10.0, 1.0)
        official_bonus = 1.0 if is_official else 0.0

        # Componente direccional principal + moduladores de confianza, frecuencia y oficialidad
        core_signal = (
            w1 * sentiment
            + w2 * impact_norm * direction_sign * max(abs(sentiment), 0.25) * (1.0 + w3 * confidence_score)
        )
        attention_boost = (w4 * freq_norm + w5 * official_bonus) * direction_sign

        raw_score = (core_signal + attention_boost) * 10.0
        return round(max(min(float(raw_score), 10.0), -10.0), 2)

    def score_article(
        self,
        headline: str,
        summary: str,
        confidence_score: float,
        corroborating_sources: int,
        mentions_6h: int,
        is_official: bool,
    ) -> Dict[str, Any]:
        """Runs the full scoring pipeline for a single article."""
        sentiment = self.compute_sentiment(headline, summary)
        macro_impact, topic = self.classify_macro_impact(headline, summary)
        ro_score = self.compute_risk_opportunity_score(
            headline=headline,
            summary=summary,
            sentiment=sentiment,
            macro_impact=macro_impact,
            confidence_score=confidence_score,
            mentions_6h=mentions_6h,
            is_official=is_official,
        )
        return {
            "sentiment": sentiment,
            "macro_impact": macro_impact,
            "topic": topic,
            "confidence_score": confidence_score,
            "corroborating_sources": corroborating_count_val(corroborating_sources),
            "risk_opportunity_score": ro_score,
        }


def corroborating_count_val(val: int) -> int:
    """Ensures corroborating_sources is at least 1."""
    return max(int(val), 1)
