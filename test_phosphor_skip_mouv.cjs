// Skip bouge et danse dans la chambre (ui/chambre/skip_mouv.js et skip_danse.js, page assemblée par ui_assemble).
// Lancer : node --test test_phosphor_skip_mouv.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const page = require('./ui_assemble.cjs').page();
const bout = (a, b) => { const i = page.indexOf(a); assert.ok(i > 0, a); return page.slice(i, page.indexOf(b, i)); };
const ctx = { Math, String, Float32Array, Uint8ClampedArray, Uint8Array, parseInt, Infinity, isFinite, window: { addEventListener() {} }, performance: { now: () => 0 }, fetch: () => Promise.resolve({ ok: false }), document: {} };
vm.runInNewContext([
    bout('  const SKIP = { l: 405', '  const skBorne = '), 'const skDoux = p => p < 0 ? 0 : p > 1 ? 1 : p * p * (3 - 2 * p);',
    bout('  const SKD = {', '  const skScene = '), bout('  const SKM = {', "  window.addEventListener('boxscreen:beat', e => {"),
    bout('  const skArc = {', '  function skipArcs('),
    'this.s = { SKIP, SKIP_ANNEAU, skipTraits, SKD, skDanseDouble, skDanseNom, skDanseImage, skDanseEntre, skDanseDebut, skHoche, skTeteN, SKM, SKM_NOMS, skMouvN, skPiedOu, skPied, skMouvOu, skR, skipTemps, skipRythme, skAnneauTourne };'].join('\n'), ctx);
const s = ctx.s;

test('dans la fermeture de la chambre, après la voix, avant l\'ouverture', () => {
    const ordre = ['  // ── La voix de Skip', '  // ── Skip essaie de danser', '  // ── Skip bouge', '  // ── Inventaire, ouverture, touches ──'].map(x => page.indexOf(x));
    assert.ok(ordre.every((x, i) => x > 0 && (!i || x > ordre[i - 1])), ordre.join(' '));
    assert.ok(page.includes('skipMouvEntree();'), 'le coucou à l\'ouverture');
});

test('le pied retombe pile sur le temps', () => {
    assert.equal(s.skPied(0), 0); assert.equal(s.skPied(.2), 0); assert.equal(s.skPied(.8), 1);
    assert.ok(s.skPied(.995) < .01);
    for (const [n, dt, ms] of [[7, 16, 500], [13, 16, 500], [13, 16, 435], [13, 7, 500]]) {   // images, écran, durée d'un temps
        let i = 0; const vus = new Set();
        for (let t = 0; t < ms * 4; t += dt) { i = s.skPiedOu(n, t / ms, i); vus.add(i); assert.ok(i >= 0 && i < n); if ((t / ms) % 1 > .05 && (t / ms) % 1 < .34) assert.equal(i, 0, 'au sol après le temps'); }
        assert.ok(vus.has(n - 1), 'levé jusqu\'en haut');
        assert.ok(vus.size >= Math.min(n, 9), n + ' images : ' + vus.size);
    }
    assert.equal(s.skPiedOu(13, null, 12), 7, 'plus de musique : il redescend');
});

test('chaque geste part de sa pose de repos et y revient', () => {
    for (const nom of ['main', 'coeur', 'salut']) {
        assert.equal(s.skMouvOu(nom, 0).image, 0);
        let e = 0, o, vus = new Set();
        for (; e < 12000; e += 33) { o = s.skMouvOu(nom, e, nom === 'coeur' ? 4000 : Infinity); vus.add(o.image); assert.ok(o.image >= 0 && o.image < s.SKM[nom].n, nom + ' ' + o.image); if (o.fini) break; }
        assert.ok(o.fini && o.image === 0, nom);
        assert.equal(vus.size, s.SKM[nom].n, nom + ' : toutes ses images servent');
    }
});

test('le rythme est prolongé entre deux temps, et s\'arrête avec la musique', () => {
    for (let i = 0; i < 12; i++) s.skipTemps(10000 + i * 500, i, 0);
    assert.ok(Math.abs(s.skipRythme(15500 + 250) - 11.6) < .01);
    assert.equal(s.skipRythme(15500 + 1600), null);
    assert.ok(s.skipRythme(15500 + 1600, 8) > 13, 'la danse attend plus longtemps : un silence dans le morceau');
    for (let i = 0; i < 12; i++) s.skipTemps(30000 + i * 375, i, 0);
    assert.ok(Math.abs(s.skipRythme(30000 + 11 * 375 + 50) - 5.65) < .2, 'morceau rapide : un temps sur deux');
});

test('les 4 traits tournent dans le plan de l\'auréole', () => {
    const C = s.SKIP_ANNEAU, pt = a => [C.ux * Math.sin(a) + C.vx * Math.cos(a), C.uy * Math.sin(a) + C.vy * Math.cos(a)];
    for (const [de, de2] of [[0, 1], [2, .5], [4, 3]]) {
        const [a, b, c, d] = s.skAnneauTourne(de2), [x, y] = pt(de), [X, Y] = pt(de + de2);
        assert.ok(Math.hypot(a * x + c * y - X, b * x + d * y - Y) < .01);
    }
    const l = s.SKIP.aur.l, forme = new Uint8Array(l * s.SKIP.aur.h).fill(255), t = s.skipTraits({ forme }, l, true).forme, r = s.skipTraits({ forme }, l, false).forme;
    assert.ok(forme.every((_, i) => (t[i] > 0) !== (r[i] > 0)), 'rien en double, rien de perdu');
});

test('la danse : une image différente à chaque instant, jamais en dehors, simple ou deux fois plus fluide', () => {
    assert.deepEqual([0, 25, 26, 69].map(s.skDanseNom), ['pasaa', 'pasaz', 'pasba', 'pascr']);
    for (const double of [false, true]) {
        if (double) { s.skDanseDouble(); s.skDanseDouble(); }
        const vues = new Set(); for (let b = 0; b < s.SKD.temps; b += .01) vues.add(s.skDanseImage(b));
        assert.equal(vues.size, s.SKD.n);
        assert.equal(s.skDanseImage(s.SKD.temps * 5), 0, 'le début de la boucle tombe sur un temps');
        assert.equal(s.SKD.TETE.length, s.SKD.n + s.SKD.entree);
        const E = { }; s.skDanseDebut(E, s.SKD.temps * 3 - .5); assert.equal(E.b, s.SKD.temps * 3);
        assert.ok(s.skDanseEntre(s.SKD.temps - .5) && !s.skDanseEntre(1.5));
    }
    assert.deepEqual([0, 1, 2, 127, 128, 133].map(s.skDanseNom), ['pasaa', 'pasaai', 'pasab', 'pascli', 'pascm', 'pascr']);
});

test('sa tête est en bas pile sur chaque temps, et relevée entre deux', () => {
    for (const b of [0, 1, 2, 7]) { assert.ok(s.skHoche(b) >= 2); assert.ok(s.skHoche(b + .995) >= 2); assert.equal(s.skHoche(b + .5), 0); }
    assert.ok(s.skHoche(2) > s.skHoche(3), 'plus bas un temps sur deux');
    const pl = { hoche: true };
    for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) { const n = s.skTeteN(pl, [5, r], k); assert.ok(n >= 0 && n < 14 * 10 && n % 14 === 5); }
    assert.equal(s.skTeteN(pl, [5, 1], 3), 2 * 14 + 5, 'trois crans : la hauteur suivante de tete.webp');
    assert.equal(s.skTeteN({}, [5, 1], 2), 14 + 5, 'sans hoche.webp : il ne hoche pas');
});

test('les planches déjà là ont la bonne taille', () => {
    const taille = nom => { const b = fs.readFileSync(path.join(__dirname, 'skip', nom + '.webp')); assert.equal(b.toString('latin1', 12, 16), 'VP8 '); return [b.readUInt16LE(26) & 0x3fff, b.readUInt16LE(28) & 0x3fff]; };
    const la = nom => fs.existsSync(path.join(__dirname, 'skip', nom + '.webp'));
    for (const nom of s.SKM_NOMS) if (la(nom)) { const [l, h] = taille(nom); assert.ok(s.skMouvN(nom, { l, h }), nom + ' ' + l + ' x ' + h); }
    if (la('hoche')) assert.deepEqual(taille('hoche'), [s.SKIP.tete.l * 14, s.SKIP.tete.h * 36]);
    s.SKD.TETE.forEach((_, i) => { const n = s.skDanseNom(i); if (la(n)) assert.deepEqual(taille(n), [s.SKD.l, s.SKD.h * 5]); });
});

test('il danse selon les goûts, et tout s\'arrête pour une alerte ou un fichier', () => {
    const danse = bout('  // ── Skip essaie de danser', '  // ── Skip bouge');
    assert.ok(page.includes("new CustomEvent('boxscreen:gouts', { detail: gouts })") && danse.includes("'boxscreen:gouts'"));
    assert.ok(/const net = .*skB\.quoi.*skG\.etat !== 'calme'.*still\.matches/.test(danse));
    assert.ok(/"skip": self\.skip/.test(fs.readFileSync(path.join(__dirname, 'phospho_gouts.py'), 'utf8')));
});
