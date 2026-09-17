// Compatibility bindings for dashboard integrations and session badges.
document.addEventListener('DOMContentLoaded',()=>{
  const style=document.createElement('style'); style.textContent='.head>span{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.head .badge,.head #conn{padding:4px 10px;font-size:11px;font-weight:600;border-radius:6px}.ticker{display:flex;gap:16px;overflow-x:auto;scroll-behavior:smooth;padding:14px;margin:16px 0}.grid,.layout{gap:16px}'; document.head.appendChild(style);
  // Keep the canonical IDs used by the renderer; never rename live nodes.
  const ticker=document.getElementById('ticker'); if(ticker) ticker.dataset.alias='ticker-carousel';
  const logs=document.getElementById('logs'); if(logs) logs.dataset.alias='scanner-logs';
  const host=document.querySelector('.head span');
  if(host) ['Asia','London','NY'].forEach((n,i)=>{const b=document.createElement('span');b.id=['asia','london','ny'][i];b.className='badge';b.textContent=n;host.appendChild(b)});
});
