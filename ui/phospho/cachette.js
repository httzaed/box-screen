  // ── Caché derrière Skip (17 décembre) ── Windows Defender a trouvé une menace (skip_garde.py) : Phospho saute dans le dos
  // de Skip, dans la chambre. Sa tête dépasse au-dessus de l'épaule : il tremble, il baisse la tête, il jette un œil.
  // C'est réglé : il ressort et revient à sa place.
  // Il est dessiné par-dessus la chambre : un clip-path suit l'épaule de Skip (window.chambre.derriere(), chambre/skip_garde.js).
  // Pas quand il dort, sur le bureau, en grand écran de paroles ou pendant une partie. Tu l'attrapes : il reste avec toi.
  // Sa place et sa taille d'avant sont gardées ici, jamais enregistrées. Test : node --test test_phosphor_skip_garde.cjs
  const CACHE_MS = { SAUT: 620, RETOUR: 760, ATTENTE: 9000 };
  const cache = { veut: false, on: false, phase: '', depuis: 0, saved: null, clip: '' };
  function cacheOn() { return cache.on; }
  function cacheGeo() {
    try { const g = window.chambre && window.chambre.derriere && window.chambre.derriere(); return g && g.profil.length > 4 && g.l > 10 ? g : null; } catch (e) { return null; }
  }
  // Sa boîte, caché : la tête (LIT_TETE unités) au-dessus de l'épaule. sort : de 0 (les yeux seulement) à 1 (tout le visage)
  const CACHE_YEUX = 172, CACHE_VISAGE = 236;                                      // ce qui dépasse : distance au haut de sa boîte (unités du dessin)
  function cacheCible(g, sort) {
    const w = clamp(g.l * 420 / LIT_TETE, 40, 360), k = w / 420;
    return { x: g.x - 200 * k, y: g.y - (CACHE_YEUX + (CACHE_VISAGE - CACHE_YEUX) * sort) * k, w };
  }
  // Tout ce qui est plus bas que l'épaule de Skip, ou à droite de son cou, est caché
  function cacheClip(g) {
    let v = '';
    if (g) {
      const p = g.profil.map(b => [Math.round(b[0] - pos.x), Math.round(b[1] - pos.y)]), a = p[0], z = p[p.length - 1];
      v = `polygon(${[[-W, -H], [z[0], -H], ...p.slice().reverse(), [-W, a[1]]].map(b => `${b[0]}px ${b[1]}px`).join(', ')})`;
    }
    if (v !== cache.clip) { root.style.clipPath = v; cache.clip = v; }
  }
  // Ce qu'il fait pendant ce temps (lu par wanted(), occupations.js)
  function cacheEtat() {
    if (!cache.on) return null;
    if (cache.phase !== 'la') return { face: 'surpris', pose: 'attrape' };
    return { face: (now() - cache.depuis) % 9000 < 7000 ? 'inquiet' : 'surpris', pose: 'repos' };
  }
  const cacheLibre = () => !root.hidden && !visiting && !lit.dort && !lyr.on && !gameForMood() && !dragging;
  function cacheAller(g) {
    if (th.on) thStop(true);
    cache.on = true; cache.phase = 'saut'; cache.saved = litIci();
    sfx('oh');
    litSaut(litIci(), cacheCible(g, 0), CACHE_MS.SAUT, clamp(40 + Math.abs(pos.x - g.x) * 0.08, 40, 110), p => { if (p > .72) cacheClip(g); }, () => { cache.phase = 'la'; cache.depuis = now(); });
  }
  // Il n'est plus caché. remettre : il retourne tout de suite à sa place (sans saut)
  function cacheFin(remettre) {
    if (!cache.on) return;
    cancelAnimationFrame(lit.anim); lit.anim = 0;
    cacheClip(null);
    const s = cache.saved;
    cache.on = false; cache.phase = ''; cache.saved = null;
    if (!remettre || !s) return;
    if (lyr.on && lyr.saved) { lyr.saved = { x: s.x, y: s.y, w: s.w }; return; }   // paroles en grand écran : elles le rendront à sa place
    setSize(s.w, false); pos.x = s.x; pos.y = s.y; place();
  }
  function cacheSortir() {
    cache.veut = false;
    if (!cache.on) return;
    if (cache.phase !== 'la' || !cacheLibre()) { cacheFin(true); return; }
    const s = cache.saved;
    cache.phase = 'sortie'; cacheClip(null);
    litSaut(litIci(), s, CACHE_MS.RETOUR, clamp(50 + Math.abs(pos.x - s.x) * 0.08, 50, 140), null, () => { cacheFin(true); lastActivity = lastEvent = now(); react('ouf', 'repos', 2600, 3); });
  }
  function cacheCacher() { cache.veut = now() + CACHE_MS.ATTENTE; }                // la chambre a ce temps-là pour s'ouvrir
  // 20 fois par seconde : il attend la chambre, il tremble, il suit Skip si la fenêtre change
  function cacheTour() {
    if (!cache.on) {
      if (!cache.veut) return;
      if (now() > cache.veut) { cache.veut = false; return; }
      const g = cacheLibre() && !lit.anim ? cacheGeo() : null;
      if (g) { cache.veut = false; cacheAller(g); }
      return;
    }
    if (dragging) { cacheFin(false); return; }                                     // tu l'attrapes : il reste où tu le poses
    if (!cacheLibre()) { cacheFin(true); return; }
    if (cache.phase !== 'la') return;
    const g = cacheGeo();
    if (!g) { if (!document.body.classList.contains('chambre-open')) cacheFin(true); return; }
    const e = now() - cache.depuis, sort = reduce.matches ? 0 : Math.max(0, Math.sin(e / 1500)) ** 2, c = cacheCible(g, sort);
    if (Math.abs(c.w - W) > .5) setSize(c.w, false);
    pos.x = c.x + (reduce.matches ? 0 : Math.sin(e / 37) * 1.2); pos.y = c.y; place(); cacheClip(g);
  }
  setInterval(cacheTour, 50);
  window.phosphoCache = { cacher: cacheCacher, sortir: cacheSortir, get on() { return cache.on; }, get phase() { return cache.phase; } };
