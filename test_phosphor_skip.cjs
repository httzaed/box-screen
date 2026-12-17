// Skip, le copain de Phospho, dans la chambre (ui/chambre/skip.js et skip.css, page assemblée par ui_assemble).
// Deux planches d'images grises (skip/corps.webp, skip/tete.webp, GET /skip/<nom>.webp), coloriées avec la couleur du dashboard.
// Lancer : node --test test_phosphor_skip.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const page = require('./ui_assemble.cjs').page();   // la page du dashboard, assemblée depuis ui/
const debut = page.indexOf('  // ── Skip, le copain de Phospho');
const ouverture = page.indexOf('  // ── Inventaire, ouverture, touches ──');
const bloc = page.slice(debut, ouverture);

// Les fonctions de calcul, sans page (tout ce qui est avant la création des éléments)
const ctx = { Math, Float32Array, Uint8ClampedArray, String, parseInt };
vm.runInNewContext(bloc.slice(0, bloc.indexOf('  const skEl = ')) + '\nthis.s = { SKIP, skipVers, skipSol, skipPas, skipBat, skipTeinte, skipPeindre, skipLumiere };', ctx);
const { SKIP, skipVers, skipSol, skipPas, skipBat, skipTeinte, skipPeindre, skipLumiere } = ctx.s;

test('dans la fermeture de la chambre, entre la télé et l\'ouverture', () => {
    assert.ok(debut > page.indexOf('  // ── La télé de Phospho (11 décembre)') && debut < ouverture);
});

test('la chambre le fait vivre : timer de 250 ms, et à chaque image avec les lumières', () => {
    const d = page.indexOf('  function start() {', ouverture), start = page.slice(d, page.indexOf('  function show() {', d));
    assert.equal((start.match(/drawSkip\(\);/g) || []).length, 2);
    assert.ok(page.slice(page.indexOf('  function pulse(t) {', ouverture)).includes('skipVit(t, env, rest);'));
});

test('une ligne dans l\'inventaire, et un vrai bouton sur lui', () => {
    assert.ok(page.includes('data-k="skip"><b>Skip</b><span id="ch-row-skip">'));
    assert.ok(/class="ch-sk-prise" type="button" data-k="skip" aria-label="[^"]+"/.test(bloc));
});

test('les planches ont la taille attendue par le code', () => {
    const taille = nom => {                                          // largeur et hauteur lues dans l'en-tête WebP (VP8)
        const b = fs.readFileSync(path.join(__dirname, 'skip', nom + '.webp'));
        assert.equal(b.toString('latin1', 12, 16), 'VP8 ');
        return [b.readUInt16LE(26) & 0x3fff, b.readUInt16LE(28) & 0x3fff];
    };
    assert.deepEqual(taille('corps'), [SKIP.corps.l + SKIP.aur.l, SKIP.corps.h * SKIP.couches.length]);
    assert.deepEqual(taille('tete'), [SKIP.tete.l * SKIP.cols, SKIP.tete.h * SKIP.rangs * (SKIP.couches.length + 1)]);
});

test('il tourne la tête du bon côté', () => {
    const demi = 960, [gauche] = skipVers({ x: -700, y: 90, z: 40 }, demi), [face] = skipVers({ x: 0, y: 540, z: 900 }, demi), [droite] = skipVers({ x: 870, y: 100, z: 40 }, demi);
    assert.ok(gauche < face && face < droite, [gauche, face, droite].join(' '));
    const haut = skipVers({ x: 0, y: 600, z: 900 }, demi)[1], bas = skipVers({ x: 800, y: 60, z: 40 }, demi)[1];
    assert.ok(haut < bas, 'Phospho est petit : il baisse la tête');
    for (const p of [{ x: -5000, y: -900, z: -450 }, { x: 5000, y: 4000, z: 900 }, { x: demi, y: 0, z: -690 }]) {
        const [c, r] = skipVers(p, demi);
        assert.ok(c >= 0 && c <= SKIP.cols - 1 && r >= 0 && r <= SKIP.rangs - 1);
    }
});

test('Phospho posé à côté de lui : il le regarde, de chaque côté', () => {
    const carre = (x, y) => ({ left: x, right: x + 120, top: y, bottom: y + 154, width: 120, height: 154 });
    const col = (x, y) => skipVers(skipSol(carre(x, y), 1920, 1080, false), 960)[0];
    assert.ok(col(1620, 800) > 11, 'à sa gauche, donc à droite de l\'écran');
    assert.ok(col(1180, 800) < 4, 'de l\'autre côté');
    const lit = skipSol(carre(160, 700), 1920, 1080, true);
    assert.ok(Math.abs(lit.z + 450) < 2 && lit.x < -1000, 'dans son lit, au fond à gauche');
});

test('la tête va à sa cible une case à la fois, puis s\'arrête', () => {
    let ici = [0, 3], pas = 0;
    const la = [9.3, .2];
    for (; pas < 50; pas++) { const n = skipPas(ici, la); if (n[0] === ici[0] && n[1] === ici[1]) break; assert.ok(Math.abs(n[0] - ici[0]) <= 1 && Math.abs(n[1] - ici[1]) <= 1); ici = n; }
    assert.ok(pas < 15);
    assert.deepEqual([...ici], [9, 0]);
    assert.deepEqual([...skipPas([9, 0], [9.6, .5])], [9, 0], 'Phospho qui danse sur place ne le fait pas trembler');
});

test('son cœur : deux coups puis du repos', () => {
    assert.ok(skipBat(.12) > .95 && skipBat(.32) > .6 && skipBat(.22) < .3 && skipBat(.8) < .01);
});

test('la couleur vient du thème, le métal reste gris', () => {
    const rose = skipTeinte('#ff52b8');
    assert.ok(Math.abs(Math.max(...rose) - 1) < 1e-9 && rose[0] > rose[2] && rose[2] > rose[1]);
    assert.ok(skipTeinte('n\'importe quoi')[1] > .99, 'couleur illisible : vert');
    const u = v => Uint8Array.of(v), gris = skipPeindre({ metal: u(150), piece: u(0), feu: u(0), forme: u(255) }, rose, 1, new Uint8ClampedArray(4));
    assert.ok(gris[0] === gris[1] && gris[1] === gris[2] && gris[3] === 255);
    const feu = skipPeindre({ metal: u(60), piece: u(0), feu: u(200), forme: u(255) }, rose, .34, new Uint8ClampedArray(4));
    assert.ok(feu[0] > feu[1], 'le feu le colore');
    assert.equal(skipLumiere(u(0), rose, new Uint8ClampedArray(4))[3], 0, 'pas de lumière : transparent');
    const fort = skipLumiere(u(255), rose, new Uint8ClampedArray(4));
    assert.ok(fort[3] === 255 && fort[1] > 180, 'au plus fort : presque blanc');
});

test('rien de ce qui casse la pièce en 3D, et les mouvements réduits sont respectés', () => {
    const style = page.slice(page.indexOf('/* Skip, le copain de Phospho'), page.indexOf('</style>', page.indexOf('/* Skip, le copain de Phospho')));
    assert.ok(!/mix-blend-mode|filter:/.test(style));
    assert.ok(style.includes('prefers-reduced-motion'));
    assert.ok(!/#[0-9a-f]{6}/i.test(style), 'aucune couleur en dur');
    assert.ok(bloc.includes('still.matches'));
});

test('le serveur : les images, et le clic seulement depuis le PC', () => {
    const py = fs.readFileSync(path.join(__dirname, 'control_server.py'), 'utf8');
    assert.ok(py.includes('p.startswith("/skip/") and p.endswith(".webp")'));
    const route = py.slice(py.indexOf('if parts == ["api", "skip", "suivant"]:'));
    assert.ok(route.slice(0, 400).includes('self._local_panel_post()'));
    assert.ok(bloc.includes("fetch('/api/skip/suivant', { method: 'POST'"));
});
