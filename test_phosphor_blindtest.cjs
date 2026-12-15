// Blind test dans la page (ui/blindtest/) : touche Q, déroulé d'une partie, compte à rebours, écran de fin.
// Lancer : node --test test_phosphor_blindtest.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const test = require('node:test');
const vm = require('node:vm');

const page = require('./ui_assemble.cjs').page();
const lire = f => fs.readFileSync(f, 'utf8');
const debut = page.indexOf('<!-- ── Blind test (touche Q');
const script = page.slice(debut).match(/<script>\r?\n([\s\S]+?)<\/script>/)[1];

test('le bloc est avant la Deathmap, et le lecteur d\'extraits est dans la page', () => {
  assert.ok(debut > 0 && debut < page.indexOf('<!-- ── Deathmap (touche D)'), 'ses touches passent avant la Deathmap et Wrapped');
  assert.ok(page.indexOf('window.extraits = {') > 0, 'le lecteur d\'extraits est dans la page');
});

test('la touche Q n\'est prise nulle part ailleurs', () => {
  const autres = page.slice(0, debut) + page.slice(page.indexOf('<!-- ── Deathmap (touche D)'));
  assert.doesNotMatch(autres, /(k|key|e\.key)\s*===\s*'q'|KeyQ/);
});

test('fins de ligne CRLF et pas de tiret long', () => {
  for (const f of ['ui/blindtest/blindtest.css', 'ui/blindtest/blindtest.html', 'ui/blindtest/blindtest.js']) {
    const t = lire(f);
    assert.ok(!/[^\r]\n/.test(t), f + ' : CRLF');
    assert.ok(!t.includes('—'), f + ' : pas de tiret long');
  }
});

// ── Un faux navigateur, juste assez pour jouer une partie ──
function monde(reponses) {
  const els = {};
  const el = id => els[id] || (els[id] = {
    id, hidden: true, textContent: '', value: '', innerHTML: '', children: [], style: { setProperty() {}, transform: '' },
    cls: new Set(), listeners: {}, focused: false,
    classList: { add(c) { this.o.cls.add(c); }, remove(c) { this.o.cls.delete(c); }, toggle(c, on) { on ? this.o.cls.add(c) : this.o.cls.delete(c); },
                 contains(c) { return this.o.cls.has(c); } },
    addEventListener(t, f) { this.listeners[t] = f; }, focus() { this.focused = true; }, appendChild(c) { this.children.push(c); },
    removeAttribute() {}, get offsetWidth() { return 1; },
  });
  const objet = id => { const o = el(id); o.classList.o = o; return o; };
  const body = { cls: new Set(), classList: { add: c => body.cls.add(c), remove: c => body.cls.delete(c) } };
  const document = { getElementById: objet, body, querySelector: () => null,
                     createElement: () => ({ textContent: '', append() {}, appendChild() {}, addEventListener() {} }) };
  const appels = [], intervals = [];
  let horloge = 0;
  const fetch = async (url, opts = {}) => {
    const corps = opts.body ? JSON.parse(opts.body) : null;
    const action = url.replace('/api/blindtest/', '').split('?')[0];
    appels.push([action, corps]);
    const r = reponses[action];
    return { ok: true, json: async () => (typeof r === 'function' ? r(corps) : r) || { ok: true, evenements: [] } };
  };
  const joues = [];
  const extraits = {
    charger: async () => ({}), pauseMusique: async () => { appels.push(['pause']); return true; },
    reprendreMusique: async () => { appels.push(['reprise']); return true; },
    jouer: async n => { joues.push(n); return { arreter() {}, fin: new Promise(() => {}) }; },
  };
  const ecoute = {};
  const window = {
    extraits, phospho: { dire: t => appels.push(['dire', t]), react() {} },
    addEventListener: (t, f) => { ecoute[t] = f; },
  };
  const ctx = { window, document, fetch, performance: { now: () => horloge }, JSON, Promise, Math, String, Error,
                setTimeout: f => { Promise.resolve().then(f); return 0; },
                setInterval: f => { intervals.push(f); return intervals.length; }, clearInterval: k => { if (k) intervals[k - 1] = null; } };
  window.document = document;
  for (const id of ['classement', 'deathmap', 'generique', 'chambre', 'labo', 'dressing']) window[id] = null;
  vm.runInNewContext(script, ctx);
  const touche = (key, cible = { closest: () => null }) => {
    let stop = false;
    ecoute.keydown({ key, target: cible, preventDefault() {}, stopImmediatePropagation() { stop = true; } });
    return stop;
  };
  const tic = ms => { horloge += ms; intervals.forEach(f => f && f()); };
  const attendre = async () => { for (let k = 0; k < 40; k++) await Promise.resolve(); };
  return { bt: window.blindtest, el: objet, appels, joues, touche, tic, attendre, body };
}

const partie = (n = 2) => ({
  nouvelle: { ok: true, id: 'p1', manches: ['111111', '222222'].slice(0, n), record: 5, annonce: 'Blind test !' },
  manche: { ok: true },
  reponse: c => c.texte === 'rosalia'
    ? { ok: true, seq: 2, i: 0, source: 'clavier', bon: true, artiste: true, titre: true, bonus: false, points: 3, score: 3,
        termine: true, reaction: 'Tout bon, Hedi !', revele: { artist: 'Rosalía', title: 'Malamente', vid: 'tJkPh2vluFQ' } }
    : { ok: true, seq: 1, i: 0, source: 'clavier', bon: false, artiste: false, titre: false, points: 0, score: 0 },
  fin: { ok: true, revele: { artist: 'Angèle', title: 'Balance ton quoi', vid: null }, points: 0, artiste: false, titre: false,
         score: 3, reaction: 'C\'était Angèle, Hedi.' },
  terminer: { ok: true, score: 3, max: 8, record: 5, nouveau_record: false, rates: [{ artist: 'Angèle', title: 'Balance ton quoi' }],
              reaction: '3 points.' },
  etat: { ok: true, evenements: [] },
});

test('Q ouvre le blind test, sauf si un autre écran est ouvert ou si on tape dans un champ', async () => {
  const m = monde(partie());
  assert.equal(m.touche('q', { closest: () => true }), false, 'Q tapé dans un champ : rien');
  assert.equal(m.bt.open, false);
  assert.equal(m.touche('q'), true);
  assert.equal(m.bt.open, true);
  assert.equal(m.el('blindtest').hidden, false);
  assert.ok(m.body.cls.has('bt-ici'), 'Phospho passe au-dessus du jeu');
  await m.attendre();
  assert.deepEqual(m.appels[0], ['nouvelle', {}]);
  assert.ok(m.appels.some(a => a[0] === 'pause'), 'YouTube en pause pendant la partie');
});

test('une partie : bonne réponse tapée, puis temps écoulé, puis écran de fin', async () => {
  const m = monde(partie());
  m.touche('q');
  await m.attendre();
  assert.deepEqual(m.joues, ['111111']);
  assert.equal(m.el('bt-round').textContent, 'Manche 1 / 2');
  assert.equal(m.el('bt-count').textContent, 20);
  m.el('bt-input').value = 'beyonce';
  m.el('bt-form').listeners.submit({ preventDefault() {} });
  await m.attendre();
  assert.equal(m.el('bt-msg').textContent, 'Non… cherche encore.');
  m.el('bt-input').value = 'rosalia';
  m.el('bt-form').listeners.submit({ preventDefault() {} });
  await m.attendre();
  assert.equal(m.el('bt-score').textContent, 3);
  assert.equal(m.el('bt-r-title').textContent, 'Malamente');
  assert.ok(m.appels.some(a => a[0] === 'dire' && a[1] === 'Tout bon, Hedi !'));
  await m.attendre();
  assert.deepEqual(m.joues, ['111111', '222222']);
  m.tic(16000);
  assert.equal(m.el('bt-count').textContent, 4);
  assert.ok(m.el('bt-count').cls.has('fin'), 'les 5 dernières secondes changent de couleur');
  m.tic(4000);
  await m.attendre();
  assert.ok(m.appels.some(a => a[0] === 'fin' && a[1].i === 1), 'temps écoulé : le serveur dévoile le morceau');
  assert.equal(m.el('bt-r-artist').textContent, 'Angèle');
  await m.attendre();
  assert.ok(m.appels.some(a => a[0] === 'terminer'));
  assert.ok(m.appels.some(a => a[0] === 'reprise'), 'YouTube repart à la fin');
  assert.equal(m.el('bt-end').hidden, false);
  assert.match(m.el('bt-e-score').innerHTML, /^3<small> \/ 8/);
  assert.equal(m.el('bt-e-sub').textContent || m.el('bt-e-sub').innerHTML, 'Record : 5');
});

test('Entrée vide : on passe la manche', async () => {
  const m = monde(partie(1));
  m.touche('q');
  await m.attendre();
  m.el('bt-input').value = '';
  m.el('bt-form').listeners.submit({ preventDefault() {} });
  await m.attendre();
  assert.ok(m.appels.some(a => a[0] === 'fin' && a[1].i === 0));
});

test('Échap en pleine partie : abandon, YouTube repart, les autres touches attendaient', async () => {
  const m = monde(partie());
  m.touche('q');
  await m.attendre();
  assert.equal(m.touche('w'), true, 'ouvert : W n\'ouvre pas le Wrapped');
  m.touche('Escape');
  await m.attendre();
  assert.equal(m.bt.open, false);
  assert.equal(m.el('blindtest').hidden, true);
  assert.ok(m.appels.some(a => a[0] === 'abandon' && a[1].id === 'p1'));
  assert.ok(m.appels.some(a => a[0] === 'reprise'));
  assert.equal(m.touche('w'), false, 'fermé : les touches repartent vers la page');
});

test('pas assez d\'extraits : Phospho le dit, rien ne se joue', async () => {
  const m = monde({ nouvelle: { ok: false, message: 'Il me faut au moins 5 extraits, Hedi.' } });
  m.touche('q');
  await m.attendre();
  assert.equal(m.el('bt-wait').textContent, 'Il me faut au moins 5 extraits, Hedi.');
  assert.deepEqual(m.joues, []);
  assert.ok(!m.appels.some(a => a[0] === 'pause'));
});

// ── Avec les potes (salon.py) ──
const salon = (presents = 2) => ({
  ...partie(1),
  '/api/salon': { code: 'ABC234', adresse: 'http://192.168.1.20:7420/salon?c=ABC234', adresses: 1,
                  joueurs: [{ id: 'a1', nom: 'Sam', la: presents > 0 }, { id: 'b2', nom: 'Léa', la: presents > 1 }], tableau: [] },
  nouvelle: c => c && c.salon
    ? { ok: true, id: 'p2', manches: ['111111'], record: 5, annonce: 'Entre potes !', salon: true, joueurs: ['Sam', 'Léa'] }
    : { ok: true, id: 'p1', manches: ['111111'], record: 5, annonce: 'Blind test !', potes: 0 },
  etat: { ok: true, evenements: [{ seq: 1, i: 0, source: 'pote', nom: 'Léa', bon: true, artiste: true, titre: true, bonus: false,
                                   points: 3, score: 3, termine: true, reaction: 'Léa a tout trouvé !',
                                   joueurs: [{ nom: 'Léa', points: 3 }], revele: { artist: 'Rosalía', title: 'Malamente', vid: null } }],
          joueurs: [{ nom: 'Léa', score: 3, artiste: true, titre: true }, { nom: 'Sam', score: 0, artiste: false, titre: false }] },
  terminer: { ok: true, salon: true, classement: [{ nom: 'Léa', score: 3 }, { nom: 'Sam', score: 0 }], max: 4, score: 3,
              gagnants: ['Léa'], tableau: [{ nom: 'Léa', meilleur: 3, parties: 1, victoires: 1 }], reaction: 'Léa gagne !' },
});

test('P pendant la préparation : la partie seule est abandonnée, le salon s\'ouvre avec le QR code', async () => {
  const m = monde(salon());
  m.touche('q');
  for (let k = 0; k < 40 && m.el('bt-hint').hidden; k++) await Promise.resolve();
  assert.equal(m.el('bt-hint').hidden, false, 'l\'aide « P » est montrée pendant la préparation');
  m.touche('p');
  await m.attendre();
  assert.ok(m.appels.some(a => a[0] === 'abandon' && a[1].id === 'p1'));
  assert.equal(m.el('bt-salle').hidden, false);
  assert.match(m.el('bt-qr').src, /^\/api\/salon\/qr\.svg\?ip=0&v=/);
  assert.equal(m.el('bt-adr').textContent, '192.168.1.20:7420/salon?c=ABC234');
  assert.deepEqual(m.joues, [], 'rien ne se joue dans le salon');
});

test('des téléphones attendent déjà : Q ouvre le salon tout seul', async () => {
  const r = salon();
  r.nouvelle = c => c && c.salon ? salon().nouvelle(c) : { ok: true, id: 'p1', manches: ['111111'], record: 5, annonce: '', potes: 2 };
  const m = monde(r);
  m.touche('q');
  await m.attendre();
  assert.ok(m.appels.some(a => a[0] === 'abandon' && a[1].id === 'p1'));
  assert.equal(m.el('bt-salle').hidden, false);
});

test('salon vide : Entrée ne lance rien et le dit', async () => {
  const m = monde(salon(0));
  m.bt.potes();
  await m.attendre();
  m.touche('Enter');
  await m.attendre();
  assert.ok(!m.appels.some(a => a[0] === 'nouvelle'));
  assert.match(m.el('bt-salle-msg').textContent, /Personne/);
});

test('une partie entre potes : scores de chacun, morceau dévoilé avec qui a marqué, classement à la fin', async () => {
  const m = monde(salon());
  m.bt.potes();
  await m.attendre();
  m.touche('Enter');
  await m.attendre();
  assert.ok(m.appels.some(a => a[0] === 'nouvelle' && a[1].salon === true));
  assert.ok(m.el('blindtest').cls.has('bt-salon'), 'en mode salon : pas de champ de réponse sur le PC');
  assert.equal(m.el('bt-potes').hidden, false);
  assert.deepEqual(m.joues, ['111111']);
  assert.equal(m.el('bt-input').focused, false, 'le PC ne prend pas la réponse');
  m.tic(300);
  await m.attendre();
  assert.ok(m.appels.some(a => a[0] === 'dire' && a[1] === 'Léa a tout trouvé !'));
  assert.equal(m.el('bt-r-title').textContent, 'Malamente');
  assert.equal(m.el('bt-r-pts').textContent, 'Léa +3');
  assert.equal(m.el('bt-score').textContent, 3, 'en tête : 3 points');
  await m.attendre();
  assert.ok(m.appels.some(a => a[0] === 'terminer'));
  assert.equal(m.el('bt-end').hidden, false);
  assert.equal(m.el('bt-e-score').textContent, 'Léa');
  assert.match(m.el('bt-e-sub').textContent, /3 points sur 4/);
  assert.ok(m.appels.some(a => a[0] === 'dire' && a[1] === 'Léa gagne !'));
});
