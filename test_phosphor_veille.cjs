// Veille en caractères (ui/autres/veille.html) : bruit à la place des paroles, flamme de la cheminée.
// Lancer : node --test test_phosphor_veille.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const page = require('./ui_assemble.cjs').page();   // la page du dashboard, assemblée depuis ui/
const start = page.indexOf('<!-- ── Veille en caractères');
assert.ok(start > 0, 'le bloc « Veille en caractères » doit rester dans la page');
const block = page.slice(start);
const script = block.match(/<script>\r?\n([\s\S]+?)<\/script>/);
assert.ok(script, 'le script de la veille doit rester lisible');

// Sans « document » : le script ne garde que ses fonctions de calcul.
function load() {
    const window = {};
    vm.runInNewContext(script[1], { window });
    return window.veille;
}

// Hasard fixe, pour des tests qui donnent toujours le même résultat.
function seeded(seed) {
    let a = seed >>> 0;
    return () => {
        a = (a + 0x6D2B79F5) >>> 0;
        let t = a;
        t = Math.imul(t ^ (t >>> 15), t | 1);
        t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
        return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
}

test('la veille attend 15 s de pause sans coupure', () => {
    const v = load(), mem = { since: null };
    assert.equal(v.WAIT_MS, 15000);
    assert.equal(v.veilleStep(mem, 0, false, 0), false);
    assert.equal(v.veilleStep(mem, 14900, false, 0), false);
    assert.equal(v.veilleStep(mem, 15000, false, 0), true);
    assert.equal(v.veilleStep(mem, 60000, false, 0.8), true, 'du son de jeu ne ramène pas les paroles');
});

test('la musique qui reprend coupe la veille tout de suite et remet le délai à zéro', () => {
    const v = load(), mem = { since: null };
    v.veilleStep(mem, 0, false, 0);
    assert.equal(v.veilleStep(mem, 20000, false, 0), true);
    assert.equal(v.veilleStep(mem, 20500, true, 0), false);
    assert.equal(v.veilleStep(mem, 21000, false, 0), false);
    assert.equal(v.veilleStep(mem, 35900, false, 0), false);
    assert.equal(v.veilleStep(mem, 36000, false, 0), true);
});

test('si le serveur ne sait pas, on regarde le son capté', () => {
    const v = load();
    for (const unknown of [null, undefined]) {
        const mem = { since: null };
        assert.equal(v.veilleStep(mem, 0, unknown, 0.3), false);
        assert.equal(v.veilleStep(mem, 30000, unknown, 0.3), false, 'du son : pas de veille');
        assert.equal(v.veilleStep(mem, 30500, unknown, 0), false);
        assert.equal(v.veilleStep(mem, 45500, unknown, 0.005), true, 'silence : veille après 15 s');
    }
});

test('le panneau sait s’il a des paroles à montrer', () => {
    const v = load();
    assert.equal(v.hasLyrics(null), null, 'serveur muet : on ne sait pas');
    assert.equal(v.hasLyrics({ active: false }), false, 'pas de morceau');
    assert.equal(v.hasLyrics({ active: true, artist: '', title: '' }), false);
    assert.equal(v.hasLyrics({ artist: 'A', title: 'T', loading: true, total_lines: 0 }), null, 'recherche en cours');
    assert.equal(v.hasLyrics({ artist: 'A', title: 'T', loading: false, total_lines: 0 }), false, 'morceau sans paroles');
    assert.equal(v.hasLyrics({ artist: 'A', title: 'T', loading: false, total_lines: 44 }), true);
});

test('sans paroles à montrer, la veille arrive après un court délai, même si la musique joue', () => {
    const v = load(), mem = { since: null, empty: null };
    assert.equal(v.EMPTY_MS, 2000);
    assert.equal(v.veilleStep(mem, 0, true, 0.5, false), false);
    assert.equal(v.veilleStep(mem, 1900, true, 0.5, false), false);
    assert.equal(v.veilleStep(mem, 2000, true, 0.5, false), true);
    assert.equal(v.veilleStep(mem, 9000, true, 0.5, null), true, 'recherche du morceau suivant : on ne clignote pas');
    assert.equal(v.veilleStep(mem, 9500, true, 0.5, true), false, 'des paroles arrivent : elles reviennent');
    assert.equal(v.veilleStep(mem, 10000, true, 0.5, null), false);
    assert.equal(v.veilleStep(mem, 60000, true, 0.5, true), false, 'musique et paroles : jamais de veille');
});

test('des paroles sur une musique en pause : toujours 15 s', () => {
    const v = load(), mem = { since: null, empty: null };
    assert.equal(v.veilleStep(mem, 0, false, 0, true), false);
    assert.equal(v.veilleStep(mem, 5000, false, 0, true), false);
    assert.equal(v.veilleStep(mem, 15000, false, 0, true), true);
    assert.equal(v.veilleStep(mem, 15500, true, 0.4, true), false, 'lecture reprise');
});

test('le bruit reste entre -1 et 1 et se rejoue à l’identique avec le même hasard', () => {
    const v = load(), a = v.makeNoise3(seeded(7)), b = v.makeNoise3(seeded(7)), c = v.makeNoise3(seeded(8));
    let min = 1, max = -1, same = 0;
    for (let i = 0; i < 20000; i++) {
        const x = i * 0.137, y = i * 0.071 - 40, z = i * 0.0113;
        const n = a(x, y, z);
        assert.equal(n, b(x, y, z));
        if (n === c(x, y, z)) same++;
        min = Math.min(min, n); max = Math.max(max, n);
    }
    assert.ok(min >= -1.001 && max <= 1.001, `bruit hors bornes : ${min} à ${max}`);
    assert.ok(max - min > 1, 'le bruit doit varier');
    assert.ok(same < 2000, 'un autre hasard donne un autre bruit');
});

test('une image du bruit a la bonne taille, bouge, et utilise presque tous les caractères', () => {
    const v = load(), noise = v.makeNoise3(seeded(3));
    const f1 = v.noiseFrame(noise, 120, 30, 1000, 0.5), f2 = v.noiseFrame(noise, 120, 30, 1400, 0.5);
    const lines = f1.split('\n');
    assert.equal(lines.length, 30);
    for (const line of lines) assert.equal([...line].length, 120);
    assert.notEqual(f1, f2);
    const used = new Set();
    for (let t = 0; t < 40; t++) for (const ch of v.noiseFrame(noise, 120, 30, t * 900, 0.5)) if (ch !== '\n') used.add(ch);
    for (const ch of used) assert.ok(v.DENSITY.includes(ch), `caractère inattendu : ${ch}`);
    assert.ok(used.size >= v.DENSITY.length - 3, `seulement ${used.size} caractères utilisés`);
});

test('la flamme chauffe en bas, refroidit en montant et tient dans le foyer', () => {
    const v = load(), cols = 50, rows = 30, f = v.makeFlame(cols, rows, seeded(11));
    const sum = Array(rows).fill(0), side = [0, 0];
    for (let k = 0; k < 400; k++) {
        f.step(k * 50);
        if (k < 100) continue;
        for (let i = 0; i < f.data.length; i++) {
            assert.ok(f.data[i] <= f.hot, 'chaleur au-dessus du maximum');
            sum[Math.floor(i / cols)] += f.data[i];
        }
        for (let r = rows - 6; r < rows; r++) {
            for (let c = 0; c < 5; c++) side[0] += f.data[r * cols + c] + f.data[r * cols + cols - 1 - c];
            for (let c = 20; c < 30; c++) side[1] += f.data[r * cols + c];
        }
    }
    assert.ok(f.hot <= 50 && f.hot >= 8);
    assert.ok(sum[rows - 2] > sum[rows - 10] && sum[rows - 10] > sum[4], 'la chaleur doit baisser en montant');
    assert.ok(sum[0] < sum[rows - 2] * 0.05, 'le haut du foyer reste presque vide');
    assert.ok(sum[rows - 2] > 0, 'le feu doit brûler');
    assert.ok(side[1] > side[0] * 1.3, 'le centre brûle plus fort que les bords');
});

test('les nuances de la flamme vont de 0 (rien) à 7 (cœur du feu)', () => {
    const v = load(), f = v.makeFlame(10, 10, seeded(1));
    assert.equal(f.shade(0), 0);
    assert.equal(f.shade(26), 7);
    assert.equal(f.shade(50), 7);
    let prev = 0;
    for (let u = 0; u <= 50; u++) { const s = f.shade(u); assert.ok(s >= prev && s <= 7); prev = s; }
});

test('les couleurs du thème calculées par le navigateur sont lues dans leurs deux écritures', () => {
    const v = load();
    assert.equal(v.toRgb('rgb(43, 255, 136)'), 'rgb(43,255,136)');
    assert.equal(v.toRgb('rgba(255, 43, 63, 0.5)'), 'rgb(255,43,63)');
    assert.equal(v.toRgb('color(srgb 1 0.5 0)'), 'rgb(255,128,0)');
    assert.equal(v.toRgb('color(srgb 0.0204 0.109 0.0596)'), 'rgb(5,28,15)');
    assert.equal(v.toRgb('var(--t2)'), null);
    assert.equal(v.toRgb(''), null);
});

test('la veille ne télécharge rien et n’invente pas de couleur', () => {
    const body = script[1];
    assert.ok(!/fetch\(|XMLHttpRequest|import\(|new Function|https?:\/\//.test(body), 'pas de code ni de données venus d’ailleurs');
    const css = block.match(/<style>([\s\S]+?)<\/style>/)[1];
    assert.ok(!/#[0-9a-f]{3,8}\b|rgba?\(\s*\d/i.test(css), 'les couleurs viennent des variables du thème');
});

test('la veille est branchée sur le panneau Paroles et sur le mur de la chambre', () => {
    const body = script[1];
    assert.ok(body.includes("getElementById('lyrics-current')") && page.includes('id="lyrics-current"'), 'panneau Paroles');
    assert.ok(body.includes("querySelector('.ch-lyr')") && page.includes('class="ch-lyr"'), 'mur de la chambre');
    assert.ok(body.includes("querySelector('.ch-fire .ch-flc')") && page.includes('class="ch-fire"'), 'cheminée');
});

test('les niveaux du bruit donnent la même image que le texte', () => {
    const v = load(), noise = v.makeNoise3(seeded(5));
    const lv = v.noiseLevels(noise, 90, 40, 2500, 0.53, 0.67);
    const text = v.noiseFrame(noise, 90, 40, 2500, 0.53, 0.67).split('\n').join('');
    assert.equal(lv.length, 90 * 40);
    for (let k = 0; k < lv.length; k++) assert.equal(v.DENSITY[lv[k]], text[k]);
    const buf = new Uint8Array(90 * 40);
    assert.equal(v.noiseLevels(noise, 90, 40, 2500, 0.53, 0.67, buf), buf, 'le tableau fourni est réutilisé');
});

test('des caractères deux fois plus petits gardent la taille des motifs', () => {
    const v = load(), noise = v.makeNoise3(seeded(9));
    const big = v.noiseLevels(noise, 60, 30, 4000, 0.5, 1), small = v.noiseLevels(noise, 120, 60, 4000, 0.5, 0.5);
    for (let j = 0; j < 30; j++) for (let i = 0; i < 60; i++) assert.equal(small[j * 2 * 120 + i * 2], big[j * 60 + i]);
});

test('les caractères pleins brillent plus que les caractères légers', () => {
    const v = load(), n = v.DENSITY.length;
    assert.equal(v.glow(0), 1);
    let prev = 1;
    for (let r = 1; r < n; r++) { const g = v.glow(r); assert.ok(g < prev && g > 0.1, `rang ${r} : ${g}`); prev = g; }
    assert.ok(v.glow(n - 1) < 0.25);
});

test('la flamme fine garde sa hauteur et ses nuances avec deux fois plus de lignes', () => {
    const v = load(), cols = 100, rows = 60, f = v.makeFlame(cols, rows, seeded(11), 2);
    assert.equal(f.fine, 2);
    assert.equal(f.hot, v.makeFlame(50, 30, seeded(11)).hot, 'même chaleur au sol que la flamme d’origine');
    const sum = Array(rows).fill(0);
    for (let k = 0; k < 800; k++) {
        f.step(k * 25);
        if (k < 200) continue;
        for (let i = 0; i < f.data.length; i++) { assert.ok(f.data[i] <= f.hot); sum[Math.floor(i / cols)] += f.data[i]; }
    }
    assert.ok(sum[rows - 3] > sum[rows - 20] && sum[rows - 20] > sum[8], 'la chaleur doit baisser en montant');
    assert.ok(sum[Math.floor(rows / 2)] > sum[rows - 3] * 0.05, 'la flamme monte au moins jusqu’au milieu du foyer');
    assert.ok(sum[0] < sum[rows - 3] * 0.05, 'le haut du foyer reste presque vide');
});

test('la pointe de la flamme est la première ligne allumée', () => {
    const v = load(), f = v.makeFlame(6, 8, seeded(2));
    assert.equal(f.tip(3), 8, 'colonne éteinte');
    f.data[5 * 6 + 3] = 20; f.data[6 * 6 + 3] = 25;
    assert.equal(f.tip(3), 5);
    assert.equal(f.tip(2), 8);
});

test('les étincelles partent de la flamme, montent et s’éteignent', () => {
    const v = load(), f = v.makeFlame(40, 40, seeded(4), 2), sp = v.makeSparks(f, seeded(6), 10);
    for (let k = 0; k < 120; k++) f.step(k * 25);
    let seen = 0, most = 0;
    for (let k = 0; k < 600; k++) {
        f.step(3000 + k * 25);
        const before = new Map(sp.list.map(s => [s, s.y]));
        sp.step();
        most = Math.max(most, sp.list.length);
        for (const s of sp.list) {
            assert.ok(v.SPARKS.includes(s.ch) && s.age < s.life);
            assert.ok(s.x >= 0 && s.x <= f.cols - 1 && s.y >= 0 && s.y < f.rows);
            if (before.has(s)) assert.ok(s.y < before.get(s), 'une étincelle monte');
            else seen++;
        }
    }
    assert.ok(seen > 20, `trop peu d’étincelles : ${seen}`);
    assert.ok(most <= 10, 'jamais plus que le maximum');
    for (let k = 0; k < 60; k++) { f.data.fill(0); sp.step(); }
    assert.equal(sp.list.length, 0, 'feu éteint : plus d’étincelles');
});

test('le bruit est dessiné dans un canvas, à la taille et à la couleur données par le style', () => {
    const body = script[1], css = block.match(/<style>([\s\S]+?)<\/style>/)[1];
    assert.ok(body.includes("createElement('canvas')") && body.includes('noiseLevels(noise, cols, rows, t, aspect, zoom, cur)'));
    assert.ok(/#lyrics-idle\{[^}]*font:700 8px\/9px/.test(css), 'panneau : caractères de 8 px');
    assert.ok(/\.ch-idle\{[^}]*font:700 11px\/13px/.test(css), 'mur de la chambre : caractères de 11 px');
    assert.ok(/const CW = 4, CH = 6, SCALE = 2, FINE = 2;/.test(body), 'flamme : cases de 4 x 6');
});

test('la page se termine toujours proprement après le bloc', () => {
    assert.ok(/<\/script>\r?\n<\/body><\/html>\r?\n?$/.test(page), 'fin de page inattendue');
    assert.ok(!page.includes('\u0000'), 'octet nul dans la page');
});
