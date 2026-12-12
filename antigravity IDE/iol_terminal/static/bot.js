const box = document.getElementById('bot-carteras');
const buttons = [...document.querySelectorAll('[data-bot-risk]')];
let plan = null;
let risk = 'bajo';

const e = (v) => String(v ?? '—').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const n = (v, d = 0) => (v == null ? '—' : Number(v).toLocaleString('es-AR', { maximumFractionDigits: d }));
const table = (head, rows) => `<div style="overflow-x:auto"><table style="width:100%;border-collapse:collapse;font-size:12px;margin-block:8px">
  <thead><tr>${head.map((h) => `<th style="text-align:left;padding:5px 8px;border-bottom:1px solid var(--border);color:var(--text-2)">${h}</th>`).join('')}</tr></thead>
  <tbody>${rows.map((r) => `<tr>${r.map((c) => `<td style="padding:5px 8px;border-bottom:1px solid var(--border)">${c}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;

function render() {
  const p = plan.perfiles[risk];
  const m = p.metricas;
  const o = p.fuera_de_muestra;
  box.innerHTML = `
    <p style="font-size:12px">${p.posiciones.length} activos + ${n(p.liquidez_pct)}% en caución · Salud Ghostfolio <strong>${e(p.salud.grade)} (${n(p.salud.score)}/100)</strong> · Máximo Sortino con límites de diversificación</p>
    ${table(['Medición', 'Sortino', 'Sharpe', 'Caída máxima', 'Retorno anual'], [
      ['2 años (optimizado sobre esos datos)', n(m.sortino, 2), n(m.sharpe, 2), `${n(m.max_drawdown_pct, 1)}%`, `${n(m.cagr_pct, 1)}%`],
      ['Fuera de muestra (último tercio)', n(o.sortino, 2), n(o.sharpe, 2), `${n(o.max_drawdown_pct, 1)}%`, `${n(o.cagr_pct, 1)}%`],
    ])}
    <p style="font-size:12px;color:var(--accent)">Fuera de muestra rindió ${n(o.total_return_pct, 1)}% contra ${n(o.benchmark_return_pct, 1)}% del S&amp;P 500 en pesos. No es una promesa de rendimiento ni asesoramiento financiero.</p>
    ${table(['Ticker', 'Peso', 'Cantidad', 'Precio ARS', 'Objetivo', 'Stop', 'Señal del bot'], p.posiciones.map((x) => [
      `<strong>${e(x.ticker)}</strong>`, `${n(x.peso_pct, 1)}%`, n(x.cantidad), n(x.precio_actual ?? x.precio_limite),
      n(x.objetivo_ars), n(x.stop_ars), `<strong>${e(x.senal)}</strong><br><span style="color:var(--text-2)">${e(x.motivo ?? '')}</span>`,
    ]))}
    <details style="font-size:12px"><summary>Cuándo compra y cuándo vende</summary><ul>${plan.reglas.map((r) => `<li>${e(r)}</li>`).join('')}</ul></details>
    <p style="font-size:11px;color:var(--text-2)">Plan del ${e(plan.generated_at)} · ${plan.fuente_precios ? `precios en vivo: ${e(plan.fuente_precios)}` : 'precios del momento del plan'} · el bot no envía órdenes.</p>`;
}

async function load() {
  try {
    const res = await fetch('/api/iol/bot');
    if (!res.ok) throw new Error(res.status);
    plan = await res.json();
    render();
  } catch {
    box.textContent = 'No se pudo cargar el plan del bot. Recargá la página para reintentar.';
  }
}

buttons.forEach((b) => b.addEventListener('click', () => {
  risk = b.dataset.botRisk;
  buttons.forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
  if (plan) render();
}));

new IntersectionObserver((entries, obs) => {
  if (entries.some((x) => x.isIntersecting)) { obs.disconnect(); load(); }
}).observe(box);
