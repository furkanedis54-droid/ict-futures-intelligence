const byId = (id) => document.getElementById(id);
const state = { signals: [], logs: new Set(), chart: null, retry: 1500, socket: null, tickerSignature: "", prices: {} };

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
  if (!host || !Array.isArray(items) || !items.length) return;
  items.forEach((item) => { if (item.price != null) state.prices[item.symbol] = Number(item.price); });
  const signature = items.map((item) => `${item.symbol}:${item.price}:${item.change_24h}:${item.status}`).join("|");
  if (signature === state.tickerSignature) return;
  state.tickerSignature = signature;
  const cards = items.map((item) => {
    const change = Number(item.change_24h);
    const direction = Number.isFinite(change) ? (change >= 0 ? "up" : "down") : "";
    const changeText = Number.isFinite(change) ? `${change >= 0 ? "+" : ""}${change.toFixed(2)}%` : item.status;
    return `<button class="ticker-card ${direction}" data-symbol="${item.symbol}" type="button"><b>${item.symbol}</b><span>${formatPrice(item.price)}</span><small>${changeText || "Warming up"}</small></button>`;
  }).join("");
  host.innerHTML = cards + cards;
  host.style.animationDuration = `${Math.max(120, items.length * 4)}s`;
}

function renderSignals(items = []) {
  state.signals = items;
  const host = byId("signal-stream");
  if (!host || !items.length) return;
  const ordered = items.slice().reverse();
  host.innerHTML = ordered.map((signal, index) => {
    const fvg = signal.fvg_bottom != null && signal.fvg_top != null ? `${formatPrice(signal.fvg_bottom)}–${formatPrice(signal.fvg_top)}` : "Pending";
    const delivery = signal.notification_status || "UNKNOWN";
    const price = state.prices[signal.symbol];
    const start = Number(signal.entry_price), target = Number(signal.take_profit);
    const progress = Number.isFinite(price) && Number.isFinite(start) && Number.isFinite(target) && target !== start ? Math.max(0, Math.min(100, ((price - start) / (target - start)) * 100)) : 0;
    return `<article class="signal-card ${signal.side === "SELL" ? "sell" : ""}" data-index="${index}"><div class="signal-top"><b>${signal.symbol} · ${signal.side}</b><small>${signal.status || "PENDING"} · ${signal.timeframe || "15m"}</small></div><div class="pills"><span class="pill">Entry ${formatPrice(signal.entry_price)}</span><span class="pill danger">SL ${formatPrice(signal.stop_loss)}</span><span class="pill success">TP ${formatPrice(signal.take_profit)}</span><span class="pill">R:R ${Number(signal.risk_reward_ratio || 0).toFixed(2)}</span><span class="pill delivery ${delivery.toLowerCase()}">Telegram ${delivery}</span></div><div class="signal-progress"><i style="width:${progress}%"></i></div><div class="ict-line"><span>${signal.sweep_type || "Sweep"} @ ${formatPrice(signal.sweep_level)}</span><span>MSS ${signal.mss_direction || "—"}</span><span>FVG ${fvg}</span></div></article>`;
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

function renderFallbackChart(host, data, levels = []) {
  if (!data.length) {
    host.innerHTML = '<div class="chart-message">No closed candle data available for this market.</div>';
    return;
  }
  const width = Math.max(host.clientWidth, 560), height = Math.max(host.clientHeight, 360);
  const visible = data.slice(-100);
  const prices = visible.flatMap((bar) => [Number(bar.high), Number(bar.low)]).filter(Number.isFinite);
  levels.forEach((level) => { const value = Number(level.price); if (Number.isFinite(value)) prices.push(value); });
  const min = Math.min(...prices), max = Math.max(...prices), range = max - min || 1;
  const xStep = width / visible.length, y = (price) => 18 + ((max - price) / range) * (height - 36);
  const candles = visible.map((bar, index) => {
    const x = index * xStep + xStep / 2, open = y(Number(bar.open)), close = y(Number(bar.close));
    const high = y(Number(bar.high)), low = y(Number(bar.low)), color = Number(bar.close) >= Number(bar.open) ? "#2ee6a6" : "#ff627d";
    return `<line x1="${x}" y1="${high}" x2="${x}" y2="${low}" stroke="${color}"/><rect x="${x - Math.max(1, xStep * .28)}" y="${Math.min(open, close)}" width="${Math.max(2, xStep * .56)}" height="${Math.max(1, Math.abs(close - open))}" fill="${color}"/>`;
  }).join("");
  const lines = levels.filter((level) => Number(level.price) > 0).map((level) => `<g><line x1="0" y1="${y(Number(level.price))}" x2="${width}" y2="${y(Number(level.price))}" stroke="${level.color}" stroke-dasharray="6 5" opacity=".8"/><text x="8" y="${y(Number(level.price)) - 4}" fill="${level.color}" font-size="10">${level.title}</text></g>`).join("");
  host.innerHTML = `<svg class="fallback-chart" viewBox="0 0 ${width} ${height}" preserveAspectRatio="none">${candles}${lines}</svg>`;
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
  if (!host) return;
  host.innerHTML = '<div class="chart-message">Loading closed 15m candles…</div>';
  if (state.chart) { try { state.chart.remove(); } catch (_) {} }
  const data = await fetch(`/api/klines/${encodeURIComponent(signal.symbol)}?interval=${encodeURIComponent(interval)}&limit=150`).then((response) => response.json()).catch(() => []);
  const levels = [
    { price: signal.entry_price, title: "ENTRY", color: "#42d6ff" },
    { price: signal.stop_loss, title: "SL", color: "#ff627d" },
    { price: signal.take_profit, title: "TP", color: "#2ee6a6" },
    { price: signal.sweep_level, title: "SWEEP", color: "#f6c85f" },
    { price: signal.fvg_bottom, title: "FVG LOW", color: "#a78bfa" },
    { price: signal.fvg_top, title: "FVG HIGH", color: "#a78bfa" },
  ];
  if (!window.LightweightCharts) {
    renderFallbackChart(host, data, levels);
    return;
  }
  host.innerHTML = "";
  try {
    state.chart = LightweightCharts.createChart(host, { width: host.clientWidth, height: host.clientHeight, layout: { background: { color: "#070c17" }, textColor: "#8997ad" }, grid: { vertLines: { color: "#ffffff08" }, horzLines: { color: "#ffffff08" } }, timeScale: { timeVisible: true, secondsVisible: false } });
    const options = { upColor: "#2ee6a6", downColor: "#ff627d", borderVisible: false, wickUpColor: "#2ee6a6", wickDownColor: "#ff627d" };
    const series = state.chart.addCandlestickSeries ? state.chart.addCandlestickSeries(options) : state.chart.addSeries(LightweightCharts.CandlestickSeries, options);
    series.setData(data);
    levels.forEach((level) => addPriceLine(series, level.price, level.title, level.color));
    state.chart.timeScale().fitContent();
  } catch (error) {
    console.warn("Lightweight Charts unavailable, using local renderer", error);
    state.chart = null;
    renderFallbackChart(host, data, levels);
  }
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
