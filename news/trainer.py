"""
Prediction tracker and online adaptive trainer for FX Data Analysis.
Records FX + News Radar directional predictions, evaluates them against
realized FX returns, and updates model weights online.
"""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import pandas as pd

from fx_config import DATA_DIR, DB_PATH, SCORING_WEIGHTS

LEARNED_WEIGHTS_PATH: str = os.path.join(DATA_DIR, "learned_weights.json")


class AdaptiveTrainer:
    """Tracks directional FX + News predictions and adapts signal weights online."""

    def __init__(self, db_path: str = DB_PATH, weights_path: str = LEARNED_WEIGHTS_PATH):
        self.db_path = db_path
        self.weights_path = weights_path
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        os.makedirs(os.path.dirname(self.weights_path), exist_ok=True)
        self._init_table()

    def _init_table(self) -> None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            with conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS predictions (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        currency_code TEXT NOT NULL,
                        predicted_at TEXT NOT NULL,
                        horizon_hours INTEGER DEFAULT 24,
                        base_price_usd REAL NOT NULL,
                        quant_score REAL NOT NULL,
                        news_score REAL NOT NULL,
                        combined_score REAL NOT NULL,
                        predicted_direction TEXT NOT NULL,
                        evaluated INTEGER DEFAULT 0,
                        evaluated_at TEXT,
                        actual_price_usd REAL,
                        actual_return_pct REAL,
                        hit INTEGER
                    )
                    """
                )

    def load_weights(self) -> Dict[str, float]:
        """Loads persisted adaptive weights or returns defaults."""
        defaults = {
            "w_quant": 0.65,
            "w_news": 0.35,
            **SCORING_WEIGHTS,
        }
        if os.path.exists(self.weights_path):
            try:
                with open(self.weights_path, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                defaults.update({k: float(v) for k, v in saved.items() if k in defaults})
            except Exception:
                pass
        return defaults

    def save_weights(self, weights: Dict[str, float]) -> None:
        """Persists updated adaptive weights to disk."""
        with open(self.weights_path, "w", encoding="utf-8") as f:
            json.dump(weights, f, indent=2)

    def record_prediction(
        self,
        currency_code: str,
        base_price_usd: float,
        quant_score: float,
        news_score: float,
        combined_score: float,
        horizon_hours: int = 24,
        predicted_at: Optional[datetime] = None,
    ) -> int:
        """Logs a new directional prediction for future evaluation."""
        direction = "UP" if combined_score >= 0.15 else ("DOWN" if combined_score <= -0.15 else "NEUTRAL")
        ts = (predicted_at or datetime.now(timezone.utc)).isoformat()
        with closing(sqlite3.connect(self.db_path)) as conn:
            with conn:
                cur = conn.execute(
                    """
                    INSERT INTO predictions (
                        currency_code, predicted_at, horizon_hours, base_price_usd,
                        quant_score, news_score, combined_score, predicted_direction
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        currency_code,
                        ts,
                        int(horizon_hours),
                        float(base_price_usd),
                        float(quant_score),
                        float(news_score),
                        float(combined_score),
                        direction,
                    ),
                )
                return int(cur.lastrowid)

    def evaluate_and_train(
        self,
        latest_prices: Dict[str, float],
        learning_rate: float = 0.05,
        force_all: bool = False,
    ) -> Dict[str, Any]:
        """
        Evaluates matured predictions against `latest_prices` and updates
        `w_quant` vs `w_news` online based on which signal predicted correctly.
        """
        now = datetime.now(timezone.utc)
        weights = self.load_weights()
        evaluated_now = 0
        hits_now = 0

        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT * FROM predictions WHERE evaluated = 0").fetchall()

            with conn:
                for row in rows:
                    curr = row["currency_code"]
                    if curr not in latest_prices or row["base_price_usd"] <= 0:
                        continue
                    pred_dt = datetime.fromisoformat(row["predicted_at"])
                    if pred_dt.tzinfo is None:
                        pred_dt = pred_dt.replace(tzinfo=timezone.utc)
                    if not force_all and (now - pred_dt) < timedelta(hours=int(row["horizon_hours"])):
                        continue

                    actual_price = float(latest_prices[curr])
                    ret_pct = (actual_price / float(row["base_price_usd"]) - 1.0) * 100.0
                    actual_dir = "UP" if ret_pct > 0.05 else ("DOWN" if ret_pct < -0.05 else "NEUTRAL")
                    pred_dir = row["predicted_direction"]
                    hit = 1 if (pred_dir == actual_dir and pred_dir != "NEUTRAL") else 0

                    # Ajuste online de pesos entre motor cuantitativo (fx-pulse) y News Radar
                    if actual_dir != "NEUTRAL":
                        quant_correct = (row["quant_score"] > 0 and actual_dir == "UP") or (
                            row["quant_score"] < 0 and actual_dir == "DOWN"
                        )
                        news_correct = (row["news_score"] > 0 and actual_dir == "UP") or (
                            row["news_score"] < 0 and actual_dir == "DOWN"
                        )
                        if quant_correct and not news_correct:
                            weights["w_quant"] = min(0.85, weights["w_quant"] + learning_rate)
                            weights["w_news"] = round(1.0 - weights["w_quant"], 4)
                        elif news_correct and not quant_correct:
                            weights["w_news"] = min(0.85, weights["w_news"] + learning_rate)
                            weights["w_quant"] = round(1.0 - weights["w_news"], 4)

                    conn.execute(
                        """
                        UPDATE predictions
                        SET evaluated = 1, evaluated_at = ?, actual_price_usd = ?,
                            actual_return_pct = ?, hit = ?
                        WHERE id = ?
                        """,
                        (now.isoformat(), actual_price, round(ret_pct, 4), hit, row["id"]),
                    )
                    evaluated_now += 1
                    hits_now += hit

        weights["w_quant"] = round(weights["w_quant"], 4)
        weights["w_news"] = round(weights["w_news"], 4)
        self.save_weights(weights)

        stats = self.get_performance_stats()
        stats["evaluated_this_cycle"] = evaluated_now
        stats["hits_this_cycle"] = hits_now
        stats["weights"] = weights
        return stats

    def get_performance_stats(self) -> Dict[str, Any]:
        """Returns cumulative prediction accuracy and evaluation counts."""
        with closing(sqlite3.connect(self.db_path)) as conn:
            total = conn.execute("SELECT COUNT(*) FROM predictions").fetchone()[0]
            eval_cnt = conn.execute("SELECT COUNT(*) FROM predictions WHERE evaluated = 1").fetchone()[0]
            hits = conn.execute("SELECT COALESCE(SUM(hit), 0) FROM predictions WHERE evaluated = 1").fetchone()[0]
        hit_rate = round((hits / eval_cnt) * 100.0, 1) if eval_cnt > 0 else 0.0
        return {
            "total_predictions": int(total),
            "evaluated_predictions": int(eval_cnt),
            "hits": int(hits),
            "hit_rate_pct": hit_rate,
            "weights": self.load_weights(),
        }

    def get_predictions_df(self, limit: int = 100) -> pd.DataFrame:
        """Returns recent prediction records as a DataFrame."""
        with closing(sqlite3.connect(self.db_path)) as conn:
            return pd.read_sql_query(
                "SELECT * FROM predictions ORDER BY predicted_at DESC LIMIT ?",
                conn,
                params=(limit,),
            )
