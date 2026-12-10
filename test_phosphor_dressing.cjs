// Le dressing de Phospho (touche H, dossier ui/dressing/) et ses tenues (ui/phospho/tenues.js).
// Vérifie : la place du bloc dans la page (avant le labo, ses touches passent en premier), la touche H libre ailleurs,
// les mêmes tenues ici et dans phospho_dressing.py, les places des cintres, et les règles du labo (pas de filtre CSS dans la pièce).
// Lancer : node --test test_phosphor_dressing.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const test = require('node:test');
const vm = require('node:vm');

const page = require('./ui_assemble.cjs').page();
const lire = f => fs.readFileSync(f, 'utf8');

test('le bloc du dressing est juste avant le labo, le labo reste juste avant la chambre', () => {
  const d = page.indexOf('<!-- ── Le dressing de Phospho (touche H)'), l = page.indexOf('<!-- ── Le labo (Ctrl+Alt+L)'), c = page.indexOf('<!-- ── La chambre de Phospho (touche R)');
  assert.ok(d > 0 && d < l && l < c);
  assert.ok(page.indexOf('<div id="dressing"') > d && page.indexOf('<div id="dressing"') < l);
});

test('les tenues sont dessinées après window.phospho et avant le kit', () => {
  const t = page.indexOf('const TENUES = {'), th = page.indexOf('window.phospho = window.bonhomme ='), k = page.indexOf('const KIT_V');
  assert.ok(th > 0 && th < t && t < k);
});

test('la touche H n\'est prise nulle part ailleurs', () => {
  const autres = page.slice(0, page.indexOf('<!-- ── Le dressing de Phospho')) + page.slice(page.indexOf('<!-- ── Le labo (Ctrl+Alt+L)'));
  assert.doesNotMatch(autres, /(k|key|e\.key)\s*===\s*'h'|KeyH/);
});

test('les mêmes tenues ici et dans phospho_dressing.py', () => {
  const js = lire('ui/phospho/tenues.js'), py = lire('phospho_dressing.py');
  const bloc = js.slice(js.indexOf('const TENUES = {'), js.indexOf('// ── Fin des tenues'));
  const dessin = [...bloc.matchAll(/^ {4}(\w+): \{/gm)].map(m => m[1]).sort();
  const catalogue = [...py.matchAll(/^\s+\{"id": "(\w+)", "nom"/gm)].map(m => m[1]).sort();
  assert.equal(catalogue.length, 16);
  assert.deepEqual(dessin, catalogue);
  for (const id of ['panthere', 'costume', 'salopette']) assert.ok(dessin.includes(id), id + ' : demandée par Hedi');
});

test('16 cintres, 8 par mur, tous devant l\'atelier', () => {
  const js = lire('ui/dressing/dressing.js');
  const ligne = js.match(/const PAR_MUR = (\d+), PREMIERE = (-?\d+), ECART = (\d+);/);
  const [PAR_MUR, PREMIERE, ECART] = ligne.slice(1).map(Number);
  const place = k => ({ cote: k < PAR_MUR ? 'left' : 'right', z: PREMIERE - (k % PAR_MUR) * ECART });
  const places = Array.from({ length: 16 }, (_, k) => place(k));
  assert.equal(new Set(places.map(p => p.cote + p.z)).size, 16);
  assert.equal(places.filter(p => p.cote === 'left').length, 8);
  const atelier = Math.max(...[...js.matchAll(/objet\('dr-(?:table|mannequin|miroir)', (-\d+)/g)].map(m => Number(m[1])));
  assert.ok(Math.min(...places.map(p => p.z)) > atelier + 100, 'le dernier cintre reste devant la table et le mannequin');
  const len = Number(lire('ui/dressing/dressing.css').match(/--len:(\d+)px/)[1]);
  assert.ok(Math.min(...places.map(p => p.z)) > 500 - len, 'tous dans la pièce');
  assert.ok(ECART >= 70, 'les habits sont espacés');
});

test('règles du labo : pas de filtre CSS dans la pièce, rien de partagé avec le labo', () => {
  const css = lire('ui/dressing/dressing.css'), html = lire('ui/dressing/dressing.html');
  assert.doesNotMatch(css, /filter\s*:/);
  assert.doesNotMatch(css + html, /\blb-/);
  assert.match(css, /--len:1800px/);
  assert.match(css, /body\.valo #dressing\{[^}]*--sig:#ff2b3f/, 'en mode Valorant, la pièce passe au rouge comme le dashboard');
  assert.match(css, /zoom:var\(--zf\)/, 'les faces sont dessinées à moitié taille (mémoire graphique)');
});

test('le script de la pièce et celui des tenues sont valides', () => {
  new vm.Script(lire('ui/dressing/dressing.js'));
  new vm.Script('(function(){const root={},G={},TORSO="",HEM="",POCKET="";function react(){}\n' + lire('ui/phospho/tenues.js') + '\n})');
});

test('fins de ligne CRLF, comme les autres morceaux, et pas de tiret long', () => {
  for (const f of ['ui/dressing/dressing.css', 'ui/dressing/dressing.html', 'ui/dressing/dressing.js', 'ui/phospho/tenues.js']) {
    const t = lire(f);
    assert.ok(!/[^\r]\n/.test(t), f + ' : CRLF');
    assert.ok(!t.includes('—'), f + ' : pas de tiret long');
  }
});
