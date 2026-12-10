// Morceau analysé côté page (ui/phospho/structure.js). Lancer : node --test test_phosphor_structure.cjs
// structure.js vit dans la fermeture de Phospho : on le charge seul avec les quelques noms dont il a besoin.
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

function charger() {
  const ici = { t: 100000, ecoute: {} };
  const code = fs.readFileSync(path.join(__dirname, 'ui', 'phospho', 'structure.js'), 'utf8');
  const sandbox = {
    window: { addEventListener: (nom, f) => { ici.ecoute[nom] = f; } },
    ici, Math, Object,
  };
  vm.createContext(sandbox);
  vm.runInContext(`
    const now = () => ici.t;
    const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
    const smooth = v => v * v * (3 - 2 * v);
    const NEUTRAL = { al: 14, ar: -14, el: 8, er: 8, hl: 0, hr: 0, ll: 0, lr: 0, hd: 0, nd: 0, y: 0, rot: 0, x: 0, sq: 0, spin: 0 };
    let beatMs = 500, eSlow = 0.3;
    ${code}
    ici.api = { prevuOn, prevuS, prevuCoupure, prevuMontee, prevuAttente, prevuFort, prevuChoix, prevuPose,
                grille: v => { prevuGrid = v; } };
  `, sandbox);
  ici.envoyer = d => ici.ecoute['boxscreen:structure']({ detail: d });
  return ici;
}

const BASE = { ok: true, cle: 'a|b', s: 60, tempo: 120, partie: 'refrain', lettre: 'B', rang: 1, energie_partie: 0.8,
               debut_partie: 56, montee: null, coupure: null, drop_dans: null, drops: 0 };

test('rien sans les temps numérotés ni message récent', () => {
  const ici = charger();
  ici.envoyer(BASE);
  assert.equal(ici.api.prevuOn(), false);
  ici.api.grille(true);
  assert.equal(ici.api.prevuOn(), true);
  ici.t += 2000;
  assert.equal(ici.api.prevuOn(), false);
});

test("l'heure du morceau avance entre deux messages", () => {
  const ici = charger();
  ici.api.grille(true);
  ici.envoyer(BASE);
  ici.t += 250;
  assert.equal(ici.api.prevuS(), 60.25);
});

test('montée, attente du drop, coupure', () => {
  const ici = charger();
  ici.api.grille(true);
  ici.envoyer({ ...BASE, s: 70, montee: [66, 74], drop_dans: 4 });
  assert.equal(ici.api.prevuMontee(), 0.5);
  assert.equal(ici.api.prevuAttente(), false);
  ici.t += 200;
  ici.envoyer({ ...BASE, s: 73.7, montee: [66, 74], drop_dans: 0.3 });   // 0,3 s avant le drop : moins d'un temps
  assert.equal(ici.api.prevuAttente(), true);
  const pose = ici.api.prevuPose({ sq: 0 });
  assert.equal(pose.sq, 1.25);
  ici.envoyer({ ...BASE, s: 48.5, coupure: [48, 49.5] });
  assert.equal(ici.api.prevuCoupure(), true);
  ici.t += 1200;
  assert.equal(ici.api.prevuCoupure(), false);
});

test('il se baisse pendant la montée', () => {
  const ici = charger();
  ici.api.grille(true);
  ici.envoyer({ ...BASE, s: 73, montee: [66, 74], drop_dans: 1 });   // presque au bout (pas encore le dernier temps)
  const out = ici.api.prevuPose({ sq: 0.1, x: 10, rot: 4, hd: 2, al: 100, ar: -100, el: 10, er: 10 });
  assert.ok(out.sq > 1);
  assert.ok(out.x < 4 && out.al < 20);
});

test('refrain fort, couplet doux', () => {
  const ici = charger();
  ici.api.grille(true);
  ici.envoyer(BASE);
  assert.equal(ici.api.prevuFort(), true);
  ici.envoyer({ ...BASE, partie: 'couplet', lettre: 'A' });
  assert.equal(ici.api.prevuFort(), false);
});

test('mêmes pas pour la même partie, écoute après écoute', () => {
  const a = charger(), b = charger();
  for (const ici of [a, b]) { ici.api.grille(true); ici.envoyer(BASE); }
  assert.equal(a.api.prevuChoix(16), b.api.prevuChoix(16));
  const choix = new Set();
  for (let s = 56; s < 120; s += 4) { a.envoyer({ ...BASE, s }); choix.add(a.api.prevuChoix(16)); }
  assert.ok(choix.size > 1);                               // les phrases suivantes changent de pas
});
