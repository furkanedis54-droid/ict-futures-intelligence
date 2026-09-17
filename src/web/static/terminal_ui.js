// Enhances the existing signal drawer with a real Lightweight Charts panel.
(function(){
  const original=document.defaultView.openDrawer;
  window.openDrawer=async function(signal){
    const drawer=document.getElementById('drawer'); if(!drawer) return;
    drawer.classList.add('open');
    const title=document.getElementById('detail'); if(title) title.textContent=`${signal.symbol} ${signal.side} · ${signal.timeframe||'15m'}`;
    const reason=document.getElementById('reason'); if(reason) reason.textContent=`HTF trend: ${signal.htf_trend_aligned?'ALIGNED':'UNALIGNED'} · Key zone: ${signal.htf_key_zone_aligned?'ALIGNED':'UNALIGNED'} · Sweep/MSS confluence score: ${signal.confluence_score||0}`;
    const host=document.getElementById('drawerChart'); if(!host||!window.LightweightCharts) return;
    host.className=''; host.innerHTML=''; host.style.height='360px';
    const data=await fetch(`/api/klines/${encodeURIComponent(signal.symbol)}?interval=15m&limit=100`).then(r=>r.json()).catch(()=>[]);
    const chart=LightweightCharts.createChart(host,{layout:{background:{color:'#0b1120'},textColor:'#94a3b8'},grid:{vertLines:{color:'#ffffff08'},horzLines:{color:'#ffffff08'}}});
    const opts={upColor:'#10b981',downColor:'#ef4444',borderVisible:false,wickUpColor:'#10b981',wickDownColor:'#ef4444'};
    const series=chart.addCandlestickSeries?chart.addCandlestickSeries(opts):chart.addSeries(LightweightCharts.CandlestickSeries,opts); series.setData(data);
    [[signal.entry_price,'ENTRY','#22d3ee'],[signal.stop_loss,'SL','#ef4444'],[signal.take_profit,'TP1','#10b981'],[signal.tp2||signal.take_profit,'TP2','#86efac']].forEach(([price,title,color])=>series.createPriceLine({price:Number(price),color,lineWidth:1,lineStyle:2,title})); chart.timeScale().fitContent();
  };
})();
