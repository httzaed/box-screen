// Zapping (ui/zapping/) : la liste des clips, la lecture à la suite, les touches.
// Lancer : node --test test_phosphor_zapping.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const test = require('node:test');
const vm = require('node:vm');

const page = require('./ui_assemble.cjs').page();
const lire = f => fs.readFileSync(f, 'utf8');
const debut = page.indexOf('<!-- ── Zapping (touche Z)');
const script = page.slice(debut).match(/<script>\r?\n([\s\S]+?)<\/script>/)[1];

test('le bloc est avant la Deathmap', () => {
  assert.ok(debut > 0 && debut < page.indexOf('<!-- ── Deathmap (touche D)'));
});

test('fins de ligne CRLF et pas de tiret long', () => {
  for (const f of ['ui/zapping/zapping.css', 'ui/zapping/zapping.html', 'ui/zapping/zapping.js']) {
    const t = lire(f);
    assert.ok(!/[^\r]\n/.test(t), f + ' : CRLF');
    assert.ok(!t.includes('—'), f + ' : pas de tiret long');
  }
});

function monde(reponse, autres) {
  const els = {};
  const elem = () => {
    const o = { hidden: true, textContent: '', innerHTML: '', className: '', children: [], listeners: {}, src: '',
                append(...c) { this.children.push(...c); }, addEventListener(t, f) { this.listeners[t] = f; },
                removeAttribute(a) { if (a === 'src') this.src = ''; }, querySelector: () => null };
    o.classList = { add() {}, remove() {}, toggle() {} };
    return o;
  };
  const el = id => {
    if (els[id]) return els[id];
    const o = elem();
    if (id === 'zp-video') Object.assign(o, { paused: true, duration: 60, currentTime: 0,
      play() { this.paused = false; return Promise.resolve(); }, pause() { this.paused = true; }, load() {} });
    if (id === 'zp-list') Object.defineProperty(o, 'innerHTML', { set() { o.children = []; }, get() { return ''; } });
    return (els[id] = o);
  };
  const body = { cls: new Set(), classList: { add: c => body.cls.add(c), remove: c => body.cls.delete(c) } };
  const document = { getElementById: el, body, createElement: elem, querySelector: () => null };
  const appels = [];
  const fetch = async url => { appels.push(url); return { json: async () => reponse }; };
  const extraits = { pauseMusique: async () => appels.push('pause'), reprendreMusique: async () => appels.push('reprise') };
  let ecoute = null;
  const window = { extraits, phospho: { dire: t => appels.push('bulle:' + t), react: f => appels.push('react:' + f) },
                   addEventListener: (t, f) => { ecoute = f; }, ...(autres || {}) };
  const navigator = {};
  vm.runInNewContext(script, { window, document, fetch, navigator, JSON, Promise, Math, String, Date, isFinite,
                               setInterval: () => 1, clearInterval() {} });
  const attendre = async () => { for (let k = 0; k < 50; k++) await Promise.resolve(); };
  const touche = (key, extra) => { let stop = false;
    ecoute({ key, repeat: false, target: {}, preventDefault() {}, stopImmediatePropagation() { stop = true; }, ...(extra || {}) });
    return stop; };
  return { zp: window.zapping, el, appels, attendre, touche, body };
}

const maintenant = Date.now() / 1000;
const CLIPS = { ok: true, existe: true, dossier: 'C:\\Users\\tour\\Videos\\NVIDIA', clips: [
  { n: 7, fin: maintenant - 60, titre: 'Ace', kills: 5, clutch: null, map: 'Abyss', agent: 'Hush', manche: 9, etat: 'pret' },
  { n: 3, fin: maintenant - 3600, titre: '2 kills', kills: 2, clutch: null, map: 'Lotus', agent: 'Hush', manche: 4, etat: 'pret' },
] };

test('Z ouvre, le plus récent joue, YouTube en pause, la fin enchaîne, Échap ferme et rend la musique', async () => {
  const m = monde(CLIPS);
  assert.equal(m.touche('z'), true);
  await m.attendre();
  assert.equal(m.zp.open, true);
  assert.ok(m.appels.includes('/api/zapping?force=1'));
  assert.equal(m.el('zp-video').src, '/zapping/7.mp4');
  assert.equal(m.el('zp-t').textContent, 'Ace');
  assert.ok(m.appels.includes('pause'));
  assert.ok(m.appels.includes('react:etoiles'));
  m.el('zp-video').listeners.ended();
  assert.equal(m.el('zp-video').src, '/zapping/3.mp4');
  m.touche('ArrowUp');
  assert.equal(m.el('zp-video').src, '/zapping/7.mp4');
  m.touche('Escape');
  assert.equal(m.zp.open, false);
  assert.ok(m.appels.indexOf('reprise') > m.appels.indexOf('pause'));
  assert.ok(!m.body.cls.has('zp-ici'));
});

test('sans clip : un message et une phrase de Phospho', async () => {
  const m = monde({ ok: true, existe: true, dossier: 'x', clips: [] });
  m.touche('z');
  await m.attendre();
  assert.match(m.el('zp-wait').textContent, /Alt\+F10/);
  assert.ok(m.appels.some(a => a.startsWith('bulle:')));
});

test('Z ne fait rien si un autre grand écran est ouvert, ni avec Ctrl', async () => {
  const m = monde(CLIPS, { deathmap: { open: true } });
  assert.equal(m.touche('z'), false);
  const m2 = monde(CLIPS);
  assert.equal(m2.touche('z', { ctrlKey: true }), false);
  assert.equal(m2.zp.open, false);
});
