  // ── Le cache-cache (17 décembre, choisi par Hedi) ── Phospho se cache, Skip le cherche (cache_cache.py).
  // Les cachettes ne sont PAS dans la page : le serveur n'envoie que celle de la partie en cours. Ne jamais les écrire ici,
  // dans une doc ou dans un test : Hedi veut les trouver lui-même.
  // Une cachette est le bord d'un élément, sur un écran (tableau, chambre, labo, ville, dressing). Il n'est visible que si cet écran
  // est ouvert et immobile : classe cc-absent sur #bonhomme sinon. Un clip-path cache ce qui est derrière le bord.
  // Clic sur lui : « Chut ! », et deux boutons, le couvrir ou le balancer. Sans réponse, il se recache et la partie continue.
  // Personne ne le trouve : il sort tout seul après CC.DUREE passées devant l'écran.
  // Il reste utile : s'il doit parler, sa bulle sort de sa place vide (placeBulle). Un match, le lit, le thérémine, une alerte,
  // une question qui attend ton clic : il revient tout de suite, et la partie ne compte pas.
  // Skip regarde window.phosphoJeu : il cherche partout, sauf au bon endroit. Essai : python3 cache_cache.py --essai.
  // Test : node --test test_phosphor_cachecache.cjs
  const CC = { DUREE: 25 * 60000, PRESENT: 120000, CHOIX: 12000, DOUTE: 3600, COUVERT: [18000, 32000], PRIS: 900, RETOUR: 760, RIRE: 4 * 60000, OEIL: [6000, 14000],
    HAUT: { peu: 108, vu: 232 }, COTE: { peu: 132, vu: 262 }, PIEDS: { peu: 44, vu: 92 } };   // ce qui dépasse, en unités du dessin (420 x 540) : caché, puis quand il jette un œil
  const cc = { on: false, n: 0, d: null, saved: null, phase: '', la: false, avant: null, clip: '', reste: 0, rire: 0, t: 0, oeil: 0, oeilFin: 0, sort: 0, choixA: 0, choixOu: null, finA: 0, toiA: 0, chut: '' };
  const ccChoix = document.createElement('div');
  ccChoix.id = 'cc-choix'; ccChoix.hidden = true;
  ccChoix.innerHTML = '<p></p><button type="button" data-fin="couvre">Je te couvre</button><button type="button" data-fin="balance">Skip, il est là !</button>';
  document.body.appendChild(ccChoix);
  function ccOn() { return cc.on; }
  const ccPost = async (quoi, corps) => {
    try { const r = await fetch('/api/cache/' + quoi, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corps) }); return r.ok ? await r.json() : null; } catch (e) { return null; }
  };
  // L'écran ouvert : le dernier ouvert passe devant
  function ccEcran() {
    const c = document.body.classList;
    for (const k of ['dressing', 'ville', 'labo', 'chambre']) if (window[k] && window[k].open) return c.contains(k + '-open') ? k : '';
    return c.contains('valo-show') ? '' : 'tableau';
  }
  // L'élément de la cachette, en points de l'écran : [gauche, haut, droite, bas]. null s'il n'est pas là.
  function ccAncre(d) {
    if (d.ancre === 'fenetre') return [0, 0, innerWidth, innerHeight];
    let r;
    if (d.ecran === 'ville') {
      if (window.ville.quartier !== d.quartier) return null;
      r = [...document.querySelectorAll('#ville .vl-rue .vl-l3')].map(e => e.getBoundingClientRect()).find(b => b.width && Math.abs(b.left) < 3);   // la rue posée pile sur l'écran : la ville ne défile plus
      if (!r) return null;
      const kx = r.width / 640, ky = r.height / 360, z = d.zone;
      return [r.left + z[0] * kx, r.top + z[1] * ky, r.left + z[2] * kx, r.top + z[3] * ky];
    }
    const e = document.querySelectorAll(d.ancre)[d.rang || 0];
    r = e && e.getBoundingClientRect();
    return r && r.width > 4 ? [r.left, r.top, r.right, r.bottom] : null;
  }
  // Sa boîte { x, y, w } et ce qu'on en voit { g, h, d, b } (points de l'écran, infini : pas de bord). sort : de 0 (caché) à 1 (il regarde). Pure.
  function ccCalcul(d, a, sort, hauteur) {
    const w = d.part ? (a[2] - a[0]) * d.part : d.taille * hauteur / 1080, k = w / 420, F = 1e5;
    const entre = o => (o.peu + (o.vu - o.peu) * sort) * k, X = a[0] + (a[2] - a[0]) * (d.x ?? .5), Y = a[1] + (a[3] - a[1]) * (d.y ?? .5);
    const vu = { g: -F, h: -F, d: F, b: F };
    if (d.cote === 'haut') { const bord = d.bord === 'bas' ? a[3] : a[1]; return { x: X - 210 * k, y: bord - entre(CC.HAUT), w, vu: { ...vu, b: bord } }; }
    if (d.cote === 'plafond') return { x: X - 210 * k, y: a[1] - 540 * k + entre(CC.HAUT), w, vu: { ...vu, h: a[1] }, envers: true };
    if (d.cote === 'bas') { const bord = a[1] + (a[3] - a[1]) * (d.bord_y ?? 1); return { x: X - 210 * k, y: bord - 516 * k + entre(CC.PIEDS), w, vu: { ...vu, h: bord } }; }
    if (d.cote === 'gauche') return { x: a[0] - entre(CC.COTE), y: Y - 190 * k, w, vu: { ...vu, d: a[0] } };
    if (d.cote === 'droite') return { x: a[2] - 420 * k + entre(CC.COTE), y: Y - 190 * k, w, vu: { ...vu, g: a[2] } };
    if (d.cote === 'hublot') return { x: X - 210 * k, y: (a[1] + a[3]) / 2 - 185 * k + (1 - sort) * 90 * k, w, vu: { g: a[0], h: a[1], d: a[2], b: a[3] } };
    return { x: X - 210 * k, y: Y - 516 * k, w, vu };                                        // dedans : les pieds sur le point
  }
  function ccClip(v) { if (v !== cc.clip) { root.style.clipPath = v; cc.clip = v; } }
  function ccPoser(c) {
    if (Math.abs(c.w - W) > .5) setSize(c.w, false);
    pos.x = c.x; pos.y = c.y; place();
    const p = [c.vu.g - pos.x, c.vu.h - pos.y, c.vu.d - pos.x, c.vu.b - pos.y].map((v, i) => Math.round(clamp(v, i % 2 ? -H : -W, i % 2 ? 2 * H : 2 * W)));
    ccClip(`polygon(${p[0]}px ${p[1]}px, ${p[2]}px ${p[1]}px, ${p[2]}px ${p[3]}px, ${p[0]}px ${p[3]}px)`);
  }
  function ccMontrer(on) { if (on !== cc.la) { cc.la = on; root.classList.toggle('cc-absent', !on); if (!on) ccFermer(); } }
  // Ce qu'il fait (lu par wanted(), occupations.js)
  function ccEtat() {
    if (!cc.on) return null;
    if (cc.phase === 'pris') return { face: 'surpris', pose: 'sursaut' };
    if (cc.phase === 'retour') return { face: 'content', pose: 'attrape' };
    if (cc.choixA) return { face: 'inquiet', pose: 'prie' };
    if (cc.phase === 'couvert') return { face: now() < cc.toiA ? 'clin' : 'rire', pose: 'repos' };
    return { face: cc.sort > .5 && (cc.d.cote === 'dedans' || cc.n % 2) ? 'content' : 'neutre', pose: 'repos' };
  }
  const ccLibre = () => !root.hidden && !visiting && !lit.dort && !lyr.on && !gameForMood() && !th.on && !cache.on && !cache.veut && !likeId
    && !/(^|\s)(bt-ici|ry-ici|classement-ici)(\s|$)/.test(document.body.className) && !(window.generique && window.generique.open);
  function ccLancer(d, reprise) {
    if (cc.on || !ccLibre() || dragging || lit.anim || splash) return false;
    signesFin(); hideBulle(); reaction = null;
    Object.assign(cc, { on: true, n: d.n, d, saved: litIci(), phase: 'cache', la: true, avant: null, clip: '', reste: reprise ? Math.max(60000, CC.DUREE - (now() - d.t * 1000)) : CC.DUREE,
      rire: CC.RIRE, t: now(), oeil: now() + 5000, oeilFin: 0, sort: 0, choixA: 0, finA: 0, toiA: 0, chut: d.chut || 'Chut !' });
    largeurMin = 16; horsCadre = true;
    root.classList.add('cc'); root.classList.toggle('cc-envers', d.cote === 'plafond');
    ccMontrer(false);
    return true;
  }
  // Il redevient normal, à sa place
  function ccRendre() {
    const s = cc.saved;
    cancelAnimationFrame(lit.anim); lit.anim = 0;
    ccFermer(); cacheClip(null); ccClip(''); ccMontrer(true);
    root.classList.remove('cc', 'cc-envers', 'cc-absent');
    Object.assign(cc, { on: false, d: null, phase: '', saved: null, choixA: 0 });
    largeurMin = 60; horsCadre = false;
    if (lyr.on && lyr.saved) { lyr.saved = { x: s.x, y: s.y, w: s.w }; return; }
    if (lit.dort && lit.saved) lit.saved = { x: s.x, y: s.y, w: s.w };
    setSize(s.w, false); pos.x = s.x; pos.y = s.y; place();
  }
  // Autre chose l'appelle : la partie s'arrête sans un mot
  function ccStop() { const n = cc.n; ccRendre(); ccPost('fin', { n, fin: 'stop' }); }
  // La fin : il saute jusqu'à sa place (s'il est visible), puis il te dit ce qu'il en pense
  async function ccFinir(fin) {
    if (!cc.on || cc.phase === 'retour') return;
    const n = cc.n, s = cc.saved, vu = cc.la;
    ccFermer(); cc.phase = 'retour';
    const r = ccPost('fin', { n, fin });
    const apres = async () => {
      if (!cc.on || cc.n !== n) return;
      ccRendre();
      const mot = ((await r) || {}).phrase || (fin === 'balance' ? 'Balance.' : 'J’ai gagné !');
      lastActivity = lastEvent = now();
      if (fin === 'balance') react('boude', 'tapote', 4200, 5); else react('victoire', 'fete', 3600, 5, false, 'fete');
      say(mot, 6000);
    };
    cacheClip(null); ccClip(''); ccMontrer(true);
    root.classList.remove('cc-envers');
    sfx('hop');
    litSaut(vu ? litIci() : { x: s.x, y: innerHeight, w: s.w }, s, CC.RETOUR, vu ? clamp(50 + Math.abs(pos.x - s.x) * .08, 50, 140) : 0, null, apres);
  }
  // Tu es tombé sur lui
  function ccTrouve() {
    if (cc.phase !== 'cache' || !cc.la || cc.choixA) return;
    cc.choixA = now(); cc.choixOu = null; cc.oeilFin = now() + CC.CHOIX; sfx('oh');
    ccChoix.firstChild.textContent = cc.chut; ccChoix.hidden = false; ccPlacer();
  }
  function ccFermer() { cc.choixA = 0; ccChoix.hidden = true; }
  function ccPlacer() {
    if (cc.choixOu && Math.hypot(pos.x - cc.choixOu[0], pos.y - cc.choixOu[1]) < 30 * W / 100) return;   // les boutons ne tremblent pas avec lui
    cc.choixOu = [pos.x, pos.y];
    const l = ccChoix.offsetWidth, h = ccChoix.offsetHeight, x = pos.x + W / 2, haut = pos.y + (cc.d.cote === 'hublot' ? W * .3 : 0);
    ccChoix.style.left = clamp(x - l / 2, 10, innerWidth - l - 10) + 'px';
    ccChoix.style.top = (haut - h - 12 > 10 ? haut - h - 12 : clamp(pos.y + H + 10, 10, innerHeight - h - 10)) + 'px';
  }
  function ccChoisir(fin) {
    if (cc.phase !== 'cache' || !cc.choixA) return;
    ccFermer();
    if (fin === 'balance') { cc.phase = 'pris'; cc.finA = now() + CC.PRIS; }        // Skip se tourne vers lui
    else { cc.phase = 'couvert'; cc.toiA = now() + CC.DOUTE; cc.finA = now() + CC.COUVERT[0] + Math.random() * (CC.COUVERT[1] - CC.COUVERT[0]); }   // Skip te regarde, toi
  }
  ccChoix.addEventListener('click', e => { const b = e.target.closest('button'); if (b) { e.stopPropagation(); ccChoisir(b.dataset.fin); } });
  // 20 fois par seconde : il tient sa cachette, jette un œil de temps en temps, et compte le temps que tu passes à le chercher
  function ccTour() {
    if (!cc.on || cc.phase === 'retour') return;
    const t = now(), dt = Math.min(500, t - cc.t);
    cc.t = t;
    if (!ccLibre()) { ccStop(); return; }
    const d = cc.d, ici = ccEcran() === d.ecran && !document.hidden;
    let c = null, g = null;
    if (ici) {
      if (cc.choixA && t - cc.choixA > CC.CHOIX) ccFermer();
      if (t > cc.oeil && !cc.oeilFin) cc.oeilFin = t + 1800 + Math.random() * 1600;
      if (cc.oeilFin && t > cc.oeilFin) { cc.oeilFin = 0; cc.oeil = t + CC.OEIL[0] + Math.random() * (CC.OEIL[1] - CC.OEIL[0]); }
      const but = cc.oeilFin || cc.choixA || cc.phase === 'pris' ? 1 : 0;
      cc.sort = reduce.matches ? but : cc.sort + (but - cc.sort) * .22;
      if (d.cote === 'skip') { g = cacheGeo(); if (g) c = cacheCible(g, cc.sort); }
      else { const a = ccAncre(d); if (a) c = ccCalcul(d, a, cc.sort, innerHeight); }
    }
    // Visible seulement quand l'écran ne bouge plus (une pièce qui s'ouvre, la ville qui défile)
    // (3 points d'écart permis : Skip respire)
    const ou = c ? (g ? [g.x, g.y] : ccAncre(d)) : null, pose = !!ou && !!cc.avant && ou.every((v, i) => Math.abs(v - cc.avant[i]) <= 3);
    cc.avant = ou;
    if (pose) {
      if (g) { if (Math.abs(c.w - W) > .5) setSize(c.w, false); pos.x = c.x; pos.y = c.y; place(); cacheClip(g); } else ccPoser(c);
      if (cc.choixA) ccPlacer();
    }
    ccMontrer(pose);
    if (cc.finA && t > cc.finA) { ccFinir(cc.phase === 'pris' ? 'balance' : 'couvre'); return; }
    if (cc.phase !== 'cache' || document.hidden || t - ccVu > CC.PRESENT) return;
    cc.reste -= dt; cc.rire -= dt;
    if (cc.rire < 0) { cc.rire = CC.RIRE * (.8 + Math.random() * .6); if (!musicOn()) sfx('rire'); }        // un petit rire, pour te narguer
    if (cc.reste < 0 && !cc.choixA) ccFinir('gagne');
  }
  let ccVu = now();
  ['pointermove', 'keydown', 'wheel'].forEach(k => window.addEventListener(k, () => { ccVu = now(); }, { passive: true, capture: true }));
  setInterval(ccTour, 50);
  window.addEventListener('boxscreen:cache_cache', e => {
    const d = e.detail;
    if (!d) return;
    if (d.sors) { if (cc.on && cc.n === d.n) ccFinir('rendu'); return; }
    if (['localhost', '127.0.0.1'].includes(location.hostname) && !document.hidden && ccLancer(d, false)) ccPost('pris', { n: d.n });
  });
  // La page se recharge en pleine partie : il est toujours caché
  setTimeout(async () => {
    try { const r = await fetch('/api/cache', { cache: 'no-store' }), p = r.ok && (await r.json()).partie; if (p && !ccLancer(p, true)) ccPost('fin', { n: p.n, fin: 'stop' }); } catch (e) {}
  }, 2500);
  // Pour Skip : cherche (il balaie la pièce du regard), toi (il te soupçonne), ou rien (il regarde Phospho)
  window.phosphoJeu = { get on() { return cc.on; }, get regard() { return !cc.on || cc.phase === 'pris' || cc.phase === 'retour' ? null : now() < cc.toiA ? 'toi' : 'cherche'; } };
