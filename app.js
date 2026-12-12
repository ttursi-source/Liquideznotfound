let iolState = {
  connected: false,
  loading: true,
  error: null,
  readOnly: true,
  user: "Mercado Simulado IOL",
  ccl: null, // lo completa la API del mercado simulado; mientras tanto se usa liveCclRate
  assets: [],
  balances: { disponible_ars: 0, disponible_usd: 0, cuentas: [] },
  aumHistory: [],
  twr1y: null,
  operations: [],
};

let assets = [];

const categoryColors = {
  "Renta fija": "#2855d9",
  "CEDEARs": "#6d83d8",
  "Acciones": "#76a6b0",
  "Fondos": "#b2c2d4",
  "Liquidez": "#d5a94a",
  "Cripto": "#e08e26",
  "Opciones": "#8d6bc9",
};

const periods = {
  "1M": { title: "último mes", labels: ["inicio", "08 nov", "15 nov", "22 nov", "fin"], shape: [0, .07, .03, .17, .12, .29, .24, .38, .36, .51, .47, .62, .59, .77, .73, .88, .83, 1] },
  "3M": { title: "últimos 3 meses", labels: ["sep", "oct", "nov"], shape: [0, .04, .09, .06, .17, .15, .29, .25, .35, .43, .39, .53, .58, .54, .69, .65, .82, 1] },
  "6M": { title: "últimos 6 meses", labels: ["jun", "ago", "oct", "nov"], shape: [0, .08, .03, .19, .23, .18, .34, .31, .42, .39, .55, .52, .67, .64, .75, .72, .87, 1] },
  "1A": { title: "último año", labels: ["dic 25", "mar 26", "jun 26", "sep 26", "fin"], shape: [0, .08, .04, .14, .12, .27, .23, .37, .33, .45, .49, .46, .61, .57, .7, .68, .84, 1] },
};

const state = {
  period: "1A",
  category: "Todas",
  selectedId: null,
  displayCurrency: localStorage.getItem("estacion_display_currency") === "USD" ? "USD" : "ARS",
  activeView: "resumen",
  showAllSections: false,
};
let liveCclRate = 1650;
let liveMepRate = 1640;
const currency = new Intl.NumberFormat("es-AR", { maximumFractionDigits: 0 });
const usdDecimal = new Intl.NumberFormat("es-AR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const percent = new Intl.NumberFormat("es-AR", { style: "percent", maximumFractionDigits: 1, signDisplay: "always" });
const ratioPercent = new Intl.NumberFormat("es-AR", { style: "percent", maximumFractionDigits: 1 });
const compactMillions = new Intl.NumberFormat("es-AR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const classes = ["Todas", "Renta fija", "CEDEARs", "Acciones", "Fondos", "Cripto", "Liquidez"];

const elements = {
  totalLabel: document.querySelector("#total-label"),
  totalValue: document.querySelector("#total-value"),
  totalChange: document.querySelector("#total-change"),
  totalCaption: document.querySelector("#total-caption"),
  dailyChange: document.querySelector("#daily-change"),
  visibleCount: document.querySelector("#visible-count"),
  visibleValue: document.querySelector("#visible-value"),
  performanceTitle: document.querySelector("#performance-title"),
  performanceSubtitle: document.querySelector("#performance-subtitle"),
  chartReturn: document.querySelector("#chart-return"),
  chartFootnote: document.querySelector("#chart-footnote"),
  chartArea: document.querySelector("#chart-area"),
  chartLine: document.querySelector("#chart-line"),
  chartEndpoint: document.querySelector("#chart-endpoint"),
  chartYLabels: document.querySelector("#chart-y-labels"),
  chartXLabels: document.querySelector("#chart-x-labels"),
  chartDescription: document.querySelector("#chart-svg-desc"),
  allocationSegments: document.querySelector("#allocation-segments"),
  allocationDescription: document.querySelector("#allocation-chart-desc"),
  allocationCount: document.querySelector("#allocation-count"),
  allocationLegend: document.querySelector("#allocation-legend"),
  positionsBody: document.querySelector("#positions-body"),
  positionsSummary: document.querySelector("#positions-summary"),
  classFilters: document.querySelector("#class-filters"),
  tableStatus: document.querySelector("#table-status"),
  emptyState: document.querySelector("#empty-state"),
  largestPosition: document.querySelector("#largest-position"),
  largestPositionLabel: document.querySelector("#largest-position-label"),
  clearSelection: document.querySelector("#clear-selection"),
};

function getEffectiveCcl() {
  const c = Number(iolState.ccl || liveCclRate || 1650);
  return Number.isFinite(c) && c > 10 ? c : 1650;
}

function toDisplayAmount(arsValue) {
  const v = Number(arsValue) || 0;
  return state.displayCurrency === "USD" ? v / getEffectiveCcl() : v;
}

function formatCurrency(arsValue, { alreadyConverted = false } = {}) {
  const val = alreadyConverted ? (Number(arsValue) || 0) : toDisplayAmount(arsValue);
  if (state.displayCurrency === "USD") {
    const abs = Math.abs(val);
    return abs < 1000 && abs > 0
      ? `US$ ${usdDecimal.format(val)}`
      : `US$ ${currency.format(Math.round(val))}`;
  }
  return `$ ${currency.format(Math.round(val))}`;
}

function syncCurrencyUi() {
  const isUsd = state.displayCurrency === "USD";
  const ccl = getEffectiveCcl();
  document.querySelectorAll(".currency-btn").forEach((btn) => {
    const active = btn.dataset.currency === state.displayCurrency;
    btn.classList.toggle("is-active", active);
    btn.setAttribute("aria-pressed", String(active));
  });
  const rateNote = document.querySelector("#currency-rate-note");
  if (rateNote) {
    rateNote.textContent = `CCL ref. $ ${currency.format(Math.round(ccl))}${liveMepRate ? ` · MEP $ ${currency.format(Math.round(liveMepRate))}` : ""}`;
  }
  const chartLeg = document.querySelector("#chart-currency-legend");
  if (chartLeg) chartLeg.textContent = isUsd ? "Valor de cartera (USD · CCL)" : "Valor de cartera (ARS)";
  const posTh = document.querySelector("#positions-value-th");
  if (posTh) posTh.textContent = isUsd ? "Valor actual (USD)" : "Valor actual (ARS)";
  const footCur = document.querySelector("#table-currency-foot");
  if (footCur) footCur.textContent = isUsd ? `Valores convertidos a USD (CCL $ ${currency.format(Math.round(ccl))})` : "Valores expresados en ARS";
  const mcLabel = document.querySelector("#mc-capital-label");
  if (mcLabel) mcLabel.textContent = isUsd ? "Capital inicial (ARS base · salida en USD)" : "Capital inicial (ARS)";
}

function formatChange(value) {
  return percent.format(value);
}

function selectedAssets() {
  if (state.selectedId) {
    const selected = assets.find((asset) => asset.id === state.selectedId);
    if (selected) return [selected];
  }
  return state.category === "Todas" ? assets : assets.filter((asset) => asset.category === state.category);
}

function visibleAssets() {
  return state.category === "Todas" ? assets : assets.filter((asset) => asset.category === state.category);
}

function sumValue(list) {
  return list.reduce((sum, asset) => sum + asset.value, 0);
}

function weightedReturn(list, period) {
  const total = sumValue(list);
  if (!total) return 0;
  return list.reduce((sum, asset) => sum + asset.value * asset.returns[period], 0) / total;
}

function weightedDaily(list) {
  const total = sumValue(list);
  if (!total) return 0;
  return list.reduce((sum, asset) => sum + asset.value * asset.daily, 0) / total;
}

function renderFilters() {
  const visibleClasses = classes.filter((category) => category === "Todas" || assets.some((a) => a.category === category));
  elements.classFilters.innerHTML = visibleClasses.map((category) => `
    <button class="filter-button${state.category === category ? " is-active" : ""}" type="button" data-category="${category}" aria-pressed="${state.category === category}">
      ${category === "Todas" ? "Todos" : category}
    </button>
  `).join("");
}

function renderSummary() {
  const chosen = selectedAssets();
  const total = sumValue(chosen);
  const yearlyReturn = weightedReturn(chosen, state.period);
  const dailyValue = chosen.reduce((sum, asset) => sum + asset.value * asset.daily, 0);
  const isSelection = state.selectedId !== null;
  const label = isSelection
    ? "Posición seleccionada"
    : state.category === "Todas" ? "Valor de la cartera" : `Valor · ${state.category}`;
  const modeTag = iolState.connected
    ? "Mercado Simulado IOL"
    : iolState.loading ? "Cargando mercado simulado" : "Mercado Simulado IOL";
  const caption = isSelection
    ? `${modeTag} · posición seleccionada`
    : state.category === "Todas" ? `${modeTag} · cartera completa` : `${modeTag} · filtro aplicado`;

  elements.totalLabel.textContent = label;
  elements.totalValue.textContent = !iolState.connected && !assets.length ? "—" : formatCurrency(total);
  elements.totalChange.textContent = !iolState.connected && !assets.length ? "—" : formatChange(yearlyReturn);
  elements.totalChange.className = yearlyReturn < 0 ? "negative-change" : "positive-change";
  elements.totalCaption.textContent = caption;
  elements.dailyChange.textContent = !iolState.connected && !assets.length
    ? "—"
    : `${dailyValue < 0 ? "−" : "+"}${formatCurrency(Math.abs(dailyValue))}`;
  elements.dailyChange.className = dailyValue < 0 ? "negative-text" : "positive-text";
  elements.visibleCount.innerHTML = `${visibleAssets().length} <span class="stat-unit">${visibleAssets().length === 1 ? "activo" : "activos"}</span>`;
  elements.visibleValue.textContent = !iolState.connected && !assets.length
    ? "Esperando datos del mercado simulado"
    : `${formatCurrency(sumValue(visibleAssets()))} en vista`;
}

function formatCompactAxis(arsValue) {
  const value = toDisplayAmount(arsValue);
  const prefix = state.displayCurrency === "USD" ? "US$ " : "$ ";
  const abs = Math.abs(value);
  if (abs >= 1_000_000) return `${prefix}${compactMillions.format(value / 1_000_000)}M`;
  if (abs >= 1_000) return `${prefix}${compactMillions.format(value / 1_000)}K`;
  return `${prefix}${Math.round(value)}`;
}

function getRealAumSlice(periodCode) {
  const hist = iolState.aumHistory || [];
  if (!iolState.connected || hist.length < 2) return null;
  const daysMap = { "1M": 31, "3M": 92, "6M": 183, "1A": 366 };
  const days = daysMap[periodCode] || 366;
  const lastDate = new Date(hist[hist.length - 1].date + "T00:00:00");
  const cutoff = new Date(lastDate.getTime() - days * 86400 * 1000);
  const sliced = hist.filter((pt) => new Date(pt.date + "T00:00:00") >= cutoff);
  return sliced.length >= 2 ? sliced : hist;
}

function renderChart() {
  const selected = selectedAssets();
  const total = sumValue(selected);
  const periodData = periods[state.period];
  const targetAsset = state.selectedId ? assets.find((asset) => asset.id === state.selectedId) : null;
  const isFullIolView = iolState.connected && !targetAsset && state.category === "Todas";
  const realSlice = isFullIolView ? getRealAumSlice(state.period) : null;

  let values = [];
  let xLabelsText = periodData.labels;
  let change = 0;
  let isRealSeries = false;

  if (realSlice && realSlice.length >= 2) {
    isRealSeries = true;
    values = realSlice.map((p) => p.valuation_ars);
    const firstVal = values[0] || 1;
    const lastVal = values[values.length - 1] || firstVal;
    change = firstVal > 0 ? (lastVal - firstVal) / firstVal : 0;
    const n = realSlice.length;
    const idxs = n <= 4
      ? realSlice.map((_, i) => i)
      : [0, Math.floor((n - 1) * 0.33), Math.floor((n - 1) * 0.66), n - 1];
    xLabelsText = idxs.map((i) => {
      const dt = realSlice[i].date.split("-");
      return dt.length === 3 ? `${dt[2]}/${dt[1]}` : realSlice[i].date;
    });
  } else {
    change = weightedReturn(selected, state.period);
    const safeTotal = total > 0 ? total : 0;
    const denom = 1 + change;
    const start = denom > 0.05 ? safeTotal / denom : safeTotal;
    values = periodData.shape.map((progress, index) => {
      const curvature = Math.sin((index / (periodData.shape.length - 1)) * Math.PI) * change * 0.035;
      return Math.max(0, start * (1 + progress * change + curvature));
    });
  }

  const low = Math.min(...values);
  const high = Math.max(...values);
  const span = high - low;
  const padding = Math.max(span * 0.22, high * 0.015, 100);
  const min = Math.max(0, low - padding);
  const max = high + padding;
  const range = Math.max(max - min, 1);
  const chart = { left: 54, right: 704, top: 24, bottom: 220 };
  const x = (index) => chart.left + (index / Math.max(values.length - 1, 1)) * (chart.right - chart.left);
  const y = (value) => chart.bottom - ((value - min) / range) * (chart.bottom - chart.top);
  const coords = values.map((value, index) => [x(index), y(value)]);
  const line = coords.map(([xPoint, yPoint], index) => `${index ? "L" : "M"}${xPoint.toFixed(1)} ${yPoint.toFixed(1)}`).join(" ");
  const area = `${line} L${chart.right} ${chart.bottom} L${chart.left} ${chart.bottom} Z`;
  const steps = 4;
  const yLabels = Array.from({ length: steps + 1 }, (_, index) => {
    const value = max - (index / steps) * (max - min);
    const yPoint = chart.top + (index / steps) * (chart.bottom - chart.top) + 4;
    return `<text x="0" y="${yPoint.toFixed(1)}">${formatCompactAxis(value)}</text>`;
  }).join("");
  const xLabels = xLabelsText.map((label, index) => {
    const xPoint = chart.left + (index / Math.max(xLabelsText.length - 1, 1)) * (chart.right - chart.left);
    return `<text x="${xPoint.toFixed(1)}" y="243">${label}</text>`;
  }).join("");
  const title = targetAsset
    ? `Rendimiento de ${targetAsset.name}`
    : state.category === "Todas"
      ? (isRealSeries ? "Evolución del mercado simulado IOL" : "Rendimiento de cartera")
      : `Rendimiento · ${state.category}`;
  const subject = targetAsset ? targetAsset.name : state.category === "Todas" ? "la cartera" : `la clase ${state.category}`;
  const periodLabel = periodData.title;

  elements.chartArea.setAttribute("d", area);
  elements.chartLine.setAttribute("d", line);
  elements.chartEndpoint.setAttribute("cx", String(coords[coords.length - 1][0]));
  elements.chartEndpoint.setAttribute("cy", String(coords[coords.length - 1][1]));
  elements.chartYLabels.innerHTML = yLabels;
  elements.chartXLabels.innerHTML = xLabels;
  elements.chartReturn.textContent = !iolState.connected && !assets.length ? "—" : formatChange(change);
  elements.chartReturn.className = change < 0 ? "chart-return negative-text" : "chart-return";
  elements.performanceTitle.textContent = title;
  elements.performanceSubtitle.textContent = isRealSeries
    ? `Patrimonio histórico del mercado simulado IOL (AUM en ARS) · ${periodLabel}`
    : `${iolState.connected ? "Estimación por tenencias del mercado simulado" : "Esperando datos del mercado simulado"} · ${periodLabel}`;
  elements.chartFootnote.textContent = isRealSeries
    ? `Datos de evolución patrimonial provistos por la API del mercado simulado IOL (${realSlice.length} ruedas).`
    : iolState.connected ? `Serie estimada sobre tenencias de ${subject}.` : "Conectando con la API del mercado simulado...";
  elements.chartDescription.textContent = `${title}: variación de ${formatChange(change)} durante ${periodLabel}; valor final ${formatCurrency(total)}.`;
}

function renderAllocation() {
  const grouped = classes.slice(1).map((category) => ({
    category,
    value: assets.filter((asset) => asset.category === category).reduce((sum, asset) => sum + asset.value, 0),
  })).filter((group) => group.value > 0);
  const total = grouped.reduce((sum, group) => sum + group.value, 0);
  const circumference = 2 * Math.PI * 46;
  if (!total || !assets.length) {
    elements.allocationSegments.innerHTML = "";
    elements.allocationCount.textContent = "0";
    elements.allocationLegend.innerHTML = "";
    elements.largestPosition.textContent = "—";
    elements.largestPositionLabel.textContent = "Sin posiciones";
    return;
  }
  let offset = 0;
  elements.allocationSegments.innerHTML = grouped.map((group) => {
    const length = (group.value / total) * circumference;
    const segment = `<circle class="donut-segment" cx="60" cy="60" r="46" stroke="${categoryColors[group.category] || "#2855d9"}" stroke-dasharray="${length.toFixed(2)} ${(circumference - length).toFixed(2)}" stroke-dashoffset="${(-offset).toFixed(2)}"/>`;
    offset += length;
    return segment;
  }).join("");
  elements.allocationCount.textContent = String(assets.length);
  elements.allocationDescription.textContent = grouped.map((group) => `${group.category}: ${ratioPercent.format(group.value / total)}`).join("; ");
  elements.allocationLegend.innerHTML = grouped.map((group) => `
    <button class="legend-button" type="button" data-category="${group.category}" aria-label="Filtrar por ${group.category}, ${ratioPercent.format(group.value / total)} de la cartera">
      <span class="legend-swatch" style="background:${categoryColors[group.category] || "#2855d9"}" aria-hidden="true"></span>
      <span class="legend-name">${group.category}</span>
      <span class="legend-value">${ratioPercent.format(group.value / total)}</span>
    </button>
  `).join("");

  const largest = assets.reduce((best, asset) => asset.value > best.value ? asset : best, assets[0]);
  elements.largestPosition.textContent = ratioPercent.format(largest.value / sumValue(assets));
  elements.largestPositionLabel.textContent = `${largest.name} · del total`;
}

function renderPositions() {
  const list = visibleAssets();
  const allValue = sumValue(assets) || 1;
  elements.positionsSummary.textContent = !iolState.connected && !assets.length
    ? (iolState.loading ? "Cargando posiciones del mercado simulado..." : "Sin posiciones cargadas")
    : `${list.length} ${list.length === 1 ? "activo" : "activos"} · ${formatCurrency(sumValue(list))}`;
  elements.tableStatus.textContent = `Mostrando ${list.length} ${list.length === 1 ? "activo" : "activos"} · ${iolState.connected ? "Mercado Simulado IOL" : "sin conexión"}`;
  elements.emptyState.hidden = list.length > 0;
  if (!list.length && elements.emptyState) {
    const emptyTitle = elements.emptyState.querySelector("strong");
    const emptySub = elements.emptyState.querySelector("span");
    if (emptyTitle && emptySub) {
      if (iolState.loading) {
        emptyTitle.textContent = "Cargando cartera del mercado simulado...";
        emptySub.textContent = "Consultando tenencias y saldos en vivo.";
      } else if (!iolState.connected) {
        emptyTitle.textContent = "No se pudo cargar la cartera del mercado simulado";
        emptySub.textContent = iolState.error || "Reintentá en unos segundos.";
      } else if (!assets.length) {
        emptyTitle.textContent = "La cuenta del mercado simulado no tiene posiciones abiertas";
        emptySub.textContent = "Cuando se carguen operaciones, aparecerán automáticamente acá.";
      } else {
        emptyTitle.textContent = "No hay posiciones para mostrar";
        emptySub.textContent = "Probá otra clase de activo.";
      }
    }
  }
  elements.positionsBody.innerHTML = list.map((asset) => {
    const yearlyReturn = asset.returns["1A"];
    return `
      <tr>
        <td>
          <button class="asset-select" type="button" data-asset="${asset.id}" aria-pressed="${state.selectedId === asset.id}">
            <span class="asset-symbol" aria-hidden="true">${asset.symbol}</span>
            <span>${asset.name}</span>
          </button>
        </td>
        <td class="class-chip">${asset.description}</td>
        <td class="numeric-cell">${currency.format(asset.units)}</td>
        <td class="numeric-cell">${formatCurrency(asset.value)}</td>
        <td class="numeric-cell"><span class="return-pill ${yearlyReturn < 0 ? "negative" : "positive"}">${formatChange(yearlyReturn)}</span></td>
      </tr>
    `;
  }).join("");
  const selectedStillVisible = state.selectedId && list.some((asset) => asset.id === state.selectedId);
  if (state.selectedId && !selectedStillVisible) state.selectedId = null;
  elements.clearSelection.hidden = !state.selectedId;
  if (!state.selectedId) {
    elements.tableStatus.textContent = `Mostrando ${list.length} ${list.length === 1 ? "activo" : "activos"} · ${ratioPercent.format(sumValue(list) / allValue)} del total`;
  } else {
    const selected = assets.find((asset) => asset.id === state.selectedId);
    elements.tableStatus.textContent = `${selected.name} seleccionada · pulsa de nuevo para quitar la selección`;
  }
}

function render() {
  syncCurrencyUi();
  renderFilters();
  renderPositions();
  renderSummary();
  renderChart();
  renderAllocation();
}

function setCategory(category) {
  state.category = category;
  if (state.selectedId && !visibleAssets().some((asset) => asset.id === state.selectedId)) state.selectedId = null;
  render();
}

function exportCsv() {
  const curCode = state.displayCurrency;
  const rows = [["Activo", "Clase", "Unidades", `Valor (${curCode})`, "Rendimiento 1A"]];
  for (const asset of visibleAssets()) {
    const val = curCode === "USD" ? (asset.value / getEffectiveCcl()).toFixed(2) : Math.round(asset.value);
    rows.push([asset.name, asset.description, asset.units, val, `${(asset.returns["1A"] * 100).toFixed(1)}%`]);
  }
  const csv = `\uFEFF${rows.map((row) => row.map((field) => `"${String(field).replaceAll('"', '""')}"`).join(";")).join("\r\n")}`;
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `posiciones-${curCode.toLowerCase()}.csv`;
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

const tradeForm = document.querySelector("#trade-form");
const tradeMarket = document.querySelector("#trade-market");
const tradeSymbolInput = document.querySelector("#trade-symbol-input");
const tradeSymbolList = document.querySelector("#trade-symbol-list");
const tradeQuantity = document.querySelector("#trade-quantity");
const tradeOrderType = document.querySelector("#trade-order-type");
const tradeLimitPrice = document.querySelector("#trade-limit-price");
const tradePlazo = document.querySelector("#trade-plazo");
const tradePrice = document.querySelector("#trade-price");
const tradePriceLabel = document.querySelector("#trade-price-label");
const tradePreview = document.querySelector("#trade-preview");
const tradePreviewState = document.querySelector("#trade-preview-state");
const tradeModeBadge = document.querySelector("#trade-mode-badge");
const tradeSubmitBtn = document.querySelector("#trade-submit-btn");

let tradeMode = "sim"; // Strictly simulation-only (read-only simulated market view)
let tradeQuoteCache = null;
let tradePreviewHasRun = false;

function escHtml(text) {
  return String(text ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function assetUnitPrice(asset) {
  return asset.unit_price || (asset.units > 0 ? asset.value / asset.units : asset.value);
}

function populateTradeSymbolOptions() {
  if (!tradeSymbolList) return;
  tradeSymbolList.innerHTML = "";
  const seen = new Set();
  for (const asset of assets) {
    if (asset.category === "Cripto" || asset.category === "Liquidez" || seen.has(asset.name)) continue;
    seen.add(asset.name);
    const option = document.createElement("option");
    option.value = asset.name;
    option.label = `${asset.description} · ${asset.category}`;
    tradeSymbolList.append(option);
  }
}

function setTradeMode() {
  tradeMode = "sim";
  if (tradeModeBadge) {
    tradeModeBadge.classList.remove("is-live");
    tradeModeBadge.innerHTML = '<span aria-hidden="true">●</span> SOLO SIMULACIÓN';
  }
  if (tradeSubmitBtn) tradeSubmitBtn.textContent = "Previsualizar orden";
  tradePreviewHasRun = false;
  renderTradePlaceholder();
}

function updateTradePrice() {
  const sym = (tradeSymbolInput.value || "").trim().toUpperCase();
  const asset = assets.find((item) => item.name.toUpperCase() === sym || item.id.toUpperCase() === sym);
  if (tradeQuoteCache && tradeQuoteCache.simbolo === sym) {
    const currLabel = tradeQuoteCache.moneda === "USD" ? "US$" : "$";
    tradePrice.textContent = `${currLabel} ${tradeQuoteCache.ultimo_precio.toLocaleString("es-AR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
    tradePriceLabel.textContent = `Cotización en vivo (${tradeQuoteCache.mercado})`;
    return;
  }
  if (asset) {
    tradePrice.textContent = formatCurrency(assetUnitPrice(asset));
    tradePriceLabel.textContent = asset.source === "iol" ? "Último precio IOL" : "Precio de referencia";
    if (!tradeLimitPrice.value) tradeLimitPrice.value = Number(assetUnitPrice(asset)).toFixed(2);
  } else {
    tradePrice.textContent = "Pulsá Cotizar";
    tradePriceLabel.textContent = "Precio de referencia";
  }
}

async function fetchLiveTradeQuote() {
  const sym = (tradeSymbolInput.value || "").trim().toUpperCase();
  const market = tradeMarket.value || "bCBA";
  if (!sym || !window.location.protocol.startsWith("http")) return;
  tradePrice.textContent = "Consultando...";
  try {
    const res = await fetch(`/api/iol/quote?mercado=${encodeURIComponent(market)}&simbolo=${encodeURIComponent(sym)}`);
    if (!res.ok) {
      tradePrice.textContent = "Sin cotización";
      return;
    }
    const data = await res.json();
    if (data && data.quote && data.quote.ultimo_precio > 0) {
      tradeQuoteCache = data.quote;
      tradeLimitPrice.value = Number(data.quote.ultimo_precio).toFixed(2);
      updateTradePrice();
    }
  } catch {
    tradePrice.textContent = "Error al cotizar";
  }
}

function renderTradePlaceholder(message = "Completá el ticket y generá una vista previa.") {
  tradePreview.replaceChildren();
  tradePreviewState.textContent = "Sin enviar";
  const placeholder = document.createElement("span");
  placeholder.className = "preview-placeholder";
  placeholder.textContent = message;
  const safety = document.createElement("strong");
  safety.className = "preview-safety";
  safety.textContent = tradeMode === "real"
    ? "Al previsualizar se te pedirá confirmación explícita antes de enviar la orden a IOL."
    : "En modo Simulación nunca se envía ninguna orden.";
  tradePreview.append(placeholder, safety);
}

async function executeRealIolOrder(orderParams, btnEl) {
  btnEl.disabled = true;
  btnEl.textContent = "Enviando orden a IOL...";
  try {
    const res = await fetch("/api/iol/order", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...orderParams, confirmed: true }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      tradePreviewState.textContent = "Rechazada";
      const errP = document.createElement("p");
      errP.className = "iol-form-error";
      errP.textContent = data.error || "No se pudo enviar la orden a IOL.";
      tradePreview.append(errP);
      btnEl.disabled = false;
      btnEl.textContent = "Confirmar y enviar orden REAL a IOL";
      return;
    }
    tradePreviewState.textContent = data.confirmation_url ? "Falta aprobar en IOL" : "Enviada a IOL";
    const confirmLinkHtml = data.confirmation_url
      ? `<a class="primary-button" href="${escHtml(data.confirmation_url)}" target="_blank" rel="noopener noreferrer" style="display:inline-flex; justify-content:center; text-decoration:none; margin-block-start:8px;">Abrir enlace oficial de confirmación en IOL ↗</a>`
      : "";
    tradePreview.innerHTML = `
      <p class="preview-order-summary" style="color:var(--green);">
        ✓ Orden ${escHtml(orderParams.side.toUpperCase())} preparada en IOL (${escHtml(orderParams.simbolo)} · ${orderParams.cantidad} u.)
      </p>
      <div class="preview-total-line">
        <span>N° de operación</span>
        <strong>${escHtml(data.numero_operacion ?? (data.confirmation_url ? "Pendiente de aprobación" : "Confirmada"))}</strong>
      </div>
      ${confirmLinkHtml}
      <strong class="preview-safety" style="color:var(--green);">${data.confirmation_url ? "Aprobá la orden en el enlace oficial de IOL para ejecutarla." : "Podés ver el estado o cancelarla abajo en Órdenes recientes."}</strong>
    `;
    await Promise.all([refreshIolPortfolio(), loadIolOperations()]);
  } catch {
    btnEl.disabled = false;
    btnEl.textContent = "Confirmar y enviar orden REAL a IOL";
  }
}

function renderTradePreview(event) {
  event.preventDefault();
  const data = new FormData(tradeForm);
  const symbol = String(data.get("symbol") || "").trim().toUpperCase();
  const market = String(data.get("market") || "bCBA");
  const quantity = Number(data.get("quantity"));
  const orderType = String(data.get("orderType") || "precioLimite");
  const plazo = String(data.get("plazo") || "t0");
  const side = String(data.get("side") || "compra");
  let unitPrice = Number(data.get("limitPrice"));

  if (!symbol || !Number.isFinite(quantity) || quantity <= 0) return;

  const matchedAsset = assets.find((item) => item.name.toUpperCase() === symbol);
  if (!Number.isFinite(unitPrice) || unitPrice <= 0) {
    if (tradeQuoteCache && tradeQuoteCache.simbolo === symbol) unitPrice = tradeQuoteCache.ultimo_precio;
    else if (matchedAsset) unitPrice = assetUnitPrice(matchedAsset);
    else unitPrice = 0;
  }

  if (orderType === "precioLimite" && unitPrice <= 0) {
    renderTradePlaceholder("Indicá un precio límite o pulsá Cotizar primero.");
    return;
  }

  const total = unitPrice * quantity;
  const isUsd = market !== "bCBA" || (tradeQuoteCache && tradeQuoteCache.simbolo === symbol && tradeQuoteCache.moneda === "USD");
  const fmtTotal = isUsd
    ? `US$ ${total.toLocaleString("es-AR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
    : formatCurrency(total);
  const fmtUnit = isUsd
    ? `US$ ${unitPrice.toLocaleString("es-AR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
    : `$ ${unitPrice.toLocaleString("es-AR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

  tradePreview.replaceChildren();
  tradePreviewState.textContent = tradeMode === "real" ? "Pendiente de confirmación" : "Simulada";

  const summary = document.createElement("p");
  summary.className = "preview-order-summary";
  summary.textContent = `${side === "venta" ? "Venta" : "Compra"} ${tradeMode === "real" ? "REAL IOL" : "simulada"} · ${quantity} ${quantity === 1 ? "unidad" : "unidades"} de ${symbol} (${market} · ${plazo.toUpperCase()})`;

  const totalLine = document.createElement("div");
  totalLine.className = "preview-total-line";
  totalLine.innerHTML = `<span>${orderType === "aMercado" ? "Importe estimado (a mercado)" : `Importe estimado (${escHtml(fmtUnit)} c/u)`}</span><strong>${escHtml(unitPrice > 0 ? fmtTotal : "A precio de mercado")}</strong>`;

  tradePreview.append(summary, totalLine);

  if (tradeMode === "real" && iolState.connected) {
    const confirmBox = document.createElement("div");
    confirmBox.className = "confirm-real-box";
    confirmBox.innerHTML = `
      <label class="confirm-real-check">
        <input type="checkbox" id="confirm-real-checkbox">
        <span>Confirmo que deseo enviar esta <strong>orden real</strong> a mi cuenta de InvertirOnline (${escHtml(iolState.user || "IOL")}).</span>
      </label>
      <button type="button" class="danger-confirm-btn" id="btn-confirm-send-iol" disabled>
        Confirmar y enviar orden REAL a IOL
      </button>
    `;
    tradePreview.append(confirmBox);
    const chk = confirmBox.querySelector("#confirm-real-checkbox");
    const sendBtn = confirmBox.querySelector("#btn-confirm-send-iol");
    chk.addEventListener("change", () => { sendBtn.disabled = !chk.checked; });
    sendBtn.addEventListener("click", () => {
      executeRealIolOrder({
        side,
        mercado: market,
        simbolo: symbol,
        cantidad: quantity,
        precio: orderType === "precioLimite" ? unitPrice : 0,
        plazo,
        tipo_orden: orderType,
      }, sendBtn);
    });
  } else {
    const note = document.createElement("strong");
    note.className = "preview-safety";
    note.textContent = iolState.readOnly
      ? "Vista previa · no se envió ninguna orden. En la cuenta simulada opera el bot del equipo."
      : "Simulación local · no se envió ninguna orden. Cambiá a 'Orden Real IOL' para operar en tu cuenta.";
    tradePreview.append(note);
  }
  tradePreviewHasRun = true;
}

tradeForm.addEventListener("submit", renderTradePreview);
tradeForm.addEventListener("input", () => {
  updateTradePrice();
  if (tradePreviewHasRun) {
    tradePreviewHasRun = false;
    renderTradePlaceholder("El ticket cambió. Generá una nueva vista previa.");
  }
});
tradeOrderType.addEventListener("change", () => {
  const isMarket = tradeOrderType.value === "aMercado";
  tradeLimitPrice.disabled = isMarket;
  if (isMarket) tradeLimitPrice.value = "";
});
tradeForm.addEventListener("reset", () => {
  window.setTimeout(() => {
    tradePreviewHasRun = false;
    tradeQuoteCache = null;
    tradeLimitPrice.disabled = false;
    updateTradePrice();
    renderTradePlaceholder();
  });
});
document.querySelector("#btn-fetch-trade-quote").addEventListener("click", fetchLiveTradeQuote);
populateTradeSymbolOptions();
updateTradePrice();

const monteCarloForm = document.querySelector("#montecarlo-form");
const mcCapital = document.querySelector("#mc-capital");
const mcReturn = document.querySelector("#mc-return");
const mcVolatility = document.querySelector("#mc-volatility");
const mcHorizon = document.querySelector("#mc-horizon");
const mcRuns = document.querySelector("#mc-runs");

function syncRangeOutput(input, output, formatValue, ariaValue) {
  output.value = formatValue(input.value);
  input.setAttribute("aria-valuetext", ariaValue(input.value));
}

function syncMonteCarloControls() {
  syncRangeOutput(mcReturn, document.querySelector("#mc-return-output"), (value) => `${value}%`, (value) => `${value} por ciento anual hipotético`);
  syncRangeOutput(mcVolatility, document.querySelector("#mc-volatility-output"), (value) => `${value}%`, (value) => `${value} por ciento anual hipotético`);
  syncRangeOutput(
    mcRuns,
    document.querySelector("#mc-runs-output"),
    (value) => value,
    (value) => `${value} escenarios ${mcMode === "live" ? "para la cartera IOL" : "sintéticos"}`,
  );
}

let mcMode = "synthetic";
const mcSyntheticButton = document.querySelector("#mc-mode-synthetic");
const mcLiveButton = document.querySelector("#mc-mode-live");
const mcLiveStatus = document.querySelector("#mc-live-status");
const mcLiveDetails = document.querySelector("#mc-live-details");
const mcRunButton = document.querySelector("#mc-run-button");

function seededRandom(seed) {
  let value = seed >>> 0;
  return () => {
    value += 0x6D2B79F5;
    let result = value;
    result = Math.imul(result ^ (result >>> 15), result | 1);
    result ^= result + Math.imul(result ^ (result >>> 7), result | 61);
    return ((result ^ (result >>> 14)) >>> 0) / 4294967296;
  };
}

function normalRandom(random) {
  const first = Math.max(random(), Number.EPSILON);
  return Math.sqrt(-2 * Math.log(first)) * Math.cos(2 * Math.PI * random());
}

function renderMonteCarlo(event) {
  if (event) event.preventDefault();
  if (!monteCarloForm.checkValidity()) return;

  const capital = Number(mcCapital.value);
  const annualReturn = Number(mcReturn.value) / 100;
  const annualVolatility = Number(mcVolatility.value) / 100;
  const horizon = Number(mcHorizon.value);
  const runs = Number(mcRuns.value);
  const seedText = `${capital}:${annualReturn}:${annualVolatility}:${horizon}:${runs}`;
  const seed = Array.from(seedText).reduce((hash, character) => Math.imul(hash ^ character.charCodeAt(0), 16777619), 2166136261);
  const random = seededRandom(seed);
  const outcomes = Array.from({ length: horizon + 1 }, () => []);
  const monthlyDrift = (annualReturn - (annualVolatility ** 2) / 2) / 12;
  const monthlyScale = annualVolatility / Math.sqrt(12);

  for (let run = 0; run < runs; run += 1) {
    let value = capital;
    outcomes[0].push(value);
    for (let month = 1; month <= horizon; month += 1) {
      value *= Math.exp(monthlyDrift + monthlyScale * normalRandom(random));
      outcomes[month].push(value);
    }
  }

  const percentileSeries = [0.1, 0.5, 0.9].map((percentile) => outcomes.map((monthValues) => {
    monthValues.sort((a, b) => a - b);
    return monthValues[Math.floor((monthValues.length - 1) * percentile)];
  }));
  const [lowerSeries, medianSeries, upperSeries] = percentileSeries;
  const allValues = [...lowerSeries, ...upperSeries, capital];
  const low = Math.min(...allValues);
  const high = Math.max(...allValues);
  const padding = Math.max((high - low) * 0.12, capital * 0.015);
  const min = low - padding;
  const max = high + padding;
  const chart = { left: 54, right: 704, top: 24, bottom: 220 };
  const x = (index) => chart.left + (index / horizon) * (chart.right - chart.left);
  const y = (value) => chart.bottom - ((value - min) / (max - min)) * (chart.bottom - chart.top);
  const points = (series) => series.map((value, index) => [x(index), y(value)]);
  const path = (coordinates) => coordinates.map(([xPoint, yPoint], index) => `${index ? "L" : "M"}${xPoint.toFixed(1)} ${yPoint.toFixed(1)}`).join(" ");
  const upperPoints = points(upperSeries);
  const lowerPoints = points(lowerSeries).reverse();
  const band = `${path(upperPoints)} ${lowerPoints.map(([xPoint, yPoint]) => `L${xPoint.toFixed(1)} ${yPoint.toFixed(1)}`).join(" ")} Z`;
  const median = path(points(medianSeries));
  const yLabels = Array.from({ length: 5 }, (_, index) => {
    const value = max - (index / 4) * (max - min);
    const yPoint = chart.top + (index / 4) * (chart.bottom - chart.top) + 4;
    return `<text x="0" y="${yPoint.toFixed(1)}">${formatCompactAxis(value)}</text>`;
  }).join("");
  const xLabels = Array.from({ length: 5 }, (_, index) => {
    const month = Math.round((index / 4) * horizon);
    const xPoint = chart.left + (index / 4) * (chart.right - chart.left);
    return `<text x="${xPoint.toFixed(1)}" y="243">${month === 0 ? "inicio" : `${month} m`}</text>`;
  }).join("");
  const formatHorizon = horizon < 12 ? `${horizon} meses` : `${horizon / 12} ${horizon === 12 ? "año" : "años"}`;

  document.querySelector("#mc-band").setAttribute("d", band);
  document.querySelector("#mc-median").setAttribute("d", median);
  document.querySelector("#mc-y-labels").innerHTML = yLabels;
  document.querySelector("#mc-x-labels").innerHTML = xLabels;
  document.querySelector("#mc-result-caption").textContent = `${runs.toLocaleString("es-AR")} escenarios · horizonte ${formatHorizon}`;
  document.querySelector("#mc-chart-description").textContent = `Rango entre los percentiles 10 y 90 y mediana de ${runs.toLocaleString("es-AR")} escenarios sintéticos en ${formatHorizon}.`;
  document.querySelector("#mc-percentiles").innerHTML = `
    <div class="percentile-result"><span>Percentil 10</span><strong>${formatCurrency(lowerSeries[horizon])}</strong></div>
    <div class="percentile-result"><span>Mediana</span><strong>${formatCurrency(medianSeries[horizon])}</strong></div>
    <div class="percentile-result"><span>Percentil 90</span><strong>${formatCurrency(upperSeries[horizon])}</strong></div>
  `;
  document.querySelector("#mc-result-caption").textContent = `${runs.toLocaleString("es-AR")} escenarios sintéticos · horizonte ${formatHorizon}`;
  document.querySelector("#mc-chart-description").textContent = `Rango entre los percentiles 10 y 90 y mediana de ${runs.toLocaleString("es-AR")} escenarios sintéticos en ${formatHorizon}.`;
}

function clearMonteCarloResults() {
  document.querySelector("#mc-band").setAttribute("d", "");
  document.querySelector("#mc-median").setAttribute("d", "");
  document.querySelector("#mc-y-labels").textContent = "";
  document.querySelector("#mc-x-labels").textContent = "";
  document.querySelector("#mc-percentiles").textContent = "";
  mcLiveDetails.hidden = true;
}

function setMonteCarloMode(mode) {
  mcMode = mode;
  const live = mode === "live";
  mcSyntheticButton.setAttribute("aria-pressed", String(!live));
  mcLiveButton.setAttribute("aria-pressed", String(live));
  mcSyntheticButton.classList.toggle("is-active", !live);
  mcLiveButton.classList.toggle("is-active", live);
  ["mc-capital-field", "mc-return-field", "mc-volatility-field"].forEach((id) => {
    document.getElementById(id).hidden = live;
  });
  document.querySelector("#mc-live-note").hidden = !live;
  mcRunButton.textContent = live ? "Simular con cartera IOL" : "Ejecutar simulación";
  mcLiveStatus.textContent = "";
  document.querySelector("#mc-result-caption").textContent = live
    ? "Esperando una simulación con el snapshot actual de IOL."
    : "Rango central de resultados hipotéticos";
  if (live) {
    clearMonteCarloResults();
    const disclaimer = document.querySelector("#mc-disclaimer");
    if (disclaimer) disclaimer.textContent = "La simulación remuestrea historia observada de IOL. No es pronóstico ni recomendación; movimientos de dinero y variaciones cambiarias pueden alterar los resultados.";
    if (!iolState.connected) {
      mcLiveStatus.textContent = "Esperando la conexión con la API del mercado simulado para consultar posiciones e historial.";
    }
  } else {
    const disclaimer = document.querySelector("#mc-disclaimer");
    if (disclaimer) disclaimer.textContent = "Cálculo local con retornos aleatorios y supuestos elegidos por ti. No es pronóstico, garantía ni recomendación financiera.";
    mcLiveDetails.hidden = true;
    renderMonteCarlo();
  }
  syncMonteCarloControls();
}

function renderLiveMonteCarlo(data) {
  const series = data.series || [];
  if (series.length < 2) throw new Error("IOL no devolvió suficientes puntos para dibujar la simulación.");
  const horizon = series.length - 1;
  const start = Number(data.starting_value);
  const chart = { left: 54, right: 704, top: 24, bottom: 220 };
  const values = series.flatMap((point) => [Number(point.p10), Number(point.p90)]);
  const low = Math.min(start, ...values);
  const high = Math.max(start, ...values);
  const padding = Math.max((high - low) * 0.12, start * 0.015);
  const min = low - padding;
  const max = high + padding;
  const x = (index) => chart.left + (index / horizon) * (chart.right - chart.left);
  const y = (value) => chart.bottom - ((value - min) / (max - min)) * (chart.bottom - chart.top);
  const path = (points) => points.map(([xPoint, yPoint], index) => `${index ? "L" : "M"}${xPoint.toFixed(1)} ${yPoint.toFixed(1)}`).join(" ");
  const upperPoints = series.map((point, index) => [x(index), y(Number(point.p90))]);
  const lowerPoints = series.map((point, index) => [x(index), y(Number(point.p10))]).reverse();
  const band = `${path(upperPoints)} ${lowerPoints.map(([xPoint, yPoint]) => `L${xPoint.toFixed(1)} ${yPoint.toFixed(1)}`).join(" ")} Z`;
  const median = path(series.map((point, index) => [x(index), y(Number(point.p50))]));
  const yLabels = Array.from({ length: 5 }, (_, index) => {
    const value = max - (index / 4) * (max - min);
    const yPoint = chart.top + (index / 4) * (chart.bottom - chart.top) + 4;
    return `<text x="0" y="${yPoint.toFixed(1)}">${formatCompactAxis(value)}</text>`;
  }).join("");
  const xLabels = Array.from({ length: 5 }, (_, index) => {
    const month = Math.round((index / 4) * horizon);
    const xPoint = chart.left + (index / 4) * (chart.right - chart.left);
    return `<text x="${xPoint.toFixed(1)}" y="243">${month === 0 ? "inicio" : `${month} m`}</text>`;
  }).join("");
  const finalPoint = series[series.length - 1];
  const formatHorizon = horizon < 12 ? `${horizon} meses` : `${horizon / 12} ${horizon === 12 ? "año" : "años"}`;

  document.querySelector("#mc-band").setAttribute("d", band);
  document.querySelector("#mc-median").setAttribute("d", median);
  document.querySelector("#mc-y-labels").innerHTML = yLabels;
  document.querySelector("#mc-x-labels").innerHTML = xLabels;
  document.querySelector("#mc-result-caption").textContent = `${Number(data.scenarios).toLocaleString("es-AR")} escenarios históricos · horizonte ${formatHorizon}`;
  document.querySelector("#mc-chart-description").textContent = `Distribución de ${Number(data.scenarios).toLocaleString("es-AR")} escenarios remuestreados de retornos históricos de la cartera IOL en ${formatHorizon}; no es un pronóstico.`;
  document.querySelector("#mc-percentiles").innerHTML = `
    <div class="percentile-result"><span>Percentil 10</span><strong>${formatCurrency(finalPoint.p10)}</strong></div>
    <div class="percentile-result"><span>Mediana</span><strong>${formatCurrency(finalPoint.p50)}</strong></div>
    <div class="percentile-result"><span>Percentil 90</span><strong>${formatCurrency(finalPoint.p90)}</strong></div>
  `;
  const snapshot = new Intl.DateTimeFormat("es-AR", { dateStyle: "medium", timeStyle: "short" }).format(new Date(data.snapshot_at));
  document.querySelector("#mc-live-meta").textContent = `Snapshot: ${snapshot} · Datos: ${data.data_from} a ${data.data_to} · ${data.observations} retornos diarios · Inicio: ${formatCurrency(start)} ARS`;
  document.querySelector("#mc-live-assumptions").replaceChildren(
    ...data.assumptions.map((assumption) => {
      const item = document.createElement("li");
      item.textContent = assumption;
      return item;
    }),
  );
  mcLiveDetails.hidden = false;
  mcLiveStatus.textContent = `Simulación completada con ${data.method === "aum_history" ? "historial agregado de IOL" : "historial conjunto de precios IOL"}.`;
}

async function runLiveMonteCarlo() {
  if (!iolState.connected) {
    mcLiveStatus.textContent = "Conectá tu cuenta IOL antes de simular la cartera actual.";
    return;
  }
  mcLiveStatus.textContent = "Consultando un snapshot y el historial de tu cuenta IOL…";
  mcRunButton.disabled = true;
  clearMonteCarloResults();
  try {
    const response = await fetch("/api/portfolio/monte-carlo/current", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        horizon_months: Number(mcHorizon.value),
        scenarios: Number(mcRuns.value),
      }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "No se pudo leer el historial de IOL.");
    renderLiveMonteCarlo(data);
  } catch (error) {
    mcLiveStatus.textContent = error instanceof Error
      ? error.message
      : "No se pudo completar la simulación de IOL. Reintentá más tarde.";
  } finally {
    mcRunButton.disabled = false;
  }
}

monteCarloForm.addEventListener("input", syncMonteCarloControls);
monteCarloForm.addEventListener("change", syncMonteCarloControls);
monteCarloForm.addEventListener("submit", (event) => {
  if (mcMode === "live") {
    event.preventDefault();
    runLiveMonteCarlo();
    return;
  }
  renderMonteCarlo(event);
});
mcSyntheticButton.addEventListener("click", () => setMonteCarloMode("synthetic"));
mcLiveButton.addEventListener("click", () => setMonteCarloMode("live"));
syncMonteCarloControls();
renderMonteCarlo();

const grokChatForm = document.querySelector("#grok-chat-form");
const grokMessage = document.querySelector("#grok-message");
const grokConsent = document.querySelector("#grok-consent");
const grokSendButton = document.querySelector("#grok-send");
const grokChatLog = document.querySelector("#grok-chat-log");
const grokChatStatus = document.querySelector("#grok-chat-status");
const grokConfigStatus = document.querySelector("#grok-config-status");
let grokConfigured = false;

function appendGrokMessage(text, role, pending = false) {
  const item = document.createElement("li");
  item.className = `chat-message ${role === "user" ? "user-message" : "assistant-message"}`;
  const label = document.createElement("span");
  label.className = "message-label";
  label.textContent = role === "user" ? "Tú" : "Grok";
  const content = document.createElement("p");
  content.textContent = text;
  item.append(label, content);
  if (pending) item.dataset.pending = "true";
  grokChatLog.append(item);
  item.scrollIntoView({ block: "nearest", behavior: "smooth" });
  return content;
}

async function checkGrokConfiguration() {
  try {
    const response = await fetch("/api/grok/status");
    if (!response.ok) throw new Error("No se pudo verificar la configuración de Grok.");
    const status = await response.json();
    grokConfigured = Boolean(status.configured);
    grokConfigStatus.textContent = grokConfigured ? `xAI · ${status.model}` : "Grok no configurado";
    grokChatStatus.textContent = grokConfigured
      ? "Grok está disponible en el servidor. El texto se enviará solo después de tu consentimiento."
      : "El servidor no tiene XAI_API_KEY. No se enviará ningún mensaje; la clave debe configurarse en el entorno del servidor.";
    grokSendButton.disabled = !grokConfigured;
  } catch (error) {
    grokConfigured = false;
    grokConfigStatus.textContent = "Sin conexión al servidor";
    grokChatStatus.textContent = error instanceof Error ? error.message : "No se pudo verificar la configuración.";
    grokSendButton.disabled = true;
  }
}

grokChatForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const message = grokMessage.value.trim();
  if (!message) return;
  if (!grokConsent.checked) {
    grokChatStatus.textContent = "Confirmá que tu mensaje se compartirá con xAI antes de enviarlo.";
    grokConsent.focus();
    return;
  }
  if (!grokConfigured) {
    grokChatStatus.textContent = "Grok no está configurado en el servidor; tu mensaje no fue enviado.";
    return;
  }
  appendGrokMessage(message, "user");
  grokMessage.value = "";
  const pendingContent = appendGrokMessage("Esperando respuesta…", "assistant");
  pendingContent.parentElement.dataset.pending = "true";
  grokChatStatus.textContent = "Enviando solo el texto de este mensaje a xAI…";
  grokSendButton.disabled = true;
  try {
    const response = await fetch("/api/grok/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, consent: true }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "xAI no pudo responder.");
    pendingContent.textContent = data.answer;
    pendingContent.parentElement.dataset.pending = "false";
    grokChatStatus.textContent = `Respuesta recibida de ${data.model || "xAI"}.`;
  } catch (error) {
    pendingContent.textContent = error instanceof Error ? error.message : "No se pudo obtener una respuesta.";
    pendingContent.parentElement.dataset.pending = "false";
    grokChatStatus.textContent = "El envío no se completó. Revisá el estado del servidor antes de reintentar.";
  } finally {
    grokSendButton.disabled = !grokConfigured;
  }
});

let grokCompositionEndedAt = 0;
grokMessage.addEventListener("compositionend", () => {
  grokCompositionEndedAt = performance.now();
});
grokMessage.addEventListener("keydown", (event) => {
  if (event.key !== "Enter" || event.shiftKey) return;
  event.preventDefault();
  if (event.isComposing || event.keyCode === 229 || performance.now() - grokCompositionEndedAt < 50) return;
  grokChatForm.requestSubmit();
});
checkGrokConfiguration();

const assistantForm = document.querySelector("#assistant-form");
const assistantInput = document.querySelector("#assistant-input");
const chatLog = document.querySelector("#chat-log");

function assistantReply(message) {
  const question = message.toLowerCase();
  if (question.includes("cartera") || question.includes("resumen") || question.includes("portafolio")) {
    return `La cartera de ejemplo reúne ${assets.length} activos con un valor ilustrativo de ${formatCurrency(sumValue(assets))} ARS. Sus posiciones y retornos son sintéticos; no representan una cuenta real.`;
  }
  if (question.includes("volatilidad") || question.includes("riesgo")) {
    return "La volatilidad resume cuánto varían los retornos de un escenario. En este prototipo las métricas son ilustrativas y no estiman el riesgo de una inversión real.";
  }
  if (question.includes("fear") || question.includes("greed") || question.includes("miedo") || question.includes("codicia") || question.includes("sentimiento")) {
    return "El Fear & Greed de esta pantalla marca 54/100 como ejemplo neutral. Es un índice ficticio de demostración, no una lectura actual ni una señal de mercado.";
  }
  if (question.includes("monte carlo") || question.includes("simulacion") || question.includes("simulación")) {
    return "La simulación Monte Carlo explora resultados hipotéticos a partir de retorno y volatilidad supuestos. Cambia esos parámetros y ejecútala; sus percentiles no son pronósticos ni garantías.";
  }
  if (question.includes("real") || question.includes("actual") || question.includes("mercado")) {
    return "No hay datos actuales ni conexión a un mercado en esta demo. Las cifras se generan localmente para mostrar cómo funciona la interfaz.";
  }
  const matchedAsset = assets.find((asset) => question.includes(asset.name.toLowerCase()) || question.includes(asset.id));
  if (matchedAsset) {
    return `${matchedAsset.name} está incluido como ${matchedAsset.description.toLowerCase()} en el escenario local. Su valor ilustrativo es ${formatCurrency(matchedAsset.value)} ARS; no corresponde a una cotización real.`;
  }
  return "Puedo explicar la volatilidad, el Fear & Greed sintético, la simulación o los datos de cartera de ejemplo. Mis respuestas son locales y no ofrecen asesoramiento financiero.";
}

function formatAssistantMarkdown(text) {
  return escHtml(text)
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\n\n/g, "<br><br>")
    .replace(/\n/g, "<br>");
}

function getClaraAiHeaders() {
  const headers = { "Content-Type": "application/json" };
  let key = (localStorage.getItem("iol_ai_api_key") || "").trim();
  let prov = (localStorage.getItem("iol_ai_provider") || "").trim().toLowerCase();
  if (key.toLowerCase().startsWith("xai-") || prov === "grok" || prov === "xai") {
    localStorage.removeItem("iol_ai_api_key");
    localStorage.removeItem("iol_ai_provider");
    key = "";
    prov = "";
  }
  if (key) headers["X-AI-Api-Key"] = key;
  if (prov) headers["X-AI-Provider"] = prov;
  return headers;
}

function syncClaraAiKeyUi() {
  const stEl = document.querySelector("#clara-ai-status");
  const inp = document.querySelector("#clara-ai-key-input");
  let key = (localStorage.getItem("iol_ai_api_key") || "").trim();
  const prov = (localStorage.getItem("iol_ai_provider") || "").trim().toLowerCase();
  if (key.toLowerCase().startsWith("xai-") || prov === "grok" || prov === "xai") {
    localStorage.removeItem("iol_ai_api_key");
    localStorage.removeItem("iol_ai_provider");
    key = "";
  }
  if (inp && key) inp.value = key;
  if (stEl) stEl.textContent = key ? "NVIDIA NIM activo" : "Sin clave opcional";
}

document.querySelector("#clara-ai-key-form")?.addEventListener("submit", (e) => {
  e.preventDefault();
  const key = (document.querySelector("#clara-ai-key-input")?.value || "").trim();
  if (!key) return;
  if (key.toLowerCase().startsWith("xai-")) {
    localStorage.removeItem("iol_ai_api_key");
    localStorage.removeItem("iol_ai_provider");
    const input = document.querySelector("#clara-ai-key-input");
    if (input) input.value = "";
    const status = document.querySelector("#clara-ai-status");
    if (status) status.textContent = "xAI solo se configura en el servidor";
    return;
  }
  localStorage.setItem("iol_ai_api_key", key);
  localStorage.setItem("iol_ai_provider", "nvidia");
  syncClaraAiKeyUi();
  const det = document.querySelector("#clara-ai-key-details");
  if (det) det.open = false;
});
syncClaraAiKeyUi();

function appendChatMessage(message, type, customLabel = null) {
  const item = document.createElement("li");
  item.className = `chat-message ${type === "user" ? "user-message" : "assistant-message"}`;
  const label = document.createElement("span");
  label.className = "message-label";
  label.textContent = customLabel || (type === "user" ? "Tú" : "Asistente IA de cartera");
  const content = document.createElement("p");
  if (type === "user") content.textContent = message;
  else content.innerHTML = formatAssistantMarkdown(message);
  item.append(label, content);
  chatLog.append(item);
  item.scrollIntoView({ block: "nearest", behavior: "smooth" });
  return item;
}

assistantForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const message = assistantInput.value.trim();
  if (!message) return;
  appendChatMessage(message, "user");
  assistantInput.value = "";
  const pendingEl = appendChatMessage("Analizando la información disponible en esta página...", "assistant");

  const holdings = (assets || [])
    .filter((a) => Number(a.value) > 0)
    .map((a) => ({
      symbol: String(a.name || a.symbol || "").trim(),
      value: Number(a.value) || 0,
      asset_class: String(a.category || "Acciones"),
      currency: String(a.currency || (a.category === "CEDEARs" || a.category === "Cripto" ? "USD" : "ARS")),
    }));

  try {
    const res = await fetch("/api/portfolio/assistant", {
      method: "POST",
      headers: getClaraAiHeaders(),
      body: JSON.stringify({
        question: message,
        holdings,
        balances: iolState.connected ? iolState.balances : null,
        is_live_iol: Boolean(iolState.connected),
      }),
    });
    const d = await res.json();
    const pEl = pendingEl.querySelector("p");
    if (res.ok && d.answer) {
      pEl.innerHTML = formatAssistantMarkdown(d.answer);
      const engineNote = document.querySelector("#assistant-engine-note");
      if (engineNote && d.engine) engineNote.textContent = d.engine;
    } else {
      pEl.textContent = d.error || assistantReply(message);
    }
  } catch {
    pendingEl.querySelector("p").textContent = assistantReply(message);
  }
  assistantInput.focus();
});

let assistantCompositionEndedAt = 0;
assistantInput.addEventListener("compositionend", () => {
  assistantCompositionEndedAt = performance.now();
});
assistantInput.addEventListener("keydown", (event) => {
  if (event.key !== "Enter" || event.shiftKey) return;
  event.preventDefault();
  const justEndedComposition = performance.now() - assistantCompositionEndedAt < 50;
  if (event.isComposing || event.keyCode === 229 || justEndedComposition) return;
  assistantForm.requestSubmit();
});

document.querySelectorAll(".suggestion-button").forEach((button) => {
  button.addEventListener("click", () => {
    assistantInput.value = button.dataset.prompt;
    assistantForm.requestSubmit();
  });
});

const researchForm = document.querySelector("#research-form");
const researchQuery = document.querySelector("#research-query");
const researchStatus = document.querySelector("#research-status");
const researchSymbols = document.querySelector("#research-symbols");

function renderResearchChart(asset) {
  const change = asset.returns["1A"];
  const start = asset.value / (1 + change);
  const values = periods["1A"].shape.map((progress, index) => {
    const curvature = Math.sin((index / (periods["1A"].shape.length - 1)) * Math.PI) * change * 0.035;
    return start * (1 + progress * change + curvature);
  });
  const low = Math.min(...values);
  const high = Math.max(...values);
  const padding = Math.max((high - low) * 0.23, high * 0.006);
  const min = low - padding;
  const max = high + padding;
  const chart = { left: 54, right: 704, top: 24, bottom: 220 };
  const x = (index) => chart.left + (index / (values.length - 1)) * (chart.right - chart.left);
  const y = (value) => chart.bottom - ((value - min) / (max - min)) * (chart.bottom - chart.top);
  const linePoints = values.map((value, index) => [x(index), y(value)]);
  const line = linePoints.map(([xPoint, yPoint], index) => `${index ? "L" : "M"}${xPoint.toFixed(1)} ${yPoint.toFixed(1)}`).join(" ");
  const area = `${line} L${chart.right} ${chart.bottom} L${chart.left} ${chart.bottom} Z`;
  const yLabels = Array.from({ length: 5 }, (_, index) => {
    const value = max - (index / 4) * (max - min);
    const yPoint = chart.top + (index / 4) * (chart.bottom - chart.top) + 4;
    return `<text x="0" y="${yPoint.toFixed(1)}">${formatCompactAxis(value)}</text>`;
  }).join("");
  const xLabels = periods["1A"].labels.map((label, index) => {
    const xPoint = chart.left + (index / (periods["1A"].labels.length - 1)) * (chart.right - chart.left);
    return `<text x="${xPoint.toFixed(1)}" y="243">${label}</text>`;
  }).join("");
  document.querySelector("#research-area").setAttribute("d", area);
  document.querySelector("#research-line").setAttribute("d", line);
  document.querySelector("#research-y-labels").innerHTML = yLabels;
  document.querySelector("#research-x-labels").innerHTML = xLabels;
  document.querySelector("#research-chart-return").textContent = formatChange(change);
  document.querySelector("#research-chart-return").className = change < 0 ? "chart-return negative-text" : "chart-return";
  document.querySelector("#research-chart-description").textContent = `Serie hipotética de ${asset.name}, retorno sintético ${formatChange(change)} durante el último año.`;
}

function renderLiveResearchChart(q) {
  const values = q.series.close;
  if (!values || values.length < 2) return;
  const change = (q.returns && q.returns["1Y"] ? q.returns["1Y"] : 0) / 100;
  const low = Math.min(...values);
  const high = Math.max(...values);
  const padding = Math.max((high - low) * 0.16, high * 0.005);
  const min = low - padding;
  const max = high + padding;
  const chart = { left: 54, right: 704, top: 24, bottom: 220 };
  const x = (index) => chart.left + (index / (values.length - 1)) * (chart.right - chart.left);
  const y = (value) => chart.bottom - ((value - min) / Math.max(max - min, 1e-6)) * (chart.bottom - chart.top);
  const linePoints = values.map((value, index) => [x(index), y(value)]);
  const line = linePoints.map(([xPoint, yPoint], index) => `${index ? "L" : "M"}${xPoint.toFixed(1)} ${yPoint.toFixed(1)}`).join(" ");
  const area = `${line} L${chart.right} ${chart.bottom} L${chart.left} ${chart.bottom} Z`;
  const yLabels = Array.from({ length: 5 }, (_, index) => {
    const value = max - (index / 4) * (max - min);
    const yPoint = chart.top + (index / 4) * (chart.bottom - chart.top) + 4;
    return `<text x="0" y="${yPoint.toFixed(1)}">${value >= 1000 ? currency.format(Math.round(value)) : value.toFixed(1)}</text>`;
  }).join("");
  const dates = q.series.dates || [];
  const xIdx = [0, Math.floor((dates.length - 1) * 0.5), dates.length - 1];
  const xLabels = xIdx.map((idx, i) => {
    const xPoint = chart.left + (i / 2) * (chart.right - chart.left);
    return `<text x="${xPoint.toFixed(1)}" y="243">${dates[idx] || ""}</text>`;
  }).join("");
  document.querySelector("#research-area").setAttribute("d", area);
  document.querySelector("#research-line").setAttribute("d", line);
  document.querySelector("#research-y-labels").innerHTML = yLabels;
  document.querySelector("#research-x-labels").innerHTML = xLabels;
  document.querySelector("#research-chart-return").textContent = formatChange(change);
  document.querySelector("#research-chart-return").className = change < 0 ? "chart-return negative-text" : "chart-return";
  document.querySelector("#research-chart-description").textContent = `Serie real de 1 año de ${q.symbol}, retorno ${formatChange(change)}.`;
}

function renderLiveResearch(q) {
  const ind = q.indicators || {};
  const f = q.fundamentals || {};
  const ret1y = ((q.returns && q.returns["1Y"]) || 0) / 100;
  document.querySelector("#research-symbol-badge").textContent = q.symbol.slice(0, 4);
  document.querySelector("#research-symbol-title").textContent = `${q.symbol} · ${q.name}`;
  document.querySelector("#research-instrument-type").textContent = `${q.exchange} · ${q.type}`;
  document.querySelector("#research-unit-value").textContent = `${q.currency} ${q.price.toLocaleString("es-AR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  document.querySelector("#research-total-value").textContent = f.market_cap || (q.price_ars ? `ARS ${currency.format(Math.round(q.price_ars))}` : "—");
  document.querySelector("#research-units").textContent = q.volume ? currency.format(q.volume) : "—";
  document.querySelector("#research-return").textContent = formatChange(ret1y);
  const inv = q.investing || null;
  const invMeta = inv
    ? ` · ${inv.country_es || q.exchange}${inv.isin ? ` · ISIN ${inv.isin}` : ""}`
    : "";
  document.querySelector("#research-context").textContent =
    `${f.sector || q.exchange}${invMeta} · P/E: ${f.trailing_pe || "—"} · RSI(14): ${ind.rsi_14} · MACD: ${ind.macd} · Señal: ${ind.quant_signal}.`;
  document.querySelector("#research-chart-caption").textContent = `Serie real · ${q.symbol} · 1 año`;
  document.querySelector("#research-chart-title").textContent = `Cotización histórica de ${q.symbol}`;
  const srcBadge = document.querySelector(".research-source");
  if (srcBadge) srcBadge.textContent = `En vivo · ${q.updated_at}`;
  renderLiveResearchChart(q);
}

function renderResearch(asset) {
  document.querySelector("#research-symbol-badge").textContent = asset.symbol;
  document.querySelector("#research-symbol-title").textContent = asset.name;
  document.querySelector("#research-instrument-type").textContent = asset.description;
  document.querySelector("#research-unit-value").textContent = formatCurrency(assetUnitPrice(asset));
  document.querySelector("#research-total-value").textContent = formatCurrency(asset.value);
  document.querySelector("#research-units").textContent = currency.format(asset.units);
  document.querySelector("#research-return").textContent = formatChange(asset.returns["1A"]);
  document.querySelector("#research-context").textContent = `${asset.name} · ${asset.description} · ${asset.category}. Registro de ejemplo incluido en esta cartera local.`;
  document.querySelector("#research-chart-caption").textContent = `Evolución hipotética · ${asset.name} · 1 año`;
  document.querySelector("#research-chart-title").textContent = `Serie sintética de ${asset.name}`;
  renderResearchChart(asset);
}

function findResearchAsset(query) {
  const normalized = query.trim().toLocaleLowerCase("es");
  return assets.find((asset) => [asset.name, asset.id, asset.symbol].some((value) => value.toLocaleLowerCase("es") === normalized));
}

let researchSearchTimer = null;
function populateStaticResearchSymbols() {
  researchSymbols.innerHTML = "";
  assets.forEach((asset) => {
    const option = document.createElement("option");
    option.value = asset.name;
    option.label = `${asset.description} · símbolo de demostración`;
    researchSymbols.append(option);
  });
}
populateStaticResearchSymbols();

researchQuery.addEventListener("input", () => {
  researchQuery.removeAttribute("aria-invalid");
  researchStatus.textContent = "";
  const q = researchQuery.value.trim();
  clearTimeout(researchSearchTimer);
  if (!window.location.protocol.startsWith("http") || q.length < 1) {
    if (!q) populateStaticResearchSymbols();
    return;
  }
  researchSearchTimer = setTimeout(async () => {
    try {
      const res = await fetch(`/api/stocks/search?q=${encodeURIComponent(q)}`);
      if (!res.ok) return;
      const data = await res.json();
      const hits = data.results || [];
      if (!hits.length) return;
      researchSymbols.innerHTML = "";
      hits.forEach((item) => {
        const option = document.createElement("option");
        option.value = item.symbol;
        const meta = [item.name, item.exchange, item.currency].filter(Boolean).join(" · ");
        option.label = meta;
        researchSymbols.append(option);
      });
    } catch {}
  }, 180);
});

researchForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const q = researchQuery.value.trim();
  if (!q) return;

  if (window.location.protocol.startsWith("http")) {
    researchStatus.textContent = `Consultando ${q} en vivo...`;
    try {
      const res = await fetch(`/api/stocks/quote/${encodeURIComponent(q)}`);
      if (res.ok) {
        const data = await res.json();
        if (data && data.quote) {
          researchQuery.removeAttribute("aria-invalid");
          researchQuery.value = data.quote.symbol;
          researchStatus.textContent = `Mostrando ${data.quote.symbol} en vivo.`;
          renderLiveResearch(data.quote);
          return;
        }
      }
      researchQuery.setAttribute("aria-invalid", "true");
      researchStatus.textContent = `No se encontró "${q}" en mercados globales.`;
      researchQuery.focus();
      return;
    } catch {}
  }

  const asset = findResearchAsset(q);
  if (!asset) {
    researchQuery.setAttribute("aria-invalid", "true");
    const currentSymbol = document.querySelector("#research-symbol-title").textContent;
    researchStatus.textContent = `No encontramos ese símbolo en el conjunto sintético; se mantiene la ficha de ${currentSymbol}.`;
    researchQuery.focus();
    return;
  }
  researchQuery.removeAttribute("aria-invalid");
  researchQuery.value = asset.name;
  researchStatus.textContent = `Mostrando ${asset.name} · datos sintéticos locales.`;
  renderResearch(asset);
});
renderResearch(assets.find((asset) => asset.name === researchQuery.value));
if (window.location.protocol.startsWith("http")) {
  fetch(`/api/stocks/quote/${encodeURIComponent(researchQuery.value)}`)
    .then((res) => (res.ok ? res.json() : null))
    .then((data) => { if (data && data.quote) renderLiveResearch(data.quote); })
    .catch(() => {});
}
const posBreadthInit = document.querySelector("#positive-breadth");
if (posBreadthInit) {
  posBreadthInit.textContent = `${assets.filter((asset) => (asset.returns?.["1A"] || 0) > 0).length} de ${assets.length}`;
}

document.querySelectorAll(".period-button").forEach((button) => {
  button.addEventListener("click", () => {
    state.period = button.dataset.period;
    document.querySelectorAll(".period-button").forEach((item) => {
      const active = item === button;
      item.classList.toggle("is-active", active);
      item.setAttribute("aria-pressed", String(active));
    });
    renderSummary();
    renderChart();
  });
});

elements.classFilters.addEventListener("click", (event) => {
  const button = event.target.closest("[data-category]");
  if (button) setCategory(button.dataset.category);
});

elements.allocationLegend.addEventListener("click", (event) => {
  const button = event.target.closest("[data-category]");
  if (button) setCategory(button.dataset.category);
});

elements.positionsBody.addEventListener("click", (event) => {
  const button = event.target.closest("[data-asset]");
  if (!button) return;
  state.selectedId = state.selectedId === button.dataset.asset ? null : button.dataset.asset;
  render();
});

elements.clearSelection.addEventListener("click", () => {
  state.selectedId = null;
  render();
});

document.querySelector("#export-csv").addEventListener("click", exportCsv);

const CLARA_VIEWS = {
  resumen: {
    title: "Cartera del mercado simulado",
    subtitle: "Resumen patrimonial, evolución y distribución de la cuenta del mercado simulado IOL en ARS o USD CCL.",
    blocks: ["overview", "analysis", "posiciones", "grok-chat"],
  },
  rendimiento: {
    title: "Rendimiento y evolución",
    subtitle: "Curva histórica patrimonial y variación por período.",
    blocks: ["overview", "analysis"],
  },
  asignacion: {
    title: "Asignación por clase",
    subtitle: "Distribución porcentual entre renta fija, CEDEARs, acciones, fondos y cripto.",
    blocks: ["overview", "analysis", "posiciones"],
  },
  posiciones: {
    title: "Posiciones y tenencias",
    subtitle: "Detalle completo de activos en cartera, exportación CSV y valuación cripto en vivo.",
    blocks: ["overview", "posiciones", "grok-chat", "cripto"],
  },
  cripto: {
    title: "Mis Criptomonedas",
    subtitle: "Valuación en tiempo real en USD y ARS integrada a tu patrimonio total.",
    blocks: ["overview", "cripto"],
  },
  noticias: {
    title: "Noticias de tu cartera",
    subtitle: "Titulares y catalizadores en tiempo real filtrados para tus activos.",
    blocks: ["noticias"],
  },
  riesgo: {
    title: "Riesgo y salud de cartera",
    subtitle: "Volatilidad real, Max Drawdown, cobertura cambiaria y Tear Sheet QuantStats.",
    blocks: ["riesgo", "quantstats"],
  },
  quantstats: {
    title: "QuantStats y salud Ghostfolio",
    subtitle: "Métricas institucionales (Sharpe, Sortino, VaR 95%, mapa mensual) y auditoría de cartera.",
    blocks: ["quantstats", "riesgo"],
  },
  operar: {
    title: "Simulador de órdenes",
    subtitle: "Previsualización teórica de impacto sin ejecución sobre la cuenta del mercado simulado.",
    blocks: ["operar"],
  },
  montecarlo: {
    title: "Simulaciones Monte Carlo",
    subtitle: "Proyección probabilística editable de escenarios de capital y volatilidad.",
    blocks: ["montecarlo"],
  },
  asistente: {
    title: "Asistente IA de cartera",
    subtitle: "Consultor en vivo conectado a tus posiciones, QuantStats y macro argentina.",
    blocks: ["asistente"],
  },
  indicadores: {
    title: "Indicadores de mercado en vivo",
    subtitle: "Sentimiento global (VIX, S&P 500, US 10Y, Brent) y termómetro macro argentino.",
    blocks: ["indicadores"],
  },
  openbb: {
    title: "Investigación global · OpenBB",
    subtitle: "Explorá más de 45.000 acciones globales con múltiplos e indicadores técnicos en vivo.",
    blocks: ["openbb"],
  },
};

function getClaraBlocksMap() {
  return {
    overview: document.querySelector(".overview"),
    analysis: document.querySelector(".analysis-grid"),
    posiciones: document.querySelector("#posiciones"),
    "grok-chat": document.querySelector("#grok-chat"),
    cripto: document.querySelector("#cripto"),
    noticias: document.querySelector("#noticias"),
    riesgo: document.querySelector("#riesgo-wrap"),
    operar: document.querySelector("#operar"),
    montecarlo: document.querySelector("#montecarlo"),
    quantstats: document.querySelector("#quantstats"),
    asistente: document.querySelector("#asistente"),
    indicadores: document.querySelector("#indicadores"),
    openbb: document.querySelector("#openbb"),
  };
}

function setClaraView(viewId, { updateHash = false } = {}) {
  const key = CLARA_VIEWS[viewId] ? viewId : "resumen";
  state.activeView = key;
  const meta = CLARA_VIEWS[key];
  const blocksMap = getClaraBlocksMap();

  const applyDom = () => {
    const titleEl = document.querySelector("#page-title");
    const subEl = document.querySelector("#page-subtitle");
    if (titleEl && !state.showAllSections) titleEl.textContent = meta.title;
    if (subEl && !state.showAllSections) subEl.textContent = meta.subtitle;

    for (const [bKey, el] of Object.entries(blocksMap)) {
      if (!el) continue;
      el.hidden = state.showAllSections ? false : !meta.blocks.includes(bKey);
    }

    document.querySelectorAll(".primary-nav a, .mobile-nav a").forEach((link) => {
      if (link.hash === `#${key}`) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });

    if (updateHash && history.replaceState) {
      history.replaceState(null, "", `#${key}`);
    }
    if (!state.showAllSections) {
      window.scrollTo({ top: 0, behavior: "instant" });
    }
  };

  const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (document.startViewTransition && !prefersReduced && !state.showAllSections) {
    document.startViewTransition(applyDom);
  } else {
    applyDom();
  }
}

function updateNavigation() {
  const allLinks = [...document.querySelectorAll(".primary-nav a, .mobile-nav a")];
  allLinks.forEach((link) => {
    link.addEventListener("click", (event) => {
      const targetId = (link.getAttribute("href") || "").replace(/^#/, "");
      if (!targetId || !CLARA_VIEWS[targetId]) return;
      const moreDetails = link.closest("details");
      if (moreDetails) moreDetails.open = false;
      if (!state.showAllSections) {
        event.preventDefault();
        setClaraView(targetId, { updateHash: true });
      }
    });
  });

  const modeBtn = document.querySelector("#btn-toggle-all-sections");
  if (modeBtn) {
    modeBtn.addEventListener("click", () => {
      state.showAllSections = !state.showAllSections;
      modeBtn.setAttribute("aria-pressed", String(state.showAllSections));
      modeBtn.textContent = state.showAllSections ? "Todo visible" : "Vista enfocada";
      setClaraView(state.activeView, { updateHash: false });
    });
  }

  document.querySelector("#currency-toggle")?.addEventListener("click", (event) => {
    const btn = event.target.closest("[data-currency]");
    if (!btn) return;
    const nextCur = btn.dataset.currency === "USD" ? "USD" : "ARS";
    if (nextCur === state.displayCurrency) return;
    state.displayCurrency = nextCur;
    localStorage.setItem("estacion_display_currency", nextCur);
    render();
    renderMonteCarlo();
  });

  const initialHash = (window.location.hash || "").replace(/^#/, "");
  setClaraView(CLARA_VIEWS[initialHash] ? initialHash : "resumen", { updateHash: false });
}

render();
updateNavigation();

// --- SIMULATED MARKET IOL ACCOUNT & PORTFOLIO NEWS DIGEST ---
const iolBalancesBar = document.querySelector("#iol-balances-bar");
const iolOrdersPanel = document.querySelector("#iol-orders-panel");
const iolOrdersList = document.querySelector("#iol-orders-list");
const btnRetrySimulated = document.querySelector("#btn-retry-simulated");

let digestState = { data: null, filter: "all" };

function rebuildActiveAssets() {
  assets = iolState.connected ? [...iolState.assets] : [];
  if (state.selectedId && !assets.some((a) => a.id === state.selectedId)) {
    state.selectedId = null;
  }
  populateTradeSymbolOptions();
  updateTradePrice();
  render();
  const breadthEl = document.querySelector("#positive-breadth");
  if (breadthEl) {
    breadthEl.textContent = `${assets.filter((a) => (a.returns?.["1A"] || 0) > 0).length} de ${assets.length}`;
  }
}

function syncIolHeaderUi() {
  const dot = document.querySelector("#sidebar-conn-dot");
  const sLabel = document.querySelector("#sidebar-conn-label");
  const topNote = document.querySelector("#topbar-conn-note");
  const pill = document.querySelector("#header-mode-pill");
  const noticeBanner = document.querySelector("#demo-notice-banner");
  const noticeText = document.querySelector("#demo-notice-text");
  const noticeTail = document.querySelector("#demo-notice-tail");
  const accountLabel = document.querySelector("#iol-account-label");

  if (accountLabel) accountLabel.textContent = "Mercado Simulado IOL · solo lectura";

  if (iolState.connected) {
    if (dot) dot.classList.add("is-live");
    if (sLabel) sLabel.textContent = "Mercado Simulado IOL";
    if (topNote) topNote.textContent = "API del mercado simulado activa (solo lectura)";
    if (pill) {
      pill.classList.add("is-live");
      pill.innerHTML = '<span aria-hidden="true">●</span> MERCADO SIMULADO · EN VIVO';
    }
    if (noticeBanner) noticeBanner.hidden = false;
    if (noticeText) {
      noticeText.innerHTML = '<strong>Mercado Simulado IOL en vivo.</strong> Esta vista muestra únicamente la cartera del mercado simulado (solo lectura) y se actualiza automáticamente.';
    }
    if (noticeTail) noticeTail.textContent = "Solo lectura";
    if (btnRetrySimulated) btnRetrySimulated.hidden = true;
    if (iolBalancesBar) iolBalancesBar.hidden = false;
    if (iolOrdersPanel) iolOrdersPanel.hidden = false;
    const userLabel = document.querySelector("#iol-user-label");
    if (userLabel) userLabel.textContent = iolState.user || "Mercado Simulado IOL";
    const availArs = document.querySelector("#iol-avail-ars");
    if (availArs) availArs.textContent = formatCurrency(iolState.balances.disponible_ars || 0);
    const availUsd = document.querySelector("#iol-avail-usd");
    if (availUsd) availUsd.textContent = `US$ ${(iolState.balances.disponible_usd || 0).toLocaleString("es-AR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
    const cclRef = document.querySelector("#iol-ccl-ref");
    if (cclRef) cclRef.textContent = `$ ${Math.round(getEffectiveCcl()).toLocaleString("es-AR")}`;
  } else if (iolState.loading) {
    if (dot) dot.classList.remove("is-live");
    if (sLabel) sLabel.textContent = "Cargando mercado simulado...";
    if (topNote) topNote.textContent = "Consultando API del mercado simulado...";
    if (pill) {
      pill.classList.remove("is-live");
      pill.innerHTML = '<span aria-hidden="true">●</span> MERCADO SIMULADO · CARGANDO';
    }
    if (noticeBanner) noticeBanner.hidden = false;
    if (noticeText) {
      noticeText.innerHTML = '<strong>Mercado Simulado IOL.</strong> Consultando posiciones y saldos desde la API del mercado simulado...';
    }
    if (noticeTail) noticeTail.textContent = "Solo lectura";
    if (btnRetrySimulated) btnRetrySimulated.hidden = true;
    if (iolBalancesBar) iolBalancesBar.hidden = true;
    if (iolOrdersPanel) iolOrdersPanel.hidden = true;
  } else {
    if (dot) dot.classList.remove("is-live");
    if (sLabel) sLabel.textContent = "Mercado Simulado (sin respuesta)";
    if (topNote) topNote.textContent = "Error al consultar la API del mercado simulado";
    if (pill) {
      pill.classList.remove("is-live");
      pill.innerHTML = '<span aria-hidden="true">●</span> MERCADO SIMULADO · OFFLINE';
    }
    if (noticeBanner) noticeBanner.hidden = false;
    if (noticeText) {
      noticeText.innerHTML = `<strong>No se pudo leer la cartera del mercado simulado.</strong> ${escHtml(iolState.error || "Verificá la configuración del mercado simulado y reintentá.")}`;
    }
    if (noticeTail) noticeTail.textContent = "Solo lectura";
    if (btnRetrySimulated) btnRetrySimulated.hidden = false;
    if (iolBalancesBar) iolBalancesBar.hidden = true;
    if (iolOrdersPanel) iolOrdersPanel.hidden = true;
  }
}

function applyIolPortfolioPayload(payload, { quiet = false } = {}) {
  if (!payload) return;
  iolState.loading = false;
  iolState.error = null;
  iolState.connected = Boolean(payload.status && payload.status.connected);
  iolState.user = (payload.status && payload.status.user) || "Mercado Simulado IOL";
  iolState.readOnly = true;
  iolState.ccl = payload.ccl || iolState.ccl;
  iolState.assets = Array.isArray(payload.assets) ? payload.assets : [];
  iolState.balances = payload.balances || { disponible_ars: 0, disponible_usd: 0, cuentas: [] };
  iolState.aumHistory = Array.isArray(payload.aum_history) ? payload.aum_history : [];
  iolState.twr1y = payload.twr_1y ?? null;
  syncIolHeaderUi();
  rebuildActiveAssets();
  if (quiet) return;
  const firstPosition = iolState.assets.find((a) => a.category !== "Liquidez");
  if (iolState.connected && firstPosition) {
    tradeSymbolInput.value = firstPosition.name;
    tradeLimitPrice.value = "";
    updateTradePrice();
  }
  loadPortfolioNewsDigest();
}

async function refreshIolPortfolio(options = {}) {
  if (!window.location.protocol.startsWith("http")) return;
  const quiet = Boolean(options && options.quiet);
  if (!quiet && !iolState.connected) {
    iolState.loading = true;
    iolState.error = null;
    syncIolHeaderUi();
  }
  try {
    const res = await fetch("/api/iol/portfolio");
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      iolState.loading = false;
      if (!quiet || !iolState.connected) {
        iolState.connected = false;
        iolState.error = data.error || `Error HTTP ${res.status} al consultar el mercado simulado.`;
        syncIolHeaderUi();
        rebuildActiveAssets();
      }
      return;
    }
    applyIolPortfolioPayload(data, options);
  } catch {
    iolState.loading = false;
    if (!quiet || !iolState.connected) {
      iolState.connected = false;
      iolState.error = "No se pudo conectar con el servidor del mercado simulado.";
      syncIolHeaderUi();
      rebuildActiveAssets();
    }
  }
}

async function loadIolOperations() {
  if (!iolState.connected || !window.location.protocol.startsWith("http")) return;
  try {
    const res = await fetch("/api/iol/operations");
    if (!res.ok) return;
    const data = await res.json();
    const ops = data.operations || [];
    iolState.operations = ops;
    if (!ops.length) {
      iolOrdersList.textContent = iolState.readOnly
        ? "El bot todavía no operó en los últimos 30 días."
        : "No hay órdenes recientes registradas en IOL.";
      return;
    }
    iolOrdersList.innerHTML = `
      <div class="table-scroll" tabindex="0">
        <table class="positions-table" style="min-inline-size:600px;">
          <thead>
            <tr>
              <th scope="col">#</th>
              <th scope="col">Símbolo</th>
              <th scope="col">Tipo</th>
              <th scope="col">Estado</th>
              <th scope="col" class="numeric-cell">Cant.</th>
              <th scope="col" class="numeric-cell">Precio</th>
              <th scope="col">Acción</th>
            </tr>
          </thead>
          <tbody>
            ${ops.map((op) => {
              const est = String(op.estado || "").toLowerCase();
              const canCancel = !iolState.readOnly && (est.includes("iniciada") || est.includes("pendiente") || est.includes("en proceso"));
              return `
                <tr>
                  <td>${escHtml(op.numero)}</td>
                  <td><strong>${escHtml(op.simbolo)}</strong> <small style="color:var(--slate-500);">${escHtml(op.mercado)}</small></td>
                  <td>${escHtml(op.tipo)}</td>
                  <td>${escHtml(op.estado)}</td>
                  <td class="numeric-cell">${escHtml(op.cantidad ?? "—")}</td>
                  <td class="numeric-cell">${op.precio ? `$ ${Number(op.precio).toLocaleString("es-AR", { minimumFractionDigits: 2 })}` : "—"}</td>
                  <td>${canCancel ? `<button type="button" class="row-action-btn" data-cancel-op="${escHtml(op.numero)}">Cancelar</button>` : "—"}</td>
                </tr>
              `;
            }).join("")}
          </tbody>
        </table>
      </div>
    `;
  } catch {}
}

function renderPortfolioDigest() {
  const data = digestState.data;
  const grid = document.querySelector("#digest-news-grid");
  const filtersEl = document.querySelector("#digest-filters");
  if (!data) return;

  const tonePill = document.querySelector("#digest-tone-pill");
  tonePill.textContent = `Tono de cartera: ${data.tone}`;
  tonePill.className = `sentiment-pill ${data.tone.includes("Favorable") ? "positivo" : data.tone.includes("Cautela") ? "negativo" : "neutral"}`;
  document.querySelector("#digest-updated-at").textContent = `Actualizado ${data.updated_at}`;
  document.querySelector("#digest-headline").textContent = data.summary_headline;

  const hlList = document.querySelector("#digest-highlights");
  hlList.innerHTML = (data.highlights || []).map((h) => `<li>${escHtml(h.text)}</li>`).join("") || "<li>Sin titulares destacados en este momento.</li>";

  const counts = data.counts || {};
  document.querySelector("#digest-kpi-covered").textContent = String(counts.covered_assets || 0);
  document.querySelector("#digest-kpi-pos").textContent = String(counts.positive || 0);
  document.querySelector("#digest-kpi-neg").textContent = String(counts.negative || 0);
  document.querySelector("#digest-kpi-total").textContent = String(counts.total || 0);

  const symPills = (data.covered_symbols || []).slice(0, 8);
  const filterBtns = [
    { id: "all", label: "Todas" },
    { id: "positivo", label: `Catalizadores (${counts.positive || 0})` },
    { id: "negativo", label: `Alertas (${counts.negative || 0})` },
    ...symPills.map((s) => ({ id: `sym:${s}`, label: s })),
  ];
  filtersEl.innerHTML = filterBtns.map((f) => `
    <button type="button" class="filter-button${digestState.filter === f.id ? " is-active" : ""}" data-digest-filter="${escHtml(f.id)}" aria-pressed="${digestState.filter === f.id}">
      ${escHtml(f.label)}
    </button>
  `).join("");

  const items = (data.items || []).filter((item) => {
    if (digestState.filter === "all") return true;
    if (digestState.filter === "positivo" || digestState.filter === "negativo") return item.sentiment === digestState.filter;
    if (digestState.filter.startsWith("sym:")) return item.symbol === digestState.filter.slice(4);
    return true;
  });

  if (!items.length) {
    grid.innerHTML = '<p style="color:var(--slate-500); font-size:13px;">No hay titulares bajo ese filtro.</p>';
    return;
  }

  grid.innerHTML = items.map((item) => {
    const weightTxt = item.weight_pct > 0 ? ` · ${item.weight_pct}% cartera` : "";
    const titleHtml = item.link
      ? `<a href="${escHtml(item.link)}" target="_blank" rel="noopener noreferrer">${escHtml(item.title)} ↗</a>`
      : escHtml(item.title);
    return `
      <article class="digest-card">
        <div class="digest-card-meta">
          <span class="digest-ticker-pill">${escHtml(item.symbol)}${escHtml(weightTxt)}</span>
          <span class="sentiment-pill ${escHtml(item.sentiment)}">${escHtml(item.sentiment_label)}</span>
        </div>
        <h4>${titleHtml}</h4>
        <p class="digest-impact">${escHtml(item.impact_note)}</p>
        <div class="digest-card-meta">
          <span>${escHtml(item.publisher)}</span>
          <span>${escHtml(item.time_ago)}</span>
        </div>
      </article>
    `;
  }).join("");
}

async function loadPortfolioNewsDigest() {
  if (!window.location.protocol.startsWith("http")) return;
  const grid = document.querySelector("#digest-news-grid");
  const hlList = document.querySelector("#digest-highlights");
  if (grid) {
    grid.setAttribute("aria-busy", "true");
    grid.innerHTML = Array.from({ length: 3 }, () => `
      <article class="digest-card skel-scope" aria-hidden="true">
        <div style="display:flex; justify-content:space-between; gap:8px;">
          <span class="skel-bar" style="inline-size:96px; block-size:20px;"></span>
          <span class="skel-bar" style="inline-size:84px; block-size:20px;"></span>
        </div>
        <span class="skel-bar h-lg" style="inline-size:92%;"></span>
        <span class="skel-bar" style="inline-size:76%;"></span>
        <span class="skel-bar h-sm" style="inline-size:52%;"></span>
      </article>
    `).join("");
  }
  if (hlList && !digestState.data) {
    hlList.innerHTML = '<li class="skel-scope" aria-hidden="true" style="list-style:none;"><span class="skel-bar" style="inline-size:86%;"></span></li><li class="skel-scope" aria-hidden="true" style="list-style:none;"><span class="skel-bar" style="inline-size:74%;"></span></li>';
  }
  const totalVal = sumValue(assets) || 1;
  const payloadAssets = assets.filter((a) => a.category !== "Liquidez").map((a) => ({
    symbol: a.name,
    name: a.description,
    category: a.category,
    weight_pct: Number(((a.value / totalVal) * 100).toFixed(1)),
  }));
  try {
    const res = await fetch("/api/portfolio/news-digest", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ assets: payloadAssets }),
    });
    if (!res.ok) return;
    digestState.data = await res.json();
    digestState.filter = "all";
    renderPortfolioDigest();
  } catch {
  } finally {
    if (grid) grid.removeAttribute("aria-busy");
  }
}

// Event bindings for Simulated Market Refresh, Orders & Digest
document.querySelector("#btn-refresh-iol")?.addEventListener("click", () => {
  refreshIolPortfolio();
  loadIolOperations();
});

btnRetrySimulated?.addEventListener("click", async () => {
  await refreshIolPortfolio();
  if (iolState.connected) {
    await loadIolOperations();
    loadQuantStatsTearSheet();
  }
});

document.querySelector("#btn-refresh-orders")?.addEventListener("click", loadIolOperations);

document.querySelector("#btn-refresh-digest").addEventListener("click", loadPortfolioNewsDigest);
document.querySelector("#digest-filters").addEventListener("click", (event) => {
  const btn = event.target.closest("[data-digest-filter]");
  if (!btn) return;
  digestState.filter = btn.dataset.digestFilter;
  renderPortfolioDigest();
});

// ═══════════════════════════════════════════════════════════════════════════
// QUANTSTATS INSTITUTIONAL TEAR SHEET & GHOSTFOLIO HEALTH AUDIT
// ═══════════════════════════════════════════════════════════════════════════
async function loadQuantStatsTearSheet() {
  const kpiBox = document.querySelector("#qs-kpi-grid");
  const healthBox = document.querySelector("#qs-health-body");
  const hmBox = document.querySelector("#qs-heatmap-box");
  const svgEl = document.querySelector("#qs-equity-svg");
  if (!kpiBox || !healthBox) return;

  const benchmark = document.querySelector("#qs-benchmark")?.value || "^GSPC";
  const period = document.querySelector("#qs-period")?.value || "1y";

  kpiBox.innerHTML = Array.from({ length: 8 }, () =>
    '<div class="qs-kpi skel-scope"><span class="skel-bar h-sm" style="inline-size:65%;"></span><span class="skel-bar h-lg" style="inline-size:52%; margin-top:6px;"></span></div>'
  ).join("");
  healthBox.innerHTML = '<div class="skel-scope" style="display:flex; flex-direction:column; gap:10px;"><span class="skel-bar h-lg" style="inline-size:70%;"></span><span class="skel-bar" style="inline-size:100%;"></span><span class="skel-bar" style="inline-size:88%;"></span></div>';

  const holdings = (assets || [])
    .filter((a) => Number(a.value) > 0)
    .map((a) => ({
      symbol: String(a.name || a.symbol || "").trim(),
      value: Number(a.value) || 0,
      asset_class: String(a.category || "Acciones"),
      currency: String(a.currency || (a.category === "CEDEARs" || a.category === "Cripto" ? "USD" : "ARS")),
    }));

  try {
    const res = await fetch("/api/portfolio/quantstats", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ holdings, benchmark, period }),
    });
    const d = await res.json();
    if (!res.ok || d.error) {
      kpiBox.innerHTML = `<p style="color:#b91c1c; font-size:13px;">${escHtml(d.error || "No se pudo calcular QuantStats.")}</p>`;
      return;
    }

    const m = d.metrics || {};
    const h = d.ghostfolio_health || {};
    const exp = h.exposure || {};
    document.querySelector("#qs-health-grade").textContent = `${h.score ?? "—"} / 100 · Nota ${h.grade || "—"}`;
    document.querySelector("#qs-metrics-sub").textContent = `Benchmark: ${d.benchmark_label} · Período: ${d.period.toUpperCase()} · Activos: ${(d.tickers_analyzed || []).slice(0, 8).join(", ")}`;

    // Sync live Risk Card (#riesgo) with real QuantStats metrics
    const volPct = Number(m.annual_volatility_pct || 0);
    const mddPct = Number(m.max_drawdown_pct || 0);
    const varPct = Number(m.var_95_pct || 0);
    const rVolEl = document.querySelector("#live-risk-vol");
    const rMddEl = document.querySelector("#live-risk-mdd");
    const rVarEl = document.querySelector("#live-risk-var");
    const rFillEl = document.querySelector("#live-risk-fill");
    const rMarkEl = document.querySelector("#live-risk-marker");
    if (rVolEl) rVolEl.textContent = `${volPct.toFixed(1).replace(".", ",")}%`;
    if (rMddEl) rMddEl.textContent = `${mddPct.toFixed(1).replace(".", ",")}%`;
    if (rVarEl) rVarEl.textContent = `VaR 95% diario: ${varPct.toFixed(2).replace(".", ",")}% · Sharpe ${Number(m.sharpe || 0).toFixed(2).replace(".", ",")}`;
    const meterPct = Math.max(4, Math.min(96, ((volPct - 5) / 35) * 100));
    if (rFillEl) rFillEl.style.width = `${meterPct}%`;
    if (rMarkEl) rMarkEl.style.left = `${meterPct}%`;
    const covEl = document.querySelector("#fx-pulse-cov");
    if (covEl) covEl.textContent = `Cobertura moneda dura (USD/CCL): ${Number(exp.usd_hard_pct || 0).toFixed(1)}% · ARS: ${Number(exp.ars_local_pct || 0).toFixed(1)}%`;

    const fmtS = (v, suf = "%") => `${Number(v) > 0 ? "+" : ""}${Number(v || 0).toFixed(2).replace(".", ",")}${suf}`;
    const clsVal = (v) => (Number(v) >= 0 ? "color:#15803d;" : "color:#b91c1c;");

    healthBox.innerHTML = `
      <div style="display:flex; justify-content:space-between; font-size:12px; color:var(--slate-700); font-weight:600;">
        <span>Cobertura USD / CCL: <strong style="color:#1e40af;">${Number(exp.usd_hard_pct || 0).toFixed(1)}%</strong></span>
        <span>Exposición ARS: <strong>${Number(exp.ars_local_pct || 0).toFixed(1)}%</strong></span>
      </div>
      <div class="qs-fx-bar" role="img" aria-label="Distribución moneda dura vs ARS">
        <div style="width:${Math.max(0, Math.min(100, Number(exp.usd_hard_pct || 0)))}%; background:#2855d9;"></div>
        <div style="width:${Math.max(0, Math.min(100, Number(exp.ars_local_pct || 0)))}%; background:#94a3b8;"></div>
      </div>
      <div class="qs-check-list">
        ${(h.checks || []).map((c) => `
          <div class="qs-check-item">
            <div class="qs-check-top">
              <span>${escHtml(c.pillar)} (${c.points}/${c.max_points})</span>
              <span class="qs-pill-status ${escHtml(c.status)}">${escHtml(c.status)}</span>
            </div>
            <div style="font-size:12px; color:var(--slate-600); line-height:1.4;">${escHtml(c.detail)}</div>
          </div>
        `).join("")}
      </div>
    `;

    kpiBox.innerHTML = `
      <div class="qs-kpi"><span>Retorno Cartera</span><strong style="${clsVal(m.total_return_pct)}">${fmtS(m.total_return_pct)}</strong></div>
      <div class="qs-kpi"><span>Retorno ${escHtml(d.benchmark_label)}</span><strong style="${clsVal(m.benchmark_return_pct)}">${fmtS(m.benchmark_return_pct)}</strong></div>
      <div class="qs-kpi"><span>Ratio Sharpe</span><strong style="${clsVal(m.sharpe)}">${Number(m.sharpe || 0).toFixed(2).replace(".", ",")}</strong></div>
      <div class="qs-kpi"><span>Ratio Sortino</span><strong style="${clsVal(m.sortino)}">${Number(m.sortino || 0).toFixed(2).replace(".", ",")}</strong></div>
      <div class="qs-kpi"><span>Max Drawdown</span><strong style="color:#b91c1c;">${fmtS(m.max_drawdown_pct)}</strong></div>
      <div class="qs-kpi"><span>Volatilidad Anual</span><strong>${Number(m.annual_volatility_pct || 0).toFixed(2).replace(".", ",")}%</strong></div>
      <div class="qs-kpi"><span>VaR 95% (1 Día)</span><strong style="color:#b91c1c;">${fmtS(m.var_95_pct)}</strong></div>
      <div class="qs-kpi"><span>Beta / Alpha Anual</span><strong>${Number(m.beta || 0).toFixed(2)} / ${fmtS(m.alpha_annual_pct)}</strong></div>
    `;

    // Equity & Drawdown SVG chart
    const curve = d.equity_curve || [];
    if (svgEl && curve.length >= 2) {
      const W = 720, H = 210, pL = 48, pR = 14, pT = 16, pB = 26;
      const plotW = W - pL - pR, plotH = H - pT - pB;
      const vals = curve.flatMap((c) => [c.portfolio_pct, c.benchmark_pct, c.drawdown_pct]);
      const minV = Math.min(...vals, -5), maxV = Math.max(...vals, 5);
      const toX = (i) => pL + (i / (curve.length - 1)) * plotW;
      const toY = (v) => pT + plotH * (1 - (v - minV) / Math.max(maxV - minV, 1));
      const y0 = toY(0);

      const pLine = curve.map((c, i) => `${toX(i).toFixed(1)},${toY(c.portfolio_pct).toFixed(1)}`).join(" ");
      const bLine = curve.map((c, i) => `${toX(i).toFixed(1)},${toY(c.benchmark_pct).toFixed(1)}`).join(" ");
      const ddPoly = `${toX(0).toFixed(1)},${y0.toFixed(1)} ` + curve.map((c, i) => `${toX(i).toFixed(1)},${toY(c.drawdown_pct).toFixed(1)}`).join(" ") + ` ${toX(curve.length - 1).toFixed(1)},${y0.toFixed(1)}`;

      let grid = "";
      for (let s = 0; s <= 4; s++) {
        const gv = minV + (s / 4) * (maxV - minV);
        const gy = toY(gv);
        grid += `<line x1="${pL}" y1="${gy}" x2="${W - pR}" y2="${gy}" stroke="#e2e8f0" stroke-dasharray="3,3"/>`;
        grid += `<text x="${pL - 6}" y="${gy + 4}" fill="#64748b" font-size="10" text-anchor="end">${gv.toFixed(0)}%</text>`;
      }
      svgEl.innerHTML = `
        ${grid}
        <line x1="${pL}" y1="${y0}" x2="${W - pR}" y2="${y0}" stroke="#94a3b8" stroke-width="1"/>
        <polygon points="${ddPoly}" fill="rgba(220, 38, 38, 0.14)"/>
        <polyline fill="none" stroke="#94a3b8" stroke-width="1.6" stroke-dasharray="4,3" points="${bLine}"/>
        <polyline fill="none" stroke="#2855d9" stroke-width="2.3" points="${pLine}"/>
        <text x="${pL}" y="${H - 6}" fill="#64748b" font-size="10">${escHtml(curve[0].date)}</text>
        <text x="${W - pR}" y="${H - 6}" fill="#64748b" font-size="10" text-anchor="end">${escHtml(curve[curve.length - 1].date)}</text>
      `;
    }

    // Monthly Returns Heatmap
    const hm = d.monthly_heatmap || [];
    const mNames = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"];
    const cellStyle = (v) => {
      if (v === null || v === undefined) return "background:#f1f5f9; color:#94a3b8;";
      if (v >= 5) return "background:#16a34a; color:#ffffff;";
      if (v >= 2) return "background:#86efac; color:#14532d;";
      if (v > 0) return "background:#dcfce7; color:#166534;";
      if (v <= -5) return "background:#dc2626; color:#ffffff;";
      if (v <= -2) return "background:#fca5a5; color:#7f1d1d;";
      return "background:#fee2e2; color:#991b1b;";
    };
    hmBox.innerHTML = hm.length
      ? `<table class="qs-heatmap-table"><thead><tr><th>Año</th>${mNames.map((n) => `<th>${n}</th>`).join("")}<th>YTD</th></tr></thead><tbody>${
          hm.map((row) => `
            <tr>
              <td style="background:#f8fafc; color:#0f172a;">${row.year}</td>
              ${row.months.map((v) => `<td style="${cellStyle(v)}">${v == null ? "—" : `${v > 0 ? "+" : ""}${v.toFixed(1)}%`}</td>`).join("")}
              <td style="${cellStyle(row.ytd_pct)}">${row.ytd_pct > 0 ? "+" : ""}${row.ytd_pct.toFixed(1)}%</td>
            </tr>
          `).join("")
        }</tbody></table>`
      : '<p style="font-size:13px; color:var(--slate-600);">Sin datos mensuales suficientes.</p>';
  } catch (err) {
    kpiBox.innerHTML = `<p style="color:#b91c1c; font-size:13px;">Error de red calculando QuantStats.</p>`;
  }
}

async function loadLiveMarketIndicators() {
  try {
    const [argRes, wmRes] = await Promise.all([
      fetch("/api/argentina/macro"),
      fetch("/api/world/monitor"),
    ]);
    const arg = argRes.ok ? await argRes.json() : null;
    const wm = wmRes.ok ? await wmRes.json() : null;

    if (arg && arg.summary) {
      const s = arg.summary;
      if (Number(s.ccl_venta) > 10) liveCclRate = Number(s.ccl_venta);
      if (Number(s.mep_venta) > 10) liveMepRate = Number(s.mep_venta);
      syncCurrencyUi();
      if (state.displayCurrency === "USD") {
        render();
        renderMonteCarlo();
      }

      const rpVal = s.riesgo_pais?.valor;
      const rpDelta = s.riesgo_pais?.delta_bps;
      const ipcM = s.ultimo_ipc_mensual?.valor;
      const ipcY = s.ipc_interanual?.valor ?? s.ipc_12m_acum_pct;

      const mepCclEl = document.querySelector("#ind-mep-ccl");
      if (mepCclEl) mepCclEl.textContent = `MEP $ ${currency.format(Math.round(s.mep_venta || 0))} · CCL $ ${currency.format(Math.round(s.ccl_venta || 0))}`;
      const ofBrechaEl = document.querySelector("#ind-oficial-brecha");
      if (ofBrechaEl) ofBrechaEl.textContent = `$ ${currency.format(Math.round(s.oficial_venta || 0))} · Brecha ${Number(s.brecha_ccl_pct || 0).toFixed(1).replace(".", ",")}%`;
      const rpEl = document.querySelector("#ind-riesgo-pais");
      if (rpEl) rpEl.textContent = rpVal ? `${currency.format(Math.round(rpVal))} bps (${rpDelta >= 0 ? "+" : ""}${Math.round(rpDelta || 0)} bps)` : "—";
      const ipcEl = document.querySelector("#ind-ipc");
      if (ipcEl) ipcEl.textContent = `${ipcM != null ? `${Number(ipcM).toFixed(1).replace(".", ",")}% mensual` : "—"} · ${ipcY != null ? `${Number(ipcY).toFixed(1).replace(".", ",")}% anual` : "—"}`;

      const pulseMep = document.querySelector("#fx-pulse-mep");
      if (pulseMep) pulseMep.textContent = `Dólar MEP: $ ${currency.format(Math.round(s.mep_venta || 0))} · CCL: $ ${currency.format(Math.round(s.ccl_venta || 0))} (Brecha ${Number(s.brecha_ccl_pct || 0).toFixed(1)}%)`;
      const pulseRp = document.querySelector("#fx-pulse-rp");
      if (pulseRp) pulseRp.textContent = `Riesgo País: ${rpVal ? currency.format(Math.round(rpVal)) : "—"} bps · Inflación 12M: ${ipcY != null ? `${Number(ipcY).toFixed(1)}%` : "—"}`;
    }

    if (wm) {
      const bySym = Object.fromEntries((wm.macro_assets || []).map((a) => [a.symbol, a]));
      const vix = bySym["^VIX"]?.price;
      const us10y = bySym["^TNX"]?.price;
      const brent = bySym["BZ=F"]?.price;
      const spChg = Number(bySym["^GSPC"]?.change_pct || 0);

      const gEl = document.querySelector("#ind-global-vix");
      if (gEl) {
        gEl.textContent = `VIX ${vix != null ? vix.toFixed(1) : "—"} · US10Y ${us10y != null ? `${us10y.toFixed(2)}%` : "—"} · Brent ${brent != null ? `US$ ${brent.toFixed(1)}` : "—"}`;
      }

      // Sentiment score (0 = Extreme Fear, 100 = Extreme Greed): inverse of WorldMonitor tension index + S&P momentum
      const riskIdx = Number(wm.global_risk_index || 45);
      const fgScore = Math.max(8, Math.min(94, Math.round(100 - riskIdx + spChg * 3)));
      const fgState =
        fgScore <= 25 ? "Miedo Extremo · cautela alta"
        : fgScore <= 42 ? "Miedo · aversión al riesgo"
        : fgScore <= 58 ? "Neutral · equilibrio de flujos"
        : fgScore <= 75 ? "Codicia · apetito por riesgo (Risk-On)"
        : "Codicia Extrema · euforia de mercado";

      const scoreEl = document.querySelector("#live-fg-score");
      const stateEl = document.querySelector("#live-fg-state");
      const markerEl = document.querySelector("#live-fg-marker");
      const meterEl = document.querySelector("#live-fg-meter");
      if (scoreEl) scoreEl.innerHTML = `${fgScore}<span>/100</span>`;
      if (stateEl) stateEl.textContent = fgState;
      if (markerEl) markerEl.style.left = `${fgScore}%`;
      if (meterEl) meterEl.setAttribute("aria-label", `Índice de sentimiento en vivo: ${fgScore} de 100, ${fgState}`);
    }
  } catch {}
}

document.querySelector("#btn-refresh-indicators")?.addEventListener("click", loadLiveMarketIndicators);
document.querySelector("#btn-refresh-quantstats")?.addEventListener("click", loadQuantStatsTearSheet);
document.querySelector("#qs-benchmark")?.addEventListener("change", loadQuantStatsTearSheet);
document.querySelector("#qs-period")?.addEventListener("change", loadQuantStatsTearSheet);

const SIMULATED_REFRESH_MS = 30000;

// Keeps the simulated market portfolio current without reloading.
function startSimulatedAccountPolling() {
  window.setInterval(async () => {
    if (document.hidden) return;
    await refreshIolPortfolio({ quiet: true });
    if (iolState.connected) await loadIolOperations();
  }, SIMULATED_REFRESH_MS);
}

// Boot sequence: exclusively load the simulated market API portfolio, then news and analytics
(async function bootLiveClara() {
  if (!window.location.protocol.startsWith("http")) {
    iolState.loading = false;
    iolState.error = "Abrí la aplicación desde el servidor web para consultar la API del mercado simulado.";
    syncIolHeaderUi();
    rebuildActiveAssets();
    return;
  }
  loadLiveMarketIndicators();
  syncIolHeaderUi();
  rebuildActiveAssets();
  startSimulatedAccountPolling();

  await refreshIolPortfolio();
  if (iolState.connected) {
    await loadIolOperations();
    loadQuantStatsTearSheet();
    return;
  }
  syncIolHeaderUi();
  loadPortfolioNewsDigest();
  loadQuantStatsTearSheet();
})();
