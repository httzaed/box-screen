// Skip et Phospho se parlent par signes (ui/chambre/langue.js, langue_carnet.js, ui/phospho/signes.js).
// Lancer : node --test test_phosphor_langue.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');
const page = require('./ui_assemble.cjs').page();
const lire = f => fs.readFileSync(path.join(__dirname, f), 'utf8');

function langue(o = {}) {
  const classes = () => { const s = new Set(); return { add: k => s.add(k), remove: k => s.delete(k), contains: k => s.has(k), toggle: (k, on) => on ? s.add(k) : s.delete(k) }; };
  const el = () => ({ classList: classes(), style: {}, children: [], setAttribute() {}, append() {}, set innerHTML(h) { this.children = (h.match(/<span/g) || []).map(() => ({ classList: classes(), lastChild: {} })); } });
  const c = { Math, Object, Promise, posts: [], dits: [], air: 0, ecoute: {}, t: 0, document: { hidden: false, createElement: el }, performance: { now: () => c.t },
    setTimeout: (f, ms) => { c.t += ms; Promise.resolve().then(f); }, SKIP: { l: 405, h: 747, bas: -13, x: 174, z: -470, ech: 1.043, aur: { x: 75, y: 0 } }, SKIP_ANNEAU: { x: 128, y: 125 },
    skBorne: (v, a, b) => Math.max(a, Math.min(b, v)), skEl: el(), world: { append() {} }, open: true, busy: false, reading: null, root: { hidden: false }, skG: { etat: 'calme' },
    skipParle: () => null, carnetOuvert: () => false, carnetLire: () => {}, skipOccupe: () => false, SK_ICI: true, skOeil: null, skFin: 0, skProchain: 0,
    fetch: (u, p) => { c.posts.push([u, JSON.parse(p.body)]); return Promise.resolve({ ok: true, json: () => ({}) }); } };
  c.skEl.classList.add('ch-sk-la');
  c.window = { addEventListener: (k, f) => { c.ecoute[k] = f; }, phosphoSignes: { libre: true, fin() {}, air: () => c.air++, dire: async l => { c.dits.push(l.length); return true; } } };
  Object.assign(c, o);
  vm.runInNewContext(lire('ui/chambre/langue.js') + '\nthis.x = { skL, SKL, skSigneRythme, skSigneForce, skipSignePlace, skipLangue };', c);
  return c;
}
const ech = (gene = true) => ({ n: 7, gene, lignes: [{ qui: 'skip', signes: [{ trait: 'M0 0', rythme: [0, 1] }, { trait: 'M1 1', rythme: [1] }] }, { qui: 'phospho', signes: [{ trait: 'M2 2', rythme: [0] }] }] });

test('joué jusqu\'au bout : le serveur l\'apprend, et Phospho prend l\'air de rien', async () => {
  const c = langue(); await c.x.skipLangue(ech());
  assert.deepEqual(c.posts, [['/api/skip/langue/vu', { n: 7, chambre: true }]]);
  assert.deepEqual(c.dits, [1]); assert.equal(c.air, 1); assert.ok(!c.x.skL.joue && c.x.skL.rythme === null);
});
test('chambre fermée : seulement Phospho ; un autre écran ouvert : rien', async () => {
  let c = langue({ open: false }); await c.x.skipLangue(ech()); assert.deepEqual(c.posts[0][1], { n: 7, chambre: false });
  c = langue({ open: false, skipOccupe: () => true }); await c.x.skipLangue(ech()); assert.equal(c.posts.length, 0);
});
test('une alerte, une voix, Phospho occupé : rien n\'est noté', async () => {
  let c = langue({ skG: { etat: 'menace' } }); await c.x.skipLangue(ech()); assert.equal(c.posts.length, 0);
  c = langue({ skipParle: () => .5 }); await c.x.skipLangue(ech()); assert.equal(c.posts.length, 0);
  c = langue(); c.window.phosphoSignes.dire = async () => false; await c.x.skipLangue(ech()); assert.equal(c.posts.length, 0); assert.ok(!c.x.skL.joue);
});
test('le rythme du cœur : court et long se distinguent', () => {
  const { x } = langue(), r = x.skSigneRythme([0, 1]);
  assert.ok(r.battements[1][1] - r.battements[1][0] > 2 * (r.battements[0][1] - r.battements[0][0]));
  assert.equal(x.skSigneForce(r.battements, 100), 1); assert.ok(x.skSigneForce(r.battements, r.battements[0][1] + 115) < .2); assert.ok(r.duree >= x.SKL.MIN);
});
test('les signes sont au-dessus de l\'auréole, rangés de gauche à droite, dans leur plan', () => {
  const { x } = langue(), p = [0, 1, 2].map(i => x.skipSignePlace(i, 3));
  assert.ok(p[0].x < p[1].x && p[1].x < p[2].x && p[1].y < p[0].y);
  for (const q of p) assert.ok(q.y - x.SKL.TAILLE / 2 + x.SKL.HAUT > 20 && q.y + x.SKL.TAILLE / 2 < x.SKL.BAS + 30);
});
test('la page ne contient pas le dictionnaire', () => {
  assert.ok(!page.includes('skip_langue_secret'));
  const traits = [...lire('skip_langue_secret.toml').matchAll(/^trait = "(.+)"$/gm)].map(m => m[1]);
  assert.ok(traits.length > 10 && traits.every(t => !page.includes(t)));
});
test('tout est branché', () => {
  assert.match(page, /'skip_langue', 'etape'/); assert.match(page, /skipSigneCoeur\(t\)/); assert.match(page, /k === 'k'/);
  const i = n => page.indexOf(n); assert.ok(i('function skipParle') < i('const SKL =') && i('const SKL =') < i('const carnetOuvert') && i('const carnetOuvert') < i('// ── Inventaire, ouverture, touches'));
});
