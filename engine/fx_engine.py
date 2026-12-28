"""
Multi-source FX data engine with automatic failover, exponential backoff,
SQLite caching, and 5-year synthetic demo mode fallback.
Compatible with fx-pulse and fx-pulse-cloud-agent signal schemas.
"""

from __future__ import annotations

import logging
import os
import sqlite3
import sys
import time
from contextlib import closing

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import requests

from fx_config import (
    ALPHA_VANTAGE_API_KEY,
    DB_PATH,
    EXCHANGERATE_HOST_API_KEY,
    FRED_API_KEY,
    MONITORED_CURRENCIES,
    SDR_WEIGHTS,
)

logger = logging.getLogger("FXEngine")


def _retry_with_backoff(fn, max_retries: int = 3, base_delay: float = 1.0):
    """Executes `fn` with exponential backoff up to `max_retries`."""
    for attempt in range(max_retries):
        try:
            return fn()
        except Exception as exc:
            if attempt == max_retries - 1:
                raise exc
            time.sleep(base_delay * (2 ** attempt))


def generate_synthetic_fx_dataset(years: int = 5, seed: int = 42) -> Tuple[pd.DataFrame, pd.Series, float]:
    """
    Generates a realistic 5-year synthetic daily FX dataset (USD per 1 unit of currency)
    for offline/demo mode when no internet or API keys are available.
    """
    rng = np.random.default_rng(seed)
    n_days = years * 252
    dates = pd.bdate_range(end=datetime.now(timezone.utc).date(), periods=n_days)

    # Precios iniciales aproximados (USD por 1 unidad de moneda)
    base_prices: Dict[str, float] = {
        "EUR": 1.09, "GBP": 1.27, "JPY": 0.0067, "CHF": 1.13, "AUD": 0.66,
        "CAD": 0.73, "NZD": 0.61, "SEK": 0.095, "NOK": 0.093, "DKK": 0.146,
        "SGD": 0.74, "HKD": 0.128, "MXN": 0.055, "BRL": 0.19, "CNY": 0.138,
        "INR": 0.012, "KRW": 0.00074, "ZAR": 0.054, "TRY": 0.030, "PLN": 0.25,
        "HUF": 0.0027, "CZK": 0.043, "ILS": 0.27, "THB": 0.028, "MYR": 0.21,
        "IDR": 0.000063, "PHP": 0.0175, "COP": 0.00025, "CLP": 0.00105,
        "PEN": 0.267, "ARS": 0.0011, "UAH": 0.025, "VND": 0.00004,
        "TWD": 0.031, "AED": 0.272, "SAR": 0.266, "QAR": 0.274, "KWD": 3.25,
        "EGP": 0.021, "KES": 0.0077, "NGN": 0.00065,
    }

    data: Dict[str, np.ndarray] = {}
    for curr in MONITORED_CURRENCIES:
        p0 = base_prices.get(curr, 0.1)
        # Mayor volatilidad para emergentes, menor para G10/pegged
        is_pegged = curr in {"HKD", "AED", "SAR", "QAR"}
        vol = 0.0008 if is_pegged else (0.0055 if curr in MONITORED_CURRENCIES[:12] else 0.0095)
        drift = rng.normal(0.00002, 0.00012)
        shocks = rng.normal(drift, vol, size=n_days)
        series = p0 * np.exp(np.cumsum(shocks))
        data[curr] = series

    fx_df = pd.DataFrame(data, index=dates)
    # DXY sintético inversamente correlacionado al EUR
    dxy = 104.0 * (1.09 / fx_df["EUR"]) ** 0.58
    dxy.name = "DXY"
    return fx_df, dxy, 4.33


class FXDataEngine:
    """Multi-source FX fetcher with SQLite cache and failover chain."""

    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_cache_table()

    def _init_cache_table(self) -> None:
        with closing(sqlite3.connect(self.db_path)) as conn:
            with conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS fx_cache (
                        cache_key TEXT PRIMARY KEY,
                        fetched_at TEXT NOT NULL,
                        payload_json TEXT NOT NULL
                    )
                    """
                )

    def _load_cache(self, cache_key: str, max_age_hours: int = 12) -> Optional[pd.DataFrame]:
        try:
            with closing(sqlite3.connect(self.db_path)) as conn:
                row = conn.execute(
                    "SELECT fetched_at, payload_json FROM fx_cache WHERE cache_key = ?",
                    (cache_key,),
                ).fetchone()
            if not row:
                return None
            fetched_at = datetime.fromisoformat(row[0])
            if datetime.now(timezone.utc) - fetched_at > timedelta(hours=max_age_hours):
                return None
            df = pd.read_json(row[1], orient="split")
            df.index = pd.to_datetime(df.index)
            return df
        except Exception as exc:
            logger.warning("Error leyendo caché FX: %s", exc)
            return None

    def _save_cache(self, cache_key: str, df: pd.DataFrame) -> None:
        try:
            with closing(sqlite3.connect(self.db_path)) as conn:
                with conn:
                    conn.execute(
                        """
                        INSERT OR REPLACE INTO fx_cache (cache_key, fetched_at, payload_json)
                        VALUES (?, ?, ?)
                        """,
                        (cache_key, datetime.now(timezone.utc).isoformat(), df.to_json(orient="split")),
                    )
        except Exception as exc:
            logger.warning("Error guardando caché FX: %s", exc)

    def fetch_fed_funds_rate(self) -> float:
        """Fetches Fed Funds Rate from FRED St. Louis or returns default 4.33%."""
        if not FRED_API_KEY:
            return 4.33
        try:
            url = (
                "https://api.stlouisfed.org/fred/series/observations"
                f"?series_id=DFF&api_key={FRED_API_KEY}&file_type=json&sort_order=desc&limit=1"
            )
            resp = _retry_with_backoff(lambda: requests.get(url, timeout=8))
            obs = resp.json().get("observations", [])
            if obs and obs[0].get("value") not in (".", None):
                return float(obs[0]["value"])
        except Exception as exc:
            logger.info("FRED Fed Funds fallback activado: %s", exc)
        return 4.33

    def _fetch_yfinance_batch(self, currencies: List[str], years: int = 5) -> Optional[pd.DataFrame]:
        """Ultra-robust fallback using yfinance (`<CURR>USD=X`)."""
        try:
            import yfinance as yf  # importación perezosa para acelerar arranque
        except ImportError:
            return None

        tickers = [f"{c}USD=X" for c in currencies]
        end = datetime.now(timezone.utc)
        start = end - timedelta(days=years * 365)
        try:
            raw = yf.download(
                tickers=tickers,
                start=start.strftime("%Y-%m-%d"),
                end=end.strftime("%Y-%m-%d"),
                progress=False,
                auto_adjust=True,
                threads=True,
            )
            if raw.empty:
                return None
            close = raw["Close"] if "Close" in raw else raw
            if isinstance(close, pd.Series):
                close = close.to_frame()
            close.columns = [str(c).replace("USD=X", "") for c in close.columns]
            close = close.ffill().dropna(how="all")
            return close if not close.empty else None
        except Exception as exc:
            logger.warning("yfinance fallback falló: %s", exc)
            return None

    def _fetch_exchangerate_host_spot(self, currencies: List[str]) -> Optional[Dict[str, float]]:
        """Primary daily spot source via exchangerate.host."""
        if not EXCHANGERATE_HOST_API_KEY:
            return None
        try:
            url = (
                f"https://api.exchangerate.host/live?access_key={EXCHANGERATE_HOST_API_KEY}"
                f"&source=USD&currencies={','.join(currencies)}"
            )
            resp = _retry_with_backoff(lambda: requests.get(url, timeout=8))
            data = resp.json()
            if not data.get("success"):
                return None
            quotes = data.get("quotes", {})
            return {k.replace("USD", ""): (1.0 / v if v else 0.0) for k, v in quotes.items() if v}
        except Exception as exc:
            logger.info("exchangerate.host failover: %s", exc)
            return None

    def load_fx_data(
        self,
        years: int = 5,
        demo_mode: bool = False,
    ) -> Tuple[pd.DataFrame, pd.Series, float, str]:
        """
        Loads historical FX data (USD per 1 unit of currency), DXY series,
        Fed Funds Rate, and active data source label.
        """
        if demo_mode:
            fx_df, dxy, rf = generate_synthetic_fx_dataset(years=years)
            return fx_df, dxy, rf, "Modo DEMO (Dataset sintético 5 años)"

        cache_key = f"fx_hist_{years}y"
        cached = self._load_cache(cache_key, max_age_hours=12)
        rf = self.fetch_fed_funds_rate()

        if cached is not None and not cached.empty:
            dxy = 104.0 * (1.09 / cached["EUR"]) ** 0.58 if "EUR" in cached.columns else pd.Series(dtype=float)
            return cached, dxy, rf, "Caché SQLite local"

        # Intentar yfinance como motor histórico multi-divisa (con actualización spot si hay API key)
        fx_df = self._fetch_yfinance_batch(MONITORED_CURRENCIES, years=years)
        if fx_df is not None and not fx_df.empty:
            spot = self._fetch_exchangerate_host_spot(MONITORED_CURRENCIES)
            if spot:
                for c, val in spot.items():
                    if c in fx_df.columns and val > 0:
                        fx_df.iloc[-1, fx_df.columns.get_loc(c)] = val
            # Completar divisas faltantes con sintético alineado si alguna no vino
            missing = [c for c in MONITORED_CURRENCIES if c not in fx_df.columns]
            if missing:
                synth_df, _, _ = generate_synthetic_fx_dataset(years=years)
                for c in missing:
                    fx_df[c] = synth_df[c].reindex(fx_df.index, method="nearest").values
            self._save_cache(cache_key, fx_df)
            dxy = 104.0 * (1.09 / fx_df["EUR"]) ** 0.58 if "EUR" in fx_df.columns else pd.Series(dtype=float)
            return fx_df, dxy, rf, "Live (yfinance + exchangerate.host / FRED)"

        # Failover final a dataset sintético para no tumbar la app
        fx_df, dxy, rf = generate_synthetic_fx_dataset(years=years)
        return fx_df, dxy, rf, "Failover automático (Sintético 5 años)"


def compute_relative_base_series(fx_df: pd.DataFrame, base: str = "USD") -> pd.DataFrame:
    """Re-indexes FX series relative to USD, EUR, or IMF SDR basket."""
    if base == "USD":
        return fx_df.copy()
    if base == "EUR" and "EUR" in fx_df.columns:
        return fx_df.div(fx_df["EUR"], axis=0)
    if base == "SDR":
        # Valor de 1 SDR en USD usando pesos del FMI
        sdr_usd = pd.Series(SDR_WEIGHTS["USD"], index=fx_df.index)
        for curr, w in SDR_WEIGHTS.items():
            if curr != "USD" and curr in fx_df.columns:
                sdr_usd = sdr_usd + w * fx_df[curr]
        return fx_df.div(sdr_usd, axis=0)
    return fx_df.copy()
