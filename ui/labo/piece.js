(() => {
  const root = document.getElementById('labo');
  if (!root) return;
  const world = document.getElementById('lb-world'), warp = document.getElementById('lb-warp');
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  let open = false, busy = false, anims = [], ouvertA = 0;   // ouvertA : l'instant de la dernière ouverture

  // ── Entrée et sortie : les mêmes que la chambre (l'écran s'allume en une ligne, la pièce surgit du noir, puis repart) ──
  const FAR = 'translateZ(-2800px)';
  const GLITCH = [
    { opacity: 0, transform: 'translateY(0)' }, { opacity: .9, transform: 'translateY(-14%)' }, { opacity: .5, transform: 'translateY(9%)' },
    { opacity: .85, transform: 'translateY(-4%)' }, { opacity: .3, transform: 'translateY(17%)' }, { opacity: .7, transform: 'translateY(-11%)' },
    { opacity: .2, transform: 'translateY(6%)' }, { opacity: 0, transform: 'translateY(0)' }];
  const stopAnims = () => { anims.forEach(a => a.cancel()); anims = []; };
  const play = (el, frames, opts) => { const a = el.animate(frames, opts); anims.push(a); return a; };
  function show() {
    if (window.generique && window.generique.open) return;   // le générique défile par-dessus : on ne change pas de pièce dessous
    // Une seule pièce à la fois : la chambre se ferme (elle est dessinée au-dessus, on la voit repartir)
    try { if (window.chambre && window.chambre.open) window.chambre.hide(); } catch (_) {}
    stopAnims(); busy = false;
    lireFondateurs();
    open = true; root.hidden = false; ouvertA = performance.now();
    document.body.classList.add('labo-ici');               // Phospho passe au-dessus du labo tout de suite
    if (!raf) raf = requestAnimationFrame(pulse);
    drawCabines(); clearInterval(cabTimer); cabTimer = setInterval(drawCabines, 125);
    if (still.matches) { document.body.classList.add('labo-open'); return; }
    play(root, [
      { transform: 'scale(0, .004)', filter: 'brightness(4)' },
      { transform: 'scale(1, .004)', filter: 'brightness(4)', offset: .4 },
      { transform: 'scale(1, 1)', filter: 'brightness(1.8)', offset: .75 },
      { transform: 'none', filter: 'none' }], { duration: 460, easing: 'cubic-bezier(.3,0,.2,1)' })
      .finished.then(() => { if (open) document.body.classList.add('labo-open'); }, () => {});
    play(pixels ? pxc : world, [{ transform: FAR }, { transform: FAR, offset: .22 }, { transform: 'translateZ(40px)', offset: .86 }, { transform: 'none' }],
      { duration: 1500, easing: 'cubic-bezier(.22,.9,.3,1)' });
    play(warp, GLITCH, { duration: 900, delay: 260, easing: 'steps(9)' });
    root.querySelectorAll('.lb-hud, .lb-ck').forEach(el => play(el, [{ opacity: 0 }, { opacity: 0, offset: .7 }, { opacity: 1 }], { duration: 1500 }));
  }
  // Fermeture immédiate, sans animation (fin de la sortie, ou passage dans la chambre)
  function finish() {
    stopAnims(); busy = false;
    open = false; finNaissance(); root.hidden = true; document.body.classList.remove('labo-open'); document.body.classList.remove('labo-ici');
    cancelAnimationFrame(raf); raf = 0; lastT = 0;
    clearInterval(cabTimer); cabTimer = 0; brasPhase = -1;
  }
  function hide() {
    if (!open || busy) return;
    if (still.matches) { finish(); return; }
    stopAnims(); busy = true;
    const opt = { fill: 'forwards' };
    play(pixels ? pxc : world, [{ transform: 'none' }, { transform: 'translateZ(60px)', offset: .15 }, { transform: FAR }], { ...opt, duration: 700, easing: 'cubic-bezier(.55,0,.85,.35)' });
    play(warp, GLITCH, { ...opt, duration: 600, easing: 'steps(7)' });
    root.querySelectorAll('.lb-hud, .lb-ck').forEach(el => play(el, [{ opacity: 1 }, { opacity: 0 }], { ...opt, duration: 250 }));
    setTimeout(() => {
      if (!busy) return;
      document.body.classList.remove('labo-open');                     // le dashboard réapparaît derrière l'écran qui s'éteint
      play(root, [
        { transform: 'none', filter: 'none' },
        { transform: 'scale(1, .004)', filter: 'brightness(4)', offset: .55 },
        { transform: 'scale(0, .004)', filter: 'brightness(4)' }], { ...opt, duration: 320, easing: 'cubic-bezier(.6,0,.9,.5)' })
        .finished.then(() => { if (busy) finish(); }, () => {});
    }, 520);
  }
  const toggle = () => { open && !busy ? hide() : show(); };

  // ── Lumières : les rubans de LED battent avec les basses, comme dans la chambre (même enveloppe, mêmes valeurs) ──
  // [repos, minimum en musique, maximum en musique]. Sur les murs blancs, la lumière bleue est plus forte au repos (sinon elle se voit à peine).
  const LUM = { theme: { led: [.3, .05, 1], pool: [.7, .2, 1] }, blanc: { led: [.9, .15, 1], pool: [1, .25, 1] } };
  let raf = 0, env = 0, rest = 1, lastT = 0, lastSound = 0, shown = '', pulsers = null;
  let lumLed = .3, lumPool = .7;                         // les mêmes niveaux, gardés pour le style pixels (il les lit à chaque dessin)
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
    const lum = k => { const [r, lo, hi] = LUM[blanc ? 'blanc' : 'theme'][k]; return rest * r + (1 - rest) * (lo + (hi - lo) * b); };
    const key = lum('led').toFixed(3) + lum('pool').toFixed(3);
    lumLed = lum('led'); lumPool = lum('pool');
    if (key !== shown) {
      shown = key;
      if (!pulsers) pulsers = { led: [...root.querySelectorAll('.lb-led')], pool: [...root.querySelectorAll('.lb-lt.lb-pulse')] };
      for (const k of ['led', 'pool']) {
        const v = lum(k).toFixed(3);
        for (const e of pulsers[k]) e.style.opacity = v;
      }
    }
    raf = open ? requestAnimationFrame(pulse) : 0;
  }

  // ── Éclairage (touche E) : le thème du dashboard (vert, rouge en Valorant), ou le labo blanc à lumière bleue. Le choix est gardé. ──
  const lightBtn = document.getElementById('lb-light-btn');
  let blanc = false;
  function setBlanc(on) {
    blanc = !!on; shown = '';                                // les lumières reprennent leurs valeurs pour cet éclairage
    root.classList.toggle('lb-blanc', blanc);
    lightBtn.classList.toggle('lb-sel', blanc); lightBtn.setAttribute('aria-pressed', blanc ? 'true' : 'false');
    try { localStorage.setItem('labo-blanc', blanc ? '1' : '0'); } catch (_) {}
  }
  try { if (localStorage.getItem('labo-blanc') === '1') setBlanc(true); } catch (_) {}
  lightBtn.addEventListener('click', () => { setBlanc(!blanc); lightBtn.blur(); });

