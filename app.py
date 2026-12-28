"""
Streamlit Entry Point for FX Data Analysis (FX-Pulse + News Radar).
Coordinates the multi-source FX engine, 24/7 background news ingester,
and combined signal export for fx-pulse-cloud-agent.
"""

from __future__ import annotations

import os
import sys

# Asegurar que la raíz del repositorio esté en sys.path (necesario en Streamlit Cloud)
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import streamlit as st

from fx_config import (
    ALL_CURRENCIES,
    COMBINED_SIGNALS_PATH,
    CURRENCY_NAMES_ES,
    DB_PATH,
    MONITORED_CURRENCIES,
    NEWS_POLL_INTERVAL_SECONDS,
)
from engine.fx_engine import FXDataEngine
from engine.metrics import compute_all_currency_metrics
from news.ingester import NewsIngester
from news.store import NewsStore
from ui.fx_dashboard import render_fx_dashboard
from ui.news_dashboard import render_news_radar_dashboard

st.set_page_config(
    page_title="FX Data Analysis — FX-Pulse + News Radar",
    page_icon="💱",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource
def _get_news_worker(demo_mode: bool) -> NewsIngester:
    """Initializes singleton NewsIngester and starts 24/7 daemon thread if live."""
    store = NewsStore(db_path=DB_PATH)
    ingester = NewsIngester(store=store, poll_interval_seconds=NEWS_POLL_INTERVAL_SECONDS)
    # Cargar noticias demo si la BD está vacía para que siempre haya datos iniciales
    if store.get_articles_df(hours=24 * 30).empty:
        ingester.load_sample_news()
    if not demo_mode:
        ingester.start_background()
    return ingester


@st.cache_data(ttl=900)
def _load_fx_and_metrics(years: int, demo_mode: bool):
    """Loads FX series and computes all 10 quantitative metrics (cached 15 min)."""
    engine = FXDataEngine(db_path=DB_PATH)
    fx_df, dxy, rf_rate, source_label = engine.load_fx_data(years=years, demo_mode=demo_mode)
    metrics_df = compute_all_currency_metrics(fx_df, dxy_series=dxy, rf_annual_pct=rf_rate)
    return fx_df, metrics_df, rf_rate, source_label


def main() -> None:
    """Main Streamlit application routine."""
    st.title("💱 FX Data Analysis — FX-Pulse & News Radar")

    with st.sidebar:
        st.header("⚙️ Configuración Global")
        demo_mode = st.toggle("Modo DEMO (Offline / Sintético)", value=True)
        selected_currency = st.selectbox(
            "Divisa (USD + 41 divisas FX-Pulse)",
            options=ALL_CURRENCIES,
            index=1,
            format_func=lambda c: f"{c} — {CURRENCY_NAMES_ES.get(c, c)}",
        )
        base_ref = st.radio("Base comparativa FX", options=["USD", "EUR", "SDR"], horizontal=True)
        years_hist = st.slider("Histórico FX (años)", min_value=1, max_value=5, value=5)

        st.divider()
        st.header("📡 Filtros News Radar")
        range_map = {"6h": 6, "24h": 24, "72h": 72, "1 semana": 168}
        range_label = st.selectbox("Rango temporal", options=list(range_map.keys()), index=2)
        hours = range_map[range_label]
        official_only = st.toggle("Solo fuentes oficiales", value=False)
        min_confidence = st.slider("Umbral mínimo de Confidence", 0.0, 1.0, 0.0, 0.05)
        show_immediate = st.toggle("Mostrar Score Inmediato (6h) vs 48h", value=True)

        ingester = _get_news_worker(demo_mode=demo_mode)
        if ingester.failed_sources:
            with st.expander(f"⚠️ {len(ingester.failed_sources)} fuente(s) con fallo (se usó fallback RSS)"):
                for err_msg in ingester.failed_sources[:10]:
                    st.caption(err_msg)

        col_b1, col_b2 = st.columns(2)
        if col_b1.button("🔄 Actualizar Divisa"):
            if demo_mode:
                cnt = ingester.load_sample_news()
            else:
                cnt = ingester.poll_once(currencies=[selected_currency])
            st.toast(f"Noticias actualizadas: {cnt} procesadas para {selected_currency}")
            st.cache_data.clear()
            st.rerun()

        if col_b2.button("🌐 Todas (42)"):
            if demo_mode:
                cnt = ingester.load_sample_news()
            else:
                cnt = ingester.poll_once(currencies=ALL_CURRENCIES)
            st.toast(f"Barrido completo: {cnt} noticias procesadas en las 42 divisas")
            st.cache_data.clear()
            st.rerun()

    fx_df, metrics_df, rf_rate, source_label = _load_fx_and_metrics(years=years_hist, demo_mode=demo_mode)

    # Exportar señales combinadas para fx-pulse-cloud-agent
    store = NewsStore(db_path=DB_PATH)
    with st.sidebar:
        if st.button("🤖 Exportar Señales a Cloud Agent"):
            out_path = store.export_combined_signals(metrics_df, COMBINED_SIGNALS_PATH)
            st.success(f"Señales exportadas a {out_path}")
        if os.path.exists(COMBINED_SIGNALS_PATH):
            with open(COMBINED_SIGNALS_PATH, "rb") as f:
                st.download_button(
                    "⬇️ Descargar combined_signals.json",
                    data=f.read(),
                    file_name="combined_signals.json",
                    mime="application/json",
                )
        st.divider()
        st.caption(
            "🔗 **Ecosistema:** [fx-pulse](https://github.com/jhancarlosperezcasanova-ctrl/fx-pulse) • "
            "[FX-Data-Analysis](https://github.com/jhancarlosperezcasanova-ctrl/FX-Data-Analysis) • "
            "[fx-pulse-cloud-agent](https://github.com/jhancarlosperezcasanova-ctrl/fx-pulse-cloud-agent)"
        )

    tab_fx, tab_news = st.tabs(["📊 Terminal FX (10 Métricas)", "📡 News Radar"])

    with tab_fx:
        render_fx_dashboard(
            fx_df=fx_df,
            metrics_df=metrics_df,
            selected_currency=selected_currency,
            base_ref=base_ref,
            rf_rate=rf_rate,
            source_label=source_label,
        )

    with tab_news:
        render_news_radar_dashboard(
            db_path=DB_PATH,
            selected_currency=selected_currency,
            hours=hours,
            official_only=official_only,
            min_confidence=min_confidence,
            show_immediate=show_immediate,
        )


if __name__ == "__main__":
    main()
