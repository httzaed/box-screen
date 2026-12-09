// Classement du dimanche (ui/classement/) et ce qui arrive dans la chambre : disques d'or, buzzer du blind test.
// Lancer : node --test test_phosphor_classement.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const test = require('node:test');
const vm = require('node:vm');

const page = require('./ui_assemble.cjs').page();
const lire = f => fs.readFileSync(f, 'utf8');
const debut = page.indexOf('<!-- ── Le classement du dimanche soir');
const script = page.slice(debut).match(/<script>\r?\n([\s\S]+?)<\/script>/)[1];

test('le bloc est après le blind test et avant la Deathmap', () => {
  assert.ok(page.indexOf('<!-- ── Blind test (touche Q') < debut && debut < page.indexOf('<!-- ── Deathmap (touche D)'));
});

test('fins de ligne CRLF et pas de tiret long', () => {
  for (const f of ['ui/classement/classement.css', 'ui/classement/classement.html', 'ui/classement/classement.js']) {
    const t = lire(f);
    assert.ok(!/[^\r]\n/.test(t), f + ' : CRLF');
    assert.ok(!t.includes('—'), f + ' : pas de tiret long');
  }
});

function monde(emission) {
  const els = {};
  const el = id => {
    if (els[id]) return els[id];
    const o = { id, hidden: true, textContent: '', innerHTML: '', children: [], cls: new Set(), listeners: {}, src: '',
                prepend(c) { this.children.unshift(c); }, addEventListener(t, f) { this.listeners[t] = f; }, removeAttribute() {},
                get offsetWidth() { return 1; } };
    o.classList = { add: c => o.cls.add(c), remove: c => o.cls.delete(c), toggle: (c, on) => (on ? o.cls.add(c) : o.cls.delete(c)) };
    return (els[id] = o);
  };
  const body = { cls: new Set(), classList: { add: c => body.cls.add(c), remove: c => body.cls.delete(c) } };
  const document = { getElementById: el, body,
                     createElement: () => ({ className: '', textContent: '', classList: { remove() {}, add() {} }, append() {} }) };
  const appels = [], joues = [];
  const fetch = async (url, opts = {}) => {
    const corps = opts.body ? JSON.parse(opts.body) : null;
    appels.push([url.replace('/api/classement/', ''), corps]);
    if (url === '/api/classement/emission') return { json: async () => emission };
    if (url.endsWith('/dire')) return { json: async () => ({ ok: true, voix: true }) };
    return { json: async () => ({ ok: true }) };
  };
  const extraits = {
    charger: async () => ({}), pauseMusique: async () => { appels.push(['pause']); return true; },
    reprendreMusique: async () => { appels.push(['reprise']); return true; },
    jouer: async n => { joues.push(n); return { arreter() {}, fin: Promise.resolve('fin') }; },
  };
  let ecoute = null;
  const window = { extraits, phospho: { dire: t => appels.push(['bulle', t]), react: (f) => appels.push(['react', f]) },
                   addEventListener: (t, f) => { ecoute = f; } };
  vm.runInNewContext(script, { window, document, fetch, JSON, Promise, Math, String, Error,
                               setTimeout: f => { Promise.resolve().then(f); return 0; } });
  const attendre = async () => { for (let k = 0; k < 200; k++) await Promise.resolve(); };
  const touche = key => { let stop = false; ecoute({ key, preventDefault() {}, stopImmediatePropagation() { stop = true; } }); return stop; };
  return { cl: window.classement, el, appels, joues, attendre, touche, body };
}

const place = (rang, extra) => ({ rang, artist: 'Artiste ' + rang, title: 'Titre ' + rang, plays: 12 - rang, minutes: 30, vid: null,
                                 mouvement: { type: 'monte', de: 2 }, semaines_n1: 0, n: '10000' + rang, phrase: 'Numéro ' + rang + '.', ...extra });
const EMISSION = { ok: true, semaine: 'Semaine du 7 au 13 décembre 2026', lundi: '2026-12-07', intro: 'Bonsoir, Hedi.',
                   places: [place(3), place(2, { n: null, mouvement: { type: 'nouvelle' } }), place(1, { semaines_n1: 2 })],
                   fin: 'À dimanche prochain ?' };

test('une émission complète : du 3 au 1, extraits, LED, phrases dans l\'ordre, puis vue', async () => {
  const m = monde(EMISSION);
  await m.cl.show();
  await m.attendre();
  const dits = m.appels.filter(a => a[0] === 'dire').map(a => a[1].i);
  assert.deepEqual(dits, [0, 1, 2, 3, 4], 'intro, trois places, fin');
  assert.deepEqual(m.joues, ['100003', '100001'], 'la place sans extrait passe sans musique');
  assert.deepEqual(m.appels.filter(a => a[0] === 'led').map(a => a[1].kind), ['place', 'place', 'or']);
  assert.ok(m.appels.some(a => a[0] === 'vu'), 'arrivée au numéro 1 : la semaine est vue');
  assert.ok(m.appels.findIndex(a => a[0] === 'pause') < m.appels.findIndex(a => a[0] === 'reprise'));
  assert.equal(m.el('cl-rank').innerHTML, '<small>N°</small>1');
  assert.equal(m.el('cl-mv').textContent, 'N°1 · 2 semaines');
  assert.equal(m.el('cl-list').children.length, 3);
  assert.equal(m.cl.fini, true);
  assert.equal(m.el('cl-semaine').textContent, EMISSION.semaine);
});

test('Échap en cours : fermé, pas vue, YouTube repart', async () => {
  const m = monde(EMISSION);
  const p = m.cl.show();
  await Promise.resolve(); await Promise.resolve();
  assert.equal(m.touche('Escape'), true);
  await p; await m.attendre();
  assert.equal(m.cl.open, false);
  assert.equal(m.el('classement').hidden, true);
  assert.ok(!m.appels.some(a => a[0] === 'vu'));
  assert.ok(m.appels.some(a => a[0] === 'reprise'));
  assert.equal(m.touche('w'), false, 'fermé : les touches repartent vers la page');
});

test('pas assez de musique : Phospho le dit', async () => {
  const m = monde({ ok: false, message: 'Pas assez de musique cette semaine.' });
  await m.cl.show();
  assert.equal(m.el('cl-wait').textContent, 'Pas assez de musique cette semaine.');
  assert.deepEqual(m.joues, []);
});

test('la chambre : buzzer sur l\'étagère, disques d\'or au-dessus du lit, lignes de l\'inventaire', () => {
  const html = lire('ui/chambre/chambre.html'), js = lire('ui/chambre/objets.js');
  const buzz = html.match(/id="ch-buzzer" data-k="buzzer"[^>]*style="left:(\d+)px;top:(\d+)px;width:(\d+)px;height:(\d+)px/);
  assert.ok(buzz, 'le buzzer est un objet de la chambre');
  const [left, top, w, h] = buzz.slice(1).map(Number);
  assert.ok(left >= 550 && left + w <= 584, 'sur l\'étagère, à droite du trophée');
  assert.equal(top + h, 300, 'posé sur l\'étagère');
  assert.match(html, /id="ch-or" data-k="or"/);
  assert.ok(html.indexOf('id="ch-or"') > html.indexOf('ch-side ch-wl') && html.indexOf('id="ch-or"') < html.indexOf('ch-side ch-wr'),
            'mur de gauche, au-dessus du lit');
  for (const k of ['buzzer', 'or']) assert.match(html, new RegExp(`class="ch-row ch-ghost" data-k="${k}"><b>[^<]+</b><span id="ch-row-${k}"`));
  assert.match(js, /if \(k === 'buzzer'\) return carnet \? carnet\.parties\.slice\(\)\.reverse\(\) : \[\];/);
  assert.match(js, /VIE\.includes\(k\) \|\| k === 'buzzer'/, 'clic sur le buzzer : le carnet s\'ouvre');
  const ids = [...html.matchAll(/ id="([^"]+)"/g)].map(m => m[1]);
  assert.equal(new Set(ids).size, ids.length, 'pas deux fois le même id');
});
