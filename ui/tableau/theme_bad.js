/* Thème « Bad » : remplissage des curseurs et rappel de la zone active. Lecture seule du DOM. */
(function(){
  const paint=el=>{const a=el.min===''?0:+el.min,b=el.max===''?100:+el.max,p=b>a?(el.value-a)/(b-a)*100:0,v=p.toFixed(1)+'%';if(el.style.getPropertyValue('--p')!==v)el.style.setProperty('--p',v)};
  function refresh(){document.querySelectorAll('input[type=range]').forEach(paint);}
  document.addEventListener('input',e=>{if(e.target.type==='range')paint(e.target)},true);
  document.addEventListener('click',()=>setTimeout(refresh,60),true);
  refresh();setInterval(refresh,500);
})();

let ambienceState = {};
async function refreshAmbience(){
  try {
    const r=await fetch('/api/ambience');if(!r.ok)throw new Error('Redémarre le programme pour activer les ambiances');
    const data=await r.json();ambienceState=data;
    const colors=document.getElementById('album-colors');
    if(colors.dataset.colors!==JSON.stringify(data.colors)){
      colors.replaceChildren();for(const color of data.colors){const chip=document.createElement('i');chip.style.background=color;chip.title=color;colors.append(chip)}
      colors.dataset.colors=JSON.stringify(data.colors);
    }
    const label=document.getElementById('album-status');label.textContent=data.colors.length?data.track:data.status;label.title=data.status;
    const toggle=document.getElementById('music-colors-toggle');toggle.textContent='Appliquer : '+(data.enabled?'on':'off');toggle.setAttribute('aria-pressed',String(data.enabled));
    document.querySelectorAll('[data-ambience]').forEach(b=>{b.classList.toggle('active',data.active===b.dataset.ambience);b.setAttribute('aria-pressed',String(data.active===b.dataset.ambience));});
  }catch(e){document.getElementById('album-status').textContent=e.message;}
}
async function setAmbience(name){
  try{const r=await fetch('/api/ambience/'+name,{method:'POST'});const data=await r.json();if(!r.ok||!data.ok)throw new Error(data.error||'Ambiance indisponible');await refreshAmbience();await poll();}
  catch(e){document.getElementById('album-status').textContent=e.message;log(e.message);}
}
document.querySelectorAll('[data-ambience]').forEach(b=>b.addEventListener('click',()=>setAmbience(b.dataset.ambience)));
document.getElementById('music-colors-toggle').addEventListener('click',()=>setAmbience(ambienceState.enabled?'music-off':'music-on'));
document.getElementById('save-ambience').addEventListener('click',()=>setAmbience('save-autre'));
window.addEventListener('keydown',e=>{
  if(!e.ctrlKey||!e.altKey||e.shiftKey||!/^F[1-6]$/.test(e.key))return;
  e.preventDefault();
  if(!e.repeat&&!ambienceState.global_hotkeys)setAmbience(['default','tournage','montage','st','soiree','autre'][Number(e.key.slice(1))-1]);
});
refreshAmbience();setInterval(refreshAmbience,2500);
