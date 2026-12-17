// Skip de près (ui/skip_pres/skip_pres.js et .css) : son visage plein écran quand on garde le clic appuyé sur lui.
// Ce que mesure chaque pièce est un secret pour Hedi : ces tests ne le disent pas.
// Lancer : node --test test_phosphor_skip_pres.cjs
const assert = require('node:assert/strict');
const test = require('node:test');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');

const page = require('./ui_assemble.cjs').page();   // la page du dashboard, assemblée depuis ui/
const debut = page.indexOf('// ── Skip de près (17 décembre'), depuis = page.lastIndexOf('<script>', debut), bloc = page.slice(depuis + 8, page.indexOf('</script>', debut));

// Le script sans page : il ne donne que ses calculs
const fen = {};
vm.runInNewContext(bloc, { window: fen, Math, Date, Float32Array, Uint8ClampedArray, Uint8Array, Object });
const { blocs, couvre, sur, cadran, imageCran, imageClin, peindre, meler, MESURES, SKP, GROUPES } = fen.skipPres.calcul;

test('le bloc est dans la page, après la chambre (il prend ses calculs), avec son style', () => {
    assert.ok(debut > 0 && depuis > 0);
    assert.ok(debut > page.indexOf('skip: skipCalcul'));
    assert.ok(page.includes('#skp{position:fixed'));
    assert.ok(bloc.includes("'.ch-sk-prise, #skip-panneau .sk-prise'"));
});

test('les mesures des images sont remplies, et chaque pièce tient dans l\'image', () => {
    assert.equal(SKP.l / SKP.h, 16 / 9);
    assert.equal(SKP.pieces.length, 7);
    for (const p of SKP.pieces) {
        assert.ok(p.b[0] >= 0 && p.b[1] >= 0 && p.b[2] <= SKP.l && p.b[3] <= SKP.h && p.b[2] > p.b[0] && p.b[3] > p.b[1], p.nom);
        assert.ok(p.n >= 4, p.nom);
    }
    const noms = SKP.pieces.map(p => p.nom);
    for (const g of GROUPES) for (const n of g) assert.ok(noms.includes(n), n);
    assert.equal(GROUPES.flat().length, noms.length);
});

test('les lames de chaque œil sont dans le rectangle de sa paupière', () => {
    const P = Object.fromEntries(SKP.pieces.map(p => [p.nom, p.b]));
    for (const q of ['g', 'd']) {
        const i = P['iris' + q], c = P['clin' + q];
        assert.ok(i[0] >= c[0] && i[1] >= c[1] && i[2] <= c[2] && i[3] <= c[3], q);
    }
});

test('les blocs de la planche des pièces se suivent sans se recouvrir', () => {
    const B = blocs([{ nom: 'a', b: [10, 20, 40, 60], n: 3 }, { nom: 'b', b: [0, 0, 8, 5], n: 2 }]);
    assert.deepEqual({ ...B[0] }, { nom: 'a', n: 3, x: 10, y: 20, l: 30, h: 40, y0: 0 });
    assert.equal(B[1].y0, 240);
});

test('l\'image remplit l\'écran sans se déformer', () => {
    assert.deepEqual([...couvre(1920, 1080, 2560, 1440)], [1920, 1080, 0, 0]);
    const [l, h, x, y] = couvre(1920, 1200, 2560, 1440);           // écran plus haut : on coupe les côtés
    assert.equal(h, 1200); assert.ok(l > 1920 && x < 0 && y === 0);
    assert.ok(Math.abs(l / h - 16 / 9) < 1e-9);
});

test('un cadran part du haut de l\'écran et tourne comme une montre, quel que soit le sens du cercle', () => {
    for (const E of [{ x: 0, y: 0, ux: 10, uy: 0, vx: 0, vy: -8 }, { x: 0, y: 0, ux: -10, uy: 1, vx: 2, vy: 8 }, SKP.anneau, SKP.heure]) {
        const [x0, y0] = sur(E, cadran(E, 0)), [x1, y1] = sur(E, cadran(E, .25)), [, y2] = sur(E, cadran(E, .5));
        for (let a = 0; a < 6.3; a += .05) assert.ok(sur(E, a)[1] >= y0 - 1e-6);      // le départ est le point le plus haut
        assert.ok(x1 > x0, 'un quart de tour : à droite');
        assert.ok(y2 > y1 && y1 > y0, 'un demi-tour : en bas');
    }
});

test('un cran joue ses images une fois puis revient à la première', () => {
    assert.equal(imageCran(-5, 6, 100), 0);
    assert.equal(imageCran(0, 6, 100), 1);
    assert.equal(imageCran(99, 6, 100), 5);
    assert.equal(imageCran(100, 6, 100), 0);
    let avant = 0;
    for (let t = 0; t < 100; t++) { const i = imageCran(t, 6, 100); assert.ok(i >= avant && i <= 5); avant = i; }
});

test('un clin d\'œil ferme puis rouvre, et l\'œil reste ouvert le reste du temps', () => {
    assert.equal(imageClin(-1, 5), -1);
    assert.equal(imageClin(5000, 5), -1);
    const suite = [];
    for (let t = 0; t < 230; t += 5) suite.push(imageClin(t, 5));
    assert.equal(Math.max(...suite), 4);
    assert.ok(suite.every(i => i >= 0 && i <= 4));
    const haut = suite.indexOf(4);
    for (let i = 1; i <= haut; i++) assert.ok(suite[i] >= suite[i - 1]);
    for (let i = suite.lastIndexOf(4) + 1; i < suite.length; i++) assert.ok(suite[i] <= suite[i - 1]);
});

test('chaque mesure reste dans ses bornes', () => {
    for (const v of [-1, 0, .3, 1, 9]) {
        assert.ok(MESURES.turbine(v) > 0 && MESURES.turbine(v) < 60);
        assert.ok(Number.isInteger(MESURES.iris(v)) && MESURES.iris(v) >= 0 && MESURES.iris(v) <= 6);
    }
    assert.ok(MESURES.turbine(1) > MESURES.turbine(0));
    const h = MESURES.heure(new Date(2026, 11, 17, 15, 30));
    assert.ok(h >= 0 && h < 1);
});

test('le métal reste gris : la couleur du thème ne vient que des lumières', () => {
    const c = { metal: Uint8Array.of(180, 180), piece: Uint8Array.of(0, 0), cote: Uint8Array.of(0, 120) }, out = new Uint8ClampedArray(8);
    peindre(c, [0, 1, 0], out, Uint8Array.of(255, 255));
    assert.ok(out[0] === out[1] && out[1] === out[2] && out[0] > 60, 'sans lumière de côté : gris');
    assert.ok(out[5] > out[4] && out[4] === out[6], 'avec : la teinte du thème');
    peindre(c, [0, 1, 0], out, Uint8Array.of(0, 255));
    assert.equal(out[3], 0);
});

test('hors de son masque, une pièce laisse la grande image intacte', () => {
    const o = meler(Uint8Array.of(10, 10, 10), Uint8Array.of(200, 200, 200), Uint8Array.of(0, 255, 128));
    assert.equal(o[0], 10); assert.equal(o[1], 200); assert.ok(o[2] > 100 && o[2] < 110);
});

test('ouvert, il garde les touches ; le clic court sur Skip reste « morceau suivant »', () => {
    assert.ok(bloc.includes('e.stopImmediatePropagation(); e.preventDefault();'));
    assert.ok(/setTimeout\(\(\) => \{ appui = null; if \(ouvrir\(x, y\)\)/.test(bloc), 'il ne s\'ouvre qu\'après un appui long');
    assert.ok(bloc.includes('if (avale) {'), 'le clic qui suit un appui long est avalé');
});

test('les scripts de rendu existent et gardent les mêmes pièces que la page', () => {
    const src = n => fs.readFileSync(path.join(__dirname, 'skip', 'source', n), 'utf8');
    const planche = src('pres_planche.py'), ordre = /ORDRE=\(([^)]*)\)/.exec(planche)[1].replace(/'/g, '').split(',');
    assert.deepEqual(ordre, Array.from(SKP.pieces, p => p.nom));
    assert.ok(src('pres_rendu.py').includes("json.dump(geo"));
    assert.ok(planche.includes('/\\*GEO\\*/'));
});
