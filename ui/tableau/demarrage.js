// \u2500\u2500 Startup \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
const crtToggle=document.getElementById('crt-toggle');
try { document.body.classList.toggle('crt',localStorage.getItem('boxscreen-crt')==='true'); } catch {}
crtToggle.setAttribute('aria-pressed',String(document.body.classList.contains('crt')));
crtToggle.onclick=()=>{const on=document.body.classList.toggle('crt');crtToggle.setAttribute('aria-pressed',String(on));try{localStorage.setItem('boxscreen-crt',String(on));}catch{}};

const caseViews={tq:[-14,20],face:[-4,0],rear:[-8,88],side:[-8,-88],top:[-62,20]};
document.querySelectorAll('[data-view]').forEach(b=>b.onclick=()=>{const [x,y]=caseViews[b.dataset.view];Object.assign(casePreview,{x,y,auto:false});document.querySelectorAll('[data-view]').forEach(v=>v.classList.toggle('active',v===b));document.querySelector('[data-case-option="auto"]').setAttribute('aria-checked','false');});
document.querySelectorAll('[data-case-option]').forEach(b=>b.onclick=()=>{const key=b.dataset.caseOption;casePreview[key]=!casePreview[key];b.setAttribute('aria-checked',String(casePreview[key]));});
document.getElementById('case-zoom').oninput=e=>casePreview.zoom=+e.target.value;
document.getElementById('case-speed').oninput=e=>casePreview.speed=+e.target.value;
updateLeds();
log('[ui] Box Screen Control prêt');
connectSSE();
pollLiveLyrics();
setInterval(pollLiveLyrics, 1000);
poll();
setInterval(poll, 500);

