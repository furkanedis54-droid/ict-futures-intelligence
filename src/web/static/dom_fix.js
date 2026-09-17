// Compatibility bindings for dashboard integrations and session badges.
document.addEventListener('DOMContentLoaded',()=>{
  const ticker=document.getElementById('ticker'); if(ticker) ticker.id='ticker-carousel';
  const logs=document.getElementById('logs'); if(logs) logs.id='scanner-logs';
  const host=document.querySelector('.head span');
  if(host) ['Asia','London','NY'].forEach((n,i)=>{const b=document.createElement('span');b.id=['asia','london','ny'][i];b.className='badge';b.textContent=n;host.appendChild(b)});
});
