  // ── Skip bouge (17 décembre, demande de Hedi) : il respire, tape du pied gauche, pianote, met la main sur son cœur, fait coucou ──
  // Quatre planches calculées en 3D (skip/pied.webp, main.webp, coeur.webp, salut.webp : skip/source/mouv_lib.py), en couches comme le
  // corps. Une planche = une zone du corps et une suite d'images ; l'image 0 est sa pose de repos. Elles se posent dans ses toiles à
  // la place de ce bout du corps. Sans les planches, il respire seulement.
  // pied : en rythme, la pointe retombe pile sur le temps. main : une vague sur les doigts. coeur : quand Phospho est posé près de
  // lui. salut : quand tu ouvres la chambre (une fois par demi-heure), ou un clic sur lui quand rien ne joue.
  // Et sa tête hoche à chaque temps (skip/hoche.webp : les hauteurs entre celles de tete.webp).
  // Rien de tout ça pendant qu'il garde, qu'il inspecte un fichier (skip_geste.js) ou qu'il danse (skip_danse.js) ; figé pendant le
  // coup de noir (skipNoir, skip.js).
  const SKM = { PAS: 33, PAS_PIED: 14, RIPPLE: 85, MONTE: 720, SALUT: 640, VA: 230, SALUTS: 6, COUCOU: 30 * 60000,
    pied: { x: 195, y: 215, l: 125, h: 400, n: 7, plus: 13 }, main: { x: 330, y: 245, l: 85, h: 115, n: 8 },
    coeur: { x: 140, y: 50, l: 262, h: 320, n: 10 }, salut: { x: 0, y: -30, l: 180, h: 400, n: 13 } };
  // plus : la planche deux fois plus fluide (une image d'entre-deux après chacune). Combien d'images a celle-ci, 0 : pas la bonne.
  const skMouvN = (nom, p) => { const Z = SKM[nom], n = p.l / Z.l; return p.h === Z.h * 5 && (n === Z.n || n === Z.plus) ? n : 0; };
  const SKM_NOMS = ['pied', 'main', 'coeur', 'salut'];
  // Hauteur de la pointe du pied (0 à 1) selon où on en est dans le temps (0 à 1) : au sol, elle monte, elle retombe pile sur le suivant.
  const skPied = p => p < .34 ? 0 : p < .7 ? skDoux((p - .34) / .36) : p < .87 ? 1 : Math.max(0, 1 - (p - .87) / .12);
  // L'image du pied à montrer. n : combien la planche en a ; b : le rythme, ou null (le pied redescend) ; ici : l'image de maintenant.
  const skPiedOu = (n, b, ici) => ici + Math.max(-5, Math.min(2, (b === null ? 0 : Math.round((n - 1) * skPied(b - Math.floor(b)))) - ici));
  // ── Sa tête hoche ── Entre deux hauteurs de tete.webp (un rang), deux crans de plus. En bas pile sur le temps, plus bas un temps sur deux.
  const SKH = { CRANS: [1, 2, 4, 5, 7, 8] };
  const skHoche = b => { const p = b - Math.floor(b), v = p < .3 ? 1 - skDoux(p / .3) : p > .72 ? skDoux((p - .72) / .26) : 0; return Math.round(v * (Math.floor(p > .72 ? b + 1 : b) % 2 ? 3 : 4)); };
  // pl : ses têtes (tetes, yeux) ; ici : [colonne, rang] ; k : de combien de crans il baisse la tête. → le n° de la tête à montrer
  function skTeteN(pl, ici, k) {
    const C = SKIP.cols; let r = ici[1] * 3 + (pl.hoche ? k : 0);
    if (r > 9) r = 18 - r;                                             // déjà tout en bas : il la relève
    return (r % 3 ? C * (SKIP.rangs + SKH.CRANS.indexOf(r)) : C * r / 3) + ici[0];
  }
  async function skHocheLire(pl) {
    try {
      const p = await skipLirePlanche('hoche'), T = SKIP.tete, N = SKH.CRANS.length;
      if (pl.hoche || p.l !== T.l * SKIP.cols || p.h !== T.h * N * (SKIP.couches.length + 1)) return;
      for (let j = 0; j < N; j++) for (let i = 0; i < SKIP.cols; i++) {
        const c = {}, la = n => skipBout(p, i * T.l, (n * N + j) * T.h, T.l, T.h);
        SKIP.couches.forEach((k, n) => { c[k] = la(n); });
        pl.tetes.push(c); pl.yeux.push(la(SKIP.couches.length));
      }
      pl.hoche = true;
    } catch (_) {}                                                     // pas encore calculée : il ne hoche pas
  }
  // Quelle image pour un geste commencé il y a e ms. fin : quand il a commencé à redescendre (ms après le début), ou Infinity.
  function skMouvOu(nom, e, fin = Infinity) {
    const M = SKM;
    if (nom === 'main') { const i = Math.floor(e / M.RIPPLE); return { image: i < M.main.n ? i : 0, fini: i >= M.main.n }; }
    const haut = nom === 'coeur' ? M.coeur.n - 1 : 7, dur = nom === 'coeur' ? M.MONTE : M.SALUT;
    if (nom === 'salut') fin = Math.min(fin, dur + M.VA * M.SALUTS);
    if (e >= fin) { const i = Math.round(haut * (1 - (e - fin) / dur)); return { image: Math.max(0, i), fini: i <= 0 }; }
    if (e < dur) return { image: Math.round(haut * e / dur), fini: false };
    if (nom === 'coeur') return { image: haut, fini: false };
    const q = ((e - dur) / M.VA) % 2;                                  // il agite la main : 7 à 12, puis 12 à 7
    return { image: 7 + Math.round(5 * (q < 1 ? q : 2 - q)), fini: false };
  }
  // ── Le rythme, prolongé entre deux temps reçus (boxscreen:beat) : il faut lever le pied avant le temps ──
  const skR = { t: 0, b: 0, ms: 500, recu: -1e9, ecarts: [] };
  function skipTemps(t, n, bpm) {
    const ecart = t - skR.recu, ici = t - 50;                          // environ 50 ms de route
    if (ecart > 250 && ecart < 1200) { skR.ecarts.push(ecart); if (skR.ecarts.length > 8) skR.ecarts.shift(); skR.ms = skR.ecarts.slice().sort((a, b) => a - b)[skR.ecarts.length >> 1]; }
    if (typeof n === 'number') skR.b = n;
    else {
      if (bpm >= 60 && bpm <= 200) skR.ms = 60000 / bpm;
      if (ecart > 4000) skR.b = Math.ceil(skR.b);
      else { const B = skR.b + (ici - skR.t) / skR.ms; skR.b = B - (B - Math.round(B)) * .3; }
    }
    skR.t = ici; skR.recu = t;
    skArc.elan = Math.min(1, skArc.elan + .55);                        // les traits de l'auréole prennent un coup d'élan
  }
  // Où on en est, en temps (nombre à virgule), ou null si plus rien ne bat depuis « patience » temps. Sous les 140 à la minute : un temps ;
  // au-dessus, un sur deux.
  const skipRythme = (t, patience = 3) => t - skR.recu > patience * skR.ms ? null : (skR.b + (t - skR.t) / skR.ms) * (skR.ms < 430 ? .5 : 1);
  window.addEventListener('boxscreen:beat', e => {
    let bpm = 0; try { bpm = Number(state.bpm) || 0; } catch (_) {}
    skipTemps(performance.now(), e.detail && e.detail.n, bpm);
  });

  // ── Les 4 traits autour de son auréole tournent ── L'auréole est vue de biais : on tourne dans le plan de l'anneau (SKIP_ANNEAU).
  // Une toile à part, seul son transform bouge. Doucement au calme, un coup d'élan à chaque temps, vite en alerte.
  const skArc = { a: 0, elan: 0, dx: 0, dy: 0, vu: '' };
  function skAnneauTourne(a) {
    const C = SKIP_ANNEAU, c = Math.cos(a), s = Math.sin(a), det = C.ux * C.vy - C.vx * C.uy;
    const p = C.ux * c - C.vx * s, q = C.ux * s + C.vx * c, u = C.uy * c - C.vy * s, v = C.uy * s + C.vy * c;
    return [(p * C.vy - q * C.uy) / det, (u * C.vy - v * C.uy) / det, (q * C.ux - p * C.vx) / det, (v * C.ux - u * C.vx) / det];
  }
  function skipArcs(dt, dort) {
    skArc.elan *= Math.exp(-dt / .22);
    if (!still.matches) skArc.a = (skArc.a + dt * (skipGardeAlerte() ? 1.5 : (dort ? .04 : .13) + (dort ? 0 : 1.1 * skArc.elan))) % (2 * Math.PI);
    const d = `translate(${(skArc.dx / SKIP.ech).toFixed(1)}px,${(skArc.dy / SKIP.ech).toFixed(1)}px)`, v = d + ` matrix(${skAnneauTourne(skArc.a).map(x => x.toFixed(4)).join(',')},0,0)`;
    if (v === skArc.vu) return;
    skArc.vu = v; skArcs.style.transform = v; skAur.style.transform = skArc.dx || skArc.dy ? d : '';
  }
  // ── Il respire ── Tout son corps, depuis ses pieds : un peu plus haut quand il inspire, et un léger balancement (sur 4 temps en musique).
  const skS = { f: 0, b: 0, joue: 0, vu: '', cote: '' };
  // S : { f, b, joue }, l'état du souffle. Aussi pour Skip sur le dashboard (ui/tableau/skip_tableau.js).
  function skSouffleOu(S, dt, dort, b) {
    S.f = (S.f + dt / (dort ? 6.4 : 4.6)) % 1; S.joue += ((b === null ? 0 : 1) - S.joue) * (1 - Math.exp(-dt / .8));
    S.b = b === null ? S.b + dt * .6 : b;
    const haut = 1 + .0034 * Math.sin(S.f * 2 * Math.PI), pen = .16 * (1 - S.joue) * Math.sin(S.f * Math.PI * 2 * .5 - 1) + .3 * S.joue * Math.sin(S.b * Math.PI / 2);
    return `skewX(${pen.toFixed(3)}deg) scaleY(${haut.toFixed(5)})`;
  }
  function skipSouffle(dt, dort, b) {
    if (still.matches) return;
    const cote = skD.pas ? `translateX(${(-SKD.ECART * skD.pas).toFixed(1)}px) ` : '';      // il danse : un pas de côté, loin du mur
    const v = cote + '| ' + skSouffleOu(skS, dt, dort, b);
    if (v === skS.vu) return;
    skS.vu = v;
    const souffle = v.slice(cote.length + 1), pose = (e, z) => { e.style.transform = cote + `translateZ(${z}px)` + souffle; };
    pose(skEl, SKIP.z); pose(skPlan, SKIP.z + SKB_Z); pose(skScene, SKIP.z + 1);
    if (cote !== skS.cote) { skS.cote = cote; skOmbre.style.transform = cote + `translateZ(${SKIP.z + 110}px) rotateX(90deg)`; }
  }
  for (const e of [skEl, skPlan]) e.style.transformOrigin = 'center bottom';

  // Le sol s'allume un instant là où la pointe de son pied retombe
  const skChoc = document.createElement('div');
  skChoc.className = 'ch-flat ch-sk-choc'; skChoc.setAttribute('aria-hidden', 'true');
  Object.assign(skChoc.style, { left: `calc(100% - ${SKIP.x + 32}px)`, bottom: '0', width: '130px', height: '100px', opacity: 0, transformOrigin: 'center bottom', transform: `translateZ(${SKIP.z + 95}px) rotateX(90deg)` });
  world.insertBefore(skChoc, skEl);

  // ── Les planches ──
  const skM = { pl: {}, peint: new Map(), vue: { pied: 0, main: 0, coeur: 0, salut: 0 }, va: {}, pasA: 0, choc: -1e9, chocVu: '', piedA: 0, main: 0, hoche: 0, mesure: -1, phrase: -1, coucou: 0, pres: false };
  async function skipChargerMouv() {
    skHocheLire(skPl);
    for (const nom of SKM_NOMS) {
      try { const p = await skipLirePlanche(nom); if (skMouvN(nom, p)) skM.pl[nom] = p; } catch (_) {}   // pas encore calculée : il s'en passe
    }
  }
  // Une image en couches aux couleurs du thème : [peu de feu, feu fort, lumières]. b : sa place dans la toile (éclairage, skip.js)
  const skTrois = (c, Z, b = { x: SKIP.corps.x + Z.x, y: SKIP.corps.y + Z.y, l: Z.l, h: Z.h }) => [d => skipPeindre(c, skT, SK_FEU[0], d, b), d => skipPeindre(c, skT, SK_FEU[1], d, b), d => skipLumiere(c.lum, skT, d)].map(f => skToile(Z, f));
  // Le bas de son corps est dans l'ombre (SK_ECLAIRAGE) : plus la pointe du pied se lève, plus ses bords prennent la lumière
  // f : de 0 (au sol) à 1 (levée)
  function skPiedLumiere(c, f) {
    const Z = SKM.pied, b = { l: Z.l, h: Z.h }, de = 342 * Z.l, haut = skipContre(c.forme, { ...b, y: -Z.h });
    c.contre = skipContre(c.forme, { ...b, x: SKIP.corps.x + Z.x, y: SKIP.corps.y + Z.y });
    for (let n = de; n < haut.length; n++) c.contre[n] += haut[n] * .55 * f;
  }
  function skMouvImage(nom, i) {
    const cle = nom + i;
    if (!skM.peint.has(cle)) { const Z = SKM[nom], c = {}; SKIP.couches.forEach((k, n) => { c[k] = skipBout(skM.pl[nom], i * Z.l, n * Z.h, Z.l, Z.h); }); if (nom === 'pied') skPiedLumiere(c, i / (skMouvN(nom, skM.pl.pied) - 1)); skM.peint.set(cle, skTrois(c, Z)); }
    return skM.peint.get(cle);
  }
  // Les bouts du corps qui bougent en ce moment, par-dessus le corps au repos (aussi appelé par skipTete, dans la zone de la tête)
  function skipMouvFond(cx, k) {
    for (const nom of SKM_NOMS) {
      const i = skM.vue[nom], Z = SKM[nom], x = SKIP.corps.x + Z.x, y = SKIP.corps.y + Z.y;
      if (i) { cx.clearRect(x, y, Z.l, Z.h); cx.drawImage(skMouvImage(nom, i)[k], x, y); }
    }
  }
  function skipMouvPeindre(nom, i) {
    if (i === skM.vue[nom]) return;
    skM.vue[nom] = i;
    const Z = SKM[nom], T = SKIP.tete, x = SKIP.corps.x + Z.x, y = SKIP.corps.y + Z.y;
    [skBas, skFeu, skLum].forEach((cv, k) => {
      const cx = cv.getContext('2d');
      cx.save(); cx.beginPath(); cx.rect(x, y, Z.l, Z.h); cx.clip(); cx.clearRect(x, y, Z.l, Z.h);
      cx.drawImage(skCorps[k], SKIP.corps.x, SKIP.corps.y); skipMouvFond(cx, k); cx.restore();
    });
    if (x < T.x + T.l && x + Z.l > T.x && y < T.y + T.h) skipTete();   // la zone passe sous la tête
  }
  // Nouvelle couleur : on oublie les images peintes (drawSkip vient de repeindre le corps)
  function skipMouvTheme() { skM.peint.clear(); [skBas, skFeu, skLum].forEach((cv, k) => skipMouvFond(cv.getContext('2d'), k)); }
  function skipHocher(k) { if (k !== skM.hoche) { skM.hoche = k; if (skPl.hoche) skipTete(); } }
  // Tout de suite au repos : un autre geste prend la place
  function skipMouvStop() { skipHocher(0); for (const nom of SKM_NOMS) { delete skM.va[nom]; skipMouvPeindre(nom, 0); } if (+skM.chocVu) { skM.choc = -1e9; skM.chocVu = '0'; skChoc.style.opacity = 0; } }
  const skMouvLibre = () => !!skCorps && !still.matches && skG.etat === 'calme' && !skB.vue && !skB.quoi && !skF.g && !skDort() && !skipDanseOn();
  function skipMouv(nom, now) {
    if (!skM.pl[nom] || skM.va[nom] || !skMouvLibre() || (nom !== 'pied' && (skM.va.coeur || (nom === 'coeur' && (skM.va.salut || skM.va.main))))) return false;
    skM.va[nom] = { t: now, fin: Infinity };
    return true;
  }
  function skipSalut(now) { if (!skipMouv('salut', now)) return false; skOeil = 'toi'; skFin = now + 3200; return true; }
  // La chambre s'ouvre (start, ouverture.js) : coucou, une fois que la pièce est posée
  function skipMouvEntree() {
    let vu = 0; try { vu = Number(localStorage.getItem('skip-coucou')) || 0; } catch (_) {}
    skM.coucou = Date.now() - vu > SKM.COUCOU ? performance.now() + 1900 : 0;
  }
  // À chaque image (skipVit). b : où en est le rythme, ou null
  function skipBouge(t, b) {
    if (!skCorps) return;
    if (skB.quoi || skG.etat !== 'calme' || skF.g) { skipMouvStop(); return; }
    const libre = skMouvLibre(), phrase = b === null ? -1 : Math.floor(b / 16) % 4;
    if (skM.pl.pied && t - skM.piedA >= SKM.PAS_PIED) {                // le pied va vite : à chaque image de l'écran, le reste une sur deux
      skM.piedA = t;
      const ici = skM.vue.pied;
      skipMouvPeindre('pied', skM.va.coeur ? 0 : skPiedOu(skMouvN('pied', skM.pl.pied), libre && phrase !== 3 ? b : null, ici));
      if (ici && !skM.vue.pied && libre && b !== null) skM.choc = t;
    }
    if (t - skM.pasA < SKM.PAS) return;
    skM.pasA = t;
    skipHocher(libre && b !== null ? skHoche(b) : 0);
    if (skM.coucou && t > skM.coucou && libre && skM.pl.salut) {
      if (t > skM.coucou + 15000) skM.coucou = 0;
      else if (skipSalut(t)) { skM.coucou = 0; try { localStorage.setItem('skip-coucou', String(Date.now())); } catch (_) {} }
    }
    if (skDit && !skM.pres) skipMouv('coeur', t);                      // Phospho vient d'être posé contre lui
    skM.pres = skDit;
    // Les doigts : de temps en temps ; une phrase sur quatre, ils remplacent le pied, une vague par mesure
    const mesure = b === null ? -1 : Math.floor(b / 4);
    if (phrase === 3 ? mesure !== skM.mesure : t > skM.main) { if (skM.main || phrase === 3) skipMouv('main', t); skM.main = t + 9000 + Math.random() * 14000; }
    skM.mesure = mesure;
    for (const nom of ['main', 'coeur', 'salut']) {
      const v = skM.va[nom];
      if (!v) continue;
      const e = t - v.t;
      if (v.fin === Infinity && (!libre || nom === 'coeur' && e > 2800 && (!skPres || e > 7000))) v.fin = Math.max(e, nom === 'coeur' ? SKM.MONTE : SKM.SALUT);
      const o = skMouvOu(nom, e, v.fin);
      skipMouvPeindre(nom, o.image);
      if (o.fini) delete skM.va[nom];
    }
    const o = (.75 * Math.exp(-(t - skM.choc) / 170)).toFixed(2);
    if (o !== skM.chocVu) { skM.chocVu = o; skChoc.style.opacity = o; }
  }
  // Prêté à Skip sur le dashboard (ui/tableau/skip_tableau.js, par window.chambre.skip) : des calculs et des lectures, rien de la pièce.
  // Le rythme et « qui danse » vivent ici même chambre fermée (boxscreen:beat, boxscreen:gouts).
  Object.assign(skipCalcul, { SKM, SKM_NOMS, SKD, ANNEAU: SKIP_ANNEAU, traits: skipTraits, planche: skipLirePlanche, bout: skipBout, toile: skToile,
    mouvOu: skMouvOu, hoche: skHoche, hocheLire: skHocheLire, teteN: skTeteN, piedOu: skPiedOu, mouvN: skMouvN, piedLumiere: skPiedLumiere, rythme: skipRythme, souffle: skSouffleOu, anneauTourne: skAnneauTourne,
    danseQui: () => skD.qui, danseNom: skDanseNom, danseEntre: skDanseEntre, danseDebut: skDanseDebut, danseSuite: skDanseSuite, danseDit: skipDanseDit,
    SKB, SKG, gesteOu: skGesteOu, lit: skipLit, balaye: skipBalaye, holo: skHolo, parle: skipParle });
