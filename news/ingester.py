"""
24/7 News Ingester worker for FX Data Analysis.
Polls RSS feeds, JSON APIs, and web pages with exponential backoff,
SHA-256 deduplication, and SQLite persistence.
"""

from __future__ import annotations

import calendar
import json
import logging
import os
import threading
import time
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from logging.handlers import RotatingFileHandler
from typing import Any, Callable, Dict, List, Optional

import feedparser
import requests
from bs4 import BeautifulSoup

from fx_config import (
    LOGS_DIR,
    NEWS_LOG_PATH,
    NEWS_MAX_RETRIES,
    NEWS_POLL_INTERVAL_SECONDS,
    NEWS_REQUEST_TIMEOUT,
    NEWS_SOURCES,
    SAMPLE_NEWS_PATH,
)
from news.fact_check import evaluate_confidence
from news.scorer import NewsScorer
from news.store import NewsStore, compute_article_id

def _parse_entry_datetime(entry: Any) -> str:
    """Extracts real UTC ISO-8601 publication timestamp from an RSS/API entry."""
    parsed_struct = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed_struct:
        try:
            ts = calendar.timegm(parsed_struct)
            return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
        except Exception:
            pass
    raw_date = entry.get("published") or entry.get("updated") or entry.get("pubDate")
    if raw_date:
        try:
            dt = parsedate_to_datetime(str(raw_date))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc).isoformat()
        except Exception:
            pass
    return datetime.now(timezone.utc).isoformat()
# Configurar logger dedicado a archivo fxpulse_news.log
os.makedirs(LOGS_DIR, exist_ok=True)
news_logger = logging.getLogger("FXPulseNews")
if not news_logger.handlers:
    news_logger.setLevel(logging.INFO)
    _fh = RotatingFileHandler(NEWS_LOG_PATH, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8")
    _fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    news_logger.addHandler(_fh)


class NewsIngester:
    """Background 24/7 news ingestion and scoring worker."""

    def __init__(
        self,
        store: Optional[NewsStore] = None,
        scorer: Optional[NewsScorer] = None,
        poll_interval_seconds: int = NEWS_POLL_INTERVAL_SECONDS,
        warning_callback: Optional[Callable[[str], None]] = None,
    ):
        self.store = store or NewsStore()
        self.scorer = scorer or NewsScorer()
        self.poll_interval_seconds = poll_interval_seconds
        self.warning_callback = warning_callback
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.failed_sources: List[str] = []

    def load_sample_news(self, path: str = SAMPLE_NEWS_PATH) -> int:
        """Loads sample_news.json into SQLite for demo/offline mode."""
        if not os.path.exists(path):
            return 0
        with open(path, "r", encoding="utf-8") as f:
            items = json.load(f)

        inserted = 0
        now = datetime.now(timezone.utc)
        for item in items:
            pub_dt = now - timedelta(hours=float(item.get("hours_ago", 2.0)))
            article = {
                "currency_code": item["currency_code"],
                "source_name": item["source_name"],
                "source_url": item["source_url"],
                "headline": item["headline"],
                "summary": item.get("summary", ""),
                "published_at": pub_dt.isoformat(),
                "fetched_at": now.isoformat(),
                "lang": item.get("lang", "en"),
                "is_official": bool(item.get("is_official", False)),
                "is_rumor": bool(item.get("is_rumor", False)),
                "raw_url": item["raw_url"],
            }
            self._process_and_store_article(article)
            inserted += 1
        news_logger.info("Cargadas %d noticias demo desde %s", inserted, path)
        return inserted

    def _process_and_store_article(self, article: Dict[str, Any]) -> None:
        """Deduplicates, fact-checks, scores, and persists a single article."""
        article_id = compute_article_id(article["headline"], article["raw_url"])
        if self.store.article_exists(article_id):
            return

        recent = self.store.get_recent_articles_for_currency(article["currency_code"], hours=4)
        confidence, corrob = evaluate_confidence(
            headline=article["headline"],
            source_name=article["source_name"],
            is_official=bool(article.get("is_official")),
            is_rumor=bool(article.get("is_rumor")),
            recent_articles=recent,
        )
        mentions_6h = self.store.count_mentions_last_hours(article["currency_code"], hours=6) + 1
        score = self.scorer.score_article(
            headline=article["headline"],
            summary=article.get("summary", ""),
            confidence_score=confidence,
            corroborating_sources=corrob,
            mentions_6h=mentions_6h,
            is_official=bool(article.get("is_official")),
        )
        article["id"] = article_id
        self.store.upsert_article_with_score(article, score)

    def _fetch_with_retry(self, source: Dict[str, Any]) -> List[Dict[str, str]]:
        """Fetches headlines from RSS, JSON API, or HTML scrape with exponential backoff."""
        url = source["url"]
        src_type = source.get("type", "RSS")

        for attempt in range(NEWS_MAX_RETRIES):
            try:
                headers = {
                    "User-Agent": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/125.0.0.0 Safari/537.36"
                    ),
                    "Accept": "application/rss+xml, application/xml, text/xml, text/html;q=0.9, */*;q=0.8",
                    "Accept-Language": "en-US,en;q=0.9,es;q=0.8",
                }
                resp = requests.get(url, headers=headers, timeout=NEWS_REQUEST_TIMEOUT)
                resp.raise_for_status()

                entries: List[Dict[str, str]] = []
                if src_type == "RSS":
                    feed = feedparser.parse(resp.content)
                    for e in feed.entries[:8]:
                        entries.append({
                            "headline": str(e.get("title", "")).strip(),
                            "summary": BeautifulSoup(str(e.get("summary", "")), "html.parser").get_text(" ", strip=True)[:400],
                            "raw_url": str(e.get("link", url)).strip(),
                            "published_at": _parse_entry_datetime(e),
                        })
                elif src_type == "API":
                    data = resp.json()
                    for item in (data.get("articles") or data.get("results") or [])[:8]:
                        entries.append({
                            "headline": str(item.get("title", "")).strip(),
                            "summary": str(item.get("description", ""))[:400],
                            "raw_url": str(item.get("url") or item.get("link") or url),
                            "published_at": datetime.now(timezone.utc).isoformat(),
                        })
                else:
                    # Scrape ligero con BeautifulSoup (y newspaper3k opcional si se requiere cuerpo completo)
                    soup = BeautifulSoup(resp.text, "html.parser")
                    for tag in soup.select("h1 a, h2 a, h3 a, article a")[:8]:
                        title = tag.get_text(" ", strip=True)
                        href = tag.get("href", url)
                        if len(title) >= 20:
                            if href.startswith("/"):
                                from urllib.parse import urljoin
                                href = urljoin(url, href)
                            entries.append({
                                "headline": title,
                                "summary": "",
                                "raw_url": href,
                                "published_at": datetime.now(timezone.utc).isoformat(),
                            })
                return [e for e in entries if e["headline"]]
            except Exception as exc:
                if attempt == NEWS_MAX_RETRIES - 1:
                    raise exc
                time.sleep(1.5 * (2 ** attempt))
        return []

    def poll_once(self, currencies: Optional[List[str]] = None) -> int:
        """Executes a single polling pass over configured currencies."""
        targets = currencies or list(NEWS_SOURCES.keys())
        self.failed_sources.clear()
        total_new = 0

        for curr in targets:
            curr_new = 0
            for src in NEWS_SOURCES.get(curr, []):
                if self._stop_event.is_set():
                    return total_new
                try:
                    items = self._fetch_with_retry(src)
                    for item in items:
                        article = {
                            "currency_code": curr,
                            "source_name": src["name"],
                            "source_url": src["url"],
                            "headline": item["headline"],
                            "summary": item["summary"],
                            "published_at": item["published_at"],
                            "fetched_at": datetime.now(timezone.utc).isoformat(),
                            "lang": src.get("lang", "en"),
                            "is_official": src.get("is_official", False),
                            "is_rumor": src.get("is_rumor", False),
                            "raw_url": item["raw_url"],
                        }
                        self._process_and_store_article(article)
                        total_new += 1
                        curr_new += 1
                except Exception as exc:
                    msg = f"Fuente caída ({curr} - {src['name']}): {exc}"
                    self.failed_sources.append(msg)
                    news_logger.warning(msg)
                    if self.warning_callback:
                        self.warning_callback(msg)

            # Fallback RSS en vivo (Google News RSS) si las fuentes directas fallaron o no devolvieron nada
            if curr_new == 0 and not self._stop_event.is_set():
                fallback_src = {
                    "name": f"Google News ({curr})",
                    "url": (
                        f"https://news.google.com/rss/search?q={curr}+currency+OR+"
                        "central+bank+OR+inflation&hl=en-US&gl=US&ceid=US:en"
                    ),
                    "type": "RSS",
                    "lang": "en",
                    "is_official": False,
                    "is_rumor": False,
                }
                try:
                    for item in self._fetch_with_retry(fallback_src):
                        article = {
                            "currency_code": curr,
                            "source_name": fallback_src["name"],
                            "source_url": fallback_src["url"],
                            "headline": item["headline"],
                            "summary": item["summary"],
                            "published_at": item["published_at"],
                            "fetched_at": datetime.now(timezone.utc).isoformat(),
                            "lang": "en",
                            "is_official": False,
                            "is_rumor": False,
                            "raw_url": item["raw_url"],
                        }
                        self._process_and_store_article(article)
                        total_new += 1
                except Exception as exc:
                    msg = f"Fallback RSS falló ({curr}): {exc}"
                    self.failed_sources.append(msg)
                    news_logger.warning(msg)

        news_logger.info("Ciclo de ingesta completado. Artículos procesados: %d", total_new)
        return total_new

    def start_background(self, currencies: Optional[List[str]] = None) -> None:
        """Starts the 24/7 daemon thread inside the Streamlit process."""
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()

        def _loop() -> None:
            while not self._stop_event.is_set():
                self.poll_once(currencies=currencies)
                self._stop_event.wait(self.poll_interval_seconds)

        self._thread = threading.Thread(target=_loop, name="NewsRadarWorker", daemon=True)
        self._thread.start()
        news_logger.info("Worker 24/7 NewsRadarWorker iniciado (intervalo=%ds).", self.poll_interval_seconds)

    def stop(self) -> None:
        """Signals the background worker thread to stop."""
        self._stop_event.set()
