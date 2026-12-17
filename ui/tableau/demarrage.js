// \u2500\u2500 Startup \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
const crtToggle=document.getElementById('crt-toggle');
try { document.body.classList.toggle('crt',localStorage.getItem('boxscreen-crt')==='true'); } catch {}
crtToggle.setAttribute('aria-pressed',String(document.body.classList.contains('crt')));
crtToggle.onclick=()=>{const on=document.body.classList.toggle('crt');crtToggle.setAttribute('aria-pressed',String(on));try{localStorage.setItem('boxscreen-crt',String(on));}catch{}};

updateLeds();
log('[ui] Box Screen Control prêt');
connectSSE();
pollLiveLyrics();
setInterval(pollLiveLyrics, 1000);
poll();
setInterval(poll, 500);

