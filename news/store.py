"""
SQLite DAO for News Radar articles, risk/opportunity scores,
and combined signal export for fx-pulse-cloud-agent.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import pandas as pd

from fx_config import COMBINED_SIGNALS_PATH, DB_PATH, MONITORED_CURRENCIES
from news.trainer import AdaptiveTrainer


def compute_article_id(headline: str, raw_url: str) -> str:
    """Generates deterministic SHA-256 hash for headline + url deduplication."""
    payload = f"{headline.strip().lower()}|{raw_url.strip()}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


class NewsStore:
    """SQLite persistence layer for articles and their computed scores."""

    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_tables()

    def _init_tables(self) -> None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            with conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS articles (
                        id TEXT PRIMARY KEY,
                        currency_code TEXT NOT NULL,
                        source_name TEXT NOT NULL,
                        source_url TEXT NOT NULL,
                        headline TEXT NOT NULL,
                        summary TEXT,
                        published_at TEXT NOT NULL,
                        fetched_at TEXT NOT NULL,
                        lang TEXT DEFAULT 'en',
                        is_official INTEGER DEFAULT 0,
                        is_rumor INTEGER DEFAULT 0,
                        raw_url TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS scores (
                        article_id TEXT PRIMARY KEY,
                        sentiment REAL NOT NULL,
                        macro_impact INTEGER NOT NULL,
                        topic TEXT NOT NULL,
                        confidence_score REAL NOT NULL,
                        corroborating_sources INTEGER DEFAULT 1,
                        risk_opportunity_score REAL NOT NULL,
                        scored_at TEXT NOT NULL,
                        FOREIGN KEY (article_id) REFERENCES articles(id) ON DELETE CASCADE
                    )
                    """
                )
                conn.execute("CREATE INDEX IF NOT EXISTS idx_articles_curr_pub ON articles(currency_code, published_at)")

    def article_exists(self, article_id: str) -> bool:
        """Checks whether an article hash already exists in SQLite."""
        with closing(sqlite3.connect(self.db_path)) as conn:
            row = conn.execute("SELECT 1 FROM articles WHERE id = ?", (article_id,)).fetchone()
            return row is not None

    def upsert_article_with_score(self, article: Dict[str, Any], score: Dict[str, Any]) -> str:
        """Inserts or updates an article and its corresponding scoring record."""
        article_id = article.get("id") or compute_article_id(article["headline"], article["raw_url"])
        with closing(sqlite3.connect(self.db_path)) as conn:
            with conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO articles (
                        id, currency_code, source_name, source_url, headline, summary,
                        published_at, fetched_at, lang, is_official, is_rumor, raw_url
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        article_id,
                        article["currency_code"],
                        article["source_name"],
                        article["source_url"],
                        article["headline"],
                        article.get("summary", ""),
                        article["published_at"],
                        article.get("fetched_at", datetime.now(timezone.utc).isoformat()),
                        article.get("lang", "en"),
                        1 if article.get("is_official") else 0,
                        1 if article.get("is_rumor") else 0,
                        article["raw_url"],
                    ),
                )
                conn.execute(
                    """
                    INSERT OR REPLACE INTO scores (
                        article_id, sentiment, macro_impact, topic, confidence_score,
                        corroborating_sources, risk_opportunity_score, scored_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        article_id,
                        float(score["sentiment"]),
                        int(score["macro_impact"]),
                        str(score["topic"]),
                        float(score["confidence_score"]),
                        int(score.get("corroborating_sources", 1)),
                        float(score["risk_opportunity_score"]),
                        score.get("scored_at", datetime.now(timezone.utc).isoformat()),
                    ),
                )
        return article_id

    def get_recent_articles_for_currency(self, currency_code: str, hours: int = 4) -> List[Dict[str, Any]]:
        """Fetches recent articles for cross-referencing in fact-checking."""
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT id, source_name, headline, summary, published_at, is_official
                FROM articles
                WHERE currency_code = ? AND published_at >= ?
                """,
                (currency_code, cutoff),
            ).fetchall()
        return [dict(r) for r in rows]

    def count_mentions_last_hours(self, currency_code: str, hours: int = 6) -> int:
        """Counts how many articles mention a currency in the last `hours`."""
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        with closing(sqlite3.connect(self.db_path)) as conn:
            row = conn.execute(
                "SELECT COUNT(*) FROM articles WHERE currency_code = ? AND published_at >= ?",
                (currency_code, cutoff),
            ).fetchone()
        return int(row[0]) if row else 0

    def get_articles_df(
        self,
        currency_code: Optional[str] = None,
        hours: int = 48,
        official_only: bool = False,
        min_confidence: float = 0.0,
    ) -> pd.DataFrame:
        """Returns joined articles and scores filtered by currency, time, official flag, and confidence."""
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        query = """
            SELECT
                a.id, a.currency_code, a.source_name, a.source_url, a.headline,
                a.summary, a.published_at, a.fetched_at, a.lang,
                a.is_official, a.raw_url,
                s.sentiment, s.macro_impact, s.topic, s.confidence_score,
                s.corroborating_sources, s.risk_opportunity_score
            FROM articles a
            JOIN scores s ON a.id = s.article_id
            WHERE a.published_at >= ? AND s.confidence_score >= ?
        """
        params: List[Any] = [cutoff, min_confidence]
        if currency_code and currency_code != "ALL":
            query += " AND a.currency_code = ?"
            params.append(currency_code)
        if official_only:
            query += " AND a.is_official = 1"
        query += " ORDER BY a.published_at DESC"

        with closing(sqlite3.connect(self.db_path)) as conn:
            df = pd.read_sql_query(query, conn, params=params)
        if not df.empty:
            df["published_at"] = pd.to_datetime(df["published_at"], utc=True, errors="coerce")
            df["is_official"] = df["is_official"].astype(bool)
        return df

    def get_currency_scores(self, currency_code: str, official_only: bool = False, min_confidence: float = 0.0) -> Dict[str, Any]:
        """Computes 48h aggregate score and 6h immediate shock score for a currency."""
        df_48 = self.get_articles_df(currency_code, hours=48, official_only=official_only, min_confidence=min_confidence)
        df_6 = self.get_articles_df(currency_code, hours=6, official_only=official_only, min_confidence=min_confidence)

        def _weighted_score(df: pd.DataFrame) -> float:
            if df.empty:
                return 0.0
            weights = df["confidence_score"].clip(lower=0.1) * (1.0 + 0.3 * df["is_official"].astype(float))
            return float((df["risk_opportunity_score"] * weights).sum() / weights.sum())

        score_48h = round(_weighted_score(df_48), 2)
        score_6h = round(_weighted_score(df_6), 2)
        avg_conf = round(float(df_48["confidence_score"].mean()), 2) if not df_48.empty else 0.0
        active_sources = int(df_48["source_name"].nunique()) if not df_48.empty else 0
        top_headline = str(df_48.iloc[0]["headline"]) if not df_48.empty else "Sin noticias recientes en el rango."

        return {
            "currency_code": currency_code,
            "score_48h": score_48h,
            "score_6h": score_6h,
            "article_count": int(len(df_48)),
            "active_sources": active_sources,
            "avg_confidence": avg_conf,
            "top_headline": top_headline,
        }

    def export_combined_signals(
        self,
        metrics_df: pd.DataFrame,
        output_path: str = COMBINED_SIGNALS_PATH,
        record_for_training: bool = True,
    ) -> str:
        """
        Exports combined quantitative FX + News Radar signals to JSON
        for consumption by fx-pulse-cloud-agent, using learned adaptive weights.
        """
        signals: List[Dict[str, Any]] = []
        if metrics_df is None or metrics_df.empty:
            return output_path

        trainer = AdaptiveTrainer(db_path=self.db_path)
        weights = trainer.load_weights()
        w_quant = weights.get("w_quant", 0.65)
        w_news = weights.get("w_news", 0.35)
        latest_prices: Dict[str, float] = {}

        for _, row in metrics_df.iterrows():
            curr = str(row["currency"])
            if curr not in MONITORED_CURRENCIES:
                continue
            price = float(row.get("last_price_usd", 1.0))
            latest_prices[curr] = price
            news_summary = self.get_currency_scores(curr)
            # Combinar Sharpe cuantitativo con score de noticias (-10..+10 -> -1..+1)
            quant_norm = max(min(float(row.get("sharpe", 0.0)) / 2.0, 1.0), -1.0)
            news_norm = news_summary["score_48h"] / 10.0
            combined = round(w_quant * quant_norm + w_news * news_norm, 3)

            if record_for_training and abs(combined) >= 0.15:
                trainer.record_prediction(
                    currency_code=curr,
                    base_price_usd=price,
                    quant_score=quant_norm,
                    news_score=news_norm,
                    combined_score=combined,
                )

            signals.append({
                "origen": "USD",
                "destino": curr,
                "score_compuesto": combined,
                "signal_emoji": "🟢" if combined >= 0.35 else ("🔴" if combined <= -0.35 else "🟡"),
                "entry_price": price,
                "volatility_annual_pct": float(row.get("vol_ann_pct", 10.0)),
                "news_score_48h": news_summary["score_48h"],
                "news_score_6h": news_summary["score_6h"],
                "news_confidence": news_summary["avg_confidence"],
                "w_quant": w_quant,
                "w_news": w_news,
                "generated_at": datetime.now(timezone.utc).isoformat(),
            })

        # Evaluar predicciones maduras y ajustar pesos automáticamente
        if record_for_training and latest_prices:
            trainer.evaluate_and_train(latest_prices=latest_prices)

        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump({"signals": signals, "updated_at": datetime.now(timezone.utc).isoformat()}, f, indent=2)
        return output_path
