// Compatibility bindings for dashboard integrations and session badges.
document.addEventListener('DOMContentLoaded',()=>{
  const style=document.createElement('style'); style.textContent='.head>span{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.head .badge,.head #conn{padding:4px 10px;font-size:11px;font-weight:600;border-radius:6px}.ticker{display:flex;gap:16px;overflow-x:auto;scroll-behavior:smooth;padding:14px;margin:16px 0}.grid,.layout{gap:16px}'; document.head.appendChild(style);
  const extra=document.createElement('style'); extra.textContent='.ticker{overflow:hidden!important;position:relative}.ticker::-webkit-scrollbar{display:none}.ticker-track{display:flex;gap:12px;min-width:max-content;animation:marquee 35s linear infinite}@keyframes marquee{0%{transform:translateX(0)}100%{transform:translateX(-50%)}}.ticker:hover .ticker-track{animation-play-state:paused}.tick{min-width:120px;padding:8px 12px}'; document.head.appendChild(extra);
  const ticker=document.getElementById('ticker'); if(ticker){new MutationObserver(()=>{if(ticker.firstElementChild?.className!=='ticker-track'){const items=[...ticker.children];if(items.length){const track=document.createElement('div');track.className='ticker-track';items.forEach(x=>track.appendChild(x));items.forEach(x=>track.appendChild(x.cloneNode(true)));ticker.appendChild(track)}}}).observe(ticker,{childList:true})}
  // Keep the canonical IDs used by the renderer; never rename live nodes.
  const ticker=document.getElementById('ticker'); if(ticker) ticker.dataset.alias='ticker-carousel';
  const logs=document.getElementById('logs'); if(logs) logs.dataset.alias='scanner-logs';
  const host=document.querySelector('.head span');
  if(host) ['Asia','London','NY'].forEach((n,i)=>{const b=document.createElement('span');b.id=['asia','london','ny'][i];b.className='badge';b.textContent=n;host.appendChild(b)});
});
