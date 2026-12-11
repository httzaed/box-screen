  // ── Au lit (11 décembre) : après le générique de bonne nuit, il va se coucher dans son lit, dans la chambre ──
  // Le générique vu jusqu'à la dernière carte (« Bonne nuit ») : la chambre s'ouvre, il bâille, il saute dans son lit.
  // La tête sur l'oreiller de gauche, à côté de sa peluche, la couette jusqu'aux épaules (clip-path : ce qui est plus bas
  // que le revers de la couette à l'écran est caché), et il ronfle. La chambre baisse ses lumières (phospho-au-lit sur body).
  // Il dort jusqu'à ce que tu cliques sur lui : il sursaute, s'étire, saute du lit, revient à sa place et te dit un mot.
  // Au lit, seul son dessin se clique (classe au-lit) : le carnet et la peluche de la chambre restent cliquables.
  // Rien d'autre ne le réveille (souris, clavier, caméra), sauf un match de Valorant qui commence.
  // Chambre fermée pendant qu'il dort (Échap, R, labo, dressing) : il dort assis à sa place, comme le gros dodo ;
  // chambre rouverte : il retourne au lit. Ce qui arrive pendant qu'il dort attend son réveil : la bulle du serveur
  // (briefing, ménage...), le labo de la nuit, le spectacle du thérémine.
  // La place du lit vient de la chambre : window.chambre.lit() (ui/chambre/ouverture.js, repères dans decor.js).
  // Sa taille et sa place d'avant sont gardées ici, jamais enregistrées. À la main : phosphoLit.coucher(), phosphoLit.reveiller().
  // Test : node --test test_phosphor_lit.cjs
  const LIT_TETE = 272, LIT_ENFONCE = 18;           // largeur de sa tête dans le dessin ; elle s'enfonce de 18 unités dans l'oreiller
  const LIT_BAS_TETE = 304, LIT_PIEDS = 516;          // bas de la tête, semelles : distance au haut de sa boîte (unités du dessin)
  const LIT_MS = { BAILLE: 2600, SAUT: 900, DESCENTE: 450, MONTE: 420, RETOUR: 800, ATTENTE: 6000, ENDORT: 2200 };
  const lit = { dort: false, phase: '', phaseAt: 0, depuis: 0, auLit: false, saved: null, coucheAt: 0, coupe: 0,
                anim: 0, clip: null, timers: [], labo: false, bulle: null };
  // Des Z qui montent au-dessus de sa tête quand il dort au lit (style dans phospho.css)
  const litZ = document.createElement('div');
  litZ.id = 'phospho-zz'; litZ.setAttribute('aria-hidden', 'true'); litZ.innerHTML = '<i>Z</i><i>z</i><i>z</i>';
  document.body.appendChild(litZ);
  // phase : 'attente' (il bâille, la chambre s'ouvre), 'saut' (vers le lit), 'lit' (il dort : au lit, ou assis à sa place
  // si la chambre est fermée), 'reveil' (sursaut puis étirement, au lit), 'sortie' (il saute du lit) ; '' : réveillé.
  function litDort() { return lit.dort; }
  const litPhase = p => { lit.phase = p; lit.phaseAt = now(); };
  const litLater = (fn, ms) => { lit.timers.push(setTimeout(fn, ms)); };
  // Ce qu'il fait pendant ce temps (lu par wanted(), dans occupations.js), ou null s'il est réveillé
  function litEtat() {
    if (!lit.dort) return null;
    const e = now() - lit.phaseAt;
    if (lit.phase === 'saut' || lit.phase === 'sortie') return { face: 'content', pose: 'attrape' };
    if (lit.phase === 'reveil') return e < 650 ? { face: 'surpris', pose: 'sursaut' } : { face: 'fatigue', pose: 'etire' };
    if (lit.phase === 'attente') return e < LIT_MS.BAILLE ? { face: 'fatigue', pose: 'etire' } : { face: 'fatigue', pose: 'repos' };
    if (lit.auLit) return { face: now() - lit.coucheAt < LIT_MS.ENDORT ? 'fatigue' : 'dodo', pose: 'couche' };
    return { face: 'dodo', pose: 'assis' };
  }
  // Ce que dit la chambre : null si elle n'est pas posée
  function litGeo() {
    try {
      const g = window.chambre && typeof window.chambre.lit === 'function' ? window.chambre.lit() : null;
      return g && g.w > 4 && isFinite(g.x + g.y + g.couette) ? g : null;
    } catch (e) { return null; }
  }
  // Sa boîte quand il est couché : la tête (LIT_TETE unités) de la largeur du repère, centrée, posée sur l'oreiller
  function litCible(g) {
    const w = clamp(g.w * 420 / LIT_TETE, 60, 360), k = w / 420;
    return { x: g.x - 210 * k, y: g.y + (LIT_ENFONCE - LIT_BAS_TETE) * k, w };
  }
  // La couette : tout ce qui est plus bas que la ligne y (écran) est caché
  function litClip(y) {
    if (y == null) { if (lit.clip !== null) { root.style.clipPath = ''; lit.clip = null; } return; }
    const cut = Math.round(y) - Math.round(pos.y);
    const v = `polygon(${-W}px ${-H}px, ${2 * W}px ${-H}px, ${2 * W}px ${cut}px, ${-W}px ${cut}px)`;
    if (v !== lit.clip) { root.style.clipPath = v; lit.clip = v; }
  }
  function litPoser(g) {
    const c = litCible(g);
    if (Math.abs(c.w - W) > 0.5) setSize(c.w, false);
    const k = W / 420, x = g.x - 210 * k, y = g.y + (LIT_ENFONCE - LIT_BAS_TETE) * k;
    if (Math.abs(x - pos.x) > 0.5 || Math.abs(y - pos.y) > 0.5) { pos.x = x; pos.y = y; place(); }
    lit.coupe = g.couette; litClip(g.couette);
  }
  // Un saut en arc de « de » vers « vers » ({ x, y, w }), en ms ; chaque(p) à chaque image, fin() à l'arrivée
  function litSaut(de, vers, ms, haut, chaque, fin) {
    cancelAnimationFrame(lit.anim);
    const t0 = performance.now();
    const pas = t => {
      const p = reduce.matches ? 1 : clamp((t - t0) / ms, 0, 1), e = p < .5 ? 2 * p * p : 1 - 2 * (1 - p) * (1 - p);
      setSize(de.w + (vers.w - de.w) * e, false);
      pos.x = de.x + (vers.x - de.x) * e;
      pos.y = de.y + (vers.y - de.y) * e - haut * Math.sin(Math.PI * p);
      place();
      if (chaque) chaque(p);
      if (p < 1) lit.anim = requestAnimationFrame(pas);
      else { lit.anim = 0; if (fin) fin(); }
    };
    lit.anim = requestAnimationFrame(pas);
  }
  const litIci = () => ({ x: pos.x, y: pos.y, w: W });
  // Il saute dans son lit : au-dessus de la couette d'abord, puis il glisse dessous
  function litAller(g) {
    if (!lit.saved) lit.saved = litIci();
    hideBulle();
    litPhase('saut');
    const fin = litCible(g), k = fin.w / 420;
    const dessus = { x: fin.x, y: g.couette - LIT_PIEDS * k - 4, w: fin.w };
    litSaut(litIci(), dessus, LIT_MS.SAUT, clamp(50 + Math.abs(pos.x - fin.x) * 0.08, 50, 140), null, () => {
      lit.auLit = true; lit.coucheAt = now(); lit.coupe = g.couette;
      root.classList.add('au-lit'); document.body.classList.add('phospho-au-lit');
      litPhase('lit');
      litSaut(litIci(), fin, LIT_MS.DESCENTE, 0, () => litClip(lit.coupe), () => { const g2 = litGeo(); if (g2) litPoser(g2); });
    });
  }
  // Hors du lit, sans bouger (le reste décide où il va)
  function litDuLit() {
    litClip(null); lit.auLit = false;
    root.classList.remove('au-lit'); document.body.classList.remove('phospho-au-lit'); litZ.classList.remove('on');
  }
  // Les Z, une fois endormi : près du coin haut droit de sa tête penchée, à sa taille
  function litZzz() {
    const on = lit.dort && lit.auLit && lit.phase === 'lit' && !lit.anim && now() - lit.coucheAt >= LIT_MS.ENDORT && !root.hidden;
    if (on !== litZ.classList.contains('on')) litZ.classList.toggle('on', on);
    if (!on) return;
    const k = W / 420;
    litZ.style.transform = `translate(${Math.round(pos.x + 372 * k)}px, ${Math.round(pos.y + 90 * k)}px)`;
    litZ.style.fontSize = Math.round(clamp(W * 0.17, 14, 40)) + 'px';
  }
  // La chambre se ferme pendant qu'il dort : il retourne à sa place, endormi (assis, comme le gros dodo)
  function litQuitter() {
    cancelAnimationFrame(lit.anim); lit.anim = 0;
    litDuLit();
    const s = lit.saved; lit.saved = null;
    if (s) { setSize(s.w, false); pos.x = s.x; pos.y = s.y; place(); }
    if (lit.phase === 'saut') litPhase('lit');
  }
  function litOuvrirChambre() {
    try { if (window.labo && window.labo.open) window.labo.hide(); } catch (e) {}
    try { if (window.chambre && !window.chambre.open) window.chambre.show(); } catch (e) {}
  }
  // Au lit ! (fin du générique de bonne nuit)
  function litCoucher(encore) {
    if (root.hidden || visiting || gameForMood()) return;
    if (lit.dort) { if (!lit.auLit && lit.phase === 'lit') litOuvrirChambre(); return; }   // il dort déjà : il retourne au lit
    if (lyr.on) {                                                // paroles en grand écran : on les referme d'abord
      if (encore) return;
      if (typeof window.lyricsOnlySet === 'function') window.lyricsOnlySet(false); else lyricsClose();
      setTimeout(() => litCoucher(true), 1800);
      return;
    }
    if (th.on) thStop(true);
    lit.timers.forEach(clearTimeout); lit.timers = [];
    lit.dort = true; lit.depuis = now(); lit.saved = null;
    reaction = null; hideBulle();
    litPhase('attente');
    sfx('baille');
    litOuvrirChambre();
  }
  // Ce qu'il dit en se réveillant : selon l'heure, et s'il venait juste de s'endormir
  function litPhrase() {
    const h = new Date().getHours();
    // (espace insécable avant « ? » et « ! » : jamais seuls au bout d'une ligne de la bulle)
    if (now() - lit.depuis < 20 * 60000) return pickOne(['Hein\u00a0? Je venais de m’endormir, Hedi… Tu dors pas, toi\u00a0?', 'Déjà\u00a0? Je venais juste de fermer les yeux, Hedi. Il se passe quoi\u00a0?']);
    if (h >= 6 && h < 12) return pickOne(['Mmh… bonjour Hedi. Bien dormi\u00a0?', 'Bonjour Hedi\u00a0! C’est déjà le matin\u00a0?']);
    if (h < 6) return pickOne(['Il fait encore nuit, Hedi… Tu me réveilles pour quoi\u00a0?', 'Mmh… Hedi\u00a0? Il est quelle heure\u00a0?']);
    return pickOne(['Mmh… Hedi\u00a0? J’ai dormi combien de temps\u00a0?', 'Oh, Hedi\u00a0! J’ai raté quelque chose\u00a0?']);
  }
  // Réveil : ton clic (auto = false), ou un match qui commence (auto = true, plus court)
  function litReveil(auto) {
    if (!lit.dort || lit.phase === 'reveil' || lit.phase === 'sortie') return;
    cancelAnimationFrame(lit.anim); lit.anim = 0;
    lit.timers.forEach(clearTimeout); lit.timers = [];
    const phrase = auto ? 'Hein\u00a0? Une partie\u00a0? J’arrive, Hedi\u00a0!' : litPhrase();
    if (!lit.auLit) { litFin(!auto, phrase); return; }           // il dormait assis à sa place
    const g = litGeo(); if (g) litPoser(g);                      // une descente coupée : il finit de se poser
    litPhase('reveil');
    if (!auto) litLater(() => sfx('baille'), 650);
    litLater(() => litSortir(phrase), auto ? 650 : 2600);
  }
  // Il sort du lit : il remonte au-dessus de la couette, puis saute jusqu'à sa place
  function litSortir(phrase) {
    if (!lit.dort) return;
    if (!lit.auLit) { litFin(false, phrase); return; }           // la chambre s'est fermée entre-temps : il est déjà à sa place
    litPhase('sortie');
    const k = W / 420, s = lit.saved || { x: innerWidth - W - 28, y: innerHeight - H - 20, w: 120 };
    litSaut(litIci(), { x: pos.x, y: lit.coupe - LIT_PIEDS * k - 4, w: W }, LIT_MS.MONTE, 0, () => litClip(lit.coupe), () => {
      litDuLit();
      litSaut(litIci(), s, LIT_MS.RETOUR, clamp(50 + Math.abs(pos.x - s.x) * 0.08, 50, 140), null, () => litFin(false, phrase));
    });
  }
  // Fin du sommeil. assis : il dormait assis à sa place (il sursaute et s'étire d'abord). phrase : ce qu'il te dit (rien : réveil sans un mot).
  function litFin(assis, phrase) {
    cancelAnimationFrame(lit.anim); lit.anim = 0;
    lit.timers.forEach(clearTimeout); lit.timers = [];
    const s = lit.saved;                                         // gardée tant qu'il n'est pas à sa place (au lit, ou en plein saut)
    litDuLit();
    if (s) {
      if (lyr.on && lyr.saved) lyr.saved = { x: s.x, y: s.y, w: s.w };   // paroles en grand écran : elles le rendront à sa place
      else { setSize(s.w, false); pos.x = s.x; pos.y = s.y; place(); }
    }
    lit.dort = false; lit.phase = ''; lit.saved = null;
    lastActivity = lastEvent = wokeAt = now(); sitNow = false; reaction = null;
    if (!phrase) return;
    const dire = () => { if (lit.dort) return; react('content', 'salut', 2600, 5, false); say(phrase, 4500); };
    if (assis) { wakeUp(); litLater(dire, 2950); } else dire();
    litLater(litApres, (assis ? 2950 : 0) + 4700);
  }
  // Ce qui attendait son réveil
  function litApres() {
    if (lit.dort) return;
    const b = lit.bulle; lit.bulle = null;
    if (b) say(b.text, b.ms, b.label);
    if (lit.labo) { lit.labo = false; try { if (window.labo && !window.labo.open) window.labo.show(); } catch (e) {} }
    thShow(false);                                               // sa leçon de thérémine, s'il en a une pas encore montrée
  }
  // Gardé pour son réveil (evenements.js) : { bulle: { text, ms, label } } ou { labo: true }
  function litGarder(quoi) {
    if (quoi && quoi.bulle) lit.bulle = quoi.bulle;
    if (quoi && quoi.labo) lit.labo = true;
  }
  // Ton clic sur lui (position.js) : il se réveille, sauf en plein saut
  function litClic() {
    if (lit.phase === 'lit' || lit.phase === 'attente') litReveil(false);
  }
  // 4 fois par seconde : il suit le lit (taille de la fenêtre), il quitte le lit si la chambre se ferme, il y retourne si elle s'ouvre
  function litTour() {
    litZzz();
    if (!lit.dort) return;
    if (lyr.on) { litFin(false, null); return; }                // paroles en grand écran : il n'est plus au lit
    if (gameForMood()) { litReveil(true); return; }              // un match commence : debout
    if (lit.anim || lit.phase === 'sortie') return;              // en plein saut
    const ouverte = document.body.classList.contains('chambre-open');
    if (lit.auLit && !ouverte) { litQuitter(); return; }
    if (lit.phase === 'attente' && now() - lit.phaseAt < LIT_MS.BAILLE) return;   // il bâille d'abord
    const g = ouverte ? litGeo() : null;
    if (g) { if (lit.auLit) litPoser(g); else if (lit.phase !== 'reveil') litAller(g); return; }
    if (lit.phase === 'attente' && now() - lit.phaseAt > LIT_MS.ATTENTE) litPhase('lit');   // pas de chambre : il dort à sa place
  }
  setInterval(litTour, 250);
  window.addEventListener('generique-fin', e => { if (e.detail && e.detail.fin) setTimeout(() => litCoucher(false), 300); });
  window.phosphoLit = { coucher: () => litCoucher(false), reveiller: () => litReveil(false), get dort() { return lit.dort; }, get phase() { return lit.phase; },
    get attend() { return { bulle: lit.bulle ? lit.bulle.text : null, labo: lit.labo }; } };
