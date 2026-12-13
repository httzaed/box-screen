// La carte graphique, 4e zone du panneau 03 Éclairage (ui/carte_graphique/, gpu_led.py).
// Lancer : node --test test_phosphor_carte_graphique.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const test = require('node:test');
const vm = require('node:vm');

const page = require('./ui_assemble.cjs').page();
const lire = f => fs.readFileSync(f, 'utf8');
const debut = page.indexOf('<!-- ── Carte graphique');
const script = page.slice(debut).match(/<script>\r?\n([\s\S]+?)<\/script>/)[1];
const j = x => JSON.parse(JSON.stringify(x));   // objets nés dans le vm

test('le bloc est dans la page, avant les réglages ; la case GPU est la 4e zone', () => {
  assert.ok(debut > 0);
  assert.ok(debut < page.indexOf('<!-- ── Réglages (touche U)'));
  const zones = [...page.matchAll(/class="zone-btn[^"]*" data-zone="(\w+)"/g)].map(m => m[1]);
  assert.deepEqual(zones, ['case', 'fans', 'keyboard', 'gpu']);
  // le tableau ne repeint pas la case GPU avec les couleurs des autres zones
  assert.ok(/if \(key === 'gpu'\) return;/.test(lire('ui/tableau/api.js')));
});

test('CRLF, pas de tiret long, pas de classe partagée avec les zones', () => {
  for (const f of ['ui/carte_graphique/carte_graphique.css', 'ui/carte_graphique/carte_graphique.js']) {
    const t = lire(f);
    assert.ok(!/[^\r]\n/.test(t), f + ' : CRLF');
    assert.ok(!t.includes('—'), f + ' : pas de tiret long');
  }
  const js = lire('ui/carte_graphique/carte_graphique.js');
  assert.ok(!/class="[^"]*(led-mode-btn|color-swatch|palette)/.test(js));
  const css = lire('ui/carte_graphique/carte_graphique.css');
  assert.ok(!/filter\s*:|mix-blend-mode/.test(css));
  // zone GPU : les réglages des autres zones sont cachés, la partie GPU n'apparaît que là
  for (const sel of ['.lighting-modes', '#classic-effects', '.palettes', '#zone-behavior']) {
    assert.ok(css.includes('#lighting.zone-gpu > ' + sel), sel);
  }
  assert.ok(css.includes('#lighting:not(.zone-gpu) > #cg{display:none}'));
});

function calcul() {
  const window = {};
  const document = { getElementById: () => null };
  vm.runInNewContext(script, { window, document, setTimeout, clearTimeout });
  return window.carteGraphique.calcul;
}

// Les vrais modes de la 4090 Suprim Liquid X de Hedi (journal du 13 décembre)
const ETAT = {
  etat: 'prete',
  modes: [{ nom: 'Off', couleurs: 0, vitesse: false, lumiere: false },
          { nom: 'Direct', couleurs: 1, vitesse: false, lumiere: true, crans_lumiere: 5 },
          { nom: 'Rainbow Wave', couleurs: 0, vitesse: true, lumiere: true, crans_vitesse: 3, crans_lumiere: 5 },
          { nom: 'Wave', couleurs: 3, vitesse: true, lumiere: true, crans_vitesse: 3, crans_lumiere: 5 },
          { nom: 'Breathing', couleurs: 2, vitesse: true, lumiere: true, crans_vitesse: 3, crans_lumiere: 5 }],
  actif: { nom: 'Breathing', couleurs: ['#ff0000', '#00ff00'], vitesse: 50, lumiere: 100 } };
const K = { vitesse: 100, lumiere: 75 };

test('les noms en français et une aide pour chaque effet de la carte', () => {
  const c = calcul();
  assert.equal(c.nomMode('Rainbow Wave'), 'Arc-en-ciel');
  assert.equal(c.nomMode('Direct'), 'Fixe');
  assert.equal(c.nomMode('Truc'), 'Truc');
  assert.match(c.aide({ nom: 'Breathing', couleurs: 2 }), /respiration\. 2 couleurs\.$/);
  assert.match(c.aide({ nom: 'Rhythm', couleurs: 1 }), /N'écoute pas ta musique/);
  const vrais = ['Off', 'Direct', 'Rainbow Wave', 'Magic', 'Color Cycle', 'Patrolling', 'Streaming', 'Lightning',
                 'Wave', 'Meteor', 'Stack', 'Rhythm', 'Flowing', 'Whirling', 'Fade In', 'Breathing', 'Flashing', 'Double Flashing'];
  for (const n of vrais) assert.notEqual(c.aide({ nom: n, couleurs: 0 }), n, n + ' a une aide');
  assert.equal(c.ledDe('green'), '#00ff14');
  assert.equal(c.pas(3), 50);
  assert.equal(c.pas(5), 25);
});

test('chaque case de l\'effet est remplie (le jaune du 13 décembre)', () => {
  const c = calcul();
  // Une seule couleur choisie sur Respiration : les deux cases la prennent
  assert.deepEqual(j(c.reglage(ETAT, { couleur: 'violet', n: 0 }, K, [null, null, null])),
                   { mode: 'Breathing', couleurs: ['violet', 'violet'], vitesse: 100, lumiere: 75 });
  // Deux couleurs choisies
  assert.deepEqual(j(c.reglage(ETAT, { couleur: 'blue', n: 1 }, K, ['red', null, null])),
                   { mode: 'Breathing', couleurs: ['red', 'blue'], vitesse: 100, lumiere: 75 });
  // Vague : trois cases
  assert.deepEqual(j(c.reglage(ETAT, { mode: 'Wave' }, K, ['red', 'blue', null])).couleurs, ['red', 'blue', 'red']);
  // Rien de choisi ici : la couleur 1 de la carte partout
  assert.deepEqual(j(c.reglage(ETAT, {}, K, [null, null, null])).couleurs, ['#ff0000', '#ff0000']);
});

test('les autres cas', () => {
  const c = calcul();
  assert.deepEqual(j(c.reglage(ETAT, { mode: 'Rainbow Wave' }, K, ['red', null, null])),
                   { mode: 'Rainbow Wave', couleurs: [], vitesse: 100, lumiere: 75 });
  // une couleur sur un effet sans couleur : la carte passe en fixe
  const arc = Object.assign({}, ETAT, { actif: { nom: 'Rainbow Wave', couleurs: [] } });
  assert.deepEqual(j(c.reglage(arc, { couleur: 'green', n: 0 }, K, [null, null, null])),
                   { mode: 'Direct', couleurs: ['green'], vitesse: null, lumiere: 75 });
  assert.equal(c.reglage({ modes: [] }, { mode: 'Off' }, K, [null, null, null]), null);
});
