// Skip sur le dashboard (ui/tableau/skip_tableau.js et .css) : la colonne du boîtier coupée en deux.
// Lancer : node --test test_phosphor_skip_tableau.cjs
const assert = require('node:assert/strict');
const test = require('node:test');
const vm = require('node:vm');

const page = require('./ui_assemble.cjs').page();   // la page du dashboard, assemblée depuis ui/
const debut = page.indexOf('/* Skip sur le dashboard, panneau 05'), bloc = page.slice(debut, page.indexOf('</script>', debut));

// Le script sur un faux panneau : on ne prend que ses calculs
const el = () => ({ querySelector: el, querySelectorAll: () => [el(), el(), el(), el(), el()], addEventListener() {}, classList: { toggle() {}, add() {} }, style: {}, setAttribute() {} });
const fen = { addEventListener() {} };
vm.runInNewContext(bloc, { window: fen, document: { getElementById: () => el(), hidden: true }, matchMedia: () => ({ matches: false }), Math, setInterval() {}, fetch: () => Promise.reject(new Error()), performance: { now: () => 0 } });
const { vise, arc, part } = fen.skipTableau.calcul;
const S = { y0: -75, pasY: 7.5, cols: 14, p0: .02, pasP: .13, rangs: 4 };

test('le panneau est dans la page, à côté du boîtier, et le script après la création du panneau', () => {
    const duo = page.indexOf('<div class="case-duo">'), p = page.indexOf('id="skip-panneau"');
    assert.ok(duo > 0 && p > duo && page.indexOf('id="pc-health"') > p && debut > p);
});

test('plus aucun réglage du boîtier, ni dans la page ni dans les scripts', () => {
    for (const mot of ['data-case-option', 'case-zoom', 'case-speed', 'data-view="', '[data-view]']) assert.ok(!page.includes(mot), mot);
});

test('le boîtier garde ses valeurs : vue 3/4, rotation, fermé, intérieur visible', () => {
    assert.ok(page.includes('const casePreview = {x:-14,y:20,zoom:.64,auto:true,interior:true,explode:false,'));
    assert.ok(!page.includes('casePreview.auto=false'));
});

test('il tourne la tête du bon côté, sans sortir de ses images', () => {
    const toi = vise(S, 0, 0);
    assert.equal(toi[0], 6);
    assert.ok(vise(S, 400, 0)[0] > toi[0] && vise(S, -400, 0)[0] < toi[0]);
    assert.ok(vise(S, 0, 500)[1] > toi[1]);
    for (const [x, y] of [[9999, 9999], [-9999, -9999]]) { const [c, r] = vise(S, x, y); assert.ok(c >= 0 && c <= 13 && r >= 0 && r <= 3); }
});

test('son auréole part du haut et tourne comme une montre', () => {
    const a = arc(S, 0, .25, 1).points, premier = a[0], dernier = a[a.length - 1];
    assert.ok(Math.abs(premier[0] - 128.2) < .01 && premier[1] < 124.9);
    assert.ok(dernier[0] > 200 && Math.abs(dernier[1] - 124.9) < .01);
});

test('où en est le morceau : de 0 à 1, et 0 sans durée', () => {
    assert.equal(part(30, 120), .25); assert.equal(part(500, 120), 1); assert.equal(part(30, 0), 0);
});

test('le boîtier : pas de texte « glisser », tourner à la souris et zoomer à la molette', () => {
    assert.ok(!page.includes('Glisser pour tourner'));
    for (const ev of ['pointerdown', 'wheel', 'dblclick']) assert.ok(page.includes(`pc3dwrap.addEventListener('${ev}'`), ev);
});
