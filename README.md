# FX Data Analysis — FX-Pulse + News Radar 💱📡

Terminal cuantitativa de divisas globales (**41+ divisas** contra USD, EUR y canasta SDR del FMI) integrada con un módulo **News Radar 24/7** para scoring de riesgo y oportunidad de inversión por divisa.

Forma parte del ecosistema de 3 repositorios:
1. **[fx-pulse](https://github.com/jhancarlosperezcasanova-ctrl/fx-pulse)**: Motor cuantitativo base (10 métricas financieras y ranking direccional).
2. **[FX-Data-Analysis](https://github.com/jhancarlosperezcasanova-ctrl/FX-Data-Analysis)** *(este repositorio)*: Terminal unificada FX + **News Radar 24/7** con NLP multilingüe, fact-checking multi-fuente y exportador de señales combinadas (`data/combined_signals.json`).
3. **[fx-pulse-cloud-agent](https://github.com/jhancarlosperezcasanova-ctrl/fx-pulse-cloud-agent)**: Worker ejecutor en la nube para Pepperstone (cTrader Open API) que consume las señales combinadas y bloquea operaciones si News Radar detecta **RIESGO ALTO**.

---

## 🌟 Características Principales

- **41 Divisas Monitorizadas**: G10/Desarrolladas (EUR, GBP, JPY, CHF, AUD, CAD, NZD, SEK, NOK, DKK, SGD, HKD) y Emergentes/Exóticas (MXN, BRL, CNY, INR, KRW, ZAR, TRY, PLN, HUF, CZK, ILS, THB, MYR, IDR, PHP, COP, CLP, PEN, ARS, UAH, VND, TWD, AED, SAR, QAR, KWD, EGP, KES, NGN).
- **10 Métricas Cuantitativas Avanzadas**: Retornos acumulados (7d–5y), volatilidad anualizada ($\sigma\sqrt{252}$), Máximo Drawdown y recuperación, Momentum (20d/60d/120d), Correlación cruzada y vs DXY, Ratio de Sharpe dinámico ($R_f$ Fed Funds), Skewness/Kurtosis, comparativa USD/EUR/SDR, REER y Semáforo de régimen (🟢/🟡/🔴).
- **News Radar 24/7**:
  - 5–10 fuentes por divisa (mínimo 2 oficiales/gubernamentales por moneda).
  - Worker en hilo demonio con polling cada 15 min, deduplicación SHA-256 y backoff exponencial.
  - Sentimiento multilingüe (`nlptown/bert-base-multilingual-uncased-sentiment` + `vaderSentiment`), clasificación de impacto macro (0–3), fact-checking multi-fuente (4h) y Score Riesgo/Oportunidad (`-10` a `+10`).

---

## 🛠️ Instalación Local

```bash
git clone https://github.com/jhancarlosperezcasanova-ctrl/FX-Data-Analysis.git
cd FX-Data-Analysis
python -m venv .venv
# Windows: .venv\Scripts\activate | Linux/macOS: source .venv/bin/activate
make install
```

### Configuración de API Keys (Opcional)
```bash
cp .env.example .env
```
Edita `.env` con tus claves (`ALPHA_VANTAGE_API_KEY`, `FRED_API_KEY`, `EXCHANGERATE_HOST_API_KEY`, `NEWSDATA_API_KEY`). Sin claves, la app funciona en **Modo DEMO** con `data/sample_news.json` y un dataset sintético de 5 años.

### Ejecución Demo y Pruebas
```bash
make demo
make test
```

---

## 🚀 DESPLIEGUE 24/7

### 1. Tabla Comparativa de Plataformas

| Plataforma | Costo Mensual | Límites / Recursos | Uptime 24/7 | Facilidad |
|---|---|---|---|---|
| **Streamlit Community Cloud** | \$0 (Free) | 1 GB RAM, hiberna tras inactividad | Limitado (se duerme) | ⭐⭐⭐⭐⭐ |
| **Railway.app** | \$5 crédito / ~\$5–15/mes | 512 MB–8 GB RAM, sleep opcional | Alto (pago) | ⭐⭐⭐⭐⭐ |
| **Render.com** | \$0 (Free) / \$7+ (Starter) | Free duerme a los 15 min | Alto en plan pago | ⭐⭐⭐⭐ |
| **PythonAnywhere** | \$0 / \$5+ | Sin Docker ni background threads largos en free | Medio | ⭐⭐⭐ |
| **Oracle Cloud Free Tier (ARM)** | **\$0 (Always Free)** | **Hasta 4 OCPU + 24 GB RAM** | **24/7 real** | ⭐⭐⭐ |
| **AWS Lightsail / EC2 t3.micro** | \$0 (12 meses) / ~\$8 | 1 GB RAM (justo para PyTorch) | 24/7 real | ⭐⭐⭐ |
| **Fly.io** | Pay-as-you-go (~\$3–10) | 256 MB–2 GB RAM por máquina | 24/7 real | ⭐⭐⭐⭐ |
| **VPS Propio (Hetzner / DO)** | \$4–6/mes | 2–4 GB RAM dedicados, Docker completo | **24/7 real** | ⭐⭐⭐⭐ |

### 2. Recomendación Fundamentada: **Oracle Cloud Free Tier (Always Free ARM)** o **VPS Hetzner (CX22, ~\$4.5/mes)** + **Docker Compose + Caddy**

Para ejecutar **Streamlit + worker de noticias 24/7 + modelos NLP (`transformers`/`torch`)** sin hibernación y con ≥ 2 GB de RAM, **Oracle Cloud Always Free** (gratis permanente, hasta 24 GB RAM) o un **VPS Hetzner** son las mejores opciones:

1. **Build & Run con Docker Compose**:
   ```bash
   cp .env.example .env
   docker compose up -d --build
   ```
2. **Worker 24/7**: El `docker-compose.yml` incluye `restart: always` y `healthcheck` cada 30s sobre `/_stcore/health`.
3. **Dominio + HTTPS automático con Caddy (`Caddyfile`)**:
   ```caddyfile
   fx.tudominio.com {
       reverse_proxy localhost:8501
   }
   ```
4. **Monitoreo y Logs**:
   - **UptimeRobot**: monitor HTTP(S) cada 5 min apuntando a `https://fx.tudominio.com/_stcore/health`.
   - **Logrotate**: `logs/fxpulse_news.log` ya rota automáticamente cada 5 MB (3 backups), y puede complementarse con `/etc/logrotate.d/fxpulse`.

---

## 🗺️ Roadmap / Ideas Futuras
1. **Alertas Push en Telegram / Discord** cuando una divisa cruce `Score <= -5` o `>= +5` con `Confidence >= 0.7`.
2. **Backtesting histórico de eventos** correlacionando shocks de News Radar contra retornos FX intradía.
3. **API REST FastAPI** dedicada para servir `combined_signals.json` en tiempo real al agente `fx-pulse-cloud-agent`.
