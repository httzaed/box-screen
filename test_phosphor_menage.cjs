// Bazar de la chambre de Phospho (ui/chambre/bazar.js, page assemblée par ui_assemble) : sa chambre suit
// l'appart de Hedi, vu par la caméra du salon (menage.py, clé « bazar » de GET /api/phospho/chambre).
// Vérifie la place du morceau, le niveau lu dans les données, et que le bazar reste léger (5 objets au plus).
// Lancer : node --test test_phosphor_menage.cjs
const assert = require('node:assert/strict');
const test = require('node:test');
const vm = require('node:vm');

const page = require('./ui_assemble.cjs').page();   // la page du dashboard, assemblée depuis ui/

const debut = page.indexOf('  // ── Bazar (10 décembre)');
const fin = page.indexOf('  function renderBazar(data) {');
const bloc = page.slice(debut, fin);

test('le bazar est dans la fermeture de la chambre, après les objets et avant l\'ouverture', () => {
    assert.ok(debut > 0 && fin > debut, 'repère « // ── Bazar (10 décembre) » et renderBazar introuvables');
    assert.ok(page.indexOf('  function render(data) {') < debut, 'après objets.js (render)');
    assert.ok(debut < page.indexOf('  // ── Inventaire, ouverture, touches ──'), 'avant ouverture.js');
});

test('la chambre redessine le bazar à chaque chargement de ses données', () => {
    const render = page.slice(page.indexOf('  function render(data) {'), page.indexOf('  function pick(k, keep) {'));
    assert.ok(render.includes('renderBazar(data);'));
});

test('le niveau vient des données, borné de 0 à 3', () => {
    const ligne = page.match(/const bazarNiveau = [^\r\n]*;/);
    assert.ok(ligne, 'la ligne « const bazarNiveau = ...; » doit rester dans bazar.js');
    const ctx = {};
    vm.runInNewContext(ligne[0] + '\nthis.bazarNiveau = bazarNiveau;', ctx);
    const n = d => ctx.bazarNiveau(d);
    assert.equal(n({ bazar: { niveau: 2 } }), 2);
    assert.equal(n({ bazar: { niveau: 3 } }), 3);
    assert.equal(n({ bazar: { niveau: 9 } }), 3);
    assert.equal(n({ bazar: { niveau: -1 } }), 0);
    assert.equal(n({ bazar: { niveau: 'x' } }), 0);
    assert.equal(n({ bazar: null }), 0);
    assert.equal(n({}), 0);
    assert.equal(n(null), 0);
});

test('léger, comme Hedi l\'a demandé : 1 objet au niveau 1, 3 au niveau 2, 5 au niveau 3', () => {
    const niveaux = [...bloc.matchAll(/objet\((\d), \(\) =>/g)].map(m => Number(m[1]));
    const jusqua = k => niveaux.filter(n => n <= k).length;
    assert.equal(jusqua(1), 1);
    assert.equal(jusqua(2), 3);
    assert.equal(jusqua(3), 5);
    assert.ok(niveaux.every(n => n >= 1 && n <= 3));
});

test('chaque niveau montre les objets de son niveau et des niveaux en dessous', () => {
    const corps = page.slice(fin, page.indexOf('\n  }', fin) + 4);
    const groupes = [1, 2, 3].map(n => {
        const classes = new Set(['ch-bzg', 'ch-baz-off']);
        return { dataset: { n: String(n) }, classList: {
            toggle: (c, on) => { if (on) classes.add(c); else classes.delete(c); },
            contains: c => classes.has(c) } };
    });
    const ctx = { bazarGroupes: groupes };
    vm.runInNewContext(page.match(/const bazarNiveau = [^\r\n]*;/)[0] + '\n' + corps + '\nthis.renderBazar = renderBazar;', ctx);
    const visibles = d => { ctx.renderBazar(d); return groupes.filter(g => !g.classList.contains('ch-baz-off')).length; };
    assert.equal(visibles({ bazar: { niveau: 0 } }), 0);
    assert.equal(visibles({ bazar: { niveau: 1 } }), 1);
    assert.equal(visibles({ bazar: { niveau: 3 } }), 3);
    assert.equal(visibles({ bazar: { niveau: 2 } }), 2);
    assert.equal(visibles({}), 0, 'quand Hedi range, Phospho range aussi');
});

test('les groupes sont cachés au départ, et le style sait les cacher', () => {
    assert.ok(bloc.includes("g.className = 'ch-bzg ch-baz-off';"));
    assert.ok(page.includes('#chambre .ch-bzg.ch-baz-off{visibility:hidden}'));
    assert.ok(page.includes('#chambre .ch-bzg{position:absolute;inset:0;transform-style:preserve-3d;pointer-events:none}'));
});
