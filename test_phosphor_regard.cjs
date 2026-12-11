// Les yeux de Phospho côté page (ui/phospho/regard.js). Lancer : node --test test_phosphor_regard.cjs
// regard.js vit dans la fermeture de Phospho : on le charge seul avec les quelques noms dont il a besoin.
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

function charger() {
  const ici = { t: 1000000, ecoute: {}, reactions: [], bulles: [], envois: [], musique: false };
  const code = fs.readFileSync(path.join(__dirname, 'ui', 'phospho', 'regard.js'), 'utf8');
  const sandbox = {
    window: { addEventListener: (nom, f) => { (ici.ecoute[nom] = ici.ecoute[nom] || []).push(f); } },
    fetch: (url, o) => { ici.envois.push(url); return Promise.resolve(); },
    setTimeout: f => f(),
    ici, Math, Object,
  };
  vm.createContext(sandbox);
  vm.runInContext(`
    const now = () => ici.t;
    const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
    const faces = { neutre: { t: null, setAttribute(k, v) { this.t = v; }, removeAttribute() { this.t = null; } } };
    let dragging = false, lyr = { on: false }, root = { hidden: false }, lastActivity = 0, shownFace = 'neutre', wokeAt = 0, trust = 10;
    const gameForMood = () => false, musicOn = () => ici.musique, idlePose = () => 'repos';
    const litDort = () => !!ici.dort;                                  // au lit (lit.js) : il ne te suit pas des yeux
    const react = (face, pose) => ici.reactions.push(face + '/' + pose);
    const say = t => ici.bulles.push(t);
    const wakeUp = () => ici.reactions.push('reveil');
    const trustAdd = n => { trust += n; };
    ${code}
    ici.faces = faces;
    ici.api = { vueRegard, vueVisage, vueTete, activite: () => lastActivity, dodo: () => { shownFace = 'dodo'; } };
  `, sandbox);
  ici.envoyer = (type, d) => (ici.ecoute['boxscreen:' + type] || []).forEach(f => f({ detail: d }));
  ici.la = (d = {}) => ici.envoyer('vue', { present: true, x: 0, y: 0, sourire: 0, baille: 0, decalage: 0, ...d });
  return ici;
}

test('ses yeux suivent Hedi autour de sa place habituelle, le curseur passe avant', () => {
  const ici = charger();
  assert.equal(ici.api.vueRegard(), null);
  ici.la({ x: 0.2, y: 0.3 });                       // sa place habituelle : le centre
  assert.deepEqual(ici.api.vueRegard(), { tx: 0, ty: 0 });
  ici.la({ x: 0.3, y: 0.2 });                       // un petit pas à droite et vers le haut : bien marqué
  const r = ici.api.vueRegard();
  assert.ok(r.tx > 3 && r.ty < -2, JSON.stringify(r));
  ici.la({ x: 1, y: 0.3 });
  assert.equal(ici.api.vueRegard().tx, 12);         // au bout
  ici.ecoute.pointermove[0]();
  assert.equal(ici.api.vueRegard(), null);
  ici.t += 3000;
  ici.la({ x: 1 });
  assert.ok(ici.api.vueRegard());
  ici.t += 2000;                                   // plus de nouvelles du worker
  assert.equal(ici.api.vueRegard(), null);
});

test('son visage glisse et sa tête se tourne vers Hedi, puis reviennent', () => {
  const ici = charger();
  ici.la({ x: 0 });
  ici.la({ x: 1 });
  for (let i = 0; i < 60; i++) ici.api.vueVisage('neutre');
  assert.match(ici.faces.neutre.t, /^translate\(9\.\d+ /);
  assert.ok(ici.api.vueTete() > 5);
  ici.envoyer('vue_info', { quoi: 'eteint' });
  for (let i = 0; i < 120; i++) ici.api.vueVisage('neutre');
  assert.equal(ici.faces.neutre.t, null);
  assert.ok(Math.abs(ici.api.vueTete()) < 0.1);
});

test('il sait que tu es là, et te salue quand tu reviens', () => {
  const ici = charger();
  ici.la();
  assert.equal(ici.api.activite(), ici.t);
  ici.envoyer('vue', { present: false });
  ici.t += 4 * 60000;
  ici.la();
  assert.ok(ici.reactions.includes('content/salut'));
  assert.ok(ici.bulles.includes('Te revoilà !'));
});

test('retour en plein gros dodo : il se réveille', () => {
  const ici = charger();
  ici.la();
  ici.envoyer('vue', { present: false });
  ici.api.dodo();
  ici.t += 4 * 60000;
  ici.la();
  assert.ok(ici.reactions.includes('reveil'));
});

test('sourire tenu : il te le rend, pas pendant la musique', () => {
  const ici = charger();
  ici.la({ sourire: 0.8 });
  ici.t += 800;
  ici.la({ sourire: 0.8 });
  assert.equal(ici.reactions.filter(r => r.startsWith('content')).length, 1);
  ici.t += 30000;
  ici.musique = true;
  ici.la({ sourire: 0.1 }); ici.la({ sourire: 0.8 }); ici.t += 800; ici.la({ sourire: 0.8 });
  assert.equal(ici.reactions.filter(r => r.startsWith('content')).length, 1);
});

test('bâillement contagieux', () => {
  const ici = charger();
  ici.la({ baille: 0.9 });
  ici.t += 1300;
  ici.la({ baille: 0.9 });
  assert.ok(ici.reactions.includes('fatigue/etire'));
});

test('demande de photo, accord, touche O', () => {
  const ici = charger();
  ici.envoyer('vue_demande', { texte: 'Je peux ?', secondes: 20 });
  assert.ok(ici.bulles.includes('Je peux ?'));
  ici.envoyer('vue_info', { quoi: 'photo_oui' });
  assert.ok(ici.bulles.some(b => b.includes('Clic')));
  ici.envoyer('vue_remarque', { texte: 'Joli sweat, Hedi ?' });
  assert.ok(ici.bulles.includes('Joli sweat, Hedi ?'));
  const touche = ici.ecoute.keydown[0];
  touche({ key: 'o', target: { closest: () => null } });
  touche({ key: 'o', target: { closest: () => ({}) } });               // dans un champ : rien
  touche({ key: 'o', ctrlKey: true, target: { closest: () => null } });
  assert.deepEqual(ici.envois, ['/api/vue/touche']);
});

test("éteint : il ne te suit plus", () => {
  const ici = charger();
  ici.la({ x: 0.5 });
  ici.envoyer('vue_info', { quoi: 'eteint' });
  assert.equal(ici.api.vueRegard(), null);
});

test('au lit (lit.js) : il ne te suit pas des yeux et ne te salue pas', () => {
  const ici = charger();
  ici.dort = true;
  ici.t += 1000; ici.la({ x: 0.4 });
  for (let i = 0; i < 40; i++) { ici.t += 100; ici.la({ x: 0.4 }); ici.api.vueVisage('neutre'); }
  assert.equal(ici.faces.neutre.t, null, 'son visage ne glisse pas');
  ici.envoyer('vue', { present: false }); ici.t += 4 * 60000; ici.la();
  assert.deepEqual(ici.bulles, [], 'pas de « Te revoilà » ni de réveil');
  assert.ok(!ici.reactions.includes('reveil'));
});
