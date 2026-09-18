const byId = (id) => document.getElementById(id);
const state = { signals: [], signalSignature: "", logs: new Set(), chart: null, retry: 1500, socket: null, tickerSignature: "", sweepSignature: "", prices: {}, selectedSignal: null, logFilter: "all", logQuery: "" };
const setText = (id, value) => { const element = byId(id); if (element) element.textContent = value; };
const escapeHtml = (value) => String(value ?? "").replace(/[&<>'"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;" }[char]));
const numeric = (value) => { const parsed = Number(value); return Number.isFinite(parsed) ? parsed : null; };

function formatPrice(value) {
  const number = numeric(value);
  if (number === null) return "—";
  if (Math.abs(number) >= 1000) return number.toLocaleString("en-US", { maximumFractionDigits: 2 });
  if (Math.abs(number) >= 1) return number.toLocaleString("en-US", { maximumFractionDigits: 4 });
  return number.toLocaleString("en-US", { maximumSignificantDigits: 7 });
}

const formatMoney = (value) => numeric(value) === null ? "—" : `${Number(value).toLocaleString("en-US", { maximumFractionDigits: 2 })} USDT`;
const formatTime = (value) => { const date = new Date(value); return Number.isNaN(date.getTime()) ? "--:--:--" : date.toLocaleTimeString("tr-TR", { hour12: false }); };

function updateSessions() {
  const hour = new Date().getUTCHours();
  [["asia", 0, 9], ["london", 7, 10], ["new-york", 12, 15]].forEach(([id, start, end]) => byId(id)?.classList.toggle("active", hour >= start && hour < end));
}

function renderMetrics(metrics = {}) {
  const trades = Number(metrics.total_trades || 0);
  setText("win-rate", trades && metrics.win_rate != null ? `${(Number(metrics.win_rate) * 100).toFixed(2)}%` : "—");
  setText("profit-factor", trades && metrics.profit_factor != null ? Number(metrics.profit_factor).toFixed(2) : "—");
  setText("total-trades", trades || "—");
  setText("net-profit", trades && metrics.net_profit != null ? Number(metrics.net_profit).toFixed(2) : "—");
  setText("max-dd", trades && metrics.max_drawdown_pct != null ? `${Number(metrics.max_drawdown_pct).toFixed(2)}%` : "—");
}

function renderTicker(items) {
  const host = byId("ticker-track");
  if (!host || !Array.isArray(items) || !items.length) return;
  items.forEach((item) => { if (item.price != null) state.prices[item.symbol] = Number(item.price); });
  const signature = items.map((item) => `${item.symbol}:${item.price}:${item.change_24h}:${item.status}`).join("|");
  if (signature === state.tickerSignature) return;
  state.tickerSignature = signature;
  const cards = items.map((item) => {
    const change = numeric(item.change_24h), direction = change === null ? "" : change >= 0 ? "up" : "down";
    const changeText = change === null ? (item.status || "Hazırlanıyor") : `${change >= 0 ? "+" : ""}${change.toFixed(2)}%`;
    return `<button class="ticker-card ${direction}" data-symbol="${escapeHtml(item.symbol)}" type="button"><b>${escapeHtml(item.display_symbol || item.symbol)}</b><span>${formatPrice(item.price)}</span><small>${escapeHtml(changeText)}</small></button>`;
  }).join("");
  host.innerHTML = cards + cards;
  host.style.animationDuration = `${Math.max(120, items.length * 4)}s`;
}

function renderSignals(items = []) {
  const host = byId("signal-stream");
  if (!host || !Array.isArray(items)) return;
  const ordered = items.slice().reverse();
  const signature = ordered.map((item) => `${item.symbol}:${item.created_at}:${item.status}:${item.notification_status}:${state.prices[item.symbol] ?? ""}`).join("|");
  state.signals = ordered;
  if (signature === state.signalSignature) return;
  state.signalSignature = signature;
  if (!ordered.length) return;
  host.innerHTML = ordered.map((signal, index) => {
    const sell = signal.side === "SELL", delivery = String(signal.notification_status || "PENDING").toLowerCase(), deliveryClass = delivery === "uncertain" ? "unknown" : delivery;
    const price = numeric(state.prices[signal.symbol]), start = numeric(signal.entry_price), target = numeric(signal.tp2 ?? signal.take_profit);
    const progress = price !== null && start !== null && target !== null && target !== start ? Math.max(0, Math.min(100, ((price - start) / (target - start)) * 100)) : 0;
    const fvg = signal.fvg_bottom != null && signal.fvg_top != null ? `${formatPrice(signal.fvg_bottom)}–${formatPrice(signal.fvg_top)}` : "Bekliyor";
    return `<article class="signal-card ${sell ? "sell" : ""}" data-index="${index}"><div class="signal-top"><div class="signal-identity"><span class="side-mark">${sell ? "↓" : "↑"}</span><div><b>${escapeHtml(signal.display_symbol || signal.symbol)} · ${escapeHtml(signal.side)}</b><div class="ict-line"><span>${escapeHtml(signal.timeframe || "15m")}</span><span>LIMIT · RETRACEMENT</span><span>${escapeHtml(formatTime(signal.created_at))}</span></div></div></div><small>${escapeHtml(signal.status || "PENDING")}</small></div><div class="signal-levels"><div class="level"><span>Entry</span><b>${formatPrice(signal.entry_price)}</b></div><div class="level stop"><span>Stop</span><b>${formatPrice(signal.stop_loss)}</b></div><div class="level target"><span>TP1 · 1.5R</span><b>${formatPrice(signal.take_profit)}</b></div><div class="level target"><span>TP2 · Yapısal</span><b>${formatPrice(signal.tp2)}</b></div><div class="level"><span>R:R</span><b>${Number(signal.risk_reward_ratio || 0).toFixed(2)}R</b></div></div><div class="signal-progress"><i style="width:${progress}%"></i></div><div class="signal-meta"><div class="pills"><span class="pill">${escapeHtml(signal.sweep_type || "Sweep")}</span><span class="pill">MSS ${escapeHtml(signal.mss_direction || "—")}</span><span class="pill">FVG ${fvg}</span></div><span class="pill delivery ${deliveryClass}">TG ${escapeHtml(delivery.toUpperCase())}</span></div></article>`;
  }).join("");
}

function classifyLog(item) {
  const message = String(item.message || "").toLowerCase();
  if (String(item.level || "").toUpperCase() === "ERROR") return "error";
  if (item.symbol === "SYSTEM" || message.includes("warm-up complete")) return "system";
  if (message.includes("error") || message.includes("failed") || /failures=[1-9]/.test(message)) return "error";
  if (message.includes("signal")) return "signal";
  if (message.includes("sweep")) return "sweep";
  if (message.includes("warm-up")) return "system";
  return "market";
}

function applyLogFilter() {
  document.querySelectorAll(".log-line").forEach((line) => {
    const typeMatch = state.logFilter === "all" || line.dataset.type === state.logFilter;
    const queryMatch = !state.logQuery || line.textContent.toLocaleLowerCase("tr-TR").includes(state.logQuery);
    line.hidden = !(typeMatch && queryMatch);
  });
}

function appendLogs(items = []) {
  const host = byId("scanner-logs");
  if (!host || !Array.isArray(items)) return;
  const wasNearBottom = host.scrollHeight - host.scrollTop - host.clientHeight < 45;
  items.forEach((item) => {
    const key = `${item.available_at}|${item.symbol}|${item.message}`;
    if (state.logs.has(key)) return;
    state.logs.add(key);
    if (host.querySelector(".empty-state")) host.innerHTML = "";
    const type = classifyLog(item), row = document.createElement("div");
    row.className = `log-line ${type}`;
    row.dataset.type = type;
    row.innerHTML = `<span class="log-time">${escapeHtml(formatTime(item.available_at))}</span><span class="log-type">${type.toUpperCase()}</span><span class="log-symbol">${escapeHtml(item.display_symbol || item.symbol || "SYSTEM")}</span><span>${escapeHtml(item.message || "")}</span>`;
    host.appendChild(row);
  });
  while (host.children.length > 300) host.firstElementChild?.remove();
  setText("log-count", `${state.logs.size} kayıt`);
  applyLogFilter();
  if (wasNearBottom) host.scrollTop = host.scrollHeight;
}

function renderDiagnostics(diagnostics = {}) {
  [["diag-candles", "closed_candles"], ["diag-symbols", "symbols_with_data"], ["diag-swings", "swings"], ["diag-sweeps", "sweeps"], ["diag-mss", "mss"], ["diag-fvgs", "fvgs"]].forEach(([id, key]) => setText(id, diagnostics[key] ?? 0));
}

function renderSweeps(items = []) {
  const host = byId("sweep-grid");
  if (!host || !Array.isArray(items) || !items.length) return;
  const ordered = items.slice().reverse(), signature = ordered.map((item) => `${item.symbol}:${item.confirmed_at}`).join("|");
  if (signature === state.sweepSignature) return;
  state.sweepSignature = signature;
  host.innerHTML = ordered.map((item) => `<button class="sweep-card" data-symbol="${escapeHtml(item.symbol)}" type="button"><b>${escapeHtml(item.display_symbol || item.symbol)}</b><p>${escapeHtml(item.type)}</p><small>${formatPrice(item.level)} · ${escapeHtml(formatTime(item.confirmed_at))}</small></button>`).join("");
}

function renderOperations(status = {}) {
  setText("engine-state", status.running ? "Motor aktif" : "Motor beklemede");
  setText("ops-warmup", status.warmup_completed_at ? "Tamamlandı" : "Sürüyor");
  setText("ops-last-scan", status.last_scan_at ? formatTime(status.last_scan_at) : "—");
  setText("ops-reconnect", status.reconnect_count ?? 0);
  const telegram = status.telegram || {};
  setText("ops-telegram", telegram.configured === false ? "Ayarsız" : telegram.last_error ? "Hata" : telegram.configured ? "Hazır" : "—");
}

function hydrate(payload) {
  if (payload.type === "INIT_STATE") {
    setText("active-symbols", `${payload.active_symbols_count || 0} sembol`);
    renderMetrics(payload.metrics);
    return;
  }
  const status = payload.status || {};
  setText("active-symbols", `${(status.symbols || []).length} sembol`);
  setText("raw-messages", status.raw_message_count ?? 0);
  renderMetrics(payload.metrics || {}); renderDiagnostics(status.diagnostics); renderOperations(status);
  const seconds = payload.countdown_seconds || 0;
  setText("countdown", `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`);
  renderTicker(payload.tickers); renderSignals(payload.signals); appendLogs(payload.logs); renderSweeps(payload.recent_sweeps);
}

function connect() {
  if (state.socket && [WebSocket.OPEN, WebSocket.CONNECTING].includes(state.socket.readyState)) return;
  const protocol = location.protocol === "https:" ? "wss" : "ws", socket = new WebSocket(`${protocol}://${location.host}/ws/live`);
  state.socket = socket;
  socket.onopen = () => { state.retry = 1500; byId("connection")?.classList.add("online"); setText("connection", "Online"); };
  socket.onmessage = (event) => { try { hydrate(JSON.parse(event.data)); } catch (error) { console.error("Dashboard render error", error); } };
  socket.onclose = () => { if (state.socket !== socket) return; state.socket = null; byId("connection")?.classList.remove("online"); setText("connection", "Offline"); const delay = state.retry; state.retry = Math.min(state.retry * 1.6, 8000); window.setTimeout(connect, delay); };
  socket.onerror = () => socket.close();
}

function addPriceLine(series, price, title, color) { const value = numeric(price); if (value !== null && value > 0) series.createPriceLine({ price: value, color, lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title }); }

function renderFallbackChart(host, data, levels = []) {
  if (!data.length) { host.innerHTML = '<div class="chart-message">Bu market için kapalı mum verisi yok.</div>'; return; }
  const width = Math.max(host.clientWidth, 560), height = Math.max(host.clientHeight, 300), visible = data.slice(-100);
  const prices = visible.flatMap((bar) => [Number(bar.high), Number(bar.low)]).filter(Number.isFinite);
  levels.forEach((level) => { const value = numeric(level.price); if (value !== null) prices.push(value); });
  const min = Math.min(...prices), max = Math.max(...prices), range = max - min || 1, xStep = width / visible.length, y = (price) => 18 + ((max - price) / range) * (height - 36);
  const candles = visible.map((bar, index) => { const x = index * xStep + xStep / 2, open = y(Number(bar.open)), close = y(Number(bar.close)), high = y(Number(bar.high)), low = y(Number(bar.low)), color = Number(bar.close) >= Number(bar.open) ? "#39dfa5" : "#ff647c"; return `<line x1="${x}" y1="${high}" x2="${x}" y2="${low}" stroke="${color}"/><rect x="${x - Math.max(1, xStep * .28)}" y="${Math.min(open, close)}" width="${Math.max(2, xStep * .56)}" height="${Math.max(1, Math.abs(close - open))}" fill="${color}"/>`; }).join("");
  const lines = levels.filter((level) => numeric(level.price) > 0).map((level) => `<g><line x1="0" y1="${y(Number(level.price))}" x2="${width}" y2="${y(Number(level.price))}" stroke="${level.color}" stroke-dasharray="6 5" opacity=".8"/><text x="8" y="${y(Number(level.price)) - 4}" fill="${level.color}" font-size="10">${level.title}</text></g>`).join("");
  host.innerHTML = `<svg class="fallback-chart" viewBox="0 0 ${width} ${height}" preserveAspectRatio="none">${candles}${lines}</svg>`;
}

function updateRiskCalculator() {
  const signal = state.selectedSignal, badge = byId("risk-validity");
  if (!signal) return;
  const balance = numeric(byId("account-balance")?.value), riskPercent = numeric(byId("risk-percent")?.value), leverage = numeric(byId("leverage")?.value), entry = numeric(signal.entry_price), stop = numeric(signal.stop_loss);
  const valid = balance > 0 && riskPercent > 0 && riskPercent <= 100 && leverage >= 1 && leverage <= 125 && entry > 0 && stop > 0 && entry !== stop;
  badge?.classList.toggle("invalid", !valid); setText("risk-validity", valid ? "Yapısal stop" : "Değerleri kontrol et");
  if (!valid) { ["risk-amount", "position-quantity", "position-notional", "required-margin", "effective-leverage", "stop-distance"].forEach((id) => setText(id, "—")); return; }
  const riskAmount = balance * riskPercent / 100, stopDelta = Math.abs(entry - stop), quantity = riskAmount / stopDelta, notional = quantity * entry, margin = notional / leverage, effective = notional / balance, stopPct = stopDelta / entry * 100;
  setText("risk-amount", formatMoney(riskAmount)); setText("position-quantity", quantity.toLocaleString("en-US", { maximumSignificantDigits: 8 })); setText("position-notional", formatMoney(notional)); setText("required-margin", formatMoney(margin)); setText("effective-leverage", `${effective.toFixed(2)}x`); setText("stop-distance", `${formatPrice(stopDelta)} · ${stopPct.toFixed(2)}%`);
  try { localStorage.setItem("ict-kings-risk", JSON.stringify({ balance, riskPercent, leverage })); } catch (_) {}
}

function prepareRiskCalculator(signal) {
  state.selectedSignal = signal;
  const host = byId("risk-calculator"), hasPlan = numeric(signal?.entry_price) > 0 && numeric(signal?.stop_loss) > 0;
  if (host) host.hidden = !hasPlan;
  if (!hasPlan) return;
  let saved = { balance: 10000, riskPercent: 0.5, leverage: 5 };
  try { saved = { ...saved, ...JSON.parse(localStorage.getItem("ict-kings-risk") || "{}") }; } catch (_) {}
  byId("account-balance").value = saved.balance; byId("risk-percent").value = saved.riskPercent; byId("leverage").value = saved.leverage; updateRiskCalculator();
}

async function openDrawer(signal) {
  const drawer = byId("signal-drawer"), backdrop = byId("drawer-backdrop");
  if (!drawer || !backdrop || !signal?.symbol) return;
  drawer.classList.add("open"); drawer.setAttribute("aria-hidden", "false"); backdrop.classList.add("open");
  const interval = signal.timeframe || "15m"; setText("drawer-title", `${signal.display_symbol || signal.symbol} ${signal.side || "WATCH"} · ${interval}`);
  const fvgRange = signal.fvg_bottom != null && signal.fvg_top != null ? `${formatPrice(signal.fvg_bottom)} – ${formatPrice(signal.fvg_top)}` : "Eklenmedi";
  const details = byId("drawer-details");
  if (details) details.innerHTML = [["Liquidity sweep", `${signal.sweep_type || "—"} · ${formatPrice(signal.sweep_level)}`], ["Sweep teyidi", signal.sweep_confirmed_at ? formatTime(signal.sweep_confirmed_at) : "—"], ["MSS", `${signal.mss_direction || "—"} · ${signal.mss_confirmed_at ? formatTime(signal.mss_confirmed_at) : "—"}`], ["FVG aralığı", fvgRange], ["Entry · LIMIT", formatPrice(signal.entry_price)], ["Stop loss", formatPrice(signal.stop_loss)], ["TP1 · 1.5R", formatPrice(signal.take_profit)], ["TP2 · Yapısal", formatPrice(signal.tp2)], ["Risk / reward", signal.risk_reward_ratio != null ? `${Number(signal.risk_reward_ratio).toFixed(2)}R` : "—"]].map(([key, value]) => `<div class="detail-item"><span>${escapeHtml(key)}</span><b>${escapeHtml(value)}</b></div>`).join("");
  prepareRiskCalculator(signal);
  const host = byId("chart"); if (!host) return; host.innerHTML = '<div class="chart-message">Kapalı mumlar yükleniyor…</div>';
  if (state.chart) { try { state.chart.remove(); } catch (_) {} state.chart = null; }
  const data = await fetch(`/api/klines/${encodeURIComponent(signal.symbol)}?interval=${encodeURIComponent(interval)}&limit=150`).then((response) => response.ok ? response.json() : []).catch(() => []);
  const levels = [{ price: signal.entry_price, title: "ENTRY LIMIT", color: "#4bd8f0" }, { price: signal.stop_loss, title: "SL", color: "#ff647c" }, { price: signal.take_profit, title: "TP1", color: "#39dfa5" }, { price: signal.tp2, title: "TP2", color: "#d8b66a" }, { price: signal.sweep_level, title: "SWEEP", color: "#f5c867" }, { price: signal.fvg_bottom, title: "FVG LOW", color: "#aa8eff" }, { price: signal.fvg_top, title: "FVG HIGH", color: "#aa8eff" }];
  if (!window.LightweightCharts) { renderFallbackChart(host, data, levels); return; }
  host.innerHTML = "";
  try { state.chart = LightweightCharts.createChart(host, { width: host.clientWidth, height: host.clientHeight, layout: { background: { color: "#050a12" }, textColor: "#8997ad" }, grid: { vertLines: { color: "#ffffff08" }, horzLines: { color: "#ffffff08" } }, timeScale: { timeVisible: true, secondsVisible: false } }); const options = { upColor: "#39dfa5", downColor: "#ff647c", borderVisible: false, wickUpColor: "#39dfa5", wickDownColor: "#ff647c" }; const series = state.chart.addCandlestickSeries ? state.chart.addCandlestickSeries(options) : state.chart.addSeries(LightweightCharts.CandlestickSeries, options); series.setData(data); levels.forEach((level) => addPriceLine(series, level.price, level.title, level.color)); state.chart.timeScale().fitContent(); } catch (error) { console.warn("Chart fallback", error); state.chart = null; renderFallbackChart(host, data, levels); }
}

function closeDrawer() { byId("signal-drawer")?.classList.remove("open"); byId("signal-drawer")?.setAttribute("aria-hidden", "true"); byId("drawer-backdrop")?.classList.remove("open"); }

document.addEventListener("DOMContentLoaded", () => {
  updateSessions(); window.setInterval(updateSessions, 30000);
  Promise.all([fetch("/api/status").then((r) => r.json()), fetch("/api/metrics").then((r) => r.json()), fetch("/api/signals").then((r) => r.json())]).then(([status, metrics, signals]) => { setText("active-symbols", `${(status.symbols || []).length} sembol`); setText("raw-messages", status.raw_message_count ?? 0); renderDiagnostics(status.diagnostics); renderOperations(status); renderMetrics(metrics); renderSignals(signals); }).catch(console.error);
  connect();
  byId("drawer-close")?.addEventListener("click", closeDrawer); byId("drawer-backdrop")?.addEventListener("click", closeDrawer); document.addEventListener("keydown", (event) => { if (event.key === "Escape") closeDrawer(); });
  byId("signal-stream")?.addEventListener("click", (event) => { const card = event.target.closest(".signal-card"); if (card) openDrawer(state.signals[Number(card.dataset.index)]); });
  byId("ticker-track")?.addEventListener("click", (event) => { const card = event.target.closest(".ticker-card"); if (card) openDrawer({ symbol: card.dataset.symbol, side: "WATCH", timeframe: "15m" }); });
  byId("sweep-grid")?.addEventListener("click", (event) => { const card = event.target.closest(".sweep-card"); if (card) openDrawer({ symbol: card.dataset.symbol, side: "WATCH", timeframe: "15m" }); });
  document.querySelectorAll(".filters button").forEach((button) => button.addEventListener("click", () => { document.querySelectorAll(".filters button").forEach((item) => item.classList.remove("selected")); button.classList.add("selected"); state.logFilter = button.dataset.filter; applyLogFilter(); }));
  byId("log-search")?.addEventListener("input", (event) => { state.logQuery = event.target.value.trim().toLocaleLowerCase("tr-TR"); applyLogFilter(); });
  ["account-balance", "risk-percent", "leverage"].forEach((id) => byId(id)?.addEventListener("input", updateRiskCalculator));
});
