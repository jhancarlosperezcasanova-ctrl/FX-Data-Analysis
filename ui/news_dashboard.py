"""
News Radar Streamlit Dashboard tab:
  1. 4 Top KPIs
  2. Investment Traffic Light card
  3. Source Heatmap (48h in 6h blocks)
  4. Relevant News Timeline (|Score| >= 3)
  5. Paginated, filterable News Table
  6. Topic Breakdown bar chart
  7. Active Alerts (|Score| >= 5 in last 6h)
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from news.store import NewsStore
from news.trainer import AdaptiveTrainer
from ui.components import (
    build_relevant_timeline,
    build_source_heatmap,
    build_topic_breakdown,
    render_traffic_light_card,
)


@st.cache_data(ttl=900)
def _cached_articles_query(
    db_path: str,
    currency_code: str,
    hours: int,
    official_only: bool,
    min_confidence: float,
) -> pd.DataFrame:
    """Cached SQLite query (TTL 900s) for News Radar articles and scores."""
    store = NewsStore(db_path=db_path)
    return store.get_articles_df(
        currency_code=currency_code,
        hours=hours,
        official_only=official_only,
        min_confidence=min_confidence,
    )


@st.cache_data(ttl=900)
def _cached_currency_summary(
    db_path: str,
    currency_code: str,
    official_only: bool,
    min_confidence: float,
) -> dict:
    """Cached SQLite query (TTL 900s) for currency 48h & 6h summary scores."""
    store = NewsStore(db_path=db_path)
    return store.get_currency_scores(
        currency_code=currency_code,
        official_only=official_only,
        min_confidence=min_confidence,
    )


def render_news_radar_dashboard(
    db_path: str,
    selected_currency: str,
    hours: int,
    official_only: bool,
    min_confidence: float,
    show_immediate: bool,
) -> None:
    """Renders the complete News Radar – Riesgo & Oportunidad tab."""
    st.subheader(f"📡 News Radar — Riesgo & Oportunidad ({selected_currency})")

    summary = _cached_currency_summary(db_path, selected_currency, official_only, min_confidence)
    df_curr = _cached_articles_query(db_path, selected_currency, hours, official_only, min_confidence)
    df_all = _cached_articles_query(db_path, "ALL", hours, official_only, min_confidence)

    # 1. KPIs superiores (st.metric x 4)
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Score Agregado (48h)", f"{summary['score_48h']:+.2f}")
    k2.metric("Score Inmediato (6h)", f"{summary['score_6h']:+.2f}", delta=f"{summary['score_6h'] - summary['score_48h']:+.2f} vs 48h")
    k3.metric("Noticias / Fuentes Activas", f"{summary['article_count']} / {summary['active_sources']}")
    k4.metric("Confidence Media", f"{summary['avg_confidence']:.2f}")

    # 2. Semáforo de inversión
    render_traffic_light_card(summary, show_immediate=show_immediate)

    # 2b. Apartado detallado de noticias que afectan a la divisa seleccionada
    st.subheader(f"📰 Detalle de Noticias que Afectan a {selected_currency}")
    if df_curr.empty:
        st.info(f"No hay noticias recientes para {selected_currency} con los filtros actuales.")
    else:
        for _, nrow in df_curr.head(8).iterrows():
            sc = float(nrow["risk_opportunity_score"])
            badge = "💚 Oportunidad" if sc >= 2 else ("⚠️ Riesgo" if sc <= -2 else "➖ Neutro")
            oficial_txt = "🏛️ Fuente Oficial" if nrow["is_official"] else "🗞️ Medio/Agencia"
            ts_str = nrow["published_at"].strftime("%Y-%m-%d %H:%M UTC") if pd.notnull(nrow["published_at"]) else ""
            with st.expander(f"{badge} ({sc:+.2f}) | {nrow['headline']} — {nrow['source_name']}"):
                st.write(nrow["summary"] or "Sin resumen adicional disponible.")
                c_a, c_b, c_c, c_d = st.columns(4)
                c_a.metric("Puntaje", f"{sc:+.2f} / 10")
                c_b.metric("Sentimiento", f"{float(nrow['sentiment']):+.2f}")
                c_c.metric("Impacto Macro", f"{int(nrow['macro_impact'])} / 3")
                c_d.metric("Confidence", f"{float(nrow['confidence_score']):.2f}")
                st.caption(f"{oficial_txt} | Tema: **{nrow['topic']}** | Publicado: {ts_str}")
                if nrow.get("raw_url"):
                    st.markdown(f"🔗 [Abrir noticia original]({nrow['raw_url']})")

    # 3 & 4. Heatmap de Fuentes + Timeline de Noticias Relevantes
    col_hm, col_tl = st.columns(2)
    with col_hm:
        hm_source_df = df_curr if not df_curr.empty else df_all
        st.plotly_chart(build_source_heatmap(hm_source_df), use_container_width=True)
    with col_tl:
        st.plotly_chart(build_relevant_timeline(df_all), use_container_width=True)

    # 6. Breakdown por tema
    st.plotly_chart(build_topic_breakdown(df_all), use_container_width=True)

    # 7. Sección "⚠️ ALERTAS ACTIVAS" (|Score| >= 5 en últimas 6h)
    st.subheader("⚠️ ALERTAS ACTIVAS (Últimas 6h | |Score| ≥ 5)")
    df_6h = _cached_articles_query(db_path, "ALL", 6, official_only, min_confidence)
    alerts = df_6h[df_6h["risk_opportunity_score"].abs() >= 5.0] if not df_6h.empty else pd.DataFrame()
    if alerts.empty:
        st.info("No hay alertas críticas (Score ≤ -5 o ≥ +5) en las últimas 6 horas.")
    else:
        for _, row in alerts.iterrows():
            icon = "💎" if row["risk_opportunity_score"] >= 5 else "⚠️"
            st.warning(
                f"{icon} **{row['currency_code']}** | Score: **{row['risk_opportunity_score']:+.2f}** | "
                f"Confidence: **{row['confidence_score']:.2f}** ({row['corroborating_sources']} fuentes) — "
                f"*{row['headline']}* ({row['source_name']})"
            )

    # 5. Tabla detallada (paginada y filtrable)
    st.subheader("📰 Tabla Detallada de Noticias Analizadas")
    if df_all.empty:
        st.info("No hay noticias almacenadas que coincidan con los filtros actuales.")
        return

    filter_text = st.text_input("Filtrar por palabra clave en titular o fuente:", "")
    view_df = df_all.copy()
    if filter_text.strip():
        mask = (
            view_df["headline"].str.contains(filter_text, case=False, na=False)
            | view_df["source_name"].str.contains(filter_text, case=False, na=False)
        )
        view_df = view_df[mask]

    page_size = 15
    total_pages = max(1, (len(view_df) - 1) // page_size + 1)
    page = st.number_input("Página", min_value=1, max_value=total_pages, value=1, step=1)
    start_idx = (page - 1) * page_size
    page_df = view_df.iloc[start_idx : start_idx + page_size]

    display_cols = [
        "published_at", "currency_code", "headline", "source_name", "is_official",
        "sentiment", "macro_impact", "confidence_score", "risk_opportunity_score", "raw_url",
    ]
    renamed = page_df[display_cols].rename(
        columns={
            "published_at": "Timestamp",
            "currency_code": "Divisa",
            "headline": "Headline",
            "source_name": "Fuente",
            "is_official": "Oficial?",
            "sentiment": "Sentimiento",
            "macro_impact": "Impacto",
            "confidence_score": "Confidence",
            "risk_opportunity_score": "Score",
            "raw_url": "Link",
        }
    )
    st.dataframe(
        renamed,
        use_container_width=True,
        hide_index=True,
        column_config={"Link": st.column_config.LinkColumn("Link")},
    )

    # 8. Auto-entrenamiento y precisión histórica
    with st.expander("🧠 Auto-Entrenamiento & Precisión Predictiva (FX + Noticias)"):
        trainer = AdaptiveTrainer(db_path=db_path)
        stats = trainer.get_performance_stats()
        w = stats["weights"]
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Predicciones Registradas", stats["total_predictions"])
        c2.metric("Evaluadas", stats["evaluated_predictions"])
        c3.metric("Hit Rate", f"{stats['hit_rate_pct']:.1f}%")
        c4.metric("Pesos (FX / News)", f"{w['w_quant']:.2f} / {w['w_news']:.2f}")
