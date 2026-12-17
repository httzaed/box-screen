/* Thème « Bad » : remplissage des curseurs et rappel de la zone active. Lecture seule du DOM. */
(function(){
  const paint=el=>{const a=el.min===''?0:+el.min,b=el.max===''?100:+el.max,p=b>a?(el.value-a)/(b-a)*100:0,v=p.toFixed(1)+'%';if(el.style.getPropertyValue('--p')!==v)el.style.setProperty('--p',v)};
  function refresh(){document.querySelectorAll('input[type=range]').forEach(paint);}
  document.addEventListener('input',e=>{if(e.target.type==='range')paint(e.target)},true);
  document.addEventListener('click',()=>setTimeout(refresh,60),true);
  refresh();setInterval(refresh,500);
})();

// Ambiances : plus de panneau (17 décembre, le phare a pris sa place, phare.js). Les raccourcis Ctrl+Alt+F1 à F6
// passent par launcher.py.
