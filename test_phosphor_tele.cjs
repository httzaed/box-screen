// Figurine et télé de la chambre de Phospho (ui/chambre/figurine.js et tele.js, page assemblée par ui_assemble).
// Figurine : l'agent du mois en hologramme ASCII (clé « figurine » de GET /api/phospho/chambre).
// Télé : Hedi en direct en caractères (GET /api/vue/tele), sinon de la neige.
// Lancer : node --test test_phosphor_tele.cjs
const assert = require('node:assert/strict');
const test = require('node:test');
const vm = require('node:vm');

const page = require('./ui_assemble.cjs').page();   // la page du dashboard, assemblée depuis ui/

const debutFig = page.indexOf('  // ── Figurine (11 décembre)');
const debutTele = page.indexOf('  // ── La télé de Phospho (11 décembre)');
const ouverture = page.indexOf('  // ── Inventaire, ouverture, touches ──');

test('les deux morceaux sont dans la fermeture de la chambre, après le bazar et avant l\'ouverture', () => {
    assert.ok(debutFig > 0 && debutTele > debutFig, 'repères de figurine.js et tele.js introuvables');
    assert.ok(page.indexOf('  function renderBazar(data) {') < debutFig, 'après bazar.js');
    assert.ok(debutTele < ouverture, 'avant ouverture.js');
});

test('la chambre les fait vivre : rendu des données et timer de 250 ms', () => {
    const render = page.slice(page.indexOf('  function render(data) {'), page.indexOf('  function pick(k, keep) {'));
    assert.ok(render.includes('renderFigurine(data);'));
    const debutStart = page.indexOf('  function start() {', ouverture);
    const start = page.slice(debutStart, page.indexOf('  function show() {', debutStart));
    assert.equal((start.match(/drawTele\(\);/g) || []).length, 2, 'à l\'ouverture et à chaque tour du timer');
});

test('l\'inventaire a une ligne pour chacun', () => {
    assert.ok(page.includes('data-k="figurine"><b>Figurine</b><span id="ch-row-figurine">'));
    assert.ok(page.includes('data-k="tele"><b>Télé</b><span id="ch-row-tele">'));
});

function charge(debut, fin, noms) {
    const ctx = {};
    vm.runInNewContext(page.slice(debut, fin) + '\n' + noms.map(n => `this.${n} = ${n};`).join('\n'), ctx);
    return ctx;
}

test('télé : un chiffre donne un caractère et une des quatre nuances', () => {
    const ligne = page.match(/  const TELE_RAMPE = [^\r\n]*;\r?\n  \/\/[^\r\n]*\r?\n  const teleCase = [^\r\n]*;/);
    assert.ok(ligne, 'TELE_RAMPE et teleCase doivent rester ensemble dans tele.js');
    const ctx = {};
    vm.runInNewContext(ligne[0] + '\nthis.teleCase = teleCase;', ctx);
    assert.deepEqual([...ctx.teleCase('0')], [' ', 0]);
    assert.deepEqual([...ctx.teleCase('9')], ['#', 3]);
    assert.deepEqual([...ctx.teleCase('4')], [':', 1].map((v, i) => i ? v : ' .,:;-=+*#'[4]));
    assert.equal(ctx.teleCase('7')[1], 2);
    assert.equal(ctx.teleCase('x')[1], 0);
});

test('télé : seule une image complète et propre passe, sinon de la neige', () => {
    const m = page.match(/  const teleImage = [\s\S]*?;\r?\n/);
    assert.ok(m);
    const ctx = {};
    vm.runInNewContext(m[0] + '\nthis.teleImage = teleImage;', ctx);
    const ok = { signal: true, l: 48, h: 36, g: '5'.repeat(48 * 36) };
    assert.ok(ctx.teleImage(ok));
    assert.equal(ctx.teleImage({ ...ok, signal: false }), null);
    assert.equal(ctx.teleImage({ ...ok, g: '5'.repeat(10) }), null);
    assert.equal(ctx.teleImage({ ...ok, g: 'a'.repeat(48 * 36) }), null);
    assert.equal(ctx.teleImage({ ...ok, l: 500, g: '5'.repeat(500 * 36) }), null);
    assert.equal(ctx.teleImage(null), null);
    assert.equal(ctx.teleImage({}), null);
});

test('télé : jamais une vieille image à la réouverture de la chambre', () => {
    const bloc = page.slice(debutTele, ouverture);
    assert.ok(bloc.includes("teleDessiner(performance.now() - teleRecue < 1500 ? teleDerniere : null);"));
    assert.ok(bloc.includes("if (!open || document.hidden) return;"), 'rien quand la chambre est fermée');
});

test('figurine : les données sont vérifiées', () => {
    const m = page.match(/  const figurineDe = [\s\S]*?\r?\n  };\r?\n/);
    assert.ok(m);
    const ctx = {};
    vm.runInNewContext(m[0] + '\nthis.figurineDe = figurineDe;', ctx);
    assert.deepEqual({ ...ctx.figurineDe({ figurine: { agent: 'Hush', slug: 'hush', parties: 12 } }) }, { agent: 'Hush', slug: 'hush', parties: 12 });
    assert.equal(ctx.figurineDe({ figurine: { agent: 'Hush', slug: '../hush' } }), null);
    assert.equal(ctx.figurineDe({ figurine: { agent: '', slug: 'hush' } }), null);
    assert.equal(ctx.figurineDe({ figurine: null }), null);
    assert.equal(ctx.figurineDe(null), null);
    assert.equal(ctx.figurineDe({ figurine: { agent: 'Omen', slug: 'omen', parties: 'x' } }).parties, 1);
});

test('figurine : le dessin ASCII est réduit en gardant ses proportions, posé en bas', () => {
    const fin = page.indexOf('  // Une image (icône de l\'agent)', debutFig);
    const ctx = charge(page.indexOf('  const HOLO_COLS', debutFig), fin, ['holoGrille', 'HOLO_COLS', 'HOLO_ROWS']);
    const g = ctx.holoGrille('\n\n   @@@@\n   @@@@\n   @@@@\n\n', 40, 52);
    assert.equal(g.length, 52);
    assert.ok(g.every(l => l.length === 40 && l.every(v => v >= 0 && v <= 1)));
    assert.ok(g[51].some(v => v > .9), 'posé en bas');
    assert.ok(g[0].every(v => v === 0), 'un dessin plus large que haut laisse du vide au-dessus');
    const plein = g.flat().filter(v => v > .9).length;
    assert.ok(plein > 40 && plein < 40 * 52, 'une partie seulement est pleine');
    assert.ok(ctx.holoGrille('', 40, 52).flat().every(v => v === 0));
    assert.ok(ctx.holoGrille(null, 40, 52).flat().every(v => v === 0));
});

test('le style : figurine cachée sans agent, lignes de balayage sur la télé, rien qui bouge sans transform ou opacity', () => {
    assert.ok(page.includes('#chambre .ch-holo.ch-ghost{visibility:hidden}'));
    assert.ok(page.includes('#chambre .ch-tele-lignes{'));
    const css = page.slice(page.indexOf('/* Figurine (11 décembre)'), page.indexOf('@media (prefers-reduced-motion:reduce){#chambre .ch-holo canvas'));
    for (const k of css.matchAll(/@keyframes [^{]+\{([\s\S]*?)\}\}/g)) {
        assert.ok(!/filter|width|height|left|top/.test(k[1]), 'animation légère : transform et opacity seulement');
    }
    assert.ok(!/mix-blend-mode/.test(css), 'pas de mode de fusion : il aplatit la pièce en 3D');
});
