import { WORLD_COUNTRIES_SVG_PATH } from './world_map_path.js?v=1';

if (!('commandForElement' in HTMLButtonElement.prototype)) {
  import('https://esm.run/invokers-polyfill').catch(() => {});
}

// Fallback for dialog closedby="any"
if (!('closedBy' in HTMLDialogElement.prototype)) {
  const outside = (e, dialog) => {
    const r = dialog.getBoundingClientRect();
    return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
  };
  for (const dialog of document.querySelectorAll('dialog[closedby="any"]')) {
    let pressedOutside = false;
    dialog.addEventListener('pointerdown', (e) => { pressedOutside = outside(e, dialog); });
    dialog.addEventListener('pointerup', (e) => { if (pressedOutside && outside(e, dialog)) dialog.close(); });
  }
}

// Fallback for tablist fades
if (!CSS.supports('animation-timeline', 'scroll()')) {
  for (const scroller of document.querySelectorAll('.tablist')) {
    const [first, last] = [scroller.firstElementChild, scroller.lastElementChild];
    if (first && last) {
      const observer = new IntersectionObserver((entries) => {
        for (const { target, intersectionRatio } of entries) {
          scroller.classList.toggle(target === first ? 'more-start' : 'more-end', intersectionRatio < 1);
        }
      }, { root: scroller, threshold: 1, rootMargin: '1px' });
      observer.observe(first);
      observer.observe(last);
    }
  }
}

let currentQuote = null;
let currentHistory = null;
let activePeriod = '1A';
let currentCorrData = null;
let activeCorrPeriod = '6M';
let activeCorrFilter = 'ALL';
const ALL_INDEX_IDS = ['sp500', 'nasdaq100', 'dow30', 'merval', 'latam', 'global'];
let selectedMapIndices = ['sp500'];
let activeMapMode = 'treemap';
let activeMapMetric = '1D';
let activeNetFilter = 'ALL';
let currentMarketMapData = null;
let cartItems = JSON.parse(localStorage.getItem('iol_cart_items') || '[]');
let currentHoldings = JSON.parse(localStorage.getItem('iol_current_portfolio') || '[]');

function esc(s) {
  return String(s ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;');
}

let activePrimaryView = 'stock';
let activeSmTab = 'sm-tab-pol';
const smCacheLoaded = { pol: false, ceo: false, inst: false, traders: false };
let smPolData = null;
let smPolFilterType = 'ALL';
let smPolFilterParty = 'ALL';
let smBanksData = null;
let smBankFilter = 'ALL';
let active13fFundId = 'berkshire';

function initTabGroup(tablistId, onSelect) {
  const tablistEl = document.getElementById(tablistId);
  const btns = Array.from(tablistEl.querySelectorAll('button'));
  const panelsGrid = tablistEl.nextElementSibling;
  const panels = Array.from(panelsGrid.children).filter((el) => el.getAttribute('role') === 'tabpanel');

  const activate = (targetBtn) => {
    for (const tab of btns) {
      const isSelected = tab === targetBtn;
      tab.setAttribute('aria-selected', isSelected ? 'true' : 'false');
      tab.toggleAttribute('focusgroupstart', isSelected);
    }
    for (const panel of panels) {
      const isCurrent = panel.id === targetBtn.dataset.panel;
      if (isCurrent) {
        panel.removeAttribute('hidden');
        panel.setAttribute('tabindex', '0');
      } else {
        panel.setAttribute('hidden', 'until-found');
        panel.removeAttribute('tabindex');
      }
    }
    targetBtn.scrollIntoView({ block: 'nearest', inline: 'nearest', container: 'nearest' });
    if (onSelect) onSelect(targetBtn.id);
  };

  for (const btn of btns) btn.addEventListener('click', () => activate(btn));
  for (const panel of panels) {
    panel.addEventListener('beforematch', () => {
      const matchingBtn = btns.find((b) => b.dataset.panel === panel.id);
      if (matchingBtn) activate(matchingBtn);
    });
  }
  return activate;
}

let lastAiLoadedSym = null;
let lastSecLoadedSym = null;

const selectTab = initTabGroup('main-tablist', (tabId) => {
  if (!currentQuote) return;
  if (tabId === 'tab-ai' && lastAiLoadedSym !== currentQuote.symbol) {
    loadTradingAgentsDebate(currentQuote.symbol);
  } else if (tabId === 'tab-sec' && lastSecLoadedSym !== currentQuote.symbol) {
    loadSecEdgarFilings(currentQuote.symbol);
  }
});
const selectSmTab = initTabGroup('sm-tablist', (tabId) => {
  activeSmTab = tabId;
  if (activePrimaryView === 'smart-money') ensureSmTabLoaded(tabId, false);
});

function switchPrimaryView(viewName) {
  activePrimaryView = viewName;
  const stockBtn = document.getElementById('nav-view-stock');
  const sugBtn = document.getElementById('nav-view-suggestions');
  const invBtn = document.getElementById('nav-view-investing');
  const smBtn = document.getElementById('nav-view-smart-money');
  const argBtn = document.getElementById('nav-view-argentina');
  const wmBtn = document.getElementById('nav-view-world');
  const toolsBtn = document.getElementById('nav-view-tools');
  const emptyEl = document.getElementById('empty-view');
  const stockEl = document.getElementById('stock-workspace');
  const sugEl = document.getElementById('iol-suggestions-view');
  const invEl = document.getElementById('investing-catalog-view');
  const smEl = document.getElementById('smart-money-view');
  const argEl = document.getElementById('argentina-byma-view');
  const wmEl = document.getElementById('world-monitor-view');
  const toolsEl = document.getElementById('tools-view');

  [stockBtn, sugBtn, invBtn, smBtn, argBtn, wmBtn, toolsBtn].forEach((b) => b && b.removeAttribute('aria-current'));
  [emptyEl, stockEl, sugEl, invEl, smEl, argEl, wmEl, toolsEl].forEach((el) => { if (el) el.hidden = true; });
  const skelEl = document.getElementById('stock-loading-skeleton');
  if (skelEl) skelEl.hidden = true;

  if (viewName === 'smart-money') {
    smBtn.setAttribute('aria-current', 'page');
    smEl.hidden = false;
    ensureSmTabLoaded(activeSmTab, false);
  } else if (viewName === 'suggestions') {
    sugBtn.setAttribute('aria-current', 'page');
    sugEl.hidden = false;
    ensureIolSuggestionsLoaded(false);
  } else if (viewName === 'investing') {
    invBtn.setAttribute('aria-current', 'page');
    invEl.hidden = false;
    ensureInvestingCatalogLoaded();
  } else if (viewName === 'argentina') {
    argBtn.setAttribute('aria-current', 'page');
    argEl.hidden = false;
    ensureArgentinaBymaLoaded(false);
  } else if (viewName === 'world') {
    wmBtn.setAttribute('aria-current', 'page');
    wmEl.hidden = false;
    ensureWorldMonitorLoaded(false);
  } else if (viewName === 'tools') {
    toolsBtn.setAttribute('aria-current', 'page');
    toolsEl.hidden = false;
    ensureToolsViewLoaded();
  } else {
    stockBtn.setAttribute('aria-current', 'page');
    emptyEl.hidden = Boolean(currentQuote);
    stockEl.hidden = !currentQuote;
  }
  const activePrimaryBtn = document.querySelector(`.primary-tab[data-view="${viewName}"]`);
  activePrimaryBtn?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
}

function fmtNum(n, dec = 2) {
  if (n === null || n === undefined || Number.isNaN(Number(n))) return '—';
  return Number(n).toLocaleString('es-AR', { minimumFractionDigits: dec, maximumFractionDigits: dec });
}

const MARKET_TICKER_SYMBOLS = [
  { symbol: 'AAPL', name: 'Apple' },
  { symbol: 'MSFT', name: 'Microsoft' },
  { symbol: 'GOOGL', name: 'Alphabet' },
  { symbol: 'AMZN', name: 'Amazon' },
  { symbol: 'TSLA', name: 'Tesla' },
];

function formatTickerTime(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '';
  return new Intl.DateTimeFormat('es-AR', {
    timeZone: 'America/Argentina/Buenos_Aires',
    day: '2-digit',
    month: '2-digit',
    year: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(date).replace(',', '');
}

function renderMarketTicker(quotes = {}) {
  const data = { instruments: MARKET_TICKER_SYMBOLS, quotes };
  window.HACKIOL_MARKET_TICKER_DATA = data;
  window.dispatchEvent(new CustomEvent('hackiol:market-ticker-quotes', { detail: data }));
}

function initMarketTicker() {
  const ticker = document.getElementById('market-ticker');
  const viewport = document.getElementById('market-ticker-window');
  const control = document.getElementById('market-ticker-control');
  const status = document.getElementById('market-ticker-status');
  if (!ticker || !viewport || !control || !status) return;

  let loading = false;
  window.addEventListener('hackiol:market-ticker-state', (event) => {
    const { isOverflowing, paused, reducedMotion } = event.detail || {};
    ticker.classList.toggle('is-overflowing', Boolean(isOverflowing));
    ticker.classList.toggle('is-paused', Boolean(paused));
    ticker.classList.toggle('is-reduced-motion', Boolean(reducedMotion));
    control.hidden = !isOverflowing || reducedMotion;
    control.textContent = paused ? 'Reanudar' : 'Pausar';
    control.setAttribute(
      'aria-label',
      `${paused ? 'Reanudar' : 'Pausar'} movimiento de cotizaciones`,
    );
  });
  control.addEventListener('click', () => {
    window.dispatchEvent(new Event('hackiol:market-ticker-toggle-pause'));
  });
  viewport.addEventListener('click', (event) => {
    const target = event.target instanceof Element
      ? event.target.closest('[data-market-symbol]')
      : null;
    if (target) loadLiveStock(target.dataset.marketSymbol);
  });

  const loadQuotes = async () => {
    if (loading) return;
    loading = true;
    try {
      const symbols = MARKET_TICKER_SYMBOLS.map((item) => item.symbol).join(',');
      const response = await fetch(`/api/investing/quotes?symbols=${encodeURIComponent(symbols)}`, { cache: 'no-store' });
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const data = await response.json();
      const quotes = data.quotes && typeof data.quotes === 'object' ? data.quotes : {};
      renderMarketTicker(quotes);

      const quoteCount = Object.keys(quotes).length;
      if (!quoteCount) {
        status.textContent = `Feed de ${data.source || 'mercado'} sin cotizaciones disponibles.`;
        return;
      }
      const quoteTimes = Object.values(quotes)
        .map((quote) => Number(quote.market_time))
        .filter((timestamp) => Number.isFinite(timestamp) && timestamp > 0);
      const lastMarketTime = quoteTimes.length ? formatTickerTime(Math.max(...quoteTimes) * 1000) : 'hora no disponible';
      const queriedAt = formatTickerTime(data.queried_at) || 'hora no disponible';
      status.textContent = `Fuente: ${data.source || 'no informada'} · consulta ${queriedAt} · última marca ${lastMarketTime}`;
    } catch {
      renderMarketTicker({});
      status.textContent = 'Feed de Yahoo Finance no disponible; precios y rendimiento diario no disponibles.';
    } finally {
      loading = false;
    }
  };

  renderMarketTicker();
  loadQuotes();
  window.setInterval(loadQuotes, 120_000);
}

function fmtCompact(n) {
  if (!n) return '—';
  if (n >= 1e9) return `${(n / 1e9).toFixed(2)}B`;
  if (n >= 1e6) return `${(n / 1e6).toFixed(2)}M`;
  if (n >= 1e3) return `${(n / 1e3).toFixed(1)}K`;
  return fmtNum(n, 0);
}

function verdictColorClass(label) {
  const l = (label || '').toLowerCase();
  if (l.includes('compra') || l.includes('alcista')) return 'up';
  if (l.includes('venta') || l.includes('vender') || l.includes('bajista')) return 'down';
  return 'amber';
}

function setPeriodButtonsState(periodCode) {
  document.querySelectorAll('.tf-btn[data-tf]').forEach((btn) => {
    btn.setAttribute('aria-pressed', String(btn.dataset.tf === periodCode));
  });
}

function setDefaultDateInputs() {
  const today = new Date();
  const monthAgo = new Date(today);
  monthAgo.setMonth(today.getMonth() - 3);
  document.getElementById('range-end').value = today.toISOString().slice(0, 10);
  document.getElementById('range-start').value = monthAgo.toISOString().slice(0, 10);
}

function syncCartStorage() {
  localStorage.setItem('iol_cart_items', JSON.stringify(cartItems));
  localStorage.setItem('iol_current_portfolio', JSON.stringify(currentHoldings));
  document.getElementById('cart-count').textContent = String(cartItems.length);
}

let lastSearchStatusMsg = '';
function announceStatus(el, msg) {
  if (!el) return;
  if (msg && msg === lastSearchStatusMsg) msg += '\u00A0';
  lastSearchStatusMsg = msg;
  el.textContent = msg;
}

function buildInvTableSkeletonRows(count = 10) {
  return Array.from({ length: count }, () => `
    <tr class="skel-scope" aria-hidden="true">
      <th><span class="skel-bar" style="inline-size:68px;"></span></th>
      <td><span class="skel-bar" style="inline-size:76%;"></span><span class="skel-bar h-sm" style="inline-size:48%; margin-block-start:5px;"></span></td>
      <td><span class="skel-bar" style="inline-size:90px;"></span></td>
      <td><span class="skel-bar" style="inline-size:38px;"></span></td>
      <td><span class="skel-bar" style="inline-size:102px;"></span></td>
      <td><span class="skel-bar" style="inline-size:72px;"></span></td>
      <td><span class="skel-bar" style="inline-size:120px; block-size:20px;"></span></td>
    </tr>
  `).join('');
}

function buildSugCardsSkeleton(count = 6) {
  return Array.from({ length: count }, () => `
    <article class="sug-card skel-scope" aria-hidden="true">
      <div style="display:flex; justify-content:space-between; gap:10px;">
        <div style="display:flex; flex-direction:column; gap:6px; flex:1;">
          <span class="skel-bar h-lg" style="inline-size:52%;"></span>
          <span class="skel-bar" style="inline-size:74%;"></span>
          <span class="skel-bar h-sm" style="inline-size:40%;"></span>
        </div>
        <span class="skel-block" style="inline-size:96px; block-size:28px;"></span>
      </div>
      <div class="sug-metrics-strip">
        <span class="skel-block" style="block-size:56px;"></span>
        <span class="skel-block" style="block-size:56px;"></span>
        <span class="skel-block" style="block-size:56px;"></span>
        <span class="skel-block" style="block-size:56px;"></span>
      </div>
      <span class="skel-block" style="inline-size:100%; block-size:36px;"></span>
      <div style="display:flex; flex-direction:column; gap:7px;">
        <span class="skel-bar" style="inline-size:94%;"></span>
        <span class="skel-bar" style="inline-size:88%;"></span>
        <span class="skel-bar" style="inline-size:76%;"></span>
      </div>
      <span class="skel-block" style="inline-size:100%; block-size:30px;"></span>
    </article>
  `).join('');
}

async function loadLiveStock(symbolOrQuery) {
  const clean = symbolOrQuery.trim();
  if (!clean) return;
  const errBox = document.getElementById('search-error');
  const statusBox = document.getElementById('search-status');
  const skelEl = document.getElementById('stock-loading-skeleton');
  const emptyEl = document.getElementById('empty-view');
  const stockEl = document.getElementById('stock-workspace');
  const sugEl = document.getElementById('iol-suggestions-view');
  const invEl = document.getElementById('investing-catalog-view');
  const smEl = document.getElementById('smart-money-view');

  errBox.hidden = true;
  document.getElementById('add-cart-feedback').textContent = '';
  announceStatus(statusBox, `Cargando ${clean}...`);

  // Immediately show full stock workspace skeleton (zero blank wait!)
  emptyEl.hidden = true;
  stockEl.hidden = true;
  sugEl.hidden = true;
  invEl.hidden = true;
  smEl.hidden = true;
  const argViewEl = document.getElementById('argentina-byma-view');
  const wmViewEl = document.getElementById('world-monitor-view');
  const toolsViewEl = document.getElementById('tools-view');
  if (argViewEl) argViewEl.hidden = true;
  if (wmViewEl) wmViewEl.hidden = true;
  if (toolsViewEl) toolsViewEl.hidden = true;
  skelEl.hidden = false;

  try {
    const res = await fetch(`/api/stocks/quote/${encodeURIComponent(clean)}`);
    if (!res.ok) {
      skelEl.hidden = true;
      switchPrimaryView(activePrimaryView || 'stock');
      const err = await res.json().catch(() => ({}));
      errBox.textContent = err.error || `No se encontró "${clean}".`;
      errBox.hidden = false;
      announceStatus(statusBox, errBox.textContent);
      return;
    }
    const data = await res.json();
    const q = data.quote;
    if (!q) {
      skelEl.hidden = true;
      switchPrimaryView(activePrimaryView || 'stock');
      return;
    }

    skelEl.hidden = true;
    currentQuote = q;
    lastAiLoadedSym = null;
    lastSecLoadedSym = null;
    document.getElementById('dexter-output-box').innerHTML = '<p style="color:var(--text-2); font-size:12px;">Elegí una consulta rápida o escribí tu pregunta para investigar ' + esc(q.symbol) + '.</p>';
    activePeriod = '1A';
    setPeriodButtonsState('1A');
    switchPrimaryView('stock');

    if (q.history) currentHistory = q.history;
    renderStockView();
    syncWatchlistStarBtn();
    renderInstitutionalAndConsensus(q);
    renderFundamentals(q);
    renderNews(q);
    loadStockCorrelations(q.symbol, activeCorrPeriod);
    selectTab(document.getElementById('tab-quote'));
    announceStatus(statusBox, '');
  } catch {
    skelEl.hidden = true;
    switchPrimaryView(activePrimaryView || 'stock');
    errBox.textContent = 'Error consultando el mercado.';
    errBox.hidden = false;
  }
}

async function loadPeriodHistory(periodCode, start = null, end = null) {
  if (!currentQuote) return;
  const errBox = document.getElementById('search-error');
  const panelQuote = document.getElementById('panel-quote');
  errBox.hidden = true;
  panelQuote?.classList.add('is-chart-loading');
  panelQuote?.setAttribute('aria-busy', 'true');
  const params = start && end
    ? `start=${encodeURIComponent(start)}&end=${encodeURIComponent(end)}`
    : `period=${encodeURIComponent(periodCode)}`;

  try {
    const res = await fetch(`/api/stocks/history/${encodeURIComponent(currentQuote.symbol)}?${params}`);
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      errBox.textContent = err.error || 'Sin datos para ese período.';
      errBox.hidden = false;
      return;
    }
    const data = await res.json();
    if (data.history) {
      currentHistory = data.history;
      activePeriod = currentHistory.period;
      setPeriodButtonsState(activePeriod);
      renderStockView();
    }
  } catch {
    errBox.textContent = 'Error cargando el período.';
    errBox.hidden = false;
  } finally {
    panelQuote?.classList.remove('is-chart-loading');
    panelQuote?.removeAttribute('aria-busy');
  }
}

function renderStockView() {
  const q = currentQuote;
  const h = currentHistory;
  if (!q || !h) return;

  const sign = h.change_abs >= 0 ? '+' : '';
  const cls = h.change_pct >= 0 ? 'up' : 'down';
  const primaryPrice = `${q.currency} ${fmtNum(q.price, 2)}`;
  const altPrice = q.currency === 'ARS'
    ? (q.price_usd ? `USD ${fmtNum(q.price_usd, 2)} CCL` : '')
    : (q.price_ars ? `ARS ${fmtNum(q.price_ars, 2)} CCL` : '');

  const inv = q.investing || null;
  const invExtra = inv ? `
    ${inv.country_es ? `<span class="exch-badge" style="border-color:rgba(0,212,255,0.4); color:var(--cyan);">${esc(inv.country_es)}</span>` : ''}
    ${inv.isin ? `<span class="inv-isin">ISIN: ${esc(inv.isin)}</span>` : ''}
    ${inv.investing_url ? `<a class="inv-ext-link" href="${esc(inv.investing_url)}" target="_blank" rel="noopener noreferrer">Investing.com ↗</a>` : ''}
  ` : '';

  document.getElementById('stock-id-group').innerHTML = `
    <span class="stock-sym">${esc(q.symbol)}</span>
    <span class="stock-name">${esc(q.name)}</span>
    <span class="exch-badge">${esc(q.exchange)}</span>
    ${invExtra}
    <span style="color:var(--text-2); font-size:11px;">${esc(q.updated_at)}</span>
  `;

  document.getElementById('stock-price-group').innerHTML = `
    <span class="stock-price">${primaryPrice}</span>
    ${altPrice ? `<span class="stock-alt-price">(${altPrice})</span>` : ''}
    <span class="period-delta-badge ${cls}">
      ${sign}${q.currency} ${fmtNum(h.change_abs, 2)} (${sign}${fmtNum(h.change_pct, 2)}%) · ${h.period_label}
    </span>
  `;

  document.getElementById('period-box-title').textContent = `Resumen del Período · ${h.period_label}`;
  document.getElementById('period-summary-grid').innerHTML = `
    <div class="metric-cell"><span>Inicio Período</span><strong>${q.currency} ${fmtNum(h.start_price, 2)}</strong></div>
    <div class="metric-cell"><span>Cierre / Actual</span><strong class="cyan">${q.currency} ${fmtNum(h.end_price, 2)}</strong></div>
    <div class="metric-cell"><span>Cambio ($)</span><strong class="${cls}">${sign}${fmtNum(h.change_abs, 2)}</strong></div>
    <div class="metric-cell"><span>Cambio (%)</span><strong class="${cls}">${sign}${fmtNum(h.change_pct, 2)}%</strong></div>
    <div class="metric-cell"><span>Máximo Período</span><strong>${q.currency} ${fmtNum(h.high, 2)}</strong></div>
    <div class="metric-cell"><span>Mínimo Período</span><strong>${q.currency} ${fmtNum(h.low, 2)}</strong></div>
    <div class="metric-cell"><span>Volatilidad</span><strong>${fmtNum(h.volatility_pct, 2)}%</strong></div>
    <div class="metric-cell"><span>Max Drawdown</span><strong class="down">${fmtNum(h.max_drawdown_pct, 2)}%</strong></div>
  `;

  const ind = q.indicators;
  document.getElementById('quote-ta-grid').innerHTML = `
    <div class="metric-cell"><span>Rango Día</span><strong>${fmtNum(q.day_low, 2)} – ${fmtNum(q.day_high, 2)}</strong></div>
    <div class="metric-cell"><span>Rango 52 Sem.</span><strong>${fmtNum(q.low_52w, 2)} – ${fmtNum(q.high_52w, 2)}</strong></div>
    <div class="metric-cell"><span>Volumen Hoy</span><strong class="cyan">${fmtCompact(q.volume)}</strong></div>
    <div class="metric-cell"><span>RSI (14)</span><strong class="${ind.rsi_14 > 70 ? 'down' : (ind.rsi_14 < 35 ? 'up' : 'cyan')}">${fmtNum(ind.rsi_14, 2)}</strong></div>
    <div class="metric-cell"><span>MACD / Señal</span><strong class="${ind.macd_hist >= 0 ? 'up' : 'down'}">${fmtNum(ind.macd, 2)} / ${fmtNum(ind.macd_signal, 2)}</strong></div>
    <div class="metric-cell"><span>EMA 20 / EMA 50</span><strong>${fmtNum(ind.ema_20, 1)} / ${fmtNum(ind.ema_50, 1)}</strong></div>
    <div class="metric-cell"><span>SMA 200</span><strong>${ind.sma_200 ? fmtNum(ind.sma_200, 1) : '—'}</strong></div>
    <div class="metric-cell"><span>ATR (14)</span><strong>${fmtNum(ind.atr_14, 2)}</strong></div>
  `;

  renderSingleStockChart(q, h);
}

let lwChartInstance = null;
let lwResizeObs = null;
let activeChartStyle = 'candles';
const activeChartInds = { vol: true, ema20: true, sma50: true, sma200: false, bb: false };

function _calcSMA(arr, period) {
  const out = [];
  let sum = 0;
  for (let i = 0; i < arr.length; i++) {
    sum += arr[i];
    if (i >= period) sum -= arr[i - period];
    out.push(i >= period - 1 ? sum / period : null);
  }
  return out;
}

function _calcEMA(arr, period) {
  const out = [];
  const k = 2 / (period + 1);
  let prev = null;
  for (let i = 0; i < arr.length; i++) {
    if (i < period - 1) {
      out.push(null);
    } else if (i === period - 1) {
      let s = 0;
      for (let j = 0; j < period; j++) s += arr[j];
      prev = s / period;
      out.push(prev);
    } else {
      prev = arr[i] * k + prev * (1 - k);
      out.push(prev);
    }
  }
  return out;
}

function _calcBB(arr, period = 20, mult = 2) {
  const upper = [], lower = [];
  for (let i = 0; i < arr.length; i++) {
    if (i < period - 1) {
      upper.push(null); lower.push(null);
      continue;
    }
    let sum = 0;
    for (let j = i - period + 1; j <= i; j++) sum += arr[j];
    const mean = sum / period;
    let sq = 0;
    for (let j = i - period + 1; j <= i; j++) sq += (arr[j] - mean) ** 2;
    const sd = Math.sqrt(sq / period);
    upper.push(mean + mult * sd);
    lower.push(mean - mult * sd);
  }
  return { upper, lower };
}

function renderLightweightStockChart(q, h) {
  const container = document.getElementById('stock-lw-chart');
  const svg = document.getElementById('stock-chart-svg');
  const readout = document.getElementById('chart-hover-readout');
  if (!container || !window.LightweightCharts) {
    if (container) container.hidden = true;
    if (svg) svg.hidden = false;
    return false;
  }

  const ser = h.series || {};
  const dates = ser.dates || [];
  const closes = ser.close || [];
  const opens = ser.open || closes;
  const highs = ser.high || closes;
  const lows = ser.low || closes;
  const vols = ser.volume || [];
  const tsArr = ser.timestamps || [];
  if (closes.length < 2) return false;

  // Build strictly ascending deduplicated OHLCV points
  const byTime = new Map();
  const baseNow = Math.floor(Date.now() / 1000) - closes.length * 86400;
  for (let i = 0; i < closes.length; i++) {
    const t = tsArr[i] ? Number(tsArr[i]) : (baseNow + i * 86400);
    if (!Number.isFinite(t) || !Number.isFinite(Number(closes[i]))) continue;
    byTime.set(t, {
      time: t,
      dateLabel: dates[i] || '',
      open: Number(opens[i] ?? closes[i]),
      high: Number(highs[i] ?? closes[i]),
      low: Number(lows[i] ?? closes[i]),
      close: Number(closes[i]),
      volume: Number(vols[i] ?? 0),
    });
  }
  const pts = Array.from(byTime.values()).sort((a, b) => a.time - b.time);
  if (pts.length < 2) return false;

  container.hidden = false;
  if (svg) svg.hidden = true;

  if (lwResizeObs) { lwResizeObs.disconnect(); lwResizeObs = null; }
  if (lwChartInstance) { lwChartInstance.remove(); lwChartInstance = null; }
  container.innerHTML = '';

  const chart = window.LightweightCharts.createChart(container, {
    width: Math.max(320, container.clientWidth || 680),
    height: 360,
    layout: {
      background: { type: 'solid', color: '#070a10' },
      textColor: '#8d9cb8',
      fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
      fontSize: 11,
    },
    grid: {
      vertLines: { color: '#141d2e' },
      horzLines: { color: '#141d2e' },
    },
    crosshair: {
      mode: window.LightweightCharts.CrosshairMode.Normal,
      vertLine: { color: '#ff9500', width: 1, style: 2, labelBackgroundColor: '#1a2233' },
      horzLine: { color: '#ff9500', width: 1, style: 2, labelBackgroundColor: '#1a2233' },
    },
    rightPriceScale: { borderColor: '#263147', scaleMargins: { top: 0.08, bottom: activeChartInds.vol ? 0.24 : 0.08 } },
    timeScale: { borderColor: '#263147', timeVisible: activePeriod === '1D' || activePeriod === '5D', secondsVisible: false },
  });
  lwChartInstance = chart;

  const isUp = h.change_pct >= 0;
  let mainSeries;
  if (activeChartStyle === 'candles') {
    mainSeries = chart.addCandlestickSeries({
      upColor: '#00e676',
      downColor: '#ff4d4d',
      borderUpColor: '#00e676',
      borderDownColor: '#ff4d4d',
      wickUpColor: '#00e676',
      wickDownColor: '#ff4d4d',
    });
    mainSeries.setData(pts.map((p) => ({ time: p.time, open: p.open, high: p.high, low: p.low, close: p.close })));
  } else {
    mainSeries = chart.addAreaSeries({
      lineColor: isUp ? '#00e676' : '#ff4d4d',
      topColor: isUp ? 'rgba(0, 230, 118, 0.28)' : 'rgba(255, 77, 77, 0.28)',
      bottomColor: 'rgba(7, 10, 16, 0.02)',
      lineWidth: 2,
    });
    mainSeries.setData(pts.map((p) => ({ time: p.time, value: p.close })));
  }

  if (activeChartInds.vol && pts.some((p) => p.volume > 0)) {
    const volSeries = chart.addHistogramSeries({
      priceFormat: { type: 'volume' },
      priceScaleId: '',
    });
    volSeries.priceScale().applyOptions({ scaleMargins: { top: 0.80, bottom: 0 } });
    volSeries.setData(pts.map((p) => ({
      time: p.time,
      value: p.volume,
      color: p.close >= p.open ? 'rgba(0, 230, 118, 0.28)' : 'rgba(255, 77, 77, 0.28)',
    })));
  }

  const closeVals = pts.map((p) => p.close);
  const addOverlayLine = (vals, color, lineStyle = 0) => {
    const data = [];
    for (let i = 0; i < pts.length; i++) {
      if (vals[i] !== null && Number.isFinite(vals[i])) data.push({ time: pts[i].time, value: Number(vals[i].toFixed(2)) });
    }
    if (data.length < 2) return;
    const s = chart.addLineSeries({ color, lineWidth: 1.5, lineStyle, priceLineVisible: false, lastValueVisible: false });
    s.setData(data);
  };

  if (activeChartInds.ema20) addOverlayLine(_calcEMA(closeVals, 20), '#00d4ff', 0);
  if (activeChartInds.sma50) addOverlayLine(_calcSMA(closeVals, 50), '#ff9500', 0);
  if (activeChartInds.sma200) addOverlayLine(_calcSMA(closeVals, 200), '#c084fc', 0);
  if (activeChartInds.bb) {
    const bb = _calcBB(closeVals, 20, 2);
    addOverlayLine(bb.upper, 'rgba(148, 163, 184, 0.65)', 2);
    addOverlayLine(bb.lower, 'rgba(148, 163, 184, 0.65)', 2);
  }

  chart.timeScale().fitContent();

  const defaultReadout = `
    <span><strong>${esc(q.symbol)}</strong> · ${esc(h.period_label)} (${esc(pts[0].dateLabel)} → ${esc(pts[pts.length - 1].dateLabel)})</span>
    <span>${pts.length} velas · Vol: <strong class="cyan">${fmtCompact(h.volume)}</strong> · Rueda para zoom</span>
  `;
  readout.innerHTML = defaultReadout;

  const ptsByTime = new Map(pts.map((p) => [p.time, p]));
  chart.subscribeCrosshairMove((param) => {
    if (!param || !param.time) {
      readout.innerHTML = defaultReadout;
      return;
    }
    const p = ptsByTime.get(param.time);
    if (!p) return;
    const dPct = h.start_price > 0 ? ((p.close / h.start_price) - 1) * 100 : 0;
    const cls = dPct >= 0 ? 'up' : 'down';
    readout.innerHTML = `
      <span><strong>${esc(p.dateLabel)}</strong> · O: <strong>${fmtNum(p.open, 2)}</strong> · H: <strong class="up">${fmtNum(p.high, 2)}</strong> · L: <strong class="down">${fmtNum(p.low, 2)}</strong> · C: <strong class="cyan">${fmtNum(p.close, 2)}</strong></span>
      <span>Vol: ${fmtCompact(p.volume)} · Período: <strong class="${cls}">${dPct >= 0 ? '+' : ''}${fmtNum(dPct, 2)}%</strong></span>
    `;
  });

  if (typeof ResizeObserver !== 'undefined') {
    lwResizeObs = new ResizeObserver((entries) => {
      for (const entry of entries) {
        const w = Math.floor(entry.contentRect.width);
        if (w > 200 && lwChartInstance) lwChartInstance.applyOptions({ width: w });
      }
    });
    lwResizeObs.observe(container);
  }
  return true;
}

document.querySelectorAll('.chart-style-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    activeChartStyle = btn.dataset.chartStyle;
    document.querySelectorAll('.chart-style-btn').forEach((b) => b.setAttribute('aria-pressed', String(b === btn)));
    if (currentQuote && currentHistory) renderSingleStockChart(currentQuote, currentHistory);
  });
});

document.querySelectorAll('.chart-ind-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    const key = btn.dataset.ind;
    activeChartInds[key] = !activeChartInds[key];
    btn.setAttribute('aria-pressed', String(activeChartInds[key]));
    if (currentQuote && currentHistory) renderSingleStockChart(currentQuote, currentHistory);
  });
});

function renderSingleStockChart(q, h) {
  if (renderLightweightStockChart(q, h)) return;
  const svg = document.getElementById('stock-chart-svg');
  const readout = document.getElementById('chart-hover-readout');
  const dates = h.series.dates;
  const close = h.series.close;
  const n = close.length;
  if (n < 2) return;

  const W = 680, H = 300, padL = 60, padR = 18, padT = 20, padB = 30;
  const plotW = W - padL - padR, plotH = H - padT - padB;
  const allVals = [...close, h.start_price];
  const minV = Math.min(...allVals) * 0.992, maxV = Math.max(...allVals) * 1.008;
  const toX = (i) => padL + (i / (n - 1)) * plotW;
  const toY = (v) => padT + plotH * (1 - (v - minV) / Math.max(maxV - minV, 1e-6));

  const strokeColor = h.change_pct >= 0 ? '#00e676' : '#ff4d4d';
  const fillTop = h.change_pct >= 0 ? 'rgba(0, 230, 118, 0.22)' : 'rgba(255, 77, 77, 0.22)';

  let grid = '';
  for (let step = 0; step <= 4; step++) {
    const val = minV + (step / 4) * (maxV - minV);
    const y = toY(val);
    grid += `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="#1c2536" stroke-dasharray="3,3"/>`;
    grid += `<text x="${padL - 8}" y="${y + 4}" fill="#6c7c99" font-size="10" text-anchor="end">${fmtNum(val, val < 20 ? 2 : 0)}</text>`;
  }

  const xIdx = [0, Math.floor((n - 1) * 0.33), Math.floor((n - 1) * 0.66), n - 1];
  const xLabels = xIdx.map((idx) =>
    `<text x="${toX(idx)}" y="${H - 8}" fill="#6c7c99" font-size="10" text-anchor="middle">${dates[idx]}</text>`
  ).join('');

  const linePts = close.map((v, i) => `${toX(i).toFixed(1)},${toY(v).toFixed(1)}`).join(' ');
  const areaPts = `${toX(0).toFixed(1)},${(padT + plotH).toFixed(1)} ${linePts} ${toX(n - 1).toFixed(1)},${(padT + plotH).toFixed(1)}`;
  const baseLineY = toY(h.start_price);

  const defaultReadout = `
    <span><strong>${q.symbol}</strong> · ${h.period_label} (${dates[0]} → ${dates[n - 1]})</span>
    <span>${n} puntos · Volumen: <strong class="cyan">${fmtCompact(h.volume)}</strong></span>
  `;
  readout.innerHTML = defaultReadout;

  svg.innerHTML = `
    <defs>
      <linearGradient id="single-area-grad" x1="0" x2="0" y1="0" y2="1">
        <stop offset="0%" stop-color="${fillTop}" />
        <stop offset="100%" stop-color="rgba(0, 0, 0, 0)" />
      </linearGradient>
    </defs>
    ${grid}
    <line x1="${padL}" y1="${baseLineY.toFixed(1)}" x2="${W - padR}" y2="${baseLineY.toFixed(1)}" stroke="#6c7c99" stroke-dasharray="4,4" stroke-opacity="0.65" />
    <polygon points="${areaPts}" fill="url(#single-area-grad)" />
    <polyline fill="none" stroke="${strokeColor}" stroke-width="2.4" points="${linePts}" />
    <line id="crosshair-v" x1="0" y1="${padT}" x2="0" y2="${padT + plotH}" stroke="#ff9500" stroke-width="1" stroke-dasharray="3,3" visibility="hidden" />
    <circle id="crosshair-dot" cx="0" cy="0" r="4.5" fill="#ff9500" stroke="#06080c" stroke-width="1.5" visibility="hidden" />
    ${xLabels}
  `;

  const crossV = svg.querySelector('#crosshair-v');
  const crossDot = svg.querySelector('#crosshair-dot');

  svg.onpointermove = (e) => {
    const rect = svg.getBoundingClientRect();
    const svgX = ((e.clientX - rect.left) / rect.width) * W;
    const clampedX = Math.max(padL, Math.min(W - padR, svgX));
    const idx = Math.round(((clampedX - padL) / plotW) * (n - 1));
    const val = close[idx];
    const px = toX(idx), py = toY(val);
    const diff = val - h.start_price;
    const diffPct = h.start_price > 0 ? (diff / h.start_price) * 100 : 0;
    const dSign = diff >= 0 ? '+' : '';
    const dCls = diff >= 0 ? 'up' : 'down';

    crossV.setAttribute('x1', px.toFixed(1));
    crossV.setAttribute('x2', px.toFixed(1));
    crossV.setAttribute('visibility', 'visible');
    crossDot.setAttribute('cx', px.toFixed(1));
    crossDot.setAttribute('cy', py.toFixed(1));
    crossDot.setAttribute('visibility', 'visible');

    readout.innerHTML = `
      <span><strong>${dates[idx]}</strong> · ${q.currency} <strong class="cyan">${fmtNum(val, 2)}</strong></span>
      <span class="${dCls}">vs. inicio: <strong>${dSign}${fmtNum(diff, 2)} (${dSign}${fmtNum(diffPct, 2)}%)</strong></span>
    `;
  };

  svg.onpointerleave = () => {
    crossV.setAttribute('visibility', 'hidden');
    crossDot.setAttribute('visibility', 'hidden');
    readout.innerHTML = defaultReadout;
  };
}

function renderInstitutionalAndConsensus(q) {
  const ic = q.investor_consensus || {};
  const tc = q.technical_consensus || {};
  const ar = ic.analyst_ratings || {};
  const pt = ic.price_targets || {};
  const hs = ic.holders_summary || {};
  const tot = ar.total_analysts || 0;
  const adrNote = ic.underlying_symbol ? `<span class="exch-badge">ADR ${ic.underlying_symbol}</span>` : '';

  const bar = (lbl, count, color) => {
    const pct = tot > 0 ? Math.round((count / tot) * 100) : 0;
    return `
      <div class="bar-row">
        <span>${lbl}</span>
        <div class="bar-track"><div class="bar-fill" style="width:${pct}%; background:${color};"></div></div>
        <strong style="text-align:right;">${count} (${pct}%)</strong>
      </div>
    `;
  };

  const overallTech = tc.overall || {};
  const maSum = tc.ma_summary || {};
  const oscSum = tc.osc_summary || {};

  document.getElementById('analyst-consensus-box').innerHTML = `
    <div class="verdict-row">
      <div>
        <span style="color:var(--text-2); font-size:10.5px;">CONSENSO DE ANALISTAS (${tot} opiniones) ${adrNote}</span>
        <div style="margin-block-start:4px;">
          <span class="verdict-pill ${verdictColorClass(ar.consensus_label)}">${ar.consensus_label || 'Sin Consenso'}</span>
        </div>
      </div>
      <div style="text-align:right;">
        <span style="color:var(--text-2); font-size:10.5px;">RESUMEN TÉCNICO (DIARIO)</span>
        <div style="margin-block-start:4px;">
          <span class="verdict-pill ${verdictColorClass(overallTech.label)}">${overallTech.label || 'Neutral'}</span>
        </div>
      </div>
    </div>
    ${bar('Compra Fuerte', ar.strong_buy || 0, '#00e676')}
    ${bar('Comprar', ar.buy || 0, '#4caf50')}
    ${bar('Mantener', ar.hold || 0, '#ff9500')}
    ${bar('Vender', ar.sell || 0, '#ff7043')}
    ${bar('Venta Fuerte', ar.strong_sell || 0, '#ff4d4d')}
    <div class="metric-grid" style="margin-block-start:10px;">
      <div class="metric-cell">
        <span>Medias Móviles (${maSum.label || 'Neutral'})</span>
        <strong><span class="up">${maSum.buy || 0} Compra</span> · <span class="down">${maSum.sell || 0} Venta</span></strong>
      </div>
      <div class="metric-cell">
        <span>Osciladores (${oscSum.label || 'Neutral'})</span>
        <strong><span class="up">${oscSum.buy || 0} Compra</span> · ${oscSum.neutral || 0} Neut. · <span class="down">${oscSum.sell || 0} Venta</span></strong>
      </div>
    </div>
  `;

  const tcCur = pt.currency || q.currency;
  let gaugeHtml = '<p style="color:var(--text-2); font-size:11.5px;">Sin precios objetivo publicados para este ticker.</p>';
  if (pt.low && pt.high && pt.mean) {
    const minG = Math.min(pt.low, pt.current || pt.low);
    const maxG = Math.max(pt.high, pt.current || pt.high);
    const span = Math.max(maxG - minG, 1e-6);
    const curPos = pt.current ? ((pt.current - minG) / span) * 100 : 50;
    const meanPos = ((pt.mean - minG) / span) * 100;
    const upCls = (pt.upside_pct ?? 0) >= 0 ? 'up' : 'down';
    const upSign = (pt.upside_pct ?? 0) >= 0 ? '+' : '';
    gaugeHtml = `
      <div class="metric-grid">
        <div class="metric-cell"><span>Actual (${tcCur})</span><strong class="cyan">${fmtNum(pt.current, 2)}</strong></div>
        <div class="metric-cell"><span>Objetivo Promedio</span><strong class="amber">${fmtNum(pt.mean, 2)}</strong></div>
        <div class="metric-cell"><span>Potencial (Upside)</span><strong class="${upCls}">${pt.upside_pct !== null ? `${upSign}${fmtNum(pt.upside_pct, 2)}%` : '—'}</strong></div>
        <div class="metric-cell"><span>Mín / Mediana / Máx</span><strong>${fmtNum(pt.low, 1)} / ${fmtNum(pt.median, 1)} / ${fmtNum(pt.high, 1)}</strong></div>
      </div>
      <div class="target-gauge">
        <div style="display:flex; justify-content:space-between; font-size:10.5px; color:var(--text-2);">
          <span>Mín ${tcCur} ${fmtNum(pt.low, 2)}</span>
          <span class="cyan">● Actual</span>
          <span class="amber">● Promedio ${tcCur} ${fmtNum(pt.mean, 2)}</span>
          <span>Máx ${tcCur} ${fmtNum(pt.high, 2)}</span>
        </div>
        <div class="target-track">
          <div class="target-marker" style="left:${Math.max(0, Math.min(100, curPos))}%"></div>
          <div class="target-mean-marker" style="left:${Math.max(0, Math.min(100, meanPos))}%"></div>
        </div>
      </div>
    `;
  }

  const firms = ic.firm_actions || [];
  const firmsTable = firms.length
    ? `<div class="table-wrapper"><table><thead><tr><th>Fecha</th><th>Firma / Banco</th><th>Acción</th><th>Calificación</th><th>Objetivo (${tcCur})</th></tr></thead><tbody>${
        firms.map((f) => `
          <tr>
            <td>${f.date}</td>
            <td><strong>${f.firm}</strong></td>
            <td class="${f.action === 'Sube' ? 'up' : (f.action === 'Baja' ? 'down' : 'cyan')}">${f.action}</td>
            <td>${f.to_grade}</td>
            <td class="amber">${f.price_target ? fmtNum(f.price_target, 2) : '—'}</td>
          </tr>
        `).join('')
      }</tbody></table></div>`
    : '<p style="color:var(--text-2); font-size:11px; margin-block-start:8px;">Sin calificaciones recientes de bancos.</p>';

  document.getElementById('price-targets-box').innerHTML = `${gaugeHtml}${firmsTable}`;

  const insts = ic.institutions || [];
  const instTable = insts.length
    ? `<div class="table-wrapper" style="margin-block-start:10px;"><table><thead><tr><th>Institución</th><th>% Cap.</th><th>Acciones</th><th>Valor</th><th>Cambio</th></tr></thead><tbody>${
        insts.map((i) => `
          <tr>
            <td><strong>${i.organization}</strong></td>
            <td class="cyan">${i.pct_held}</td>
            <td>${i.shares}</td>
            <td>${i.value}</td>
            <td class="${i.pct_change_raw > 0 ? 'up' : (i.pct_change_raw < 0 ? 'down' : '')}">${i.pct_change}</td>
          </tr>
        `).join('')
      }</tbody></table></div>`
    : '<p style="color:var(--text-2); font-size:11.5px; margin-block-start:8px;">Sin tenencias institucionales reportadas.</p>';

  document.getElementById('institutions-box').innerHTML = `
    <div class="metric-grid">
      <div class="metric-cell"><span>% Institucionales</span><strong class="cyan">${hs.institutions_pct || '—'}</strong></div>
      <div class="metric-cell"><span>% Insiders</span><strong>${hs.insiders_pct || '—'}</strong></div>
      <div class="metric-cell"><span>N° Instituciones</span><strong class="amber">${hs.institutions_count || '—'}</strong></div>
    </div>
    ${instTable}
  `;

  const funds = ic.funds || [];
  document.getElementById('funds-box').innerHTML = funds.length
    ? `<div class="table-wrapper"><table><thead><tr><th>Fondo Mutuo / ETF</th><th>% Cap.</th><th>Valor</th><th>Cambio</th></tr></thead><tbody>${
        funds.map((f) => `
          <tr>
            <td><strong>${f.organization}</strong></td>
            <td class="cyan">${f.pct_held}</td>
            <td>${f.value}</td>
            <td class="${f.pct_change_raw > 0 ? 'up' : (f.pct_change_raw < 0 ? 'down' : '')}">${f.pct_change}</td>
          </tr>
        `).join('')
      }</tbody></table></div>`
    : '<p style="color:var(--text-2); font-size:11.5px;">Sin fondos mutuos reportados para este instrumento.</p>';
}

function renderFundamentals(q) {
  const f = q.fundamentals || {};
  const cell = (lbl, val, cls = '') => `<div class="metric-cell"><span>${lbl}</span><strong class="${cls}">${val ?? '—'}</strong></div>`;

  document.getElementById('fund-val-grid').innerHTML = [
    cell('Market Cap / AUM', f.market_cap, 'cyan'),
    cell('Enterprise Value', f.enterprise_value),
    cell('P/E Trailing', f.trailing_pe),
    cell('P/E Forward', f.forward_pe),
    cell('PEG Ratio', f.peg_ratio),
    cell('Price / Book', f.price_to_book),
    cell('EV / EBITDA', f.ev_to_ebitda),
    cell('Dividend Yield', f.dividend_yield, 'up'),
    cell('Beta', f.beta),
  ].join('');

  document.getElementById('fund-fin-grid').innerHTML = [
    cell('Ingresos (TTM)', f.total_revenue, 'cyan'),
    cell('Crec. Ingresos', f.revenue_growth),
    cell('Margen Bruto', f.gross_margins),
    cell('Margen Operativo', f.operating_margins),
    cell('Margen Neto', f.profit_margins, 'up'),
    cell('ROE', f.roe, 'amber'),
    cell('ROA', f.roa),
    cell('EPS (TTM / Fwd)', `${f.eps_trailing ?? '—'} / ${f.eps_forward ?? '—'}`),
    cell('Caja / Deuda', `${f.total_cash ?? '—'} / ${f.total_debt ?? '—'}`),
    cell('Deuda / Patrimonio', f.debt_to_equity),
    cell('Free Cash Flow', f.free_cashflow, 'cyan'),
  ].join('');

  const upside = f.upside_pct !== null && f.upside_pct !== undefined
    ? `${f.upside_pct >= 0 ? '+' : ''}${fmtNum(f.upside_pct, 2)}%`
    : '—';
  document.getElementById('fund-prof-grid').innerHTML = [
    cell('Consenso', f.recommendation, 'amber'),
    cell('Precio Objetivo', f.target_mean, 'cyan'),
    cell('Upside Estimado', upside, (f.upside_pct ?? 0) >= 0 ? 'up' : 'down'),
    cell('Rango Objetivo', f.target_low && f.target_high ? `${f.target_low} – ${f.target_high}` : '—'),
    cell('Analistas', f.num_analysts),
    cell('Sector', f.sector),
    cell('Industria', f.industry),
    cell('País', f.country),
    cell('Empleados', f.employees),
  ].join('');
}

let activeNewsFilter = 'all';
let globalTopNewsCache = [];

function applyHasFallback(container) {
  if (!CSS.supports('selector(:has(*))') && container) {
    container.querySelectorAll('.news-card').forEach((card) => {
      card.classList.toggle('has-image', Boolean(card.querySelector('img')));
    });
  }
}

function buildNewsCardHtml(n, isHero = false) {
  const imgSrc = isHero
    ? (n.image_url || n.thumbnail_url || '')
    : (n.image_url || n.thumbnail_url || '');
  const impact = n.impact_label || (n.is_top_story ? 'DESTACADO' : 'COBERTURA');
  const badgeCls = (impact === 'ALTO IMPACTO' || impact === 'DESTACADO' || n.is_top_story)
    ? 'news-impact-badge tier-top'
    : 'news-impact-badge';
  const timeStr = n.time_ago
    ? `${n.time_ago}${n.published_at ? ` · ${n.published_at}` : ''}`
    : (n.published_at || 'Reciente');
  const tickers = Array.isArray(n.related_tickers) ? n.related_tickers.slice(0, 5) : [];

  const imgTag = imgSrc
    ? `<img src="${esc(imgSrc)}" alt="" loading="lazy" decoding="async" onerror="this.closest('.news-card')?.classList.remove('has-image'); this.remove();" />`
    : '';

  const tickerPills = tickers.length
    ? `<div class="news-tickers-wrap">${tickers.map((t) => `<button type="button" class="news-ticker-pill" data-open-sym="${esc(t)}" title="Analizar ${esc(t)} en la terminal">${esc(t)}</button>`).join('')}</div>`
    : `<span style="color:var(--text-2);">MERCADOS</span>`;

  return `
    <article class="news-card${isHero ? ' news-card--hero' : ''}${imgSrc ? ' has-image' : ''}">
      ${imgTag}
      <header>
        <div class="news-kicker-row">
          <span class="${badgeCls}">★ ${esc(impact)}</span>
          <span class="news-publisher">${esc(n.publisher || 'Mercado')}</span>
          <span class="news-time">${esc(timeStr)}</span>
        </div>
        <h3>
          <a class="card-link" href="${esc(n.link)}" target="_blank" rel="noopener noreferrer">${esc(n.title)}</a>
        </h3>
      </header>
      <footer>
        ${tickerPills}
        <span class="news-read-cta">Leer artículo ↗</span>
      </footer>
    </article>
  `;
}

function buildTopStoriesShowcaseHtml(topItems) {
  if (!topItems.length) {
    return `<p style="color:var(--text-2); font-size:12px;">Sin artículos destacados disponibles para este filtro.</p>`;
  }
  const hero = topItems[0];
  const sideItems = topItems.slice(1, 3);
  return `
    <div class="top-story-hero">
      ${buildNewsCardHtml(hero, true)}
    </div>
    <div class="top-stories-side">
      ${sideItems.length
        ? sideItems.map((item) => buildNewsCardHtml(item, false)).join('')
        : `<div style="color:var(--text-2); font-size:11.5px; padding:12px; border:1px dashed var(--border);">Mirá la cobertura adicional en el listado inferior.</div>`}
    </div>
  `;
}

function renderNews(q) {
  const sym = q?.symbol || 'MERCADO';
  document.getElementById('news-header').textContent = `Noticias y Cobertura Editorial · ${sym}`;
  document.getElementById('news-top-stories-title').textContent = `Artículos Más Importantes · ${sym}`;
  document.getElementById('news-latest-title').textContent = `Últimas Noticias y Cobertura · ${sym}`;

  const topWrapper = document.getElementById('news-top-stories-wrapper');
  const latestWrapper = document.getElementById('news-latest-wrapper');
  const globalWrapper = document.getElementById('news-global-wrapper');
  const topBox = document.getElementById('news-top-stories-box');
  const list = document.getElementById('news-list');
  const countBadge = document.getElementById('news-count-badge');

  const allItems = Array.isArray(q?.news) ? q.news : [];
  const withPhotosCount = allItems.filter((n) => n.image_url || n.thumbnail_url).length;
  countBadge.textContent = `${allItems.length} ARTÍCULOS · ${withPhotosCount} CON FOTO`;

  if (activeNewsFilter === 'global') {
    topWrapper.hidden = true;
    latestWrapper.hidden = true;
    globalWrapper.hidden = false;
    if (!globalTopNewsCache.length) loadTopMarketNews();
    return;
  }

  globalWrapper.hidden = false;

  let filtered = allItems;
  if (activeNewsFilter === 'photo') {
    filtered = allItems.filter((n) => Boolean(n.image_url || n.thumbnail_url));
  } else if (activeNewsFilter === 'top') {
    filtered = allItems.filter((n) => n.is_top_story);
  }

  const topStories = filtered.filter((n) => n.is_top_story).slice(0, 3);
  const effectiveTop = topStories.length ? topStories : filtered.slice(0, 3);
  const topSet = new Set(effectiveTop.map((n) => n.uuid || n.link));
  const remaining = activeNewsFilter === 'top'
    ? []
    : filtered.filter((n) => !topSet.has(n.uuid || n.link));

  topWrapper.hidden = false;
  topBox.innerHTML = buildTopStoriesShowcaseHtml(effectiveTop);
  applyHasFallback(topBox);

  if (activeNewsFilter === 'top') {
    latestWrapper.hidden = true;
  } else {
    latestWrapper.hidden = false;
    const feedList = remaining.length ? remaining : filtered;
    if (!feedList.length) {
      list.innerHTML = `<p style="color:var(--text-2);">Sin titulares adicionales para ${esc(sym)}.</p>`;
    } else {
      list.innerHTML = feedList.map((n) => buildNewsCardHtml(n, false)).join('');
      applyHasFallback(list);
    }
  }
}

async function loadTopMarketNews() {
  const homeShowcase = document.getElementById('home-top-news-showcase');
  const homeMoreGrid = document.getElementById('home-more-news-grid');
  const globalTabBox = document.getElementById('news-global-top-box');

  try {
    const res = await fetch('/api/news/top');
    const data = await res.json();
    const items = Array.isArray(data?.news) ? data.news : [];
    globalTopNewsCache = items;

    if (!items.length) {
      if (homeShowcase) homeShowcase.innerHTML = '<p style="color:var(--text-2);">Sin artículos destacados en este momento.</p>';
      if (globalTabBox) globalTabBox.innerHTML = '<p style="color:var(--text-2);">Sin artículos destacados en este momento.</p>';
      return;
    }

    const topThree = items.slice(0, 3);
    const rest = items.slice(3, 9);

    if (homeShowcase) {
      homeShowcase.removeAttribute('aria-busy');
      homeShowcase.innerHTML = buildTopStoriesShowcaseHtml(topThree);
      applyHasFallback(homeShowcase);
    }
    if (homeMoreGrid) {
      homeMoreGrid.innerHTML = rest.map((n) => buildNewsCardHtml(n, false)).join('');
      applyHasFallback(homeMoreGrid);
    }
    if (globalTabBox) {
      globalTabBox.innerHTML = items.slice(0, 6).map((n) => buildNewsCardHtml(n, false)).join('');
      applyHasFallback(globalTabBox);
    }
  } catch {
    if (homeShowcase) homeShowcase.innerHTML = '<p class="down">No se pudieron cargar los titulares del mercado.</p>';
  }
}

// CART & PORTFOLIO COMPOSITION SIMULATOR
const simColors = ['#ff9500', '#00d4ff', '#00e676', '#ffd600', '#ff4d4d', '#b388ff', '#64ffda', '#ff80ab'];
const cartDialog = document.getElementById('cart-dialog');

document.getElementById('add-cart-form').addEventListener('submit', (e) => {
  e.preventDefault();
  if (!currentQuote) return;
  const qty = Number(document.getElementById('add-cart-qty').value);
  if (!Number.isFinite(qty) || qty <= 0) return;

  const existing = cartItems.find((x) => x.symbol === currentQuote.symbol);
  if (existing) {
    existing.qty = Number((existing.qty + qty).toFixed(4));
    existing.include = true;
  } else {
    cartItems.push({
      symbol: currentQuote.symbol,
      name: currentQuote.name,
      qty,
      price_usd: currentQuote.price_usd || currentQuote.price,
      include: true,
    });
  }
  syncCartStorage();
  document.getElementById('add-cart-feedback').textContent = `Agregada (${qty} u.)`;
  setTimeout(() => { document.getElementById('add-cart-feedback').textContent = ''; }, 2500);
});

function renderCartEditorLists() {
  const cartEl = document.getElementById('cart-items-list');
  if (!cartItems.length) {
    cartEl.innerHTML = '<p style="color:var(--text-2); font-size:11.5px;">Tu carrito está vacío. Buscá cualquier acción y tocá "+ Al Carrito".</p>';
  } else {
    cartEl.innerHTML = cartItems.map((item, idx) => `
      <div class="cart-item-row">
        <input type="checkbox" data-cart-toggle="${idx}" ${item.include !== false ? 'checked' : ''} aria-label="Incluir ${item.symbol}">
        <div><strong class="amber">${item.symbol}</strong> <span style="color:var(--text-2); font-size:10.5px;">${item.name || ''}</span></div>
        <input type="number" class="qty-input" min="0.01" step="any" value="${item.qty}" data-cart-qty="${idx}" aria-label="Cantidad ${item.symbol}">
        <span class="cyan">USD ${fmtNum((item.price_usd || 0) * item.qty, 0)}</span>
        <button type="button" class="btn-del" data-cart-del="${idx}" aria-label="Quitar ${item.symbol}">✕</button>
      </div>
    `).join('');
  }

  const curEl = document.getElementById('current-items-list');
  if (!currentHoldings.length) {
    curEl.innerHTML = '<p style="color:var(--text-2); font-size:11.5px;">Sin cartera base cargada. Podés agregar posiciones abajo o guardar el carrito como tu cartera actual.</p>';
  } else {
    curEl.innerHTML = currentHoldings.map((item, idx) => `
      <div class="cart-item-row" style="grid-template-columns: 1fr 78px auto auto;">
        <div><strong class="cyan">${item.symbol}</strong> <span style="color:var(--text-2); font-size:10.5px;">${item.name || ''}</span></div>
        <input type="number" class="qty-input" min="0.01" step="any" value="${item.qty}" data-cur-qty="${idx}" aria-label="Cantidad actual ${item.symbol}">
        <span>u.</span>
        <button type="button" class="btn-del" data-cur-del="${idx}" aria-label="Quitar de cartera actual ${item.symbol}">✕</button>
      </div>
    `).join('');
  }
}

async function runCartSimulation() {
  const box = document.getElementById('sim-results-box');
  const activeCart = cartItems.filter((x) => x.include !== false && x.qty > 0);
  if (!activeCart.length && !currentHoldings.length) {
    box.innerHTML = '<p style="color:var(--text-2); font-size:12px;">Agregá acciones al carrito o a tu cartera actual para ver cómo cambia la composición.</p>';
    return;
  }

  box.innerHTML = '<p style="color:var(--cyan); font-size:12px;">Calculando composición en vivo...</p>';
  try {
    const res = await fetch('/api/portfolio/simulate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        current_holdings: currentHoldings.map((x) => ({ symbol: x.symbol, qty: x.qty })),
        cart_items: activeCart.map((x) => ({ symbol: x.symbol, qty: x.qty })),
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      box.innerHTML = `<p class="down">${data.error || 'Error simulando cartera.'}</p>`;
      return;
    }
    renderSimulationOutput(data);
  } catch {
    box.innerHTML = '<p class="down">Error de red al simular la composición.</p>';
  }
}

function renderSimulationOutput(data) {
  const box = document.getElementById('sim-results-box');
  const b = data.before;
  const a = data.after;
  const hasCur = data.has_current;
  const syms = data.positions.map((p) => p.symbol);
  const colorFor = (sym) => simColors[syms.indexOf(sym) % simColors.length];

  const makeBar = (title, weightsMap, totalUsd) => {
    const segs = Object.entries(weightsMap)
      .filter(([, w]) => w > 0)
      .sort((x, y) => y[1] - x[1])
      .map(([sym, w]) => `<div class="stacked-seg" style="width:${w}%; background:${colorFor(sym)};">${w >= 9 ? `${sym} ${w.toFixed(0)}%` : ''}</div>`)
      .join('');
    return `
      <div class="stacked-bar-wrap">
        <div class="stacked-bar-label"><strong>${title}</strong><span class="cyan">USD ${fmtNum(totalUsd, 0)}</span></div>
        <div class="stacked-bar">${segs}</div>
      </div>
    `;
  };

  const legend = syms.map((s) => `<span class="legend-chip"><span class="legend-dot" style="background:${colorFor(s)};"></span>${s}</span>`).join('');

  const barsHtml = `
    ${hasCur ? makeBar('Cartera Actual', b.weights, b.total_usd) : ''}
    ${makeBar(hasCur ? 'Con Carrito (Proyectada)' : 'Composición del Carrito', a.weights, a.total_usd)}
    <div class="legend-chips">${legend}</div>
  `;

  const kpiHtml = `
    <div class="metric-grid" style="margin-block-end:12px;">
      <div class="metric-cell">
        <span>Valor Total</span>
        <strong class="cyan">${hasCur ? `USD ${fmtNum(b.total_usd, 0)} → ` : ''}USD ${fmtNum(a.total_usd, 0)}</strong>
      </div>
      <div class="metric-cell">
        <span>Retorno 1A Pond.</span>
        <strong class="${a.ret_1y_pct >= 0 ? 'up' : 'down'}">${hasCur ? `${fmtNum(b.ret_1y_pct, 1)}% → ` : ''}${fmtNum(a.ret_1y_pct, 1)}%</strong>
      </div>
      <div class="metric-cell">
        <span>Volatilidad Anual</span>
        <strong>${hasCur ? `${fmtNum(b.vol_annual_pct, 1)}% → ` : ''}${fmtNum(a.vol_annual_pct, 1)}%</strong>
      </div>
      <div class="metric-cell">
        <span>Sharpe / Max DD</span>
        <strong>${fmtNum(a.sharpe, 2)} / <span class="down">${fmtNum(a.max_drawdown_pct, 1)}%</span></strong>
      </div>
    </div>
  `;

  const posTable = `
    <div class="table-wrapper" style="margin-block-end:12px;">
      <table>
        <thead>
          <tr><th>Ticker</th><th>Sector</th><th>Cant.</th><th>Valor USD</th><th>Actual %</th><th>Nuevo %</th><th>Cambio</th></tr>
        </thead>
        <tbody>
          ${data.positions.map((p) => {
            const dSign = p.delta_weight_pct > 0 ? '+' : '';
            const dCls = p.delta_weight_pct > 0 ? 'up' : (p.delta_weight_pct < 0 ? 'down' : '');
            return `
              <tr>
                <td><strong style="color:${colorFor(p.symbol)};">${p.symbol}</strong></td>
                <td>${p.sector}</td>
                <td>${fmtNum(p.total_qty, p.total_qty % 1 ? 2 : 0)}</td>
                <td class="cyan">USD ${fmtNum(p.value_after_usd, 0)}</td>
                <td>${fmtNum(p.weight_before_pct, 1)}%</td>
                <td><strong>${fmtNum(p.weight_after_pct, 1)}%</strong></td>
                <td class="${dCls}"><strong>${dSign}${fmtNum(p.delta_weight_pct, 1)}%</strong></td>
              </tr>
            `;
          }).join('')}
        </tbody>
      </table>
    </div>
  `;

  const secHtml = `
    <div style="margin-block-end:12px;">
      <div style="font-size:10.5px; color:var(--accent); font-weight:700; margin-block-end:6px;">COMPOSICIÓN POR SECTOR</div>
      ${data.sectors.map((s) => `
        <div class="bar-row" style="grid-template-columns: 145px 1fr 115px;">
          <span>${s.sector}</span>
          <div class="bar-track"><div class="bar-fill" style="width:${s.after_pct}%; background:var(--cyan);"></div></div>
          <span style="text-align:right;">${hasCur ? `${fmtNum(s.before_pct, 1)}% → ` : ''}<strong>${fmtNum(s.after_pct, 1)}%</strong></span>
        </div>
      `).join('')}
    </div>
  `;

  let svgHtml = '';
  if (a.curve_base100.length >= 2) {
    const W = 540, H = 175, padL = 42, padR = 14, padT = 14, padB = 22;
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const allC = [...(hasCur && b.curve_base100.length ? b.curve_base100 : []), ...a.curve_base100];
    const minC = Math.min(...allC) * 0.97, maxC = Math.max(...allC) * 1.03;
    const toX = (i, len) => padL + (i / (len - 1)) * plotW;
    const toY = (v) => padT + plotH * (1 - (v - minC) / Math.max(maxC - minC, 1e-6));
    const ptsA = a.curve_base100.map((v, i) => `${toX(i, a.curve_base100.length).toFixed(1)},${toY(v).toFixed(1)}`).join(' ');
    const ptsB = hasCur && b.curve_base100.length === a.curve_base100.length
      ? b.curve_base100.map((v, i) => `${toX(i, b.curve_base100.length).toFixed(1)},${toY(v).toFixed(1)}`).join(' ')
      : '';
    svgHtml = `
      <svg viewBox="0 0 ${W} ${H}" style="width:100%; height:auto; background:#070a10; border:1px solid var(--border);">
        <text x="${padL + 6}" y="14" fill="#ff9500" font-size="10" font-weight="700">━━ ${hasCur ? 'Con Carrito' : 'Carrito'} (Base 100 · 1A)</text>
        ${ptsB ? `<text x="${padL + 170}" y="14" fill="#00d4ff" font-size="10">┅┅ Cartera Actual</text><polyline fill="none" stroke="#00d4ff" stroke-width="1.8" stroke-dasharray="4,3" points="${ptsB}"/>` : ''}
        <polyline fill="none" stroke="#ff9500" stroke-width="2.2" points="${ptsA}"/>
        <text x="${padL - 5}" y="${toY(maxC) + 8}" fill="#6c7c99" font-size="9.5" text-anchor="end">${fmtNum(maxC, 0)}</text>
        <text x="${padL - 5}" y="${toY(minC)}" fill="#6c7c99" font-size="9.5" text-anchor="end">${fmtNum(minC, 0)}</text>
      </svg>
    `;
  }

  box.innerHTML = `${barsHtml}${kpiHtml}${posTable}${secHtml}${svgHtml}`;
}

document.getElementById('btn-open-cart').addEventListener('click', () => {
  renderCartEditorLists();
  runCartSimulation();
  if (!cartDialog.open) cartDialog.showModal();
});

cartDialog.addEventListener('close', () => {
  cartDialog.returnValue = '';
});

document.getElementById('cart-items-list').addEventListener('change', (e) => {
  if (e.target.dataset.cartToggle !== undefined) {
    cartItems[Number(e.target.dataset.cartToggle)].include = e.target.checked;
    syncCartStorage();
    runCartSimulation();
  } else if (e.target.dataset.cartQty !== undefined) {
    const val = Number(e.target.value);
    if (val > 0) {
      cartItems[Number(e.target.dataset.cartQty)].qty = val;
      syncCartStorage();
      renderCartEditorLists();
      runCartSimulation();
    }
  }
});

document.getElementById('cart-items-list').addEventListener('click', (e) => {
  const del = e.target.closest('[data-cart-del]');
  if (!del) return;
  cartItems.splice(Number(del.dataset.cartDel), 1);
  syncCartStorage();
  renderCartEditorLists();
  runCartSimulation();
});

document.getElementById('current-items-list').addEventListener('change', (e) => {
  if (e.target.dataset.curQty !== undefined) {
    const val = Number(e.target.value);
    if (val > 0) {
      currentHoldings[Number(e.target.dataset.curQty)].qty = val;
      syncCartStorage();
      runCartSimulation();
    }
  }
});

document.getElementById('current-items-list').addEventListener('click', (e) => {
  const del = e.target.closest('[data-cur-del]');
  if (!del) return;
  currentHoldings.splice(Number(del.dataset.curDel), 1);
  syncCartStorage();
  renderCartEditorLists();
  runCartSimulation();
});

document.getElementById('add-current-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const sym = document.getElementById('cur-sym-input').value.trim().toUpperCase();
  const qty = Number(document.getElementById('cur-qty-input').value);
  if (!sym || qty <= 0) return;
  const existing = currentHoldings.find((x) => x.symbol === sym);
  if (existing) existing.qty = Number((existing.qty + qty).toFixed(4));
  else currentHoldings.push({ symbol: sym, qty });
  document.getElementById('cur-sym-input').value = '';
  syncCartStorage();
  renderCartEditorLists();
  runCartSimulation();
});

document.getElementById('btn-save-as-current').addEventListener('click', () => {
  const activeCart = cartItems.filter((x) => x.include !== false && x.qty > 0);
  if (!activeCart.length) return;
  for (const c of activeCart) {
    const ex = currentHoldings.find((h) => h.symbol === c.symbol);
    if (ex) ex.qty = Number((ex.qty + c.qty).toFixed(4));
    else currentHoldings.push({ symbol: c.symbol, name: c.name, qty: c.qty });
  }
  cartItems = [];
  syncCartStorage();
  renderCartEditorLists();
  runCartSimulation();
});

document.getElementById('btn-clear-cart').addEventListener('click', () => {
  cartItems = [];
  syncCartStorage();
  renderCartEditorLists();
  runCartSimulation();
});

document.getElementById('btn-clear-current').addEventListener('click', () => {
  currentHoldings = [];
  syncCartStorage();
  renderCartEditorLists();
  runCartSimulation();
});

// Search Autocomplete & IME-safe Enter
const searchForm = document.getElementById('stock-search-form');
const searchInput = document.getElementById('stock-search-input');
const suggestionsBox = document.getElementById('search-suggestions');
let searchTimer = null;
let activeSuggestionIdx = -1;
let currentSuggestions = [];

function hideSuggestions() {
  suggestionsBox.hidden = true;
  searchInput.setAttribute('aria-expanded', 'false');
  activeSuggestionIdx = -1;
}

function renderSuggestions(items) {
  currentSuggestions = items;
  activeSuggestionIdx = -1;
  if (!items.length) { hideSuggestions(); return; }
  suggestionsBox.innerHTML = items.map((item, idx) => {
    const metaParts = [item.exchange, item.currency, item.isin ? `ISIN ${item.isin}` : ''].filter(Boolean);
    return `
      <li>
        <button type="button" class="suggestion-item" data-sym="${esc(item.symbol)}" data-idx="${idx}">
          <strong>${esc(item.symbol)}</strong>
          <span>${esc(item.name)}</span>
          <small>${esc(metaParts.join(' · '))}</small>
        </button>
      </li>
    `;
  }).join('');
  suggestionsBox.hidden = false;
  searchInput.setAttribute('aria-expanded', 'true');
}

searchInput.addEventListener('input', () => {
  document.getElementById('search-error').hidden = true;
  const q = searchInput.value.trim();
  clearTimeout(searchTimer);
  if (!q) { hideSuggestions(); return; }
  searchTimer = setTimeout(async () => {
    try {
      const res = await fetch(`/api/stocks/search?q=${encodeURIComponent(q)}`);
      if (!res.ok) return;
      const data = await res.json();
      if (document.activeElement === searchInput) renderSuggestions(data.results || []);
    } catch {}
  }, 180);
});

searchInput.addEventListener('keydown', (event) => {
  const buttons = Array.from(suggestionsBox.querySelectorAll('.suggestion-item'));
  if (event.key === 'ArrowDown' && !suggestionsBox.hidden && buttons.length) {
    event.preventDefault();
    activeSuggestionIdx = (activeSuggestionIdx + 1) % buttons.length;
    buttons.forEach((b, i) => b.classList.toggle('is-active', i === activeSuggestionIdx));
  } else if (event.key === 'ArrowUp' && !suggestionsBox.hidden && buttons.length) {
    event.preventDefault();
    activeSuggestionIdx = (activeSuggestionIdx - 1 + buttons.length) % buttons.length;
    buttons.forEach((b, i) => b.classList.toggle('is-active', i === activeSuggestionIdx));
  } else if (event.key === 'Escape') {
    hideSuggestions();
  } else if (event.key === 'Enter') {
    event.preventDefault();
    if (event.isComposing || event.keyCode === 229) return;
    if (!suggestionsBox.hidden && activeSuggestionIdx >= 0 && currentSuggestions[activeSuggestionIdx]) {
      const chosen = currentSuggestions[activeSuggestionIdx].symbol;
      searchInput.value = chosen;
      hideSuggestions();
      loadLiveStock(chosen);
    } else {
      searchForm.requestSubmit();
    }
  }
});

searchForm.addEventListener('submit', (e) => {
  e.preventDefault();
  const q = searchInput.value.trim();
  if (!q) return;
  hideSuggestions();
  loadLiveStock(q);
});

suggestionsBox.addEventListener('click', (e) => {
  const btn = e.target.closest('.suggestion-item[data-sym]');
  if (!btn) return;
  const sym = btn.dataset.sym;
  searchInput.value = sym;
  hideSuggestions();
  loadLiveStock(sym);
});

document.addEventListener('click', (e) => {
  if (!e.target.closest('.stock-search')) hideSuggestions();
});

document.querySelectorAll('.tf-btn[data-tf]').forEach((btn) => {
  btn.addEventListener('click', () => loadPeriodHistory(btn.dataset.tf));
});

document.getElementById('custom-range-form').addEventListener('submit', (e) => {
  e.preventDefault();
  const start = document.getElementById('range-start').value;
  const end = document.getElementById('range-end').value;
  if (start && end) loadPeriodHistory('CUSTOM', start, end);
});

// PER-STOCK POSITIVE / NEGATIVE CORRELATIONS TAB
async function loadStockCorrelations(symbol, period = '6M') {
  const readout = document.getElementById('corr-hover-readout');
  const posBox = document.getElementById('corr-positive-list');
  const negBox = document.getElementById('corr-negative-list');
  readout.innerHTML = `<span class="cyan">Calculando relaciones en vivo para ${esc(symbol)} (${esc(period)})...</span>`;
  posBox.innerHTML = '<p style="color:var(--text-2); font-size:11.5px;">Cargando...</p>';
  negBox.innerHTML = '<p style="color:var(--text-2); font-size:11.5px;">Cargando...</p>';

  try {
    const res = await fetch(`/api/stocks/correlations/${encodeURIComponent(symbol)}?period=${encodeURIComponent(period)}`);
    const data = await res.json();
    if (!res.ok) {
      readout.innerHTML = `<span class="down">${esc(data.error || 'Error calculando relaciones.')}</span>`;
      posBox.innerHTML = '';
      negBox.innerHTML = '';
      return;
    }
    currentCorrData = data;
    renderStockCorrelations();
  } catch {
    readout.innerHTML = '<span class="down">Error consultando correlaciones en vivo.</span>';
  }
}

function renderCorrRowList(items, isPositive) {
  if (!items.length) {
    return `<p style="color:var(--text-2); font-size:11.5px;">No se detectaron relaciones ${isPositive ? 'positivas' : 'negativas'} significativas en este período.</p>`;
  }
  const cls = isPositive ? 'up' : 'down';
  const fill = isPositive ? '#00e676' : '#ff4d4d';
  return items.map((item) => {
    const pctWidth = Math.min(100, Math.round(Math.abs(item.corr) * 100));
    const rStr = `${item.corr >= 0 ? '+' : ''}${item.corr.toFixed(2)}`;
    const chgCls = item.change_1d >= 0 ? 'up' : 'down';
    const chgSign = item.change_1d >= 0 ? '+' : '';
    const indTag = item.same_industry
      ? '<span class="ind-badge same">Misma ind.</span>'
      : '<span class="ind-badge other">Otra ind.</span>';
    return `
      <div class="corr-row">
        <button type="button" class="link-sym" data-open-sym="${esc(item.symbol)}">${esc(item.symbol)}</button>
        <div style="display:flex; align-items:center; gap:5px; min-inline-size:0;">
          <span style="color:var(--text-1); overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${esc(item.name)}</span>
          ${indTag}
        </div>
        <div style="display:flex; align-items:center; gap:5px;">
          <div class="bar-track" style="flex:1; height:7px;"><div class="bar-fill" style="width:${pctWidth}%; background:${fill};"></div></div>
          <strong class="${cls}" style="min-inline-size:38px; text-align:right;">${rStr}</strong>
        </div>
        <span class="${chgCls}" style="text-align:right;">${chgSign}${fmtNum(item.change_1d, 1)}%</span>
        <button
          type="button"
          class="btn-mini-cart"
          data-quick-cart="${esc(item.symbol)}"
          data-quick-name="${esc(item.name)}"
          data-quick-price="${item.price ?? 0}"
          aria-label="Sumar ${esc(item.symbol)} al carrito"
        >+ Carrito</button>
      </div>
    `;
  }).join('');
}

function renderStockCorrelations() {
  const data = currentCorrData;
  if (!data) return;

  const readout = document.getElementById('corr-hover-readout');
  const posList = (data.positive || []);
  const negList = (data.negative || []);
  document.getElementById('corr-positive-list').innerHTML = renderCorrRowList(posList, true);
  document.getElementById('corr-negative-list').innerHTML = renderCorrRowList(negList, false);

  const defaultMsg = `
    <span><strong>${esc(data.symbol)}</strong> · Industria: <strong class="cyan">${esc(data.industry || 'Mercado')}</strong> · ${esc(data.period)} (<span class="up">${posList.length} (+)</span> / <span class="down">${negList.length} (-)</span>)</span>
    <span>Arriba: misma industria · Abajo: otra industria</span>
  `;
  readout.innerHTML = defaultMsg;

  const svg = document.getElementById('stock-corr-svg');
  const cx = 340, cy = 205;
  const showPos = activeCorrFilter === 'ALL' || activeCorrFilter === 'POS';
  const showNeg = activeCorrFilter === 'ALL' || activeCorrFilter === 'NEG';
  const posRaw = showPos ? posList : [];
  const negRaw = showNeg ? negList : [];

  const posSame = posRaw.filter((x) => x.same_industry).slice(0, 4);
  const posOther = posRaw.filter((x) => !x.same_industry).slice(0, 4);
  const negSame = negRaw.filter((x) => x.same_industry).slice(0, 4);
  const negOther = negRaw.filter((x) => !x.same_industry).slice(0, 4);

  const placed = [];
  const layoutQuadrant = (arr, isPos, isTop) => {
    const count = arr.length;
    if (!count) return;
    const ys = isTop
      ? (count === 1 ? [112] : count === 2 ? [82, 142] : count === 3 ? [64, 112, 160] : arr.map((_, i) => 56 + (i / (count - 1)) * 112))
      : (count === 1 ? [300] : count === 2 ? [270, 330] : count === 3 ? [252, 300, 348] : arr.map((_, i) => 244 + (i / (count - 1)) * 112));
    arr.forEach((item, i) => {
      const absR = Math.min(Math.abs(item.corr), 1);
      const xDist = 114 + (1 - absR) * 150;
      placed.push({
        ...item,
        isPos,
        absR,
        x: isPos ? (cx + xDist) : (cx - xDist),
        y: ys[i],
        color: isPos ? '#00e676' : '#ff4d4d',
      });
    });
  };

  layoutQuadrant(posSame, true, true);
  layoutQuadrant(posOther, true, false);
  layoutQuadrant(negSame, false, true);
  layoutQuadrant(negOther, false, false);

  const edgesHtml = placed.map((n, idx) => `
    <line
      class="corr-edge"
      data-edge-idx="${idx}"
      x1="${cx}" y1="${cy}"
      x2="${n.x.toFixed(1)}" y2="${n.y.toFixed(1)}"
      stroke="${n.color}"
      stroke-width="${(1.4 + n.absR * 2.8).toFixed(1)}"
      stroke-opacity="0.72"
      ${n.isPos ? '' : 'stroke-dasharray="5,3"'}
    />
  `).join('');

  const nodesHtml = placed.map((n, idx) => {
    const rStr = `${n.corr >= 0 ? '+' : ''}${n.corr.toFixed(2)}`;
    const indDot = n.same_industry ? '● ' : '';
    return `
      <g
        class="corr-node"
        data-corr-idx="${idx}"
        data-open-sym="${esc(n.symbol)}"
        tabindex="0"
        role="button"
        aria-label="Abrir ${esc(n.symbol)}, correlación ${rStr}, ${n.same_industry ? 'misma industria' : 'otra industria'}"
      >
        <rect x="${(n.x - 40).toFixed(1)}" y="${(n.y - 15).toFixed(1)}" width="80" height="30" fill="#121824" stroke="${n.color}" stroke-width="${n.same_industry ? '2' : '1.4'}" />
        <text x="${n.x.toFixed(1)}" y="${(n.y - 2).toFixed(1)}" fill="#f3f6fc" font-size="10.5" font-weight="800" text-anchor="middle">${indDot}${esc(n.symbol)}</text>
        <text x="${n.x.toFixed(1)}" y="${(n.y + 10.5).toFixed(1)}" fill="${n.color}" font-size="9.5" font-weight="700" text-anchor="middle">${rStr}</text>
      </g>
    `;
  }).join('');

  svg.innerHTML = `
    <title>Mapa de relaciones positivas y negativas para ${esc(data.symbol)} separadas por industria</title>
    <line x1="${cx}" y1="28" x2="${cx}" y2="394" stroke="#263147" stroke-width="1.3" stroke-dasharray="4,4" />
    <line id="industry-separator-line" x1="16" y1="${cy}" x2="664" y2="${cy}" stroke="#00d4ff" stroke-width="1.4" stroke-dasharray="6,4" stroke-opacity="0.82" />
    <text x="18" y="21" fill="#ff4d4d" font-size="10.5" font-weight="700">◄ INVERSA / NEGATIVA (-)</text>
    <text x="${cx}" y="21" fill="#00d4ff" font-size="10" font-weight="700" text-anchor="middle">${esc(data.industry || 'Mercado')}</text>
    <text x="662" y="21" fill="#00e676" font-size="10.5" font-weight="700" text-anchor="end">POSITIVA (+) ►</text>
    <text x="18" y="198" fill="#00d4ff" font-size="9.5" font-weight="700">▲ MISMA INDUSTRIA</text>
    <text x="662" y="198" fill="#00d4ff" font-size="9.5" font-weight="700" text-anchor="end">▲ MISMA INDUSTRIA</text>
    <text x="18" y="219" fill="#6c7c99" font-size="9.5" font-weight="700">▼ OTRA INDUSTRIA</text>
    <text x="662" y="219" fill="#6c7c99" font-size="9.5" font-weight="700" text-anchor="end">▼ OTRA INDUSTRIA</text>
    ${edgesHtml}
    ${nodesHtml}
    <g>
      <rect x="${cx - 48}" y="${cy - 20}" width="96" height="40" fill="#1a2233" stroke="#ff9500" stroke-width="2.4" />
      <text x="${cx}" y="${cy - 2}" fill="#ff9500" font-size="12" font-weight="800" text-anchor="middle">${esc(data.symbol)}</text>
      <text x="${cx}" y="${cy + 13}" fill="#a9b7d0" font-size="9.5" text-anchor="middle">BASE · ${esc(data.period)}</text>
    </g>
  `;

  const edges = Array.from(svg.querySelectorAll('.corr-edge'));
  svg.querySelectorAll('.corr-node').forEach((nodeEl) => {
    const idx = Number(nodeEl.dataset.corrIdx);
    const item = placed[idx];
    const highlight = () => {
      edges.forEach((eEl, eIdx) => {
        eEl.setAttribute('stroke-opacity', eIdx === idx ? '1' : '0.18');
        if (eIdx === idx) eEl.setAttribute('stroke-width', (2.6 + item.absR * 3.2).toFixed(1));
      });
      const chgSign = item.change_1d >= 0 ? '+' : '';
      const relCls = item.isPos ? 'up' : 'down';
      const indCls = item.same_industry ? 'cyan' : '';
      const indLabel = item.same_industry ? `Misma industria (${item.industry})` : `Otra industria (${item.industry})`;
      readout.innerHTML = `
        <span><strong>${esc(item.symbol)}</strong> · ${esc(item.name)} · <span class="${indCls}">${esc(indLabel)}</span> · ${esc(item.currency)} <strong class="cyan">${fmtNum(item.price, 2)}</strong> (<span class="${item.change_1d >= 0 ? 'up' : 'down'}">${chgSign}${fmtNum(item.change_1d, 2)}%</span>)</span>
        <span class="${relCls}">Correlación: <strong>${item.corr >= 0 ? '+' : ''}${item.corr.toFixed(3)}</strong></span>
      `;
    };
    const reset = () => {
      edges.forEach((eEl, eIdx) => {
        eEl.setAttribute('stroke-opacity', '0.72');
        eEl.setAttribute('stroke-width', (1.4 + placed[eIdx].absR * 2.8).toFixed(1));
      });
      readout.innerHTML = defaultMsg;
    };
    nodeEl.addEventListener('pointerenter', highlight);
    nodeEl.addEventListener('focus', highlight);
    nodeEl.addEventListener('pointerleave', reset);
    nodeEl.addEventListener('blur', reset);
    nodeEl.addEventListener('keydown', (ev) => {
      if (ev.key === 'Enter') loadLiveStock(item.symbol);
      if (ev.key === ' ') ev.preventDefault();
    });
    nodeEl.addEventListener('keyup', (ev) => {
      if (ev.key === ' ') loadLiveStock(item.symbol);
    });
  });
}

document.querySelectorAll('.corr-tf-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    activeCorrPeriod = btn.dataset.corrTf;
    document.querySelectorAll('.corr-tf-btn').forEach((b) => b.setAttribute('aria-pressed', String(b === btn)));
    if (currentQuote) loadStockCorrelations(currentQuote.symbol, activeCorrPeriod);
  });
});

document.querySelectorAll('.corr-filter-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    activeCorrFilter = btn.dataset.corrFilter;
    document.querySelectorAll('.corr-filter-btn').forEach((b) => b.setAttribute('aria-pressed', String(b === btn)));
    renderStockCorrelations();
  });
});

document.getElementById('panel-corr').addEventListener('click', (e) => {
  const openBtn = e.target.closest('[data-open-sym]');
  if (openBtn) {
    loadLiveStock(openBtn.dataset.openSym);
    return;
  }
  const cartBtn = e.target.closest('[data-quick-cart]');
  if (cartBtn) {
    const sym = cartBtn.dataset.quickCart;
    const name = cartBtn.dataset.quickName || sym;
    const priceUsd = Number(cartBtn.dataset.quickPrice) || 0;
    const ex = cartItems.find((x) => x.symbol === sym);
    if (ex) {
      ex.qty = Number((ex.qty + 1).toFixed(4));
      ex.include = true;
    } else {
      cartItems.push({ symbol: sym, name, qty: 1, price_usd: priceUsd, include: true });
    }
    syncCartStorage();
    cartBtn.textContent = '✓ En carrito';
    setTimeout(() => { cartBtn.textContent = '+ Carrito'; }, 1800);
  }
});

// ALL-STOCKS MARKET MAP & INDEX CORRELATION NETWORK DIALOG
const mapDialog = document.getElementById('map-dialog');

mapDialog.addEventListener('close', () => {
  mapDialog.returnValue = '';
});

function syncMapControlStates() {
  document.querySelectorAll('.idx-pill').forEach((btn) => {
    btn.setAttribute('aria-pressed', String(selectedMapIndices.includes(btn.dataset.idx)));
  });
  const allSelected = ALL_INDEX_IDS.every((id) => selectedMapIndices.includes(id));
  document.getElementById('btn-map-all-indices').setAttribute('aria-pressed', String(allSelected));

  document.querySelectorAll('.map-mode-btn').forEach((btn) => {
    btn.setAttribute('aria-pressed', String(btn.dataset.mapMode === activeMapMode));
  });
  document.querySelectorAll('.map-metric-btn').forEach((btn) => {
    btn.setAttribute('aria-pressed', String(btn.dataset.mapMetric === activeMapMetric));
  });
  document.querySelectorAll('.net-filter-btn').forEach((btn) => {
    btn.setAttribute('aria-pressed', String(btn.dataset.netFilter === activeNetFilter));
  });

  document.getElementById('map-treemap-view').hidden = activeMapMode !== 'treemap';
  document.getElementById('map-network-view').hidden = activeMapMode !== 'network';
  document.getElementById('map-metric-group').hidden = activeMapMode !== 'treemap';
}

function treemapTileBg(pct) {
  if (pct >= 3.5) return '#5f9e41';
  if (pct >= 1.5) return '#4b7a35';
  if (pct >= 0.6) return '#406630';
  if (pct > 0.05) return '#354f2b';
  if (pct >= -0.05) return '#2e323b';
  if (pct > -0.75) return '#4e3038';
  if (pct > -2.0) return '#653945';
  if (pct > -4.0) return '#a05163';
  return '#c8647b';
}

function fmtMapPct(pct, includeSpace = true) {
  const val = Number(pct || 0);
  const sign = val > 0 ? '+' : '';
  const num = val.toFixed(2).replace('.', ',');
  return `${sign}${num}${includeSpace ? ' %' : '%'}`;
}

function layoutSquarified(items, x, y, w, h) {
  const valid = items
    .filter((it) => it && Number(it.weight) > 0)
    .sort((a, b) => b.weight - a.weight);
  const out = [];
  if (!valid.length || w <= 0 || h <= 0) return out;

  const totalWeight = valid.reduce((acc, it) => acc + it.weight, 0);
  if (totalWeight <= 0) return out;

  const scale = (w * h) / totalWeight;
  const scaled = valid.map((it) => ({ ...it, area: it.weight * scale }));

  const worstRatio = (row, side) => {
    if (!row.length || side <= 0) return Infinity;
    let sum = 0;
    let maxA = 0;
    let minA = Infinity;
    for (let i = 0; i < row.length; i++) {
      const a = row[i].area;
      sum += a;
      if (a > maxA) maxA = a;
      if (a < minA) minA = a;
    }
    if (sum <= 0 || minA <= 0) return Infinity;
    const s2 = side * side;
    const sum2 = sum * sum;
    return Math.max((s2 * maxA) / sum2, sum2 / (s2 * minA));
  };

  let rx = x, ry = y, rw = w, rh = h;
  let idx = 0;

  while (idx < scaled.length && rw > 0 && rh > 0) {
    const vertical = rw >= rh;
    const side = vertical ? rh : rw;
    const row = [scaled[idx]];
    let best = worstRatio(row, side);
    idx++;

    while (idx < scaled.length) {
      const candidate = row.concat(scaled[idx]);
      const nextRatio = worstRatio(candidate, side);
      if (nextRatio <= best) {
        row.push(scaled[idx]);
        best = nextRatio;
        idx++;
      } else {
        break;
      }
    }

    const isFinalStrip = idx >= scaled.length;
    const rowArea = row.reduce((acc, it) => acc + it.area, 0);
    const thickness = side > 0 ? rowArea / side : 0;

    if (vertical) {
      const colW = isFinalStrip ? rw : Math.min(rw, thickness);
      let cy = ry;
      for (let i = 0; i < row.length; i++) {
        const isLast = i === row.length - 1;
        const ch = isLast ? Math.max(0, ry + rh - cy) : (colW > 0 ? row[i].area / colW : 0);
        out.push({ item: row[i], x: rx, y: cy, w: colW, h: ch });
        cy += ch;
      }
      rx += colW;
      rw = Math.max(0, rw - colW);
    } else {
      const rowH = isFinalStrip ? rh : Math.min(rh, thickness);
      let cx = rx;
      for (let i = 0; i < row.length; i++) {
        const isLast = i === row.length - 1;
        const cw = isLast ? Math.max(0, rx + rw - cx) : (rowH > 0 ? row[i].area / rowH : 0);
        out.push({ item: row[i], x: cx, y: ry, w: cw, h: rowH });
        cx += cw;
      }
      ry += rowH;
      rh = Math.max(0, rh - rowH);
    }
  }
  return out;
}

function renderTreemapSkeleton(canvas) {
  const blocks = Array.from({ length: 8 }, () => `
    <div class="treemap-skel-sector">
      <div class="skel treemap-skel-head"></div>
      <div class="treemap-skel-tiles">
        <div class="skel"></div>
        <div class="skel"></div>
        <div class="skel"></div>
        <div class="skel"></div>
      </div>
    </div>
  `).join('');
  canvas.innerHTML = `<div class="treemap-skel-grid" role="status" aria-label="Cargando mapa sectorial en vivo">${blocks}</div>`;
}

function renderMarketMap() {
  syncMapControlStates();
  const data = currentMarketMapData;
  const readout = document.getElementById('map-hover-readout');
  if (!data) return;

  const idxLabels = (data.selected_indices || [])
    .map((id) => (data.available_indices || []).find((x) => x.id === id)?.label || id)
    .join(' + ');

  const legendHtml = `
    <div class="color-legend">
      <span class="swatch" style="background:#c8647b;">≤ -4%</span>
      <span class="swatch" style="background:#a05163;">-2%</span>
      <span class="swatch" style="background:#653945;">-1%</span>
      <span class="swatch" style="background:#2e323b;">0%</span>
      <span class="swatch" style="background:#406630;">+1%</span>
      <span class="swatch" style="background:#4b7a35;">+2%</span>
      <span class="swatch" style="background:#5f9e41;">≥ +3,5%</span>
    </div>
  `;

  const sectorCount = (data.sectors || []).length;
  const defaultSummary = `<span><strong>${data.total_stocks} acciones en vivo</strong>${sectorCount ? ` · ${sectorCount} sectores` : ''} (${esc(idxLabels)}) · Variación <strong>${esc(activeMapMetric)}</strong> · Clic en cualquier acción para analizarla</span>`;
  const setMapReadout = (htmlStr) => {
    readout.innerHTML = `${htmlStr}${legendHtml}`;
  };
  setMapReadout(defaultSummary);

  if (activeMapMode === 'treemap') {
    const canvas = document.getElementById('map-treemap-canvas');
    const W = Math.max(960, Math.round(canvas.clientWidth || 1320));
    const H = Math.max(540, Math.round(canvas.clientHeight || 620));
    const outerPad = 8;
    const sectorGap = 9;
    const headerH = 22;

    // Group stocks by GICS sector and attach weighted sector metric_change
    const sectorMetaMap = new Map((data.sectors || []).map((s) => [s.sector, s]));
    const bySector = new Map();
    for (const st of (data.stocks || [])) {
      const sec = st.sector || 'Other';
      if (!bySector.has(sec)) bySector.set(sec, []);
      bySector.get(sec).push(st);
    }

    const sectorNodes = [];
    for (const [sector, stocks] of bySector.entries()) {
      const meta = sectorMetaMap.get(sector);
      const rawMcap = meta
        ? Number(meta.total_mcap_usd || 0)
        : stocks.reduce((acc, s) => acc + Math.max(Number(s.market_cap_usd || 0), 1e9), 0);
      let secChg = 0;
      if (meta && typeof meta.metric_change === 'number') {
        secChg = meta.metric_change;
      } else {
        let wSum = 0, cSum = 0;
        for (const s of stocks) {
          const mc = Math.max(Number(s.market_cap_usd || 0), 1e9);
          wSum += mc;
          cSum += mc * Number(s.metric_change || 0);
        }
        secChg = wSum > 0 ? cSum / wSum : 0;
      }
      sectorNodes.push({
        sector,
        stocks,
        metric_change: secChg,
        total_mcap_usd: rawMcap,
        weight: Math.pow(Math.max(rawMcap, 5e9), 0.78),
      });
    }

    const sectorRects = layoutSquarified(
      sectorNodes,
      outerPad,
      outerPad,
      W - outerPad * 2,
      H - outerPad * 2
    );

    const stockLookup = [];
    const sectorHtml = sectorRects.map((sr) => {
      const sec = sr.item;
      const halfGap = sectorGap / 2;
      const sx = sr.x + halfGap;
      const sy = sr.y + halfGap;
      const sw = Math.max(0, sr.w - sectorGap);
      const sh = Math.max(0, sr.h - sectorGap);
      if (sw < 18 || sh < 28) return '';

      const bodyH = Math.max(4, sh - headerH);
      const weightedStocks = sec.stocks.map((st) => ({
        stock: st,
        weight: Math.pow(Math.max(Number(st.market_cap_usd || 0), 5e8), 0.65),
      }));
      const tileRects = layoutSquarified(weightedStocks, 0, 0, sw, bodyH);

      const secChg = Number(sec.metric_change || 0);
      const secCls = secChg > 0.005 ? 'up' : (secChg < -0.005 ? 'down' : 'flat');
      const secTitle = sw < 125 ? sec.sector.replace('Consumer ', 'Cons. ').replace('Communication ', 'Comm. ').replace('Financial ', 'Fin. ').replace('Basic ', '') : sec.sector;

      const tilesHtml = tileRects.map((tr) => {
        const st = tr.item.stock;
        const tileIdx = stockLookup.length;
        stockLookup.push(st);
        const pct = Number(st.metric_change || 0);
        const tw = tr.w;
        const th = tr.h;

        const leftPct = ((tr.x / sw) * 100).toFixed(4);
        const topPct = ((tr.y / bodyH) * 100).toFixed(4);
        const wPct = ((tw / sw) * 100).toFixed(4);
        const hPct = ((th / bodyH) * 100).toFixed(4);

        const isVertical = th > tw * 1.45 && tw >= 15 && tw < 42 && th >= 30;
        const isBlank = !isVertical && (tw < 22 || th < 14);

        let cls = 'treemap-tile';
        let innerHtml = '';
        let padStyle = '';

        if (isBlank) {
          cls += ' is-blank';
        } else if (isVertical) {
          cls += ' is-vertical';
          const vSize = Math.max(8, Math.min(11.5, tw * 0.56, th / Math.max(st.symbol.length * 0.72, 3.2)));
          innerHtml = `<strong style="font-size:${vSize.toFixed(1)}px;">${esc(st.symbol)}</strong>`;
        } else {
          const showPct = tw >= 40 && th >= 30;
          const symLen = Math.max(st.symbol.length, 3);
          const maxSymByW = (tw - 8) / (symLen * 0.66);
          const maxSymByH = showPct ? (th - 10) * 0.42 : (th - 4) * 0.72;
          const symSize = Math.max(8.5, Math.min(18.5, maxSymByW, maxSymByH));
          const pctSize = Math.max(8.5, Math.min(14.5, symSize * 0.84, (tw - 8) / 5.4));
          const padY = th >= 52 ? 5 : (th >= 28 ? 3 : 1);
          const padX = tw >= 60 ? 6 : (tw >= 36 ? 4 : 2);
          padStyle = `padding:${padY}px ${padX}px;`;
          const pctStr = fmtMapPct(pct, tw >= 64);
          innerHtml = `
            <strong style="font-size:${symSize.toFixed(1)}px;">${esc(st.symbol)}</strong>
            ${showPct ? `<span style="font-size:${pctSize.toFixed(1)}px;">${esc(pctStr)}</span>` : ''}
          `;
        }

        return `
          <button
            type="button"
            class="${cls}"
            data-open-sym="${esc(st.symbol)}"
            data-tile-idx="${tileIdx}"
            aria-label="Abrir ${esc(st.symbol)} (${esc(st.name)}, ${esc(sec.sector)}), ${esc(fmtMapPct(pct))}"
            style="left:${leftPct}%; top:${topPct}%; width:${wPct}%; height:${hPct}%; background:${treemapTileBg(pct)}; ${padStyle}"
          >${innerHtml}</button>
        `;
      }).join('');

      const sLeft = ((sx / W) * 100).toFixed(4);
      const sTop = ((sy / H) * 100).toFixed(4);
      const sW = ((sw / W) * 100).toFixed(4);
      const sH = ((sh / H) * 100).toFixed(4);

      return `
        <section class="treemap-sector" aria-label="${esc(sec.sector)} ${esc(fmtMapPct(secChg))}" style="left:${sLeft}%; top:${sTop}%; width:${sW}%; height:${sH}%;">
          <div class="treemap-sector-head" title="${esc(sec.sector)} ${esc(fmtMapPct(secChg))}">
            <span class="sec-name">${esc(secTitle)}</span>
            <span class="sec-chg ${secCls}">${esc(fmtMapPct(secChg))}</span>
          </div>
          <div class="treemap-sector-body">${tilesHtml}</div>
        </section>
      `;
    }).join('');

    canvas.innerHTML = sectorHtml || '<p style="color:var(--text-2); padding:20px;">Sin acciones disponibles para los índices elegidos.</p>';

    canvas.querySelectorAll('.treemap-tile').forEach((tile) => {
      const st = stockLookup[Number(tile.dataset.tileIdx)];
      if (!st) return;
      const showInfo = () => {
        setMapReadout(`
          <span>
            <strong class="amber">${esc(st.symbol)}</strong> ${esc(st.name)} · <span class="cyan">${esc(st.sector || 'Other')}</span> · ${esc(st.index_label)}
            · ${esc(st.currency)} <strong>${fmtNum(st.price, 2)}</strong>
            · 1D: <strong class="${st.change_1d >= 0 ? 'up' : 'down'}">${esc(fmtMapPct(st.change_1d, false))}</strong>
            · 1A: <strong class="${st.change_1y >= 0 ? 'up' : 'down'}">${esc(fmtMapPct(st.change_1y, false))}</strong>
            · Cap: USD ${fmtCompact(st.market_cap_usd)}
          </span>
        `);
      };
      tile.addEventListener('pointerenter', showInfo);
      tile.addEventListener('focus', showInfo);
      tile.addEventListener('pointerleave', () => setMapReadout(defaultSummary));
    });
  } else {
    renderIndexCorrelationNetwork(data, setMapReadout, defaultSummary);
  }
}

function renderIndexCorrelationNetwork(data, setMapReadout, defaultSummary) {
  const corr = data.correlations || {};
  const nodes = corr.nodes || [];
  const links = (corr.links || []).filter((l) => {
    if (activeNetFilter === 'POS') return l.corr > 0;
    if (activeNetFilter === 'NEG') return l.corr < 0;
    return true;
  });

  const posPairs = corr.top_positive_pairs || [];
  const negPairs = corr.top_negative_pairs || [];

  const renderPairsTable = (pairs, isPos) => {
    if (!pairs.length) {
      return `<p style="color:var(--text-2); font-size:11.5px;">Sin pares ${isPos ? 'positivos' : 'negativos'} relevantes entre las líderes elegidas.</p>`;
    }
    const cls = isPos ? 'up' : 'down';
    return `<div class="table-wrapper" style="max-block-size:210px;"><table><thead><tr><th scope="col">Par de Acciones</th><th scope="col">Correlación (6M)</th></tr></thead><tbody>${
      pairs.map((p) => `
        <tr>
          <td>
            <button type="button" class="link-sym" data-open-sym="${esc(p.source)}">${esc(p.source)}</button>
            <span style="color:var(--text-2);">↔</span>
            <button type="button" class="link-sym" data-open-sym="${esc(p.target)}">${esc(p.target)}</button>
            ${p.same_industry ? '<span class="ind-badge same" style="margin-inline-start:4px;">Misma ind.</span>' : ''}
          </td>
          <td class="${cls}"><strong>${p.corr >= 0 ? '+' : ''}${p.corr.toFixed(2)}</strong></td>
        </tr>
      `).join('')
    }</tbody></table></div>`;
  };

  document.getElementById('map-pos-pairs-box').innerHTML = renderPairsTable(posPairs, true);
  document.getElementById('map-neg-pairs-box').innerHTML = renderPairsTable(negPairs, false);

  const svg = document.getElementById('index-corr-svg');
  if (nodes.length < 2) {
    svg.innerHTML = '<text x="380" y="235" fill="#6c7c99" font-size="13" text-anchor="middle">Sin datos suficientes para red de correlación.</text>';
    return;
  }

  const cx = 380, cy = 235, rx = 290, ry = 175;
  const posMap = {};
  nodes.forEach((n, i) => {
    const ang = -Math.PI / 2 + (i / nodes.length) * Math.PI * 2;
    posMap[n.symbol] = {
      ...n,
      x: cx + rx * Math.cos(ang),
      y: cy + ry * Math.sin(ang),
    };
  });

  const edgesHtml = links.map((l, idx) => {
    const a = posMap[l.source];
    const b = posMap[l.target];
    if (!a || !b) return '';
    const isPos = l.corr > 0;
    const color = isPos ? '#00e676' : '#ff4d4d';
    const op = isPos ? '0.42' : '0.78';
    return `
      <line
        class="net-edge"
        data-src="${esc(l.source)}"
        data-tgt="${esc(l.target)}"
        data-base-op="${op}"
        x1="${a.x.toFixed(1)}" y1="${a.y.toFixed(1)}"
        x2="${b.x.toFixed(1)}" y2="${b.y.toFixed(1)}"
        stroke="${color}"
        stroke-width="${(1.1 + Math.min(Math.abs(l.corr), 1) * 2.4).toFixed(1)}"
        stroke-opacity="${op}"
        ${isPos ? '' : 'stroke-dasharray="5,3"'}
      />
    `;
  }).join('');

  const nodesHtml = nodes.map((n) => {
    const p = posMap[n.symbol];
    const isUp = (n.change_1d || 0) >= 0;
    const stroke = isUp ? '#00e676' : '#ff4d4d';
    return `
      <g
        class="corr-node net-node"
        data-open-sym="${esc(n.symbol)}"
        data-net-sym="${esc(n.symbol)}"
        tabindex="0"
        role="button"
        aria-label="Abrir ${esc(n.symbol)}, ${esc(n.name)}"
      >
        <rect x="${(p.x - 36).toFixed(1)}" y="${(p.y - 15).toFixed(1)}" width="72" height="30" fill="#121824" stroke="${stroke}" stroke-width="1.4" />
        <text x="${p.x.toFixed(1)}" y="${(p.y - 1).toFixed(1)}" fill="#f3f6fc" font-size="10" font-weight="800" text-anchor="middle">${esc(n.symbol)}</text>
        <text x="${p.x.toFixed(1)}" y="${(p.y + 10).toFixed(1)}" fill="${stroke}" font-size="8.5" font-weight="700" text-anchor="middle">${n.change_1d >= 0 ? '+' : ''}${fmtNum(n.change_1d, 1)}%</text>
      </g>
    `;
  }).join('');

  svg.innerHTML = `
    <title>Red de correlación positiva y negativa de acciones por índice</title>
    <text x="16" y="22" fill="#a9b7d0" font-size="10.5">Pasá el cursor sobre una acción para resaltar sus relaciones (+) y (-) · Clic para abrir</text>
    ${edgesHtml}
    ${nodesHtml}
  `;

  const edges = Array.from(svg.querySelectorAll('.net-edge'));
  svg.querySelectorAll('.net-node').forEach((nodeEl) => {
    const sym = nodeEl.dataset.netSym;
    const nInfo = posMap[sym];
    const highlight = () => {
      let posCnt = 0, negCnt = 0;
      edges.forEach((eEl) => {
        const connected = eEl.dataset.src === sym || eEl.dataset.tgt === sym;
        if (connected) {
          if (eEl.getAttribute('stroke') === '#00e676') posCnt++;
          else negCnt++;
          eEl.setAttribute('stroke-opacity', '1');
        } else {
          eEl.setAttribute('stroke-opacity', '0.07');
        }
      });
      setMapReadout(`<span><strong class="amber">${esc(nInfo.symbol)}</strong> · ${esc(nInfo.name)} (${esc(nInfo.index_label)}${nInfo.industry ? ` · ${esc(nInfo.industry)}` : ''}) · Conexiones visibles: <strong class="up">${posCnt} (+)</strong> / <strong class="down">${negCnt} (-)</strong></span>`);
    };
    const reset = () => {
      edges.forEach((eEl) => eEl.setAttribute('stroke-opacity', eEl.dataset.baseOp));
      setMapReadout(defaultSummary);
    };
    nodeEl.addEventListener('pointerenter', highlight);
    nodeEl.addEventListener('focus', highlight);
    nodeEl.addEventListener('pointerleave', reset);
    nodeEl.addEventListener('blur', reset);
    nodeEl.addEventListener('keydown', (ev) => {
      if (ev.key === 'Enter') {
        if (mapDialog.open) mapDialog.close();
        loadLiveStock(sym);
      }
      if (ev.key === ' ') ev.preventDefault();
    });
    nodeEl.addEventListener('keyup', (ev) => {
      if (ev.key === ' ') {
        if (mapDialog.open) mapDialog.close();
        loadLiveStock(sym);
      }
    });
  });
}

async function loadMarketMap() {
  syncMapControlStates();
  const readout = document.getElementById('map-hover-readout');
  readout.querySelector('span').textContent = `Cargando acciones en vivo (${selectedMapIndices.join(', ')})...`;
  const canvas = document.getElementById('map-treemap-canvas');
  if (canvas && activeMapMode === 'treemap') renderTreemapSkeleton(canvas);
  try {
    const res = await fetch(`/api/market/map?indices=${encodeURIComponent(selectedMapIndices.join(','))}&metric=${encodeURIComponent(activeMapMetric)}`);
    const data = await res.json();
    if (!res.ok) {
      readout.querySelector('span').innerHTML = `<strong class="down">${esc(data.error || 'Error cargando mapa.')}</strong>`;
      return;
    }
    currentMarketMapData = data;
    renderMarketMap();
  } catch {
    readout.querySelector('span').innerHTML = '<strong class="down">Error de red al consultar cotizaciones del índice.</strong>';
  }
}

let _mapResizeTimer = null;
window.addEventListener('resize', () => {
  if (!mapDialog.open || activeMapMode !== 'treemap' || !currentMarketMapData) return;
  clearTimeout(_mapResizeTimer);
  _mapResizeTimer = setTimeout(() => renderMarketMap(), 120);
});

function openMarketMap() {
  if (!mapDialog.open) mapDialog.showModal();
  loadMarketMap();
}

document.getElementById('btn-open-map').addEventListener('click', openMarketMap);
document.getElementById('btn-empty-open-map').addEventListener('click', openMarketMap);

document.getElementById('map-index-pills').addEventListener('click', (e) => {
  const idxBtn = e.target.closest('.idx-pill[data-idx]');
  if (idxBtn) {
    const id = idxBtn.dataset.idx;
    if (selectedMapIndices.includes(id)) {
      if (selectedMapIndices.length > 1) {
        selectedMapIndices = selectedMapIndices.filter((x) => x !== id);
      }
    } else {
      selectedMapIndices = [...selectedMapIndices, id];
    }
    loadMarketMap();
    return;
  }
  if (e.target.closest('#btn-map-all-indices')) {
    selectedMapIndices = [...ALL_INDEX_IDS];
    loadMarketMap();
  }
});

document.querySelectorAll('.map-mode-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    activeMapMode = btn.dataset.mapMode;
    renderMarketMap();
  });
});

document.querySelectorAll('.map-metric-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    activeMapMetric = btn.dataset.mapMetric;
    loadMarketMap();
  });
});

document.querySelectorAll('.net-filter-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    activeNetFilter = btn.dataset.netFilter;
    renderMarketMap();
  });
});

mapDialog.addEventListener('click', (e) => {
  const target = e.target.closest('[data-open-sym]');
  if (!target) return;
  const sym = target.dataset.openSym;
  if (mapDialog.open) mapDialog.close();
  loadLiveStock(sym);
});

// SMART MONEY: TRADERS, POLITICIANS, CEOS & WALL STREET BANKS / 13F
function symBtn(symbol, labelText = null) {
  const sym = String(symbol || '').trim();
  if (!sym || sym === '—') return '<span>—</span>';
  return `<button type="button" class="link-sym" data-open-sym="${esc(sym)}">${esc(labelText || sym)}</button>`;
}

function ensureSmTabLoaded(tabId, refresh = false) {
  if (tabId === 'sm-tab-pol' && (!smCacheLoaded.pol || refresh)) loadSmPoliticians(refresh);
  else if (tabId === 'sm-tab-ceo' && (!smCacheLoaded.ceo || refresh)) loadSmCeos(refresh);
  else if (tabId === 'sm-tab-inst' && (!smCacheLoaded.inst || refresh)) loadSmBanksAnd13F(refresh);
  else if (tabId === 'sm-tab-traders' && (!smCacheLoaded.traders || refresh)) loadSmTraders(refresh);
}

async function loadSmPoliticians(refresh = false) {
  const box = document.getElementById('sm-pol-table-box');
  const kpis = document.getElementById('sm-pol-kpis');
  box.innerHTML = '<p style="color:var(--cyan); font-size:12px;">Cargando operaciones políticas en vivo...</p>';
  try {
    const res = await fetch(`/api/smart-money/politicians${refresh ? '?refresh=1' : ''}`);
    const data = await res.json();
    if (!res.ok) {
      box.innerHTML = `<p class="down">${esc(data.error || 'Error cargando políticos.')}</p>`;
      return;
    }
    smPolData = data;
    smCacheLoaded.pol = true;
    const s = data.summary || {};
    kpis.innerHTML = `
      <div class="metric-cell"><span>Declaraciones Recientes</span><strong class="cyan">${s.total_trades || 0}</strong></div>
      <div class="metric-cell"><span>Compras vs. Ventas</span><strong><span class="up">${s.buy_count || 0} Comp.</span> · <span class="down">${s.sell_count || 0} Vent.</span></strong></div>
      <div class="metric-cell"><span>Volumen Compras Est.</span><strong class="up">USD ${fmtCompact(s.buy_volume_usd)}</strong></div>
      <div class="metric-cell"><span>Volumen Ventas Est.</span><strong class="down">USD ${fmtCompact(s.sell_volume_usd)}</strong></div>
    `;
    const tops = data.top_tickers || [];
    document.getElementById('sm-pol-top-tickers').innerHTML = tops.length
      ? `<span style="color:var(--text-2); font-size:11px; align-self:center; margin-inline-end:4px;">Más operadas:</span>${tops.map((t) => `
          <button type="button" class="tf-btn" data-open-sym="${esc(t.symbol)}">
            <strong class="amber">${esc(t.symbol)}</strong>
            <span class="up">+${t.buys}</span>/<span class="down">-${t.sells}</span>
          </button>
        `).join('')}`
      : '';
    renderSmPoliticiansTable();
  } catch {
    box.innerHTML = '<p class="down">Error consultando operaciones de políticos.</p>';
  }
}

function renderSmPoliticiansTable() {
  const box = document.getElementById('sm-pol-table-box');
  if (!smPolData) return;
  const rows = (smPolData.trades || []).filter((r) => {
    if (smPolFilterType === 'BUY' && !r.is_buy) return false;
    if (smPolFilterType === 'SELL' && !r.is_sell) return false;
    if (smPolFilterParty !== 'ALL' && r.party_code !== smPolFilterParty) return false;
    return true;
  });
  if (!rows.length) {
    box.innerHTML = '<p style="color:var(--text-2); font-size:11.5px;">Sin operaciones para los filtros elegidos.</p>';
    return;
  }
  box.innerHTML = `
    <div class="sm-table-wrapper" tabindex="0" role="region" aria-label="Operaciones bursátiles de políticos de EE.UU.">
      <table>
        <thead>
          <tr>
            <th scope="col">Ticker</th>
            <th scope="col">Empresa</th>
            <th scope="col">Político</th>
            <th scope="col">Partido / Cámara</th>
            <th scope="col">Tipo</th>
            <th scope="col">Monto Est.</th>
            <th scope="col">Precio</th>
            <th scope="col">Fecha Op.</th>
            <th scope="col">Declarado</th>
            <th scope="col">Reporte</th>
          </tr>
        </thead>
        <tbody>
          ${rows.map((r) => {
            const partyCls = r.party_code === 'D' ? 'dem' : (r.party_code === 'R' ? 'rep' : '');
            const actCls = r.is_buy ? 'up' : (r.is_sell ? 'down' : 'amber');
            return `
              <tr>
                <th scope="row">${symBtn(r.symbol)}</th>
                <td data-label="Empresa">${esc(r.issuer)}</td>
                <td data-label="Político"><strong>${esc(r.politician)}</strong> <span style="color:var(--text-2); font-size:10px;">(${esc(r.state || 'EE.UU.')})</span></td>
                <td data-label="Partido"><span class="party-chip ${partyCls}">${esc(r.party)} · ${esc(r.chamber)}</span></td>
                <td data-label="Tipo"><span class="status-badge ${actCls}">${esc(r.action)}</span></td>
                <td data-label="Monto Est." class="cyan">USD ${fmtCompact(r.value_usd)}</td>
                <td data-label="Precio">${r.price !== null ? `USD ${fmtNum(r.price, 2)}` : '—'}</td>
                <td data-label="Fecha Op.">${esc(r.tx_date)}</td>
                <td data-label="Declarado">${esc(r.filing_date)}${r.reporting_gap != null ? ` <span style="color:var(--text-2);">(+${r.reporting_gap}d)</span>` : ''}</td>
                <td data-label="Reporte">${r.filing_url ? `<a href="${esc(r.filing_url)}" target="_blank" rel="noopener noreferrer" style="color:var(--cyan);">PTR ↗</a>` : '—'}</td>
              </tr>
            `;
          }).join('')}
        </tbody>
      </table>
    </div>
  `;
}

async function loadSmCeos(refresh = false) {
  const iconicBox = document.getElementById('sm-ceo-iconic-box');
  const buysBox = document.getElementById('sm-ceo-buys-box');
  const salesBox = document.getElementById('sm-ceo-sales-box');
  iconicBox.innerHTML = '<p style="color:var(--cyan); font-size:12px;">Cargando movimientos SEC Form 4...</p>';
  buysBox.innerHTML = '<p style="color:var(--cyan); font-size:12px;">Cargando...</p>';
  salesBox.innerHTML = '<p style="color:var(--cyan); font-size:12px;">Cargando...</p>';
  try {
    const res = await fetch(`/api/smart-money/ceos${refresh ? '?refresh=1' : ''}`);
    const data = await res.json();
    if (!res.ok) {
      iconicBox.innerHTML = `<p class="down">${esc(data.error || 'Error cargando CEOs.')}</p>`;
      return;
    }
    smCacheLoaded.ceo = true;

    const iconic = data.iconic_ceos || [];
    iconicBox.innerHTML = iconic.length
      ? `<div class="sm-table-wrapper" tabindex="0" role="region" aria-label="Operaciones de CEOs y CFOs de empresas líderes">
          <table>
            <thead>
              <tr>
                <th scope="col">Ticker</th>
                <th scope="col">Ejecutivo / Cargo</th>
                <th scope="col">Tipo</th>
                <th scope="col">Acciones</th>
                <th scope="col">Valor Est.</th>
                <th scope="col">Fecha</th>
              </tr>
            </thead>
            <tbody>
              ${iconic.map((r) => `
                <tr>
                  <th scope="row">${symBtn(r.symbol)}</th>
                  <td data-label="Ejecutivo"><strong>${esc(r.insider)}</strong><br><span style="color:var(--text-2); font-size:10px;">${esc(r.relation)}</span></td>
                  <td data-label="Tipo"><span class="status-badge ${r.is_buy ? 'up' : 'down'}">${esc(r.action)}</span></td>
                  <td data-label="Acciones">${fmtCompact(r.shares)}</td>
                  <td data-label="Valor" class="cyan">${r.value_usd ? `USD ${fmtCompact(r.value_usd)}` : '—'}</td>
                  <td data-label="Fecha">${esc(r.date)}</td>
                </tr>
              `).join('')}
            </tbody>
          </table>
        </div>`
      : '<p style="color:var(--text-2); font-size:11.5px;">Sin operaciones recientes de CEOs reportadas.</p>';

    const renderOiTable = (rows, ariaLabel, isBuyFeed) => {
      if (!rows.length) return '<p style="color:var(--text-2); font-size:11.5px;">Sin operaciones recientes.</p>';
      return `<div class="sm-table-wrapper" tabindex="0" role="region" aria-label="${ariaLabel}" style="max-block-size:260px;">
        <table>
          <thead>
            <tr>
              <th scope="col">Ticker</th>
              <th scope="col">Ejecutivo / Empresa</th>
              <th scope="col">Cargo</th>
              <th scope="col">Precio</th>
              <th scope="col">${isBuyFeed ? 'Δ Ten.' : 'Cant.'}</th>
              <th scope="col">Valor USD</th>
              <th scope="col">Fecha</th>
            </tr>
          </thead>
          <tbody>
            ${rows.map((r) => `
              <tr>
                <th scope="row">${symBtn(r.symbol)}</th>
                <td data-label="Ejecutivo"><strong>${esc(r.insider)}</strong><br><span style="color:var(--text-2); font-size:10px;">${esc(r.company)}</span></td>
                <td data-label="Cargo">${esc(r.title)}</td>
                <td data-label="Precio">${esc(r.price)}</td>
                <td data-label="${isBuyFeed ? 'Cambio' : 'Cant.'}" class="${isBuyFeed ? 'up' : ''}">${esc(isBuyFeed ? r.delta_own : r.qty)}</td>
                <td data-label="Valor" class="${isBuyFeed ? 'up' : 'down'}"><strong>${esc(r.value_text)}</strong></td>
                <td data-label="Fecha">${esc(r.trade_date)}</td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>`;
    };

    buysBox.innerHTML = renderOiTable(data.ceo_buys || [], 'Compras recientes de CEOs y CFOs en mercado abierto', true);
    salesBox.innerHTML = renderOiTable(data.top_sales || [], 'Mayores ventas de insiders de la semana', false);
  } catch {
    iconicBox.innerHTML = '<p class="down">Error consultando operaciones de CEOs.</p>';
  }
}

async function loadSmBanksAnd13F(refresh = false) {
  const banksBox = document.getElementById('sm-banks-box');
  banksBox.innerHTML = '<p style="color:var(--cyan); font-size:12px;">Cargando recomendaciones de bancos en vivo...</p>';
  loadSm13F(active13fFundId, refresh);
  try {
    const res = await fetch(`/api/smart-money/banks${refresh ? '?refresh=1' : ''}`);
    const data = await res.json();
    if (!res.ok) {
      banksBox.innerHTML = `<p class="down">${esc(data.error || 'Error cargando bancos.')}</p>`;
      return;
    }
    smBanksData = data;
    smCacheLoaded.inst = true;
    renderSmBanksTable();
  } catch {
    banksBox.innerHTML = '<p class="down">Error consultando bancos de Wall Street.</p>';
  }
}

function renderSmBanksTable() {
  const box = document.getElementById('sm-banks-box');
  if (!smBanksData) return;
  const rows = (smBanksData.bank_actions || []).filter((r) => {
    if (smBankFilter === 'ALL') return true;
    return r.action_raw === smBankFilter;
  });
  if (!rows.length) {
    box.innerHTML = '<p style="color:var(--text-2); font-size:11.5px;">Sin revisiones bancarias para este filtro.</p>';
    return;
  }
  box.innerHTML = `
    <div class="sm-table-wrapper" tabindex="0" role="region" aria-label="Recomendaciones y precios objetivo de bancos de Wall Street">
      <table>
        <thead>
          <tr>
            <th scope="col">Ticker</th>
            <th scope="col">Banco / Firma</th>
            <th scope="col">Acción</th>
            <th scope="col">Calificación</th>
            <th scope="col">Precio Obj. (USD)</th>
            <th scope="col">Fecha</th>
          </tr>
        </thead>
        <tbody>
          ${rows.map((r) => {
            const actCls = r.action_raw === 'up' ? 'up' : (r.action_raw === 'down' ? 'down' : 'cyan');
            const ptStr = r.current_target
              ? (r.prior_target && r.prior_target !== r.current_target
                  ? `${fmtNum(r.prior_target, 0)} → <strong class="amber">${fmtNum(r.current_target, 0)}</strong>`
                  : `<strong class="amber">${fmtNum(r.current_target, 0)}</strong>`)
              : '—';
            const gradeStr = r.from_grade && r.from_grade !== r.to_grade
              ? `${esc(r.from_grade)} → <strong>${esc(r.to_grade)}</strong>`
              : `<strong>${esc(r.to_grade)}</strong>`;
            return `
              <tr>
                <th scope="row">${symBtn(r.symbol)}</th>
                <td data-label="Banco"><strong>${esc(r.bank)}</strong></td>
                <td data-label="Acción"><span class="status-badge ${actCls}">${esc(r.action)}</span></td>
                <td data-label="Calificación">${gradeStr}</td>
                <td data-label="Objetivo">${ptStr}</td>
                <td data-label="Fecha">${esc(r.date)}</td>
              </tr>
            `;
          }).join('')}
        </tbody>
      </table>
    </div>
  `;
}

async function loadSm13F(fundId, refresh = false) {
  active13fFundId = fundId;
  document.querySelectorAll('.fund-pill').forEach((btn) => {
    btn.setAttribute('aria-pressed', String(btn.dataset.fund === fundId));
  });
  const box = document.getElementById('sm-13f-box');
  box.innerHTML = '<p style="color:var(--cyan); font-size:12px;">Descargando presentación oficial SEC 13F...</p>';
  try {
    const res = await fetch(`/api/smart-money/13f/${encodeURIComponent(fundId)}${refresh ? '?refresh=1' : ''}`);
    const data = await res.json();
    if (!res.ok) {
      box.innerHTML = `<p class="down">${esc(data.error || 'Error cargando 13F.')}</p>`;
      return;
    }
    const f = data.fund || {};
    const holdings = data.holdings || [];
    const exits = data.exits || [];
    const statusCls = (st) => {
      if (st === 'NUEVA' || st === 'AUMENTÓ') return 'up';
      if (st === 'REDUJO') return 'down';
      return 'cyan';
    };
    const exitsHtml = exits.length
      ? `<div style="margin-block-start:10px; font-size:11px; color:var(--text-1);">
          <strong class="down">Salidas totales vs. trimestre anterior:</strong>
          ${exits.map((ex) => symBtn(ex.search_name, ex.issuer)).join(' · ')}
        </div>`
      : '';
    box.innerHTML = `
      <div class="metric-grid" style="margin-block-end:10px;">
        <div class="metric-cell"><span>Gestor / Fondo</span><strong class="amber">${esc(f.manager || f.name)}</strong></div>
        <div class="metric-cell"><span>Último 13F SEC</span><strong class="cyan">${esc(data.filing_date)}</strong></div>
        <div class="metric-cell"><span>Valor Cartera Renta Var.</span><strong class="up">USD ${fmtCompact(data.total_value_usd)}</strong></div>
        <div class="metric-cell"><span>Posiciones</span><strong>${data.total_positions}</strong></div>
      </div>
      <div class="sm-table-wrapper" tabindex="0" role="region" aria-label="Principales tenencias 13F de ${esc(f.name)}" style="max-block-size:340px;">
        <table>
          <thead>
            <tr>
              <th scope="col">Emisor (Clic para buscar)</th>
              <th scope="col">Peso %</th>
              <th scope="col">Valor USD</th>
              <th scope="col">Acciones</th>
              <th scope="col">Cambio Trim.</th>
            </tr>
          </thead>
          <tbody>
            ${holdings.map((h) => {
              const sCls = statusCls(h.status);
              const dTxt = h.delta_pct !== null && h.delta_pct !== undefined && h.delta_pct !== 0
                ? ` ${h.delta_pct > 0 ? '+' : ''}${fmtNum(h.delta_pct, 1)}%`
                : '';
              return `
                <tr>
                  <th scope="row">${symBtn(h.search_name, h.issuer)}${h.put_call ? ` <span class="ind-badge other">${esc(h.put_call)}</span>` : ''}</th>
                  <td data-label="Peso %" class="cyan"><strong>${fmtNum(h.weight_pct, 2)}%</strong></td>
                  <td data-label="Valor USD">USD ${fmtCompact(h.value_usd)}</td>
                  <td data-label="Acciones">${fmtCompact(h.shares)}</td>
                  <td data-label="Cambio Trim."><span class="status-badge ${sCls}">${esc(h.status)}${dTxt}</span></td>
                </tr>
              `;
            }).join('')}
          </tbody>
        </table>
      </div>
      ${exitsHtml}
    `;
  } catch {
    box.innerHTML = '<p class="down">Error consultando SEC EDGAR 13F.</p>';
  }
}

async function loadSmTraders(refresh = false) {
  const boxIds = ['sm-traders-active-box', 'sm-traders-short-box', 'sm-traders-gain-box', 'sm-traders-lose-box'];
  for (const id of boxIds) {
    document.getElementById(id).innerHTML = '<p style="color:var(--cyan); font-size:12px;">Cargando flujo de mercado...</p>';
  }
  try {
    const res = await fetch(`/api/smart-money/traders${refresh ? '?refresh=1' : ''}`);
    const data = await res.json();
    if (!res.ok) {
      for (const id of boxIds) {
        document.getElementById(id).innerHTML = `<p class="down">${esc(data.error || 'Error cargando flujo.')}</p>`;
      }
      return;
    }
    smCacheLoaded.traders = true;

    const renderTraderTable = (rows, ariaLabel, showRatio) => {
      if (!rows.length) return '<p style="color:var(--text-2); font-size:11.5px;">Sin datos disponibles.</p>';
      return `<div class="sm-table-wrapper" tabindex="0" role="region" aria-label="${ariaLabel}" style="max-block-size:290px;">
        <table>
          <thead>
            <tr>
              <th scope="col">Ticker</th>
              <th scope="col">Empresa</th>
              <th scope="col">Precio</th>
              <th scope="col">1D %</th>
              <th scope="col">Volumen</th>
              ${showRatio ? '<th scope="col">Vol / 3M</th>' : '<th scope="col">Cap. USD</th>'}
            </tr>
          </thead>
          <tbody>
            ${rows.map((r) => {
              const cCls = r.change_1d >= 0 ? 'up' : 'down';
              const cSign = r.change_1d >= 0 ? '+' : '';
              const ratioCls = (r.vol_ratio || 0) >= 1.5 ? 'amber' : 'cyan';
              return `
                <tr>
                  <th scope="row">${symBtn(r.symbol)}</th>
                  <td data-label="Empresa">${esc(r.name)}</td>
                  <td data-label="Precio">${esc(r.currency)} ${fmtNum(r.price, 2)}</td>
                  <td data-label="1D %" class="${cCls}"><strong>${cSign}${fmtNum(r.change_1d, 2)}%</strong></td>
                  <td data-label="Volumen" class="cyan">${fmtCompact(r.volume)}</td>
                  ${showRatio
                    ? `<td data-label="Vol / 3M" class="${ratioCls}"><strong>${r.vol_ratio ? `${fmtNum(r.vol_ratio, 2)}x` : '—'}</strong></td>`
                    : `<td data-label="Cap.">${fmtCompact(r.market_cap_usd)}</td>`}
                </tr>
              `;
            }).join('')}
          </tbody>
        </table>
      </div>`;
    };

    document.getElementById('sm-traders-active-box').innerHTML = renderTraderTable(data.most_actives || [], 'Acciones con mayor volumen hoy', true);
    document.getElementById('sm-traders-short-box').innerHTML = renderTraderTable(data.most_shorted || [], 'Acciones más shorteadas', true);
    document.getElementById('sm-traders-gain-box').innerHTML = renderTraderTable(data.day_gainers || [], 'Mayores subas del día', false);
    document.getElementById('sm-traders-lose-box').innerHTML = renderTraderTable(data.day_losers || [], 'Mayores caídas del día', false);
  } catch {
    for (const id of boxIds) {
      document.getElementById(id).innerHTML = '<p class="down">Error consultando screeners en vivo.</p>';
    }
  }
}

// --- INVESTING.COM GLOBAL EQUITIES CATALOG CONTROLLER ---
const invState = {
  loaded: false,
  summary: null,
  q: '',
  country: 'all',
  region: 'all',
  currency: 'all',
  letter: 'all',
  sort: 'symbol',
  order: 'asc',
  page: 1,
  pageSize: 50,
  total: 0,
  totalPages: 1,
  items: [],
  quotesBySym: {},
};
let invSearchTimer = null;

function initInvLetterBar() {
  const bar = document.getElementById('inv-letter-bar');
  if (!bar || bar.childElementCount) return;
  const letters = ['all', '0-9', ...'ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split('')];
  bar.innerHTML = letters.map((lt) => `
    <button type="button" class="inv-letter-btn" data-inv-letter="${lt}" aria-pressed="${lt === 'all'}">${lt === 'all' ? 'Todas' : lt}</button>
  `).join('');
}

async function loadInvestingSummary() {
  try {
    const res = await fetch('/api/investing/summary');
    if (!res.ok) return null;
    const data = await res.json();
    invState.summary = data;
    const totalFmt = Number(data.total_stocks || 0).toLocaleString('es-AR');
    const badge = document.getElementById('nav-inv-badge');
    if (badge && data.total_stocks) badge.textContent = totalFmt;
    document.getElementById('inv-kpi-total').textContent = totalFmt;
    document.getElementById('inv-kpi-countries').textContent = String(data.countries_count || 0);
    document.getElementById('inv-kpi-currencies').textContent = String(data.currencies_count || 0);

    const cSel = document.getElementById('inv-country-select');
    if (cSel && data.countries && data.countries.length) {
      const pinnedKeys = ['argentina', 'united states', 'brazil', 'spain', 'germany', 'united kingdom', 'japan', 'china'];
      const pinned = pinnedKeys
        .map((k) => data.countries.find((c) => c.country === k))
        .filter(Boolean);
      const rest = data.countries.filter((c) => !pinnedKeys.includes(c.country));
      cSel.innerHTML = `
        <option value="all">Todos los países (${data.countries_count})</option>
        <optgroup label="Mercados Principales">
          ${pinned.map((c) => `<option value="${esc(c.country)}">${esc(c.country_es)} (${c.count.toLocaleString('es-AR')})</option>`).join('')}
        </optgroup>
        <optgroup label="Todos los Países (A–Z)">
          ${rest.map((c) => `<option value="${esc(c.country)}">${esc(c.country_es)} (${c.count.toLocaleString('es-AR')})</option>`).join('')}
        </optgroup>
      `;
    }

    const curSel = document.getElementById('inv-currency-select');
    if (curSel && data.currencies && data.currencies.length) {
      curSel.innerHTML = `<option value="all">Todas las monedas (${data.currencies_count})</option>` +
        data.currencies.map((c) => `<option value="${esc(c.currency)}">${esc(c.currency)} (${c.count.toLocaleString('es-AR')})</option>`).join('');
    }
    return data;
  } catch {
    return null;
  }
}

function renderInvestingRows() {
  const tbody = document.getElementById('inv-stocks-tbody');
  const items = invState.items || [];
  if (!items.length) {
    tbody.innerHTML = '<tr><td colspan="7" style="color:var(--text-2); padding:16px;">No se encontraron acciones con esos filtros.</td></tr>';
    return;
  }
  tbody.innerHTML = items.map((st) => {
    const ysym = st.yahoo_symbol || st.symbol;
    const qLive = invState.quotesBySym[ysym];
    let quoteHtml = '<span style="color:var(--text-2); font-size:11px;">—</span>';
    if (qLive) {
      const chg = Number(qLive.change_1d || 0);
      const cls = chg >= 0 ? 'up' : 'down';
      const sign = chg >= 0 ? '+' : '';
      quoteHtml = `<strong>${esc(qLive.currency)} ${fmtNum(qLive.price, 2)}</strong> <span class="${cls}" style="font-size:11px;">(${sign}${fmtNum(chg, 2)}%)</span>`;
    }
    const tickerDisplay = st.symbol !== ysym
      ? `${esc(st.symbol)} <span class="inv-sub-meta">Yahoo: ${esc(ysym)}</span>`
      : esc(st.symbol);
    return `
      <tr data-ysym="${esc(ysym)}">
        <th scope="row">
          <button type="button" class="sym-link-btn" data-inv-open="${esc(ysym)}" title="Analizar ${esc(st.name)} en vivo">${tickerDisplay}</button>
        </th>
        <td data-label="Empresa">
          <strong>${esc(st.name)}</strong>
          ${st.full_name && st.full_name !== st.name ? `<span class="inv-sub-meta">${esc(st.full_name)}</span>` : ''}
        </td>
        <td data-label="País / Bolsa">
          <span>${esc(st.country_es)}</span>
          <span class="inv-sub-meta">${esc(st.exchange)} · ${esc(st.region)}</span>
        </td>
        <td data-label="Moneda">${esc(st.currency || '—')}</td>
        <td data-label="ISIN"><span class="inv-isin">${esc(st.isin || '—')}</span></td>
        <td data-label="Precio Vivo">${quoteHtml}</td>
        <td data-label="Acciones">
          <div class="inv-actions-cell">
            <button type="button" class="btn-secondary" style="padding:2px 7px; font-size:10.5px;" data-inv-open="${esc(ysym)}">Analizar</button>
            <button type="button" class="btn-secondary" style="padding:2px 7px; font-size:10.5px; color:var(--accent);" data-inv-cart="${esc(ysym)}" data-inv-name="${esc(st.name)}">+ Carrito</button>
            ${st.investing_url ? `<a class="inv-ext-link" href="${esc(st.investing_url)}" target="_blank" rel="noopener noreferrer" title="Ver en Investing.com">Inv ↗</a>` : ''}
          </div>
        </td>
      </tr>
    `;
  }).join('');
}

async function fetchInvestingPage() {
  const tbody = document.getElementById('inv-stocks-tbody');
  const tableEl = document.getElementById('inv-stocks-table');
  tableEl?.setAttribute('aria-busy', 'true');
  tbody.innerHTML = buildInvTableSkeletonRows(10);
  const qs = new URLSearchParams({
    q: invState.q,
    country: invState.country,
    region: invState.region,
    currency: invState.currency,
    letter: invState.letter,
    sort: invState.sort,
    order: invState.order,
    page: String(invState.page),
    page_size: String(invState.pageSize),
  });
  try {
    const res = await fetch(`/api/investing/stocks?${qs.toString()}`);
    if (!res.ok) throw new Error('HTTP ' + res.status);
    const data = await res.json();
    invState.total = data.total || 0;
    invState.totalPages = Math.max(1, data.total_pages || 1);
    invState.page = Math.min(invState.page, invState.totalPages);
    invState.items = data.items || [];
    renderInvestingRows();

    const startIdx = invState.total ? ((invState.page - 1) * invState.pageSize + 1) : 0;
    const endIdx = Math.min(invState.total, invState.page * invState.pageSize);
    document.getElementById('inv-kpi-matched').textContent = invState.total.toLocaleString('es-AR');
    document.getElementById('inv-page-info').textContent =
      `Mostrando ${startIdx.toLocaleString('es-AR')}–${endIdx.toLocaleString('es-AR')} de ${invState.total.toLocaleString('es-AR')} acciones`;
    document.getElementById('inv-page-num').textContent = `Pág. ${invState.page.toLocaleString('es-AR')} / ${invState.totalPages.toLocaleString('es-AR')}`;
    document.getElementById('btn-inv-first').disabled = invState.page <= 1;
    document.getElementById('btn-inv-prev').disabled = invState.page <= 1;
    document.getElementById('btn-inv-next').disabled = invState.page >= invState.totalPages;
    document.getElementById('btn-inv-last').disabled = invState.page >= invState.totalPages;
    document.getElementById('inv-table-status').textContent =
      `${invState.total} acciones encontradas, página ${invState.page} de ${invState.totalPages}`;
    tableEl?.removeAttribute('aria-busy');
  } catch {
    tableEl?.removeAttribute('aria-busy');
    tbody.innerHTML = '<tr><td colspan="7" class="down" style="padding:14px;">Error cargando el catálogo de Investing.com.</td></tr>';
  }
}

async function quoteCurrentInvestingPage() {
  const btn = document.getElementById('btn-inv-live-quotes');
  const syms = (invState.items || []).map((s) => s.yahoo_symbol || s.symbol).filter(Boolean).slice(0, 50);
  if (!syms.length) return;
  const origLabel = btn.textContent;
  btn.disabled = true;
  btn.textContent = `Cotizando ${syms.length}...`;
  try {
    const res = await fetch(`/api/investing/quotes?symbols=${encodeURIComponent(syms.join(','))}`);
    if (res.ok) {
      const data = await res.json();
      Object.assign(invState.quotesBySym, data.quotes || {});
      renderInvestingRows();
    }
  } catch {
  } finally {
    btn.disabled = false;
    btn.textContent = origLabel;
  }
}

async function ensureInvestingCatalogLoaded() {
  initInvLetterBar();
  if (!invState.summary) await loadInvestingSummary();
  if (!invState.loaded) {
    invState.loaded = true;
    await fetchInvestingPage();
  }
}

function handleInvSortByButton(btn) {
  const th = btn.closest('th[data-sort-col]');
  if (!th) return;
  const col = th.dataset.sortCol;
  const nextDir = (invState.sort === col && invState.order === 'asc') ? 'desc' : 'asc';
  invState.sort = col;
  invState.order = nextDir;
  invState.page = 1;
  const table = document.getElementById('inv-stocks-table');
  for (const header of table.tHead.rows[0].cells) header.removeAttribute('aria-sort');
  th.setAttribute('aria-sort', nextDir === 'asc' ? 'ascending' : 'descending');
  fetchInvestingPage();
}

const invTableEl = document.getElementById('inv-stocks-table');
invTableEl.addEventListener('command', (event) => {
  if (event.command === '--sort' && event.source) handleInvSortByButton(event.source);
});

if (!('commandForElement' in HTMLButtonElement.prototype)) {
  for (const btn of invTableEl.tHead.querySelectorAll('button[command="--sort"]')) {
    btn.addEventListener('click', () => handleInvSortByButton(btn));
  }
}

document.getElementById('inv-search-input').addEventListener('input', (e) => {
  invState.q = e.target.value.trim();
  invState.page = 1;
  clearTimeout(invSearchTimer);
  invSearchTimer = setTimeout(() => fetchInvestingPage(), 180);
});

document.getElementById('inv-country-select').addEventListener('change', (e) => {
  invState.country = e.target.value;
  if (invState.country !== 'all') invState.region = 'all';
  invState.page = 1;
  document.querySelectorAll('.inv-quick-pill').forEach((p) => p.setAttribute('aria-pressed', 'false'));
  fetchInvestingPage();
});

document.getElementById('inv-currency-select').addEventListener('change', (e) => {
  invState.currency = e.target.value;
  invState.page = 1;
  fetchInvestingPage();
});

document.getElementById('inv-pagesize-select').addEventListener('change', (e) => {
  invState.pageSize = Number(e.target.value) || 50;
  invState.page = 1;
  fetchInvestingPage();
});

document.getElementById('inv-quick-pills').addEventListener('click', (e) => {
  const btn = e.target.closest('.inv-quick-pill');
  if (!btn) return;
  document.querySelectorAll('.inv-quick-pill').forEach((p) => p.setAttribute('aria-pressed', String(p === btn)));
  const mode = btn.dataset.qmode || 'all';
  invState.country = 'all';
  invState.region = 'all';
  if (mode.startsWith('country:')) {
    invState.country = mode.slice(8);
    document.getElementById('inv-country-select').value = invState.country;
  } else if (mode.startsWith('region:')) {
    invState.region = mode.slice(7);
    document.getElementById('inv-country-select').value = 'all';
  } else {
    document.getElementById('inv-country-select').value = 'all';
  }
  invState.page = 1;
  fetchInvestingPage();
});

document.getElementById('inv-letter-bar').addEventListener('click', (e) => {
  const btn = e.target.closest('.inv-letter-btn');
  if (!btn) return;
  invState.letter = btn.dataset.invLetter || 'all';
  invState.page = 1;
  document.querySelectorAll('.inv-letter-btn').forEach((b) => b.setAttribute('aria-pressed', String(b === btn)));
  fetchInvestingPage();
});

document.getElementById('btn-inv-reset').addEventListener('click', () => {
  invState.q = '';
  invState.country = 'all';
  invState.region = 'all';
  invState.currency = 'all';
  invState.letter = 'all';
  invState.page = 1;
  document.getElementById('inv-search-input').value = '';
  document.getElementById('inv-country-select').value = 'all';
  document.getElementById('inv-currency-select').value = 'all';
  document.querySelectorAll('.inv-quick-pill').forEach((p) => p.setAttribute('aria-pressed', String(p.dataset.qmode === 'all')));
  document.querySelectorAll('.inv-letter-btn').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.invLetter === 'all')));
  fetchInvestingPage();
});

document.getElementById('btn-inv-live-quotes').addEventListener('click', () => quoteCurrentInvestingPage());
document.getElementById('btn-inv-first').addEventListener('click', () => { invState.page = 1; fetchInvestingPage(); });
document.getElementById('btn-inv-prev').addEventListener('click', () => { if (invState.page > 1) { invState.page--; fetchInvestingPage(); } });
document.getElementById('btn-inv-next').addEventListener('click', () => { if (invState.page < invState.totalPages) { invState.page++; fetchInvestingPage(); } });
document.getElementById('btn-inv-last').addEventListener('click', () => { invState.page = invState.totalPages; fetchInvestingPage(); });

document.getElementById('inv-stocks-tbody').addEventListener('click', (e) => {
  const openBtn = e.target.closest('[data-inv-open]');
  if (openBtn) {
    loadLiveStock(openBtn.dataset.invOpen);
    return;
  }
  const cartBtn = e.target.closest('[data-inv-cart]');
  if (cartBtn) {
    const sym = cartBtn.dataset.invCart;
    const name = cartBtn.dataset.invName || sym;
    const existing = cartItems.find((x) => x.symbol === sym);
    if (existing) existing.qty = Number((existing.qty + 1).toFixed(4));
    else cartItems.push({ symbol: sym, name, qty: 1, include: true });
    syncCartStorage();
    const prev = cartBtn.textContent;
    cartBtn.textContent = '✓ Agregada';
    setTimeout(() => { cartBtn.textContent = prev; }, 1100);
  }
});

// --- IOL SUGGESTIONS (HIGH DOWNSIDE / HIGH UPSIDE) CONTROLLER ---
const sugState = {
  loaded: false,
  loading: false,
  category: 'all',
  minDrawdown: 10,
  sort: 'score',
  items: [],
};

function sugTagClass(tag) {
  const t = (tag || '').toUpperCase();
  if (t.includes('DOWN')) return 'tag-downside';
  if (t.includes('UP')) return 'tag-upside';
  if (t.includes('FUND')) return 'tag-fundamentales';
  if (t.includes('TÉC') || t.includes('TEC')) return 'tag-tecnico';
  if (t.includes('IOL')) return 'tag-iol';
  return '';
}

function renderIolSuggestionCards(items) {
  const container = document.getElementById('sug-cards-container');
  if (!items || !items.length) {
    container.innerHTML = '<p style="color:var(--text-2); font-size:12px;">No hay acciones de IOL que cumplan ese umbral de castigo mínimo. Probá bajar el filtro de castigo a ≥ 10%.</p>';
    return;
  }

  container.innerHTML = items.map((it, idx) => {
    const upVal = it.upside_target_pct !== null && it.upside_target_pct !== undefined
      ? `+${fmtNum(it.upside_target_pct, 1)}%`
      : `+${fmtNum(it.recovery_to_high_pct, 1)}%`;
    const upSub = it.target_mean
      ? `Target ${esc(it.currency)} ${fmtNum(it.target_mean, 2)} · ${it.analyst_count} analistas`
      : `Reversión a máx. 52s (${esc(it.currency)} ${fmtNum(it.high_52w, 2)})`;
    const rsiTxt = it.rsi_14 !== null && it.rsi_14 !== undefined ? fmtNum(it.rsi_14, 1) : '—';
    const rsiCls = it.rsi_14 !== null && it.rsi_14 <= 35 ? 'up' : (it.rsi_14 >= 65 ? 'amber' : 'cyan');
    const peSub = it.forward_pe ? `Fwd P/E ${fmtNum(it.forward_pe, 1)}x` : (it.trailing_pe ? `P/E ${fmtNum(it.trailing_pe, 1)}x` : esc(it.consensus_label));
    const arsSub = it.currency === 'USD' && it.price_ars
      ? `≈ ARS ${fmtNum(it.price_ars, 0)} CCL`
      : `1D: ${it.change_1d >= 0 ? '+' : ''}${fmtNum(it.change_1d, 2)}%`;
    const p = it.pillars || { downside: 0, upside: 0, consensus: 0, quality_tech: 0 };

    const reasonsHtml = (it.justifications || []).map((r) => `
      <li class="sug-reason-item">
        <span class="sug-tag ${sugTagClass(r.tag)}">${esc(r.tag)}</span>
        <div><span class="sug-reason-title">${esc(r.title)}:</span> ${esc(r.detail)}</div>
      </li>
    `).join('');

    return `
      <article class="sug-card">
        <header class="sug-card-head">
          <div class="sug-card-id">
            <div class="sug-card-title-row">
              <span class="sug-rank">#${idx + 1}</span>
              <button type="button" class="sym-link-btn" style="font-size:14px;" data-sug-open="${esc(it.symbol)}">${esc(it.symbol)}</button>
              <span class="sug-iol-chip ${it.category === 'ARG' ? 'arg' : ''}">IOL: ${esc(it.iol_ticker)} · ${it.category === 'ARG' ? 'ARG' : 'CEDEAR'}</span>
            </div>
            <div style="font-size:12px; color:var(--text-0); font-weight:700;">${esc(it.name)}</div>
            <div style="font-size:10.5px; color:var(--text-2);">${esc(it.sector)} · ${esc(it.consensus_label)}</div>
          </div>
          <div class="sug-score-box">
            <span class="sug-score-pill">Score ${fmtNum(it.opportunity_score, 0)} / 100</span>
            <span class="sug-badge-text">${esc(it.badge)}</span>
          </div>
        </header>

        <div class="sug-metrics-strip">
          <div class="sug-kpi">
            <span class="k">Precio Actual</span>
            <span class="v">${esc(it.currency)} ${fmtNum(it.price, 2)}</span>
            <span class="s">${arsSub}</span>
          </div>
          <div class="sug-kpi">
            <span class="k">Downside (52s)</span>
            <span class="v down">${fmtNum(it.drawdown_52w_pct, 1)}%</span>
            <span class="s">Máx: ${esc(it.currency)} ${fmtNum(it.high_52w, 2)}</span>
          </div>
          <div class="sug-kpi">
            <span class="k">Potencial Suba</span>
            <span class="v up">${upVal}</span>
            <span class="s" title="${esc(upSub)}">${esc(upSub)}</span>
          </div>
          <div class="sug-kpi">
            <span class="k">RSI(14) / Valuación</span>
            <span class="v ${rsiCls}">${rsiTxt}</span>
            <span class="s">${esc(peSub)}</span>
          </div>
        </div>

        <div class="sug-pillars" aria-label="Desglose de puntuación">
          <div class="sug-pillar">
            <div class="sug-pillar-top"><span>Downside</span><strong>${p.downside}</strong></div>
            <div class="sug-pillar-track"><div class="sug-pillar-fill down" style="width:${p.downside}%"></div></div>
          </div>
          <div class="sug-pillar">
            <div class="sug-pillar-top"><span>Upside</span><strong>${p.upside}</strong></div>
            <div class="sug-pillar-track"><div class="sug-pillar-fill up" style="width:${p.upside}%"></div></div>
          </div>
          <div class="sug-pillar">
            <div class="sug-pillar-top"><span>Consenso</span><strong>${p.consensus}</strong></div>
            <div class="sug-pillar-track"><div class="sug-pillar-fill cyan" style="width:${p.consensus}%"></div></div>
          </div>
          <div class="sug-pillar">
            <div class="sug-pillar-top"><span>Fund./Téc.</span><strong>${p.quality_tech}</strong></div>
            <div class="sug-pillar-track"><div class="sug-pillar-fill" style="width:${p.quality_tech}%"></div></div>
          </div>
        </div>

        <p class="sug-headline">${esc(it.headline_thesis)}</p>

        <ul class="sug-reasons">${reasonsHtml}</ul>

        <div class="sug-risk-box">
          <strong>Riesgo clave a monitorear:</strong> ${esc(it.risk_note)}
        </div>

        <footer class="sug-card-footer">
          <span style="font-size:10.5px; color:var(--text-2);">${esc(it.instrument_label)}</span>
          <div style="display:flex; gap:6px; flex-wrap:wrap;">
            <button type="button" class="btn-search" style="padding:4px 10px; font-size:11px;" data-sug-open="${esc(it.symbol)}">Analizar en Terminal</button>
            <button type="button" class="btn-secondary" style="padding:4px 9px; font-size:11px; color:var(--accent);" data-sug-cart="${esc(it.symbol)}" data-sug-name="${esc(it.name)}">+ Al Carrito</button>
          </div>
        </footer>
      </article>
    `;
  }).join('');
}

async function loadIolSuggestions(forceRefresh = false) {
  if (sugState.loading) return;
  sugState.loading = true;
  const container = document.getElementById('sug-cards-container');
  const refreshBtn = document.getElementById('btn-sug-refresh');
  if (refreshBtn) { refreshBtn.disabled = true; refreshBtn.textContent = 'Escaneando IOL...'; }
  container.setAttribute('aria-busy', 'true');
  container.innerHTML = buildSugCardsSkeleton(6);

  const qs = new URLSearchParams({
    category: sugState.category,
    min_drawdown: String(sugState.minDrawdown),
    sort: sugState.sort,
    refresh: forceRefresh ? '1' : '0',
  });
  try {
    const res = await fetch(`/api/iol/suggestions?${qs.toString()}`);
    if (!res.ok) throw new Error('HTTP ' + res.status);
    const data = await res.json();
    sugState.loaded = true;
    sugState.items = data.items || [];

    document.getElementById('sug-kpi-scanned').textContent = String(data.universe_scanned || 0);
    document.getElementById('sug-kpi-count').textContent = String(data.total_opportunities || 0);
    document.getElementById('sug-kpi-dd').textContent = `${fmtNum(data.avg_drawdown_pct || 0, 1)}%`;
    document.getElementById('sug-kpi-up').textContent = `+${fmtNum(data.avg_upside_pct || 0, 1)}%`;
    document.getElementById('sug-updated-label').textContent =
      `Actualizado ${data.updated_at || ''} · CCL $${fmtNum(data.ccl || 0, 0)} · Informativo, no es asesoramiento`;
    document.getElementById('sug-status').textContent =
      `${data.total_opportunities || 0} oportunidades IOL cargadas`;
    const navBadge = document.getElementById('nav-sug-badge');
    if (navBadge && data.total_opportunities) navBadge.textContent = `${data.total_opportunities} TOP`;

    renderIolSuggestionCards(sugState.items);
  } catch {
    container.innerHTML = '<p class="down" style="font-size:12px;">Error consultando sugerencias de IOL en vivo. Intentá recalcular nuevamente.</p>';
  } finally {
    sugState.loading = false;
    container.removeAttribute('aria-busy');
    if (refreshBtn) { refreshBtn.disabled = false; refreshBtn.textContent = 'Recalcular en Vivo'; }
  }
}

function ensureIolSuggestionsLoaded(forceRefresh = false) {
  if (!sugState.loaded || forceRefresh) loadIolSuggestions(forceRefresh);
}

document.querySelectorAll('.sug-cat-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    sugState.category = btn.dataset.sugCat || 'all';
    document.querySelectorAll('.sug-cat-btn').forEach((b) => b.setAttribute('aria-pressed', String(b === btn)));
    loadIolSuggestions(false);
  });
});

document.querySelectorAll('.sug-dd-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    sugState.minDrawdown = Number(btn.dataset.sugDd) || 10;
    document.querySelectorAll('.sug-dd-btn').forEach((b) => b.setAttribute('aria-pressed', String(b === btn)));
    loadIolSuggestions(false);
  });
});

document.querySelectorAll('.sug-sort-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    sugState.sort = btn.dataset.sugSort || 'score';
    document.querySelectorAll('.sug-sort-btn').forEach((b) => b.setAttribute('aria-pressed', String(b === btn)));
    loadIolSuggestions(false);
  });
});

document.getElementById('btn-sug-refresh').addEventListener('click', () => loadIolSuggestions(true));

document.getElementById('sug-cards-container').addEventListener('click', (e) => {
  const openBtn = e.target.closest('[data-sug-open]');
  if (openBtn) {
    loadLiveStock(openBtn.dataset.sugOpen);
    return;
  }
  const cartBtn = e.target.closest('[data-sug-cart]');
  if (cartBtn) {
    const sym = cartBtn.dataset.sugCart;
    const name = cartBtn.dataset.sugName || sym;
    const existing = cartItems.find((x) => x.symbol === sym);
    if (existing) existing.qty = Number((existing.qty + 1).toFixed(4));
    else cartItems.push({ symbol: sym, name, qty: 1, include: true });
    syncCartStorage();
    const prev = cartBtn.textContent;
    cartBtn.textContent = '✓ En Carrito';
    setTimeout(() => { cartBtn.textContent = prev; }, 1100);
  }
});

document.getElementById('nav-view-stock').addEventListener('click', () => switchPrimaryView('stock'));
document.getElementById('nav-view-suggestions').addEventListener('click', () => switchPrimaryView('suggestions'));
document.getElementById('nav-view-investing').addEventListener('click', () => switchPrimaryView('investing'));
document.getElementById('nav-view-smart-money').addEventListener('click', () => switchPrimaryView('smart-money'));
document.getElementById('nav-view-argentina').addEventListener('click', () => switchPrimaryView('argentina'));
document.getElementById('nav-view-world').addEventListener('click', () => switchPrimaryView('world'));
document.getElementById('nav-view-tools').addEventListener('click', () => switchPrimaryView('tools'));
document.getElementById('btn-open-alerts')?.addEventListener('click', () => switchPrimaryView('tools'));
document.getElementById('btn-empty-open-sug').addEventListener('click', () => switchPrimaryView('suggestions'));
document.getElementById('btn-empty-open-inv').addEventListener('click', () => switchPrimaryView('investing'));
document.getElementById('btn-empty-open-sm').addEventListener('click', () => switchPrimaryView('smart-money'));
document.getElementById('btn-empty-open-arg').addEventListener('click', () => switchPrimaryView('argentina'));
document.getElementById('btn-empty-open-world').addEventListener('click', () => switchPrimaryView('world'));

// ═══════════════════════════════════════════════════════════════════════
// ARGENTINA MACRO (DolarAPI + ArgentinaDatos) & BYMA OPEN DATA
// ═══════════════════════════════════════════════════════════════════════
let argMacroData = null;
let argRateTab = 'pf';
let bymaPanel = 'public-bonds';
let cedearArbData = null;
let cedearArbFilter = 'ALL';

async function ensureArgentinaBymaLoaded(force = false) {
  await Promise.all([
    (!argMacroData || force) ? loadArgentinaMacro(force) : Promise.resolve(),
    loadBymaPanel(bymaPanel, force),
    loadCedearArbitrage(force),
    loadBondsAnalytics(force),
  ]);
}

async function loadCedearArbitrage(force = false) {
  if (cedearArbData && !force) { renderCedearArbitrage(); return; }
  const box = document.getElementById('cedear-arb-table-box');
  if (box) box.innerHTML = '<p style="color:var(--cyan); font-size:12px;">Calculando CCL implícito en tiempo real (BYMA vs EE.UU.)...</p>';
  try {
    const res = await fetch(`/api/argentina/cedear-arbitrage${force ? '?refresh=1' : ''}`);
    const d = await res.json();
    if (!res.ok) throw new Error(d.error || 'Error');
    cedearArbData = d;
    renderCedearArbitrage();
  } catch (e) {
    if (box) box.innerHTML = `<p class="down">Error cargando arbitraje: ${esc(e.message)}</p>`;
  }
}

function renderCedearArbitrage() {
  const d = cedearArbData;
  const box = document.getElementById('cedear-arb-table-box');
  const sum = document.getElementById('cedear-arb-summary');
  if (!d || !box) return;
  if (sum) {
    sum.innerHTML = `
      <div class="implied-fx-pill">Mediana CCL CEDEARs: <strong class="cyan">$${fmtNum(d.median_ccl, 1)}</strong></div>
      ${d.cheapest ? `<div class="implied-fx-pill">Más barato: <strong class="up">${esc(d.cheapest.symbol)} ($${fmtNum(d.cheapest.ccl_implicito, 1)} · ${fmtNum(d.cheapest.desvio_pct, 2)}%)</strong></div>` : ''}
      ${d.most_expensive ? `<div class="implied-fx-pill">Más caro: <strong class="down">${esc(d.most_expensive.symbol)} ($${fmtNum(d.most_expensive.ccl_implicito, 1)} · +${fmtNum(d.most_expensive.desvio_pct, 2)}%)</strong></div>` : ''}
    `;
  }
  const list = (d.items || []).filter((x) => cedearArbFilter === 'ALL' || x.estado === cedearArbFilter);
  if (!list.length) {
    box.innerHTML = '<p style="color:var(--text-2); font-size:12px;">Sin CEDEARs en este filtro en este momento.</p>';
    return;
  }
  box.innerHTML = `<table><thead><tr><th>CEDEAR</th><th>Ratio</th><th>ARS</th><th>USD</th><th>CCL Impl.</th><th>Desvío</th><th>Estado</th></tr></thead><tbody>${
    list.map((r) => {
      const cls = r.estado === 'BARATO' ? 'up' : (r.estado === 'CARO' ? 'down' : '');
      return `
        <tr>
          <td><button type="button" class="link-sym" data-open-sym="${esc(r.us_symbol)}">${esc(r.symbol)}</button></td>
          <td style="color:var(--text-2);">${r.ratio}:1</td>
          <td>$${fmtNum(r.ars_price, 0)}</td>
          <td>US$${fmtNum(r.us_price_usd, 2)}</td>
          <td class="cyan"><strong>$${fmtNum(r.ccl_implicito, 1)}</strong></td>
          <td class="${cls}"><strong>${r.desvio_pct > 0 ? '+' : ''}${fmtNum(r.desvio_pct, 2)}%</strong></td>
          <td class="${cls}"><strong>${esc(r.estado)}</strong></td>
        </tr>
      `;
    }).join('')
  }</tbody></table>`;
}

async function loadBondsAnalytics(force = false) {
  const box = document.getElementById('bonds-tir-table-box');
  if (!box) return;
  box.innerHTML = '<p style="color:var(--cyan); font-size:12px;">Calculando Paridad y TIR de soberanos argentinos...</p>';
  try {
    const res = await fetch(`/api/argentina/bonds-analytics${force ? '?refresh=1' : ''}`);
    const d = await res.json();
    if (!res.ok) throw new Error(d.error || 'Error');
    const list = d.bonds || [];
    if (!list.length) {
      box.innerHTML = '<p style="color:var(--text-2); font-size:12px;">Sin cotizaciones de bonos soberanos activas.</p>';
      return;
    }
    box.innerHTML = `<table><thead><tr><th>Bono</th><th>Ley</th><th>USD</th><th>Paridad</th><th>TIR Anual</th><th>Cupón</th><th>Próx. Pago</th><th>MEP Impl.</th></tr></thead><tbody>${
      list.map((b) => `
        <tr>
          <td><strong class="amber">${esc(b.symbol)}</strong><br><small style="color:var(--text-2);">Vto ${esc(b.maturity.slice(0, 4))}</small></td>
          <td>${esc(b.law)}</td>
          <td><strong>US$${fmtNum(b.price_usd, 2)}</strong></td>
          <td class="cyan">${fmtNum(b.parity_pct, 1)}%</td>
          <td class="up"><strong>${fmtNum(b.tir_pct, 2)}%</strong></td>
          <td>${fmtNum(b.coupon_pct, 2)}%</td>
          <td>US$${fmtNum(b.next_pay_usd, 2)}<br><small style="color:var(--text-2);">${esc(b.next_pay_date)}</small></td>
          <td>${b.mep_implicito ? `$${fmtNum(b.mep_implicito, 0)}` : '—'}</td>
        </tr>
      `).join('')
    }</tbody></table>`;
  } catch (e) {
    box.innerHTML = `<p class="down">Error cargando bonos: ${esc(e.message)}</p>`;
  }
}

document.querySelectorAll('.arb-filter-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    cedearArbFilter = btn.dataset.arbFilter;
    document.querySelectorAll('.arb-filter-btn').forEach((b) => b.setAttribute('aria-pressed', String(b === btn)));
    renderCedearArbitrage();
  });
});

async function loadArgentinaMacro(force = false) {
  const strip = document.getElementById('arg-dolar-strip');
  strip.innerHTML = '<p style="color:var(--cyan); font-size:12px;">Consultando DolarAPI y ArgentinaDatos en vivo...</p>';
  try {
    const res = await fetch(`/api/argentina/macro${force ? '?refresh=1' : ''}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'Error');
    argMacroData = data;
    renderArgentinaMacro();
  } catch (e) {
    strip.innerHTML = `<p class="down">No se pudo cargar macro Argentina: ${esc(e.message)}</p>`;
  }
}

function renderArgentinaMacro() {
  const d = argMacroData;
  if (!d) return;
  const strip = document.getElementById('arg-dolar-strip');
  strip.innerHTML = (d.dolares || []).map((x) => {
    const brecha = Number(x.brecha_oficial_pct || 0);
    const brechaHtml = x.casa !== 'oficial'
      ? `<span class="${brecha > 10 ? 'down' : 'up'}" style="font-size:10px;">Brecha ${brecha >= 0 ? '+' : ''}${fmtNum(brecha, 1)}%</span>`
      : `<span style="color:var(--text-2); font-size:10px;">Base</span>`;
    return `
      <div class="dolar-card">
        <div class="dolar-card-top"><span>${esc(x.nombre)}</span>${brechaHtml}</div>
        <div class="dolar-card-prices">
          <div><small>Compra</small><strong>$${fmtNum(x.compra, 0)}</strong></div>
          <div style="text-align:right;"><small>Venta</small><strong class="cyan">$${fmtNum(x.venta, 0)}</strong></div>
        </div>
      </div>
    `;
  }).join('');

  const s = d.summary || {};
  const rp = s.riesgo_pais || {};
  const rpHist = d.riesgo_pais_hist || [];
  let sparkSvg = '';
  if (rpHist.length >= 2) {
    const vals = rpHist.map((p) => Number(p.valor || 0));
    const mn = Math.min(...vals), mx = Math.max(...vals);
    const pts = vals.map((v, i) => {
      const px = (i / (vals.length - 1)) * 280;
      const py = 54 - ((v - mn) / Math.max(mx - mn, 1)) * 46;
      return `${px.toFixed(1)},${py.toFixed(1)}`;
    }).join(' ');
    sparkSvg = `<svg viewBox="0 0 280 60" style="width:100%; height:60px; background:var(--bg-0); border:1px solid var(--border);"><polyline fill="none" stroke="#ff9800" stroke-width="2" points="${pts}"/></svg>`;
  }

  const ipc12 = (d.inflacion_mensual || []).slice(-12);
  const maxIpc = Math.max(...ipc12.map((m) => Number(m.valor || 0)), 1);
  const ipcBars = ipc12.map((m) => {
    const hPct = Math.max(8, Math.round((Number(m.valor || 0) / maxIpc) * 85));
    return `
      <div class="ipc-bar-col" title="${esc(m.fecha)}: ${fmtNum(m.valor, 1)}%">
        <span style="color:var(--text-0); font-weight:700;">${fmtNum(m.valor, 1)}</span>
        <div class="ipc-bar-fill" style="height:${hPct}%;"></div>
        <span>${esc(m.fecha.slice(5))}</span>
      </div>
    `;
  }).join('');

  document.getElementById('arg-riesgo-ipc-box').innerHTML = `
    <div class="metric-grid" style="margin-block-end:10px;">
      <div class="metric-cell"><span>Riesgo País (EMBI)</span><strong class="amber">${fmtNum(rp.valor, 0)} bps</strong></div>
      <div class="metric-cell"><span>Var. Riesgo País</span><strong class="${(rp.delta_bps || 0) <= 0 ? 'up' : 'down'}">${(rp.delta_bps || 0) >= 0 ? '+' : ''}${fmtNum(rp.delta_bps, 0)} bps</strong></div>
      <div class="metric-cell"><span>Último IPC Mensual</span><strong class="cyan">${s.ultimo_ipc_mensual ? `${fmtNum(s.ultimo_ipc_mensual.valor, 1)}% (${esc(s.ultimo_ipc_mensual.fecha)})` : '—'}</strong></div>
      <div class="metric-cell"><span>Inflación Interanual</span><strong>${s.ipc_interanual ? `${fmtNum(s.ipc_interanual.valor, 1)}%` : `${fmtNum(s.ipc_12m_acum_pct, 1)}%`}</strong></div>
    </div>
    ${sparkSvg}
    <div style="margin-block-start:10px; font-size:10.5px; color:var(--text-2); text-transform:uppercase;">IPC Mensual · Últimos 12 meses (%)</div>
    <div class="ipc-bars">${ipcBars}</div>
  `;
  renderArgRatesTable();
}

function renderArgRatesTable() {
  const box = document.getElementById('arg-rates-table-box');
  if (!argMacroData) return;
  if (argRateTab === 'pf') {
    const rows = (argMacroData.plazos_fijos || []).slice(0, 14);
    box.innerHTML = `<div class="table-wrapper" style="max-block-size:290px;"><table><thead><tr><th>Banco / Entidad</th><th>TNA Clientes</th><th>TNA No Clientes</th><th>TEM</th><th>TEA Est.</th></tr></thead><tbody>${
      rows.map((r) => `
        <tr>
          <td><strong>${esc(r.entidad)}</strong></td>
          <td class="up"><strong>${fmtNum(r.tna_clientes, 2)}%</strong></td>
          <td>${fmtNum(r.tna_no_clientes, 2)}%</td>
          <td class="cyan">${fmtNum(r.tem, 2)}%</td>
          <td>${fmtNum(r.tea_estimada, 2)}%</td>
        </tr>
      `).join('')
    }</tbody></table></div>`;
  } else {
    const rows = (argMacroData.fci_money_market || []).slice(0, 18);
    box.innerHTML = `<div class="table-wrapper" style="max-block-size:290px;"><table><thead><tr><th>Fondo Money Market</th><th>TNA Est.</th><th>TEM</th><th>VCP</th><th>Fecha</th></tr></thead><tbody>${
      rows.map((r) => `
        <tr>
          <td><strong>${esc(r.fondo)}</strong></td>
          <td class="up"><strong>${fmtNum(r.tna_est, 2)}%</strong></td>
          <td class="cyan">${fmtNum(r.tem_est, 2)}%</td>
          <td>${fmtNum(r.vcp, 4)}</td>
          <td style="color:var(--text-2);">${esc(r.fecha)}</td>
        </tr>
      `).join('')
    }</tbody></table></div>`;
  }
}

async function loadBymaPanel(panel, force = false) {
  bymaPanel = panel;
  document.querySelectorAll('.byma-pill').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.panel === panel)));
  const q = document.getElementById('byma-search-input')?.value?.trim() || '';
  const box = document.getElementById('byma-table-box');
  box.innerHTML = '<p style="color:var(--cyan); font-size:12px;">Consultando BYMA Open Data en vivo...</p>';
  try {
    const res = await fetch(`/api/byma/panel?panel=${encodeURIComponent(panel)}&limit=100&search=${encodeURIComponent(q)}${force ? '&refresh=1' : ''}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'Error BYMA');
    document.getElementById('byma-count-badge').textContent = `${data.panel_label} · ${data.total_count} instrumentos`;
    const fxBox = document.getElementById('byma-implied-fx');
    if (data.implied_fx && data.implied_fx.length) {
      fxBox.innerHTML = data.implied_fx.map((x) => `
        <div class="implied-fx-pill">
          <strong class="amber">${esc(x.bono)}</strong>
          ${x.mep_implicito ? ` · MEP impl.: <strong class="cyan">$${fmtNum(x.mep_implicito, 1)}</strong>` : ''}
          ${x.ccl_implicito ? ` · CCL impl.: <strong class="up">$${fmtNum(x.ccl_implicito, 1)}</strong>` : ''}
        </div>
      `).join('');
    } else {
      fxBox.innerHTML = '';
    }
    const items = data.items || [];
    if (!items.length) {
      box.innerHTML = '<p style="color:var(--text-2); font-size:12px;">Sin operaciones activas en este panel ahora (o sin coincidencias para el filtro).</p>';
      return;
    }
    box.innerHTML = `<table><thead><tr><th>Ticker</th><th>Mon.</th><th>Último</th><th>Var %</th><th>Compra (Bid)</th><th>Venta (Ask)</th><th>Spread</th><th>Monto Operado</th><th>Vto / Plazo</th></tr></thead><tbody>${
      items.map((it) => {
        const cls = it.change_pct > 0 ? 'up' : (it.change_pct < 0 ? 'down' : '');
        const openSym = (panel === 'leading-equity' || panel === 'cedears') ? `${it.symbol}.BA` : it.symbol;
        return `
          <tr>
            <td><button type="button" class="link-sym" data-open-sym="${esc(openSym)}">${esc(it.symbol)}</button></td>
            <td>${esc(it.currency)}</td>
            <td><strong>${fmtNum(it.last, it.last < 10 ? 3 : 2)}</strong></td>
            <td class="${cls}"><strong>${it.change_pct > 0 ? '+' : ''}${fmtNum(it.change_pct, 2)}%</strong></td>
            <td>${it.bid ? fmtNum(it.bid, 2) : '—'}</td>
            <td>${it.ask ? fmtNum(it.ask, 2) : '—'}</td>
            <td style="color:var(--text-2);">${it.spread_pct ? `${fmtNum(it.spread_pct, 2)}%` : '—'}</td>
            <td class="cyan">${fmtCompact(it.volume_amount)}</td>
            <td style="color:var(--text-2);">${esc(it.maturity || it.settlement)}</td>
          </tr>
        `;
      }).join('')
    }</tbody></table>`;
  } catch (e) {
    box.innerHTML = `<p class="down">Error consultando BYMA: ${esc(e.message)}</p>`;
  }
}

document.getElementById('btn-arg-refresh').addEventListener('click', () => ensureArgentinaBymaLoaded(true));
document.getElementById('btn-byma-refresh').addEventListener('click', () => loadBymaPanel(bymaPanel, true));
document.querySelectorAll('.arg-rate-tab').forEach((btn) => {
  btn.addEventListener('click', () => {
    argRateTab = btn.dataset.rateTab;
    document.querySelectorAll('.arg-rate-tab').forEach((b) => b.setAttribute('aria-pressed', String(b === btn)));
    renderArgRatesTable();
  });
});
document.getElementById('byma-panel-pills').addEventListener('click', (e) => {
  const btn = e.target.closest('.byma-pill[data-panel]');
  if (btn) loadBymaPanel(btn.dataset.panel, false);
});
let _bymaSearchTimer = null;
document.getElementById('byma-search-input').addEventListener('input', () => {
  clearTimeout(_bymaSearchTimer);
  _bymaSearchTimer = setTimeout(() => loadBymaPanel(bymaPanel, false), 220);
});
document.getElementById('argentina-byma-view').addEventListener('click', (e) => {
  const target = e.target.closest('[data-open-sym]');
  if (target) loadLiveStock(target.dataset.openSym);
});

// ═══════════════════════════════════════════════════════════════════════
// WORLDMONITOR: GLOBAL MACRO & GEOPOLITICAL RADAR
// ═══════════════════════════════════════════════════════════════════════
let wmData = null;
let wmSevFilter = 'ALL';
let wmSelectedHotspotId = 'hormuz';

async function ensureWorldMonitorLoaded(force = false) {
  if (wmData && !force) return;
  document.getElementById('wm-macro-grid').innerHTML = '<p style="color:var(--cyan); font-size:12px;">Escaneando mercados globales, energía y noticias geopolíticas...</p>';
  try {
    const res = await fetch(`/api/world/monitor${force ? '?refresh=1' : ''}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || 'Error WorldMonitor');
    wmData = data;
    renderWorldMonitor();
  } catch (e) {
    document.getElementById('wm-macro-grid').innerHTML = `<p class="down">Error cargando WorldMonitor: ${esc(e.message)}</p>`;
  }
}

function renderWorldMonitor() {
  const d = wmData;
  if (!d) return;
  const badge = document.getElementById('wm-regime-badge');
  const risk = Number(d.global_risk_index || 50);
  badge.textContent = `ÍNDICE TENSIÓN ${risk}/100 · ${d.regime}`;
  badge.className = `wm-badge ${risk >= 68 ? 'CRITICAL' : (risk >= 42 ? 'ELEVATED' : 'MONITOR')}`;

  document.getElementById('wm-macro-grid').innerHTML = (d.macro_assets || []).map((a) => {
    const cls = a.change_pct > 0 ? 'up' : (a.change_pct < 0 ? 'down' : '');
    return `
      <button type="button" class="wm-asset-card" data-open-sym="${esc(a.symbol)}">
        <div style="display:flex; justify-content:space-between; font-size:10px; color:var(--text-2);">
          <span>${esc(a.cat)}</span><span>${esc(a.symbol)}</span>
        </div>
        <div style="font-size:12px; font-weight:700; margin-block:2px;">${esc(a.label)}</div>
        <div style="display:flex; justify-content:space-between; font-family:var(--font-mono); font-size:12.5px;">
          <strong>${a.price != null ? fmtNum(a.price, 2) : '—'}</strong>
          <span class="${cls}"><strong>${a.change_pct > 0 ? '+' : ''}${fmtNum(a.change_pct, 2)}%</strong></span>
        </div>
      </button>
    `;
  }).join('');

  // Real Natural Earth 1:110m cartographic world map SVG with shipping corridors & leader callouts
  const hotspots = d.hotspots || [];
  const svg = document.getElementById('wm-world-svg');
  const bgAndGraticules = `
    <defs>
      <radialGradient id="wm-ocean-grad" cx="50%" cy="45%" r="65%">
        <stop offset="0%" stop-color="#0d1726"/>
        <stop offset="100%" stop-color="#070b12"/>
      </radialGradient>
      <filter id="wm-glow" x="-30%" y="-30%" width="160%" height="160%">
        <feGaussianBlur stdDeviation="2.2" result="blur"/>
        <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
      </filter>
    </defs>
    <rect x="0" y="0" width="1000" height="470" fill="url(#wm-ocean-grad)"/>
    <!-- Latitude & Longitude Graticules -->
    <g stroke="#162238" stroke-width="0.7" stroke-dasharray="2,4">
      <line x1="20" y1="90.5" x2="980" y2="90.5"/>
      <line x1="20" y1="182.4" x2="980" y2="182.4"/>
      <line x1="20" y1="366.2" x2="980" y2="366.2"/>
      <line x1="180" y1="20" x2="180" y2="452"/>
      <line x1="340" y1="20" x2="340" y2="452"/>
      <line x1="500" y1="20" x2="500" y2="452"/>
      <line x1="660" y1="20" x2="660" y2="452"/>
      <line x1="820" y1="20" x2="820" y2="452"/>
    </g>
    <!-- Equator -->
    <line x1="20" y1="274.3" x2="980" y2="274.3" stroke="#1e3150" stroke-width="0.9" stroke-dasharray="5,4"/>
    <g fill="#3e5275" font-size="9" font-family="JetBrains Mono, monospace">
      <text x="24" y="87">60°N</text>
      <text x="24" y="179">30°N</text>
      <text x="24" y="271">0°</text>
      <text x="24" y="363">30°S</text>
    </g>
    <!-- Real Natural Earth 1:110m World Countries -->
    <path d="${WORLD_COUNTRIES_SVG_PATH}" fill="#142033" stroke="#2a4066" stroke-width="0.65" stroke-linejoin="round"/>
    <!-- Strategic Maritime Energy & Trade Corridors -->
    <g fill="none" stroke="#38bdf8" stroke-width="1.25" stroke-dasharray="4,4" opacity="0.42">
      <!-- US East Coast <-> Panama <-> Pacific -->
      <path d="M303,150 Q285,200 288,247 Q210,255 120,225"/>
      <!-- US East Coast <-> Gibraltar <-> Suez -->
      <path d="M303,150 Q395,142 485,168 Q548,186 604,211"/>
      <!-- Suez <-> Bab el-Mandeb <-> Hormuz <-> Malacca <-> Taiwan -->
      <path d="M604,211 Q626,226 650,193 Q708,242 773,268 Q806,242 822,201"/>
      <!-- South Atlantic / Argentina <-> Europe & Cape Route -->
      <path d="M337,383 Q415,310 485,168"/>
      <path d="M337,383 Q445,395 554,380 Q655,345 773,268" stroke-dasharray="2,5" opacity="0.65"/>
    </g>
  `;

  const nodesSvg = hotspots.map((hs) => {
    const col = hs.level === 'CRITICAL' ? '#ef4444' : (hs.level === 'ELEVATED' ? '#f59e0b' : '#38bdf8');
    const active = hs.id === wmSelectedHotspotId;
    const dx = Number(hs.dx ?? 16);
    const dy = Number(hs.dy ?? -6);
    const anchor = hs.anchor || 'start';
    const lx = hs.x + dx;
    const ly = hs.y + dy;
    const labelText = `${hs.short || hs.name.split('·')[0].split('&')[0].trim()} · ${hs.score}`;
    const pillW = Math.round(labelText.length * 6.1 + 14);
    const pillX = anchor === 'end' ? (lx - pillW + 4) : (anchor === 'middle' ? (lx - pillW / 2) : (lx - 4));
    const pillY = ly - 12;

    return `
      <g class="wm-hotspot-node" data-wm-hs="${esc(hs.id)}" tabindex="0" role="button" aria-label="${esc(hs.name)} (${hs.score}/100)">
        <!-- Leader line -->
        <line x1="${hs.x}" y1="${hs.y}" x2="${lx}" y2="${ly - 3}" stroke="${col}" stroke-width="${active ? 1.4 : 0.9}" opacity="0.75"/>
        <!-- Outer radar aura -->
        <circle cx="${hs.x}" cy="${hs.y}" r="${active ? 19 : 12}" fill="${col}" opacity="${active ? 0.26 : 0.14}">
          ${active ? `<animate attributeName="r" values="11;23;11" dur="2.4s" repeatCount="indefinite"/><animate attributeName="opacity" values="0.34;0.06;0.34" dur="2.4s" repeatCount="indefinite"/>` : ''}
        </circle>
        <!-- Core beacon -->
        <circle cx="${hs.x}" cy="${hs.y}" r="${active ? 6.2 : 4.6}" fill="${col}" stroke="#f8fafc" stroke-width="${active ? 1.8 : 1.1}" filter="url(#wm-glow)"/>
        <!-- Callout Pill -->
        <rect x="${pillX.toFixed(1)}" y="${pillY.toFixed(1)}" width="${pillW}" height="17" rx="4" fill="rgba(9, 13, 22, 0.88)" stroke="${active ? col : 'rgba(148, 163, 184, 0.28)'}" stroke-width="${active ? 1.3 : 0.8}"/>
        <text x="${lx}" y="${ly}" text-anchor="${anchor}" fill="${active ? '#ffffff' : '#dbe6f5'}" font-size="10.2" font-weight="${active ? '700' : '600'}" font-family="Inter, system-ui, sans-serif">${esc(labelText)}</text>
      </g>
    `;
  }).join('');

  const legendOverlay = `
    <g transform="translate(18, 434)">
      <rect x="0" y="0" width="388" height="24" rx="5" fill="rgba(9, 13, 22, 0.86)" stroke="#1f2d46" stroke-width="0.8"/>
      <circle cx="14" cy="12" r="4" fill="#ef4444"/><text x="23" y="15.5" fill="#cbd5e1" font-size="9.8">Crítico (≥75)</text>
      <circle cx="98" cy="12" r="4" fill="#f59e0b"/><text x="107" y="15.5" fill="#cbd5e1" font-size="9.8">Elevado (55-74)</text>
      <circle cx="195" cy="12" r="4" fill="#38bdf8"/><text x="204" y="15.5" fill="#cbd5e1" font-size="9.8">Monitoreo</text>
      <line x1="268" y1="12" x2="290" y2="12" stroke="#38bdf8" stroke-width="1.4" stroke-dasharray="3,3"/><text x="296" y="15.5" fill="#94a3b8" font-size="9.8">Rutas marítimas</text>
    </g>
  `;
  svg.innerHTML = bgAndGraticules + nodesSvg + legendOverlay;

  const selected = hotspots.find((h) => h.id === wmSelectedHotspotId) || hotspots[0];
  if (selected) renderWmHotspotDetail(selected);
  renderWmHeadlines();
}

function renderWmHotspotDetail(hs) {
  const box = document.getElementById('wm-hotspot-detail');
  const assetBtns = (hs.assets || []).map((a) => `<button type="button" class="tf-btn" data-open-sym="${esc(a)}">${esc(a)}</button>`).join('');
  const sigs = (hs.top_signals || []).length
    ? `<ul style="margin:6px 0 0 16px; padding:0; color:var(--text-1); font-size:11.5px;">${hs.top_signals.map((t) => `<li>${esc(t)}</li>`).join('')}</ul>`
    : '<div style="color:var(--text-2); font-size:11px; margin-top:4px;">Sin alertas de ruptura recientes en los últimos titulares RSS.</div>';
  box.innerHTML = `
    <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px;">
      <div>
        <strong class="amber" style="font-size:13px;">${esc(hs.name)}</strong>
        <span style="color:var(--text-2); font-size:11px;"> · ${esc(hs.type)}</span>
      </div>
      <span class="wm-badge ${esc(hs.level)}">${esc(hs.level)} · ${hs.score}/100</span>
    </div>
    <p style="margin:6px 0; color:var(--text-0); line-height:1.45;">${esc(hs.impact)}</p>
    <div style="display:flex; align-items:center; gap:6px; flex-wrap:wrap; margin-block:6px;">
      <span style="font-size:10.5px; color:var(--text-2); text-transform:uppercase;">Activos sensibles:</span>
      ${assetBtns}
    </div>
    ${sigs}
  `;
}

function renderWmHeadlines() {
  const box = document.getElementById('wm-headlines-box');
  if (!wmData) return;
  const list = (wmData.headlines || []).filter((h) => wmSevFilter === 'ALL' || h.severity === wmSevFilter);
  if (!list.length) {
    box.innerHTML = '<p style="color:var(--text-2); font-size:12px;">Sin alertas con este filtro.</p>';
    return;
  }
  box.innerHTML = list.map((h) => `
    <article style="padding:8px 10px; background:var(--bg-0); border:1px solid var(--border); display:flex; flex-direction:column; gap:4px;">
      <div style="display:flex; justify-content:space-between; align-items:center; gap:6px; flex-wrap:wrap;">
        <span class="wm-badge ${esc(h.severity)}">${esc(h.severity)}</span>
        <span style="font-size:10px; color:var(--text-2);">${esc(h.region)} · ${esc(h.source)}</span>
      </div>
      <a href="${esc(h.link)}" target="_blank" rel="noopener noreferrer" style="color:var(--text-0); font-size:12px; font-weight:600; text-decoration:none; line-height:1.35;">${esc(h.title)}</a>
      <div style="display:flex; gap:5px; flex-wrap:wrap;">
        ${(h.tags || []).map((t) => `<span style="font-size:9.5px; padding:1px 5px; background:#142034; color:var(--cyan);">${esc(t)}</span>`).join('')}
      </div>
    </article>
  `).join('');
}

document.getElementById('btn-wm-refresh').addEventListener('click', () => ensureWorldMonitorLoaded(true));
document.querySelectorAll('.wm-sev-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    wmSevFilter = btn.dataset.wmSev;
    document.querySelectorAll('.wm-sev-btn').forEach((b) => b.setAttribute('aria-pressed', String(b === btn)));
    renderWmHeadlines();
  });
});
document.getElementById('world-monitor-view').addEventListener('click', (e) => {
  const hsNode = e.target.closest('[data-wm-hs]');
  if (hsNode && wmData) {
    wmSelectedHotspotId = hsNode.dataset.wmHs;
    renderWorldMonitor();
    return;
  }
  const openSym = e.target.closest('[data-open-sym]');
  if (openSym) loadLiveStock(openSym.dataset.openSym);
});

// ═══════════════════════════════════════════════════════════════════════
// TRADINGAGENTS (BULL VS BEAR DEBATE), DEXTER RESEARCH & SEC EDGAR
// ═══════════════════════════════════════════════════════════════════════
function getAiHeaders() {
  const headers = { 'Content-Type': 'application/json' };
  let key = (localStorage.getItem('iol_ai_api_key') || '').trim();
  let prov = (localStorage.getItem('iol_ai_provider') || '').trim().toLowerCase();
  if (key.toLowerCase().startsWith('xai-') || prov === 'grok' || prov === 'xai') {
    localStorage.removeItem('iol_ai_api_key');
    localStorage.removeItem('iol_ai_provider');
    key = '';
    prov = '';
  }
  if (key) headers['X-AI-Api-Key'] = key;
  if (prov) headers['X-AI-Provider'] = prov;
  return headers;
}

function fmtRichMd(str) {
  return esc(str)
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/`([^`]+)`/g, '<code>$1</code>');
}

async function syncAiProviderBadge() {
  const badge = document.getElementById('ai-key-status-badge');
  const inp = document.getElementById('ai-api-key-input');
  let localKey = (localStorage.getItem('iol_ai_api_key') || '').trim();
  const localProv = (localStorage.getItem('iol_ai_provider') || '').trim().toLowerCase();
  if (localKey.toLowerCase().startsWith('xai-') || localProv === 'grok' || localProv === 'xai') {
    localStorage.removeItem('iol_ai_api_key');
    localStorage.removeItem('iol_ai_provider');
    localKey = '';
  }
  if (inp && localKey) inp.value = localKey;

  if (localKey) {
    if (badge) {
      badge.textContent = '● NVIDIA NIM Activo';
      badge.style.color = 'var(--up)';
    }
    return;
  }
  try {
    const r = await fetch('/api/ai/status');
    if (r.ok) {
      const st = await r.json();
      if (st.configured && badge) {
        badge.textContent = `● ${st.label}`;
        badge.style.color = 'var(--up)';
        return;
      }
    }
  } catch {}
  if (badge) {
    badge.textContent = 'Configurar API Key';
    badge.style.color = '';
  }
}

document.getElementById('ai-key-form')?.addEventListener('submit', (e) => {
  e.preventDefault();
  const badge = document.getElementById('ai-key-status-badge');
  const key = (document.getElementById('ai-api-key-input')?.value || '').trim();
  if (!key) return;
  if (key.toLowerCase().startsWith('xai-')) {
    localStorage.removeItem('iol_ai_api_key');
    localStorage.removeItem('iol_ai_provider');
    const input = document.getElementById('ai-api-key-input');
    if (input) input.value = '';
    if (badge) badge.textContent = 'xAI se configura solo en el servidor';
    return;
  }
  localStorage.setItem('iol_ai_api_key', key);
  localStorage.setItem('iol_ai_provider', 'nvidia');
  syncAiProviderBadge();
  const det = document.getElementById('ai-provider-details');
  if (det) det.open = false;
  if (currentQuote) loadTradingAgentsDebate(currentQuote.symbol);
});

document.getElementById('btn-clear-ai-key')?.addEventListener('click', () => {
  localStorage.removeItem('iol_ai_api_key');
  localStorage.removeItem('iol_ai_provider');
  const inp = document.getElementById('ai-api-key-input');
  if (inp) inp.value = '';
  syncAiProviderBadge();
});

syncAiProviderBadge();

async function loadTradingAgentsDebate(symbol) {
  const box = document.getElementById('trading-agents-box');
  box.innerHTML = `<p style="color:var(--cyan); font-size:12px;">Reuniendo comité TradingAgents (Fundamental, Técnico, Noticias, Bull vs. Bear y Riesgo) para ${esc(symbol)}...</p>`;
  try {
    const res = await fetch(`/api/ai/trading-agents/${encodeURIComponent(symbol)}`, { headers: getAiHeaders() });
    const d = await res.json();
    if (!res.ok) throw new Error(d.error || 'Error');
    lastAiLoadedSym = symbol;
    const toneCls = d.verdict_tone === 'up' ? 'up' : (d.verdict_tone === 'down' ? 'down' : 'amber');
    const rp = d.risk_plan || {};
    box.innerHTML = `
      <div class="ai-verdict-banner">
        <div>
          <div style="font-size:10px; color:var(--text-2); text-transform:uppercase;">Veredicto del Gestor de Riesgo · ${esc(d.engine)}</div>
          <div style="display:flex; align-items:baseline; gap:10px; margin-top:3px;">
            <strong class="${toneCls}" style="font-size:20px;">${esc(d.verdict)}</strong>
            <span style="color:var(--text-1); font-size:12px;">Convicción: <strong class="cyan">${d.conviction_pct}%</strong></span>
          </div>
        </div>
        <div style="display:grid; grid-template-columns:repeat(3, auto); gap:14px; font-size:11.5px;">
          <div><small style="display:block; color:var(--text-2); font-size:9.5px;">POSICIÓN SUGERIDA</small><strong>${esc(rp.position_size)}</strong></div>
          <div><small style="display:block; color:var(--text-2); font-size:9.5px;">STOP-LOSS REF.</small><strong class="down">${esc(rp.stop_loss_ref)}</strong></div>
          <div><small style="display:block; color:var(--text-2); font-size:9.5px;">OBJETIVO REF.</small><strong class="up">${esc(rp.target_ref)}</strong></div>
        </div>
      </div>

      <div class="ai-debate-grid">
        <div class="ai-debate-col bull">
          <strong class="up" style="font-size:12.5px;">▲ TESIS ALCISTA (Investigador BULL)</strong>
          <ul>${(d.debate?.bull_thesis || []).map((x) => `<li>${esc(x)}</li>`).join('')}</ul>
        </div>
        <div class="ai-debate-col bear">
          <strong class="down" style="font-size:12.5px;">▼ TESIS BAJISTA (Investigador BEAR)</strong>
          <ul>${(d.debate?.bear_thesis || []).map((x) => `<li>${esc(x)}</li>`).join('')}</ul>
        </div>
      </div>

      <div class="ai-analysts-grid">
        ${(d.analysts || []).map((an) => {
          const bCls = an.bias === 'ALCISTA' ? 'up' : (an.bias === 'BAJISTA' ? 'down' : 'amber');
          return `
            <div style="background:var(--bg-0); border:1px solid var(--border); padding:10px;">
              <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:6px;">
                <strong style="font-size:11.5px; color:var(--text-0);">${esc(an.role)}</strong>
                <span class="${bCls}" style="font-size:10px; font-weight:800;">${esc(an.bias)}</span>
              </div>
              <ul style="margin:0 0 0 14px; padding:0; font-size:11.5px; color:var(--text-1); display:flex; flex-direction:column; gap:4px;">
                ${(an.points || []).map((p) => `<li>${esc(p)}</li>`).join('')}
              </ul>
            </div>
          `;
        }).join('')}
      </div>
    `;
  } catch (e) {
    box.innerHTML = `<p class="down">Error ejecutando TradingAgents: ${esc(e.message)}</p>`;
  }
}

async function runDexterQuery(questionText) {
  if (!currentQuote) return;
  const out = document.getElementById('dexter-output-box');
  out.innerHTML = `<p style="color:var(--cyan); font-size:12px;">Dexter consultando motor IA y verificando datos en vivo + SEC EDGAR para ${esc(currentQuote.symbol)}...</p>`;
  try {
    const res = await fetch('/api/ai/dexter', {
      method: 'POST',
      headers: getAiHeaders(),
      body: JSON.stringify({ symbol: currentQuote.symbol, question: questionText || '' }),
    });
    const d = await res.json();
    if (!res.ok) throw new Error(d.error || 'Error Dexter');
    const errBanner = d.ai_error ? `<div style="margin-bottom:8px; padding:7px 10px; background:rgba(239,68,68,0.12); border:1px solid var(--down); color:var(--down); font-size:11.5px;">⚠ ${esc(d.ai_error)}</div>` : '';
    const stepsHtml = (d.steps || []).map((st) => `
      <div class="dexter-step">
        <span class="cyan" style="font-weight:700;">${st.step}. ${esc(st.phase)}</span>
        <span style="color:var(--text-2); font-family:var(--font-mono); font-size:10.5px;">${esc(st.tool)}</span>
        <span>${esc(st.finding)}</span>
      </div>
    `).join('');
    const metricsHtml = (d.verified_metrics || []).map((m) => `
      <div class="metric-cell"><span>${esc(m.metric)} (${esc(m.source)})</span><strong>${esc(m.value)}</strong></div>
    `).join('');
    out.innerHTML = `
      ${errBanner}
      <div style="font-size:10.5px; color:var(--text-2); margin-bottom:6px;">${esc(d.engine)}</div>
      <div class="dexter-answer">${fmtRichMd(d.answer)}</div>
      <div style="margin-block-start:10px; font-size:10.5px; color:var(--text-2); text-transform:uppercase;">Traza de Verificación Autónoma (Dexter)</div>
      <div class="dexter-trace">${stepsHtml}</div>
      <div class="metric-grid">${metricsHtml}</div>
    `;
  } catch (e) {
    out.innerHTML = `<p class="down">Error en Dexter: ${esc(e.message)}</p>`;
  }
}

document.getElementById('btn-refresh-ta-debate').addEventListener('click', () => {
  if (currentQuote) loadTradingAgentsDebate(currentQuote.symbol);
});
document.getElementById('dexter-form').addEventListener('submit', (e) => {
  e.preventDefault();
  runDexterQuery(document.getElementById('dexter-question-input').value);
});
document.querySelectorAll('.dexter-preset').forEach((btn) => {
  btn.addEventListener('click', () => {
    document.getElementById('dexter-question-input').value = btn.dataset.q;
    runDexterQuery(btn.dataset.q);
  });
});

async function loadSecEdgarFilings(symbol) {
  const box = document.getElementById('sec-edgar-box');
  box.innerHTML = `<p style="color:var(--cyan); font-size:12px;">Consultando API oficial SEC EDGAR (10-K, Form 4 Insiders, XBRL) para ${esc(symbol)}...</p>`;
  try {
    const res = await fetch(`/api/sec/filings/${encodeURIComponent(symbol)}`);
    const d = await res.json();
    if (!res.ok) throw new Error(d.error || 'Error SEC');
    lastSecLoadedSym = symbol;
    if (!d.found) {
      box.innerHTML = `<div class="terminal-box"><div class="box-body"><p style="color:var(--text-1); font-size:12.5px;">${esc(d.message)}</p></div></div>`;
      return;
    }
    const xbrl = d.xbrl_financials || {};
    const renderXbrlRow = (label, arr, isEps = false) => {
      if (!arr || !arr.length) return '';
      return `<tr><td><strong>${esc(label)}</strong></td>${arr.map((x) => `<td>${isEps ? `$${fmtNum(x.val, 2)}` : fmtCompact(x.val)}<br><small style="color:var(--text-2);">FY${x.fy}</small></td>`).join('')}</tr>`;
    };
    const xbrlRows = [
      renderXbrlRow('Ingresos (Revenue)', xbrl.revenue),
      renderXbrlRow('Utilidad Neta', xbrl.net_income),
      renderXbrlRow('Flujo de Caja Operativo', xbrl.operating_cash_flow),
      renderXbrlRow('Caja y Equivalentes', xbrl.cash),
      renderXbrlRow('EPS Diluido (USD)', xbrl.eps_diluted, true),
    ].filter(Boolean).join('');

    const ins = d.insider_trades || [];
    const isum = d.insider_summary || {};
    const insHtml = ins.length
      ? `<div class="table-wrapper" style="max-block-size:280px;"><table><thead><tr><th>Fecha</th><th>Ejecutivo / Insider</th><th>Cargo</th><th>Acción</th><th>Acciones</th><th>Precio</th><th>Monto USD</th><th>SEC</th></tr></thead><tbody>${
          ins.map((t) => `
            <tr>
              <td>${esc(t.date)}</td>
              <td><strong>${esc(t.insider)}</strong></td>
              <td style="color:var(--text-2);">${esc(t.role)}</td>
              <td class="${t.code === 'P' ? 'up' : (t.code === 'S' ? 'down' : 'cyan')}"><strong>${esc(t.action)}</strong></td>
              <td>${fmtNum(t.shares, 0)}</td>
              <td>${t.price_usd ? `$${fmtNum(t.price_usd, 2)}` : '—'}</td>
              <td><strong>${t.value_usd ? fmtCompact(t.value_usd) : '—'}</strong></td>
              <td><a href="${esc(t.url)}" target="_blank" rel="noopener noreferrer" class="cyan">XML</a></td>
            </tr>
          `).join('')
        }</tbody></table></div>`
      : '<p style="color:var(--text-2); font-size:12px;">Sin transacciones Form 4 no-derivadas parseadas recientemente.</p>';

    const filingsHtml = `<div class="table-wrapper" style="max-block-size:300px;"><table><thead><tr><th>Formulario</th><th>Fecha Presentación</th><th>Período</th><th>Descripción</th><th>Documento</th></tr></thead><tbody>${
      (d.filings || []).map((f) => `
        <tr>
          <td><strong class="amber">${esc(f.form)}</strong></td>
          <td>${esc(f.filing_date)}</td>
          <td style="color:var(--text-2);">${esc(f.report_date || '—')}</td>
          <td>${esc(f.description)}</td>
          <td>${f.url ? `<a href="${esc(f.url)}" target="_blank" rel="noopener noreferrer" class="cyan">Abrir SEC ↗</a>` : '—'}</td>
        </tr>
      `).join('')
    }</tbody></table></div>`;

    box.innerHTML = `
      <div class="terminal-box">
        <div class="box-header">
          <h2>${esc(d.name)} · CIK ${esc(d.cik)} (${esc(d.sic_description || 'SEC Issuer')})</h2>
          <a href="${esc(d.sec_url)}" target="_blank" rel="noopener noreferrer" class="btn-secondary" style="text-decoration:none;">Ver en SEC.gov ↗</a>
        </div>
        <div class="box-body">
          <div class="metric-grid">
            <div class="metric-cell"><span>Bolsa SEC</span><strong>${esc((d.exchanges || []).join(', ') || 'US')}</strong></div>
            <div class="metric-cell"><span>Form 4 Compras Insiders</span><strong class="up">${isum.buy_count || 0} (${fmtCompact(isum.buy_value_usd)})</strong></div>
            <div class="metric-cell"><span>Form 4 Ventas Insiders</span><strong class="down">${isum.sell_count || 0} (${fmtCompact(isum.sell_value_usd)})</strong></div>
            <div class="metric-cell"><span>Filings Recientes</span><strong class="cyan">${(d.filings || []).length}</strong></div>
          </div>
        </div>
      </div>

      ${xbrlRows ? `
      <div class="terminal-box">
        <div class="box-header"><h2>Estados Financieros Auditados SEC XBRL (10-K / 20-F)</h2></div>
        <div class="box-body"><div class="table-wrapper"><table><tbody>${xbrlRows}</tbody></table></div></div>
      </div>` : ''}

      <div class="terminal-box">
        <div class="box-header"><h2>Operaciones Oficiales de CEOs e Insiders (Form 4 XML)</h2></div>
        <div class="box-body">${insHtml}</div>
      </div>

      <div class="terminal-box">
        <div class="box-header"><h2>Presentaciones Oficiales SEC EDGAR (10-K, 10-Q, 8-K, DEF 14A)</h2></div>
        <div class="box-body">${filingsHtml}</div>
      </div>
    `;
  } catch (e) {
    box.innerHTML = `<p class="down">Error consultando SEC EDGAR: ${esc(e.message)}</p>`;
  }
}

document.querySelectorAll('.sm-pol-type-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    smPolFilterType = btn.dataset.polType;
    document.querySelectorAll('.sm-pol-type-btn').forEach((b) => b.setAttribute('aria-pressed', String(b === btn)));
    renderSmPoliticiansTable();
  });
});

document.querySelectorAll('.sm-pol-party-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    smPolFilterParty = btn.dataset.polParty;
    document.querySelectorAll('.sm-pol-party-btn').forEach((b) => b.setAttribute('aria-pressed', String(b === btn)));
    renderSmPoliticiansTable();
  });
});

document.querySelectorAll('.sm-bank-filter-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    smBankFilter = btn.dataset.bankFilter;
    document.querySelectorAll('.sm-bank-filter-btn').forEach((b) => b.setAttribute('aria-pressed', String(b === btn)));
    renderSmBanksTable();
  });
});

document.getElementById('sm-13f-fund-pills').addEventListener('click', (e) => {
  const btn = e.target.closest('.fund-pill[data-fund]');
  if (btn) loadSm13F(btn.dataset.fund, false);
});

document.getElementById('btn-refresh-pol').addEventListener('click', () => loadSmPoliticians(true));
document.getElementById('btn-refresh-ceo').addEventListener('click', () => loadSmCeos(true));
document.getElementById('btn-refresh-inst').addEventListener('click', () => loadSmBanksAnd13F(true));
document.getElementById('btn-refresh-traders').addEventListener('click', () => loadSmTraders(true));

document.getElementById('smart-money-view').addEventListener('click', (e) => {
  const target = e.target.closest('[data-open-sym]');
  if (target) loadLiveStock(target.dataset.openSym);
});

document.getElementById('panel-news').addEventListener('click', (e) => {
  const target = e.target.closest('[data-open-sym]');
  if (target) loadLiveStock(target.dataset.openSym);
});

document.getElementById('empty-view').addEventListener('click', (e) => {
  const target = e.target.closest('[data-open-sym]');
  if (target) loadLiveStock(target.dataset.openSym);
});

document.querySelectorAll('.news-filter-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    activeNewsFilter = btn.dataset.newsFilter || 'all';
    document.querySelectorAll('.news-filter-btn').forEach((b) => {
      b.setAttribute('aria-pressed', String(b === btn));
    });
    if (currentQuote) renderNews(currentQuote);
  });
});

document.getElementById('btn-refresh-home-news')?.addEventListener('click', () => loadTopMarketNews());

setDefaultDateInputs();
syncCartStorage();
loadTopMarketNews();
loadInvestingSummary();

// ═══════════════════════════════════════════════════════════════════════
// WATCHLIST, MULTI-TICKER COMPARATOR, CALENDAR, ALERTS & CTRL+K PALETTE
// ═══════════════════════════════════════════════════════════════════════
const DEFAULT_WATCHLIST = ['AAPL', 'NVDA', 'MELI', 'YPF', 'GGAL', 'SPY'];
let watchlistSyms = JSON.parse(localStorage.getItem('iol_watchlist_v1') || 'null') || [...DEFAULT_WATCHLIST];
let userAlerts = JSON.parse(localStorage.getItem('iol_alerts_v1') || '[]');
let activeCmpPeriod = '1A';
let toolsBooted = false;

function saveWatchlist() {
  localStorage.setItem('iol_watchlist_v1', JSON.stringify(watchlistSyms));
  syncWatchlistStarBtn();
}

function syncWatchlistStarBtn() {
  const btn = document.getElementById('btn-toggle-watchlist');
  if (!btn || !currentQuote) return;
  const inWl = watchlistSyms.includes(currentQuote.symbol.toUpperCase());
  btn.textContent = inWl ? '★ En Watchlist' : '☆ Watchlist';
  btn.style.borderColor = inWl ? 'var(--accent)' : '';
  btn.style.color = inWl ? 'var(--accent)' : '';
}

document.getElementById('btn-toggle-watchlist')?.addEventListener('click', () => {
  if (!currentQuote) return;
  const s = currentQuote.symbol.toUpperCase();
  if (watchlistSyms.includes(s)) watchlistSyms = watchlistSyms.filter((x) => x !== s);
  else watchlistSyms = [s, ...watchlistSyms].slice(0, 24);
  saveWatchlist();
  if (toolsBooted) loadWatchlistLive();
});

async function ensureToolsViewLoaded() {
  renderAlertsList();
  if (!toolsBooted) {
    toolsBooted = true;
    await Promise.all([loadWatchlistLive(), runStockComparator(), loadCalendarEvents(), checkUserAlerts(false)]);
  } else {
    loadWatchlistLive();
  }
}

async function loadWatchlistLive() {
  const grid = document.getElementById('wl-cards-grid');
  if (!grid) return;
  if (!watchlistSyms.length) {
    grid.innerHTML = '<p style="color:var(--text-2); font-size:12px;">Tu Watchlist está vacía. Agregá un ticker arriba o hacé clic en ☆ Watchlist en cualquier acción.</p>';
    return;
  }
  grid.innerHTML = '<p style="color:var(--cyan); font-size:12px;">Actualizando cotizaciones en vivo de tu Watchlist...</p>';
  try {
    const res = await fetch(`/api/stocks/compare?symbols=${encodeURIComponent(watchlistSyms.slice(0, 5).join(','))}&period=1M`);
    const extra = watchlistSyms.slice(5, 10);
    const res2 = extra.length >= 2 ? await fetch(`/api/stocks/compare?symbols=${encodeURIComponent(extra.join(','))}&period=1M`) : null;
    const d1 = res.ok ? await res.json() : { items: [] };
    const d2 = (res2 && res2.ok) ? await res2.json() : { items: [] };
    const mapBySym = new Map();
    [...(d1.items || []), ...(d2.items || [])].forEach((it) => mapBySym.set(it.symbol.toUpperCase(), it));

    grid.innerHTML = watchlistSyms.map((sym) => {
      const it = mapBySym.get(sym.toUpperCase());
      const chg = it ? Number(it.change_1d_pct || 0) : null;
      const cls = chg !== null ? (chg >= 0 ? 'up' : 'down') : '';
      return `
        <div class="wl-card">
          <div style="display:flex; justify-content:space-between; align-items:center;">
            <button type="button" class="link-sym" data-open-sym="${esc(sym)}" style="font-size:13px;">${esc(sym)}</button>
            <button type="button" class="btn-del" data-wl-remove="${esc(sym)}" style="padding:1px 5px; font-size:10px;" title="Quitar">✕</button>
          </div>
          <div style="font-size:10.5px; color:var(--text-2); white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">${esc(it?.name || 'Watchlist')}</div>
          <div style="display:flex; justify-content:space-between; align-items:baseline; font-family:var(--font-mono); font-size:12.5px;">
            <strong>${it ? `${esc(it.currency)} ${fmtNum(it.price, 2)}` : 'Clic para ver'}</strong>
            ${chg !== null ? `<span class="${cls}"><strong>${chg > 0 ? '+' : ''}${fmtNum(chg, 2)}%</strong></span>` : ''}
          </div>
          <div style="display:flex; gap:4px; margin-top:2px;">
            <button type="button" class="tf-btn" data-open-sym="${esc(sym)}" style="flex:1; font-size:10px;">Analizar</button>
            <button type="button" class="tf-btn" data-wl-cmp="${esc(sym)}" style="font-size:10px;">+ Comp.</button>
          </div>
        </div>
      `;
    }).join('');
  } catch {
    grid.innerHTML = watchlistSyms.map((sym) => `
      <div class="wl-card">
        <button type="button" class="link-sym" data-open-sym="${esc(sym)}">${esc(sym)}</button>
      </div>
    `).join('');
  }
}

document.getElementById('wl-add-form')?.addEventListener('submit', (e) => {
  e.preventDefault();
  const inp = document.getElementById('wl-add-input');
  const sym = inp.value.trim().toUpperCase();
  if (!sym) return;
  if (!watchlistSyms.includes(sym)) {
    watchlistSyms = [sym, ...watchlistSyms].slice(0, 24);
    saveWatchlist();
  }
  inp.value = '';
  loadWatchlistLive();
  loadCalendarEvents();
});
document.getElementById('btn-wl-refresh')?.addEventListener('click', loadWatchlistLive);

const CMP_COLORS = ['#00d4ff', '#ff9500', '#00e676', '#f472b6', '#a78bfa'];
async function runStockComparator() {
  const symsVal = document.getElementById('cmp-symbols-input')?.value?.trim() || 'YPF,VIST,PAM';
  const box = document.getElementById('cmp-table-box');
  const svg = document.getElementById('cmp-chart-svg');
  const leg = document.getElementById('cmp-legend');
  if (!box) return;
  box.innerHTML = '<p style="color:var(--cyan); font-size:12px;">Comparando series históricas y fundamentales en vivo...</p>';
  try {
    const res = await fetch(`/api/stocks/compare?symbols=${encodeURIComponent(symsVal)}&period=${encodeURIComponent(activeCmpPeriod)}`);
    const d = await res.json();
    if (!res.ok) throw new Error(d.error || 'Error');
    const items = d.items || [];
    const dates = d.dates || [];
    const norm = d.normalized_base100 || {};
    const keys = Object.keys(norm);

    if (leg) {
      leg.innerHTML = keys.map((k, idx) => {
        const arr = norm[k];
        const last = arr[arr.length - 1] - 100;
        return `<span style="display:inline-flex; align-items:center; gap:5px;"><i style="display:inline-block; width:10px; height:10px; background:${CMP_COLORS[idx % CMP_COLORS.length]};"></i><strong>${esc(k)}</strong> <span class="${last >= 0 ? 'up' : 'down'}">(${last >= 0 ? '+' : ''}${fmtNum(last, 1)}%)</span></span>`;
      }).join('');
    }

    if (svg && dates.length >= 2 && keys.length >= 1) {
      const W = 860, H = 260, pL = 52, pR = 16, pT = 18, pB = 26;
      const plotW = W - pL - pR, plotH = H - pT - pB;
      const allV = keys.flatMap((k) => norm[k]);
      const minV = Math.min(...allV, 95), maxV = Math.max(...allV, 105);
      const toX = (i) => pL + (i / (dates.length - 1)) * plotW;
      const toY = (v) => pT + plotH * (1 - (v - minV) / Math.max(maxV - minV, 1));
      let grid = '';
      for (let s = 0; s <= 4; s++) {
        const gv = minV + (s / 4) * (maxV - minV);
        const gy = toY(gv);
        grid += `<line x1="${pL}" y1="${gy}" x2="${W - pR}" y2="${gy}" stroke="#1c2536" stroke-dasharray="3,3"/>`;
        grid += `<text x="${pL - 6}" y="${gy + 4}" fill="#6c7c99" font-size="10" text-anchor="end">${gv.toFixed(0)}</text>`;
      }
      const y100 = toY(100);
      const lines = keys.map((k, idx) => {
        const pts = norm[k].map((v, i) => `${toX(i).toFixed(1)},${toY(v).toFixed(1)}`).join(' ');
        return `<polyline fill="none" stroke="${CMP_COLORS[idx % CMP_COLORS.length]}" stroke-width="2.2" points="${pts}"/>`;
      }).join('');
      svg.innerHTML = `${grid}<line x1="${pL}" y1="${y100}" x2="${W - pR}" y2="${y100}" stroke="#475569" stroke-dasharray="4,3"/>${lines}<text x="${pL}" y="${H - 6}" fill="#6c7c99" font-size="10">${esc(dates[0])}</text><text x="${W - pR}" y="${H - 6}" fill="#6c7c99" font-size="10" text-anchor="end">${esc(dates[dates.length - 1])}</text>`;
    }

    box.innerHTML = `<table><thead><tr><th>Ticker</th><th>Precio</th><th>1D %</th><th>Retorno ${esc(activeCmpPeriod)}</th><th>Volatilidad</th><th>Max DD</th><th>P/E</th><th>ROE</th><th>RSI 14</th><th>Target Upside</th></tr></thead><tbody>${
      items.map((it) => {
        const rCls = (it.period_return_pct || 0) >= 0 ? 'up' : 'down';
        const roeVal = it.roe != null ? (Math.abs(it.roe) <= 2.5 ? it.roe * 100 : it.roe) : null;
        return `
          <tr>
            <td><button type="button" class="link-sym" data-open-sym="${esc(it.symbol)}">${esc(it.symbol)}</button></td>
            <td>${esc(it.currency)} ${fmtNum(it.price, 2)}</td>
            <td class="${(it.change_1d_pct || 0) >= 0 ? 'up' : 'down'}">${it.change_1d_pct > 0 ? '+' : ''}${fmtNum(it.change_1d_pct, 2)}%</td>
            <td class="${rCls}"><strong>${(it.period_return_pct || 0) > 0 ? '+' : ''}${fmtNum(it.period_return_pct, 2)}%</strong></td>
            <td>${it.volatility_pct != null ? `${fmtNum(it.volatility_pct, 1)}%` : '—'}</td>
            <td class="down">${it.max_drawdown_pct != null ? `${fmtNum(it.max_drawdown_pct, 1)}%` : '—'}</td>
            <td>${it.pe_ratio ? `${fmtNum(it.pe_ratio, 1)}x` : '—'}</td>
            <td>${roeVal != null ? `${fmtNum(roeVal, 1)}%` : '—'}</td>
            <td class="cyan">${it.rsi_14 != null ? fmtNum(it.rsi_14, 1) : '—'}</td>
            <td class="${(it.target_upside_pct || 0) >= 0 ? 'up' : 'down'}">${it.target_upside_pct != null ? `${it.target_upside_pct > 0 ? '+' : ''}${fmtNum(it.target_upside_pct, 1)}%` : '—'}</td>
          </tr>
        `;
      }).join('')
    }</tbody></table>`;
  } catch (e) {
    box.innerHTML = `<p class="down">Error comparando acciones: ${esc(e.message)}</p>`;
  }
}

document.getElementById('cmp-form')?.addEventListener('submit', (e) => { e.preventDefault(); runStockComparator(); });
document.querySelectorAll('.cmp-preset').forEach((btn) => {
  btn.addEventListener('click', () => {
    document.getElementById('cmp-symbols-input').value = btn.dataset.syms;
    runStockComparator();
  });
});
document.querySelectorAll('.cmp-tf-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    activeCmpPeriod = btn.dataset.cmpTf;
    document.querySelectorAll('.cmp-tf-btn').forEach((b) => b.setAttribute('aria-pressed', String(b === btn)));
    runStockComparator();
  });
});

async function loadCalendarEvents() {
  const box = document.getElementById('calendar-events-box');
  if (!box) return;
  box.innerHTML = '<p style="color:var(--cyan); font-size:12px;">Consultando próximos balances y dividendos...</p>';
  const syms = (watchlistSyms.length ? watchlistSyms : DEFAULT_WATCHLIST).slice(0, 10).join(',');
  try {
    const res = await fetch(`/api/stocks/calendar?symbols=${encodeURIComponent(syms)}`);
    const d = await res.json();
    const evs = d.events || [];
    const coupons = d.bond_coupons || [];
    box.innerHTML = `
      <div class="table-wrapper" style="max-block-size:240px; margin-block-end:10px;">
        <table><thead><tr><th>Ticker</th><th>Próx. Balance</th><th>EPS Est.</th><th>Ex-Dividendo</th><th>Yield</th></tr></thead><tbody>${
          evs.map((e) => `
            <tr>
              <td><button type="button" class="link-sym" data-open-sym="${esc(e.symbol)}">${esc(e.symbol)}</button></td>
              <td class="amber"><strong>${esc(e.earnings_date || 'A confirmar')}</strong></td>
              <td>${e.eps_estimate != null ? `US$${fmtNum(e.eps_estimate, 2)}` : '—'}</td>
              <td class="cyan">${esc(e.ex_dividend_date || '—')}</td>
              <td class="up">${e.dividend_yield_pct != null ? `${fmtNum(e.dividend_yield_pct, 2)}%` : '—'}</td>
            </tr>
          `).join('')
        }</tbody></table>
      </div>
      <div style="font-size:10.5px; color:var(--text-2); text-transform:uppercase; margin-bottom:5px;">Próximos Cupones Bonos Soberanos ARG</div>
      <div style="display:flex; flex-direction:column; gap:5px;">
        ${coupons.map((c) => `
          <div style="padding:6px 8px; background:var(--bg-0); border:1px solid var(--border); font-size:11.5px; display:flex; justify-content:space-between; gap:8px;">
            <span><strong class="amber">${esc(c.date)}</strong> · ${esc(c.event)}</span>
            <span class="cyan" style="white-space:nowrap;">${esc(c.type)}</span>
          </div>
        `).join('')}
      </div>
    `;
  } catch {
    box.innerHTML = '<p class="down">No se pudo cargar el calendario de eventos.</p>';
  }
}
document.getElementById('btn-cal-refresh')?.addEventListener('click', loadCalendarEvents);

// ALERTS ENGINE
function saveAlerts() {
  localStorage.setItem('iol_alerts_v1', JSON.stringify(userAlerts));
  renderAlertsList();
}

function renderAlertsList() {
  const badge = document.getElementById('alerts-count-badge');
  if (badge) {
    const trigCount = userAlerts.filter((a) => a.triggered).length;
    badge.textContent = trigCount > 0 ? `${trigCount}!` : String(userAlerts.length);
    badge.style.color = trigCount > 0 ? 'var(--up)' : '';
  }
  const box = document.getElementById('alerts-list-box');
  if (!box) return;
  if (!userAlerts.length) {
    box.innerHTML = '<p style="color:var(--text-2); font-size:12px;">Sin alertas activas. Probá crear una (ej: <code>YPF</code> Precio ≤ 30 o <code>DOLAR_MEP</code> Dólar MEP ≥ 1700).</p>';
    return;
  }
  box.innerHTML = `<div style="display:flex; flex-direction:column; gap:6px;">${
    userAlerts.map((a, idx) => `
      <div style="padding:7px 9px; background:var(--bg-0); border:1px solid ${a.triggered ? 'var(--up)' : 'var(--border)'}; display:flex; justify-content:space-between; align-items:center; gap:8px; font-size:11.5px;">
        <div>
          <strong class="amber">${esc(a.symbol)}</strong>
          · ${a.metric === 'mep' ? 'Dólar MEP' : (a.metric === 'rsi' ? 'RSI 14' : 'Precio')}
          <strong>${a.op === 'lte' ? '≤' : '≥'} ${fmtNum(a.target, 2)}</strong>
          ${a.lastValue != null ? `<span style="color:var(--text-2);"> (Actual: ${fmtNum(a.lastValue, 2)})</span>` : ''}
        </div>
        <div style="display:flex; align-items:center; gap:6px;">
          <span class="${a.triggered ? 'up' : 'cyan'}" style="font-size:10px; font-weight:800;">${a.triggered ? '¡DISPARADA!' : 'ACTIVA'}</span>
          <button type="button" class="btn-del" data-del-alert="${idx}" style="padding:1px 6px; font-size:10px;">✕</button>
        </div>
      </div>
    `).join('')
  }</div>`;
}

function showAlertToast(msg) {
  const t = document.getElementById('alert-toast-box');
  if (!t) return;
  t.innerHTML = `<strong class="amber">🔔 Alerta de Mercado</strong><div style="margin-top:3px;">${esc(msg)}</div>`;
  t.hidden = false;
  setTimeout(() => { t.hidden = true; }, 6500);
}

async function checkUserAlerts(notify = true) {
  if (!userAlerts.length) return;
  let mepVal = null;
  if (userAlerts.some((a) => a.metric === 'mep')) {
    try {
      const r = await fetch('/api/argentina/macro');
      if (r.ok) mepVal = Number((await r.json()).summary?.mep_venta || 0);
    } catch {}
  }
  for (const a of userAlerts) {
    let cur = null;
    if (a.metric === 'mep') {
      cur = mepVal;
    } else {
      try {
        const r = await fetch(`/api/stocks/quote/${encodeURIComponent(a.symbol)}`);
        if (r.ok) {
          const q = (await r.json()).quote;
          cur = a.metric === 'rsi' ? Number(q?.indicators?.rsi_14) : Number(q?.price);
        }
      } catch {}
    }
    if (cur !== null && Number.isFinite(cur) && cur > 0) {
      a.lastValue = cur;
      const hit = a.op === 'lte' ? (cur <= a.target) : (cur >= a.target);
      if (hit && !a.triggered && notify) {
        showAlertToast(`${a.symbol} alcanzó ${fmtNum(cur, 2)} (objetivo ${a.op === 'lte' ? '≤' : '≥'} ${fmtNum(a.target, 2)})`);
      }
      a.triggered = hit;
    }
  }
  saveAlerts();
}

document.getElementById('alert-create-form')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const metric = document.getElementById('alert-metric-select').value;
  const sym = (document.getElementById('alert-sym-input').value.trim().toUpperCase()) || (metric === 'mep' ? 'DOLAR_MEP' : '');
  const op = document.getElementById('alert-op-select').value;
  const target = Number(document.getElementById('alert-val-input').value);
  if (!sym || !Number.isFinite(target)) return;
  userAlerts.unshift({ symbol: sym, metric, op, target, triggered: false, lastValue: null });
  document.getElementById('alert-val-input').value = '';
  saveAlerts();
  await checkUserAlerts(true);
});

document.getElementById('btn-alerts-check')?.addEventListener('click', () => checkUserAlerts(true));
document.getElementById('tools-view')?.addEventListener('click', (e) => {
  const delAl = e.target.closest('[data-del-alert]');
  if (delAl) {
    userAlerts.splice(Number(delAl.dataset.delAlert), 1);
    saveAlerts();
    return;
  }
  const remWl = e.target.closest('[data-wl-remove]');
  if (remWl) {
    watchlistSyms = watchlistSyms.filter((x) => x !== remWl.dataset.wlRemove);
    saveWatchlist();
    loadWatchlistLive();
    return;
  }
  const addCmp = e.target.closest('[data-wl-cmp]');
  if (addCmp) {
    const inp = document.getElementById('cmp-symbols-input');
    const parts = inp.value.split(',').map((s) => s.trim().toUpperCase()).filter(Boolean);
    if (!parts.includes(addCmp.dataset.wlCmp)) parts.push(addCmp.dataset.wlCmp);
    inp.value = parts.slice(-5).join(',');
    runStockComparator();
    return;
  }
  const openSym = e.target.closest('[data-open-sym]');
  if (openSym) loadLiveStock(openSym.dataset.openSym);
});
renderAlertsList();

// BLOOMBERG-STYLE COMMAND PALETTE (CTRL+K / CMD+K)
const cmdDialog = document.getElementById('cmd-palette-dialog');
const cmdInput = document.getElementById('cmd-palette-input');
const cmdResults = document.getElementById('cmd-palette-results');
const CMD_SHORTCUTS = [
  { label: 'Mapa de Índices (Treemap 11 Sectores S&P 500)', tag: 'MODAL', action: () => openMarketMap() },
  { label: 'Argentina & BYMA (Dólar, Bonos TIR, Arbitraje CEDEARs)', tag: 'VISTA', action: () => switchPrimaryView('argentina') },
  { label: 'Radar Global · WorldMonitor (Geopolítica y Energía)', tag: 'VISTA', action: () => switchPrimaryView('world') },
  { label: 'Watchlist, Comparador Base 100, Calendario y Alertas', tag: 'VISTA', action: () => switchPrimaryView('tools') },
  { label: 'Oportunidades (Mayor Downside / Potencial Upside)', tag: 'VISTA', action: () => switchPrimaryView('suggestions') },
  { label: 'Catálogo Investing.com (45.000+ Acciones Globales)', tag: 'VISTA', action: () => switchPrimaryView('investing') },
  { label: 'Smart Money (Políticos, CEOs, Bancos Wall Street y 13F)', tag: 'VISTA', action: () => switchPrimaryView('smart-money') },
  { label: 'Ir a Vista Clara (Mi Cartera IOL, QuantStats y Asistente IA)', tag: 'LINK', action: () => { window.location.href = '/clara'; } },
];
let cmdItemsRendered = [];
let cmdActiveIdx = 0;
let cmdSearchTimer = null;

function openCmdPalette() {
  if (!cmdDialog) return;
  cmdInput.value = '';
  renderCmdResults('');
  if (!cmdDialog.open) cmdDialog.showModal();
  setTimeout(() => cmdInput.focus(), 20);
}

async function renderCmdResults(query) {
  const q = (query || '').trim().toLowerCase();
  const matched = CMD_SHORTCUTS.filter((c) => !q || c.label.toLowerCase().includes(q));
  let stockMatches = [];
  if (q.length >= 1) {
    try {
      const r = await fetch(`/api/stocks/search?q=${encodeURIComponent(q)}`);
      if (r.ok) {
        const arr = (await r.json()).results || [];
        stockMatches = arr.slice(0, 8).map((s) => ({
          label: `${s.symbol} — ${s.name || ''}`,
          tag: s.exchange || s.country || 'STOCK',
          action: () => loadLiveStock(s.symbol),
        }));
      }
    } catch {}
  }
  cmdItemsRendered = [...stockMatches, ...matched];
  cmdActiveIdx = 0;
  cmdResults.innerHTML = cmdItemsRendered.length
    ? cmdItemsRendered.map((it, idx) => `
        <li>
          <button type="button" class="cmd-item ${idx === 0 ? 'is-active' : ''}" data-cmd-idx="${idx}">
            <span>${esc(it.label)}</span>
            <span class="cyan" style="font-size:10px; font-family:var(--font-mono);">${esc(it.tag)}</span>
          </button>
        </li>
      `).join('')
    : '<li style="padding:10px; color:var(--text-2); font-size:12px;">Sin resultados. Presioná Enter para buscar directamente en el mercado.</li>';
}

document.getElementById('btn-open-cmd')?.addEventListener('click', openCmdPalette);
document.addEventListener('keydown', (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
    e.preventDefault();
    openCmdPalette();
  }
});
cmdInput?.addEventListener('input', () => {
  clearTimeout(cmdSearchTimer);
  cmdSearchTimer = setTimeout(() => renderCmdResults(cmdInput.value), 120);
});
cmdInput?.addEventListener('keydown', (e) => {
  if (e.key === 'ArrowDown') {
    e.preventDefault();
    cmdActiveIdx = Math.min(cmdItemsRendered.length - 1, cmdActiveIdx + 1);
  } else if (e.key === 'ArrowUp') {
    e.preventDefault();
    cmdActiveIdx = Math.max(0, cmdActiveIdx - 1);
  } else if (e.key === 'Enter') {
    e.preventDefault();
    const chosen = cmdItemsRendered[cmdActiveIdx];
    if (cmdDialog.open) cmdDialog.close();
    if (chosen) chosen.action();
    else if (cmdInput.value.trim()) loadLiveStock(cmdInput.value.trim());
    return;
  } else {
    return;
  }
  cmdResults.querySelectorAll('.cmd-item').forEach((el, i) => el.classList.toggle('is-active', i === cmdActiveIdx));
});
cmdResults?.addEventListener('click', (e) => {
  const btn = e.target.closest('[data-cmd-idx]');
  if (!btn) return;
  const chosen = cmdItemsRendered[Number(btn.dataset.cmdIdx)];
  if (cmdDialog.open) cmdDialog.close();
  if (chosen) chosen.action();
});

initMarketTicker();
