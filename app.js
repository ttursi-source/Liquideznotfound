const assets = [
  { id: "gd30", name: "GD30", symbol: "GD", description: "Bono soberano", category: "Renta fija", units: 3840, value: 4820000, daily: 0.008, returns: { "1M": 0.019, "3M": 0.047, "6M": 0.082, "1A": 0.121 } },
  { id: "al30", name: "AL30", symbol: "AL", description: "Bono soberano", category: "Renta fija", units: 2910, value: 3460000, daily: 0.011, returns: { "1M": 0.021, "3M": 0.061, "6M": 0.114, "1A": 0.167 } },
  { id: "ypfd", name: "YPFD", symbol: "YP", description: "Acción argentina", category: "Acciones", units: 46, value: 2785000, daily: 0.018, returns: { "1M": 0.054, "3M": 0.118, "6M": 0.183, "1A": 0.252 } },
  { id: "aapl", name: "AAPL", symbol: "AA", description: "CEDEAR", category: "CEDEARs", units: 138, value: 3245000, daily: 0.014, returns: { "1M": 0.027, "3M": 0.082, "6M": 0.125, "1A": 0.191 } },
  { id: "spy", name: "SPY", symbol: "SP", description: "CEDEAR · S&P 500", category: "CEDEARs", units: 76, value: 3120000, daily: 0.009, returns: { "1M": 0.033, "3M": 0.078, "6M": 0.119, "1A": 0.185 } },
  { id: "txar", name: "TXAR", symbol: "TX", description: "Acción argentina", category: "Acciones", units: 3650, value: 2040000, daily: -0.006, returns: { "1M": -0.009, "3M": 0.051, "6M": 0.087, "1A": 0.133 } },
  { id: "fci", name: "FCI Pesos", symbol: "FC", description: "Fondo común · pesos", category: "Fondos", units: 1, value: 5346400, daily: 0.004, returns: { "1M": -0.001, "3M": 0.021, "6M": 0.046, "1A": 0.078 } },
];

const categoryColors = {
  "Renta fija": "#2855d9",
  "CEDEARs": "#6d83d8",
  "Acciones": "#76a6b0",
  "Fondos": "#b2c2d4",
};

const periods = {
  "1M": { title: "último mes", labels: ["inicio", "08 nov", "15 nov", "22 nov", "fin"], shape: [0, .07, .03, .17, .12, .29, .24, .38, .36, .51, .47, .62, .59, .77, .73, .88, .83, 1] },
  "3M": { title: "últimos 3 meses", labels: ["sep", "oct", "nov"], shape: [0, .04, .09, .06, .17, .15, .29, .25, .35, .43, .39, .53, .58, .54, .69, .65, .82, 1] },
  "6M": { title: "últimos 6 meses", labels: ["jun", "ago", "oct", "nov"], shape: [0, .08, .03, .19, .23, .18, .34, .31, .42, .39, .55, .52, .67, .64, .75, .72, .87, 1] },
  "1A": { title: "último año", labels: ["dic 25", "mar 26", "jun 26", "sep 26", "fin"], shape: [0, .08, .04, .14, .12, .27, .23, .37, .33, .45, .49, .46, .61, .57, .7, .68, .84, 1] },
};

const state = { period: "1A", category: "Todas", selectedId: null };
const currency = new Intl.NumberFormat("es-AR", { maximumFractionDigits: 0 });
const percent = new Intl.NumberFormat("es-AR", { style: "percent", maximumFractionDigits: 1, signDisplay: "always" });
const ratioPercent = new Intl.NumberFormat("es-AR", { style: "percent", maximumFractionDigits: 1 });
const compactMillions = new Intl.NumberFormat("es-AR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const classes = ["Todas", "Renta fija", "CEDEARs", "Acciones", "Fondos"];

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

function formatCurrency(value) {
  return `$ ${currency.format(Math.round(value))}`;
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
  elements.classFilters.innerHTML = classes.map((category) => `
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
  const caption = isSelection
    ? "Valor ilustrativo · activo sintético"
    : state.category === "Todas" ? "Valor ilustrativo · escenario completo" : "Subtotal ilustrativo · filtro aplicado";

  elements.totalLabel.textContent = label;
  elements.totalValue.textContent = formatCurrency(total);
  elements.totalChange.textContent = formatChange(yearlyReturn);
  elements.totalChange.className = yearlyReturn < 0 ? "negative-change" : "positive-change";
  elements.totalCaption.textContent = caption;
  elements.dailyChange.textContent = `${dailyValue < 0 ? "−" : "+"}${formatCurrency(Math.abs(dailyValue))}`;
  elements.dailyChange.className = dailyValue < 0 ? "negative-text" : "positive-text";
  elements.visibleCount.innerHTML = `${visibleAssets().length} <span class="stat-unit">${visibleAssets().length === 1 ? "activo" : "activos"}</span>`;
  elements.visibleValue.textContent = `${formatCurrency(sumValue(visibleAssets()))} en vista`;
}

function renderChart() {
  const selected = selectedAssets();
  const total = sumValue(selected);
  const change = weightedReturn(selected, state.period);
  const start = total / (1 + change);
  const periodData = periods[state.period];
  const values = periodData.shape.map((progress, index) => {
    const curvature = Math.sin((index / (periodData.shape.length - 1)) * Math.PI) * change * 0.035;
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
  const coords = values.map((value, index) => [x(index), y(value)]);
  const line = coords.map(([xPoint, yPoint], index) => `${index ? "L" : "M"}${xPoint.toFixed(1)} ${yPoint.toFixed(1)}`).join(" ");
  const area = `${line} L${chart.right} ${chart.bottom} L${chart.left} ${chart.bottom} Z`;
  const steps = 4;
  const yLabels = Array.from({ length: steps + 1 }, (_, index) => {
    const value = max - (index / steps) * (max - min);
    const yPoint = chart.top + (index / steps) * (chart.bottom - chart.top) + 4;
    return `<text x="0" y="${yPoint.toFixed(1)}">${compactMillions.format(value / 1_000_000)}M</text>`;
  }).join("");
  const xLabels = periodData.labels.map((label, index) => {
    const xPoint = chart.left + (index / (periodData.labels.length - 1)) * (chart.right - chart.left);
    return `<text x="${xPoint.toFixed(1)}" y="243">${label}</text>`;
  }).join("");
  const targetAsset = state.selectedId ? assets.find((asset) => asset.id === state.selectedId) : null;
  const title = targetAsset ? `Rendimiento sintético de ${targetAsset.name}` : state.category === "Todas" ? "Rendimiento de cartera" : `Rendimiento · ${state.category}`;
  const subject = targetAsset ? targetAsset.name : state.category === "Todas" ? "la cartera" : `la clase ${state.category}`;
  const periodLabel = periodData.title;

  elements.chartArea.setAttribute("d", area);
  elements.chartLine.setAttribute("d", line);
  elements.chartEndpoint.setAttribute("cx", String(coords[coords.length - 1][0]));
  elements.chartEndpoint.setAttribute("cy", String(coords[coords.length - 1][1]));
  elements.chartYLabels.innerHTML = yLabels;
  elements.chartXLabels.innerHTML = xLabels;
  elements.chartReturn.textContent = formatChange(change);
  elements.chartReturn.className = change < 0 ? "chart-return negative-text" : "chart-return";
  elements.performanceTitle.textContent = title;
  elements.performanceSubtitle.textContent = `Evolución simulada · ${periodLabel}`;
  elements.chartFootnote.textContent = `Serie ilustrativa · ${subject} · sin datos de mercado reales.`;
  elements.chartDescription.textContent = `${title}: variación sintética de ${formatChange(change)} durante ${periodLabel}; valor final ${formatCurrency(total)}.`;
}

function renderAllocation() {
  const grouped = classes.slice(1).map((category) => ({
    category,
    value: assets.filter((asset) => asset.category === category).reduce((sum, asset) => sum + asset.value, 0),
  })).filter((group) => group.value > 0);
  const total = grouped.reduce((sum, group) => sum + group.value, 0);
  const circumference = 2 * Math.PI * 46;
  let offset = 0;
  elements.allocationSegments.innerHTML = grouped.map((group) => {
    const length = (group.value / total) * circumference;
    const segment = `<circle class="donut-segment" cx="60" cy="60" r="46" stroke="${categoryColors[group.category]}" stroke-dasharray="${length.toFixed(2)} ${(circumference - length).toFixed(2)}" stroke-dashoffset="${(-offset).toFixed(2)}"/>`;
    offset += length;
    return segment;
  }).join("");
  elements.allocationCount.textContent = String(assets.length);
  elements.allocationDescription.textContent = grouped.map((group) => `${group.category}: ${ratioPercent.format(group.value / total)}`).join("; ");
  elements.allocationLegend.innerHTML = grouped.map((group) => `
    <button class="legend-button" type="button" data-category="${group.category}" aria-label="Filtrar por ${group.category}, ${ratioPercent.format(group.value / total)} de la cartera">
      <span class="legend-swatch" style="background:${categoryColors[group.category]}" aria-hidden="true"></span>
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
  const allValue = sumValue(assets);
  elements.positionsSummary.textContent = `${list.length} ${list.length === 1 ? "activo" : "activos"} · ${formatCurrency(sumValue(list))}`;
  elements.tableStatus.textContent = `Mostrando ${list.length} ${list.length === 1 ? "activo" : "activos"} · datos sintéticos`;
  elements.emptyState.hidden = list.length > 0;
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
  const rows = [["Activo", "Clase", "Unidades", "Valor ilustrativo (ARS)", "Rendimiento sintético 1A"]];
  for (const asset of visibleAssets()) {
    rows.push([asset.name, asset.description, asset.units, asset.value, `${(asset.returns["1A"] * 100).toFixed(1)}%`]);
  }
  const csv = `\uFEFF${rows.map((row) => row.map((field) => `"${String(field).replaceAll('"', '""')}"`).join(";")).join("\r\n")}`;
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "hackiol-posiciones-demo.csv";
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

const tradeForm = document.querySelector("#trade-form");
const tradeSymbol = document.querySelector("#trade-symbol");
const tradeQuantity = document.querySelector("#trade-quantity");
const tradePrice = document.querySelector("#trade-price");
const tradePreview = document.querySelector("#trade-preview");
let tradePreviewHasRun = false;

function assetUnitPrice(asset) {
  return asset.value / asset.units;
}

function updateTradePrice() {
  const asset = assets.find((item) => item.id === tradeSymbol.value);
  if (asset) tradePrice.textContent = formatCurrency(assetUnitPrice(asset));
}

function renderTradePlaceholder(message = "Completa el ticket y genera una vista previa.") {
  tradePreview.replaceChildren();
  const placeholder = document.createElement("span");
  placeholder.className = "preview-placeholder";
  placeholder.textContent = message;
  const safety = document.createElement("strong");
  safety.className = "preview-safety";
  safety.textContent = "Esta acción nunca ejecuta una operación.";
  tradePreview.append(placeholder, safety);
}

function renderTradePreview(event) {
  event.preventDefault();
  const data = new FormData(tradeForm);
  const asset = assets.find((item) => item.id === data.get("symbol"));
  const quantity = Number(data.get("quantity"));
  if (!asset || !Number.isFinite(quantity) || quantity <= 0) return;

  const side = data.get("side");
  const total = assetUnitPrice(asset) * quantity;
  tradePreview.replaceChildren();
  const summary = document.createElement("p");
  summary.className = "preview-order-summary";
  summary.textContent = `${side === "venta" ? "Venta simulada" : "Compra simulada"} · ${quantity} ${quantity === 1 ? "unidad" : "unidades"} de ${asset.name}`;
  const totalLine = document.createElement("div");
  totalLine.className = "preview-total-line";
  const label = document.createElement("span");
  label.textContent = "Importe estimado";
  const value = document.createElement("strong");
  value.textContent = formatCurrency(total);
  totalLine.append(label, value);
  const note = document.createElement("strong");
  note.className = "preview-safety";
  note.textContent = "Simulación local · no se envió ninguna orden.";
  tradePreview.append(summary, totalLine, note);
  tradePreviewHasRun = true;
}

tradeForm.addEventListener("submit", renderTradePreview);
tradeForm.addEventListener("input", () => {
  updateTradePrice();
  if (tradePreviewHasRun) {
    tradePreviewHasRun = false;
    renderTradePlaceholder("El ticket cambió. Genera una nueva vista previa.");
  }
});
tradeForm.addEventListener("reset", () => {
  window.setTimeout(() => {
    tradePreviewHasRun = false;
    updateTradePrice();
    renderTradePlaceholder();
  });
});
assets.forEach((asset) => {
  const option = document.createElement("option");
  option.value = asset.id;
  option.textContent = `${asset.name} · ${asset.description}`;
  tradeSymbol.append(option);
});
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
  syncRangeOutput(mcRuns, document.querySelector("#mc-runs-output"), (value) => value, (value) => `${value} escenarios sintéticos`);
}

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
    return `<text x="0" y="${yPoint.toFixed(1)}">${compactMillions.format(value / 1_000_000)}M</text>`;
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
}

monteCarloForm.addEventListener("input", syncMonteCarloControls);
monteCarloForm.addEventListener("change", syncMonteCarloControls);
monteCarloForm.addEventListener("submit", renderMonteCarlo);
syncMonteCarloControls();
renderMonteCarlo();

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

function appendChatMessage(message, type) {
  const item = document.createElement("li");
  item.className = `chat-message ${type === "user" ? "user-message" : "assistant-message"}`;
  const label = document.createElement("span");
  label.className = "message-label";
  label.textContent = type === "user" ? "Tú" : "Asistente de demostración";
  const content = document.createElement("p");
  content.textContent = message;
  item.append(label, content);
  chatLog.append(item);
  item.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

assistantForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const message = assistantInput.value.trim();
  if (!message) return;
  appendChatMessage(message, "user");
  appendChatMessage(assistantReply(message), "assistant");
  assistantInput.value = "";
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
    return `<text x="0" y="${yPoint.toFixed(1)}">${compactMillions.format(value / 1_000_000)}M</text>`;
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
  document.querySelector("#research-context").textContent =
    `${f.sector || q.exchange} · P/E: ${f.trailing_pe || "—"} · RSI(14): ${ind.rsi_14} · MACD: ${ind.macd} · Señal: ${ind.quant_signal}.`;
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

assets.forEach((asset) => {
  const option = document.createElement("option");
  option.value = asset.name;
  option.label = `${asset.description} · símbolo de demostración`;
  researchSymbols.append(option);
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
researchQuery.addEventListener("input", () => {
  researchQuery.removeAttribute("aria-invalid");
  researchStatus.textContent = "";
});
renderResearch(assets.find((asset) => asset.name === researchQuery.value));
if (window.location.protocol.startsWith("http")) {
  fetch(`/api/stocks/quote/${encodeURIComponent(researchQuery.value)}`)
    .then((res) => (res.ok ? res.json() : null))
    .then((data) => { if (data && data.quote) renderLiveResearch(data.quote); })
    .catch(() => {});
}
document.querySelector("#positive-breadth").textContent = `${assets.filter((asset) => asset.returns["1A"] > 0).length} de ${assets.length}`;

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

function updateNavigation() {
  const sections = [...document.querySelectorAll("main [id]")].filter((section) => section.matches("section[id]"));
  const links = [...document.querySelectorAll(".primary-nav a, .mobile-nav a")];
  const observer = new IntersectionObserver((entries) => {
    const active = entries.filter((entry) => entry.isIntersecting).sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0];
    if (!active) return;
    links.forEach((link) => {
      if (link.hash === `#${active.target.id}`) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
  }, { rootMargin: "-18% 0px -70% 0px", threshold: [0, .1, .35, .65] });
  sections.forEach((section) => observer.observe(section));
  document.querySelectorAll(".mobile-more a").forEach((link) => {
    link.addEventListener("click", () => {
      link.closest("details").open = false;
    });
  });
}

render();
updateNavigation();
