// Le labo (Ctrl+Alt+L) : une deuxième pièce, copie de la chambre, vide pour l'instant (dossier ui/labo/).
// Vérifie : la pièce est vide et 3 fois plus longue que la chambre, elle s'ouvre et se ferme, ses touches,
// l'éclairage blanc à lumière bleue (touche E), les cabines de création (dessin, couleurs, cycle), les deux styles
// (touche X : normal ou pixels, avec un quadrillage fixe en pixels), le mobilier (mêmes meubles dans les deux styles),
// et le raccourci global du launcher.
// Lancer : node --test test_phosphor_labo.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const page = require('./ui_assemble.cjs').page();   // la page du dashboard, assemblée depuis ui/
const start = page.indexOf('<!-- ── Le labo (Ctrl+Alt+L)');
const end = page.indexOf('<!-- ── La chambre de Phospho (touche R)');
assert.ok(start > 0 && end > start, 'le bloc du labo doit rester dans la page, juste avant la chambre (ses touches passent en premier)');
const bloc = page.slice(start, end);
const html = bloc.slice(bloc.indexOf('<div id="labo"'), bloc.indexOf('<script>'));
const source = bloc.slice(bloc.indexOf('<script>') + 8, bloc.lastIndexOf('</script>'));
const style = bloc.slice(bloc.indexOf('<style>'), bloc.indexOf('</style>'));
const piece = html.slice(html.indexOf('id="lb-world"'), html.indexOf('<h2 id="lb-title"'));   // les cinq faces, sans les boutons autour

// Une fausse page, juste assez pour faire tourner le script du labo. Animations coupées : tout est immédiat.
function labo({ chambre = false, generique = false, memoire = {}, ecran = null } = {}) {
    const classes = new Set(), touches = [];
    const el = () => {
        const noms = new Set(), attrs = {}, ecoutes = {};
        const enfants = [];
        return { hidden: true, style: { setProperty(k, v) { this[k] = v; } }, noms, attrs, enfants, querySelectorAll: () => [], querySelector: () => el(), append: e => { enfants.push(e); }, prepend: e => { enfants.unshift(e); },
            // Une fausse toile : elle accepte tous les tracés, et compte les effacements (un par nouveau dessin)
            getContext() { this.ctx = this.ctx || new Proxy({ efface: 0, createImageData: (w, h) => ({ data: new Uint8ClampedArray(w * h * 4) }), putImageData() {} },
                { get: (o, k) => (k in o ? o[k] : k === 'clearRect' ? () => { o.efface++; } : () => {}), set: () => true }); return this.ctx; },
            animate: () => ({ cancel() {}, finished: Promise.resolve() }),
            classList: { toggle: (c, on) => { on ? noms.add(c) : noms.delete(c); }, add: c => { noms.add(c); } }, setAttribute: (k, v) => { attrs[k] = v; },
            addEventListener: (type, fn) => { ecoutes[type] = fn; }, clic() { ecoutes.click(); }, blur() {} };
    };
    const root = el(), bouton = el(), boutonStyle = el(), monde = el(), minuteurs = new Set();
    const fenetre = {
        addEventListener: (type, fn) => { if (type === 'keydown') touches.push(fn); },
        chambre: { open: chambre, fermee: 0, hide() { this.fermee++; this.open = false; } },
        generique: { open: generique },
    };
    if (ecran) { fenetre.innerHeight = ecran[0]; fenetre.devicePixelRatio = ecran[1]; }   // hauteur de la fenêtre, points d'écran par point de page
    const contexte = {
        window: fenetre, state: {},
        document: {
            getElementById: id => (id === 'labo' ? root : id === 'lb-nom' ? { hidden: true, children: [{}, {}, {}] } : id === 'lb-light-btn' ? bouton : id === 'lb-style-btn' ? boutonStyle : id === 'lb-world' ? monde : el()),
            createElement: () => el(), querySelector: () => null,
            body: { classList: { add: c => classes.add(c), remove: c => classes.delete(c), contains: c => classes.has(c) } },
        },
        matchMedia: () => ({ matches: true }),
        localStorage: { getItem: k => (k in memoire ? memoire[k] : null), setItem: (k, v) => { memoire[k] = String(v); } },
        requestAnimationFrame: () => 1, cancelAnimationFrame() {}, setTimeout,
        setInterval: () => { const id = minuteurs.size + 1; minuteurs.add(id); return id; }, clearInterval: id => { minuteurs.delete(id); },
        performance: { now: () => 5000 },
        getComputedStyle: () => ({ getPropertyValue: v => ({ '--void': '#010302', '--sig': '#2bff88', '--ink': '#eafff2', '--fog': ' #010302', '--sunken': '#020b06', '--screen': '#010503',
            '--l2': '#1d4a31', '--l3': '#2b6b47', '--ml': '#4fc486', '--mm': '#1d7347' })[v] }),
    };
    vm.runInNewContext(source, contexte);
    assert.equal(touches.length, 1, 'le labo écoute le clavier une seule fois');
    // Appuie sur une touche. Rend ce que le labo en a fait.
    const touche = (key, code, mods = {}) => {
        const e = { key, code, ctrlKey: false, altKey: false, metaKey: false, repeat: false, target: {}, ...mods, garde: false, arret: false,
            preventDefault() { this.garde = true; }, stopImmediatePropagation() { this.arret = true; } };
        touches[0](e);
        return e;
    };
    return { api: fenetre.labo, root, bouton, boutonStyle, monde, minuteurs, memoire, classes, fenetre, touche, ctrlAltL: () => touche('l', 'KeyL', { ctrlKey: true, altKey: true }) };
}

test('la pièce : cinq faces, aucun meuble dans le HTML (les cabines sont posées par le script), rien de la chambre', () => {
    for (const face of ['lb-back', 'lb-wl', 'lb-wr', 'lb-wc', 'lb-wf']) assert.equal((piece.match(new RegExp(`class="lb-face[^"]* ${face}"`, 'g')) || []).length, 1, face);
    for (const interdit of ['<button', '<canvas', '<svg', '<img']) assert.ok(!piece.includes(interdit), `la pièce ne doit pas contenir « ${interdit} »`);
    for (const interdit of ['ch-', 'chambre']) assert.ok(!html.includes(interdit), `le labo ne doit pas contenir « ${interdit} »`);
    assert.ok(!/#chambre|\.ch-/.test(style), 'le style du labo ne touche pas à la chambre');
});

test('le labo est 3 fois plus long que la chambre', () => {
    const chambre = Number(page.match(/#chambre \.ch-wl\{[^}]*width:(\d+)px/)[1]);
    const long = Number(style.match(/#labo\{[^}]*--len:(\d+)px/)[1]);
    assert.equal(long, chambre * 3);
    // Les murs de côté, le sol et le plafond prennent cette longueur, et le mur du fond recule d'autant.
    // Chaque face est dessinée en plus petit (zoom, taille en % multipliée par --zf) : voir le test de la mémoire graphique.
    for (const regle of ['.lb-wl{left:0;top:0;width:var(--len);height:calc(100% * var(--zf))', '.lb-wr{right:0;top:0;width:var(--len);height:calc(100% * var(--zf))',
        '.lb-wc{left:0;top:0;width:calc(100% * var(--zf));height:var(--len)', '.lb-wf{left:0;bottom:0;width:calc(100% * var(--zf));height:var(--len)',
        '.lb-back{left:0;top:0;width:calc(50% * var(--zf));height:calc(50% * var(--zf))'])
        assert.ok(style.includes('#labo ' + regle), regle);
    assert.ok(style.includes('translateZ(calc((500px - var(--len)) * 2 / var(--zf)))'), 'le mur du fond est au bout de la pièce');
});

test('E allume le labo blanc à lumière bleue, puis revient au thème', () => {
    const l = labo();
    assert.ok(!l.touche('e', 'KeyE').arret && !l.api.blanc, 'labo fermé : E ne fait rien');
    l.api.show();
    assert.ok(l.touche('e', 'KeyE').arret);
    assert.equal(l.api.blanc, true);
    assert.ok(l.root.noms.has('lb-blanc'), 'la classe lb-blanc porte les couleurs');
    assert.ok(l.bouton.noms.has('lb-sel') && l.bouton.attrs['aria-pressed'] === 'true', 'le bouton E est allumé');
    assert.equal(l.memoire['labo-blanc'], '1');
    l.touche('e', 'KeyE');
    assert.equal(l.api.blanc, false);
    assert.ok(!l.root.noms.has('lb-blanc') && !l.bouton.noms.has('lb-sel'));
    assert.equal(l.memoire['labo-blanc'], '0');
    assert.ok(!l.touche('e', 'KeyE', { ctrlKey: true }).arret && !l.api.blanc, 'Ctrl+E ne fait rien');
});

test('le bouton E fait la même chose, et le choix est retrouvé au chargement', () => {
    const l = labo();
    l.bouton.clic();
    assert.equal(l.api.blanc, true);
    const suivant = labo({ memoire: l.memoire });
    assert.equal(suivant.api.blanc, true);
    assert.ok(suivant.root.noms.has('lb-blanc'));
    assert.equal(labo().api.blanc, false, 'sans choix gardé : le thème du dashboard');
});

test('le blanc et le bleu tiennent aussi en mode Valorant (le rouge ne reprend pas la main)', () => {
    const regle = style.match(/#labo\.lb-blanc,body\.valo #labo\.lb-blanc\{([^}]*)\}/);
    assert.ok(regle, 'la règle du labo blanc couvre body.valo');
    assert.ok(regle[1].includes('--sig:#2b8cff') && regle[1].includes('--sr:43,140,255'), 'lumière bleue');
    assert.ok(style.indexOf('#labo.lb-blanc,') > style.indexOf('body.valo #labo{'), 'elle est écrite après les couleurs du thème');
});

test('le labo a ses propres identifiants (aucun doublon dans la page)', () => {
    for (const id of ['labo', 'lb-world', 'lb-warp', 'lb-title']) assert.equal(page.split(`id="${id}"`).length - 1, 1, id);
});

test('Ctrl+Alt+L ouvre le labo, puis le referme', () => {
    const l = labo();
    assert.equal(l.api.open, false);
    const e = l.ctrlAltL();
    assert.ok(e.garde && e.arret, 'la touche ne va pas plus loin');
    assert.equal(l.api.open, true);
    assert.equal(l.root.hidden, false);
    assert.ok(l.classes.has('labo-open'), 'le dashboard est caché derrière');
    l.ctrlAltL();
    assert.equal(l.api.open, false);
    assert.equal(l.root.hidden, true);
    assert.ok(!l.classes.has('labo-open'));
});

test('L tout seul, Ctrl+L et Ctrl+Maj+L ne font rien (L reste aux paroles en Valorant)', () => {
    const l = labo();
    for (const mods of [{}, { ctrlKey: true }, { altKey: true }, { ctrlKey: true, altKey: true, repeat: true }, { ctrlKey: true, altKey: true, metaKey: true }]) {
        const e = l.touche('l', 'KeyL', mods);
        assert.ok(!e.arret && !l.api.open, JSON.stringify(mods));
    }
});

test('Échap ferme le labo, et ne fait rien quand il est fermé', () => {
    const l = labo();
    assert.ok(!l.touche('Escape', 'Escape').arret, 'fermé : Échap passe aux autres écrans');
    l.api.show();
    assert.ok(l.touche('Escape', 'Escape').arret);
    assert.equal(l.api.open, false);
});

test('R dans le labo : le labo se ferme et la touche continue vers la chambre', () => {
    const l = labo();
    l.api.show();
    const e = l.touche('r', 'KeyR');
    assert.equal(l.api.open, false);
    assert.ok(!e.arret, 'la chambre doit recevoir la touche R');
    assert.ok(!labo().touche('r', 'KeyR').arret, 'labo fermé : R ne le concerne pas');
});

test('une seule pièce à la fois : ouvrir le labo ferme la chambre', () => {
    const l = labo({ chambre: true });
    l.api.show();
    assert.equal(l.fenetre.chambre.fermee, 1);
    assert.equal(l.api.open, true);
});

test('pendant le générique, le labo ne bouge pas', () => {
    const l = labo({ generique: true });
    l.ctrlAltL();
    l.api.toggle();
    assert.equal(l.api.open, false);
});

test('pas de raccourci pendant qu\'on écrit dans un champ', () => {
    const l = labo();
    l.touche('l', 'KeyL', { ctrlKey: true, altKey: true, target: { closest: () => ({}) } });
    assert.equal(l.api.open, false);
});

test('raccourci global : le launcher prévient la page, qui bascule le labo', () => {
    const launcher = fs.readFileSync(path.join(__dirname, 'launcher.py'), 'utf8');
    assert.ok(launcher.includes('(ctrl_alt, ord("L"), _toggle_labo)'), 'Ctrl+Alt+L est déclaré dans _setup_hotkeys');
    assert.ok(launcher.includes('_sse_broadcast("labo_toggle"'), 'le launcher envoie « labo_toggle »');
    assert.ok(/addEventListener\('labo_toggle',[^]{0,80}window\.labo\.toggle\(\)/.test(page), 'la page écoute « labo_toggle »');
});

test('les autres écrans connaissent le labo (Deathmap, lancement d\'une game, veille des paroles)', () => {
    assert.ok(page.includes('(window.chambre && window.chambre.open) || (window.labo && window.labo.open)'), 'D n\'ouvre pas la Deathmap par-dessus le labo');
    assert.ok(page.includes('if (window.labo && window.labo.open) window.labo.hide();'), 'lancer une game sort du labo');
    assert.ok(page.includes("!document.body.classList.contains('labo-open')"), 'la veille du panneau Paroles se repose');
});

// ── Cabine de création ──
const C = labo().api.cabine;
const compte = (dessin, ...teintes) => dessin.reduce((n, c) => n + (teintes.includes(c) ? 1 : 0), 0);
const SOMBRE = C.TEINTES.indexOf('Phospho sombre'), CLAIR = C.TEINTES.indexOf('Phospho clair'), BLANC = C.TEINTES.indexOf('blanc');

test('cabine : un dessin de 64 x 275 cases, avec seulement des teintes connues', () => {
    assert.equal(C.W, 64); assert.equal(C.H, 275);
    for (const p of [0, .3, 1]) {
        const d = C.dessin(p, 4.2);
        assert.equal(d.length, C.W * C.H);
        assert.ok(d.every(c => c >= 0 && c < C.TEINTES.length));
    }
    assert.deepEqual([...C.dessin(.4, 7)], [...C.dessin(.4, 7)], 'même avancée, même instant : même dessin');
});

test('cabine : Phospho est construit des pieds vers la tête', () => {
    assert.equal(compte(C.dessin(0, 1), SOMBRE, CLAIR), 0, 'au début, rien de plein : seulement son contour en pointillés');
    let avant = 0;
    for (let p = 0; p < .99; p += .05) {
        const n = compte(C.dessin(p, 1), SOMBRE, CLAIR);
        assert.ok(n >= avant, `la matière ne recule pas (p = ${p.toFixed(2)})`);
        avant = n;
    }
    // Une fois fini, ses petites lumières (antenne, voyant, baskets) s'allument : elles ne comptent plus comme matière
    assert.ok(compte(C.dessin(1, 1), SOMBRE, CLAIR) > 650, 'à la fin, il est entier');
    assert.equal(C.balayage(0), 50); assert.equal(C.balayage(1), 0);
    assert.ok(C.balayage(.5) > 20 && C.balayage(.5) < 30, 'à mi-chemin, la ligne est vers la taille');
});

test('cabine : le visage ne s\'allume qu\'une fois Phospho fini, et le cadran change', () => {
    const tete = d => { let n = 0; for (let y = 99 + 46 + 6; y < 99 + 46 + 21; y++) for (let x = 21; x < 43; x++) if (d[y * C.W + x] === BLANC) n++; return n; };
    assert.equal(tete(C.dessin(.97, 1)), 0, 'écran éteint tant que la tête n\'est pas finie');
    assert.ok(tete(C.dessin(1, 1)) >= 20, 'deux yeux et un sourire');
    const cadran = d => [...d.slice((99 + 119 + 9 + 13) * C.W, (99 + 119 + 9 + 18) * C.W)].join('');
    assert.notEqual(cadran(C.dessin(.05, 1)), cadran(C.dessin(.62, 1)), 'le pourcentage suit l\'avancée');
});

test('cabine : les trois éclairages donnent 13 couleurs lisibles', () => {
    const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
    const lum = c => .299 * c[0] + .587 * c[1] + .114 * c[2];
    const MODES = { blanc: ['#dfe6ef', '#2b8cff', '#0b1b2e', true], rouge: ['#08080e', '#ff2b3f', '#faf2f3', false], vert: ['#010302', '#2bff88', '#eafff2', false] };
    for (const [nom, [fond, lumiere, encre, blanc]] of Object.entries(MODES)) {
        const t = C.teintes(hex(fond), hex(lumiere), hex(encre), blanc);
        assert.equal(t.length, C.TEINTES.length, nom);
        assert.equal(t[0], null, 'la teinte 0 reste vide');
        const de = n => t[C.TEINTES.indexOf(n)];
        assert.ok(Math.abs(lum(de('Phospho clair')) - lum(de('liquide'))) > 25, `${nom} : Phospho se détache du liquide`);
        assert.ok(Math.abs(lum(de('contour')) - lum(de('métal'))) > 8, `${nom} : le contour se détache du métal`);
        assert.deepEqual(de('lumière'), hex(lumiere), `${nom} : la lumière est celle de la pièce`);
    }
    const b = C.teintes(hex('#dfe6ef'), hex('#2b8cff'), hex('#0b1b2e'), true), n = C.teintes(hex('#010302'), hex('#2bff88'), hex('#eafff2'), false);
    assert.ok(lum(b[C.TEINTES.indexOf('métal')]) > 180, 'labo blanc : métal clair');
    assert.ok(lum(n[C.TEINTES.indexOf('métal')]) < 80, 'thème sombre : métal sombre');
});

test('cabine : le cycle (création, puis repos fini, puis ça recommence)', () => {
    assert.equal(C.avancee(0, 0), 0);
    assert.ok(Math.abs(C.avancee(C.CREATION / 2, 0) - .5) < 1e-9);
    assert.equal(C.avancee(C.CREATION, 0), 1);
    assert.equal(C.avancee(C.CREATION + C.REPOS - .1, 0), 1, 'fini pendant tout le repos');
    assert.ok(C.avancee(C.CREATION + C.REPOS + 1, 0) < .05, 'puis une nouvelle création');
    assert.equal(C.avancee(0, C.CREATION), 1, 'le décalage avance une cabine dans son cycle');
});

test('cabines : 8 le long de chaque mur de côté, de l\'entrée jusqu\'au fond', () => {
    const places = C.rangees();
    for (const cote of ['left', 'right']) {
        const mur = places.filter(p => p.cote === cote);
        assert.equal(mur.length, 8, cote);
        const z = mur.map(p => p.z);
        assert.ok(z.every((v, i) => i === 0 || z[i - 1] - v >= 300), 'assez de place entre deux cabines');
        assert.ok(Math.max(...z) <= 0, 'la première est entière à l\'écran');
        assert.ok(Math.min(...z) > 500 - C.LONG + 150, 'la dernière ne touche pas le mur du fond');
        assert.ok(Math.min(...z) < 500 - C.LONG * .85, 'la rangée va jusqu\'au fond');
    }
    assert.equal(C.LONG, Number(style.match(/#labo\{[^}]*--len:(\d+)px/)[1]), 'même longueur dans le script et dans le style');
});

test('cabines : chacune en est à une étape différente, et deux voisines ne sont jamais au même point', () => {
    const places = C.rangees(), cycle = C.CREATION + C.REPOS;
    assert.equal(new Set(places.map(p => p.decalage)).size, places.length, 'aucun décalage en double');
    for (const cote of ['left', 'right']) {
        const d = places.filter(p => p.cote === cote).map(p => p.decalage);
        assert.ok(d.every(v => v >= 0 && v < cycle));
        for (let i = 1; i < d.length; i++) {
            const ecart = Math.min(Math.abs(d[i] - d[i - 1]), cycle - Math.abs(d[i] - d[i - 1]));
            assert.ok(ecart >= cycle / 8, `${cote} : les cabines ${i} et ${i + 1} sont à des étapes éloignées`);
        }
    }
});

test('cabines : celles du fond sont estompées comme les murs', () => {
    assert.equal(C.brume(0), 0, 'près de nous : pas de voile');
    assert.ok(Math.abs(C.brume(500 - C.LONG) - .8) < 1e-9, 'contre le mur du fond : le voile entier');
    const z = C.rangees().filter(p => p.cote === 'left').map(p => p.z);
    assert.ok(z.every((v, i) => i === 0 || C.brume(v) >= C.brume(z[i - 1])), 'de plus en plus voilées en s\'éloignant');
    assert.ok(C.brume(z[z.length - 1]) > .6);
    assert.deepEqual(C.voiler([null, [0, 100, 200]], [100, 100, 100], .5), [null, [50, 100, 150]], 'les couleurs glissent vers celle du voile');
    assert.deepEqual(C.voiler([null, [0, 100, 200]], [100, 100, 100], 0), [null, [0, 100, 200]]);
});

test('cabines : posées dans la pièce avec leurs lumières, et dessinées seulement labo ouvert', () => {
    const l = labo();
    const cab = l.monde.enfants.filter(e => e.className === 'lb-cab');
    assert.equal(cab.length, 16);
    const contre = v => v === '3vh' || /^calc\(3vh \/ [\d.]+\)$/.test(v || '');   // les cabines du fond sont dessinées en plus petit
    assert.equal(cab.filter(e => contre(e.style.left)).length, 8, '8 contre le mur gauche');
    assert.equal(cab.filter(e => contre(e.style.right)).length, 8, '8 contre le mur droit');
    assert.equal(l.minuteurs.size, 0, 'labo fermé : aucun dessin en boucle');
    l.api.show();
    assert.equal(l.minuteurs.size, 1);
    l.touche('Escape', 'Escape');
    assert.equal(l.minuteurs.size, 0);
});

// ── Les deux styles : normal (lisse) et pixels ──
const HEX = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
const VERT = { void: HEX('#010302'), sunken: HEX('#020b06'), screen: HEX('#010503'), l2: HEX('#1d4a31'), l3: HEX('#2b6b47'), sig: HEX('#2bff88'), ink: HEX('#eafff2'), ml: HEX('#4fc486'), mm: HEX('#1d7347'), fog: HEX('#010302') };

test('X passe tout le labo en pixels, puis revient au style normal', () => {
    const l = labo();
    assert.equal(l.api.pixels, false, 'sans choix gardé : le style normal');
    assert.ok(!l.touche('x', 'KeyX').arret && !l.api.pixels, 'labo fermé : X ne fait rien');
    l.api.show();
    assert.ok(l.touche('x', 'KeyX').arret);
    assert.equal(l.api.pixels, true);
    assert.ok(l.root.noms.has('lb-pixels'), 'la classe lb-pixels montre l\'image et retire la pièce en 3D');
    assert.ok(l.boutonStyle.noms.has('lb-sel') && l.boutonStyle.attrs['aria-pressed'] === 'true');
    assert.equal(l.memoire['labo-pixels'], '1');
    assert.equal(labo({ memoire: l.memoire }).api.pixels, true, 'le choix est retrouvé au chargement');
    l.boutonStyle.clic();
    assert.equal(l.api.pixels, false);
    assert.equal(l.memoire['labo-pixels'], '0');
    assert.ok(style.includes('#labo.lb-pixels .lb-px{display:block}') && style.includes('#labo.lb-pixels .lb-world{display:none}'));
});

test('les deux styles marchent avec le blanc et le bleu, et se dessinent sans erreur', () => {
    const l = labo();
    l.api.show();
    l.api.setPixels(true); l.api.setBlanc(true); l.api.setPixels(false); l.api.setBlanc(false);
    assert.equal(l.api.open, true);
});

test('style pixels : le quadrillage est fixe (la pièce ne dépend pas du temps)', () => {
    const a = C.fondPixels(272, C.rangees()), b = C.fondPixels(272, C.rangees());
    assert.equal(C.fondPixels.length, 2, 'la pièce se calcule avec sa largeur et ses cabines, sans instant');
    assert.deepEqual([...a.mat], [...b.mat]);
    const debut = source.indexOf('  // ── Style pixels ──'), fin = source.indexOf('  let pxGeo = null');
    assert.ok(debut > 0 && fin > debut);
    assert.ok(!/performance\.now|Date\.now|requestAnimationFrame|animation/.test(source.slice(debut, fin)), 'aucune horloge dans le calcul de la pièce');
    assert.ok(style.includes('#labo.lb-pixels .lb-world{display:none}'), 'la pièce en 3D (et son quadrillage qui défile) est retirée');
});

test('style pixels : la pièce a ses murs, son quadrillage, ses arêtes, ses plinthes et ses rubans', () => {
    const WL = 272, g = C.fondPixels(WL, C.rangees()), n = WL * C.HL;
    assert.equal(g.mat.length, n);
    const part = m => g.mat.reduce((k, v) => k + (v === m ? 1 : 0), 0) / n;
    assert.ok(part(0) > .1 && part(1) > .2, 'des murs');
    assert.ok(part(2) + part(3) > .08 && part(2) + part(3) < .5, 'un quadrillage, sans noyer les murs');
    assert.ok(part(4) > 0 && part(5) > 0 && part(6) > 0, 'arêtes et plinthes');
    const milieu = (C.HL >> 1) * WL + (WL >> 1);
    assert.ok([0, 2].includes(g.mat[milieu]), 'au centre : le mur du fond');
    assert.equal(g.voile[milieu].toFixed(2), '0.70');
    assert.ok(g.ruban.some(v => v) && g.halo.some(v => v > 0), 'rubans de LED et leur halo');
    assert.ok(g.cab.some(v => v > .5), 'la lumière des cabines sur les murs et le sol');
    assert.ok(g.lav.every(v => v >= 0 && v <= .3));
});

test('style pixels : toute l\'image tient dans une petite palette, pour les trois éclairages', () => {
    const g = C.fondPixels(272, C.rangees());
    for (const blanc of [false, true]) {
        const c = C.couleursPixels(VERT, blanc), img = C.peindrePixels(g, c, blanc ? 2.2 : 1, .7, .3);
        assert.equal(img.length, 272 * C.HL * 4);
        const vues = new Set();
        for (let i = 0; i < img.length; i += 4) vues.add(img[i] + ',' + img[i + 1] + ',' + img[i + 2]);
        const palette = new Set(c.pal.map(p => p.join()));
        assert.ok([...vues].every(v => palette.has(v)), 'seulement des couleurs de la palette');
        assert.ok(vues.size >= 6 && palette.size <= 40);
        assert.deepEqual([...img.slice(0, 400)], [...C.peindrePixels(g, c, blanc ? 2.2 : 1, .7, .3).slice(0, 400)], 'même lumière : même image');
    }
    const c = C.couleursPixels(VERT, false), sombre = C.peindrePixels(g, c, 1, .2, .05), clair = C.peindrePixels(g, c, 1, 1, 1);
    const somme = im => im.reduce((k, v) => k + v, 0);
    assert.ok(somme(clair) > somme(sombre), 'les lumières suivent la musique');
});

test('style pixels : les cabines gardent leurs places, la première à sa taille d\'origine', () => {
    const WL = 544, p = C.rangees(), g = p.filter(c => c.cote === 'left'), d = p.filter(c => c.cote === 'right');
    const a = C.placePixels(WL, 'left', g[0].z), b = C.placePixels(WL, 'right', d[0].z);
    assert.deepEqual([a.w, a.h], [C.W, C.H], 'case pour case, sans réduction');
    assert.equal(a.x, WL - b.x - b.w, 'les deux murs sont symétriques');
    const h = g.map(c => C.placePixels(WL, 'left', c.z).h);
    assert.ok(h.every((v, i) => i === 0 || v < h[i - 1]), 'de plus en plus petites vers le fond');
    assert.ok(h[h.length - 1] >= 60, 'la dernière reste visible');
});

test('style pixels : une cabine réduite garde ses grandes formes', () => {
    const d = C.dessin(.5, 2);
    assert.equal(C.reduire(d, C.W, C.H), d, 'même taille : le dessin n\'est pas touché');
    const r = C.reduire(d, 32, 137);
    assert.equal(r.length, 32 * 137);
    assert.ok(r.every(c => c >= 0 && c < C.TEINTES.length));
    const liquide = [6, 7, 8], part = (im, t) => im.reduce((k, v) => k + (t.includes(v) ? 1 : 0), 0) / im.length;
    assert.ok(Math.abs(part(r, liquide) - part(d, liquide)) < .05, 'autant de liquide, en proportion');
    assert.ok(Math.abs(part(r, [0]) - part(d, [0])) < .05, 'autant de vide autour');
});

test('style normal : ce que montre une cabine lisse suit l\'avancée', () => {
    const debut = C.etatLisse(0, 1), milieu = C.etatLisse(.62, 1), fin = C.etatLisse(1, 1);
    assert.deepEqual([debut.texte, milieu.texte, fin.texte], ['00', '62', 'OK']);
    assert.ok(debut.ligne > milieu.ligne && milieu.ligne > fin.ligne, 'la ligne monte');
    assert.deepEqual([debut.voyants, C.etatLisse(.2, 1).voyants, C.etatLisse(.5, 1).voyants, C.etatLisse(.9, 1).voyants, fin.voyants], [0, 1, 2, 3, 3]);
    assert.ok(!milieu.fini && milieu.flotte === 0, 'pendant la création, Phospho ne bouge pas');
    assert.ok(fin.fini && [1, 2, 3, 4].some(t => C.etatLisse(1, t).flotte !== 0), 'fini, il flotte');
    assert.equal(C.etatLisse(.999, 1).texte, '99');
});

test('style normal : le dessin d\'une cabine est fixe, ce qui bouge est sur une toile', () => {
    const a = C.cabineLisse(0), b = C.cabineLisse(1);
    assert.equal(a.split('<svg').length - 1, 2, 'deux dessins fixes : l\'arrière et l\'avant');
    assert.equal(a.split('<canvas class="lb-cv"').length - 1, 1, 'une toile entre les deux');
    assert.ok(a.indexOf('<svg') < a.indexOf('<canvas') && a.indexOf('<canvas') < a.lastIndexOf('<svg'));
    for (const mobile of ['<image', '<text', 'clip-path', 'lb-sc', 'lb-pc', 'lb-vy', 'lb-ph']) assert.ok(!a.includes(mobile), 'rien de mobile dans le dessin : ' + mobile);
    const ids = x => [...x.matchAll(/ id="([^"]+)"/g)].map(m => m[1]);
    assert.ok(ids(a).length >= 5 && ids(a).every(i => !ids(b).includes(i)), 'chaque cabine a ses propres dégradés');
    assert.ok(style.includes('#labo .lb-cv{'));
});

test('style normal : le dessin d\'une cabine n\'est plus jamais modifié (c\'est ce qui la faisait clignoter)', () => {
    const l = labo(), cab = l.monde.enfants.filter(e => e.className === 'lb-cab');
    const html = cab.map(e => e.innerHTML);
    l.api.show();
    assert.deepEqual(cab.map(e => e.innerHTML), html, 'le dessin posé au départ n\'est jamais réécrit');
    l.api.setPixels(true); l.api.setPixels(false); l.api.setBlanc(true); l.api.setBlanc(false);
    assert.deepEqual(cab.map(e => e.innerHTML), html, 'ni en changeant de style, ni en changeant d\'éclairage');
    const debut = source.indexOf('  function majLisse('), fin = source.indexOf('  // Les couleurs de la toile');
    assert.ok(debut > 0 && fin > debut && !/setAttribute|textContent|innerHTML|classList|\.style\./.test(source.slice(debut, fin)), 'la mise à jour ne touche qu\'à la toile');
});

// ── Mobilier ──
const M = labo().api.mobilier;
const NOMS_TEINTES = ['K', 'M1', 'M2', 'M3', 'MH', 'MV', 'G1', 'G2', 'G3', 'F1', 'F2', 'LU', 'WH', 'V'];

test('mobilier : les meubles choisis sont là, chacun à sa place', () => {
    const liste = M.liste(), de = n => liste.filter(m => m.nom === n), cab = C.rangees();
    for (const n of ['console', 'porte', 'table', 'chariot', 'etabli', 'tableau']) assert.equal(de(n).length, 1, n);
    assert.ok(liste.every(m => M.MEUBLES[m.nom]), 'chaque meuble posé a son dessin');
    assert.ok(!liste.some(m => /tapis|portant|etagere/.test(m.nom)), 'pas de tapis roulant, de portant ni d\'étagère (non retenus)');
    // Au fond : la console, et la porte à sa droite, toutes deux contre le mur du fond
    const console_ = de('console')[0], porte = de('porte')[0];
    assert.ok(porte.x > console_.x + M.MEUBLES.console.w, 'la porte est à droite de la console');
    assert.ok(console_.z < 500 - C.LONG + 50 && porte.z === console_.z);
    // Un pupitre par cabine, juste devant elle
    assert.equal(de('pupitre').length, cab.length);
    for (const c of cab) assert.ok(de('pupitre').some(p => p.ancre === c.cote && p.z === c.z + 20), 'pupitre de la cabine ' + c.z);
    // Bouteilles de gaz et arrêts d'urgence : entre deux cabines, jamais au même endroit
    const entre = [...de('gaz'), ...de('arret')];
    assert.ok(de('gaz').length >= 4 && de('arret').length >= 3);
    assert.ok(entre.every(m => cab.every(c => Math.abs(c.z - m.z) > 150)), 'entre les cabines');
    assert.equal(new Set(entre.map(m => m.ancre + m.z)).size, entre.length);
    // L'établi est devant, plus près de nous que toutes les cabines, et plus petit que son dessin
    assert.ok(de('etabli')[0].z > 0 && de('etabli')[0].echelle < 1);
    // La table de montage est au milieu de l'allée, plus loin que le tableau transparent, qui est à mi-chemin
    const table = de('table')[0], tableau = de('tableau')[0];
    assert.equal(table.x + M.MEUBLES.table.w / 2, 0, 'la table est centrée');
    assert.ok(table.z < tableau.z && tableau.z === -700 && table.z > 500 - C.LONG * .6);
    assert.ok(M.MEUBLES.tableau.f.some(f => f[1] === 'V'), 'le tableau est en verre');
});

test('mobilier : un meuble est dessiné une seule fois, et sert aux deux styles', () => {
    for (const [nom, d] of Object.entries(M.MEUBLES).concat([['bras haut', M.brasHaut], ['bras bas', M.brasBas(.5)]])) {
        assert.ok(d.w > 0 && d.h > 0 && d.f.length >= 6, nom);
        assert.ok(d.f.every(f => 'rpcl'.includes(f[0]) && NOMS_TEINTES.includes(f[1])), nom + ' : formes et teintes connues');
        // Style normal : un SVG, une classe de teinte par forme
        const svg = M.meubleSVG(d);
        assert.equal((svg.match(/class="l[ts]-/g) || []).length, d.f.length, nom);
        assert.ok(svg.startsWith('<svg') && svg.includes(`viewBox="0 0 ${d.w} ${d.h}"`) && !svg.includes('NaN'), nom);
        // Style pixels : les mêmes formes, tramées. À deux tailles, l'objet remplit la même part du cadre.
        const grand = M.tramer(d, Math.round(d.w / 2), Math.round(d.h / 2)), petit = M.tramer(d, Math.round(d.w / 5), Math.round(d.h / 5));
        const part = g => g.reduce((k, v) => k + (v ? 1 : 0), 0) / g.length;
        assert.ok(grand.every(c => c >= 0 && c < C.TEINTES.length), nom);
        assert.ok(part(grand) > .03, nom + ' : le dessin n\'est pas vide');
        assert.ok(Math.abs(part(grand) - part(petit)) < .12, nom + ' : même objet en petit');
    }
    for (const t of NOMS_TEINTES) assert.ok(style.includes(`#labo .lt-${t}{`), 'teinte ' + t + ' dans le style normal');
});

test('mobilier : le bras va de cabine en cabine, des deux côtés', () => {
    const cab = C.rangees(), vus = new Set();
    let avant = M.bras(0);
    for (let t = 0; t < 110; t += .1) {
        const b = M.bras(t);
        assert.ok(Math.abs(b.z - avant.z) < 60 && Math.abs(b.ecart - avant.ecart) < .2 && Math.abs(b.pose - avant.pose) < .2, 'pas de saut à t = ' + t.toFixed(1));
        if (b.phase === 0) assert.ok(b.ecart === 0 && b.pose === 0, 'il roule replié, au milieu du rail');
        if (b.pose > 0) assert.equal(b.ecart, 1, 'il ne descend qu\'une fois près de la cabine');
        if (b.phase === 3) { assert.ok(cab.some(c => c.z === b.z && (c.cote === 'left') === (b.cote < 0)), 'arrêté devant une vraie cabine'); vus.add(b.cote + '|' + b.z); }
        assert.ok(b.reste > 0 && b.but.z <= 0);
        avant = b;
    }
    assert.equal(vus.size, 8, 'huit arrêts différents dans un tour');
    assert.ok([...vus].some(v => v.startsWith('-1')) && [...vus].some(v => v.startsWith('1')));
});

test('mobilier : plafond (tuyaux, chemins de câbles, rail, bouches) et sol (bandes, câbles)', () => {
    const demi = 960;
    assert.ok(M.plafond(0, 1000, demi) > 0, 'le rail du bras, au milieu');
    assert.ok(M.plafond(demi - 157, 1000, demi) > 0 && M.plafond(157 - demi, 1000, demi) > 0, 'un tuyau au-dessus de chaque rangée de cabines');
    assert.ok(M.plafond(demi - 430, 1000, demi) > 0, 'un chemin de câbles');
    assert.ok(M.plafond(215, 560, demi) > 0 && M.plafond(-215, 560, demi) > 0, 'des bouches d\'aération');
    assert.equal(M.plafond(100, 1000, demi), 0, 'et du plafond nu entre tout ça');
    const cab = C.rangees().filter(c => c.cote === 'left').map(c => 500 - c.z);
    for (const d of cab) assert.ok(M.sol(demi - 345, d, demi) > 0 && M.sol(345 - demi, d, demi) > 0, 'une bande devant chaque cabine');
    assert.equal(M.sol(demi - 345, (cab[0] + cab[1]) / 2, demi), 0, 'pas de bande entre deux cabines');
    assert.ok(M.CABLES.length >= 3);
    let touche = 0;
    for (let d = 400; d < 3500; d += 50) for (let X = -400; X <= 400; X += 4) if (M.sol(X, d, demi) > 0) touche++;
    assert.ok(touche > 150, 'des câbles traînent dans l\'allée');
});

test('mobilier : présent dans les deux styles', () => {
    // Style pixels : ce qui est à plat est dans la pièce calculée, les meubles ont leur place sur l'image
    const g = C.fondPixels(544, C.rangees());
    assert.ok(g.mat.some(v => v >= 10), 'tuyaux, rail, bandes et câbles dans la pièce en pixels');
    for (const m of M.liste()) {
        const d = M.MEUBLES[m.nom], e = m.echelle || 1, p = M.placeMeuble(544, m, d.w * e, d.h * e);
        assert.ok(p.w >= 2 && p.h >= 6 && p.x + p.w > 0 && p.x < 544 && p.y < C.HL, m.nom + ' est visible');
    }
    const loin = M.placeMeuble(544, { ancre: 'left', x: 292, z: -2810 }, 96, 340), pres = M.placeMeuble(544, { ancre: 'left', x: 292, z: -80 }, 96, 340);
    assert.ok(pres.h > loin.h * 3, 'plus petit au fond');
    // Style normal : les mêmes meubles, posés dans la pièce en 3D (plus le bras)
    const l = labo(), plans = l.monde.enfants.filter(e => e.className === 'lb-mb');
    assert.equal(plans.length, M.liste().length + 1);
    assert.ok(plans.every(e => typeof e.innerHTML === 'string' && e.innerHTML.startsWith('<svg')));
    for (const cls of ['lb-tuyau', 'lb-chemin', 'lb-rail', 'lb-bouche', 'lb-bande', 'lb-cables']) assert.ok(style.includes(`#labo .${cls}`), cls);
});

test('style normal : aucun filtre (ils faisaient clignoter les cabines sur la carte graphique)', () => {
    assert.ok(!/[^-]filter\s*:/.test(style), 'pas de filter dans le style du labo');
    assert.ok(!/filter|drop-shadow|hue-rotate\(|lb-gl/.test(C.cabineLisse(0)), 'pas de filtre dans le dessin d\'une cabine');
    for (const d of Object.values(M.MEUBLES)) assert.ok(!/filter/.test(M.meubleSVG(d)));
    // Le voile du fond passe par les couleurs : chaque cabine et chaque meuble recalcule les siennes
    assert.ok(/#labo \.lb-cab,#labo \.lb-mb\{[^}]*--c-m1:color-mix\(in srgb,var\(--fog\) var\(--kp,0%\),var\(--b-m1\)\)/.test(style));
    const l = labo(), cab = l.monde.enfants.filter(e => e.className === 'lb-cab');
    assert.equal(cab.length, 16);
});

test('Phospho reste au-dessus du labo de l\'ouverture à la fermeture (il disparaissait un instant au début)', () => {
    // La fausse page a les animations coupées : on regarde donc aussi le script, pour l'ouverture animée.
    const ouvre = source.slice(source.indexOf('  function show() {'), source.indexOf('  // Fermeture immédiate'));
    assert.ok(ouvre.indexOf("classList.add('labo-ici')") > 0 && ouvre.indexOf("classList.add('labo-ici')") < ouvre.indexOf('play(root'), 'labo-ici est posée avant l\'animation d\'entrée');
    assert.ok(style.includes('body.labo-ici #bonhomme{z-index:9002!important}') && !style.includes('body.labo-open #bonhomme'));
    const l = labo();
    l.api.show();
    assert.ok(l.classes.has('labo-ici'));
    l.touche('Escape', 'Escape');
    assert.ok(!l.classes.has('labo-ici') && !l.classes.has('labo-open'), 'tout est retiré une fois le labo fermé');
});

test('la photo de Phospho est prise au calme, jamais pendant l\'ouverture (elle fige la page un dixième de seconde)', () => {
    const dessin = source.slice(source.indexOf('  function drawCabines() {'), source.indexOf('  for (const p of rangees()) poser('));
    assert.ok(/if \(photoTheme !== theme\) \{ if \(still\.matches \|\| performance\.now\(\) - ouvertA > 1[5-9]\d\d\) photoPhospho\(theme\); \}/.test(dessin), 'labo ouvert sans photo prête : on attend que la pièce soit posée');
    assert.ok(dessin.includes('else if (photoCle !== cleP) developper(cleP);'), 'changer d\'éclairage ne reprend pas de photo');
    const calme = source.slice(source.indexOf('  function photoAuCalme() {'), source.indexOf('  // Le voile du fond sur une cabine ou un meuble'));
    assert.ok(calme.includes('if (!open && photoTheme !== theme()) photoPhospho(theme());'), 'au calme : seulement labo fermé');
    assert.ok(calme.includes('setTimeout(photoAuCalme, 4000)') && calme.includes('MutationObserver(photoAuCalme)'), 'après le chargement, et à chaque changement de thème');
});

// ── Mémoire graphique (8 décembre) ── le style normal demandait plus d'images que Chrome n'en garde (512 Mo) : tout était redessiné sans arrêt

test('mémoire graphique : les faces de la pièce sont dessinées en plus petit, puis regrossies d\'autant', () => {
    assert.ok(style.includes('#labo{--zf:.5}'), 'taille de dessin des faces : la moitié');
    for (const face of ['lb-wl', 'lb-wr', 'lb-wc', 'lb-wf']) {
        const regle = style.match(new RegExp(`#labo \\.${face}\\{([^}]*)\\}`))[1];
        assert.ok(regle.includes('zoom:var(--zf)'), face + ' : réduite');
        assert.ok(regle.includes('scale(calc(1 / var(--zf)))'), face + ' : regrossie d\'autant');
        assert.ok(regle.includes('translateZ(calc(500px / var(--zf)))'), face + ' : à sa vraie place (zoom réduit aussi le recul)');
        assert.ok(/transform-origin:(left|right) (top|bottom)/.test(regle), face + ' : regrossie depuis un coin posé');
    }
    const fond = style.match(/#labo \.lb-back\{([^}]*)\}/)[1];
    assert.ok(fond.includes('zoom:calc(var(--zf) / 2)') && fond.includes('scale(calc(2 / var(--zf)))'), 'mur du fond : encore deux fois plus petit');
    // Le quadrillage garde des traits d'au moins un point une fois réduit
    assert.ok(style.includes('#labo{--gq:calc(1px / var(--zf))}'));
    assert.ok(/#labo \.lb-face::before\{[^}]*linear-gradient\(var\(--l2\) var\(--gq\),transparent var\(--gq\)\)/.test(style));
});

test('mémoire graphique : la taille de dessin des faces suit la taille de l\'écran', () => {
    const normal = labo();
    assert.equal(normal.api.cabine.tailleFaces(), '.5');
    assert.equal(normal.root.style['--zf'], '.5', 'posée dès le chargement');
    assert.equal(labo({ ecran: [1440, 1] }).api.cabine.tailleFaces(), '.5');
    assert.equal(labo({ ecran: [2160, 1] }).api.cabine.tailleFaces(), '.25', 'écran 4K : au quart');
    assert.equal(labo({ ecran: [1080, 2] }).api.cabine.tailleFaces(), '.25', 'même nombre de points d\'écran : au quart aussi');
});

test('mémoire graphique : cabines et meubles du fond dessinés à leur taille à l\'écran', () => {
    const l = labo(), { echelleDessin, rangees } = l.api.cabine;
    assert.equal(echelleDessin(-100), 1, 'les cabines de devant restent en taille réelle');
    let avant = 1;
    for (const z of [-100, -490, -880, -1270, -1660, -2050, -2440, -2830, -3090]) {
        const f = echelleDessin(z), vue = 900 / (900 - z);
        assert.ok(f >= vue, `jamais plus petit qu'à l'écran (z ${z})`);
        assert.ok(f - vue <= 1 / 8 + 1e-9 && f <= avant, `au plus un huitième de trop, et de plus en plus petit (z ${z})`);
        avant = f;
    }
    // Un plan réduit : zoom f, regrossi de 1 / f, et son recul écrit divisé par f (zoom le réduit aussi)
    const coherent = e => { const f = e.style.zoom; return e.style.transform.includes(`px / ${f})) scale(calc(1 / ${f}))`) && / (top|bottom)$/.test(e.style.transformOrigin); };
    const cab = l.monde.enfants.filter(e => e.className === 'lb-cab'), petites = cab.filter(e => e.style.zoom);
    assert.equal(petites.length, 14, 'toutes sauf les deux de devant');
    for (const e of petites) { assert.ok(coherent(e), e.style.transform); assert.equal(e.style.height, 100 * Number(e.style.zoom) + '%'); }
    for (const e of cab.filter(e => !e.style.zoom)) assert.match(e.style.transform, /^translateZ\(-?\d+px\)$/);
    const plans = l.monde.enfants.filter(e => e.className.split(' ')[0] === 'lb-mb'), reduits = plans.filter(e => e.style.zoom);
    assert.ok(reduits.length > 20, 'la plupart des meubles sont au fond : ' + reduits.length);
    for (const e of reduits) assert.ok(coherent(e), e.style.transform);
    // Le bras se déplace : sa transformation est réécrite à chaque étape, il reste en taille réelle
    const bras = plans.filter(e => e.noms.has('lb-bras') || /lb-bras/.test(e.className));
    assert.equal(bras.length, 1);
    assert.ok(!bras[0].style.zoom);
});

// ── Naissance (ui/labo/naissance.js) : un Phospho sort de son tube (touche N) ──
const S = labo().api.sortie;

test('naissance : la scène se déroule dans l\'ordre, du tube à la porte', () => {
    const fin = S.scene(0, 960).fin, a = t => S.scene(t, 960);
    assert.ok(fin > 20 && fin < 35, 'une trentaine de secondes au plus');
    assert.equal(a(fin), null, 'la scène a une fin');
    assert.equal(a(0).tube.niveau, 1); assert.equal(a(0).tube.verre, 0);
    assert.equal(a(S.N.verre).tube.niveau, 0, 'le tube est vide avant que le verre se lève');
    assert.equal(a(S.N.eveil).tube.verre, 1, 'le verre est levé avant qu\'il se réveille');
    assert.ok(a(S.N.saut - .01).dans && !a(S.N.saut).dans, 'il quitte le tube au saut');
    assert.equal(a(S.N.mains).Y, 0, 'il a atterri');
    assert.equal(a(a(0).signe).porte, 0); assert.equal(a(a(0).signe + 1.5).porte, 1, 'la porte s\'ouvre pendant l\'au revoir');
    for (const fini of ['porte', 'zoom', 'tableau']) assert.ok(a(fin - .001)[fini] < .05, fini + ' revient à sa place');
});

test('naissance : il ne se téléporte jamais, quelle que soit la largeur de la fenêtre', () => {
    for (const demi of [720, 960, 1280]) {
        let avant = null;
        for (let t = S.N.saut; ; t += 1 / 30) {
            const s = S.scene(t, demi);
            if (!s) break;
            if (!s.pose) continue;
            if (avant) assert.ok(Math.hypot(s.X - avant.X, s.z - avant.z) < 30 && Math.abs(s.Y - avant.Y) < 50, `saut de place à ${t.toFixed(2)} s`);
            avant = s;
        }
    }
});

test('naissance : toutes les poses se dessinent, avec des teintes connues et les pieds au sol', () => {
    const fin = S.scene(0, 960).fin;
    for (let t = 0; t < fin; t += .05) {
        const s = S.scene(t, 960);
        if (!s.pose) continue;
        const g = S.bonhomme(s.pose);
        assert.equal(g.length, S.BW * S.BH);
        assert.ok(g.every(v => v < C.TEINTES.length));
        if (!s.dans && s.Y === 0) assert.ok(g.slice(-3 * S.BW).some(v => v), `un pied touche le sol à ${t.toFixed(2)} s`);
    }
});

test('naissance : le dessin normal d\'une cabine ne change pas, et le tube se vide', () => {
    const plein = C.dessin(1, 3), vide = C.dessin(1, 3, { niveau: 0, verre: 1, corps: null, pied: 218 });
    const blancs = g => g.reduce((n, v) => n + (v === 6 || v === 7 || v === 8 ? 1 : 0), 0);
    assert.ok(blancs(vide) < blancs(plein) / 4, 'plus de liquide');
});

test('naissance : rien labo fermé, ni quand les animations sont coupées dans Windows', () => {
    const l = labo();
    assert.ok(!l.touche('n', 'KeyN').arret, 'labo fermé : N ne fait rien');
    assert.equal(l.api.naitre(), false);
    l.api.show();
    assert.ok(l.touche('n', 'KeyN').arret);
    assert.equal(l.api.naissance, false);
});

// ── Les fondateurs (ui/labo/fondateurs.js) ──
const GENS = [...fs.readFileSync(path.join(__dirname, 'phospho_habitants.toml'), 'utf8').matchAll(/^id = "(\w+)"/gm)].map(m => ({ id: m[1], nom: m[1], ne: null }));

test('fondateurs : douze, chacun avec sa silhouette, différente des autres sous tous les angles', () => {
    assert.equal(GENS.length, 12);
    for (const vue of ['face', 'dos', 'cote']) {
        const vus = new Set([S.bonhomme({ vue }).join()]);
        for (const g of GENS) { const d = S.bonhomme({ vue, hab: g.id, chat: true }); assert.ok(d.every(v => v < C.TEINTES.length)); vus.add(d.join()); }
        assert.equal(vus.size, 13, vue);
    }
});

test('fondateurs : la première fait la grande scène, puis les autres partent ; une scène coupée reprend avec ceux qui restent', () => {
    const tout = S.distribution(GENS);
    assert.equal(tout.acteurs.length, 12); assert.equal(tout.revoir, false);
    assert.ok(tout.acteurs[0].grand && tout.acteurs[0].qui.id === 'nour' && tout.acteurs[11].qui.id === 'edmond');
    const reste = S.distribution(GENS.map((g, i) => ({ ...g, ne: i < 5 ? 1 : null })));
    assert.equal(reste.acteurs.length, 7); assert.equal(reste.acteurs[0].t0, 0); assert.ok(!reste.acteurs.some(a => a.grand));
    assert.equal(S.distribution(GENS.map(g => ({ ...g, ne: 1 }))).revoir, true, 'tous nés : on revoit, sans rien noter');
    assert.equal(S.distribution(null).acteurs.length, 1, 'sans serveur : la scène sans nom');
});

test('fondateurs : jamais deux dans le même tube, tous arrivent à la porte, et la pièce se range', () => {
    for (const demi of [720, 960, 1280]) {
        const { acteurs } = S.distribution(GENS), partis = new Set(), avant = new Map();
        let t = 0, e;
        for (; t < 120; t += .05) {
            e = S.etatScene(t, demi, acteurs);
            if (e.fin) break;
            const cab = e.gens.map(g => g.acteur.cabine);
            assert.equal(new Set(cab).size, cab.length, `deux dans le même tube à ${t.toFixed(1)} s`);
            for (const g of e.gens) {
                partis.add(g.acteur);
                if (g.dans || !g.pose) continue;
                const p = avant.get(g.acteur);
                if (p) assert.ok(Math.hypot(g.X - p[0], g.z - p[1]) < 45, 'pas de saut de place');
                avant.set(g.acteur, [g.X, g.z]);
            }
        }
        assert.ok(e.fin && t < 90, 'moins d\'une minute trente');
        assert.equal(partis.size, 12);
        for (const [, z] of avant.values()) assert.ok(z < -2800, 'sorti par la porte');
        assert.ok(e.porte < .05 && e.tableau < .05 && e.zoom < .05);
    }
});
