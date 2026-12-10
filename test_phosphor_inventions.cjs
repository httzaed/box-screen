// Le chantier de Phospho dans le labo (ui/inventions/) : le panneau, le plan, ce qu'il dit en ouvrant le labo.
// Lancer : node --test test_phosphor_inventions.cjs
const assert = require('node:assert/strict');
const test = require('node:test');
const vm = require('node:vm');

const page = require('./ui_assemble.cjs').page();
const start = page.indexOf('<!-- ── Le chantier de Phospho, dans le labo');
assert.ok(start > page.indexOf('<!-- ── Le labo (Ctrl+Alt+L)'), 'le bloc vient après le labo (il pose son panneau dans #labo)');
const bloc = page.slice(start, page.indexOf('</script>', start));
const source = bloc.slice(bloc.indexOf('<script>') + 8);
const style = bloc.slice(bloc.indexOf('<style>'), bloc.indexOf('</style>'));

function monte(reponse) {
  const el = () => ({ hidden: true, innerHTML: '', className: '', id: '', attrs: {}, enfants: [],
    setAttribute(k, v) { this.attrs[k] = v; }, appendChild(e) { this.enfants.push(e); } });
  const labo = el(), dits = [], posts = [], minuteurs = [];
  let observe = null;
  const ctx = {
    document: { getElementById: id => (id === 'labo' ? labo : null), createElement: () => el() },
    window: { phospho: { dire: (t, ms) => dits.push([t, ms]) } },
    fetch: async (url, opt) => {
      if (opt && opt.method === 'POST') { posts.push([url, JSON.parse(opt.body)]); return { ok: true, json: async () => ({ ok: true }) }; }
      return { ok: true, json: async () => reponse };
    },
    MutationObserver: class { constructor(fn) { observe = fn; } observe() {} },
    setTimeout: fn => { minuteurs.push(fn); },
    JSON, String, Array,
  };
  ctx.window.window = ctx.window;
  vm.runInNewContext(source, ctx);
  const ouvrir = async () => { labo.hidden = false; observe(); await new Promise(r => setImmediate(r)); };
  return { labo, panneau: labo.enfants[0], dits, posts, minuteurs, ouvrir, api: ctx.window.inventions };
}

const CHANTIER = { chantier: { nuit: 2, nuits: 10, pieces: ['Un mât en acier', 'Une bobine de cuivre'],
  plan: ['M40 112 L50 22', 'M66 104 q4 -9 8 0'], indice: "J'ai enroulé du cuivre toute la nuit.", attente: false },
  finies: [], dire: { cle: '1:2', texte: "J'ai enroulé du cuivre toute la nuit.", fini: false } };

test('le panneau est posé dans le labo, caché tant que rien n est chargé', () => {
  const m = monte(CHANTIER);
  assert.equal(m.panneau.id, 'lb-inv');
  assert.equal(m.panneau.hidden, true);
  assert.match(style, /#labo \.lb-inv\{/);
  assert.doesNotMatch(style, /filter\s*:/, 'pas de filtre CSS dans le labo');
});

test('en ouvrant le labo : le plan, les pièces, l indice', async () => {
  const m = monte(CHANTIER);
  await m.ouvrir();
  const h = m.panneau.innerHTML;
  assert.equal(m.panneau.hidden, false);
  assert.match(h, /nuit 2 sur 10/);
  assert.equal((h.match(/<path class="tr/g) || []).length, 2);
  assert.match(h, /class="tr neuf" d="M66 104/, 'le trait de la dernière nuit ressort');
  assert.match(h, /Une bobine de cuivre/);
  assert.match(h, /cuivre toute la nuit/);
});

test('il le dit une seule fois, et le serveur le note', async () => {
  const m = monte(CHANTIER);
  await m.ouvrir();
  m.minuteurs.splice(0).forEach(fn => fn());
  assert.equal(m.dits.length, 1);
  assert.deepEqual(m.posts, [['/api/phospho/inventions/vu', { cle: '1:2' }]]);
  await m.ouvrir();
  m.minuteurs.splice(0).forEach(fn => fn());
  assert.equal(m.dits.length, 1);
});

test('labo refermé avant la bulle : il ne dit rien', async () => {
  const m = monte(CHANTIER);
  await m.ouvrir();
  m.labo.hidden = true;
  m.minuteurs.splice(0).forEach(fn => fn());
  assert.equal(m.dits.length, 0);
  assert.equal(m.posts.length, 0);
});

test('un trait qui n est pas un chemin SVG ne passe pas, le texte est échappé', () => {
  const m = monte(CHANTIER);
  m.api.rendu({ chantier: { nuit: 1, nuits: 3, pieces: ['<b>x</b>'], plan: ['M0 0"/><script>', 'M1 1 L2 2'], indice: '<i>' }, finies: [] });
  const h = m.panneau.innerHTML;
  assert.doesNotMatch(h, /<script>|<b>|<i>/);
  assert.equal((h.match(/<path /g) || []).length, 1);
});

test('avant la première nuit : plan vierge ; à la fin : le nom et le plan entier', () => {
  const m = monte(CHANTIER);
  m.api.rendu({ chantier: { nuit: 0, nuits: 10, pieces: [], plan: [], indice: '', attente: false }, finies: [] });
  assert.match(m.panneau.innerHTML, /plan vierge/);
  assert.match(m.panneau.innerHTML, /Il prépare quelque chose/);
  m.api.rendu({ chantier: null, finies: [{ nom: 'La machine', plan: ['M1 1 L2 2', 'M3 3 L4 4'] }] });
  assert.match(m.panneau.innerHTML, /La machine/);
  assert.equal((m.panneau.innerHTML.match(/<path /g) || []).length, 2);
});
