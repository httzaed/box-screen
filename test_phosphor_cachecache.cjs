// Le cache-cache de Phospho et Skip (ui/phospho/cachecache.js). Hedi lit peut-être ce fichier : aucune cachette ici.
// Lancer : node --test test_phosphor_cachecache.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');
const page = require('./ui_assemble.cjs').page();
const lire = f => fs.readFileSync(path.join(__dirname, f), 'utf8');

function jeu() {
  const classes = () => { const s = new Set(); return { add: (...k) => k.forEach(x => s.add(x)), remove: (...k) => k.forEach(x => s.delete(x)), contains: k => s.has(k), toggle: (k, on) => on ? s.add(k) : s.delete(k) }; };
  const el = () => ({ classList: classes(), style: {}, firstChild: {}, offsetWidth: 200, offsetHeight: 80, addEventListener() {}, appendChild() {} });
  const c = { Math, Object, Date, JSON, Promise, t: 1e6, posts: [], dits: [], reactions: [], ecoute: {}, tours: [], innerWidth: 1920, innerHeight: 1080, W: 120, H: 154, pos: { x: 1700, y: 900 },
    largeurMin: 60, horsCadre: false, lit: { dort: false, anim: 0 }, lyr: { on: false }, th: { on: false }, cache: { on: false, veut: false }, reduce: { matches: true }, visiting: false, likeId: null, splash: false,
    dragging: false, reaction: null, lastActivity: 0, lastEvent: 0, enPartie: false, location: { hostname: '127.0.0.1' }, rect: { left: 400, top: 500, right: 900, bottom: 800, width: 500, height: 300 } };
  Object.assign(c, { now: () => c.t, clamp: (v, a, b) => Math.max(a, Math.min(b, v)), gameForMood: () => c.enPartie, musicOn: () => true, sfx() {}, signesFin() {}, hideBulle() {}, place() {},
    cacheClip() {}, cacheGeo: () => null, cacheCible() {}, litIci: () => ({ x: c.pos.x, y: c.pos.y, w: c.W }), cancelAnimationFrame() {}, setTimeout() {}, setInterval: f => c.tours.push(f),
    setSize: w => { c.W = Math.round(Math.max(c.largeurMin, w)); c.H = Math.round(c.W * 540 / 420); }, react: f => c.reactions.push(f), say: t => c.dits.push(t), litSaut: (a, b, ms, h, ch, fin) => fin(),
    fetch: async (u, p) => { c.posts.push([u, p && p.body ? JSON.parse(p.body) : null]); return { ok: true, json: () => ({ phrase: 'mot' }) }; } });
  c.root = Object.assign(el(), { hidden: false });
  c.document = { hidden: false, body: Object.assign(el(), { className: '' }), createElement: el, querySelectorAll: () => [{ getBoundingClientRect: () => c.rect }] };
  c.window = { addEventListener: (k, f) => { c.ecoute[k] = f; } };
  vm.runInNewContext(lire('ui/phospho/cachecache.js') + '\nthis.x = { cc, CC, ccCalcul, ccTrouve, ccChoisir, ccEtat, ccFinir };', c);
  c.avancer = ms => { for (let e = 0; e < ms; e += 50) { c.t += 50; c.tours[0](); } };
  c.lancer = (d = {}) => c.ecoute['boxscreen:cache_cache']({ detail: { n: 5, t: 0, ecran: 'tableau', ancre: 'x', cote: 'haut', taille: 100, chut: 'Chut', ...d } });
  return c;
}
const souffle = async () => { for (let i = 0; i < 8; i++) await null; };

test('il se cache, et sa place d\'avant est gardée', () => {
  const c = jeu(); c.lancer(); c.avancer(200);
  assert.ok(c.window.phosphoJeu.on && c.window.phosphoJeu.regard === 'cherche');
  assert.ok(!c.root.classList.contains('cc-absent') && c.root.style.clipPath.startsWith('polygon('));
  assert.deepEqual({ ...c.x.cc.saved }, { x: 1700, y: 900, w: 120 });
  assert.deepEqual(c.posts[0], ['/api/cache/pris', { n: 5 }]);
});
test('un autre écran, ou un décor qui bouge : on ne le voit pas', () => {
  const c = jeu(); c.lancer({ ecran: 'labo' }); c.avancer(200); assert.ok(c.root.classList.contains('cc-absent'));
  c.window.labo = { open: true }; c.document.body.classList.add('labo-open'); c.avancer(200); assert.ok(!c.root.classList.contains('cc-absent'));
  c.rect = { ...c.rect, left: 300 }; c.avancer(50); assert.ok(c.root.classList.contains('cc-absent'));
});
test('balancé : Skip le regarde, il boude, il revient exactement à sa place', async () => {
  const c = jeu(); c.lancer(); c.avancer(200); c.x.ccTrouve(); assert.equal(c.x.ccEtat().pose, 'prie');
  c.x.ccChoisir('balance'); assert.equal(c.window.phosphoJeu.regard, null);
  c.avancer(c.x.CC.PRIS + 100); await souffle();
  assert.deepEqual(c.posts.at(-1), ['/api/cache/fin', { n: 5, fin: 'balance' }]);
  assert.deepEqual([c.dits, c.reactions], [['mot'], ['boude']]);
  assert.ok(!c.window.phosphoJeu.on && c.largeurMin === 60 && !c.horsCadre && c.root.style.clipPath === '');
  assert.deepEqual([c.pos.x, c.pos.y, c.W], [1700, 900, 120]);
});
test('couvert : Skip te soupçonne, puis cherche encore, et Phospho fête ça', async () => {
  const c = jeu(); c.lancer(); c.avancer(200); c.x.ccTrouve(); c.x.ccChoisir('couvre');
  assert.equal(c.window.phosphoJeu.regard, 'toi'); c.avancer(c.x.CC.DOUTE + 100); assert.equal(c.window.phosphoJeu.regard, 'cherche');
  c.avancer(c.x.CC.COUVERT[1]); await souffle(); assert.equal(c.posts.at(-1)[1].fin, 'couvre'); assert.deepEqual(c.reactions, ['victoire']);
});
test('trouvé sans répondre : la partie continue', () => {
  const c = jeu(); c.lancer(); c.avancer(200); c.x.ccTrouve(); c.avancer(c.x.CC.CHOIX + 200);
  assert.ok(c.window.phosphoJeu.on && !c.x.cc.choixA);
});
test('personne ne le trouve : il sort tout seul, seulement si tu es resté là', async () => {
  const c = jeu(); c.lancer(); c.avancer(c.x.CC.DUREE + 60000); assert.ok(c.window.phosphoJeu.on, 'Hedi est parti : le temps ne compte pas');
  for (let i = 0; i < 30 && c.window.phosphoJeu.on; i++) { c.ecoute.pointermove(); c.avancer(60000); }
  await souffle(); assert.equal(c.posts.at(-1)[1].fin, 'gagne');
});
test('un match, ou un clic attendu : il revient tout de suite, sans un mot', () => {
  for (const change of [c => { c.enPartie = true; }, c => { c.likeId = 3; }, c => { c.root.hidden = true; }]) {
    const c = jeu(); c.lancer(); c.avancer(200); change(c); c.avancer(50);
    assert.ok(!c.window.phosphoJeu.on); assert.equal(c.posts.at(-1)[1].fin, 'stop'); assert.equal(c.dits.length, 0); assert.equal(c.pos.x, 1700);
  }
});
test('occupé, ou sur un téléphone : il ne se cache pas', () => {
  let c = jeu(); c.lit.dort = true; c.lancer(); assert.ok(!c.window.phosphoJeu.on && c.posts.length === 0);
  c = jeu(); c.location.hostname = '192.168.1.4'; c.lancer(); assert.ok(!c.window.phosphoJeu.on);
});
test('caché derrière un bord : rien ne dépasse de l\'autre côté, et il en montre plus quand il regarde', () => {
  const { x } = jeu(), a = [400, 500, 900, 800], d = { cote: 'haut', x: .5, taille: 100 };
  const peu = x.ccCalcul(d, a, 0, 1080), vu = x.ccCalcul(d, a, 1, 1080);
  assert.ok(peu.vu.b === 500 && vu.y < peu.y && vu.y < 500);
  assert.equal(x.ccCalcul(d, a, 0, 2160).w, 200);
  assert.equal(x.ccCalcul({ ...d, cote: 'gauche' }, a, 0, 1080).vu.d, 400); assert.equal(x.ccCalcul({ ...d, cote: 'droite' }, a, 0, 1080).vu.g, 900);
});
test('tout est branché, et les cachettes ne sont pas dans la page', () => {
  assert.ok(!page.includes('cache_cache_secret')); assert.match(page, /'cache_cache', 'skip_langue', 'etape'/);
  assert.equal(page.split('window.phosphoJeu.regard').length, 3);
  const i = n => page.indexOf(n); assert.ok(i('const signesLibre') < i('const CC =') && i('const CC =') < i('(function mirror()'));
});
