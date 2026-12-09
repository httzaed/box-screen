// Ville en pixel art du mur du fond de la chambre (drawArt dans ui/chambre/murs.js).
// Vérifie l'équilibre avec la pièce : ville pas trop claire, rien de la ville collé aux objets.
// Lancer : node --test test_phosphor_ville.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const page = require('./ui_assemble.cjs').page();   // la page du dashboard, assemblée depuis ui/
const start = page.indexOf('  function drawArt() {');
const end = page.indexOf('  // ── Parallaxe à la souris');
assert.ok(start > 0 && end > start, 'la fonction drawArt doit rester dans la page, juste avant la parallaxe');
const source = page.slice(start, end);

const W = 384, H = 216;
const THEMES = {
    vert: { '--void': '#010302', '--sig': '#2bff88', '--ink': '#eafff2', fond: [1, 5, 3] },
    valo: { '--void': '#08080e', '--sig': '#ff2b3f', '--ink': '#faf2f3', fond: [11, 2, 3] },
};
const OPACITE = [0.9, 0.85, 0.95, 1];        // opacité des quatre plans dans le style (.ch-l0 à .ch-l3)
// Repères de la pièce, en pixels du dessin (1 pixel = 5,2 px du mur, le dessin dépasse de 40 px à gauche et 24 px en haut).
const ETAGERE_Y = 133;                        // l'étagère des objets
const OBJETS_X = [114, 285];                  // du bac à disques au post-it
const BUFFET_Y = 196;                         // le dessus du buffet

// Les 8 nuances du thème, calculées comme dans la page.
function palette(theme) {
    const hex = v => [1, 3, 5].map(i => parseInt(THEMES[theme][v].slice(i, i + 2), 16));
    const bg = hex('--void'), sg = hex('--sig'), ik = hex('--ink');
    const mix = (a, b, t) => a.map((v, i) => Math.round(v + (b[i] - v) * t));
    return [null, mix(bg, sg, 0.1), mix(bg, sg, 0.19), mix(bg, sg, 0.3), mix(bg, sg, 0.44), mix(bg, sg, 0.6), mix(bg, sg, 0.8), sg, mix(sg, ik, 0.55)];
}

// Dessine la ville sans navigateur. Rend, pour chaque plan, la nuance (0 à 8) de chaque pixel.
function ville(theme, heure) {
    const toiles = [0, 1, 2, 3].map(() => ({
        width: W * 2, height: H, image: null,
        getContext() {
            const toile = this;
            return { createImageData: (w, h) => ({ data: new Uint8ClampedArray(w * h * 4) }), clearRect() {}, putImageData(img) { toile.image = img; }, drawImage() {} };
        },
    }));
    const contexte = {
        document: { body: { classList: { contains: c => c === 'valo' && theme === 'valo' } } },
        phase: () => heure, artTheme: null, root: {},
        getComputedStyle: () => ({ getPropertyValue: v => THEMES[theme][v] }),
        par: { querySelectorAll: () => toiles },
    };
    vm.runInNewContext(source + '\ndrawArt();', contexte);
    const noms = new Map(palette(theme).map((c, n) => [c ? c.join() : '', n]));
    return toiles.map(t => {
        const d = t.image.data, plan = new Uint8Array(W * H);
        for (let i = 0; i < W * H; i++) plan[i] = d[i * 4 + 3] ? noms.get([d[i * 4], d[i * 4 + 1], d[i * 4 + 2]].join()) : 0;
        return plan;
    });
}

// Luminosité de la ville une fois les quatre plans posés l'un sur l'autre : moyenne, et part des pixels très clairs.
function clarte(theme, plans) {
    const pal = palette(theme), fond = THEMES[theme].fond;
    let somme = 0, clairs = 0;
    for (let i = 0; i < W * H; i++) {
        const c = fond.slice();
        plans.forEach((p, n) => { if (p[i]) for (let k = 0; k < 3; k++) c[k] += (pal[p[i]][k] - c[k]) * OPACITE[n]; });
        const l = (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) / 255;
        somme += l;
        if (l > 0.55) clairs++;
    }
    return { moyenne: somme / (W * H), clairs: clairs / (W * H) };
}

// Un feu de signalisation : un point blanc (8) entouré de quatre points vifs (7).
function feux(plans) {
    let n = 0;
    for (const p of plans) for (let y = 1; y < H - 1; y++) for (let x = 1; x < W - 1; x++) {
        const i = y * W + x;
        if (p[i] === 8 && p[i - 1] === 7 && p[i + 1] === 7 && p[i - W] === 7 && p[i + W] === 7) n++;
    }
    return n;
}

const HEURES = ['jour', 'couchant', 'nuit'];

test('la ville se dessine dans les deux thèmes, à toute heure, sur ses quatre plans', () => {
    for (const theme of ['vert', 'valo']) for (const heure of HEURES) {
        const plans = ville(theme, heure);
        assert.equal(plans.length, 4);
        for (const p of plans) assert.ok(p.some(v => v > 0), `un plan vide (${theme}, ${heure})`);
    }
});

test('la ville est la même à chaque dessin', () => {
    assert.deepEqual(ville('vert', 'nuit'), ville('vert', 'nuit'));
    assert.deepEqual(ville('valo', 'jour'), ville('valo', 'jour'));
});

test('en vert, la ville reste plus sombre que la pièce', () => {
    for (const heure of HEURES) {
        const c = clarte('vert', ville('vert', heure));
        assert.ok(c.moyenne < 0.2, `ville trop claire (${heure}) : ${c.moyenne.toFixed(3)}`);
        assert.ok(c.clairs < 0.025, `trop de pixels presque blancs (${heure}) : ${(c.clairs * 100).toFixed(1)} %`);
    }
});

test("en vert, le métro aérien ne se colle pas à l'étagère", () => {
    // Le tablier du métro est la seule ligne du plan proche faite d'une seule nuance sur toute la largeur.
    const proche = ville('vert', 'couchant')[3];
    let tablier = -1;
    for (let y = 0; y < H && tablier < 0; y++) {
        const ligne = proche.subarray(y * W, (y + 1) * W);
        if (ligne[0] && ligne.every(v => v === ligne[0])) tablier = y;
    }
    assert.ok(tablier > 0, 'tablier du métro introuvable');
    assert.ok(Math.abs(tablier - ETAGERE_Y) >= 15, `tablier à la ligne ${tablier}, étagère à la ligne ${ETAGERE_Y}`);
});

test('en vert, le soleil du soir ne tombe pas derrière les objets', () => {
    // Le soleil est ce qu'il y a de plus clair dans le ciel du soir.
    const ciel = ville('vert', 'couchant')[0];
    const max = ciel.reduce((a, v) => Math.max(a, v), 0);
    let somme = 0, n = 0;
    for (let i = 0; i < W * H; i++) if (ciel[i] === max) { somme += i % W; n++; }
    const x = somme / n;
    assert.ok(n > 300, 'soleil introuvable');
    assert.ok(x < OBJETS_X[0] - 20 || x > OBJETS_X[1] + 20, `soleil à la colonne ${Math.round(x)}, derrière les objets (${OBJETS_X})`);
});

test('en rouge, pas plus de 14 feux de signalisation', () => {
    for (const heure of HEURES) {
        const n = feux(ville('valo', heure));
        assert.ok(n >= 6 && n <= 14, `${n} feux (${heure})`);
    }
});

test('en rouge, les panneaux en X ne montent pas bien au-dessus du buffet', () => {
    // Le haut d'un panneau en X est une barre vive (6) de 30 pixels. Aucune fenêtre n'en fait une aussi longue.
    const proche = ville('valo', 'couchant')[3];
    let haut = H;
    for (const bx of [8, 152, 284]) for (let y = 0; y < H; y++) {
        let vifs = 0;
        for (let x = bx + 4; x < bx + 34; x++) if (proche[y * W + x] === 6) vifs++;
        if (vifs >= 18) { haut = Math.min(haut, y); break; }
    }
    assert.ok(haut < H, 'panneaux en X introuvables');
    assert.ok(haut >= BUFFET_Y - 12, `un panneau en X commence à la ligne ${haut}, le buffet à la ligne ${BUFFET_Y}`);
});
