# HACKIOL · Terminal Bloomberg (IOL x OpenBB) & Estación de Cartera

Repositorio oficial para **HackaIOL** (IEEE Computer Society ITBA & IOL Inversiones). Incluye dos interfaces financieras complementarias conectadas al **MCP de IOL Inversiones** y al **SDK de OpenBB Platform (`openbb_core` v2.0.1 / OpenBB v5.0)**:

1. **Terminal Bloomberg Oscura (`IOL x OpenBB Terminal` — `/` o `/terminal`)**:
   - Línea de comandos interactiva estilo Bloomberg (`PORT <GO>`, `RISK <GO>`, `FI <GO>`, `REBAL <GO>`, `OBB <GO>`, `TA NVDA <GO>`, `SL YPFD <GO>`).
   - **`1) PORT <GO>`**: Tabla de tenencias ordenable por columnas (con `RSI(14)` calculado vía `pandas-ta-openbb`), Mapa de Calor (Treemap) interactivo y radiografía multimoneda (`USD Hard`, `USD CCL`, `USD Implícito`, `ARS Tasa`).
   - **`2) RISK <GO>`**: Backtest histórico Base 100 en USD CCL (Cartera vs. Merval CCL vs. SPY), Matriz de Correlación 8x8 y atribución multifactorial **Fama-French** (`openbb_famafrench`).
   - **`3) FI <GO>`**: Curva Soberana Argentina (TIR vs. Modified Duration en BYMA) comparada contra la **Curva US Treasury en vivo de la Reserva Federal** (`openbb_federal_reserve.yield_curve` y tasa libre de riesgo `SOFR`), más calendario de flujo de fondos (cupones, amortizaciones y dividendos).
   - **`4) REBAL <GO>`**: Optimizador cuantitativo **Markowitz SLSQP** (`scipy.optimize.minimize`), asignación discreta de nominales y validación pre-trade de costos reales de IOL (`validate_order`, `accept_ddjj`, `place_order`).
   - **`5) OBB <GO>`**: Módulo **OpenBB Technical Analytics & SDK Explorer** con gráficos de Bandas de Bollinger $(20, 2\sigma)$, $\text{EMA}(20/50)$, $\text{RSI}(14)$, $\text{MACD}(12,26,9)$, $\text{ATR}(14)$ y buscador interactivo de los **1.046 comandos y 20 routers** de OpenBB (`ReferenceLoader`).
2. **Estación de Análisis Clara (`HACKIOL Portfolio Viewer` — `/clara` o `index.html`)**:
   - Tablero analítico claro con filtros por clase de activo, exportación CSV, ticket de previsualización, simulación **Monte Carlo** interactiva, asistente de consultas, indicador **Fear & Greed** y buscador **OpenBB · investigación** enriquecido con `pandas_ta`.

---

## Ejecutar la Terminal Completa (FastAPI + OpenBB SDK)

Usando el entorno virtual incluido en `antigravity IDE/.venv`:

```powershell
& "antigravity IDE\.venv\Scripts\python.exe" "antigravity IDE\iol_terminal\terminal_server.py"
```

Luego abrí en el navegador:
- **Terminal Bloomberg (IOL x OpenBB):** <http://127.0.0.1:8080/terminal> (o <http://127.0.0.1:8080/>)
- **Estación Clara (HACKIOL Viewer):** <http://127.0.0.1:8080/clara>

Podés alternar entre ambas vistas desde el botón superior `⇄ ESTACIÓN CLARA (/clara)` / `⇄ Terminal Bloomberg <GO>`.

## Ejecutar solo la Estación Clara en modo estático (sin backend)

```powershell
python -m http.server 4173 --bind 127.0.0.1
```

Abrí <http://127.0.0.1:4173>.
