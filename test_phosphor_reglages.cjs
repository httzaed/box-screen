// La page de réglages (ui/reglages/, touche U) : les cartes, les touches, ce qui part au serveur.
// Lancer : node --test test_phosphor_reglages.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const test = require('node:test');
const vm = require('node:vm');

const page = require('./ui_assemble.cjs').page();
const lire = f => fs.readFileSync(f, 'utf8');
const debut = page.indexOf('<!-- ── Réglages (touche U)');
const script = page.slice(debut).match(/<script>\r?\n([\s\S]+?)<\/script>/)[1];

test('le bloc est avant le jeu de rythme, et U est annoncée', () => {
  assert.ok(debut > 0 && debut < page.indexOf('<!-- ── Jeu de rythme (touche J)'));
  assert.ok(page.includes('<span class="kc">U</span></dt><dd>Réglages</dd>'));
  assert.ok(/id="help-btn"[^>]*>\?<\/button><button [^>]*id="rg-bouton"[^>]*aria-label="Réglages \(touche U\)"[^>]*><svg /.test(page));
  // une roue dentée, sans texte, juste à côté du ? de l'en-tête
});

test('fins de ligne CRLF et pas de tiret long', () => {
  for (const f of ['ui/reglages/reglages.css', 'ui/reglages/reglages.html', 'ui/reglages/reglages.js']) {
    const t = lire(f);
    assert.ok(!/[^\r]\n/.test(t), f + ' : CRLF');
    assert.ok(!t.includes('—'), f + ' : pas de tiret long');
  }
});

test('pas de filtre ni de mélange qui coûtent cher', () => {
  const css = lire('ui/reglages/reglages.css');
  assert.ok(!/filter\s*:|mix-blend-mode/.test(css));
});

// ── Un petit DOM : juste ce que le script utilise ──
function dom() {
  let focus = null;
  class El {
    constructor(tag) {
      this.tagName = tag.toUpperCase(); this.children = []; this.parent = null; this.attrs = {}; this.dataset = {};
      this.listeners = {}; this.className = ''; this._text = ''; this.hidden = false; this.disabled = false;
      this.value = ''; this.style = {}; this.type = '';
      const self = this;
      this.classList = {
        add: (...c) => { const s = new Set(self.className.split(' ').filter(Boolean)); c.forEach(x => s.add(x)); self.className = [...s].join(' '); },
        remove: (...c) => { self.className = self.className.split(' ').filter(x => x && !c.includes(x)).join(' '); },
        contains: c => self.className.split(' ').includes(c),
        toggle: (c, on) => { const has = self.classList.contains(c); const v = on === undefined ? !has : !!on;
                             if (v && !has) self.classList.add(c); if (!v && has) self.classList.remove(c); return v; },
      };
    }
    get textContent() { return this._text + this.children.map(c => c.textContent).join(''); }
    set textContent(t) { this._text = String(t); this.children = []; }
    set innerHTML(t) { this.children = []; this._text = ''; }
    get innerHTML() { return ''; }
    get childElementCount() { return this.children.length; }
    append(...c) { for (const x of c) { x.parent = this; this.children.push(x); } }
    appendChild(c) { this.append(c); return c; }
    setAttribute(k, v) { this.attrs[k] = String(v); }
    getAttribute(k) { return this.attrs[k]; }
    addEventListener(t, f) { (this.listeners[t] = this.listeners[t] || []).push(f); }
    fire(t, ev) { for (const f of this.listeners[t] || []) f(Object.assign({ stopPropagation() {}, preventDefault() {}, target: this }, ev || {})); }
    click() { if (!this.disabled) this.fire('click'); }
    focus() { focus = this; }
    blur() { if (focus === this) focus = null; }
    select() {}
    scrollIntoView() {}
    getBoundingClientRect() { return { left: 0, width: 100 }; }
    contains(x) { for (let e = x; e; e = e.parent) if (e === this) return true; return false; }
    matches(sel) { return sel.split(',').some(s => correspond(this, s.trim())); }
    closest(sel) { for (let e = this; e; e = e.parent) if (e.matches && e.matches(sel)) return e; return null; }
    querySelectorAll(sel) { const out = []; const tous = e => { for (const c of e.children) { if (c.matches(sel)) out.push(c); tous(c); } }; tous(this); return out; }
    querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  }
  const simple = (e, s) => {
    const m = s.match(/^([a-z0-9]*)((?:[.#][\w-]+)*)$/i);
    if (!m) return false;
    if (m[1] && e.tagName !== m[1].toUpperCase()) return false;
    for (const p of m[2].match(/[.#][\w-]+/g) || []) {
      if (p[0] === '.' && !e.classList.contains(p.slice(1))) return false;
      if (p[0] === '#' && e.attrs.id !== p.slice(1)) return false;
    }
    return true;
  };
  const correspond = (e, sel) => {
    const parts = sel.split(/\s+/);
    if (!simple(e, parts.pop())) return false;
    let a = e.parent;
    while (parts.length && a) { if (a.matches && simple(a, parts[parts.length - 1])) parts.pop(); a = a.parent; }
    return !parts.length;
  };
  const body = new El('body');
  const ids = {};
  const mk = (tag, id, parent) => { const e = new El(tag); e.attrs.id = id; ids[id] = e; (parent || body).append(e); return e; };
  const root = mk('div', 'reglages'); root.hidden = true;
  mk('p', 'rg-etat', root); mk('button', 'rg-close', root); mk('div', 'rg-couleur', root); mk('div', 'rg-grille', root);
  mk('button', 'rg-bouton');
  const document = { body, createElement: t => new El(t), getElementById: id => ids[id] || null,
                     querySelectorAll: s => body.querySelectorAll(s), querySelector: s => body.querySelector(s),
                     get activeElement() { return focus; } };
  return { document, El, root };
}

function etatServeur() {
  const r = (cle, sorte, valeur, plus) => ({ cle, partie: cle.split('.')[0], nom: cle, sorte, aide: 'aide de ' + cle, valeur, ...(plus || {}) });
  return {
    parties: ['dashboard', 'voix', 'reveil', 'cerveau', 'led', 'yeux', 'menage'].map(id => ({ id, nom: id, sous_titre: '', fichier: id + '.json' })),
    reglages: [
      r('dashboard.couleur', 'choix', 'vert', { format: 'palette', choix: [['vert', 'Vert'], ['rouge', 'Rouge'], ['violet', 'Violet'], ['bleu', 'Bleu']] }),
      r('voix.spoken', 'oui_non', true),
      r('voix.voice', 'choix', 'fr_FR-tom-medium', { choix: [['fr_FR-tom-medium', 'Tom'], ['fr_FR-siwis-medium', 'Siwis']], depend: 'voix.spoken' }),
      r('voix.volume', 'nombre', 0.65, { mini: 0, maxi: 1, pas: 0.05, format: 'pourcent', depend: 'voix.spoken' }),
      r('reveil.wake', 'oui_non', true),
      r('reveil.wake_seuil', 'choix', 0, { choix: [[0, 'auto'], [0.4, '0,40'], [0.45, '0,45'], [0.5, '0,50']], depend: 'reveil.wake' }),
      r('cerveau.claude_daily', 'nombre', 300, { mini: 0, maxi: 1000, pas: 25, entier: true, unite: 'appels' }),
      r('led.win_flames', 'oui_non', true),
      r('yeux.camera', 'texte', '4K'),
      r('menage.actif', 'oui_non', true),
      r('menage.heures', 'nombre', 3, { mini: 1, maxi: 12, pas: 1, entier: true, unite: 'h', depend: 'menage.actif' }),
    ],
    infos: { reveil: ['Aujourd\'hui : 3 réveils, 1 faux.'], cerveau: [], voix: [], led: [], yeux: [], menage: ['Pas encore de relevé.'] },
  };
}

function monde(autres) {
  const { document, root } = dom();
  let etat = etatServeur();
  const posts = [], timers = new Map();
  let numero = 0;
  let refus = null;
  const fetch = async (url, opt) => {
    if (opt && opt.method === 'POST') {
      const corps = JSON.parse(opt.body);
      posts.push(corps);
      if (corps.essai) return { ok: true, json: async () => ({ ok: true, phrase: 'Voilà ma voix. Ça te va, Hedi ?' }) };
      if (refus) return { ok: false, json: async () => ({ erreur: refus }) };
      etat = JSON.parse(JSON.stringify(etat));
      etat.reglages.find(r => r.cle === corps.cle).valeur = corps.valeur;
      return { ok: true, json: async () => etat };
    }
    return { ok: true, json: async () => JSON.parse(JSON.stringify(etat)) };
  };
  let ecoute = null;
  const dits = [];
  const window = { phospho: { dire: t => dits.push(t) }, addEventListener: (t, f) => { ecoute = f; }, ...(autres || {}) };
  vm.runInNewContext(script, { window, document, fetch, CustomEvent: class { constructor(type) { this.type = type; } }, JSON, Promise, Math, String, Number, Object, Array, Set,
                               setInterval: () => 1, clearInterval() {},
                               setTimeout: (f, ms) => { timers.set(++numero, { f, ms }); return numero; },
                               clearTimeout: id => timers.delete(id) });
  const attendre = async () => { for (let k = 0; k < 60; k++) await Promise.resolve(); };
  const minuteries = async () => {
    const t = [...timers].filter(([, x]) => x.ms === 350);
    t.forEach(([id, x]) => { timers.delete(id); x.f(); });
    await attendre();
  };
  const touche = (key, target) => { let stop = false, prevenu = false;
    ecoute({ key, repeat: false, target: target || document.body, preventDefault() { prevenu = true; }, stopImmediatePropagation() { stop = true; } });
    return { stop, prevenu }; };
  const ligne = cle => root.querySelectorAll('.rg-ligne').find(l => l.dataset.cle === cle);
  return { rg: window.reglages, root, document, posts, attendre, minuteries, touche, ligne, dits,
           refuser: m => { refus = m; } };
}

test('la couleur du dashboard : une pastille par palette, la page change tout de suite', async () => {
  const evenements = [];
  const w = monde({ dispatchEvent: ev => evenements.push(ev) });
  w.touche('u');
  await w.attendre();
  const l = w.ligne('dashboard.couleur'), pastilles = l.querySelectorAll('.rg-pal');
  assert.equal(l.parent, w.document.getElementById('rg-couleur'));
  assert.deepEqual(pastilles.map(b => b.className), ['rg-pal pal-vert', 'rg-pal pal-rouge', 'rg-pal pal-violet', 'rg-pal pal-bleu']);
  pastilles[2].click();
  assert.equal(w.document.body.dataset.couleur, 'violet');
  await w.attendre();
  assert.deepEqual(w.posts, [{ cle: 'dashboard.couleur', valeur: 'violet' }]);
  assert.deepEqual(evenements.map(ev => ev.type), ['boxscreen:couleur']);
  assert.equal(l.querySelectorAll('.rg-pal')[2].getAttribute('aria-pressed'), 'true');
  w.touche('ArrowUp');                                   // au clavier : ↑ depuis le premier réglage, puis ← →
  w.touche('ArrowRight');
  assert.equal(w.document.body.dataset.couleur, 'bleu');
});

test('U ouvre la page : six cartes en trois colonnes', async () => {
  const w = monde();
  assert.equal(w.touche('u').stop, true);
  await w.attendre();
  assert.equal(w.rg.open, true);
  assert.equal(w.root.hidden, false);
  assert.ok(w.document.body.classList.contains('rg-ici'));
  const cols = w.root.querySelectorAll('.rg-col');
  assert.equal(cols.length, 3);
  assert.deepEqual(cols.map(c => c.children.map(x => x.dataset.partie)), [['voix', 'led'], ['reveil', 'yeux'], ['cerveau', 'menage']]);
  assert.equal(w.root.querySelectorAll('.rg-ligne').length, 11);                                      // les 10 des cartes, et la couleur dans l'en-tête
  assert.equal(w.ligne('voix.volume').querySelector('.rg-val').textContent, '65 %');
  assert.equal(w.ligne('cerveau.claude_daily').querySelector('.rg-val').textContent, '300 appels');
  assert.equal(w.ligne('reveil.wake_seuil').querySelector('.rg-val').textContent, 'auto');   // 4 choix : en pas à pas
  assert.equal(w.ligne('voix.voice').querySelectorAll('.rg-seg button').length, 2);        // 2 choix : boutons
  assert.ok(w.root.textContent.includes("Aujourd'hui : 3 réveils, 1 faux."));
});

test('U ouvre par-dessus les autres écrans, sauf pendant une partie du jeu de rythme', async () => {
  const z = monde({ zapping: { open: true }, chambre: { open: true }, rythme: { open: true, joue: false } });
  assert.equal(z.touche('u').stop, true);
  await z.attendre();
  assert.equal(z.rg.open, true);
  assert.equal(z.touche('Escape').stop, true);                              // Échap ferme les réglages, pas l'écran dessous
  assert.equal(z.rg.open, false);
  const w = monde({ rythme: { open: true, joue: true } });
  assert.equal(w.touche('u').stop, false);
  await w.attendre();
  assert.equal(w.rg.open, false);
});

test('flèches : choisir puis changer un nombre, envoyé quand on arrête d\'appuyer', async () => {
  const w = monde();
  w.touche('u'); await w.attendre();
  w.touche('ArrowDown'); w.touche('ArrowDown');                        // voix.volume
  assert.ok(w.ligne('voix.volume').classList.contains('sel'));
  w.touche('ArrowRight'); w.touche('ArrowRight');
  assert.equal(w.ligne('voix.volume').querySelector('.rg-val').textContent, '75 %');       // montré tout de suite
  assert.deepEqual(w.posts, []);
  await w.minuteries();
  assert.deepEqual(w.posts, [{ cle: 'voix.volume', valeur: 0.75 }]);
  assert.equal(w.rg.etat.reglages.find(r => r.cle === 'voix.volume').valeur, 0.75);
});

test('Entrée bascule un oui ou non, et un réglage qui en dépend s\'éteint', async () => {
  const w = monde();
  w.touche('u'); await w.attendre();
  for (let k = 0; k < 8; k++) w.touche('ArrowDown');                   // menage.actif (colonne par colonne)
  assert.ok(w.ligne('menage.actif').classList.contains('sel'));
  w.touche('Enter'); await w.attendre();
  assert.deepEqual(w.posts, [{ cle: 'menage.actif', valeur: false }]);
  assert.ok(w.ligne('menage.heures').classList.contains('eteint'));
  assert.equal(w.ligne('menage.actif').querySelector('.rg-oui').textContent, 'NON');
});

test('un choix à pas avance d\'un cran, sans dépasser les bords', async () => {
  const w = monde();
  w.touche('u'); await w.attendre();
  for (let k = 0; k < 5; k++) w.touche('ArrowDown');                   // reveil.wake_seuil (voix, LED, puis réveil)
  w.touche('ArrowLeft'); await w.attendre();
  assert.deepEqual(w.posts, []);                                        // déjà au début
  w.touche('ArrowRight'); await w.attendre();
  assert.deepEqual(w.posts, [{ cle: 'reveil.wake_seuil', valeur: 0.4 }]);
});

test('un refus du serveur s\'affiche sur la ligne et la valeur revient', async () => {
  const w = monde();
  w.touche('u'); await w.attendre();
  w.refuser('Entre 1 et 12.');
  w.ligne('menage.heures').querySelectorAll('button')[1].click();
  await w.minuteries();
  const l = w.ligne('menage.heures');
  assert.ok(l.classList.contains('err'));
  assert.equal(l.querySelector('.rg-nom small').textContent, 'Entre 1 et 12.');
  assert.equal(l.querySelector('.rg-val').textContent, '3 h');
  assert.ok(w.document.getElementById('rg-etat').classList.contains('err'));
});

test('le champ de texte garde ses touches ; Échap ferme et envoie un nombre en attente', async () => {
  const w = monde();
  w.touche('u'); await w.attendre();
  const champ = w.ligne('yeux.camera').querySelector('input');
  assert.equal(champ.value, '4K');
  assert.equal(w.touche('u', champ).stop, false);                       // on tape un u dans le champ
  assert.equal(w.rg.open, true);
  w.touche('ArrowDown'); w.touche('ArrowDown'); w.touche('ArrowRight'); // volume, pas encore envoyé
  assert.equal(w.touche('Escape').stop, true);
  await w.attendre();
  assert.equal(w.rg.open, false);
  assert.ok(!w.document.body.classList.contains('rg-ici'));
  assert.deepEqual(w.posts, [{ cle: 'voix.volume', valeur: 0.7 }]);
});

test('écouter sa voix : Phospho passe devant et dit sa phrase', async () => {
  const w = monde();
  w.touche('u'); await w.attendre();
  w.root.querySelector('.rg-essai').click();
  await w.attendre();
  assert.deepEqual(w.posts, [{ essai: 'voix' }]);
  assert.ok(w.document.body.classList.contains('rg-voix'));
  assert.deepEqual(w.dits, ['Voilà ma voix. Ça te va, Hedi ?']);
});

test('la roue dentée de l\'en-tête ouvre la page', async () => {
  const w = monde();
  w.document.getElementById('rg-bouton').click();
  await w.attendre();
  assert.equal(w.rg.open, true);
});
