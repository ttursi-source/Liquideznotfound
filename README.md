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

## Deploy para los jueces (cuenta simulada de IOL)

Quien abra la app sin conectar su propia cuenta ve **la cuenta simulada del equipo** en `/clara`: cartera, saldos y órdenes, actualizadas cada 30 segundos. Es de **solo lectura** (el servidor responde 403 a enviar o cancelar órdenes); las órdenes las carga el bot del equipo por la API o el MCP de IOL.

La cuenta simulada **solo se ve por el MCP de IOL**: la API REST con usuario y contraseña devuelve la cuenta común. El servidor usa un token OAuth que se genera una vez:

```powershell
python "antigravity IDE/iol_terminal/connect_demo.py"
```

Abre el login de IOL y guarda `IOL_DEMO_CLIENT_ID` e `IOL_DEMO_REFRESH_TOKEN` en `.env.demo` (ignorado por git). El servidor local lee ese archivo solo.

**IOL rota el token en cada uso y cada uno sirve una sola vez.** Por eso el servidor guarda el último: en local, en `.demo_state.json`; en Vercel, en Redis. No uses el mismo token en dos lugares: si vas a desplegar, corré `connect_demo.py` de nuevo y no levantes después el server local con ese token.

Para Vercel:

1. En el proyecto, *Storage* → agregar Redis (Upstash). Eso define `KV_REST_API_URL` y `KV_REST_API_TOKEN`.
2. En *Settings → Environment Variables*, cargar `IOL_DEMO_CLIENT_ID`, `IOL_DEMO_REFRESH_TOKEN` (de `.env.demo`) y `SESSION_SECRET` (cadena aleatoria larga).
3. Desplegar con `vercel --prod` y abrir `https://<proyecto>.vercel.app/clara` en una ventana de incógnito.

La URL es pública: cualquiera que la tenga ve las tenencias y órdenes de la cuenta simulada. El token permite operar esa cuenta, así que va solo en las variables secretas; la web responde 403 a cualquier orden. Sin estas variables, la app muestra datos sintéticos.

## Ejecutar solo la Estación Clara en modo estático (sin backend)

```powershell
python -m http.server 4173 --bind 127.0.0.1
```

Abrí <http://127.0.0.1:4173>.

## Integraciones opcionales de cartera

La Estación Clara mantiene su cartera sintética para la demo y ofrece un modo Monte Carlo separado que lee el snapshot y el historial de una cuenta IOL conectada. El modo IOL no usa datos sintéticos como fallback; el prototipo necesita historial suficiente y muestra un error si no está disponible. La historia agregada del MCP puede incluir flujos de dinero, por lo que se presenta como referencia y no como pronóstico.

El chat Grok aparece debajo de **Posiciones** en Resumen. Requiere consentimiento explícito para cada envío y solo transmite el mensaje escrito; no adjunta posiciones, saldos, órdenes ni historial. Si no está configurado, la interfaz explica que el servidor necesita `XAI_API_KEY`. Definí esa variable únicamente en el entorno del backend o en la configuración de variables de entorno server-side de la plataforma de despliegue. No la agregues a `app.js`, almacenamiento del navegador ni archivos versionados.

Pruebas enfocadas de simulación, integración IOL y privacidad:

```powershell
& "antigravity IDE\.venv\Scripts\python.exe" -m pytest "antigravity IDE\iol_terminal\test_finance_features.py"
```
