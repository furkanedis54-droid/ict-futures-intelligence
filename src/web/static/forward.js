const byId=(id)=>document.getElementById(id);
const esc=(value)=>String(value??"").replace(/[&<>'"]/g,(c)=>({"&":"&amp;","<":"&lt;",">":"&gt;","'":"&#39;",'"':"&quot;"}[c]));
const number=(value,digits=2)=>value==null?"—":Number(value).toLocaleString("tr-TR",{maximumFractionDigits:digits,minimumFractionDigits:digits});
const integer=(value)=>Number(value||0).toLocaleString("tr-TR");
const percent=(value)=>value==null?"—":`${number(Number(value)*100,1)}%`;
const money=(value)=>`$${Number(value).toLocaleString("en-US",{maximumFractionDigits:0})}`;
const date=(value)=>value?new Date(value).toLocaleString("tr-TR",{timeZone:"UTC"})+" UTC":"—";
const metric=(label,value)=>`<div class="metric"><span>${esc(label)}</span><strong>${esc(value)}</strong></div>`;
const barRow=(label,item)=>`<div class="row"><span>${esc(label)}</span><b>${integer(item.numerator)} / ${integer(item.denominator)} · ${percent(item.rate)}</b><div class="bar"><i style="width:${Math.min(100,Number(item.rate||0)*100)}%"></i></div></div>`;
const empty=(message)=>`<div class="empty">${esc(message)}</div>`;

function checkpoint(label,value,target,progress,ready){return `<div class="checkpoint ${ready?'ready':''}"><div class="checkpoint-head"><b>${esc(label)}</b><span>${esc(value)} / ${esc(target)}${ready?' · GATE OK':''}</span></div><div class="progress"><i style="width:${Math.min(100,Number(progress||0)*100)}%"></i></div></div>`;}

function render(report){
  byId("mode").textContent=report.mode||"OBSERVATION_ONLY";
  byId("as-of").textContent=report.data_as_of?`Veri: ${date(report.data_as_of)}`:"Henüz forward veri yok";
  byId("sample-warning").textContent=report.sample_warning||"";
  const launch=report.sealed_launch||{},launchBlockers=launch.blocker_codes||[],plannedInput=launch.planned_input||{};
  const launchState=launch.status||"REPORT_MISSING_OR_INVALID";
  byId("sealed-launch").innerHTML=metric("Durum",launchState)+metric("Rapor sağlığı",launch.fresh?"FRESH":"ATTENTION REQUIRED")+metric("Planlanan cutoff",date(plannedInput.cutoff))+metric("Annotation / emir",launch.annotation_authorized===false&&launch.order_authority===false?"KAPALI":"UNSAFE")+`<div class="launch-blockers"><span>Aktif blocker kodları</span><div>${launchBlockers.length?launchBlockers.map((code)=>`<b>${esc(code)}</b>`).join(""):"<strong>Yok</strong>"}</div></div>`;
  const readiness=report.derivatives_readiness||{},ops=readiness.operations||{},panels=readiness.complete_panels||{},live=readiness.live_24h||{},oi=readiness.oi_30d||{},volume=readiness.volume||{},funding=readiness.funding||{};
  const readinessMetrics=metric("Checkpoint",`${readiness.status||"MISSING"} · ${readiness.fresh?"FRESH":"STALE"}`)+metric("Tam panel",`${integer(panels.observed)} / ${integer(panels.expected)}`)+metric("Gap / DB",`${integer(ops.unresolved_gap_count)} · ${ops.database_quick_check||"—"}`)+metric("Worker / Supervisor",`${ops.sidecar_status||"—"} / ${ops.supervisor_status||"—"}`)+metric("Backup",`${ops.backup_status||"—"} · ${ops.backup_verified?"VERIFIED":"UNVERIFIED"}`)+metric("Yetki",readiness.annotation_authorized===false&&readiness.order_authority===false?"OBSERVATION ONLY":"UNSAFE");
  const readinessProgress=checkpoint("24h LIVE",integer(live.observed),integer(live.required),live.progress,live.ready)+checkpoint("OI 30 gün",integer(oi.observed),integer(oi.required),oi.progress,oi.ready)+checkpoint("Volume baseline",integer(volume.observed),integer(volume.required),volume.progress,volume.ready)+checkpoint("Funding",integer(funding.observed),integer(funding.required),funding.progress,funding.ready);
  byId("derivatives-readiness").innerHTML=`<div class="readiness-metrics">${readinessMetrics}</div><div class="readiness-progress">${readinessProgress}</div>`;
  const reliable=report.reliable_altcoins||{},soak=reliable.soak||{},census=reliable.census||{},quality=reliable.execution_quality||{},bucket=quality.latest_bucket||{};
  const scan=quality.scan_position_diagnostics||{},scanCohorts=scan.cohorts||{};
  const censusBlockers=Object.entries(census.reason_counts||{}).slice(0,3).map(([reason,count])=>`${reason}: ${integer(count)}`).join(" | ")||"Yok";
  const scanMetrics=metric("Scan full-fill E / M / L",`${percent(scanCohorts.EARLY?.depth_full_fill_rate)} / ${percent(scanCohorts.MIDDLE?.depth_full_fill_rate)} / ${percent(scanCohorts.LATE?.depth_full_fill_rate)}`);
  const censusGateMetrics=metric("Liquidity / execution pending",`${integer(census.liquidity_ready)} / ${integer(census.execution_quality_pending)}`)+metric("Census blocker",censusBlockers);
  const scanProgress=checkpoint("Execution scan rotation",integer(scan.observed_bucket_count),integer(scan.required_bucket_count),Number(scan.observed_bucket_count||0)/Number(scan.required_bucket_count||1),scan.status==="READY_FOR_REVIEW");
  const reliableMetrics=metric("Durum",`${reliable.status||"MISSING"} · ${reliable.fresh?"FRESH":"ATTENTION"}`)+metric("Discovery soak",`${integer(soak.configured_symbols)} sembol · ${percent(soak.symbol_coverage)}`)+metric("Mesaj / H1",`${integer(soak.message_count)} / ${integer(soak.closed_h1_rows)}`)+metric("Census",`${integer(census.observed_days)} / ${integer(census.required_days)} gün`)+metric("Execution bucket",`${integer(quality.captured_closed_buckets)} / ${integer(quality.closed_buckets)} · eksik ${integer(quality.missing_closed_buckets)}`)+metric("Yetki",reliable.real_order_submission===false?"OBSERVATION ONLY":"UNSAFE");
  const reliableProgress=checkpoint("24h soak",soak.gates?.minimum_span?"tamam":"toplanıyor","24h",soak.gates?.minimum_span?1:0,soak.gates?.minimum_span)+checkpoint("Longitudinal census",integer(census.observed_days),integer(census.required_days),Number(census.observed_days||0)/Number(census.required_days||1),Number(census.observed_days||0)>=Number(census.required_days||1))+checkpoint("Son bucket capture",bucket.capture_counts?.depth==null?"bekleniyor":integer(bucket.capture_counts.depth),integer(bucket.configured_symbol_count||135),bucket.capture_rates?.depth,bucket.status==="HEALTHY");
  byId("reliable-altcoins").innerHTML=`<div class="readiness-metrics">${reliableMetrics}${censusGateMetrics}${scanMetrics}</div><div class="readiness-progress">${reliableProgress}${scanProgress}</div>`;
  const funnel=report.funnel||{};
  const confirmationQuality=report.confirmation_quality||{};
  byId("funnel").innerHTML=["ARMED","CONFIRMED","ACTIONABLE","MISSED","INVALIDATED","EXPIRED"].map((stage)=>`<div class="funnel-card"><span>${stage}</span><strong>${integer(funnel[stage])}</strong></div>`).join("")+`<div class="funnel-card"><span>CONFIRMED LIVE</span><strong>${integer(confirmationQuality.LIVE)}</strong></div><div class="funnel-card"><span>CONFIRMED RECOVERED</span><strong>${integer(confirmationQuality.RECOVERED)}</strong></div>`;
  byId("capture").innerHTML=[["Fresh quote",report.capture?.quote],["L1",report.capture?.l1],["20-level depth",report.capture?.depth]].map(([label,item])=>barRow(label,item||{numerator:0,denominator:0,rate:null})).join("");
  const paper=report.paper||{};
  byId("paper").innerHTML=["FILLED","PARTIALLY_FILLED","CANCELED","REJECTED","EXPIRED"].map((status)=>barRow(status,paper[status]||{numerator:0,denominator:0,rate:null})).join("");
  const portfolio=report.portfolio||{};
  const reasons=Object.entries(portfolio.veto_reasons||{});
  byId("portfolio").innerHTML=`<div class="row"><span>Kararlar</span><b>${integer(portfolio.decisions)}</b></div><div class="row"><span>Onay</span><b>${integer(portfolio.approved)}</b></div><div class="row"><span>Veto</span><b>${integer(portfolio.vetoed)}</b></div>${reasons.map(([reason,count])=>`<div class="row"><span>${esc(reason)}</span><b>${integer(count)}</b></div>`).join("")}`;
  const scheduling=report.scheduling||[];
  byId("scheduling").innerHTML=scheduling.length?`<table><thead><tr><th>Notional</th><th>Toplam</th><th>Direct market</th><th>TWAP adayı</th><th>Depth veto</th></tr></thead><tbody>${scheduling.map((row)=>`<tr><td>${money(row.reference_notional)}</td><td>${integer(row.total)}</td><td>${integer(row.verdicts.DIRECT_MARKET.numerator)} · ${percent(row.verdicts.DIRECT_MARKET.rate)}</td><td>${integer(row.verdicts.TWAP_CANDIDATE.numerator)} · ${percent(row.verdicts.TWAP_CANDIDATE.rate)}</td><td>${integer(row.verdicts.VETO_INSUFFICIENT_DEPTH.numerator)} · ${percent(row.verdicts.VETO_INSUFFICIENT_DEPTH.rate)}</td></tr>`).join("")}</tbody></table>`:empty("Henüz scheduling kararı yok.");
  const trades=report.trades||{},performance=trades.performance||{};
  byId("trade-metrics").innerHTML=metric("Açık",integer(trades.open_count))+metric("Kapalı",integer(trades.closed_count))+metric("Net expectancy",performance.net_expectancy_r==null?"—":`${number(performance.net_expectancy_r,4)}R`)+metric("Profit factor",number(performance.profit_factor,3))+metric("Max drawdown",performance.max_drawdown_r==null?"—":`${number(performance.max_drawdown_r,3)}R`);
  const allTrades=[...(trades.open||[]),...(trades.closed||[])];
  byId("trades").innerHTML=allTrades.length?`<table><thead><tr><th>Sembol</th><th>Taraf</th><th>Durum</th><th>Açılış</th><th>MFE</th><th>MAE</th><th>Net</th></tr></thead><tbody>${allTrades.map((row)=>`<tr><td>${esc(row.symbol)}</td><td>${esc(row.side)}</td><td>${esc(row.outcome)}</td><td>${date(row.opened_at)}</td><td>${number(row.mfe_r,3)}R</td><td>${number(row.mae_r,3)}R</td><td class="${Number(row.net_r)>0?'positive':Number(row.net_r)<0?'negative':''}">${row.net_r==null?'—':number(row.net_r,3)+'R'}</td></tr>`).join("")}</tbody></table>`:empty("Henüz prospective trade planı yok.");
  const cp=report.checkpoints||{};
  byId("checkpoints").innerHTML=checkpoint("Operasyonel confirmation",cp.confirmations,cp.operational_confirmation_target,cp.confirmation_progress,cp.operational_ready)+checkpoint("Quote capture",percent(cp.quote_capture_rate),percent(cp.minimum_quote_capture_rate),cp.quote_capture_rate==null?0:Math.min(cp.quote_capture_rate/cp.minimum_quote_capture_rate,1),cp.quote_capture_rate>=cp.minimum_quote_capture_rate)+checkpoint("Edge örneklemi",cp.closed_trades,cp.edge_closed_trade_target,cp.edge_sample_progress,cp.edge_sample_ready);
  const stress=report.cost_stress||[];
  byId("cost-stress").innerHTML=stress.length?`<table><thead><tr><th>Notional</th><th>Stres</th><th>Tamam</th><th>Eksik fill</th><th>Net expectancy</th><th>Profit factor</th><th>Max DD</th></tr></thead><tbody>${stress.map((row)=>`<tr><td>${money(row.reference_notional)}</td><td>${row.multiplier}x</td><td>${integer(row.complete_count)}</td><td>${integer(row.incomplete_visible_fill_count)}</td><td>${row.performance.net_expectancy_r==null?'—':number(row.performance.net_expectancy_r,4)+'R'}</td><td>${number(row.performance.profit_factor,3)}</td><td>${row.performance.max_drawdown_r==null?'—':number(row.performance.max_drawdown_r,3)+'R'}</td></tr>`).join("")}</tbody></table>`:empty("Henüz terminal cost-stress sonucu yok.");
  const quality=report.data_quality||{},issues=Object.entries(quality.issues||{}),gaps=quality.gap_summary||{};
  const activeIssues=issues.length?`<div class="issue-list">${issues.map(([reason,count])=>`<span class="issue">${esc(reason)} · ${integer(count)}</span>`).join("")}</div>`:`<span class="ok">Aktif reconciliation sorunu yok.</span>`;
  const gapHistory=`<p>Gap geçmişi: ${integer(gaps.total_recorded||0)} · çözülmemiş: ${integer(gaps.unresolved||0)}</p>`;
  byId("quality").innerHTML=activeIssues+gapHistory;
}

async function refresh(){try{const response=await fetch("/api/forward-shadow",{cache:"no-store"});if(!response.ok)throw new Error(`HTTP ${response.status}`);render(await response.json());}catch(error){byId("sample-warning").textContent=`Rapor yüklenemedi: ${error.message}`;}}
document.addEventListener("DOMContentLoaded",()=>{refresh();window.setInterval(refresh,30000);});
