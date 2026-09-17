const byId = (id) => document.getElementById(id);
const state = { signals: [], logs: new Set(), chart: null, retry: 1500, socket: null };

const setText = (id, value) => {
  const element = byId(id);
  if (element) element.textContent = value;
};

const formatPrice = (value) => {
  const number = Number(value);
  if (!Number.isFinite(number)) return "—";
  if (Math.abs(number) >= 1000) return number.toLocaleString(undefined, { maximumFractionDigits: 2 });
  if (Math.abs(number) >= 1) return number.toLocaleString(undefined, { maximumFractionDigits: 4 });
  return number.toLocaleString(undefined, { maximumSignificantDigits: 7 });
};

function updateSessions() {
  const hour = new Date().getUTCHours();
  [["asia", 0, 9], ["london", 7, 10], ["new-york", 12, 15]].forEach(([id, start, end]) => {
    byId(id)?.classList.toggle("active", hour >= start && hour < end);
  });
}

function renderMetrics(metrics = {}) {
  setText("win-rate", metrics.win_rate != null ? `${(Number(metrics.win_rate) * 100).toFixed(2)}%` : "—");
  setText("profit-factor", metrics.profit_factor ?? "—");
  setText("total-trades", metrics.total_trades ?? "—");
  setText("net-profit", metrics.net_profit != null ? Number(metrics.net_profit).toFixed(2) : "—");
  setText("max-dd", metrics.max_drawdown_pct != null ? `${Number(metrics.max_drawdown_pct).toFixed(2)}%` : "—");
}

function renderTicker(items = []) {
  const host = byId("ticker-track");
  if (!host || !items.length) return;
  const cards = items.map((item) => {
    const change = Number(item.change_24h);
    const direction = Number.isFinite(change) ? (change >= 0 ? "up" : "down") : "";
    const changeText = Number.isFinite(change) ? `${change >= 0 ? "+" : ""}${change.toFixed(2)}%` : item.status;
    return `<button class="ticker-card ${direction}" data-symbol="${item.symbol}" type="button"><b>${item.symbol}</b><span>${formatPrice(item.price)}</span><small>${changeText || "Warming up"}</small></button>`;
  }).join("");
  host.innerHTML = cards + cards;
}

function renderSignals(items = []) {
  state.signals = items;
  const host = byId("signal-stream");
  if (!host || !items.length) return;
  const ordered = items.slice().reverse();
  host.innerHTML = ordered.map((signal, index) => {
    const fvg = signal.fvg_bottom != null && signal.fvg_top != null ? `${formatPrice(signal.fvg_bottom)}–${formatPrice(signal.fvg_top)}` : "Pending";
    return `<article class="signal-card ${signal.side === "SELL" ? "sell" : ""}" data-index="${index}"><div class="signal-top"><b>${signal.symbol} · ${signal.side}</b><small>${signal.status || "PENDING"} · ${signal.timeframe || "15m"}</small></div><div class="pills"><span class="pill">Entry ${formatPrice(signal.entry_price)}</span><span class="pill danger">SL ${formatPrice(signal.stop_loss)}</span><span class="pill success">TP ${formatPrice(signal.take_profit)}</span><span class="pill">R:R ${Number(signal.risk_reward_ratio || 0).toFixed(2)}</span></div><div class="ict-line"><span>${signal.sweep_type || "Sweep"} @ ${formatPrice(signal.sweep_level)}</span><span>MSS ${signal.mss_direction || "—"}</span><span>FVG ${fvg}</span></div></article>`;
  }).join("");
}

function appendLogs(items = []) {
  const host = byId("scanner-logs");
  if (!host) return;
  items.forEach((item) => {
    const key = `${item.available_at}|${item.symbol}|${item.message}`;
    if (state.logs.has(key)) return;
    state.logs.add(key);
    if (host.querySelector(".empty")) host.innerHTML = "";
    const message = String(item.message || "").toLowerCase();
    const type = message.includes("signal") ? "signal" : message.includes("sweep") ? "sweep" : message.includes("error") || message.includes("fail") ? "error" : "info";
    const row = document.createElement("div");
    row.className = `log-line ${type}`;
    row.dataset.type = type;
    row.textContent = `[${type.toUpperCase()}] ${item.symbol || "SYSTEM"} — ${item.message}`;
    host.appendChild(row);
  });
  host.scrollTop = host.scrollHeight;
}

function renderDiagnostics(diagnostics = {}) {
  [["diag-candles", "closed_candles"], ["diag-symbols", "symbols_with_data"], ["diag-swings", "swings"], ["diag-sweeps", "sweeps"], ["diag-mss", "mss"], ["diag-fvgs", "fvgs"]].forEach(([id, key]) => setText(id, diagnostics[key] ?? 0));
}

function renderSweeps(items = []) {
  const host = byId("sweep-grid");
  if (!host || !items.length) return;
  host.innerHTML = items.slice().reverse().map((item) => `<button class="sweep-card" data-symbol="${item.symbol}" type="button"><b>${item.symbol}</b><p>${item.type}</p><small>${formatPrice(item.level)}</small></button>`).join("");
}

function hydrate(payload) {
  if (payload.type === "INIT_STATE") {
    setText("active-symbols", `${payload.active_symbols_count} symbols active`);
    renderMetrics(payload.metrics);
    return;
  }
  const status = payload.status || {};
  setText("active-symbols", `${(status.symbols || []).length} symbols active`);
  setText("raw-messages", status.raw_message_count ?? 0);
  renderMetrics(payload.metrics);
  renderDiagnostics(status.diagnostics);
  const seconds = payload.countdown_seconds || 0;
  setText("countdown", `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`);
  renderTicker(payload.tickers);
  renderSignals(payload.signals);
  appendLogs(payload.logs);
  renderSweeps(payload.recent_sweeps);
}

function connect() {
  if (state.socket && [WebSocket.OPEN, WebSocket.CONNECTING].includes(state.socket.readyState)) return;
  const protocol = location.protocol === "https:" ? "wss" : "ws";
  const socket = new WebSocket(`${protocol}://${location.host}/ws/live`);
  state.socket = socket;
  socket.onopen = () => { state.retry = 1500; byId("connection")?.classList.add("online"); setText("connection", "● Online"); };
  socket.onmessage = (event) => { try { hydrate(JSON.parse(event.data)); } catch (error) { console.error("Dashboard render error", error); } };
  socket.onclose = () => {
    if (state.socket !== socket) return;
    state.socket = null;
    byId("connection")?.classList.remove("online");
    setText("connection", "● Offline");
    const delay = state.retry;
    state.retry = Math.min(state.retry * 1.6, 5000);
    window.setTimeout(connect, delay);
  };
  socket.onerror = () => socket.close();
}

function addPriceLine(series, price, title, color) {
  const value = Number(price);
  if (Number.isFinite(value) && value > 0) series.createPriceLine({ price: value, color, lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title });
}

async function openDrawer(signal) {
  const drawer = byId("signal-drawer");
  const backdrop = byId("drawer-backdrop");
  if (!drawer || !backdrop || !signal?.symbol) return;
  drawer.classList.add("open");
  backdrop.classList.add("open");
  const interval = signal.timeframe || "15m";
  setText("drawer-title", `${signal.symbol} ${signal.side || "WATCH"} · ${interval}`);
  const fvgRange = signal.fvg_bottom != null && signal.fvg_top != null ? `${formatPrice(signal.fvg_bottom)} – ${formatPrice(signal.fvg_top)}` : "Not attached";
  const details = byId("drawer-details");
  if (details) details.innerHTML = [["Liquidity sweep", `${signal.sweep_type || "—"} · ${formatPrice(signal.sweep_level)}`], ["Sweep confirmed", signal.sweep_confirmed_at || "—"], ["MSS confirmation", `${signal.mss_direction || "—"} · ${signal.mss_confirmed_at || "—"}`], ["FVG range", fvgRange], ["Entry", formatPrice(signal.entry_price)], ["Stop loss", formatPrice(signal.stop_loss)], ["Take profit", formatPrice(signal.take_profit)], ["Risk / reward", signal.risk_reward_ratio ?? "—"]].map(([key, value]) => `<div class="detail-item"><span>${key}</span><b>${value}</b></div>`).join("");

  const host = byId("chart");
  if (!host || !window.LightweightCharts) return;
  host.innerHTML = "";
  if (state.chart) { try { state.chart.remove(); } catch (_) {} }
  const data = await fetch(`/api/klines/${encodeURIComponent(signal.symbol)}?interval=${encodeURIComponent(interval)}&limit=150`).then((response) => response.json()).catch(() => []);
  state.chart = LightweightCharts.createChart(host, { width: host.clientWidth, height: host.clientHeight, layout: { background: { color: "#070c17" }, textColor: "#8997ad" }, grid: { vertLines: { color: "#ffffff08" }, horzLines: { color: "#ffffff08" } }, timeScale: { timeVisible: true, secondsVisible: false } });
  const options = { upColor: "#2ee6a6", downColor: "#ff627d", borderVisible: false, wickUpColor: "#2ee6a6", wickDownColor: "#ff627d" };
  const series = state.chart.addCandlestickSeries ? state.chart.addCandlestickSeries(options) : state.chart.addSeries(LightweightCharts.CandlestickSeries, options);
  series.setData(data);
  addPriceLine(series, signal.entry_price, "ENTRY", "#42d6ff");
  addPriceLine(series, signal.stop_loss, "SL", "#ff627d");
  addPriceLine(series, signal.take_profit, "TP", "#2ee6a6");
  addPriceLine(series, signal.sweep_level, "SWEEP", "#f6c85f");
  addPriceLine(series, signal.fvg_bottom, "FVG LOW", "#a78bfa");
  addPriceLine(series, signal.fvg_top, "FVG HIGH", "#a78bfa");
  state.chart.timeScale().fitContent();
}

function closeDrawer() { byId("signal-drawer")?.classList.remove("open"); byId("drawer-backdrop")?.classList.remove("open"); }

document.addEventListener("DOMContentLoaded", () => {
  updateSessions();
  window.setInterval(updateSessions, 30000);
  Promise.all([fetch("/api/status").then((response) => response.json()), fetch("/api/metrics").then((response) => response.json()), fetch("/api/signals").then((response) => response.json())]).then(([status, metrics, signals]) => {
    setText("active-symbols", `${(status.symbols || []).length} symbols active`);
    setText("raw-messages", status.raw_message_count ?? 0);
    renderDiagnostics(status.diagnostics);
    renderMetrics(metrics);
    renderSignals(signals);
  }).catch(console.error);
  connect();
  byId("drawer-close")?.addEventListener("click", closeDrawer);
  byId("drawer-backdrop")?.addEventListener("click", closeDrawer);
  byId("signal-stream")?.addEventListener("click", (event) => { const card = event.target.closest(".signal-card"); if (card) openDrawer(state.signals.slice().reverse()[Number(card.dataset.index)]); });
  byId("ticker-track")?.addEventListener("click", (event) => { const card = event.target.closest(".ticker-card"); if (card) openDrawer({ symbol: card.dataset.symbol, side: "WATCH", timeframe: "15m" }); });
  byId("sweep-grid")?.addEventListener("click", (event) => { const card = event.target.closest(".sweep-card"); if (card) openDrawer({ symbol: card.dataset.symbol, side: "WATCH", timeframe: "15m" }); });
  document.querySelectorAll(".filters button").forEach((button) => button.addEventListener("click", () => {
    document.querySelectorAll(".filters button").forEach((item) => item.classList.remove("selected"));
    button.classList.add("selected");
    document.querySelectorAll(".log-line").forEach((line) => { line.hidden = button.dataset.filter !== "all" && line.dataset.type !== button.dataset.filter; });
  }));
});
