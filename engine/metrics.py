"""
Financial metrics engine for FX Data Analysis (FX-Pulse v1 compatible).
Implements the 10 advanced quantitative metrics across 41+ currencies.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd


def compute_cumulative_returns(series: pd.Series) -> Dict[str, float]:
    """Calculates cumulative returns for 7d, 30d, 90d, 180d, 1y, 3y, and 5y windows."""
    windows = {"7d": 7, "30d": 30, "90d": 90, "180d": 180, "1y": 252, "3y": 756, "5y": 1260}
    clean = series.dropna()
    out: Dict[str, float] = {}
    for label, days in windows.items():
        if len(clean) > days and clean.iloc[-days - 1] != 0:
            out[label] = float((clean.iloc[-1] / clean.iloc[-days - 1] - 1.0) * 100.0)
        elif len(clean) >= 2 and clean.iloc[0] != 0:
            out[label] = float((clean.iloc[-1] / clean.iloc[0] - 1.0) * 100.0)
        else:
            out[label] = 0.0
    return out


def compute_annualized_volatility(series: pd.Series, window: Optional[int] = None) -> float:
    """Calculates annualized volatility (sigma * sqrt(252)) from log returns in %."""
    clean = series.dropna()
    if window and len(clean) > window:
        clean = clean.iloc[-window:]
    if len(clean) < 5:
        return 0.0
    log_ret = np.log(clean / clean.shift(1)).dropna()
    return float(log_ret.std(ddof=1) * np.sqrt(252) * 100.0)


def compute_max_drawdown(series: pd.Series) -> Tuple[float, int]:
    """Calculates Maximum Drawdown (%) and longest recovery duration in trading days."""
    clean = series.dropna()
    if len(clean) < 2:
        return 0.0, 0
    rolling_max = clean.cummax()
    drawdown = (clean / rolling_max - 1.0) * 100.0
    mdd = float(drawdown.min())

    # Duración máxima de recuperación en días
    underwater = drawdown < 0
    max_dur = 0
    cur_dur = 0
    for flag in underwater:
        if flag:
            cur_dur += 1
            if cur_dur > max_dur:
                max_dur = cur_dur
        else:
            cur_dur = 0
    return mdd, int(max_dur)


def compute_momentum_metrics(series: pd.Series) -> Dict[str, float]:
    """Calculates percentage delta and linear regression slope over 20d, 60d, and 120d."""
    clean = series.dropna()
    res: Dict[str, float] = {}
    for w in (20, 60, 120):
        if len(clean) >= w and clean.iloc[-w] != 0:
            sub = clean.iloc[-w:].values
            pct = float((sub[-1] / sub[0] - 1.0) * 100.0)
            x = np.arange(len(sub), dtype=float)
            slope = float(np.polyfit(x, sub / sub[0], 1)[0] * 100.0)
        else:
            pct, slope = 0.0, 0.0
        res[f"delta_{w}d_pct"] = pct
        res[f"slope_{w}d"] = slope
    return res


def compute_sharpe_ratio(series: pd.Series, rf_annual_pct: float = 4.25) -> float:
    """Calculates annualized Sharpe ratio using dynamic Fed Funds Rate (Rf)."""
    clean = series.dropna()
    if len(clean) < 30:
        return 0.0
    log_ret = np.log(clean / clean.shift(1)).dropna()
    ann_ret = float(log_ret.mean() * 252 * 100.0)
    ann_vol = float(log_ret.std(ddof=1) * np.sqrt(252) * 100.0)
    if ann_vol == 0:
        return 0.0
    return float((ann_ret - rf_annual_pct) / ann_vol)


def compute_tail_risk(series: pd.Series) -> Tuple[float, float]:
    """Calculates skewness and excess kurtosis of daily log returns."""
    clean = series.dropna()
    if len(clean) < 20:
        return 0.0, 0.0
    log_ret = np.log(clean / clean.shift(1)).dropna()
    return float(log_ret.skew()), float(log_ret.kurtosis())


def detect_market_regime(series: pd.Series) -> str:
    """Classifies market regime using 20d vs 60d moving averages: 🟢, 🟡, or 🔴."""
    clean = series.dropna()
    if len(clean) < 60:
        return "🟡 Lateral"
    ma20 = clean.rolling(20).mean().iloc[-1]
    ma60 = clean.rolling(60).mean().iloc[-1]
    diff_pct = (ma20 / ma60 - 1.0) * 100.0 if ma60 != 0 else 0.0
    if diff_pct > 0.6:
        return "🟢 Alcista"
    if diff_pct < -0.6:
        return "🔴 Bajista"
    return "🟡 Lateral"


def compute_all_currency_metrics(
    fx_df: pd.DataFrame,
    dxy_series: Optional[pd.Series] = None,
    rf_annual_pct: float = 4.25,
    reer_map: Optional[Dict[str, float]] = None,
) -> pd.DataFrame:
    """
    Computes all 10 quantitative metrics for every currency column in `fx_df`.
    Values in `fx_df` represent units of USD per 1 unit of currency (strength vs USD).
    """
    rows: List[Dict[str, Any]] = []
    reer_map = reer_map or {}

    for col in fx_df.columns:
        s = fx_df[col].dropna()
        if len(s) < 10:
            continue
        rets = compute_cumulative_returns(s)
        vol = compute_annualized_volatility(s)
        mdd, rec_days = compute_max_drawdown(s)
        mom = compute_momentum_metrics(s)
        sharpe = compute_sharpe_ratio(s, rf_annual_pct=rf_annual_pct)
        skew, kurt = compute_tail_risk(s)
        regime = detect_market_regime(s)

        # Correlación contra DXY si está disponible
        dxy_corr = 0.0
        if dxy_series is not None and not dxy_series.empty:
            aligned = pd.concat([s.pct_change(), dxy_series.pct_change()], axis=1).dropna()
            if len(aligned) > 20:
                dxy_corr = float(aligned.iloc[:, 0].corr(aligned.iloc[:, 1]))

        rows.append({
            "currency": col,
            "last_price_usd": round(float(s.iloc[-1]), 6),
            "ret_7d": round(rets["7d"], 2),
            "ret_30d": round(rets["30d"], 2),
            "ret_90d": round(rets["90d"], 2),
            "ret_180d": round(rets["180d"], 2),
            "ret_1y": round(rets["1y"], 2),
            "ret_3y": round(rets["3y"], 2),
            "ret_5y": round(rets["5y"], 2),
            "vol_ann_pct": round(vol, 2),
            "mdd_pct": round(mdd, 2),
            "recovery_days": rec_days,
            "mom_20d_pct": round(mom["delta_20d_pct"], 2),
            "mom_60d_pct": round(mom["delta_60d_pct"], 2),
            "mom_120d_pct": round(mom["delta_120d_pct"], 2),
            "slope_60d": round(mom["slope_60d"], 4),
            "dxy_corr": round(dxy_corr, 3),
            "sharpe": round(sharpe, 2),
            "skewness": round(skew, 2),
            "kurtosis": round(kurt, 2),
            "reer_index": round(reer_map.get(col, 100.0 + rets["1y"] * 0.4), 2),
            "regime": regime,
        })

    df_out = pd.DataFrame(rows)
    if not df_out.empty:
        df_out = df_out.sort_values(by="sharpe", ascending=False).reset_index(drop=True)
    return df_out


def compute_correlation_matrix(fx_df: pd.DataFrame, window: int = 90) -> pd.DataFrame:
    """Computes cross-currency daily return correlation matrix."""
    sub = fx_df.tail(window).pct_change().dropna(how="all")
    return sub.corr().round(3)
