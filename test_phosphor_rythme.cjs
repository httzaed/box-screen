// Jeu de rythme dans la page (ui/rythme/) : touche J, catalogue, partie, frappes W et D, fin, Phospho qui danse.
// Lancer : node --test test_phosphor_rythme.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const test = require('node:test');
const vm = require('node:vm');

const page = require('./ui_assemble.cjs').page();
const lire = f => fs.readFileSync(f, 'utf8');
const debut = page.indexOf('<!-- ── Jeu de rythme (touche J)');
const script = page.slice(debut).match(/<script>\r?\n([\s\S]+?)<\/script>/)[1];

test('le bloc est avant le blind test, et la touche J n\'est prise nulle part ailleurs', () => {
  assert.ok(debut > 0 && debut < page.indexOf('<!-- ── Blind test (touche Q'), 'ses touches passent avant les autres écrans');
  const autres = page.slice(0, debut) + page.slice(page.indexOf('<!-- ── Blind test (touche Q'));
  assert.doesNotMatch(autres, /(k|key|e\.key)\s*===\s*'j'|KeyJ/);
});

test('fins de ligne CRLF et pas de tiret long', () => {
  for (const f of ['ui/rythme/rythme.css', 'ui/rythme/rythme.html', 'ui/rythme/rythme.js']) {
    const t = lire(f);
    assert.ok(!/[^\r]\n/.test(t), f + ' : CRLF');
    assert.ok(!t.includes('—'), f + ' : pas de tiret long');
  }
});

test('le dashboard ne se dessine plus sous le jeu, et la page lisse son horloge', () => {
  assert.match(lire('ui/rythme/rythme.css'), /body\.ry-ici main\.app,body\.ry-ici \.bg-floor,body\.ry-ici \.crt-overlay\{visibility:hidden\}/);
  const js = lire('ui/rythme/rythme.js');
  assert.match(js, /function suivre\(actuel, cible\)/);
  assert.match(js, /horloges\(j\);\r?\n\s+const s0 =/, 'l\'horloge avance une fois par image, avant le dessin');
});

test('Phospho danse selon le jeu (danse.js lit window.rythme)', () => {
  const danse = lire('ui/phospho/danse.js');
  assert.match(danse, /return rythmeForme\(prevuPose\(out\)\);/);
  assert.match(danse, /function rythmeForme\(out\)[\s\S]+r\.joue[\s\S]+r\.rateAt/);
});

// ── Un faux navigateur, juste assez pour jouer une partie ──
function monde(reponses) {
  const els = {};
  const nouveau = (id) => {
    const o = {
      id, hidden: true, textContent: '', innerHTML: '', children: [], dataset: {}, style: {},
      cls: new Set(), listeners: {}, focused: false, clientWidth: 500, clientHeight: 800,
      addEventListener(t, f) { this.listeners[t] = f; }, focus() { this.focused = true; },
      append(...c) { this.children.push(...c); }, appendChild(c) { this.children.push(c); }, scrollIntoView() {},
      getContext: () => null,
    };
    o.classList = { add: c => o.cls.add(c), remove: c => o.cls.delete(c), toggle: (c, on) => (on ? o.cls.add(c) : o.cls.delete(c)),
                    contains: c => o.cls.has(c) };
    return o;
  };
  const el = id => els[id] || (els[id] = nouveau(id));
  const crees = [];
  const body = { cls: new Set() };
  body.classList = { add: c => body.cls.add(c), remove: c => body.cls.delete(c), contains: c => body.cls.has(c) };
  const document = { getElementById: el, body, querySelector: () => null, hasFocus: () => true,
                     createElement: () => { const o = nouveau(null); crees.push(o); return o; } };
  el('rythme').querySelectorAll = () => crees.concat(el('ry-encours')).filter(o => o.cls.has('sel'));
  el('rythme').querySelector = sel => {
    const m = sel.match(/data-i="(\d+)"/);
    return m ? crees.find(o => o.dataset.i == m[1]) || null : null;
  };
  const appels = [];
  let horloge = 1000;
  let timers = [];
  const fetch = async (url, opts = {}) => {
    const corps = opts.body ? JSON.parse(opts.body) : null;
    const action = url.replace('/api/rythme/', '').split('?')[0];
    appels.push([action, corps, url]);
    const r = reponses[action];
    return { json: async () => (typeof r === 'function' ? r(corps, url) : r) || { ok: true } };
  };
  const extraits = {
    pauseMusique: async () => { appels.push(['pause']); return true; },
    reprendreMusique: async () => { appels.push(['reprise']); return true; },
    jouer: async n => { appels.push(['extrait', n]); return { arreter() {} }; },
  };
  const ecoute = {};
  const window = { extraits, phospho: { dire: t => appels.push(['dire', t]), react() {} },
                   addEventListener: (t, f) => { ecoute[t] = f; } };
  const ctx = { window, document, fetch, performance: { now: () => horloge }, JSON, Promise, Math, String, Number, Object, Date,
                getComputedStyle: () => ({ getPropertyValue: () => '', fontFamily: 'monospace' }),
                requestAnimationFrame: () => 1, cancelAnimationFrame() {},
                setTimeout: (f, ms) => { timers.push({ f, at: horloge + (ms || 0) }); return timers.length; },
                clearTimeout() {} };
  window.document = document;
  vm.runInNewContext(script, ctx);
  const touche = (key, extra = {}) => {
    let stop = false;
    ecoute.keydown({ key, target: { closest: () => null }, timeStamp: horloge, preventDefault() {}, stopImmediatePropagation() { stop = true; }, ...extra });
    return stop;
  };
  const attendre = async () => { for (let k = 0; k < 60; k++) await Promise.resolve(); };
  const tic = async ms => {
    horloge += ms;
    const prets = timers.filter(t => t.at <= horloge);
    timers = timers.filter(t => t.at > horloge);
    prets.forEach(t => t.f());
    await attendre();
  };
  return { ry: window.rythme, el, appels, touche, attendre, tic, body, crees };
}

const catalogue = {
  ok: true, calibre: true,
  en_cours: { cle: 'a|en cours', artist: 'Doechii', title: 'Denial', analyse: false, meilleur: null },
  morceaux: [
    { cle: 'linlin|dga', artist: 'LinLin', title: 'D GA', niveau: 'facile', extrait: '111111', meilleur: 82.5 },
    { cle: 'b|lent', artist: 'B', title: 'Lent', niveau: 'facile', extrait: '222222', meilleur: null },
    { cle: 'c|dur', artist: 'C', title: 'Dur', niveau: 'dur', extrait: null, meilleur: null },
  ],
};

function partie(evenements) {
  let lu = false;
  return {
    catalogue,
    nouvelle: c => ({ ok: true, id: 'p1', mode: 'partition', cle: c.cle, artist: 'LinLin', title: 'D GA', niveau: 'facile',
                      calibrer: false, notes: [{ t: 10, p: 'W', drop: false }, { t: 10.5, p: 'D', drop: false }], annonce: 'C\'est parti !' }),
    jeu: () => {
      const evs = lu ? [] : evenements;
      lu = true;
      return { ok: true, mode: 'partition', etat: evs.some(e => e.type === 'fin') ? 'fini' : 'joue', depart: 9, s: 10,
               evenements: evs, precision: 80, combo: 3, notes: 6,
               bilan: (evs.find(e => e.type === 'fin') || {}).bilan };
    },
    frappe: { ok: true },
    abandon: { ok: true },
  };
}

test('J ouvre le catalogue : le morceau en cours, puis les niveaux', async () => {
  const m = monde(partie([]));
  assert.equal(m.touche('j', { target: { closest: () => true } }), false, 'J tapé dans un champ : rien');
  assert.equal(m.touche('j'), true);
  assert.equal(m.ry.open, true);
  assert.equal(m.el('rythme').hidden, false);
  assert.ok(m.body.cls.has('ry-ici'), 'Phospho passe au-dessus du jeu');
  await m.attendre();
  assert.equal(m.el('ry-encours').hidden, false);
  assert.equal(m.el('ry-l-facile').children.length, 2);
  assert.equal(m.el('ry-l-moyen').children.length, 0);
  assert.equal(m.el('ry-l-dur').children.length, 1);
  assert.ok(m.el('ry-encours').cls.has('sel'), 'le morceau en cours est choisi d\'abord');
  assert.equal(m.touche('w'), true, 'ouvert : W n\'ouvre pas le Wrapped');
  assert.equal(m.touche('d'), true, 'ouvert : D n\'ouvre pas la Deathmap');
});

test('choisir un morceau joue son extrait (YouTube en pause), puis Entrée lance la partie', async () => {
  const m = monde(partie([]));
  m.touche('j');
  await m.attendre();
  m.touche('ArrowDown');
  await m.tic(700);
  assert.ok(m.appels.some(a => a[0] === 'pause'), 'YouTube en pause pour l\'extrait');
  assert.ok(m.appels.some(a => a[0] === 'extrait' && a[1] === '111111'));
  m.touche('ArrowRight');
  assert.equal(m.crees.find(o => o.cls.has('sel')).dataset.i, 3, '→ : premier morceau du niveau suivant');
  m.touche('ArrowLeft');
  m.touche('Enter');
  await m.attendre();
  const n = m.appels.find(a => a[0] === 'nouvelle');
  assert.deepEqual(n[1], { cle: 'linlin|dga', calibrer: false });
  assert.equal(m.el('ry-jeu').hidden, false);
  assert.equal(m.el('ry-j-titre').textContent, 'D GA');
  assert.ok(m.appels.some(a => a[0] === 'dire' && a[1] === 'C\'est parti !'));
  assert.equal(m.ry.joue, true, 'Phospho sait qu\'une partie est en cours');
});

test('les frappes W et D partent au serveur avec leur âge, les verdicts reviennent', async () => {
  const m = monde(partie([{ seq: 1, type: 'frappe', piste: 'W', res: 'parfait', i: 0, t: 10.01, combo: 1 },
                          { seq: 2, type: 'rate', i: 1 }]));
  m.touche('j');
  await m.attendre();
  m.touche('Enter');
  await m.attendre();
  assert.equal(m.touche('w', { timeStamp: 995 }), true);
  m.touche('d');
  m.touche('w', { repeat: true });
  await m.attendre();
  const frappes = m.appels.filter(a => a[0] === 'frappe').map(a => a[1]);
  assert.equal(frappes.length, 2, 'une touche tenue ne compte pas deux fois');
  assert.deepEqual(frappes[0], { id: 'p1', piste: 'W', age: 5 });
  assert.equal(frappes[1].piste, 'D');
  await m.tic(60);
  assert.equal(m.el('ry-n-parfait').textContent, 1);
  assert.equal(m.el('ry-n-rate').textContent, 1);
  assert.equal(m.el('ry-combo').textContent, '3');
  assert.ok(m.ry.rateAt > 0, 'une note ratée : Phospho fait un faux pas');
  assert.ok(m.ry.forme > 0.5);
});

test('fin du morceau : précision, record, rang ; Entrée revient au catalogue', async () => {
  const bilan = { precision: 91.5, garde: true, record: true, ancien: 82.5, meilleur: 91.5, rang: 1, sur: 4, parfaits: 40,
                  biens: 5, rates: 2, faux: 1, combo_max: 30, title: 'D GA', artist: 'LinLin', mode: 'partition', reaction: 'Record !' };
  const m = monde(partie([{ seq: 1, type: 'fin', bilan }]));
  m.touche('j');
  await m.attendre();
  m.touche('Enter');
  await m.attendre();
  assert.equal(m.el('ry-fin').hidden, false);
  assert.equal(m.el('ry-f-prec').children[0], '91,5');
  assert.ok(m.appels.some(a => a[0] === 'dire' && a[1] === 'Record !'));
  assert.equal(m.ry.joue, false);
  m.touche('Enter');
  await m.attendre();
  assert.equal(m.el('ry-menu').hidden, false);
  assert.equal(m.appels.filter(a => a[0] === 'catalogue').length, 2, 'le catalogue est relu (meilleurs scores à jour)');
});

test('Échap en pleine partie : abandon et retour au catalogue ; Échap encore : fermé, les touches repartent', async () => {
  const m = monde(partie([]));
  m.touche('j');
  await m.attendre();
  m.touche('Enter');
  await m.attendre();
  m.touche('Escape');
  await m.attendre();
  assert.ok(m.appels.some(a => a[0] === 'abandon' && a[1].id === 'p1'));
  assert.equal(m.el('ry-menu').hidden, false);
  m.touche('Escape');
  assert.equal(m.ry.open, false);
  assert.equal(m.el('rythme').hidden, true);
  assert.equal(m.touche('w'), false, 'fermé : W repart vers la page');
});

test('le morceau en cours se joue sans le relancer ; C recalibre', async () => {
  const m = monde(partie([]));
  m.touche('j');
  await m.attendre();
  m.touche('c');
  await m.attendre();
  assert.deepEqual(m.appels.find(a => a[0] === 'nouvelle')[1], { en_cours: true, calibrer: true });
});

test('refus du serveur (partie de Valorant) : message, rien ne se lance', async () => {
  const m = monde({ catalogue, nouvelle: { ok: false, message: 'Tu es en partie, Hedi.' } });
  m.touche('j');
  await m.attendre();
  m.touche('Enter');
  await m.attendre();
  assert.equal(m.el('ry-msg').textContent, 'Tu es en partie, Hedi.');
  assert.equal(m.el('ry-menu').hidden, false);
});
