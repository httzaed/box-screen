  // ── Inventaire, ouverture, touches ──
  function setInv(on) { inv.hidden = !on; invBtn.classList.toggle('ch-sel', on); invBtn.setAttribute('aria-expanded', on ? 'true' : 'false'); }
  invBtn.addEventListener('click', () => setInv(inv.hidden));
  // ── Entrée et sortie : on est projeté dans la chambre, puis aspiré dehors ──
  // Entrée : l'écran s'allume comme un vieux tube (une ligne qui s'ouvre), la chambre surgit du fond du noir,
  // des parasites d'écran passent, puis la pièce se pose. Sortie : la chambre recule dans le noir à toute vitesse,
  // l'écran s'éteint en une ligne puis un point, et le dashboard revient.
  const warp = $('ch-warp'), FAR = 'translateZ(-2800px)';
  // Parasites d'écran pendant le passage : des barres horizontales qui sautent par à-coups, comme un signal qui accroche
  const GLITCH = [
    { opacity: 0, transform: 'translateY(0)' }, { opacity: .9, transform: 'translateY(-14%)' }, { opacity: .5, transform: 'translateY(9%)' },
    { opacity: .85, transform: 'translateY(-4%)' }, { opacity: .3, transform: 'translateY(17%)' }, { opacity: .7, transform: 'translateY(-11%)' },
    { opacity: .2, transform: 'translateY(6%)' }, { opacity: 0, transform: 'translateY(0)' }];
  let anims = [], busy = false;
  const stopAnims = () => { anims.forEach(a => a.cancel()); anims = []; };
  const play = (el, frames, opts) => { const a = el.animate(frames, opts); anims.push(a); return a; };
  function start() {
    open = true; root.hidden = false;
    artTheme = null; lyrKey = null; drawArt(); drawLyrics(); drawFlap(); drawDetails(); drawTele(); drawSkip(); skipMouvEntree(); skipGardeEntree(); load(); carnetLire(); skipSignePost('chambre');
    timer = setInterval(() => { drawArt(); drawLyrics(); drawFlap(); drawDetails(); drawTele(); drawSkip(); }, 250);   // drawTele : ui/chambre/tele.js, drawSkip : skip.js
    if (!raf) raf = requestAnimationFrame(pulse);
    dataTimer = setInterval(load, 60000);
  }
  function show() {
    stopAnims(); busy = false;
    start();
    if (still.matches) { document.body.classList.add('chambre-open'); return; }
    const hud = [...root.querySelectorAll('.ch-hud, .ch-ck')];
    play(root, [
      { transform: 'scale(0, .004)', filter: 'brightness(4)' },
      { transform: 'scale(1, .004)', filter: 'brightness(4)', offset: .4 },
      { transform: 'scale(1, 1)', filter: 'brightness(1.8)', offset: .75 },
      { transform: 'none', filter: 'none' }], { duration: 460, easing: 'cubic-bezier(.3,0,.2,1)' })
      .finished.then(() => { if (open) document.body.classList.add('chambre-open'); }, () => {});
    play(world, [{ transform: FAR }, { transform: FAR, offset: .22 }, { transform: 'translateZ(40px)', offset: .86 }, { transform: 'none' }],
      { duration: 1500, easing: 'cubic-bezier(.22,.9,.3,1)' });
    play(warp, GLITCH, { duration: 900, delay: 260, easing: 'steps(9)' });
    hud.forEach(el => play(el, [{ opacity: 0 }, { opacity: 0, offset: .7 }, { opacity: 1 }], { duration: 1500 }));
  }
  function finish() {
    stopAnims(); busy = false;
    closeReader(); carnetMontrer(false); skipSignesFin();
    open = false; root.hidden = true; document.body.classList.remove('chambre-open');
    cancelAnimationFrame(raf); raf = 0; lastT = 0;
    clearInterval(timer); clearInterval(dataTimer); stop();
    flapReset();
  }
  function hide() {
    if (busy) return;
    closeOff();
    if (still.matches) { finish(); return; }
    stopAnims(); busy = true;
    const opt = { fill: 'forwards' };
    play(world, [{ transform: 'none' }, { transform: 'translateZ(60px)', offset: .15 }, { transform: FAR }], { ...opt, duration: 700, easing: 'cubic-bezier(.55,0,.85,.35)' });
    play(warp, GLITCH, { ...opt, duration: 600, easing: 'steps(7)' });
    root.querySelectorAll('.ch-hud, .ch-ck').forEach(el => play(el, [{ opacity: 1 }, { opacity: 0 }], { ...opt, duration: 250 }));
    setTimeout(() => {
      if (!busy) return;
      document.body.classList.remove('chambre-open');                  // le dashboard réapparaît derrière l'écran qui s'éteint
      play(root, [
        { transform: 'none', filter: 'none' },
        { transform: 'scale(1, .004)', filter: 'brightness(4)', offset: .55 },
        { transform: 'scale(0, .004)', filter: 'brightness(4)' }], { ...opt, duration: 320, easing: 'cubic-bezier(.6,0,.9,.5)' })
        .finished.then(() => { if (busy) finish(); }, () => {});
    }, 520);
  }
  // Pulsation des lumières, comme les ventilos en mode « Impulsions » : presque noir entre deux coups, plein au coup.
  // Source : state.level_peak (le plus haut niveau des basses depuis le message précédent, 30 fois par seconde),
  // avec la même enveloppe que led_fans._pulse_envelope (montée 8 ms, retombée 75 ms).
  // Après 1 s sans son, la pièce revient doucement à son éclairage de repos (comme les ventilos qui respirent).
  let raf = 0, env = 0, rest = 1, lastT = 0, lastSound = 0, shown = '', pulsers = null;
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  // [repos, minimum en musique, maximum en musique]
  const LUM = { led: [.3, .05, 1], pool: [.7, .2, 1], bulb: [.75, .55, 1] };
  function pulse(t) {
    const dt = lastT ? Math.min(.2, (t - lastT) / 1000) : 0;
    lastT = t;
    let lvl = 0;
    try { lvl = Number(state.level_peak ?? state.level) || 0; } catch (_) {}
    const target = Math.min(1, Math.max(0, lvl)), tau = target > env ? .008 : .075;
    env += (target - env) * (1 - Math.exp(-dt / tau));
    if (target < .003 && env < .003) env = 0;
    if (target > .03) lastSound = t;
    const idle = still.matches || t - lastSound > 1000;
    rest += ((idle ? 1 : 0) - rest) * (1 - Math.exp(-dt / (idle ? .6 : .05)));
    const b = still.matches ? .6 : env;
    const lum = k => { const [r, lo, hi] = LUM[k]; return rest * r + (1 - rest) * (lo + (hi - lo) * b); };
    const key = lum('led').toFixed(3) + lum('pool').toFixed(3) + lum('bulb').toFixed(3);
    if (key !== shown) {
      shown = key;
      if (!pulsers) pulsers = { led: [...root.querySelectorAll('.ch-led')], pool: [...root.querySelectorAll('.ch-lt.ch-pulse')], bulb: [...root.querySelectorAll('.ch-bulb')] };
      for (const k of ['led', 'pool', 'bulb']) {
        const v = lum(k).toFixed(3);
        for (const e of pulsers[k]) e.style.opacity = v;
      }
    }
    skipVit(t, env, rest);                                            // Skip : sa tête, son cœur, ses yeux (ui/chambre/skip.js)
    raf = open ? requestAnimationFrame(pulse) : 0;
  }
  window.addEventListener('phospho-theremine', e => {
    const playing = !!(e.detail && e.detail.on);
    root.classList.toggle('ch-th-away', playing);
    if (open && !playing) setTimeout(load, 600);
  });
  // Le lit, pour Phospho (ui/phospho/lit.js) : en points de l'écran, le milieu et le haut de l'oreiller (x, y), la largeur de
  // sa tête (w) et la ligne de la couette (couette). null tant que la chambre n'est pas posée (fermée, ouverture ou sortie en cours).
  function lit() {
    if (!open || busy || root.hidden || anims.some(a => a.playState === 'running')) return null;
    const t = litTete.getBoundingClientRect(), c = litCouette.getBoundingClientRect();
    if (!t.width || !c.width) return null;
    return { x: (t.left + t.right) / 2, y: t.top, w: t.width, couette: c.top };
  }
  window.chambre = { show, hide, get open() { return open; }, flapWrap, flapTitle,
    villePrete, villeRue, villeRuePrete, villeRame, villeTablier, villeEscalators, villeMarches, villeSprite, villeVehicules, villeTrafic, villeTraficRegles: VILLE_TRAFIC, villeArene: VILLE_ARENE, villeBoulevard: VILLE_BOULEVARD, villePalette, villePhase: phase, villeTaille: { W: VILLE_W, H: VILLE_H },   // pour l'écran de la ville (ui/ville/)
    ville: villePixels, lit, derriere, lire, signes, skip: skipCalcul };
  // La ville du mur est calculée une première fois au calme, après le chargement : l'ouverture de la chambre ne l'attend pas.
  (window.requestIdleCallback || (f => setTimeout(f, 3000)))(() => { try { villePrete(phase()); } catch (_) {} }, { timeout: 10000 });
  window.addEventListener('keydown', e => {
    if (e.ctrlKey || e.altKey || e.metaKey || e.repeat) return;
    if (e.target.closest && e.target.closest('input, select, textarea, [contenteditable]')) return;
    if (window.generique && window.generique.open) return;   // le générique défile par-dessus : il garde les touches
    const k = e.key.toLowerCase();
    if (k === 'r') { e.preventDefault(); e.stopImmediatePropagation(); open && !busy ? hide() : show(); return; }
    if (!open) return;
    if (k === 'escape') { e.preventDefault(); e.stopImmediatePropagation(); !off.hidden ? closeOff() : carnetOuvert() ? carnetMontrer(false) : reading ? closeReader() : hide(); }
    else if (reading && (k === 'arrowleft' || k === 'arrowright')) { e.preventDefault(); e.stopImmediatePropagation(); stepReader(k === 'arrowleft' ? -1 : 1); }
    else if (k === 'i') { e.preventDefault(); e.stopImmediatePropagation(); setInv(inv.hidden); }
    else if (k === 'k' && !busy && !cnBtn.hidden) { e.preventDefault(); e.stopImmediatePropagation(); carnetMontrer(!carnetOuvert()); }   // le carnet des signes (langue_carnet.js)
  }, true);
})();
