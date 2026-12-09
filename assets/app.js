"use strict";

/* Asset Allocation Terminal — static dashboard.
   Data sources (same repository, updated weekly by src/weekly_update.py):
   - results/weekly_allocations.json
   - results/weekly_allocations_history.csv
   - results/model_comparison_metrics.csv
   - results/simulation_{static,model_3y,model_5y}.csv
   Charts are hand-rolled SVG: no external dependencies. */

const BLOCKS = [
  { ticker: "SWDA",  name: "Developed equity",        color: "#58a6ff" },
  { ticker: "EIMI",  name: "Emerging equity",         color: "#bc8cff" },
  { ticker: "AGGH",  name: "Global aggregate bonds",  color: "#3fb950" },
  { ticker: "AAA13", name: "Gov bonds 1-3y",     color: "#2dd4bf" },
  { ticker: "IBCI",  name: "Inflation-linked bonds",   color: "#79c0ff" },
  { ticker: "SGLD",  name: "Gold",                    color: "#e3b341" },
  { ticker: "CMOD",  name: "Commodities",             color: "#f0883e" },
  { ticker: "XEON",  name: "Overnight cash",      color: "#8b98a9" }
];
const STRATEGY_LABELS = {
  static: "Static moderate", minvar_3y: "Min variance 3y", minvar_5y: "Min variance 5y",
  risk_parity: "Risk parity", hrp: "HRP (projected)", target_vol_7p5: "Target vol 7.5%",
  bl_no_views: "BL no views", bl_views: "BL momentum views", ml_regime_bl: "ML regime BL"
};

const $ = (id) => document.getElementById(id);
const pct = (x, d = 1) => (x == null || isNaN(x)) ? "—" : (x * 100).toFixed(d) + "%";
const signedPct = (x, d = 2) => (x == null || isNaN(x)) ? "—" : (x >= 0 ? "+" : "") + (x * 100).toFixed(d) + "%";
const index100 = (x) => (x == null || isNaN(x)) ? "—" : Number(x).toFixed(1);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function parseCsv(text) {
  const lines = text.trim().split(/\r?\n/);
  const header = lines[0].split(",");
  return lines.slice(1).filter((l) => l.trim()).map((line) => {
    const cells = line.split(",");
    const row = {};
    header.forEach((h, i) => { row[h] = cells[i]; });
    return row;
  });
}

async function fetchText(path) {
  const res = await fetch(path, { cache: "no-cache" });
  if (!res.ok) throw new Error(path + " returned HTTP " + res.status);
  return res.text();
}

function showError(message) {
  const banner = $("error-banner");
  banner.hidden = false;
  banner.textContent = message;
}

/* ---------- header / KPIs / action panel ---------- */

function renderSnapshot(snap) {
  $("data-date").textContent = snap.data_date || "—";

  const probs = snap.regime_probabilities || {};
  const regime = Object.entries(probs).sort((a, b) => b[1] - a[1])[0];
  const badge = $("regime-badge");
  if (regime) {
    badge.textContent = regime[0] + " " + pct(regime[1], 0);
    badge.className = "badge " + regime[0];
  }

  const fresh = $("freshness");
  if (snap.data_date) {
    const days = Math.floor((Date.now() - new Date(snap.data_date + "T00:00:00Z")) / 86400000);
    if (days <= 10) { fresh.textContent = days + "d old · fresh"; fresh.className = "mono fresh-ok"; }
    else if (days <= 21) { fresh.textContent = days + "d old · stale"; fresh.className = "mono fresh-stale"; }
    else { fresh.textContent = days + "d old · outdated"; fresh.className = "mono fresh-old"; }
  }

  const w = snap.target_weights || {};
  $("kpi-equity").textContent = pct(snap.equity_weight);
  $("kpi-defensive").textContent = pct((w.AGGH || 0) + (w.AAA13 || 0) + (w.XEON || 0));
  $("kpi-vol").textContent = pct(snap.ex_ante_annual_volatility);
  $("kpi-stress").textContent = pct(snap.stress_probability, 0);

  const g = snap.trading_guidance || {};
  $("act-contribution").textContent = g.contributions_accumulated != null
    ? Number(g.contributions_accumulated).toFixed(1) + " monthly" : "—";
  $("act-cash").textContent = pct(g.suggested_purchase_share_of_accumulated_cash);
  $("act-buy").textContent = g.suggested_purchase_block
    ? g.suggested_purchase_block + " · " +
      pct(g.suggested_purchase_share_of_accumulated_cash) + " of cash" : "—";
  $("act-fee").textContent = pct(g.commission_share_of_trade, 2) + " of trade";
  $("act-note").textContent =
    (g.cadence ? "Cadence: " + g.cadence + ". " : "") +
    (g.note ? g.note + " " : "") +
    (g.cost_schedule_assumption ? "Cost assumption: " + g.cost_schedule_assumption + "." : "");
  if (g.economical === false) {
    const warn = $("act-warning");
    warn.hidden = false;
    warn.textContent = "Warning: the estimated commission is a large share of this trade. Accumulating more cash before trading is likely cheaper.";
  }
}

/* ---------- donut + weights table ---------- */

function renderDonut(snap) {
  const w = snap.target_weights || {};
  const r = 78, c = 2 * Math.PI * r;
  let offset = 0, circles = "";
  for (const b of BLOCKS) {
    const share = w[b.ticker] || 0;
    if (share <= 0) continue;
    circles += `<circle cx="100" cy="100" r="${r}" fill="none" stroke="${b.color}" stroke-width="30"
      stroke-dasharray="${(share * c).toFixed(2)} ${c.toFixed(2)}"
      stroke-dashoffset="${(-offset * c).toFixed(2)}" transform="rotate(-90 100 100)">
      <title>${b.ticker} ${pct(share)}</title></circle>`;
    offset += share;
  }
  $("donut").innerHTML =
    `<svg viewBox="0 0 200 200" width="200" height="200" aria-hidden="true">${circles}
     <text x="100" y="96" text-anchor="middle" fill="#e6edf3" font-size="17" font-family="monospace">${pct(snap.equity_weight, 0)}</text>
     <text x="100" y="114" text-anchor="middle" fill="#8b98a9" font-size="10.5">EQUITY</text></svg>`;
  $("donut-legend").innerHTML = BLOCKS.map((b) =>
    `<li><span class="swatch" style="background:${b.color}"></span>${b.ticker}
     <span class="mono">${pct(w[b.ticker])}</span></li>`).join("");
}

function renderWeightsTable(snap) {
  const w = snap.target_weights || {}, a = snap.anchor_weights || {}, d = snap.deviation_from_anchor || {};
  const maxDev = Math.max(0.02, ...BLOCKS.map((b) => Math.abs(d[b.ticker] || 0)));
  $("weights-table").querySelector("tbody").innerHTML = BLOCKS.map((b) => {
    const dev = d[b.ticker] || 0;
    const width = Math.abs(dev) / maxDev * 50;
    const left = dev >= 0 ? 50 : 50 - width;
    const color = dev >= 0 ? "var(--green)" : "var(--red)";
    return `<tr>
      <td class="mono"><span class="swatch" style="background:${b.color};display:inline-block;margin-right:6px"></span>${b.ticker}</td>
      <td>${b.name}</td>
      <td class="num">${pct(w[b.ticker])}</td>
      <td class="num">${pct(a[b.ticker])}</td>
      <td class="num ${dev >= 0 ? "pos" : "neg"}">${signedPct(dev)}</td>
      <td class="tilt-cell"><div class="tilt-track"><span class="tilt-zero"></span>
        <span class="tilt-bar" style="left:${left}%;width:${width}%;background:${color}"></span></div></td>
    </tr>`;
  }).join("");
}

/* ---------- allocation history (stacked area) ---------- */

function renderHistory(rows) {
  const el = $("history-chart"), note = $("history-note");
  const data = rows.map((r) => ({
    date: r.data_date,
    stress: parseFloat(r.stress_probability),
    w: BLOCKS.map((b) => parseFloat(r["w_" + b.ticker]) || 0)
  })).filter((r) => r.date);
  if (!data.length) { note.textContent = "No allocation history available yet."; return; }

  const W = 1040, H = 300, padL = 44, padR = 10, padT = 12, padB = 30;
  const iw = W - padL - padR, ih = H - padT - padB;
  const x = (i) => padL + (data.length === 1 ? iw / 2 : i / (data.length - 1) * iw);
  const y = (v) => padT + (1 - v) * ih;

  let svg = "";
  for (const g of [0, 0.25, 0.5, 0.75, 1]) {
    svg += `<line class="grid-line" x1="${padL}" x2="${W - padR}" y1="${y(g)}" y2="${y(g)}"/>
            <text class="axis-label" x="${padL - 6}" y="${y(g) + 3}" text-anchor="end">${g * 100}%</text>`;
  }
  if (data.length === 1) {
    // Single snapshot: draw one stacked column instead of a fake area.
    let acc = 0;
    const bw = 90, bx = x(0) - bw / 2;
    BLOCKS.forEach((b, i) => {
      const v = data[0].w[i];
      svg += `<rect x="${bx}" y="${y(acc + v)}" width="${bw}" height="${Math.max(0, y(acc) - y(acc + v))}" fill="${b.color}" opacity="0.88">
        <title>${b.ticker} ${pct(v)}</title></rect>`;
      acc += v;
    });
    note.textContent = "Only one weekly snapshot so far (" + data[0].date +
      "). The stacked area history will build up as the weekly update accumulates rows. Stress probability: " +
      pct(data[0].stress, 0) + ".";
  } else {
    BLOCKS.forEach((b, bi) => {
      const top = data.map((r, i) => [x(i), y(r.w.slice(0, bi + 1).reduce((s, v) => s + v, 0))]);
      const bottom = data.map((r, i) => [x(i), y(r.w.slice(0, bi).reduce((s, v) => s + v, 0))]).reverse();
      const pts = top.concat(bottom).map((p) => p[0].toFixed(1) + "," + p[1].toFixed(1)).join(" ");
      svg += `<polygon points="${pts}" fill="${b.color}" opacity="0.85"><title>${b.ticker}</title></polygon>`;
    });
    note.textContent = data.length + " weekly snapshots, " + data[0].date + " to " +
      data[data.length - 1].date + ". Latest stress probability: " +
      pct(data[data.length - 1].stress, 0) + ".";
  }
  svg += `<text class="axis-label" x="${padL}" y="${H - 8}">${esc(data[0].date)}</text>
          <text class="axis-label" x="${W - padR}" y="${H - 8}" text-anchor="end">${esc(data[data.length - 1].date)}</text>`;
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="presentation">${svg}</svg>`;
}

/* ---------- diagnostics & views ---------- */

function renderDiagnostics(snap) {
  const model = snap.target_weights || {};
  const hrp = (snap.diagnostics || {}).hrp || {};
  const rp = (snap.diagnostics || {}).risk_parity || {};
  const maxW = Math.max(0.1, ...BLOCKS.flatMap((b) => [model[b.ticker] || 0, hrp[b.ticker] || 0, rp[b.ticker] || 0]));
  const bar = (label, value, color, opacity) =>
    `<div class="diag-bar"><span>${label}</span>
       <span class="diag-track"><span class="diag-fill" style="display:block;width:${(value / maxW * 100).toFixed(1)}%;background:${color};opacity:${opacity}"></span></span>
       <span class="mono">${pct(value)}</span></div>`;
  $("diagnostics").innerHTML = BLOCKS.map((b) =>
    `<div class="diag-row"><span class="mono">${b.ticker}</span><div class="diag-bars">
       ${bar("Model", model[b.ticker] || 0, b.color, 1)}
       ${bar("HRP", hrp[b.ticker] || 0, b.color, 0.55)}
       ${bar("Risk parity", rp[b.ticker] || 0, b.color, 0.3)}
     </div></div>`).join("");
}

function basketLabel(basket) {
  return Object.entries(basket || {})
    .map(([t, w]) => (w >= 0.995 ? t : t + " " + pct(w, 0))).join(" + ");
}

function renderViews(snap) {
  const views = snap.views || [];
  $("views-table").querySelector("tbody").innerHTML = views.map((v) =>
    `<tr><td class="mono">${v.view}</td>
       <td>${esc(basketLabel(v.long_basket))} <span class="note">vs</span> ${esc(basketLabel(v.short_basket))}</td>
       <td class="num ${v.q_annual >= 0 ? "pos" : "neg"}">${signedPct(v.q_annual)}</td>
       <td><span class="conf-track"><span class="conf-fill" style="width:${(v.confidence * 100).toFixed(0)}%"></span></span><span class="mono">${pct(v.confidence, 0)}</span></td>
     </tr>`).join("") ||
    `<tr><td colspan="4">No active views in the latest snapshot.</td></tr>`;
}

/* ---------- backtest curves & metrics ---------- */

function renderBacktest(series) {
  // series: [{label, color, points:[{date, value}]}]  (normalised index)
  const el = $("backtest-chart");
  const all = series.flatMap((s) => s.points.map((p) => p.value));
  if (!all.length) { el.innerHTML = "<p class='note'>Backtest curves unavailable.</p>"; return; }
  const W = 1040, H = 320, padL = 58, padR = 12, padT = 14, padB = 30;
  const iw = W - padL - padR, ih = H - padT - padB;
  const min = Math.min(...all) * 0.97, max = Math.max(...all) * 1.02;
  const dates = series[0].points.map((p) => p.date);
  const x = (i) => padL + i / (dates.length - 1) * iw;
  const y = (v) => padT + (1 - (v - min) / (max - min)) * ih;

  let svg = "";
  for (let i = 0; i <= 4; i++) {
    const v = min + (max - min) * i / 4;
    svg += `<line class="grid-line" x1="${padL}" x2="${W - padR}" y1="${y(v)}" y2="${y(v)}"/>
            <text class="axis-label" x="${padL - 6}" y="${y(v) + 3}" text-anchor="end">${v.toFixed(0)}</text>`;
  }
  for (const s of series) {
    const pts = s.points.map((p, i) => x(i).toFixed(1) + "," + y(p.value).toFixed(1)).join(" ");
    svg += `<polyline points="${pts}" fill="none" stroke="${s.color}" stroke-width="2"><title>${esc(s.label)}</title></polyline>`;
  }
  svg += `<text class="axis-label" x="${padL}" y="${H - 8}">${esc(dates[0])}</text>
          <text class="axis-label" x="${W - padR}" y="${H - 8}" text-anchor="end">${esc(dates[dates.length - 1])}</text>`;
  const legend = series.map((s, i) =>
    `<g transform="translate(${padL + i * 230},${padT + 4})">
       <rect width="14" height="4" y="-4" fill="${s.color}"></rect>
       <text class="axis-label" x="20" y="0" fill="#e6edf3">${esc(s.label)}</text></g>`).join("");
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="presentation">${svg}${legend}</svg>`;
}

function renderMetrics(rows) {
  $("metrics-table").querySelector("tbody").innerHTML = rows.map((r) =>
    `<tr><td>${esc(STRATEGY_LABELS[r.strategy] || r.strategy)}</td>
       <td class="num">${pct(parseFloat(r.ann_return_twr), 2)}</td>
       <td class="num">${pct(parseFloat(r.ann_vol), 2)}</td>
       <td class="num">${parseFloat(r.sharpe_vs_xeon).toFixed(2)}</td>
       <td class="num neg">${pct(parseFloat(r.max_drawdown))}</td>
       <td class="num">${index100(parseFloat(r.final_value_index))}</td>
       <td class="num">${pct(parseFloat(r.total_cost_share_of_contributed), 2)}</td></tr>`).join("");
}

/* ---------- boot ---------- */

async function boot() {
  const errors = [];
  let snap = null;
  try {
    snap = JSON.parse(await fetchText("results/weekly_allocations.json"));
    renderSnapshot(snap);
    renderDonut(snap);
    renderWeightsTable(snap);
    renderDiagnostics(snap);
    renderViews(snap);
  } catch (e) {
    errors.push("Could not load the weekly allocation snapshot (results/weekly_allocations.json). " +
      "Run python3 src/weekly_update.py to regenerate it. Detail: " + e.message);
  }

  try {
    renderHistory(parseCsv(await fetchText("results/weekly_allocations_history.csv")));
  } catch (e) {
    errors.push("Could not load allocation history. Detail: " + e.message);
  }

  try {
    renderMetrics(parseCsv(await fetchText("results/model_comparison_metrics.csv")));
  } catch (e) {
    errors.push("Could not load model comparison metrics. Detail: " + e.message);
  }

  try {
    const defs = [
      { label: "Static moderate", color: "#58a6ff", file: "results/simulation_static.csv" },
      { label: "Min variance 3y", color: "#3fb950", file: "results/simulation_model_3y.csv" },
      { label: "Min variance 5y", color: "#e3b341", file: "results/simulation_model_5y.csv" }
    ];
    const series = [];
    for (const d of defs) {
      const rows = parseCsv(await fetchText(d.file));
      series.push({
        label: d.label, color: d.color,
        points: rows.map((r) => ({ date: r[""], value: parseFloat(r.value_index) }))
          .filter((p) => p.date && !isNaN(p.value))
      });
    }
    renderBacktest(series);
  } catch (e) {
    errors.push("Could not load backtest curves. Detail: " + e.message);
  }

  if (errors.length) showError(errors.join(" "));
}

document.addEventListener("DOMContentLoaded", boot);
