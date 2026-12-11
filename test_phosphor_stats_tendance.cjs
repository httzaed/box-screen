// Tendance du tir dans l'écran Stats (cases K/D, ACS, headshots) : petite courbe et ligne d'écart.
const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const page = require('./ui_assemble.cjs').page();

const debut = page.indexOf('  const TREND_FMT');
const fin = page.indexOf('  // ── Courbe du rang');
const code = page.slice(debut, fin);

function noeud(tag) {
  return {
    tag, attrs: {}, children: [], className: '', textContent: '', title: '', style: { setProperty() {} }, dataset: {},
    classList: { set: new Set(), add(c) { this.set.add(c); }, contains(c) { return this.set.has(c); } },
    setAttribute(k, v) { this.attrs[k] = String(v); }, append(...c) { this.children.push(...c); },
  };
}

function bac() {
  const box = {
    document: { createElementNS: (ns, tag) => noeud(tag) },
    fr: x => String(x).replace('.', ','), sgn: n => (n > 0 ? '+' : '') + n,
    T: (tag, cls, text) => { const n = noeud(tag); n.className = (cls ? cls + ' ' : '') + 't'; n.textContent = text; return n; },
  };
  vm.createContext(box);
  vm.runInContext(code + '\nthis.trendSpark = trendSpark; this.trendTile = trendTile; this.trendVerdict = trendVerdict; this.trendNums = trendNums;', box);
  return box;
}

const serie = Array.from({ length: 60 }, (_, i) => 0.8 + i / 200);
const tr = { n: 20, before_n: 40, win: 10 };

test('la courbe : 40 matchs en gris, les 20 derniers en clair, la moyenne d’avant en pointillé', () => {
  const { trendSpark } = bac();
  const svg = trendSpark({ serie, before: 0.85 }, 20);
  const [ref, old, neu] = svg.children;
  assert.equal(ref.tag, 'line'); assert.equal(ref.attrs.class, 'ref');
  assert.equal(old.attrs.class, 'old'); assert.equal(old.attrs.points.split(' ').length, 41);
  assert.equal(neu.attrs.class, 'new'); assert.equal(neu.attrs.points.split(' ').length, 20);
  const ys = neu.attrs.points.split(' ').map(p => +p.split(',')[1]);
  assert.ok(ys[0] > ys[ys.length - 1], 'une courbe qui monte va vers le haut');
  assert.ok(ys.every(y => y >= 0 && y <= 20));
});

test('écart net : flèche et couleur ; sinon « stable »', () => {
  const { trendTile } = bac();
  const c = noeud('div');
  trendTile(c, { serie, recent: 0.95, before: 0.83, diff: 0.12, net: true }, 'kd', tr, '');
  const em = c.children[1];
  assert.equal(em.textContent, '▲ +0,12 · 20 m.'); assert.ok(em.className.startsWith('up'));
  assert.match(c.title, /plus grand que la marge d’erreur/);
  const c2 = noeud('div');
  trendTile(c2, { serie, recent: 18, before: 22, diff: -4, net: true }, 'hs', tr, '');
  assert.equal(c2.children[1].textContent, '▼ -4 · 20 m.'); assert.ok(c2.children[1].className.startsWith('down'));
  assert.match(c2.title, /Écart -4 points/);
  const c3 = noeud('div');
  trendTile(c3, { serie, recent: 206, before: 198, diff: 8, net: false }, 'acs', tr, 'score de combat');
  assert.equal(c3.children[1].textContent, 'stable · 20 m.');
  assert.match(c3.title, /dans la marge d’erreur/);
});

test('moins de 40 matchs : la courbe seule, la phrase de la case reste', () => {
  const { trendTile } = bac();
  const c = noeud('div');
  trendTile(c, { serie: serie.slice(0, 16), recent: null, before: null, diff: null, net: false }, 'acs', { n: 20, before_n: 0, win: 10 }, 'score de combat');
  assert.equal(c.children[0].tag, 'svg');
  assert.equal(c.children[0].children.length, 1, 'pas de pointillé ni de partie grise');
  assert.equal(c.children[1].textContent, 'score de combat');
  assert.match(c.title, /La comparaison arrive à 40 matchs/);
});

test('la case s’ouvre au clic ou au clavier', () => {
  const { trendTile } = bac();
  const c = noeud('div');
  trendTile(c, { serie, recent: 0.95, before: 0.83, diff: 0.12, net: true }, 'kd', tr, '');
  assert.equal(c.dataset.tr, 'kd'); assert.equal(c.tabIndex, 0);
  assert.equal(c.attrs.role, 'button'); assert.equal(c.attrs['aria-haspopup'], 'dialog');
  assert.match(c.title, /Clic : le détail/);
});

test('fenêtre : la phrase dit hausse, baisse ou hasard, avec la marge', () => {
  const { trendVerdict } = bac();
  let v = trendVerdict('kd', { recent: 0.95, before: 0.83, diff: 0.12, net: true, marge: 0.08 }, tr);
  assert.equal(v.cls, 'up'); assert.equal(v.text, '▲ En hausse : +0,12 sur tes 20 derniers matchs. Plus que le hasard (marge d’erreur ±0,08).');
  v = trendVerdict('hs', { recent: 18, before: 22, diff: -4, net: true, marge: 3 }, tr);
  assert.equal(v.cls, 'down'); assert.match(v.text, /^▼ En baisse : -4 points .*±3 points/);
  v = trendVerdict('acs', { recent: 206, before: 198, diff: 8, net: false, marge: 19 }, tr);
  assert.equal(v.cls, 'flat'); assert.match(v.text, /^Stable : \+8 .*hasard \(marge d’erreur ±19\)/);
  v = trendVerdict('acs', { recent: null }, tr);
  assert.match(v.text, /il en faut 40/);
});

test('fenêtre : les chiffres, avec le meilleur et le pire match', () => {
  const { trendNums } = bac();
  const matchs = Array.from({ length: 60 }, (_, i) => ({ at: '2026-12-0' + (1 + i % 9) + 'T20:00:00Z', agent: 'Hush', map: i === 59 ? 'Ascent' : 'Bind',
    res: 'V', k: 10 + (i === 59 ? 10 : 0), d: 10, kd: i === 59 ? 2 : (i < 40 ? 0.8 : 1), acs: 200, hs: 20 }));
  const t = { serie, recent: 1.05, before: 0.8, diff: 0.25, net: true, marge: 0.1 };
  const n = trendNums('kd', { kd: 0.83, games: 255 }, t, { ...tr, matchs });
  const lab = [...n].map(x => x[0]);
  assert.deepEqual(lab, ['Ce filtre', '20 derniers', 'Les 40 d’avant', 'Écart', 'Meilleur match', 'Pire match', 'K/D de 1 ou plus']);
  assert.equal(n[4][1], '2,00'); assert.match(n[4][2], /^20\/10 · Hush · Ascent · /);
  assert.equal(n[5][1], '0,80'); assert.equal(n[5][3], true);
  assert.deepEqual([n[6][1], n[6][2]], ['20 sur 20', 'avant : 0 sur 40']);
  const peu = trendNums('acs', { acs: 196.4, games: 25 }, { serie, recent: null }, { ...tr, before_n: 0, matchs: matchs.slice(0, 25) });
  assert.deepEqual([...peu].map(x => x[0]), ['Ce filtre', 'Meilleur match', 'Pire match']);
  assert.equal(peu[0][1], '196');
});
