"""
Quantitative FX Dashboard tab (FX-Pulse v1 base metrics, rankings,
correlation matrix, relative USD/EUR/SDR charts, and CSV/HTML exports).
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from engine.fx_engine import compute_relative_base_series
from engine.metrics import compute_correlation_matrix


def render_fx_dashboard(
    fx_df: pd.DataFrame,
    metrics_df: pd.DataFrame,
    selected_currency: str,
    base_ref: str,
    rf_rate: float,
    source_label: str,
) -> None:
    """Renders the quantitative FX metrics dashboard."""
    st.caption(f"Fuente activa: **{source_label}** | Tasa libre de riesgo (Fed Funds): **{rf_rate:.2f}%** | Base: **{base_ref}**")

    if metrics_df.empty:
        st.warning("No hay métricas FX disponibles.")
        return

    # KPIs de la divisa seleccionada
    if selected_currency == "USD":
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("USD (Divisa Base)", "1.00000", "Referencia Global")
        c2.metric("Fed Funds Rate (Rf)", f"{rf_rate:.2f}%", "Tasa Libre de Riesgo")
        c3.metric("Divisas Monitorizadas", f"{len(metrics_df)}", "G10 + Emergentes")
        c4.metric("Base Comparativa", base_ref, "FX-Pulse Engine")
    else:
        row_sel = metrics_df[metrics_df["currency"] == selected_currency]
        if not row_sel.empty:
            r = row_sel.iloc[0]
            c1, c2, c3, c4 = st.columns(4)
            c1.metric(f"{selected_currency} / USD", f"{r['last_price_usd']:.5f}", f"{r['ret_30d']:+.2f}% (30d)")
            c2.metric("Volatilidad Anual (σ₂₅₂)", f"{r['vol_ann_pct']:.2f}%", f"MDD: {r['mdd_pct']:.2f}%")
            c3.metric("Sharpe Ratio", f"{r['sharpe']:.2f}", f"Corr DXY: {r['dxy_corr']:+.2f}")
            c4.metric("Régimen de Mercado", r["regime"], f"REER: {r['reer_index']:.1f}")

    # Resumen ejecutivo Top-5 / Bottom-5
    st.subheader("🏆 Resumen Ejecutivo Terminal: Top-5 vs Bottom-5 (Sharpe)")
    col_top, col_bot = st.columns(2)
    with col_top:
        st.markdown("**Top-5 Fortaleza / Sharpe**")
        st.dataframe(
            metrics_df.head(5)[["currency", "ret_30d", "ret_1y", "vol_ann_pct", "sharpe", "regime"]],
            use_container_width=True,
            hide_index=True,
        )
    with col_bot:
        st.markdown("**Bottom-5 Debilidad / Sharpe**")
        st.dataframe(
            metrics_df.tail(5).sort_values("sharpe")[["currency", "ret_30d", "ret_1y", "vol_ann_pct", "sharpe", "regime"]],
            use_container_width=True,
            hide_index=True,
        )

    # Serie histórica comparativa vs USD / EUR / SDR
    rel_df = compute_relative_base_series(fx_df, base=base_ref)
    if selected_currency in rel_df.columns:
        norm_series = (rel_df[selected_currency] / rel_df[selected_currency].iloc[0] - 1.0) * 100.0
        fig_hist = px.line(
            x=norm_series.index,
            y=norm_series.values,
            labels={"x": "Fecha", "y": f"Retorno acumulado vs {base_ref} (%)"},
            title=f"Evolución Histórica de {selected_currency} vs {base_ref} (Base 0%)",
        )
        st.plotly_chart(fig_hist, use_container_width=True)

    # Scatter Riesgo vs Retorno (todas las divisas)
    fig_scatter = px.scatter(
        metrics_df,
        x="vol_ann_pct",
        y="ret_1y",
        text="currency",
        color="sharpe",
        color_continuous_scale="RdYlGn",
        title="Mapa Riesgo-Retorno (Volatilidad Anualizada vs Retorno 1Y)",
        labels={"vol_ann_pct": "Volatilidad Anual (%)", "ret_1y": "Retorno 1 Año (%)"},
    )
    fig_scatter.update_traces(textposition="top center")
    st.plotly_chart(fig_scatter, use_container_width=True)

    # Matriz de correlación (Top 12 G10/líquidas para legibilidad)
    st.subheader("🔗 Matriz de Correlación Cruzada (90 días)")
    top_cols = [c for c in ["EUR", "GBP", "JPY", "CHF", "AUD", "CAD", "MXN", "BRL", "CNY", "INR", "TRY", "ZAR"] if c in fx_df.columns]
    if len(top_cols) >= 2:
        corr_mat = compute_correlation_matrix(fx_df[top_cols], window=90)
        fig_corr = px.imshow(corr_mat, text_auto=True, color_continuous_scale="RdBu", zmin=-1, zmax=1)
        st.plotly_chart(fig_corr, use_container_width=True)

    # Tabla completa + Exportación CSV / HTML offline
    st.subheader("📋 Tabla Completa de las 10 Métricas (41 Divisas)")
    st.dataframe(metrics_df, use_container_width=True, hide_index=True)

    exp1, exp2 = st.columns(2)
    csv_bytes = metrics_df.to_csv(index=False).encode("utf-8")
    exp1.download_button("⬇️ Exportar Métricas CSV", data=csv_bytes, file_name="fx_data_analysis_metrics.csv", mime="text/csv")

    html_report = (
        "<html><head><meta charset='utf-8'><title>FX Data Analysis Report</title></head><body>"
        "<h1>FX Data Analysis — Reporte Cuantitativo Offline</h1>"
        f"<p>Base: {base_ref} | Fed Funds Rf: {rf_rate:.2f}% | Fuente: {source_label}</p>"
        + metrics_df.to_html(index=False)
        + "</body></html>"
    ).encode("utf-8")
    exp2.download_button("⬇️ Exportar Reporte HTML Offline", data=html_report, file_name="fx_data_analysis_report.html", mime="text/html")
