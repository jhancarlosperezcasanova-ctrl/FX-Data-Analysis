"""
Reusable UI components (KPIs, traffic light cards, Plotly heatmaps, timelines,
topic breakdowns, and paginated tables) for FX Data Analysis.
"""

from __future__ import annotations

from typing import Any, Dict, Tuple
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from fx_config import SCORE_THRESHOLDS


def classify_investment_signal(score: float) -> Tuple[str, str, str]:
    """Maps numeric score (-10..+10) to traffic light label, color, and action hint."""
    if score <= SCORE_THRESHOLDS["high_risk"]:
        return "🔴 RIESGO ALTO", "#dc2626", "Evitar exposición / considerar cobertura o short"
    if score <= SCORE_THRESHOLDS["medium_risk"]:
        return "🟡 RIESGO MEDIO", "#d97706", "Precaución: reducir tamaño de posición"
    if score < SCORE_THRESHOLDS["medium_opportunity"]:
        return "⚪ NEUTRO", "#6b7280", "Sin sesgo direccional claro por noticias"
    if score < SCORE_THRESHOLDS["high_opportunity"]:
        return "🟢 OPORTUNIDAD MEDIA", "#16a34a", "Sesgo constructivo / acumular gradualmente"
    return "💚 OPORTUNIDAD ALTA", "#059669", "Catalizador sólido / considerar long"


def render_traffic_light_card(summary: Dict[str, Any], show_immediate: bool = True) -> None:
    """Renders a prominent investment traffic light card for the selected currency."""
    score_main = summary["score_6h"] if show_immediate else summary["score_48h"]
    label, color, hint = classify_investment_signal(score_main)
    curr = summary["currency_code"]
    headline = summary.get("top_headline", "")

    st.markdown(
        f"""
        <div style="border-left: 8px solid {color}; background: rgba(128,128,128,0.08);
                    padding: 16px 20px; border-radius: 10px; margin-bottom: 14px;">
            <div style="display:flex; justify-content:space-between; align-items:center;">
                <span style="font-size:1.35rem; font-weight:700;">{curr} — {label}</span>
                <span style="font-size:1.5rem; font-weight:800; color:{color};">{score_main:+.2f} / 10</span>
            </div>
            <div style="margin-top:6px; font-size:0.95rem; opacity:0.9;">
                <b>Lectura:</b> {hint} | <b>Último titular:</b> {headline}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def build_source_heatmap(df: pd.DataFrame) -> go.Figure:
    """
    Builds a Plotly heatmap: rows = up to 10 sources, columns = last 48h in 6h blocks.
    Cell color = mean score, annotation = article count.
    """
    if df.empty:
        return go.Figure().update_layout(title="Sin datos suficientes para Heatmap de Fuentes (48h)")

    work = df.copy()
    now = pd.Timestamp.now(tz="UTC")
    work["hours_ago"] = (now - work["published_at"]).dt.total_seconds() / 3600.0
    work = work[(work["hours_ago"] >= 0) & (work["hours_ago"] <= 48)]
    if work.empty:
        return go.Figure().update_layout(title="Sin noticias en las últimas 48 horas")

    # Bloques de 6h: [42-48h, 36-42h, ..., 0-6h]
    bins = [0, 6, 12, 18, 24, 30, 36, 42, 48]
    labels = ["0-6h", "6-12h", "12-18h", "18-24h", "24-30h", "30-36h", "36-42h", "42-48h"]
    work["block"] = pd.cut(work["hours_ago"], bins=bins, labels=labels, include_lowest=True)

    top_sources = work["source_name"].value_counts().head(10).index.tolist()
    work = work[work["source_name"].isin(top_sources)]

    pivot_mean = work.pivot_table(
        index="source_name", columns="block", values="risk_opportunity_score", aggfunc="mean", observed=False
    ).reindex(columns=labels[::-1])
    pivot_cnt = work.pivot_table(
        index="source_name", columns="block", values="id", aggfunc="count", observed=False
    ).reindex(columns=labels[::-1]).fillna(0).astype(int)

    text_matrix = pivot_cnt.astype(str).values
    fig = go.Figure(
        data=go.Heatmap(
            z=pivot_mean.values,
            x=pivot_mean.columns.tolist(),
            y=pivot_mean.index.tolist(),
            colorscale="RdYlGn",
            zmid=0,
            zmin=-10,
            zmax=10,
            text=text_matrix,
            texttemplate="%{text}",
            hovertemplate="Fuente: %{y}<br>Bloque: %{x}<br>Score medio: %{z:.2f}<br>Noticias: %{text}<extra></extra>",
        )
    )
    fig.update_layout(
        title="Heatmap de Fuentes (últimas 48h en bloques de 6h — anotación: # noticias)",
        xaxis_title="Antigüedad",
        yaxis_title="Fuente",
        height=380,
        margin=dict(l=20, r=20, t=50, b=20),
    )
    return fig


def build_relevant_timeline(df: pd.DataFrame) -> go.Figure:
    """Builds a scatter timeline for high-impact news (|Score| >= 3)."""
    rel = df[df["risk_opportunity_score"].abs() >= 3.0].copy()
    if rel.empty:
        return go.Figure().update_layout(title="Sin noticias de alto impacto (|Score| >= 3) en este rango")

    fig = px.scatter(
        rel,
        x="published_at",
        y="currency_code",
        color="risk_opportunity_score",
        size="confidence_score",
        color_continuous_scale="RdYlGn",
        range_color=[-10, 10],
        hover_data=["headline", "source_name", "topic", "confidence_score"],
        title="Timeline de Noticias Relevantes (|Score| ≥ 3)",
    )
    fig.update_layout(height=360, xaxis_title="Timestamp (UTC)", yaxis_title="Divisa")
    return fig


def build_topic_breakdown(df: pd.DataFrame) -> go.Figure:
    """Builds a Plotly bar chart showing % positive/negative and mean score by macro topic."""
    if df.empty:
        return go.Figure().update_layout(title="Sin datos para desglose por tema")

    grp = df.groupby("topic").agg(
        total=("id", "count"),
        pct_pos=("sentiment", lambda s: round(float((s > 0.05).mean() * 100), 1)),
        pct_neg=("sentiment", lambda s: round(float((s < -0.05).mean() * 100), 1)),
        mean_score=("risk_opportunity_score", "mean"),
    ).reset_index()

    fig = go.Figure()
    fig.add_trace(go.Bar(name="% Positivas", x=grp["topic"], y=grp["pct_pos"], marker_color="#16a34a"))
    fig.add_trace(go.Bar(name="% Negativas", x=grp["topic"], y=-grp["pct_neg"], marker_color="#dc2626"))
    fig.add_trace(
        go.Scatter(
            name="Score Medio",
            x=grp["topic"],
            y=grp["mean_score"] * 10.0,
            mode="lines+markers+text",
            text=[f"{v:+.1f}" for v in grp["mean_score"]],
            textposition="top center",
            marker=dict(color="#2563eb", size=9),
        )
    )
    fig.update_layout(
        barmode="relative",
        title="Breakdown por Tema Macro (% Positivas vs % Negativas y Score Medio×10)",
        yaxis_title="% / Score×10",
        height=380,
    )
    return fig
