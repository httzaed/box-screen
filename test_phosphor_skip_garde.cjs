// Skip monte la garde (ui/chambre/skip_garde.js) et Phospho se cache dans son dos (ui/phospho/cachette.js).
// Lancer : node --test test_phosphor_skip_garde.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');
const page = require('./ui_assemble.cjs').page();
const lire = f => fs.readFileSync(path.join(__dirname, f), 'utf8');

function garde() {
  const c = { Math, parseInt, String, vus: [], posts: [], ecoute: {}, open: false, busy: false, anims: [], autre: false, dort: false,
    SKIP: { cols: 14, rangs: 4 }, skOeil: 'x', skFin: 0, skProchain: 0, skCligne: 0, skTour: 0, skAurT: [1, 2], still: { matches: false },
    skipVers: () => [8, 1], skipAureole: (...a) => c.vus.push(a), document: { hidden: false, body: {} }, getComputedStyle: () => ({ getPropertyValue: () => '#ffc24d' }),
    performance: { now: () => c.t }, t: 1000, setInterval: () => {}, $: () => null, valState: null, skDort: () => c.dort,
    fetch: (u, o) => { if (o && o.method) c.posts.push(u); return Promise.reject(new Error()); } };
  c.show = () => { c.open = true; };
  c.fiches = []; c.skipFiche = (o, fin) => c.fiches.push([o, fin || null]); c.SKB = { REVELE: 2000, LEVE: 620, BALAIE: 1050 }; c.skDoux = p => p < 0 ? 0 : p > 1 ? 1 : p * p * (3 - 2 * p);
  c.root = { classes: new Set(), hidden: false, style: { setProperty: (k, v) => { c.alr = v; } }, classList: { toggle: (k, on) => on ? c.root.classes.add(k) : c.root.classes.delete(k) } };
  c.cache = []; c.window = { addEventListener: (k, f) => { c.ecoute[k] = f; }, phosphoCache: { cacher: () => c.cache.push('cacher'), sortir: () => c.cache.push('sortir') }, labo: { get open() { return c.autre; } } };
  vm.runInNewContext(lire('ui/chambre/skip_garde.js') + '\nthis.x = { skG, SKG, skipBalaye, skipGardeCible, skipGardeTour, skipGardeClic, skipGardeAlerte, skipProfil, skipGardeEntree, skipGarde, skipLit };', c);
  c.recevoir = d => c.ecoute['boxscreen:skip_garde']({ detail: d });
  return c;
}

test('une menace ouvre la chambre, met la couleur d\'alerte et cache Phospho ; réglée, il ressort', () => {
  const c = garde();
  c.recevoir({ etat: 'menace', n: 1 });
  assert.ok(c.open && c.root.classes.has('ch-alerte')); assert.equal(c.alr, '255,194,77'); assert.deepEqual(c.cache, ['cacher']);
  c.recevoir({ etat: 'calme', n: 2, fin: 'regle' });
  assert.ok(!c.root.classes.has('ch-alerte')); assert.deepEqual(c.cache, ['cacher', 'sortir']); assert.equal(c.skOeil, 'toi');
});

test('la chambre ne s\'ouvre pas en partie, sur un autre écran, ni pour une simple analyse', () => {
  let c = garde(); c.valState = { live: { state: 'INGAME' } }; c.recevoir({ etat: 'menace', n: 1 }); assert.ok(!c.open);
  c = garde(); c.autre = true; c.recevoir({ etat: 'menace', n: 1 }); assert.ok(!c.open);
  c = garde(); c.dort = true; c.recevoir({ etat: 'menace', n: 1 }); assert.ok(!c.open);
  c = garde(); c.recevoir({ etat: 'analyse', n: 1 }); assert.ok(!c.open && !c.cache.length && !c.x.skipGardeAlerte());
  c = garde(); c.x.skipGarde({ etat: 'menace', n: 1 }, false); assert.ok(!c.open, 'page rechargée : pas de mise en scène');
  c.x.skipGardeEntree(); assert.equal(c.cache.length, 2, 'chambre ouverte plus tard : Phospho va se cacher');
});

test('un état inconnu ou répété ne change rien', () => {
  const c = garde();
  c.recevoir({ etat: 'virus', n: 1 }); c.recevoir(null); assert.equal(c.x.skG.etat, 'calme');
  c.recevoir({ etat: 'menace', n: 1 }); c.recevoir({ etat: 'menace', n: 1 }); assert.equal(c.cache.length, 1);
});

test('analyse : la tête va d\'un bout à l\'autre sans sortir de la planche', () => {
  const { skipBalaye } = garde().x; let min = 99, max = -1;
  for (let e = 0; e < 14000; e += 50) { const [a, b] = skipBalaye(e); min = Math.min(min, a); max = Math.max(max, a); assert.ok(a >= 0 && a <= 13 && b >= 0 && b <= 3); }
  assert.ok(min < .1 && max > 12.9);
});

test('un téléchargement : le fichier arrive, puis part selon la fin', () => {
  const c = garde();
  c.recevoir({ etat: 'analyse', n: 1, objet: 'zip' }); assert.ok(!c.open);
  const tete = c.x.skipGardeCible(c.t + 5000, {}, 960); assert.ok(tete[0] < 5 && tete[1] > 2, 'tête tournée vers le fichier');
  c.recevoir({ etat: 'analyse', n: 2, objet: 'dossier' }); c.recevoir({ etat: 'calme', n: 3, fin: 'propre', objet: null });
  c.recevoir({ etat: 'analyse', n: 4, objet: '<b>' }); c.recevoir({ etat: 'analyse', n: 5, objet: 'exe' }); c.recevoir({ etat: 'menace', n: 6, objet: null });
  assert.deepEqual(JSON.parse(JSON.stringify(c.fiches)), [['zip', null], ['dossier', null], [null, 'propre'], ['exe', null], [null, 'louche']]);
  for (let e = 0; e < 6000; e += 50) { const [a, b] = c.x.skipLit(e); assert.ok(a >= 0 && a <= 13 && b >= 0 && b <= 3); }
});

// Les fonctions de calcul de l'hologramme et du geste, sans page
const calcul = (() => {
  const a = lire('ui/chambre/skip_geste.js'), b = lire('ui/chambre/skip_fichier.js'), c = { Math, Object, Float32Array };
  vm.runInNewContext(a.slice(0, a.indexOf('  const skB = ')) + b.slice(0, b.indexOf('  const skFiche = ')) + b.slice(b.indexOf('  // Où en est l\'hologramme'), b.indexOf('  function skipFicheTour')) + '\nthis.x = { SKB, SKF, SKF_FAMILLES, skGesteOu, skFamille, skDessin, skTourne, skFEtat };', c);
  return c.x;
})();

test('chaque sorte de fichier a son dessin, entier sous tous les angles', () => {
  const { SKF, SKF_FAMILLES, skFamille, skDessin, skTourne } = calcul;
  assert.deepEqual(['zip', 'exe', 'png', 'mp3', 'mp4', 'dossier', 'fichier', 'pdf', 'toString'].map(skFamille), ['archive', 'programme', 'image', 'son', 'video', 'dossier', 'inconnu', 'page', 'page']);
  const vus = new Set();
  for (const f of [...Object.keys(SKF_FAMILLES), 'page']) {
    const g = skDessin(f); vus.add([...g].join());
    for (const tour of [-.62, 0, .62, 1.57, 3.1]) {
      const v = skTourne(g, tour), n = v.filter(x => x > 0).length;
      assert.ok(n > (tour === 1.57 ? 30 : 120), f + ' à ' + tour + ' : ' + n); assert.ok(v.every(x => x >= 0 && x <= 1));
      for (let j = 0; j < SKF.L; j++) assert.ok(!v[j * SKF.C] && !v[j * SKF.C + SKF.C - 1], f + ' touche le bord');
    }
  }
  assert.equal(vus.size, 8);
});

test('le geste : lever, balayer, tendre la main, puis redescendre, sans saut', () => {
  const { SKB, skGesteOu } = calcul;
  for (const quoi of ['leve', 'encore', 'baisse']) {
    let avant = quoi === 'leve' ? 0 : 19, e = 0;
    for (; e < 5000; e += SKB.PAS) { const g = skGesteOu(quoi, e), i = g.image; assert.ok(i >= 0 && i < SKB.n); assert.ok(Math.abs(i - avant) <= 2 || i === 0 && avant >= 24, `${quoi} ${avant} > ${i}`); avant = i; if (g.fini) break; }
    assert.equal(avant, quoi === 'baisse' ? 0 : 19, quoi); assert.ok(e < 2500);
  }
});

test('les caractères s\'allument dans le sillage de la main, de droite à gauche', () => {
  const { SKB, SKF, skFEtat } = calcul;
  assert.ok(skFEtat('nait', 300, false).main > SKF.C, 'la main se lève : rien encore');
  let avant = 99;
  for (let e = 0; e < SKB.REVELE; e += 50) { const m = skFEtat('nait', e, false).main; assert.ok(m <= avant); avant = m; }
  assert.ok(avant < 0, 'tout est allumé à la fin'); assert.ok(skFEtat('nait', SKB.REVELE, false).fini);
  assert.ok(skFEtat('nait', 0, true).fini, 'mouvements réduits : tout de suite');
  assert.ok(skFEtat('nait', 100, false, 'encore').efface && !skFEtat('nait', SKB.RETOUR + 10, false, 'encore').efface);
  assert.ok(skFEtat('part', SKF.PART, false).fini && skFEtat('louche', SKF.LOUCHE, false).fini);
});

test('la planche du geste a la taille attendue', () => {
  const b = fs.readFileSync(path.join(__dirname, 'skip', 'geste.webp')), { SKB } = calcul;
  const i = b.indexOf('VP8 ', 12, 'latin1');                         // le bloc de l'image (d'autres blocs peuvent être devant)
  assert.ok(i > 0);
  assert.deepEqual([b.readUInt16LE(i + 14) & 0x3fff, b.readUInt16LE(i + 16) & 0x3fff], [SKB.l * SKB.n, SKB.h * 5]);
});

test('auréole : arc qui tourne, entière en alerte, puis rendue au morceau', () => {
  const c = garde(), x = c.x;
  assert.equal(x.skipGardeTour(1000, 0), false);
  c.recevoir({ etat: 'analyse', n: 1 }); x.skipGardeTour(2000, 0); x.skipGardeTour(2600, 0);
  assert.equal(c.vus[0][0], x.SKG.ARC); assert.ok(c.vus[1][1] > c.vus[0][1]);
  c.t = 3000; c.recevoir({ etat: 'calme', n: 2, fin: 'arret' }); assert.equal(x.skipGardeTour(3100, 0), true, 'arrêtée : elle s\'éteint sur place');
  assert.equal(x.skipGardeTour(9000, 0), false); assert.equal(c.skTour, -1);
  c.recevoir({ etat: 'menace', n: 3 }); c.vus.length = 0; x.skipGardeTour(9500, 1); assert.equal(c.vus[0][0], 1);
});

test('clic : Sécurité Windows en alerte, morceau suivant sinon', () => {
  const c = garde();
  assert.equal(c.x.skipGardeClic(5000), false);
  c.recevoir({ etat: 'garde', n: 1 });
  assert.equal(c.x.skipGardeClic(5000), true); assert.equal(c.x.skipGardeClic(5200), true);
  assert.deepEqual(c.posts, ['/api/skip/garde/vu']);
});

function phospho() {
  const c = { Math, t: 100000, W: 120, H: 154, pos: { x: 1772, y: 906 }, dragging: false, visiting: false, jeu: false, sons: [], react: () => {}, LIT_TETE: 272,
    lit: { dort: false, anim: 0 }, lyr: { on: false }, th: { on: false }, reduce: { matches: false }, lastActivity: 0, lastEvent: 0, clamp: (v, a, b) => Math.max(a, Math.min(b, v)),
    root: { hidden: false, style: {} }, document: { body: { classList: { contains: () => true } } }, cancelAnimationFrame: () => {}, geo: null };
  Object.assign(c, { now: () => c.t, sfx: s => c.sons.push(s), gameForMood: () => c.jeu, thStop: () => {}, place: () => {}, litIci: () => ({ x: c.pos.x, y: c.pos.y, w: c.W }),
    setSize: w => { c.W = Math.round(w); c.H = Math.round(w * 540 / 420); }, setInterval: f => { c.tour = f; },
    litSaut: (de, vers, ms, haut, chaque, fin) => { c.setSize(vers.w); c.pos.x = vers.x; c.pos.y = vers.y; if (chaque) chaque(1); fin(); } });
  c.window = { chambre: { derriere: () => c.geo } };
  vm.runInNewContext(lire('ui/phospho/cachette.js') + '\nthis.etat = cacheEtat;', c);
  c.epaule = { profil: Array.from({ length: 30 }, (_, i) => [1384 + i * 2.5, 545]), x: 1420, y: 545, l: 73 };
  return c;
}

test('Phospho grimpe dans le dos de Skip, la tête au-dessus de l\'épaule, puis retrouve sa place', () => {
  const c = phospho(), P = c.window.phosphoCache;
  P.cacher(); c.tour(); assert.ok(!P.on, 'il attend la chambre');
  c.geo = c.epaule; c.tour(); assert.ok(P.on && P.phase === 'la');
  for (let k = 0; k < 300; k++) { c.t += 50; c.tour(); const haut = c.pos.y + 88 * c.W / 420; assert.ok(haut < 545 && c.pos.y + c.H > 545, 'la tête dépasse, le corps est caché'); }
  assert.ok(c.root.style.clipPath.startsWith('polygon(')); assert.equal(c.etat().pose, 'repos');
  P.sortir(); assert.ok(!P.on); assert.deepEqual([c.pos.x, c.pos.y, c.W, c.root.style.clipPath], [1772, 906, 120, '']); assert.equal(c.etat(), null);
});

test('il ne se cache pas endormi ou en partie, et tu peux l\'attraper', () => {
  for (const k of ['jeu', 'visiting']) { const c = phospho(); c[k] = true; c.geo = c.epaule; c.window.phosphoCache.cacher(); c.tour(); assert.ok(!c.window.phosphoCache.on, k); }
  let c = phospho(); c.lit.dort = true; c.geo = c.epaule; c.window.phosphoCache.cacher(); c.tour(); assert.ok(!c.window.phosphoCache.on);
  c = phospho(); c.geo = c.epaule; c.window.phosphoCache.cacher(); c.tour(); c.dragging = true; c.pos.x = 300; c.tour();
  assert.ok(!c.window.phosphoCache.on); assert.equal(c.pos.x, 300); assert.equal(c.root.style.clipPath, '');
  c = phospho(); c.window.phosphoCache.cacher(); c.t += 20000; c.tour(); c.geo = c.epaule; c.tour(); assert.ok(!c.window.phosphoCache.on, 'la chambre ne s\'est pas ouverte');
});

test('branchements : page, SSE, serveur', () => {
  assert.ok(page.includes("'skip_garde'].forEach"));
  assert.ok(page.indexOf('const skG = {') > page.indexOf('const skEl = ') && page.indexOf('const skG = {') < page.indexOf('// ── Inventaire, ouverture, touches'));
  assert.ok(page.indexOf('const cache = {') > page.indexOf('const lit = {'));
  assert.ok(page.includes('cacheEtat()') && page.includes('skipGardeEntree(); load();'));
  const py = lire('control_server.py');
  for (const s of ['"/api/skip/garde"', 'skip_garde.demarrer(_sse_broadcast)', 'parts[:3] == ["api", "skip", "garde"]']) assert.ok(py.includes(s), s);
  const css = lire('ui/chambre/skip.css'); assert.ok(css.includes('.ch-alerte') && !/#[0-9a-f]{6}/i.test(css));
});
