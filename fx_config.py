"""
Global configuration for FX Data Analysis (FX-Pulse + News Radar).
Defines monitored currencies, 41-currency news sources, scoring weights,
thresholds, and runtime/API settings.
"""

from __future__ import annotations

import os
from typing import Any, Dict, List

try:
    from dotenv import load_dotenv
    # Cargar variables de entorno desde .env si existe
    load_dotenv()
except ImportError:
    pass

# ---------------------------------------------------------------------------
# 1. Universo de divisas (USD base + 41 divisas monitorizadas)
# ---------------------------------------------------------------------------
G10_CURRENCIES: List[str] = [
    "EUR", "GBP", "JPY", "CHF", "AUD", "CAD", "NZD", "SEK", "NOK", "DKK", "SGD", "HKD",
]

EM_EXOTIC_CURRENCIES: List[str] = [
    "MXN", "BRL", "CNY", "INR", "KRW", "ZAR", "TRY", "PLN", "HUF", "CZK",
    "ILS", "THB", "MYR", "IDR", "PHP", "COP", "CLP", "PEN", "ARS", "UAH",
    "VND", "TWD", "AED", "SAR", "QAR", "KWD", "EGP", "KES", "NGN",
]

MONITORED_CURRENCIES: List[str] = G10_CURRENCIES + EM_EXOTIC_CURRENCIES
ALL_CURRENCIES: List[str] = ["USD"] + MONITORED_CURRENCIES

CURRENCY_NAMES_ES: Dict[str, str] = {
    "USD": "Dólar estadounidense", "EUR": "Euro", "GBP": "Libra esterlina",
    "JPY": "Yen japonés", "CHF": "Franco suizo", "AUD": "Dólar australiano",
    "CAD": "Dólar canadiense", "NZD": "Dólar neozelandés", "SEK": "Corona sueca",
    "NOK": "Corona noruega", "DKK": "Corona danesa", "SGD": "Dólar de Singapur",
    "HKD": "Dólar hongkonés", "MXN": "Peso mexicano", "BRL": "Real brasileño",
    "CNY": "Yuan chino", "INR": "Rupia india", "KRW": "Won surcoreano",
    "ZAR": "Rand sudafricano", "TRY": "Lira turca", "PLN": "Zloty polaco",
    "HUF": "Forinto húngaro", "CZK": "Corona checa", "ILS": "Séquel israelí",
    "THB": "Baht tailandés", "MYR": "Ringgit malasio", "IDR": "Rupia indonesia",
    "PHP": "Peso filipino", "COP": "Peso colombiano", "CLP": "Peso chileno",
    "PEN": "Sol peruano", "ARS": "Peso argentino", "UAH": "Grivna ucraniana",
    "VND": "Dong vietnamita", "TWD": "Dólar taiwanés", "AED": "Dírham EAU",
    "SAR": "Riyal saudí", "QAR": "Riyal catarí", "KWD": "Dinar kuwaití",
    "EGP": "Libra egipcia", "KES": "Chelín keniano", "NGN": "Naira nigeriana",
}

# Pesos aproximados de la canasta SDR del FMI (para comparativa relativa)
SDR_WEIGHTS: Dict[str, float] = {
    "USD": 0.4338,
    "EUR": 0.2931,
    "CNY": 0.1228,
    "JPY": 0.0759,
    "GBP": 0.0744,
}

# ---------------------------------------------------------------------------
# 2. Claves de API y parámetros operacionales
# ---------------------------------------------------------------------------
ALPHA_VANTAGE_API_KEY: str = os.getenv("ALPHA_VANTAGE_API_KEY", "")
FRED_API_KEY: str = os.getenv("FRED_API_KEY", "")
EXCHANGERATE_HOST_API_KEY: str = os.getenv("EXCHANGERATE_HOST_API_KEY", "")
NEWSDATA_API_KEY: str = os.getenv("NEWSDATA_API_KEY", "")
NEWSAPI_KEY: str = os.getenv("NEWSAPI_KEY", "")

# Rutas de datos y logs
BASE_DIR: str = os.path.dirname(os.path.abspath(__file__))
DATA_DIR: str = os.path.join(BASE_DIR, "data")
LOGS_DIR: str = os.path.join(BASE_DIR, "logs")
DB_PATH: str = os.getenv("FXPULSE_DB_PATH", os.path.join(DATA_DIR, "fxpulse.db"))
NEWS_LOG_PATH: str = os.path.join(LOGS_DIR, "fxpulse_news.log")
SAMPLE_NEWS_PATH: str = os.path.join(DATA_DIR, "sample_news.json")
COMBINED_SIGNALS_PATH: str = os.path.join(DATA_DIR, "combined_signals.json")

# Worker 24/7 de ingesta de noticias
NEWS_POLL_INTERVAL_SECONDS: int = int(os.getenv("NEWS_POLL_INTERVAL_SECONDS", "900"))  # 15 min
NEWS_MAX_RETRIES: int = 3
NEWS_REQUEST_TIMEOUT: int = 12
ENABLE_HEAVY_NLP: bool = os.getenv("ENABLE_HEAVY_NLP", "true").lower() == "true"

# ---------------------------------------------------------------------------
# 3. Pesos y umbrales del scoring de Riesgo / Oportunidad (-10 a +10)
# ---------------------------------------------------------------------------
SCORING_WEIGHTS: Dict[str, float] = {
    "w1_sentiment": 0.25,
    "w2_macro_impact": 0.35,
    "w3_confidence": 0.15,
    "w4_mention_freq": 0.15,
    "w5_official_bonus": 0.10,
}

SCORE_THRESHOLDS: Dict[str, float] = {
    "high_risk": -5.0,
    "medium_risk": -2.0,
    "medium_opportunity": 2.0,
    "high_opportunity": 5.0,
}

# Diccionario de palabras clave por categoría macroeconómica (para clasificación e impacto)
MACRO_TOPIC_KEYWORDS: Dict[str, Dict[str, Any]] = {
    "Tipos de interés": {
        "impact": 3,
        "keywords": [
            "interest rate", "rate hike", "rate cut", "central bank", "fomc", "ecb", "boj",
            "boe", "banxico", "copom", "tasa de interés", "tipos de interés", "política monetaria",
            "monetary policy", "hawkish", "dovish", "basis points", "pb", "fed funds",
        ],
    },
    "Inflación": {
        "impact": 2,
        "keywords": [
            "inflation", "cpi", "ppi", "pce", "inflación", "ipc", "precios al consumidor",
            "deflation", "stagflation", "core inflation", "price index",
        ],
    },
    "PIB/Empleo": {
        "impact": 2,
        "keywords": [
            "gdp", "pib", "unemployment", "payroll", "nonfarm", "nfp", "empleo", "desempleo",
            "recession", "recesión", "pmi", "industrial production", "retail sales",
        ],
    },
    "Geopolítica": {
        "impact": 3,
        "keywords": [
            "war", "guerra", "sanctions", "sanciones", "tariff", "arancel", "default",
            "geopolitical", "geopolítica", "conflict", "election", "elecciones", "imf", "fmi",
            "sovereign debt", "crisis", "coup", "embargo",
        ],
    },
    "Energía": {
        "impact": 2,
        "keywords": [
            "oil", "petróleo", "opec", "opep", "natural gas", "gas natural", "brent",
            "wti", "energy shock", "lng", "crude",
        ],
    },
    "Comercio": {
        "impact": 2,
        "keywords": [
            "trade balance", "balanza comercial", "exports", "imports", "exportaciones",
            "current account", "cuenta corriente", "reserves", "reservas internacionales", "fx intervention",
        ],
    },
    "Sector Privado": {
        "impact": 1,
        "keywords": [
            "earnings", "corporate", "banking", "banca", "ipo", "merger", "fintech",
            "credit rating", "moody", "fitch", "s&p",
        ],
    },
}

# ---------------------------------------------------------------------------
# 4. Fuentes de noticias para las 41+ divisas (5-10 por divisa, >=2 oficiales)
# ---------------------------------------------------------------------------
def _src(
    name: str,
    url: str,
    src_type: str = "RSS",
    lang: str = "en",
    priority: int = 1,
    is_official: bool = False,
    is_rumor: bool = False,
) -> Dict[str, Any]:
    """Helper to construct a normalized news source entry."""
    return {
        "name": name,
        "url": url,
        "type": src_type,
        "lang": lang,
        "priority": priority,
        "is_official": is_official,
        "is_rumor": is_rumor,
    }


NEWS_SOURCES: Dict[str, List[Dict[str, Any]]] = {
    "USD": [
        _src("Federal Reserve", "https://www.federalreserve.gov/feeds/press_all.xml", "RSS", "en", 1, True),
        _src("Bureau of Labor Statistics (BLS)", "https://www.bls.gov/feed/bls_latest.rss", "RSS", "en", 1, True),
        _src("US Treasury", "https://home.treasury.gov/news/press-releases", "scrape", "en", 1, True),
        _src("CFTC", "https://www.cftc.gov/PressRoom/PressReleases", "scrape", "en", 2, True),
        _src("Reuters US", "https://www.reuters.com/world/us/", "scrape", "en", 1, False),
        _src("AP Business", "https://apnews.com/hub/business-economy", "scrape", "en", 2, False),
    ],
    "EUR": [
        _src("European Central Bank (ECB)", "https://www.ecb.europa.eu/rss/press.html", "RSS", "en", 1, True),
        _src("Eurostat", "https://ec.europa.eu/eurostat/news/news-releases", "scrape", "en", 1, True),
        _src("Deutsche Bundesbank", "https://www.bundesbank.de/en/press/press-releases", "scrape", "en", 1, True),
        _src("Les Echos", "https://www.lesechos.fr/finance-marches", "scrape", "fr", 2, False),
        _src("Financial Times Europe", "https://www.ft.com/europe", "scrape", "en", 2, False),
        _src("Reuters Europe", "https://www.reuters.com/world/europe/", "scrape", "en", 1, False),
    ],
    "GBP": [
        _src("Bank of England", "https://www.bankofengland.co.uk/rss/news", "RSS", "en", 1, True),
        _src("ONS UK", "https://www.ons.gov.uk/economy", "scrape", "en", 1, True),
        _src("HM Treasury", "https://www.gov.uk/government/organisations/hm-treasury.atom", "RSS", "en", 1, True),
        _src("FT UK Business", "https://www.ft.com/uk-business", "scrape", "en", 2, False),
        _src("The Guardian Business", "https://www.theguardian.com/uk/business/rss", "RSS", "en", 2, False),
    ],
    "JPY": [
        _src("Bank of Japan", "https://www.boj.or.jp/en/rss/whatsnew.xml", "RSS", "en", 1, True),
        _src("METI Japan", "https://www.meti.go.jp/english/press/index.html", "scrape", "en", 1, True),
        _src("FSA Japan", "https://www.fsa.go.jp/en/news/index.html", "scrape", "en", 2, True),
        _src("Nikkei Asia", "https://asia.nikkei.com/Economy", "scrape", "en", 2, False),
        _src("Reuters Japan", "https://www.reuters.com/world/japan/", "scrape", "en", 1, False),
    ],
    "CHF": [
        _src("Swiss National Bank (SNB)", "https://www.snb.ch/en/iabout/pub/rss", "RSS", "en", 1, True),
        _src("Swiss Federal Statistical Office", "https://www.bfs.admin.ch/bfs/en/home.html", "scrape", "en", 1, True),
        _src("SECO Switzerland", "https://www.seco.admin.ch/seco/en/home.html", "scrape", "en", 2, True),
        _src("Finanzen.ch", "https://www.finanzen.ch/nachrichten", "scrape", "de", 2, False),
        _src("Reuters Switzerland", "https://www.reuters.com/world/europe/switzerland/", "scrape", "en", 1, False),
    ],
    "AUD": [
        _src("Reserve Bank of Australia (RBA)", "https://www.rba.gov.au/rss/rss-cb-media-releases.xml", "RSS", "en", 1, True),
        _src("Australian Bureau of Statistics", "https://www.abs.gov.au/media-centre/media-releases", "scrape", "en", 1, True),
        _src("Australian Treasury", "https://treasury.gov.au/news", "scrape", "en", 2, True),
        _src("AFR Markets", "https://www.afr.com/markets", "scrape", "en", 2, False),
        _src("Reuters Australia", "https://www.reuters.com/world/asia-pacific/australia/", "scrape", "en", 1, False),
    ],
    "CAD": [
        _src("Bank of Canada", "https://www.bankofcanada.ca/content_type/press-releases/feed/", "RSS", "en", 1, True),
        _src("Statistics Canada", "https://www.statcan.gc.ca/en/start", "scrape", "en", 1, True),
        _src("Department of Finance Canada", "https://www.canada.ca/en/department-finance/news.html", "scrape", "en", 2, True),
        _src("Globe and Mail Business", "https://www.theglobeandmail.com/business/", "scrape", "en", 2, False),
        _src("Financial Post", "https://financialpost.com/category/news/economy/feed/", "RSS", "en", 2, False),
    ],
    "NZD": [
        _src("Reserve Bank of New Zealand (RBNZ)", "https://www.rbnz.govt.nz/news-and-events/news", "scrape", "en", 1, True),
        _src("Stats NZ", "https://www.stats.govt.nz/news/", "scrape", "en", 1, True),
        _src("NZ Treasury", "https://www.treasury.govt.nz/news-and-events", "scrape", "en", 2, True),
        _src("NZ Herald Business", "https://www.nzherald.co.nz/business/", "scrape", "en", 2, False),
        _src("Interest.co.nz", "https://www.interest.co.nz/rss.xml", "RSS", "en", 2, False),
    ],
    "SEK": [
        _src("Sveriges Riksbank", "https://www.riksbank.se/en-gb/press-and-published/notices-and-press-releases/rss/", "RSS", "en", 1, True),
        _src("Statistics Sweden (SCB)", "https://www.scb.se/en/About-us/news-and-press-releases/", "scrape", "en", 1, True),
        _src("Swedish Ministry of Finance", "https://www.government.se/government-of-sweden/ministry-of-finance/", "scrape", "en", 2, True),
        _src("Dagens Industri", "https://www.di.se/", "scrape", "en", 2, False),
        _src("Reuters Nordics", "https://www.reuters.com/world/europe/", "scrape", "en", 2, False),
    ],
    "NOK": [
        _src("Norges Bank", "https://www.norges-bank.no/en/news-events/news-publications/News-items/", "scrape", "en", 1, True),
        _src("Statistics Norway (SSB)", "https://www.ssb.no/en/omssb/aktuelt", "scrape", "en", 1, True),
        _src("Norwegian Ministry of Finance", "https://www.regjeringen.no/en/dep/fin/id216/", "scrape", "en", 2, True),
        _src("Dagens Naeringsliv", "https://www.dn.no/", "scrape", "en", 2, False),
        _src("E24 Norway", "https://e24.no/", "scrape", "en", 2, False),
    ],
    "DKK": [
        _src("Danmarks Nationalbank", "https://www.nationalbanken.dk/en/news-and-knowledge", "scrape", "en", 1, True),
        _src("Statistics Denmark", "https://www.dst.dk/en/presse", "scrape", "en", 1, True),
        _src("Danish Ministry of Finance", "https://en.fm.dk/news/", "scrape", "en", 2, True),
        _src("Borsen", "https://borsen.dk/", "scrape", "en", 2, False),
        _src("Reuters Europe", "https://www.reuters.com/world/europe/", "scrape", "en", 2, False),
    ],
    "SGD": [
        _src("Monetary Authority of Singapore (MAS)", "https://www.mas.gov.sg/news", "scrape", "en", 1, True),
        _src("SingStat", "https://www.singstat.gov.sg/whats-new", "scrape", "en", 1, True),
        _src("MTI Singapore", "https://www.mti.gov.sg/Newsroom", "scrape", "en", 2, True),
        _src("The Business Times SG", "https://www.businesstimes.com.sg/singapore", "scrape", "en", 2, False),
        _src("CNA Business", "https://www.channelnewsasia.com/api/v1/rss-outbound-feed?_format=xml&category=6936", "RSS", "en", 2, False),
    ],
    "HKD": [
        _src("Hong Kong Monetary Authority (HKMA)", "https://www.hkma.gov.hk/eng/other-information/rss/rss_press-release.xml", "RSS", "en", 1, True),
        _src("Census and Statistics Dept HK", "https://www.censtatd.gov.hk/en/press_release.html", "scrape", "en", 1, True),
        _src("HK Financial Secretary", "https://www.fso.gov.hk/eng/press/press.html", "scrape", "en", 2, True),
        _src("SCMP Economy", "https://www.scmp.com/rss/91/feed", "RSS", "en", 2, False),
        _src("HKEX News", "https://www.hkex.com.hk/News/News-Release", "scrape", "en", 2, False),
    ],
    "MXN": [
        _src("Banco de México (Banxico)", "https://www.banxico.org.mx/rsscb/rss?BM=1", "RSS", "es", 1, True),
        _src("INEGI", "https://www.inegi.org.mx/servicios/rss/rss_noticias.xml", "RSS", "es", 1, True),
        _src("SHCP México", "https://www.gob.mx/shcp/prensa", "scrape", "es", 1, True),
        _src("El Economista MX", "https://www.eleconomista.com.mx/rss/economia", "RSS", "es", 2, False),
        _src("Forbes México Economía", "https://www.forbes.com.mx/economia/", "scrape", "es", 2, False),
    ],
    "BRL": [
        _src("Banco Central do Brasil (BCB)", "https://www.bcb.gov.br/api/feed/sitebcb/sitefeeds/noticias", "RSS", "pt", 1, True),
        _src("IBGE", "https://agenciadenoticias.ibge.gov.br/agencia-noticias.html", "scrape", "pt", 1, True),
        _src("Ministério da Fazenda", "https://www.gov.br/fazenda/pt-br/assuntos/noticias", "scrape", "pt", 1, True),
        _src("Valor Econômico", "https://valor.globo.com/financas/", "scrape", "pt", 2, False),
        _src("InfoMoney Mercados", "https://www.infomoney.com.br/mercados/feed/", "RSS", "pt", 2, False),
    ],
    "CNY": [
        _src("People's Bank of China (PBOC)", "http://www.pbc.gov.cn/en/3688110/3688172/index.html", "scrape", "en", 1, True),
        _src("National Bureau of Statistics (NBS)", "https://www.stats.gov.cn/english/PressRelease/", "scrape", "en", 1, True),
        _src("SAFE China", "https://www.safe.gov.cn/en/", "scrape", "en", 2, True),
        _src("Caixin Global", "https://www.caixinglobal.com/finance/", "scrape", "en", 2, False),
        _src("Reuters China", "https://www.reuters.com/world/china/", "scrape", "en", 1, False),
    ],
    "INR": [
        _src("Reserve Bank of India (RBI)", "https://www.rbi.org.in/scripts/bs_viewcontent.aspx?Id=2009", "scrape", "en", 1, True),
        _src("Ministry of Finance India", "https://www.indiabudget.gov.in/", "scrape", "en", 1, True),
        _src("MOSPI India", "https://www.mospi.gov.in/press-release", "scrape", "en", 2, True),
        _src("Business Standard", "https://www.business-standard.com/rss/economy-102.rss", "RSS", "en", 2, False),
        _src("Reuters India", "https://www.reuters.com/world/india/", "scrape", "en", 1, False),
    ],
    "KRW": [
        _src("Bank of Korea (BOK)", "https://www.bok.or.kr/eng/main/main.do", "scrape", "en", 1, True),
        _src("Statistics Korea (KOSTAT)", "https://kostat.go.kr/ansk/", "scrape", "en", 1, True),
        _src("MOEF Korea", "https://english.moef.go.kr/", "scrape", "en", 2, True),
        _src("Yonhap Economy", "https://en.yna.co.kr/RSS/economy.xml", "RSS", "en", 2, False),
        _src("Korea Herald Business", "https://www.koreaherald.com/Business", "scrape", "en", 2, False),
    ],
    "ZAR": [
        _src("South African Reserve Bank (SARB)", "https://www.resbank.co.za/en/home/publications/statements", "scrape", "en", 1, True),
        _src("Stats SA", "https://www.statssa.gov.za/", "scrape", "en", 1, True),
        _src("National Treasury SA", "https://www.treasury.gov.za/comm_media/press/", "scrape", "en", 2, True),
        _src("BusinessDay SA", "https://www.businesslive.co.za/bd/", "scrape", "en", 2, False),
        _src("Moneyweb", "https://www.moneyweb.co.za/feed/", "RSS", "en", 2, False),
    ],
    "TRY": [
        _src("CBRT (TCMB)", "https://www.tcmb.gov.tr/wps/wcm/connect/en/tcmb+en/main+menu/announcements/press+releases", "scrape", "en", 1, True),
        _src("TurkStat (TUIK)", "https://data.tuik.gov.tr/", "scrape", "en", 1, True),
        _src("Ministry of Treasury and Finance TR", "https://en.hmb.gov.tr/", "scrape", "en", 2, True),
        _src("Daily Sabah Business", "https://www.dailysabah.com/rssFeed/12", "RSS", "en", 2, False),
        _src("Reuters Turkey", "https://www.reuters.com/world/middle-east/turkey/", "scrape", "en", 1, False),
    ],
    "PLN": [
        _src("Narodowy Bank Polski (NBP)", "https://nbp.pl/en/news/", "scrape", "en", 1, True),
        _src("Statistics Poland (GUS)", "https://stat.gov.pl/en/", "scrape", "en", 1, True),
        _src("Polish Ministry of Finance", "https://www.gov.pl/web/finance", "scrape", "en", 2, True),
        _src("Puls Biznesu", "https://www.pb.pl/", "scrape", "en", 2, False),
        _src("Notes from Poland Economy", "https://notesfrompoland.com/category/economy/feed/", "RSS", "en", 2, False),
    ],
    "HUF": [
        _src("Magyar Nemzeti Bank (MNB)", "https://www.mnb.hu/en/pressroom", "scrape", "en", 1, True),
        _src("Hungarian Central Statistical Office", "https://www.ksh.hu/?lang=en", "scrape", "en", 1, True),
        _src("Hungary Ministry of Finance", "https://kormany.hu/en", "scrape", "en", 2, True),
        _src("Portfolio.hu", "https://www.portfolio.hu/en", "scrape", "en", 2, False),
        _src("Budapest Business Journal", "https://bbj.hu/feed", "RSS", "en", 2, False),
    ],
    "CZK": [
        _src("Czech National Bank (CNB)", "https://www.cnb.cz/en/cnb-news/press-releases/", "scrape", "en", 1, True),
        _src("Czech Statistical Office", "https://www.czso.cz/csu/czso/home", "scrape", "en", 1, True),
        _src("Czech Ministry of Finance", "https://www.mfcr.cz/en/news", "scrape", "en", 2, True),
        _src("Expats.cz Business", "https://www.expats.cz/czech-news/category/business", "scrape", "en", 2, False),
        _src("Reuters Europe", "https://www.reuters.com/world/europe/", "scrape", "en", 2, False),
    ],
    "ILS": [
        _src("Bank of Israel", "https://www.boi.org.il/en/communication-and-publications/press-releases/", "scrape", "en", 1, True),
        _src("Israel Central Bureau of Statistics", "https://www.cbs.gov.il/en/Pages/default.aspx", "scrape", "en", 1, True),
        _src("Israel Ministry of Finance", "https://www.gov.il/en/departments/ministry_of_finance", "scrape", "en", 2, True),
        _src("Globes English", "https://en.globes.co.il/en/rss/rss.xml", "RSS", "en", 2, False),
        _src("Calcalist Tech/Econ", "https://www.calcalistech.com/", "scrape", "en", 2, False),
    ],
    "THB": [
        _src("Bank of Thailand (BOT)", "https://www.bot.or.th/en/news-and-media/news.html", "scrape", "en", 1, True),
        _src("NESDC Thailand", "https://www.nesdc.go.th/nesdb_en/main.php?filename=index", "scrape", "en", 1, True),
        _src("Thailand Ministry of Finance", "https://www.mof.go.th/en/", "scrape", "en", 2, True),
        _src("Bangkok Post Business", "https://www.bangkokpost.com/rss/data/business.xml", "RSS", "en", 2, False),
        _src("The Nation Thailand", "https://www.nationthailand.com/business", "scrape", "en", 2, False),
    ],
    "MYR": [
        _src("Bank Negara Malaysia (BNM)", "https://www.bnm.gov.my/press-releases", "scrape", "en", 1, True),
        _src("DOSM Malaysia", "https://www.dosm.gov.my/", "scrape", "en", 1, True),
        _src("Ministry of Finance Malaysia", "https://www.mof.gov.my/portal/en/news/press-release", "scrape", "en", 2, True),
        _src("The Edge Malaysia", "https://theedgemalaysia.com/", "scrape", "en", 2, False),
        _src("The Star Business", "https://www.thestar.com.my/business", "scrape", "en", 2, False),
    ],
    "IDR": [
        _src("Bank Indonesia (BI)", "https://www.bi.go.id/en/publikasi/ruang-media/news-release/Default.aspx", "scrape", "en", 1, True),
        _src("BPS Statistics Indonesia", "https://www.bps.go.id/en", "scrape", "en", 1, True),
        _src("Ministry of Finance Indonesia", "https://www.kemenkeu.go.id/en/home", "scrape", "en", 2, True),
        _src("Jakarta Post Business", "https://www.thejakartapost.com/business", "scrape", "en", 2, False),
        _src("Reuters Asia", "https://www.reuters.com/world/asia-pacific/", "scrape", "en", 2, False),
    ],
    "PHP": [
        _src("Bangko Sentral ng Pilipinas (BSP)", "https://www.bsp.gov.ph/SitePages/MediaAndResearch/MediaDisp.aspx", "scrape", "en", 1, True),
        _src("Philippine Statistics Authority", "https://psa.gov.ph/", "scrape", "en", 1, True),
        _src("DOF Philippines", "https://www.dof.gov.ph/", "scrape", "en", 2, True),
        _src("BusinessWorld PH", "https://www.bworldonline.com/feed/", "RSS", "en", 2, False),
        _src("Inquirer Business", "https://business.inquirer.net/feed", "RSS", "en", 2, False),
    ],
    "COP": [
        _src("Banco de la República (BanRep)", "https://www.banrep.gov.co/es/noticias", "scrape", "es", 1, True),
        _src("DANE Colombia", "https://www.dane.gov.co/", "scrape", "es", 1, True),
        _src("MinHacienda Colombia", "https://www.minhacienda.gov.co/", "scrape", "es", 2, True),
        _src("La República CO", "https://www.larepublica.co/economia", "scrape", "es", 2, False),
        _src("Portafolio CO", "https://www.portafolio.co/rss/economia", "RSS", "es", 2, False),
    ],
    "CLP": [
        _src("Banco Central de Chile", "https://www.bcentral.cl/web/banco-central/noticias", "scrape", "es", 1, True),
        _src("INE Chile", "https://www.ine.gob.cl/prensa", "scrape", "es", 1, True),
        _src("Ministerio de Hacienda CL", "https://www.hacienda.cl/noticias-y-eventos", "scrape", "es", 2, True),
        _src("Diario Financiero", "https://www.df.cl/", "scrape", "es", 2, False),
        _src("Pulso La Tercera", "https://www.latercera.com/pulso/", "scrape", "es", 2, False),
    ],
    "PEN": [
        _src("BCRP Perú", "https://www.bcrp.gob.pe/notas-informativas.html", "scrape", "es", 1, True),
        _src("INEI Perú", "https://www.gob.pe/inei", "scrape", "es", 1, True),
        _src("MEF Perú", "https://www.gob.pe/mef", "scrape", "es", 2, True),
        _src("Gestión Perú", "https://gestion.pe/economia/", "scrape", "es", 2, False),
        _src("El Comercio Economía", "https://elcomercio.pe/economia/", "scrape", "es", 2, False),
    ],
    "ARS": [
        _src("BCRA Argentina", "https://www.bcra.gob.ar/Noticias/Noticias.asp", "scrape", "es", 1, True),
        _src("INDEC Argentina", "https://www.indec.gob.ar/", "scrape", "es", 1, True),
        _src("Ministerio de Economía AR", "https://www.argentina.gob.ar/economia", "scrape", "es", 2, True),
        _src("Ámbito Financiero", "https://www.ambito.com/rss/pages/economia.xml", "RSS", "es", 2, False),
        _src("El Cronista", "https://www.cronista.com/files/rss/economia-politica.xml", "RSS", "es", 2, False),
    ],
    "UAH": [
        _src("National Bank of Ukraine (NBU)", "https://bank.gov.ua/en/news/all", "scrape", "en", 1, True),
        _src("State Statistics Service UA", "https://www.ukrstat.gov.ua/", "scrape", "en", 1, True),
        _src("Ministry of Finance Ukraine", "https://mof.gov.ua/en/news", "scrape", "en", 2, True),
        _src("Kyiv Independent Business", "https://kyivindependent.com/tag/economy/", "scrape", "en", 2, False),
        _src("Reuters Europe", "https://www.reuters.com/world/europe/", "scrape", "en", 2, False),
    ],
    "VND": [
        _src("State Bank of Vietnam (SBV)", "https://www.sbv.gov.vn/webcenter/portal/en/home/sbv/news", "scrape", "en", 1, True),
        _src("General Statistics Office VN", "https://www.gso.gov.vn/en/homepage/", "scrape", "en", 1, True),
        _src("Vietnam Ministry of Finance", "https://mof.gov.vn/webcenter/portal/btcen", "scrape", "en", 2, True),
        _src("VnExpress Economy", "https://e.vnexpress.net/rss/business.rss", "RSS", "en", 2, False),
        _src("Vietnam Briefing", "https://www.vietnam-briefing.com/news/feed/", "RSS", "en", 2, False),
    ],
    "TWD": [
        _src("Central Bank of ROC (Taiwan)", "https://www.cbc.gov.tw/en/lp-443-2.html", "scrape", "en", 1, True),
        _src("DGBAS Taiwan", "https://eng.stat.gov.tw/", "scrape", "en", 1, True),
        _src("Ministry of Finance Taiwan", "https://www.mof.gov.tw/Eng", "scrape", "en", 2, True),
        _src("Focus Taiwan Economy", "https://focustaiwan.tw/business", "scrape", "en", 2, False),
        _src("Taipei Times Business", "https://www.taipeitimes.com/News/biz", "scrape", "en", 2, False),
    ],
    "AED": [
        _src("Central Bank of the UAE (CBUAE)", "https://www.centralbank.ae/en/news-and-publications/news-and-insights/", "scrape", "en", 1, True),
        _src("FCSC UAE", "https://fcsc.gov.ae/en-us/", "scrape", "en", 1, True),
        _src("UAE Ministry of Finance", "https://mof.gov.ae/news/", "scrape", "en", 2, True),
        _src("Gulf News Business", "https://gulfnews.com/business", "scrape", "en", 2, False),
        _src("Zawya UAE", "https://www.zawya.com/en/economy", "scrape", "en", 2, False),
    ],
    "SAR": [
        _src("Saudi Central Bank (SAMA)", "https://www.sama.gov.sa/en-us/News/Pages/allnews.aspx", "scrape", "en", 1, True),
        _src("GASTAT Saudi Arabia", "https://www.stats.gov.sa/en", "scrape", "en", 1, True),
        _src("Saudi Ministry of Finance", "https://www.mof.gov.sa/en/MediaCenter/news/Pages/default.aspx", "scrape", "en", 2, True),
        _src("Arab News Economy", "https://www.arabnews.com/economy/rss.xml", "RSS", "en", 2, False),
        _src("Argaam", "https://www.argaam.com/en", "scrape", "en", 2, False),
    ],
    "QAR": [
        _src("Qatar Central Bank (QCB)", "https://www.qcb.gov.qa/English/News/Pages/default.aspx", "scrape", "en", 1, True),
        _src("PSA Qatar", "https://www.psa.gov.qa/en/Pages/default.aspx", "scrape", "en", 1, True),
        _src("Qatar Ministry of Finance", "https://www.mof.gov.qa/en/Pages/default.aspx", "scrape", "en", 2, True),
        _src("Gulf Times Business", "https://www.gulf-times.com/business", "scrape", "en", 2, False),
        _src("Zawya MENA", "https://www.zawya.com/en/economy", "scrape", "en", 2, False),
    ],
    "KWD": [
        _src("Central Bank of Kuwait (CBK)", "https://www.cbk.gov.kw/en/cbk-news/announcements-and-press-releases", "scrape", "en", 1, True),
        _src("CSB Kuwait", "https://www.csb.gov.kw/Default_EN", "scrape", "en", 1, True),
        _src("Kuwait Ministry of Finance", "https://www.mof.gov.kw/", "scrape", "en", 2, True),
        _src("Kuwait Times Business", "https://kuwaittimes.com/business/", "scrape", "en", 2, False),
        _src("Zawya Kuwait", "https://www.zawya.com/en/economy", "scrape", "en", 2, False),
    ],
    "EGP": [
        _src("Central Bank of Egypt (CBE)", "https://www.cbe.org.eg/en/news-publications/news", "scrape", "en", 1, True),
        _src("CAPMAS Egypt", "https://www.capmas.gov.eg/", "scrape", "en", 1, True),
        _src("Egyptian Ministry of Finance", "https://mof.gov.eg/en", "scrape", "en", 2, True),
        _src("Enterprise Egypt", "https://enterprise.news/egypt/en", "scrape", "en", 2, False),
        _src("Ahram Online Economy", "https://english.ahram.org.eg/News/3/Business.aspx", "scrape", "en", 2, False),
    ],
    "KES": [
        _src("Central Bank of Kenya (CBK)", "https://www.centralbank.go.ke/press-releases/", "scrape", "en", 1, True),
        _src("KNBS Kenya", "https://www.knbs.or.ke/", "scrape", "en", 1, True),
        _src("National Treasury Kenya", "https://www.treasury.go.ke/", "scrape", "en", 2, True),
        _src("Business Daily Africa", "https://www.businessdailyafrica.com/bd/economy", "scrape", "en", 2, False),
        _src("Reuters Africa", "https://www.reuters.com/world/africa/", "scrape", "en", 2, False),
    ],
    "NGN": [
        _src("Central Bank of Nigeria (CBN)", "https://www.cbn.gov.ng/Out/pressrelease/", "scrape", "en", 1, True),
        _src("NBS Nigeria", "https://nigerianstat.gov.ng/", "scrape", "en", 1, True),
        _src("Federal Ministry of Finance NG", "https://finance.gov.ng/", "scrape", "en", 2, True),
        _src("Nairametrics", "https://nairametrics.com/feed/", "RSS", "en", 2, False),
        _src("BusinessDay Nigeria", "https://businessday.ng/feed/", "RSS", "en", 2, False),
    ],
}
