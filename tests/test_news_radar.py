"""
Unit tests for FX Data Analysis:
  - 41 currencies & official sources coverage
  - FX metrics engine (10 metrics & synthetic dataset)
  - News Radar deduplication, fact-checking, scoring, and combined signal export
"""

import os
import tempfile

from fx_config import MONITORED_CURRENCIES, NEWS_SOURCES
from engine.fx_engine import FXDataEngine, compute_relative_base_series
from engine.metrics import compute_all_currency_metrics
from news.fact_check import evaluate_confidence
from news.ingester import NewsIngester
from news.scorer import NewsScorer
from news.store import NewsStore, compute_article_id


def test_41_currencies_have_sources_and_official_coverage():
    assert len(MONITORED_CURRENCIES) == 41
    for curr in MONITORED_CURRENCIES:
        sources = NEWS_SOURCES.get(curr, [])
        assert len(sources) >= 5, f"{curr} debe tener al menos 5 fuentes"
        official_count = sum(1 for s in sources if s.get("is_official"))
        assert official_count >= 2, f"{curr} debe tener al menos 2 fuentes oficiales"


def test_synthetic_fx_and_10_metrics():
    with tempfile.TemporaryDirectory() as tmp:
        engine = FXDataEngine(db_path=os.path.join(tmp, "test.db"))
        fx_df, dxy, rf, label = engine.load_fx_data(years=2, demo_mode=True)
        assert "Modo DEMO" in label
        assert len(fx_df.columns) == 41
        metrics_df = compute_all_currency_metrics(fx_df, dxy_series=dxy, rf_annual_pct=rf)
        assert len(metrics_df) == 41
        for col in ("ret_7d", "ret_1y", "vol_ann_pct", "mdd_pct", "sharpe", "skewness", "kurtosis", "reer_index", "regime"):
            assert col in metrics_df.columns
        rel_sdr = compute_relative_base_series(fx_df, base="SDR")
        assert rel_sdr.shape == fx_df.shape


def test_news_radar_demo_pipeline_and_fact_check():
    with tempfile.TemporaryDirectory() as tmp:
        db_path = os.path.join(tmp, "news_test.db")
        store = NewsStore(db_path=db_path)
        scorer = NewsScorer(use_transformers=False)
        ingester = NewsIngester(store=store, scorer=scorer)

        loaded = ingester.load_sample_news()
        assert loaded >= 45

        df_all = store.get_articles_df(hours=48)
        assert not df_all.empty
        assert df_all["risk_opportunity_score"].between(-10.0, 10.0).all()

        # Verificar deduplicación por SHA-256
        h1 = compute_article_id("Fed holds rates", "https://example.com/1")
        h2 = compute_article_id("  fed holds rates ", "https://example.com/1")
        assert h1 == h2

        # Verificar regla de fact-checking (>=2 fuentes -> confidence >= 0.7)
        conf_multi, cnt = evaluate_confidence(
            headline="ECB holds deposit rate steady as inflation cools",
            source_name="Reuters Europe",
            is_official=False,
            is_rumor=False,
            recent_articles=[
                {"source_name": "ECB", "headline": "ECB holds benchmark deposit rate steady as Eurozone inflation cools"}
            ],
        )
        assert cnt >= 2
        assert conf_multi >= 0.7

        conf_rumor, _ = evaluate_confidence(
            headline="Rumor: emergency rate hike unconfirmed",
            source_name="BlogX",
            is_official=False,
            is_rumor=True,
            recent_articles=[],
        )
        assert conf_rumor < 0.3


def test_adaptive_trainer_learns_from_predictions():
    from datetime import datetime, timedelta, timezone
    from news.trainer import AdaptiveTrainer

    with tempfile.TemporaryDirectory() as tmp:
        db_path = os.path.join(tmp, "train.db")
        weights_path = os.path.join(tmp, "weights.json")
        trainer = AdaptiveTrainer(db_path=db_path, weights_path=weights_path)
        old_ts = datetime.now(timezone.utc) - timedelta(hours=30)

        # News acertó (+0.8 -> precio subió), Quant falló (-0.5)
        trainer.record_prediction(
            currency_code="EUR",
            base_price_usd=1.00,
            quant_score=-0.50,
            news_score=0.80,
            combined_score=0.35,
            horizon_hours=24,
            predicted_at=old_ts,
        )
        res = trainer.evaluate_and_train(latest_prices={"EUR": 1.02}, learning_rate=0.05)
        assert res["evaluated_this_cycle"] == 1
        assert res["hits_this_cycle"] == 1
        assert res["weights"]["w_news"] > 0.35


def test_streamlit_app_renders_without_errors():
    from streamlit.testing.v1 import AppTest
    from fx_config import ALL_CURRENCIES

    app_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "app.py")
    at = AppTest.from_file(app_path, default_timeout=30)
    at.run()
    assert len(at.exception) == 0
    assert len(at.tabs) == 2

    # Verificar que cambiar entre varias divisas (incluyendo USD, EUR, MXN, TRY, NGN) funciona sin errores
    for curr in ["USD", "EUR", "MXN", "TRY", "NGN"]:
        at.sidebar.selectbox[0].select(curr).run()
        assert len(at.exception) == 0

    assert len(ALL_CURRENCIES) == 42


