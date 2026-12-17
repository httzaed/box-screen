// Skip sur le dashboard (ui/tableau/skip_tableau.js et .css) : la colonne du boîtier coupée en deux.
// Lancer : node --test test_phosphor_skip_tableau.cjs
const assert = require('node:assert/strict');
const test = require('node:test');
const vm = require('node:vm');

const page = require('./ui_assemble.cjs').page();   // la page du dashboard, assemblée depuis ui/
const debut = page.indexOf('/* Skip sur le dashboard, panneau 05'), bloc = page.slice(debut, page.indexOf('</script>', debut));

// Le script sur un faux panneau : on ne prend que ses calculs
const el = () => ({ querySelector: el, querySelectorAll: () => Array.from({ length: 10 }, el), addEventListener() {}, classList: { toggle() {}, add() {} }, style: {}, setAttribute() {} });
const fen = { addEventListener() {} };
vm.runInNewContext(bloc, { window: fen, document: { getElementById: () => el(), hidden: true }, matchMedia: () => ({ matches: false }), Math, setInterval() {}, fetch: () => Promise.reject(new Error()), performance: { now: () => 0 } });
const { vise, arc, part } = fen.skipTableau.calcul;
const A = { x: 128.2, y: 124.9, ux: 88.02, uy: .11, vx: 0, vy: -78.2 };   // SKIP_ANNEAU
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
    const a = arc(A, 0, .25, 1).points, premier = a[0], dernier = a[a.length - 1];
    assert.ok(Math.abs(premier[0] - 128.2) < .01 && premier[1] < 124.9);
    assert.ok(dernier[0] > 200 && Math.abs(dernier[1] - 124.9) < .2);
});

test('où en est le morceau : de 0 à 1, et 0 sans durée', () => {
    assert.equal(part(30, 120), .25); assert.equal(part(500, 120), 1); assert.equal(part(30, 0), 0);
});

test('le boîtier : pas de texte « glisser », tourner à la souris et zoomer à la molette', () => {
    assert.ok(!page.includes('Glisser pour tourner'));
    for (const ev of ['pointerdown', 'wheel', 'dblclick']) assert.ok(page.includes(`pc3dwrap.addEventListener('${ev}'`), ev);
});

// ── Ses mouvements : prêtés par la chambre ──
const bout = (a, b) => { const i = page.indexOf(a); assert.ok(i > 0, a); return page.slice(i, page.indexOf(b, i)); };

test('tout ce que le tableau prend dans window.chambre.skip existe dans la chambre', () => {
    const prete = bout('  const skipCalcul = {', '};') + bout('  Object.assign(skipCalcul, {', '});');
    const pris = new Set([...bloc.matchAll(/\bK\.([A-Za-z_]+)/g)].map(m => m[1]));
    assert.ok(pris.size > 20);
    for (const nom of pris) assert.ok(new RegExp('[{,\\s]' + nom + '\\s*[,:}]').test(prete + '}'), nom);
});

test('rien n\'est recopié : ni le rythme, ni les zones, ni la suite de la danse', () => {
    for (const mot of ['RIPPLE', 'TETE: [[', '.ecarts', "'finit'", 'fromCharCode', 'SKF', 'RAMPE', 'Math.acos']) assert.ok(!bloc.includes(mot), mot);
});

test('la page a ses toiles : l\'auréole, ses traits, le corps, et la scène de la danse', () => {
    const p = bout('<div class="sk-souffle">', '</section>');
    assert.equal((p.match(/<canvas/g) || []).length, 11);
    assert.ok(p.includes('class="sk-danse" hidden') && p.includes('class="sk-choc"') && p.includes('<div class="sk-fiche"><i></i><canvas></canvas><b></b></div>'));
});

test('la danse : il entre, danse en rythme, finit son pas quand la musique s\'arrête, et revient', () => {
    const c = { Math, String, parseInt, document: {}, fetch: () => Promise.resolve({ ok: false }) };
    vm.runInNewContext('const skDoux = p => p < 0 ? 0 : p > 1 ? 1 : p * p * (3 - 2 * p);\n' + bout('  const SKD = {', '  const skScene = ')
        + '\nthis.d = { SKD, skDanseEntre, skDanseDebut, skDanseSuite };', c);
    const { SKD, skDanseEntre, skDanseDebut, skDanseSuite } = c.d, D = { etat: '', t: 0, f: 0, b: 0, pas: 0 };
    assert.ok(!skDanseEntre(6.9) && skDanseEntre(7.1));
    skDanseDebut(D, 7);
    let t = 1000, vus = new Set(), i;
    for (let b = 7; b < 16; b += .04, t += 20) { i = skDanseSuite(D, t, b, true); assert.ok(i >= 0 && i < SKD.n + SKD.entree); vus.add(i); }
    assert.equal(vus.size, SKD.n + SKD.entree, 'toutes les images servent');
    assert.equal(D.etat, 'danse'); assert.equal(D.pas, 1);
    for (let n = 0; n < 400 && i !== -1; n++, t += 16) i = skDanseSuite(D, t, null, false);
    assert.equal(i, -1); assert.ok(D.pas < .01);
});

test('le fichier inspecté : le même hologramme que la chambre, et il s\'arrête pour le montrer', () => {
    assert.ok(bout('  function skHolo(', '  function skipFicheTour').includes('F.dit = ') && page.includes('const skF = skHolo('));
    assert.ok(bloc.includes('K.holo(') && bloc.includes("louche' : d.fin"));
    assert.ok(/const occupe = \(\) => garde\.etat !== 'calme' \|\| tient\(\)/.test(bloc), 'ni pied, ni danse, ni coucou pendant ce temps');
    assert.ok(bloc.includes("/^[a-z0-9]{1,7}$/.test(d.objet || '')"), 'une extension, jamais un nom de fichier');
});

test('il chante : son cœur et ses yeux suivent sa voix, il te regarde, et pas de coup de noir', () => {
    assert.ok(bloc.includes('const voix = K.parle();') && bloc.includes('.35 + .65 * voix') && bloc.includes('.45 + .55 * voix'));
    assert.ok(/const b = .*voix === null && K\.coupure\(/.test(bloc));
    assert.ok(!bloc.includes('/skip/voix/'), 'le son n\'est joué qu\'une fois, par la chambre');
});

test('fluidité : le boîtier est dessiné sur des toiles, jamais en HTML refait sans arrêt', () => {
    const b = bout('const casePreview = {', 'requestAnimationFrame(render);\r\n})();');
    assert.ok(!b.includes('innerHTML') && b.includes('new OffscreenCanvas('));
    assert.ok(!/cx\.font\s*=/.test(b), 'pas de police choisie sur une toile de la page');
    assert.ok(page.includes("Object.defineProperty(Node.prototype, 'textContent'"), 'réécrire le même texte ne coûte rien');
});
