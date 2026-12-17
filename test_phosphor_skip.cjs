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
vm.runInNewContext(bloc.slice(0, bloc.indexOf('  const skEl = ')) + '\nthis.s = { SKIP, skipVers, skipNuque, skipSol, skipPas, skipBat, skipTeinte, skipPeindre, skipLumiere, skipContre, skipSansCou, skipPouls, skipCoeurDe, skipHaloDe };', ctx);
const { SKIP, skipVers, skipNuque, skipSol, skipPas, skipBat, skipTeinte, skipPeindre, skipLumiere, skipContre } = ctx.s;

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

test('pas de torticolis : il tourne la tête de 25° au plus, de chaque côté', () => {
    const cols = Array.from({ length: 14 }, (_, c) => skipNuque([c, 2])[0]);
    assert.ok(cols.every((v, c) => v > 2.5 && v < 9.5 && (!c || v > cols[c - 1])), cols.join(' '));
    assert.ok(Math.abs(cols[6] - 6) < .01 && Math.abs(cols[7] - 7) < .1, 'de face, rien ne change');
    assert.equal(skipNuque([13, 2])[1], 2);
    for (const depart of [0, 13]) for (const cible of [0, 13]) {       // la case où il s'arrête vraiment
        let ici = [depart, 1];
        for (let i = 0; i < 30; i++) ici = skipPas(ici, skipNuque([cible, 1]));
        assert.ok(ici[0] >= 3 && ici[0] <= 9, `${depart} vers ${cible} : ${ici[0]}`);
    }
    assert.ok(bloc.includes('skipNuque(skipCible(t))') && page.includes('K.nuque(cible(now))'), 'dans la chambre et sur le dashboard');
});

test('la tête va à sa cible une case à la fois, puis s\'arrête', () => {
    let ici = [0, 3], pas = 0;
    const la = [9.3, .2];
    for (; pas < 50; pas++) { const n = skipPas(ici, la); if (n[0] === ici[0] && n[1] === ici[1]) break; assert.ok(Math.abs(n[0] - ici[0]) <= 1 && Math.abs(n[1] - ici[1]) <= 1); ici = n; }
    assert.ok(pas < 15);
    assert.deepEqual([...ici], [9, 0]);
    assert.deepEqual([...skipPas([9, 0], [9.6, .5])], [9, 0], 'Phospho qui danse sur place ne le fait pas trembler');
});

test('Phospho posé tout près : gêné quand tu le lâches, pas pendant que tu le tiens', () => {
    const d = bloc.indexOf('  function skipProche(now) {'), f = bloc.slice(d, bloc.indexOf('  function skipPresente(now) {', d));
    const loin = { left: 100, right: 220, top: 700, bottom: 854, width: 120, height: 154 }, pres = { ...loin, left: 1420, right: 1540 };
    const c = { Math, ici: loin, tenu: false, vus: [], skPres: false, skDit: false, skRougi: -1e9, skOeil: 'toi', skProchain: 0, skG: { etat: 'calme' }, skDort: () => false };
    c.skPhospho = () => c.ici;
    c.skEl = { getBoundingClientRect: () => ({ left: 1343, right: 1609, top: 413, bottom: 904, width: 266, height: 491 }) };
    c.$ = () => ({ classList: { contains: k => k === 'drag' && c.tenu } });
    c.window = { phospho: { react: (...a) => c.vus.push(a[0]) } };
    vm.runInNewContext(f + '\nthis.proche = skipProche;', c);
    c.proche(0); assert.equal(c.vus.length, 0);
    c.tenu = true; c.ici = pres; c.proche(250); c.proche(500);
    assert.equal(c.vus.length, 0, 'tenu : il attend');
    assert.equal(c.skPres, true, 'mais le cœur de Skip bat déjà plus vite');
    c.tenu = false; c.proche(750);
    assert.deepEqual([...c.vus], ['gene']); assert.equal(c.skOeil, null, 'Skip le regarde');
    c.proche(1000); c.proche(9000); assert.equal(c.vus.length, 1, 'une seule fois tant qu\'il reste là');
    c.ici = loin; c.proche(9250); c.ici = pres; c.proche(9500); assert.equal(c.vus.length, 2, 'reposé plus tard : encore');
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
    const fort = skipLumiere(u(255), rose, new Uint8ClampedArray(4), .8);
    assert.ok(fort[3] === 255 && fort[1] > 180, 'ses yeux, au plus fort : presque blancs');
});

test('son éclairage : le bas dans l\'ombre, le contre-jour en haut seulement, l\'auréole comme avant', () => {
    const l = 40, h = 40, plein = v => new Uint8Array(l * h).fill(v), T = skipTeinte('#2bff88');
    const peint = y => skipPeindre({ metal: plein(120), piece: plein(120), feu: plein(0), lum: plein(0), forme: plein(255) }, T, .1, new Uint8ClampedArray(l * h * 4), { x: 0, y, l, h });
    const milieu = (20 * l + 20) * 4;
    assert.ok(peint(100)[milieu + 1] > peint(700)[milieu + 1] * 1.5, 'le torse est plus clair que les pieds');
    const forme = plein(0);
    for (let j = 12; j < h; j++) for (let i = 0; i < l; i++) forme[j * l + i] = 255;
    const haut = skipContre(forme, { x: 0, y: 60, l, h }), bas = skipContre(forme, { x: 0, y: 600, l, h });
    assert.ok(haut[12 * l + 20] > .4 && haut[25 * l + 20] === 0 && haut[5 * l + 20] === 0, 'sur le bord, pas dedans ni dehors');
    assert.ok(bas.every(v => v === 0), 'rien sur les jambes');
    const u = v => Uint8Array.of(v), o = skipPeindre({ metal: u(0), piece: u(150), feu: u(0), forme: u(255) }, T, 1.2, new Uint8ClampedArray(4));
    assert.ok(o[1] > o[0] + 20, 'sans sa place : la teinte d\'origine');
});

test('le coup de noir : sur une coupure et juste avant un drop, seulement si le morceau est calé', () => {
    const c = {}, d = bloc.indexOf('  function skipCoupure(');
    vm.runInNewContext(bloc.slice(d, bloc.indexOf('  function skipNoir(', d)) + '\nthis.f = skipCoupure;', c);
    const m = { ok: true, s: 60, tempo: 120, coupure: null, drop_dans: null };
    assert.equal(c.f(null, 0), false);
    assert.equal(c.f(m, 0), false);
    assert.equal(c.f({ ...m, coupure: [59, 61] }, .5), true);
    assert.equal(c.f({ ...m, coupure: [59, 61] }, 1.1), false, 'finie : il se rallume sans attendre le message suivant');
    assert.equal(c.f({ ...m, drop_dans: 4 }, 0), false);
    assert.equal(c.f({ ...m, drop_dans: .6 }, .2), true, 'dernier temps');
    assert.equal(c.f({ ...m, drop_dans: .1 }, .2), false, 'le drop est passé');
    assert.equal(c.f({ ...m, coupure: [0, 999] }, 2), false, 'plus de nouvelles : lumières normales');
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

test('sa voix : le son vient du serveur, jamais d\'une balise audio, et seulement sur le PC', () => {
    const voix = bloc.slice(bloc.indexOf('  // ── La voix de Skip'));
    assert.ok(voix.length > 500 && !/<audio|new Audio\(/.test(voix.replace(/\/\/.*/g, '')));
    assert.ok(voix.includes("fetch('/skip/voix/' + d.id + '.ogg')") && voix.includes('SK_ICI'));
    assert.ok(page.includes("'etape', 'skip_dit', 'skip_tais'"), 'les évènements arrivent par le SSE');
});

test('sa voix : le cœur et les yeux suivent le son, puis il se tait', async () => {
    const voix = bloc.slice(bloc.indexOf('  // ── La voix de Skip'), bloc.indexOf("  window.addEventListener('boxscreen:skip_dit'"));
    let force = .3, demandes = [], source = null;
    const noeud = () => ({ connect() {}, gain: { value: 1, setValueAtTime() {}, linearRampToValueAtTime() {} } });
    class AudioContext {
        constructor() { this.state = 'running'; this.currentTime = 0; this.destination = {}; }
        decodeAudioData() { return Promise.resolve({ duration: 2 }); }
        createAnalyser() { return { ...noeud(), getFloatTimeDomainData: t => t.fill(force) }; }
        createGain() { return noeud(); }
        createBufferSource() { return (source = { ...noeud(), start() {}, stop() {} }); }
    }
    const c = { location: { hostname: '127.0.0.1' }, AudioContext, Float32Array, Math, console, Error,
                fetch: u => { demandes.push(u); return Promise.resolve({ ok: true, arrayBuffer: () => Promise.resolve(null) }); } };
    vm.runInNewContext(voix + '\nthis.v = { skipDit, skipParle, skipSeTait };', c);
    assert.equal(c.v.skipParle(), null);
    await c.v.skipDit({ id: '../../secret-1' });
    assert.deepEqual(demandes, []);
    await c.v.skipDit({ id: 'abcdefghijk-12' });
    assert.deepEqual(demandes, ['/skip/voix/abcdefghijk-12.ogg']);
    for (let i = 0; i < 12; i++) c.v.skipParle();
    assert.ok(c.v.skipParle() > .9);
    force = 0;
    assert.ok(c.v.skipParle() > .5, 'redescend doucement');
    source.onended();
    assert.equal(c.v.skipParle(), null);
    await c.v.skipDit({ id: 'abcdefghijk-12' });
    c.v.skipSeTait();
    assert.equal(c.v.skipParle(), null);
});

test('le câble du cou du corps est effacé sous le menton, le bas du cou et le reste ne changent pas', () => {
    const l = SKIP.corps.l, lum = new Uint8Array(l * 100).fill(30);
    for (let y = 0; y < 100; y++) for (let x = 207; x < 214; x++) lum[y * l + x] = 255;
    const o = ctx.s.skipSansCou(lum, l);
    for (let y = 0; y < 50; y++) for (let x = 0; x < l; x++) assert.equal(o[y * l + x], 30);
    for (let y = 62; y < 100; y++) assert.equal(o[y * l + 210], 255);
    assert.equal(lum[210], 255, "l'original n'est pas touché");
    assert.ok(bloc.includes('pl.corps.lum = skipSansCou(') && page.includes('o.corps.lum = K.sansCou('), 'dans la chambre et sur le dashboard');
});

test('son cœur : pas de reflet fixe sur une lumière, et il ne devient pas gris quand il baisse', () => {
    const u = v => Uint8Array.of(v), b = { x: 0, y: 0, l: 1, h: 1 }, T = skipTeinte('#b060ff');
    const peint = lum => skipPeindre({ metal: u(150), piece: u(90), feu: u(200), lum: u(lum), forme: u(255), contre: [0] }, T, .1, new Uint8ClampedArray(4), b)[0];
    assert.ok(peint(0) > 60 && peint(200) < peint(0) / 2.5, `le métal brille, le verre du cœur reste sombre dessous : ${peint(0)}, ${peint(200)}`);
    const coeur = skipLumiere(u(255), T, new Uint8ClampedArray(4)), oeil = skipLumiere(u(255), T, new Uint8ClampedArray(4), .8);
    assert.ok(coeur[2] - coeur[1] > 90 && oeil[2] - oeil[1] < 50, 'le cœur garde la couleur du thème, les yeux restent blancs au centre');
});

test('son cœur en musique : il claque sur chaque coup et retombe, même avec une basse continue', () => {
    const { skipPouls, skipCoeurDe, skipHaloDe } = ctx.s, e = { moy: 0, coup: 0 }, vus = [];
    // un coup tous les 0,5 s par-dessus une basse à 0,55, reçu 30 fois par seconde, dessiné 60 fois
    for (let i = 0; i < 600; i++) { const t = Math.floor(i / 2) / 30 % .5, v = skipCoeurDe(skipPouls(e, Math.max(.55, Math.exp(-t / .09)), 1 / 60)); if (i > 300) vus.push(v); }
    assert.ok(Math.max(...vus) > .85 && Math.min(...vus) < .45, `${Math.min(...vus)} à ${Math.max(...vus)}`);
    for (let i = 0; i < 300; i++) skipPouls(e, 0, 1 / 60);
    assert.ok(skipPouls(e, 1, 1 / 60) > .9, 'plein feu dès la première image');
    assert.ok(skipHaloDe(1, 1) <= 1 && skipHaloDe(1, 1) > skipHaloDe(1, 0) + .3, 'le halo éclate sur le coup');
});
