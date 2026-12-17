  // ── Skip monte la garde (17 décembre) : il réagit à Windows Defender (skip_garde.py, SSE « skip_garde ») ──
  // analyse : son auréole devient un arc qui tourne, sa tête balaie la pièce. Fini : il te regarde, tout redevient normal.
  // téléchargement (analyse avec un « objet ») : le fichier en hologramme ASCII au-dessus de sa main (skip_fichier.js) ; il baisse
  //   la tête et le lit de gauche à droite. C'est propre : l'hologramme se défait vers le haut.
  // menace : ses lumières et les rubans de la pièce prennent la couleur d'alerte du thème (--amb), auréole entière qui bat
  //   avec son cœur, regard droit sur toi ; Phospho saute se cacher derrière lui (ui/phospho/cachette.js). La chambre s'ouvre
  //   toute seule, sauf en partie ou si un autre écran est ouvert.
  // garde (protection coupée) : mêmes couleurs, plus calme, il ne te quitte pas des yeux.
  // Clic sur lui pendant menace ou garde : POST /api/skip/garde/vu (Sécurité Windows s'ouvre), pas de morceau suivant.
  // Appelé par skip.js : skipGardeAlerte (couleur), skipGardeCible (tête), skipGardeCoeur, skipGardeTour (auréole), skipGardeClic.
  // Essai : python3 skip_garde.py --essai. Test : node --test test_phosphor_skip_garde.cjs
  const SKG = { TOUR: 2400, ARC: .3, BALAYE: 6800, PAS: 40, FIGE: 1600, ETATS: ['calme', 'analyse', 'menace', 'garde'] };
  const skG = { etat: 'calme', n: -1, t: 0, pasA: 0, angle: 0, fige: 0, clicA: 0, objet: null };
  const skipGardeAlerte = () => skG.etat === 'menace' || skG.etat === 'garde';
  // Pendant une analyse, e ms après le début : où va sa tête [colonne, rang], d'un bout de la pièce à l'autre.
  const skipBalaye = e => [(SKIP.cols - 1) * (.5 - .5 * Math.cos(e / SKG.BALAYE * 2 * Math.PI)), 1.2 + 1.1 * Math.sin(e / SKG.BALAYE * 4 * Math.PI)];
  // Il lit le fichier, e ms après le début : la tête baissée, de gauche à droite, retour rapide à la ligne.
  // Pendant le geste, il suit sa main des yeux.
  const skipLit = e => e < SKB.REVELE ? [7.4 - 5.6 * skDoux((e - SKB.LEVE) / SKB.BALAIE), 2.4] : [1.4 + 2.8 * Math.min(1, ((e - SKB.REVELE) % 1500) / 1250), 2.2];
  // Où il regarde pendant qu'il garde, ou null (comme d'habitude)
  function skipGardeCible(now, toi, demi) {
    const e = now - skG.t;
    if (skG.etat === 'calme') return null;
    if (skG.etat === 'analyse') return still.matches ? (skG.objet ? [3, 3] : skipVers(toi, demi)) : skG.objet ? skipLit(e) : skipBalaye(e);
    if (skG.etat === 'menace' && e % 14000 > 2600 && e % 14000 < 4200) return [4, 2];          // un coup d'œil vers son épaule : Phospho est bien là ?
    return skipVers(toi, demi);
  }
  // Son cœur pendant qu'il garde : { bpm, bas, haut }, ou null
  const SKG_COEUR = { analyse: { bpm: 66, bas: .62, haut: .38 }, menace: { bpm: 112, bas: .5, haut: .5 }, garde: { bpm: 72, bas: .6, haut: .4 } };
  const skipGardeCoeur = () => SKG_COEUR[skG.etat] || null;
  // Son auréole, toutes les 40 ms. Vrai : elle est à lui, pas au morceau en cours.
  function skipGardeTour(now, bat) {
    const fin = skG.fige && now - skG.fige < SKG.FIGE;
    if (skG.etat === 'calme' && !fin) { if (skG.fige) { skG.fige = 0; skTour = -1; } return false; }
    if (!skAurT || now - skG.pasA < SKG.PAS) return true;
    const dt = skG.pasA ? Math.min(200, now - skG.pasA) : 0;
    skG.pasA = now;
    if (skipGardeAlerte()) skipAureole(1, 0, still.matches ? .9 : .45 + .55 * bat, false);
    else if (skG.etat === 'analyse') { if (!still.matches) skG.angle = (skG.angle + dt / SKG.TOUR) % 1; skipAureole(SKG.ARC, skG.angle, 1, true); }
    else skipAureole(SKG.ARC, skG.angle, 1 - (now - skG.fige) / SKG.FIGE, false);       // arrêtée en route : elle s'éteint là où elle est
    return true;
  }
  // Son épaule (à gauche de l'écran), pour cacher Phospho derrière : le haut du corps, colonne par colonne, de la pointe au cou.
  const SKG_EPAULE = { de: 64, a: 180, milieu: 119, haut: 45 };     // dans la toile du corps (SKIP.corps)
  let skProfil = null;
  function skipProfil(forme, l, h) {
    const o = [];
    for (let i = SKG_EPAULE.de; i <= SKG_EPAULE.a; i += 4) { let j = 0; while (j < h && forme[j * l + i] < 110) j++; o.push([i, Math.min(j, 90)]); }
    return o;
  }
  // En points de l'écran : { profil: [[x, y], ...], x (le milieu de l'épaule), y (son dessus), l (la place pour sa tête) }. null s'il n'est pas posé.
  function derriere() {
    if (!open || busy || root.hidden || !skPl || !skEl.classList.contains('ch-sk-la') || anims.some(a => a.playState === 'running')) return null;
    const S = SKIP, E = SKG_EPAULE, r = skEl.getBoundingClientRect();
    if (!r.width) return null;
    skProfil = skProfil || skipProfil(skPl.corps.forme, S.corps.l, S.corps.h);
    const kx = r.width / S.l / S.ech, ky = r.height / S.h / S.ech, pt = ([x, y]) => [r.left + (S.corps.x + x) * kx, r.top + (S.corps.y + y) * ky];
    const [x, y] = pt([E.milieu, E.haut]);
    return { profil: skProfil.map(pt), x, y, l: (E.a - E.de) * kx };
  }
  // Un autre écran est ouvert, ou une partie : la chambre ne s'ouvre pas toute seule
  function skipOccupe() {
    if (document.hidden || skDort()) return true;
    let v = null; try { v = valState && valState.live && valState.live.state; } catch (_) {}
    if (v === 'PREGAME' || v === 'INGAME') return true;
    const w = $('wrapped'), p = $('phospho-tv');
    return ['labo', 'dressing', 'ville', 'blindtest', 'rythme', 'classement', 'generique', 'zapping', 'deathmap', 'reglages'].some(k => window[k] && window[k].open)
      || !!(w && !w.hidden) || !!(p && p.classList.contains('on'));
  }
  // Un nouvel état. neuf : il vient d'arriver (false : lu au chargement de la page, sans mise en scène)
  function skipGarde(d, neuf) {
    if (!d || !SKG.ETATS.includes(d.etat) || (d.n === skG.n && d.etat === skG.etat)) return;
    const avant = skG.etat, now = performance.now(), objet = d.etat === 'analyse' && /^[a-z0-9]{1,7}$/.test(d.objet || '') ? d.objet : null;
    skG.n = d.n;
    if (objet !== skG.objet) { skG.objet = objet; skipFiche(objet, d.etat === 'menace' ? 'louche' : d.fin); }
    if (d.etat === avant) return;
    skG.etat = d.etat; skG.t = now; skOeil = null; skProchain = now + 15000;
    skG.fige = d.etat === 'calme' && avant === 'analyse' && d.fin === 'arret' ? now : 0;
    skTour = -1;                                                    // l'auréole reprend le morceau quand il a fini
    root.classList.toggle('ch-alerte', skipGardeAlerte());
    if (skipGardeAlerte()) root.style.setProperty('--alr', skipRgb(getComputedStyle(document.body).getPropertyValue('--amb')));
    const c = window.phosphoCache;
    if (d.etat === 'menace') {
      if (neuf && !open && !skipOccupe()) show();
      if (c) c.cacher();
    } else if (avant === 'menace' && c) c.sortir();
    if (d.etat === 'calme' && neuf) { skOeil = 'toi'; skFin = now + 2600; skCligne = now; }
  }
  const skipRgb = hex => { const m = /^#([0-9a-f]{6})$/i.exec(String(hex).trim()); return m ? [0, 2, 4].map(i => parseInt(m[1].slice(i, i + 2), 16)).join(',') : '255,194,77'; };
  // La chambre s'ouvre pendant une menace : Phospho va se cacher (start, ouverture.js)
  function skipGardeEntree() { if (skG.etat === 'menace' && window.phosphoCache) window.phosphoCache.cacher(); }
  // Clic sur lui pendant une alerte. Vrai : c'est fait, pas de morceau suivant.
  function skipGardeClic(now) {
    if (!skipGardeAlerte()) return false;
    if (now - skG.clicA < 1500) return true;
    skG.clicA = now;
    fetch('/api/skip/garde/vu', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }).catch(() => {});
    return true;
  }
  window.addEventListener('boxscreen:skip_garde', e => skipGarde(e.detail, true));
  // Au chargement, puis toutes les 20 s : un évènement perdu pendant une coupure du SSE ne le laisse pas en alerte
  async function skipGardeLire() {
    if (document.hidden) return;
    try { const r = await fetch('/api/skip/garde', { cache: 'no-store' }); if (r.ok) skipGarde(await r.json(), false); } catch (_) {}
  }
  skipGardeLire(); setInterval(skipGardeLire, 20000);
