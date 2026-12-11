// Les étapes de ton écoute sur le dashboard (ui/etapes/, etapes.py) : la carte, la file, Phospho.
// Lancer : node --test test_phosphor_etapes.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const test = require('node:test');
const vm = require('node:vm');

const page = require('./ui_assemble.cjs').page();
const lire = f => fs.readFileSync(f, 'utf8');
const debut = page.indexOf('<!-- ── Les étapes de ton écoute');
const script = page.slice(debut).match(/<script>\r?\n([\s\S]+?)<\/script>/)[1];

test('le bloc est après les inventions, et le SSE relaie « etape »', () => {
  assert.ok(debut > page.indexOf('<!-- ── Le chantier de Phospho'));
  assert.ok(/\[[^\]]*'etape'\]\.forEach\(type =>/.test(lire('ui/tableau/sse.js')));
});

test('fins de ligne CRLF, pas de tiret long, rien de coûteux', () => {
  for (const f of ['ui/etapes/etapes.css', 'ui/etapes/etapes.html', 'ui/etapes/etapes.js']) {
    const t = lire(f);
    assert.ok(!/[^\r]\n/.test(t), f + ' : CRLF');
    assert.ok(!t.includes('—'), f + ' : pas de tiret long');
  }
  assert.ok(!/filter\s*:|mix-blend-mode/.test(lire('ui/etapes/etapes.css')));
});

function monde() {
  class El {
    constructor(tag) { this.tag = tag; this.children = []; this.className = ''; this.textContent = ''; this.attrs = {};
                       this.listeners = {}; this.removed = false; this.parent = null; const s = this;
                       this.style = { props: {}, setProperty(k, v) { this.props[k] = v; } };
                       this.classList = { add: c => { s.className += ' ' + c; }, contains: c => s.className.split(' ').includes(c) }; }
    append(...c) { for (const x of c) { x.parent = this; this.children.push(x); } }
    setAttribute(k, v) { this.attrs[k] = v; }
    addEventListener(t, f) { this.listeners[t] = f; }
    remove() { this.removed = true; if (this.parent) this.parent.children = this.parent.children.filter(x => x !== this); }
    trouver(cls) { if (this.className.split(' ').includes(cls)) return this;
                   for (const c of this.children) { const r = c.trouver(cls); if (r) return r; } return null; }
  }
  const root = new El('div');
  const document = { getElementById: id => (id === 'etapes' ? root : null), createElement: t => new El(t) };
  const timers = [];
  const dits = [];
  let ecoute = null;
  const window = { phospho: { react: (f, p) => dits.push('react:' + f + ':' + p), dire: t => dits.push('dit:' + t) },
                   addEventListener: (t, f) => { if (t === 'boxscreen:etape') ecoute = f; } };
  vm.runInNewContext(script, { window, document, setTimeout: (f, ms) => { timers.push({ f, ms }); return timers.length; },
                               clearTimeout: id => { if (timers[id - 1]) timers[id - 1].f = () => {}; } });
  const passer = ms => { for (const t of timers.splice(0)) { if (t.ms === ms) t.f(); else timers.push(t); } };
  return { et: window.etapes, root, dits, passer, sse: d => ecoute({ detail: d }) };
}

const ETAPE = { cle: 'morceau|x|100', sorte: 'morceau', n: 100, texte: '100e écoute de « Witchy »',
                sous_titre: 'Kaytranada · première écoute le 3 novembre', phrase: 'Tu le connais par cœur, Hedi ?' };

test('une étape arrive : la carte, puis Phospho fait la fête et dit sa phrase', () => {
  const w = monde();
  w.sse(ETAPE);
  assert.equal(w.et.ouverte, true);
  const carte = w.root.children[0];
  assert.equal(carte.trouver('et-label').textContent, 'Étape');
  assert.equal(carte.trouver('et-texte').textContent, ETAPE.texte);
  assert.equal(carte.trouver('et-sous').textContent, ETAPE.sous_titre);
  assert.deepEqual(w.dits, ['react:etoiles:fete']);
  w.passer(600);
  assert.deepEqual(w.dits, ['react:etoiles:fete', 'dit:Tu le connais par cœur, Hedi ?']);
});

test('la même étape deux fois (le SSE qui se reconnecte) ne revient pas ; un essai si', () => {
  const w = monde();
  assert.equal(w.et.montrer(ETAPE), true);
  assert.equal(w.et.montrer(ETAPE), false);
  assert.equal(w.et.montrer({ ...ETAPE, cle: 'essai', essai: true }), true);
  assert.equal(w.et.montrer({ ...ETAPE, cle: 'essai', essai: true }), true);
  assert.equal(w.et.montrer({ cle: 'vide' }), false);
});

test('plusieurs à la fois : l\'une après l\'autre, 9 s chacune, un clic ferme', () => {
  const w = monde();
  w.et.montrer(ETAPE);
  w.et.montrer({ ...ETAPE, cle: 'jours|x|30', sorte: 'jours', texte: '30 jours de musique d\'affilée', sous_titre: '' });
  assert.equal(w.root.children.length, 1);
  assert.equal(w.et.file.length, 1);
  w.root.children[0].listeners.click();                  // un clic : elle sort
  assert.ok(w.root.children[0].classList.contains('out'));
  w.passer(450);
  assert.equal(w.root.children.length, 1);
  assert.equal(w.root.children[0].trouver('et-texte').textContent, '30 jours de musique d\'affilée');
  assert.equal(w.root.children[0].trouver('et-sous'), null);
  w.passer(9000); w.passer(450);
  assert.equal(w.root.children.length, 0);
  assert.equal(w.et.ouverte, false);
});

test('une page restée ouverte se recharge si le launcher revient avec une autre page', () => {
  const sse = lire('ui/tableau/sse.js');
  const sources = [];
  class EventSource { constructor() { this.l = {}; sources.push(this); } addEventListener(t, f) { this.l[t] = f; } close() {} }
  let recharges = 0;
  const window = { dispatchEvent() {} };
  const ctx = { EventSource, window, location: { reload: () => { recharges++; } }, log() {}, console,
                CustomEvent: class { constructor(t, o) { this.type = t; this.detail = o && o.detail; } },
                setTimeout() {}, JSON, document: { getElementById: () => null } };
  vm.runInNewContext(sse + '\nconnectSSE();', ctx);
  const connecte = page => sources[sources.length - 1].l.connected({ data: JSON.stringify({ status: 'ok', page }) });
  connecte('aaa');                                  // la page vient d'être chargée : c'est sa version
  connecte('aaa');                                  // le SSE se reconnecte, même page : rien
  assert.equal(recharges, 0);
  connecte('bbb');                                  // le launcher a redémarré avec une page changée
  assert.equal(recharges, 1);
  vm.runInNewContext("window.__versionPage = undefined;", ctx);
  connecte(undefined);                              // un vieux serveur sans version : rien
  assert.equal(recharges, 1);
});
