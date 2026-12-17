// Ville en pixel art du mur du fond de la chambre (villePixels dans ui/chambre/ville_*.js, drawArt dans ui/chambre/murs.js).
// Vérifie : la même ville en vert et en rouge (choix de Hedi, 11 décembre : seule la palette change), une ville pas trop
// claire pour la pièce, le métro aérien loin de l'étagère, le soleil du soir à côté des objets.
// Lancer : node --test test_phosphor_ville.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const test = require('node:test');
const vm = require('node:vm');

const page = require('./ui_assemble.cjs').page();   // la page du dashboard, assemblée depuis ui/
const start = page.indexOf('  // ── Ville en pixels : fonctions de calcul ──');
const end = page.indexOf('  // ── Parallaxe à la souris');
assert.ok(start > 0 && end > start, 'la ville (villePixels) puis le mur (drawArt) doivent rester juste avant la parallaxe');
const source = page.slice(start, end);

// Les couleurs du thème, lues dans le style de la chambre (les mêmes que la page).
const css = fs.readFileSync('ui/chambre/chambre.css', 'utf8');
function couleurs(selecteur) {
    const bloc = css.slice(css.indexOf(selecteur + '{') + selecteur.length + 1);
    const out = {};
    for (const m of bloc.slice(0, bloc.indexOf('}')).matchAll(/(--[\w-]+):(?:var\(--p-\w+,)?(#[0-9a-fA-F]{6})\b/g)) out[m[1]] = m[2];
    return out;
}
const THEMES = { vert: couleurs('#chambre'), valo: couleurs('body.valo #chambre') };
// Les autres couleurs du dashboard (ui/tableau/palettes.css) : les tons de la chambre, pris dans la palette.
const TONS = { '--void': 'void', '--l3': 'l3', '--ml': 'ml', '--sig': 'sig', '--ink': 'ink', '--amb': 'amb', '--mm': 'mm', '--faint': 'faint', '--dim': 'dim', '--ghost': 'ghost' };
for (const m of fs.readFileSync('ui/tableau/palettes.css', 'utf8').matchAll(/\[data-couleur=(\w+)\][^{]*\{([^}]*)\}/g)) {
    const p = Object.fromEntries(m[2].split(';').map(x => x.split(':')));
    THEMES[m[1]] = Object.fromEntries(Object.entries(TONS).map(([k, v]) => [k, p['--p-' + v]]));
}
const HEURES = { jour: 12, couchant: 19, nuit: 23 };
const OPACITE = [0.9, 0.85, 0.95, 1];        // opacité des quatre plans dans le style (.ch-l0 à .ch-l3)

// Repères de la pièce, en pixels du dessin (640 de large ; 1 pixel = environ 3,1 px du mur, le dessin dépasse de 40 px à gauche).
const OBJETS_X = [190, 475];                  // du bac à disques au post-it

// Dessine le mur sans navigateur : rend, pour chaque plan, l'image peinte (RGBA), et les fonctions de calcul.
function mur(theme, heure) {
    const toiles = [0, 1, 2, 3].map(() => ({
        width: 1280, height: 360, image: null,
        getContext() {
            const toile = this;
            return { createImageData: (w, h) => ({ data: new Uint8ClampedArray(w * h * 4) }), clearRect() {}, putImageData(img) { toile.image = img; }, drawImage() {} };
        },
    }));
    const contexte = {
        document: { body: { classList: { contains: c => c === 'valo' && theme === 'valo' } } },
        getComputedStyle: () => ({ getPropertyValue: v => THEMES[theme][v] || '' }),
        root: {}, artTheme: null, par: { querySelectorAll: () => toiles },
        Date: class { getHours() { return HEURES[heure]; } },
    };
    vm.runInNewContext(source + '\ndrawArt();\nglobalThis.calcul = { villePixels, villePrete, phase, VILLE_W, VILLE_H, VILLE_ETAGERE, VILLE_METRO, VILLE_METRO_ECRAN, VILLE_SOLEIL, VILLE_TABLIER, VILLE_PALIER, villeTablier, VILLE_ESCALATOR, villeEscalators, villeMarches, VILLE_ARENE, VILLE_BOULEVARD, villeSprite, VILLE_TRAFIC, villeTrafic, villeTraficPlanche, villeVehicules, villeRue };', contexte);
    return { images: toiles.map(t => t.image.data), calcul: contexte.calcul };
}
const { calcul } = mur('vert', 'nuit');
const W = calcul.VILLE_W, H = calcul.VILLE_H;

// Luminosité de la ville une fois les quatre plans posés l'un sur l'autre : moyenne, et part des pixels très clairs.
function clarte(theme, images) {
    const fond = [1, 3, 5].map(i => parseInt(THEMES[theme]['--void'].slice(i, i + 2), 16));
    let somme = 0, clairs = 0;
    for (let i = 0; i < W * H; i++) {
        const c = fond.slice();
        images.forEach((d, n) => { if (d[i * 4 + 3]) for (let k = 0; k < 3; k++) c[k] += (d[i * 4 + k] - c[k]) * OPACITE[n]; });
        const l = (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) / 255;
        somme += l;
        if (l > 0.55) clairs++;
    }
    return { moyenne: somme / (W * H), clairs: clairs / (W * H) };
}

test('la ville se dessine à toute heure, sur ses quatre plans de 640 x 360', () => {
    assert.equal(W, 640); assert.equal(H, 360);
    for (const heure of Object.keys(HEURES)) {
        const plans = calcul.villePrete(heure);
        assert.equal(plans.length, 4);
        for (const p of plans) { assert.equal(p.length, W * H); assert.ok(p.some(v => v > 0), `un plan vide (${heure})`); }
    }
    assert.equal(mur('vert', 'couchant').calcul.phase(), 'couchant');
});

test('la ville est la même à chaque dessin, et calculée une seule fois par moment de la journée', () => {
    assert.deepEqual(calcul.villePixels(false, 'nuit'), calcul.villePixels(false, 'nuit'));
    assert.equal(calcul.villePrete('jour'), calcul.villePrete('jour'));
});

test('la même ville en vert et en rouge : seules les couleurs changent (choix de Hedi)', () => {
    for (const heure of Object.keys(HEURES)) {
        const vert = mur('vert', heure).images, rouge = mur('valo', heure).images;
        for (let n = 0; n < 4; n++) {
            let pareils = true, plusRouge = 0, plusVert = 0;
            for (let i = 0; i < W * H && pareils; i++) {
                if (!!vert[n][i * 4 + 3] !== !!rouge[n][i * 4 + 3]) pareils = false;
                if (rouge[n][i * 4 + 3]) { if (rouge[n][i * 4] > rouge[n][i * 4 + 1]) plusRouge++; if (vert[n][i * 4 + 1] > vert[n][i * 4]) plusVert++; }
            }
            assert.ok(pareils, `plan ${n} (${heure}) : pas les mêmes pixels en vert et en rouge`);
            assert.ok(plusRouge > plusVert * 0.5 && plusVert > 0, `plan ${n} (${heure}) : les couleurs ne suivent pas le thème`);
        }
    }
});

test('la ville reste plus sombre que la pièce, dans toutes les couleurs', () => {
    // Mesuré le 11 décembre : moyenne 0,14 à 0,15 ; pixels presque blancs 3 % au plus (le vert la nuit).
    for (const theme of Object.keys(THEMES)) for (const heure of Object.keys(HEURES)) {
        const c = clarte(theme, mur(theme, heure).images);
        assert.ok(c.moyenne < 0.2, `ville trop claire (${theme}, ${heure}) : ${c.moyenne.toFixed(3)}`);
        assert.ok(c.clairs < 0.035, `trop de pixels presque blancs (${theme}, ${heure}) : ${(c.clairs * 100).toFixed(1)} %`);
    }
});

test("le métro aérien ne se colle pas à l'étagère", () => {
    // Le tablier est la première bande d'au moins 6 lignes pleines d'un bord à l'autre, dans le plan de la rue.
    const rue = calcul.villePrete('couchant')[3];
    const pleine = y => { for (let x = 0; x < W; x++) if (!rue[y * W + x]) return false; return true; };
    let haut = -1, bas = -1;
    for (let y = 100; y < 300 && bas < 0; y++) {
        if (!pleine(y)) continue;
        let n = 0;
        while (pleine(y + n)) n++;
        if (n >= 6) { haut = y; bas = y + n; }
        y += n;
    }
    assert.ok(haut > 0, 'tablier du métro introuvable');
    assert.ok(Math.abs(haut - calcul.VILLE_METRO) <= 2, `tablier à la ligne ${haut}, VILLE_METRO = ${calcul.VILLE_METRO}`);
    assert.ok(calcul.VILLE_ETAGERE - bas >= 15, `tablier jusqu'à la ligne ${bas}, étagère à la ligne ${calcul.VILLE_ETAGERE}`);
});

test('le soleil du soir ne tombe pas derrière les objets', () => {
    // Le soleil, c'est ce qu'il y a de plus clair dans le ciel du soir.
    const ciel = mur('vert', 'couchant').images[0], lum = [];
    for (let i = 0; i < W * H; i++) if (ciel[i * 4 + 3]) lum.push([0.2126 * ciel[i * 4] + 0.7152 * ciel[i * 4 + 1] + 0.0722 * ciel[i * 4 + 2], i % W]);
    lum.sort((a, b) => b[0] - a[0]);
    const x = lum.slice(0, 400).reduce((s, p) => s + p[1], 0) / 400;
    assert.ok(Math.abs(x - calcul.VILLE_SOLEIL) < 12, `soleil à la colonne ${Math.round(x)}, VILLE_SOLEIL = ${calcul.VILLE_SOLEIL}`);
    assert.ok(x < OBJETS_X[0] - 20 || x > OBJETS_X[1] + 20, `soleil à la colonne ${Math.round(x)}, derrière les objets (${OBJETS_X})`);
});

// ── Les rues des 8 quartiers de l'écran de la ville (ui/chambre/ville_quartiers.js, PLAN_VILLE.md étape 2) ──
test('chaque quartier ne dessine que sa rue, la même à chaque dessin', () => {
    for (let k = 0; k < 8; k++) {
        const plans = calcul.villePixels(false, 'nuit', k);
        assert.ok(!plans[0].some(v => v), `quartier ${k} : le plan 0 doit rester vide (le même fond partout)`);
        // Le plan 1 : le premier plan seul (le trottoir d'en face, ses potelets), qui passe devant la circulation
        const devant = plans[1].findIndex(v => v);
        assert.ok(devant >= 300 * W, `quartier ${k} : le premier plan commence ligne ${Math.floor(devant / W)}, sous la chaussée`);
        assert.ok(plans[1].filter(v => v).length > W * 20, `quartier ${k} : le premier plan est presque vide`);
        assert.ok(plans[2].some(v => v), `quartier ${k} : le tablier du métro est sur le plan 2 (derrière la rame)`);
        assert.ok(plans[3].filter(v => v).length > W * H * 0.25, `quartier ${k} : rue presque vide`);
        assert.deepEqual(plans[3], calcul.villePixels(false, 'nuit', k)[3]);
    }
    const empreintes = new Set(Array.from({ length: 8 }, (_, k) => calcul.villePixels(false, 'jour', k)[3].join('')));
    assert.equal(empreintes.size, 8, 'huit rues différentes');
});

test('le boulevard, c\'est la rue du mur, sans le train ni les véhicules', () => {
    // Les immeubles et le trottoir sont ceux du mur (le tablier passe plus haut, sur sa couche). Seuls changent le train (et ses
    // reflets), la plaque du quartier, à gauche, et l'escalator de la station : à droite de lui (colonne 430), au-dessus de la
    // chaussée (ligne 276 après le décalage), la rue du quartier redonne la rue du mur. Sur la chaussée : plus de véhicules,
    // ils roulent (la page).
    const mur = calcul.villePixels(false, 'couchant')[3], plans = calcul.villePixels(false, 'couchant', 5), b = plans[3], x0 = calcul.VILLE_ESCALATOR.x + calcul.VILLE_ESCALATOR.w + 6;
    let pareils = 0;
    for (let y = 0; y < 270; y++) for (let x = x0; x < W; x++) if (b[y * W + x]) { assert.equal(b[y * W + x], mur[y * W + x], `pixel (${x}, ${y})`); pareils++; }
    assert.ok(pareils > (W - x0) * 180, `${pareils} pixels de la rue du mur`);
    const differents = (y0, y1) => { let n = 0; for (let y = y0; y < y1; y++) for (let x = x0; x < W; x++) if (b[y * W + x] !== mur[y * W + x]) n++; return n; };
    assert.ok(differents(276, 314) > 800, 'le bus et les voitures du mur ne sont plus sur la chaussée');
});

test('la circulation : 16 véhicules par voie, jamais trop près, toujours les mêmes', () => {
    const T = calcul.VILLE_TRAFIC, tour = W * 8, liste = calcul.villeTrafic();
    assert.deepEqual(liste, calcul.villeTrafic());
    for (let v = 0; v < T.voies.length; v++) {
        const l = liste.filter(e => e.voie === v).sort((a, b) => a.x - b.x);
        assert.equal(l.length, T.parVoie);
        l.forEach((e, i) => {
            assert.ok(e.x >= 0 && e.x < tour);
            assert.ok(T.types[e.type], e.type);
            assert.ok(!T.types[e.type].voies || T.types[e.type].voies.includes(v), `${e.type} sur la voie ${v}`);
            const n = l[(i + 1) % l.length], ecart = ((n.x - e.x - T.types[e.type].long) % tour + tour) % tour;
            assert.ok(ecart >= T.ecart - 1, `voie ${v} : ${ecart} pixels entre ${e.type} et ${n.type}`);
            assert.ok(!(T.types[e.type].long > 40 && T.types[n.type].long > 40), 'jamais deux bus de suite');
        });
    }
    assert.ok(new Set(liste.map(e => e.type)).size >= 8, 'de tout : voitures, taxis, bus, camionnettes, scooters, vélos');
    assert.equal(T.voies[0].sens, -1); assert.equal(T.voies[1].sens, 1);
    assert.ok(!page.includes('vehicules: () =>'), 'les rues des quartiers ne dessinent plus de véhicules');
});

test('la planche des véhicules : chaque sorte dans les deux sens, les phares seulement le soir, le reste vide', () => {
    const T = calcul.VILLE_TRAFIC, cases = calcul.villeTraficPlanche();
    const jour = calcul.villeVehicules('jour'), nuit = calcul.villeVehicules('nuit');
    assert.equal(calcul.villeVehicules('nuit'), nuit, 'gardée pour le moment de la journée');
    for (const [nom, t] of Object.entries(T.types)) for (let v = 0; v < 2; v++) {
        const cle = nom + '|' + v;
        if (t.voies && !t.voies.includes(v)) { assert.ok(!cases[cle]); continue; }
        const n = nuit.sprites[cle], j = jour.sprites[cle], c = cases[cle];
        assert.ok(n && j, cle);
        assert.ok(j.w >= t.long - 1 && j.w <= t.long + 4, `${cle} : ${j.w} pixels de large le jour`);
        if (t.dessin[0] === 'cyclist') continue;                                         // un vélo n'a qu'une petite lampe
        assert.ok(n.w > j.w + 15, `${cle} : le soir, ses phares éclairent la chaussée devant lui`);
        if (T.voies[v].sens < 0) assert.ok(n.dx < -15, `${cle} : phares à gauche`); else assert.ok(n.dx + n.w > t.long + 15, `${cle} : phares à droite`);
        for (const s of [n, j]) assert.ok(s.x >= c.boite.x && s.y >= c.boite.y && s.x + s.w <= c.boite.x + c.boite.w && s.y + s.h <= c.boite.y + c.boite.h, `${cle} tient dans sa case`);
    }
    // Hors des cases : vide
    const dans = (x, y) => Object.values(cases).some(c => x >= c.boite.x && x < c.boite.x + c.boite.w && y >= c.boite.y && y < c.boite.y + c.boite.h);
    for (let y = 0; y < H; y += 3) for (let x = 0; x < W; x += 3) if (!dans(x, y)) assert.equal(nuit.px[y * W + x], 0, `pixel (${x}, ${y})`);
    // Les vitres du taxi (couleur 1, celle de la chaussée) restent pleines : on ne voit pas la route à travers
    const t = nuit.sprites['taxi|1'];
    let vitres = 0;
    for (let y = t.y; y < t.y + t.h; y++) for (let x = t.x; x < t.x + t.w; x++) if (nuit.px[y * W + x] === 2) vitres++;
    assert.ok(vitres >= 10, `${vitres} pixels de vitre`);
});

test('chaque quartier a sa station au milieu du tablier, à la hauteur du quartier', () => {
    for (let k = 0; k < 8; k++) {
        const toit = calcul.VILLE_TABLIER[k] - 26;   // l'auvent de la station, dans le plan (le dessin est remonté de 22 lignes)
        const tablier = calcul.villePixels(false, 'nuit', k)[2];
        let n = 0;
        for (let x = 280; x < 360; x++) if (tablier[toit * W + x]) n++;
        assert.ok(n > 70, `quartier ${k} : pas d'auvent au-dessus du tablier (${n})`);
    }
});

test('la rame : seule sur la rue, sur le tablier, le morceau écrit sur son flanc', () => {
    const rame = texte => calcul.villePixels(false, 'nuit', 'rame', { texte })[3];
    const a = rame('THEODORA - KO TOU'), b = rame('PINKPANTHERESS - TONIGHT');
    let haut = H, bas = 0;
    for (let i = 0; i < W * H; i++) if (a[i]) { haut = Math.min(haut, Math.floor(i / W)); bas = Math.max(bas, Math.floor(i / W)); }
    assert.ok(haut >= calcul.VILLE_METRO_ECRAN - 20 && bas <= calcul.VILLE_METRO_ECRAN + 10, `la rame tient sur le tablier, avec ses lumières (lignes ${haut} à ${bas})`);
    assert.notDeepEqual(a, b, 'le texte change la rame');
    assert.deepEqual(rame('X'.repeat(200)), rame('X'.repeat(47)), 'un texte trop long est coupé');
});

test('la rame éteinte (en pause) : la même, fenêtres sombres, sans halo ni phare, le titre reste', () => {
    const texte = 'THEODORA - KO TOU';
    const allumee = calcul.villePixels(false, 'nuit', 'rame', { texte })[3], eteinte = calcul.villePixels(false, 'nuit', 'rame', { texte, eteint: true })[3];
    const VITRE = 14 + 1;                            // le gris des fenêtres allumées, la nuit
    let dedans = true, nA = 0, nE = 0, vitres = [0, 0];
    for (let i = 0; i < W * H; i++) {
        if (allumee[i]) nA++;
        if (eteinte[i]) { nE++; if (!allumee[i]) dedans = false; }
        if (allumee[i] === VITRE) vitres[0]++;
        if (eteinte[i] === VITRE) vitres[1]++;
    }
    assert.ok(dedans, "l'éteinte tient dans l'allumée : la page les pose l'une sur l'autre");
    assert.ok(nA > nE, 'la nuit, la rame allumée a son halo et son phare');
    assert.ok(vitres[0] > 100 && vitres[1] === 0, `fenêtres allumées : ${vitres[0]}, une fois éteinte : ${vitres[1]}`);
    // le titre (le bandeau du flanc) ne change pas
    const y = calcul.VILLE_METRO_ECRAN - 6;
    let lettres = 0;
    for (let yy = y; yy < y + 5; yy++) for (let x = 45; x < 120; x++) if (allumee[yy * W + x] === 9 + 1) { lettres++; assert.equal(eteinte[yy * W + x], 9 + 1, `titre, pixel (${x}, ${yy})`); }
    assert.ok(lettres > 40, 'le titre est bien là');
});

test('les bords de chaque quartier restent libres au-dessus du métro : les quartiers se suivent sans se couper', () => {
    for (const k of [0, 1, 2, 3, 4, 6, 7]) {
        const rue = calcul.villePixels(false, 'nuit', k)[3];
        for (let y = 0; y < calcul.VILLE_METRO - 4; y++) for (const x of [0, 1, W - 2, W - 1]) assert.equal(rue[y * W + x], 0, `quartier ${k}, pixel (${x}, ${y})`);
    }
});

// ── Le quartier des artistes (étape 4) : une tour par artiste, d'après ville.py (GET /api/ville) ──
const tour = (parcelle, nom, hauteur, etat = 'normal') => ({ parcelle, nom, hauteur, lumiere: 1, etat });
// Le plus haut pixel d'une colonne de la rue (ligne 0 en haut)
const sommet = (rue, x) => { for (let y = 0; y < H; y++) if (rue[y * W + x]) return y; return H; };

// Le plus haut pixel de la rue entre deux colonnes, et sa colonne
const plusHaut = (rue, a = 16, b = 628) => { for (let y = 0; y < H; y++) for (let x = a; x < b; x++) if (rue[y * W + x]) return { y, x }; return { y: H, x: -1 }; };

test('le quartier des artistes suit les données : plus tu écoutes, plus la tour est haute', () => {
    // (sans les colonnes de l'escalator de la station, qui monte jusqu'au quai)
    const haute = plusHaut(calcul.villePixels(false, 'nuit', 1, { version: 'a', tours: [tour(0, 'MEME', 1)] })[3], 16, 360).y;
    const basse = plusHaut(calcul.villePixels(false, 'nuit', 1, { version: 'b', tours: [tour(0, 'MEME', 0)] })[3], 16, 360).y;
    assert.ok(haute < 40, `la tour la plus écoutée monte jusqu'en haut (ligne ${haute})`);
    assert.ok(basse > haute + 120, `la tour la moins écoutée reste basse (ligne ${basse})`);
    // Les parcelles décident des places, pas l'ordre de la liste
    const d = [tour(0, 'GRANDE', 1), tour(1, 'PETITE', 0)];
    assert.deepEqual(calcul.villePixels(false, 'nuit', 1, { version: 'c', tours: d })[3], calcul.villePixels(false, 'nuit', 1, { version: 'd', tours: [d[1], d[0]] })[3]);
});

test("un quartier d'affaires : les tours ne sont pas rangées par taille, elles se chevauchent", () => {
    const places = page.match(/const PLACES = \[([^\]]+)\]/)[1].split(',').map(Number);
    assert.equal(places.length, 11, 'une place par parcelle');
    assert.equal(places[0], 0.5, 'ton artiste le plus écouté au milieu');
    assert.notDeepEqual(places, [...places].sort((a, b) => a - b), 'pas de gauche à droite par taille');
    // Onze tours, de la plus écoutée (parcelle 0) à la moins écoutée : la plus haute est au milieu, pas à gauche
    const onze = Array.from({ length: 11 }, (_, i) => tour(i, 'ARTISTE ' + i, 1 - i * 0.09));
    const rue = calcul.villePixels(false, 'nuit', 1, { version: 'onze', tours: onze })[3];
    const sommetOnze = plusHaut(rue);
    assert.ok(Math.abs(sommetOnze.x - 322) < 60, `la plus haute tour est à la colonne ${sommetOnze.x}`);
    // Elles se chevauchent : au-dessus du trottoir (ligne 228 du plan), aucun vide entre deux tours
    let vides = 0;
    for (let x = 16; x < 628; x++) if (!rue[228 * W + x]) vides++;
    assert.ok(vides < 16, `${vides} colonnes vides entre les tours`);
});

test('sans données, le quartier des artistes garde ses tours sans nom ; avec, il change', () => {
    const vide = calcul.villePixels(false, 'nuit', 1)[3];
    assert.deepEqual(calcul.villePixels(false, 'nuit', 1, { version: 'x', tours: [] })[3], vide);
    assert.notDeepEqual(calcul.villePixels(false, 'nuit', 1, { version: 'y', tours: [tour(0, 'THEODORA', 1)] })[3], vide);
});

test("l'artiste du mois a une tour à part, l'oublié s'éteint, le nouveau a sa grue", () => {
    const base = [tour(0, 'UN', .5), tour(1, 'DEUX', .7), tour(2, 'TROIS', .3)];
    const dessin = etats => calcul.villePixels(false, 'nuit', 1, { version: etats.join(), tours: base.map((t, i) => ({ ...t, etat: etats[i] })) })[3];
    const normal = dessin(['normal', 'normal', 'normal']);
    for (const [etat, i] of [['mois', 1], ['oublie', 1], ['chantier', 2]]) {
        const etats = ['normal', 'normal', 'normal']; etats[i] = etat;
        const autre = dessin(etats);
        let n = 0;
        for (let k = 0; k < W * H; k++) if (autre[k] !== normal[k]) n++;
        assert.ok(n > 300, `${etat} : la tour ne change pas assez (${n} pixels)`);
    }
});

test("dans l'écran de la ville, le tablier monte et descend : en douceur, à plat aux stations, sans saut au bout du tour", () => {
    const T = W * 8, D = calcul.villeTablier;
    let pente = 0;
    for (let x = 0; x < T; x++) pente = Math.max(pente, Math.abs(D(x + 1) - D(x)));
    assert.ok(pente < .4, `pente de ${(Math.atan(pente) * 180 / Math.PI).toFixed(1)}° : trop raide pour la rame`);
    assert.ok(Math.abs(D(T) - D(0)) < 1e-9 && Math.abs(D(-1) - D(T - 1)) < 1e-9, 'le tour se referme');
    const [p0, p1] = calcul.VILLE_PALIER;
    for (let k = 0; k < 8; k++) for (let u = p0; u <= p1; u++) assert.equal(D(k * W + u), calcul.VILLE_TABLIER[k], `station ${k} : à plat`);
    assert.ok(p1 - p0 >= 206, 'la rame arrêtée tient sur le palier');
    // Le dessin suit la courbe : la poutre est pleine sous chaque colonne, à sa ligne
    for (let k = 0; k < 8; k++) {
        const tablier = calcul.villePixels(false, 'nuit', k)[2];
        for (let x = 0; x < W; x++) assert.ok(tablier[(Math.round(D(k * W + x)) + 3) * W + x], `quartier ${k}, colonne ${x} : pas de poutre`);
    }
    assert.ok(Math.max(...calcul.VILLE_TABLIER) < calcul.VILLE_METRO, 'partout plus haut que sur le mur');
});

test('les endroits choisis : au-dessus du drapeau de la mairie, bas là où la ville s\'ouvre', () => {
    const T = calcul.VILLE_TABLIER;
    // la mairie et son drapeau restent sous la rame
    const mairie = calcul.villePixels(false, 'nuit', 3)[3];
    for (let x = 118; x < 278; x++) assert.ok(sommet(mairie, x) > T[3] + 1, `mairie, colonne ${x} : plus haute que le tablier`);
    // les stations basses (gare, arène, jardins) : la rame arrêtée se voit sur la plus grande partie de sa longueur
    for (const k of [2, 4, 6]) {
        assert.ok(T[k] >= 140, `station ${k} basse`);
        const rue = calcul.villePixels(false, 'nuit', k)[3];
        let libre = 0;
        for (let x = 217; x < 424; x++) if (!rue[(T[k] - 8) * W + x]) libre++;
        assert.ok(libre > 207 * .6, `quartier ${k} : seulement ${libre} colonnes où l'on voit la rame`);
    }
    // les stations hautes passent au-dessus des tours (artistes) et de la mairie
    assert.ok(T[1] < 70 && T[3] < 70);
});

// ── Les escalators des stations : un seul modèle, répliqué ──
test('les escalators : un module répliqué en zigzag, du trottoir au bout du quai', () => {
    const E = calcul.VILLE_ESCALATOR;
    for (let k = 0; k < 8; k++) {
        const { modules, entree } = calcul.villeEscalators(k);
        assert.ok(modules.length >= 2, `quartier ${k} : au moins deux volées`);
        assert.equal(modules[0].y, calcul.VILLE_TABLIER[k], 'la plus haute arrive au quai');
        const gauche = E.gauche.includes(k), x = gauche ? 320 - 46 - E.w : E.x;          // le boulevard : à gauche du quai (le cinéma)
        assert.equal(modules[0].sens, gauche ? 1 : -1, 'la plus haute monte vers le quai, jusqu\'à son bout');
        modules.forEach((m, i) => {
            assert.equal(m.x, x);
            if (i) { assert.equal(m.y, modules[i - 1].y + E.haut, 'les volées se suivent'); assert.equal(m.sens, -modules[i - 1].sens, 'en zigzag'); }
        });
        assert.equal(entree.y, modules.at(-1).y + E.haut);
        assert.equal(entree.y + entree.h, E.sol, "l'entrée est posée sur le trottoir");
        assert.ok(entree.h >= E.entreeMin && entree.h < E.entreeMin + E.haut, `quartier ${k} : entrée de ${entree.h}`);
        assert.ok(gauche ? x + E.w === 320 - 46 : x > 320 + 46, 'juste à côté du quai');
        // la bande sombre de chaque volée est dessinée dans la rue : la page y pose les marches
        const rue = calcul.villePixels(false, 'nuit', k)[3];
        for (const m of modules) for (const i of [E.palier + 4, E.palier + 20, E.palier + E.haut - 5]) {
            const X = m.sens > 0 ? m.x + i : m.x + E.w - 1 - i, ys = m.y + E.haut + E.palier - i;
            assert.ok([2 + 1, 3 + 1].includes(rue[(ys - 2) * W + X]), `quartier ${k}, volée ${m.y}, colonne ${i} : pas de bande sombre`);   // (un halo voisin peut l'éclaircir d'un cran)
        }
    }
});

test('les marches : une planche de 4 images, chacune la précédente montée d\'un pixel en diagonale', () => {
    const M = calcul.villeMarches(), px = (f, x, y) => M.px[(((f % M.images) * M.h) + y) * M.w + x];
    assert.equal(M.images, 4);
    assert.equal(M.px.length, M.w * M.h * M.images);
    for (let f = 0; f < M.images; f++) {
        let nez = 0;
        for (let i = 0; i < M.w * M.h; i++) if (M.px[f * M.w * M.h + i] === 11 + 1) nez++;
        assert.equal(nez, M.w / 4, `image ${f} : un nez ambre par marche`);
        for (let y = 0; y < M.h - 1; y++) for (let x = 1; x < M.w; x++) {
            const a = px(f + 1, x, y), b = px(f, x - 1, y + 1);
            if (a && b) assert.equal(a, b, `image ${f + 1}, pixel (${x}, ${y})`);
        }
    }
});

// ── L'arène (étape 6) : le stade éteint dans la rue, ses lumières à part ──
const ARENE_D = { version: 'a', statue: { agent: 'Hush', nom: 'HUSH', slug: 'hush' }, drapeaux: [{ tier: 12 }, { tier: 13 }, { tier: 14 }] };
const compte = (L, x0 = 0, y0 = 0, x1 = W, y1 = H) => { let n = 0; for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) if (L[y * W + x]) n++; return n; };

test("l'arène est éteinte dans la rue : arcades sombres, tableau noir, projecteurs éteints", () => {
    const rue = calcul.villePixels(false, 'nuit', 4, ARENE_D)[3], T = calcul.VILLE_ARENE.tableau;
    for (let y = T.y + 2; y < T.y + T.h - 2; y++) for (let x = T.x + 2; x < T.x + T.w - 2; x++) assert.equal(rue[y * W + x], 1 + 1, `tableau (${x}, ${y})`);
    let clairs = 0;
    for (let y = 266 - 22; y < 286 - 22; y++) for (let x = 40; x < 210; x++) if (rue[y * W + x] - 1 === 11) clairs++;   // de l'ambre dans les arcades (à gauche de la statue)
    assert.ok(clairs < 40, `arcades éteintes (${clairs} pixels d'ambre)`);
});

test("les lumières de l'arène : à part, sans rien par-dessus l'escalator ni hors du stade", () => {
    const E = calcul.VILLE_ESCALATOR;
    for (const partie of ['stade', 'projecteurs']) {
        const L = calcul.villePixels(false, 'nuit', 'arene', { partie })[3];
        assert.ok(compte(L) > 300, `${partie} : des lumières`);
        if (partie === 'stade') assert.equal(compte(L, E.x + 1, 0, E.x + E.w - 1, H), 0, 'rien sur l\'escalator');
    }
    // le score : seulement dans le tableau, et il change avec le texte
    const T = calcul.VILLE_ARENE.tableau, score = t => calcul.villePixels(false, 'nuit', 'arene', { partie: 'score', texte: t })[3];
    const a = score('7-5'), b = score('13-11');
    assert.equal(compte(a), compte(a, T.x, T.y, T.x + T.w, T.y + T.h), 'le score reste dans son tableau');
    assert.notDeepEqual(a, b);
    assert.notDeepEqual(score('VS'), score(''), 'VS avant la première manche');
});

test("la statue de l'agent du mois devant l'entrée, un drapeau par montée de rang sur le toit", () => {
    const avec = calcul.villePixels(false, 'nuit', 4, ARENE_D)[3], sans = calcul.villePixels(false, 'nuit', 4, { version: 'b', statue: null, drapeaux: [] })[3];
    const or = L => { let n = 0; for (let y = 200; y < 268; y++) for (let x = 220; x < 250; x++) if (L[y * W + x] - 1 === 11) n++; return n; };
    assert.ok(or(avec) > 120 && or(sans) < 30, `une statue en or (${or(avec)} pixels), rien sans agent (${or(sans)})`);
    // les drapeaux : leurs mâts dépassent du toit (à gauche de l'escalator)
    const mats = L => { let n = 0; for (let x = 60; x < 360; x++) { const top = Math.round(204 + 34 * Math.pow(2 * (x - 20) / 540 - 1, 2)) - 22; if ([6 + 1, 7 + 1].includes(L[(top - 10) * W + x])) n++; } return n; };   // (le dernier brille un peu)
    assert.ok(mats(avec) >= 3 && mats(sans) === 0, `${mats(avec)} mâts avec 3 drapeaux, ${mats(sans)} sans`);
});

test("le feu d'artifice et la foule : une planche chacun, chaque image dans sa case", () => {
    const A = calcul.VILLE_ARENE, F = A.feu, G = A.foule;
    const feu = calcul.villePixels(false, 'nuit', 'feu')[3];
    for (let c = 0; c < F.couleurs; c++) for (let f = 0; f < F.images; f++) assert.ok(compte(feu, f * F.w, c * F.h, (f + 1) * F.w, (c + 1) * F.h) > 3, `feu ${c}, image ${f}`);
    assert.equal(compte(feu), compte(feu, 0, 0, F.w * F.images, F.h * F.couleurs), 'rien hors de la planche');
    const foule = calcul.villePixels(false, 'nuit', 'foule')[3];
    for (let k = 0; k < G.gens; k++) for (let f = 0; f < G.images; f++) assert.ok(compte(foule, k * G.w, f * G.h, (k + 1) * G.w, (f + 1) * G.h) > 20, `passant ${k}, image ${f}`);
    assert.equal(compte(foule), compte(foule, 0, 0, G.w * G.gens, G.h * G.images));
});

// ── La mairie (étape 7, en simple) : l'arrêté du jour sur un panneau devant elle ──
test("l'arrêté du jour : sur le panneau de la mairie, coupé entre les mots, et il change avec le texte", () => {
    const rue = t => calcul.villePixels(false, 'nuit', 3, { version: t, numero: 12, texte: t })[3];
    const a = rue("LE METRO EST GRATUIT. TOUT LE MONDE MONTE."), b = rue("LES LOYERS SONT GELES JUSQU'AU PRINTEMPS.");
    let diff = 0, hors = 0;
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) if (a[y * W + x] !== b[y * W + x]) { diff++; if ((x < 126 || x > 126 + 98 || y < 290 - 8 - 46 - 22 || y > 290 - 8 - 22) && y < 270) hors++; }   // (sous 270 : son reflet sur la chaussée mouillée)
    assert.ok(diff > 80, 'le texte change le panneau');
    assert.equal(hors, 0, 'seul le panneau change');
});

// ── Le boulevard (étape 9) : le cinéma dégagé, le kiosque à musique, l'atelier de couture ──
test("le boulevard : l'escalator à gauche du quai, rien devant le cinéma", () => {
    const rue = calcul.villePixels(false, 'nuit', 5, { version: 'a', lecons: 0, kiosque: false, couture: false })[3];
    const mur = calcul.villePixels(false, 'nuit')[3];
    let pareils = 0, tous = 0;
    for (let y = 0; y < 268; y++) for (let x = 330; x < 418; x++) if (mur[y * W + x]) { tous++; if (rue[y * W + x] === mur[y * W + x]) pareils++; }
    assert.ok(pareils / tous > .9, `le cinéma du mur, presque tel quel (${(100 * pareils / tous).toFixed(0)} %)`);
});

test('le kiosque à musique : Phospho y joue le matin d\'une leçon, le numéro de la leçon sur l\'estrade', () => {
    const K = calcul.VILLE_BOULEVARD.kiosque, rue = d => calcul.villePixels(false, 'nuit', 5, { version: JSON.stringify(d), ...d })[3];
    const vide = rue({ lecons: 0, kiosque: false, couture: false }), sept = rue({ lecons: 7, kiosque: false, couture: false }), joue = rue({ lecons: 7, kiosque: true, couture: false });
    const diff = (a, b, x0, x1, y0 = 0, y1 = H) => { let n = 0; for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) if (a[y * W + x] !== b[y * W + x]) n++; return n; };
    assert.ok(diff(vide, sept, K.x, K.x + K.w, 262, 268) > 10, 'le numéro de la leçon');
    assert.ok(diff(sept, joue, K.x, K.x + K.w + 2) > 60, 'Phospho et son thérémine');
    assert.equal(diff(sept, joue, 0, K.x - 2) + diff(sept, joue, K.x + K.w + 8, W, 0, 280), 0, 'rien d\'autre ne change');
});

test("l'atelier de couture : un mannequin sous un drap tant qu'il coud, une vitrine éclairée pour la tenue", () => {
    const V = calcul.VILLE_BOULEVARD.vitrine, rue = c => calcul.villePixels(false, 'nuit', 5, { version: String(c), lecons: 0, kiosque: false, couture: c })[3];
    const a = rue(false), b = rue(true);
    let drap = 0;
    for (let y = 0; y < H; y++) for (let x = 97; x < 129; x++) if (a[y * W + x] !== b[y * W + x]) drap++;
    assert.ok(drap > 40, `le drap (${drap} pixels)`);
    for (let y = V.y; y < V.y + V.h; y++) for (let x = V.x; x < V.x + V.w; x++) assert.ok(a[y * W + x], `la vitrine est peinte sous la tenue (${x}, ${y})`);
    let lettres = 0;
    for (let y = 244 - 22; y < 251 - 22; y++) for (let x = 97; x < 129; x++) if (a[y * W + x] - 1 === 11) lettres++;
    assert.ok(lettres > 30, "l'enseigne COUTURE");
});

test('les dessins seuls du boulevard : la marquise dans sa case, la note dans la sienne', () => {
    const M = calcul.VILLE_BOULEVARD.marquise;
    const m = t => calcul.villePixels(false, 'nuit', 'boulevard', { partie: 'marquise', texte: t })[3];
    const a = m('TA JOURNEE');
    assert.equal(compte(a), compte(a, M.x, M.y, M.x + M.w, M.y + M.h), 'rien hors de la marquise');
    assert.notDeepEqual(a, m('COMPLET'));
    const n = calcul.villePixels(false, 'nuit', 'boulevard', { partie: 'note' })[3];
    assert.ok(compte(n, 0, 0, 6, 7) > 8 && compte(n) === compte(n, 0, 0, 6, 7));
});

// ── Les jardins (étape 10) : ils poussent, l'allée des disques d'or ──
test('les jardins poussent avec les jours de musique d\'affilée, sans toucher aux boutiques', () => {
    const rue = d => calcul.villePixels(false, 'nuit', 6, { version: JSON.stringify(d), serie: 5, disques: [], ...d })[3];
    const jeune = rue({ pousse: 0 }), moyen = rue({ pousse: 30 }), plein = rue({ pousse: 200 });
    const feuilles = L => { let n = 0; for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) if (L[y * W + x] - 1 === 13) n++; return n; };   // SAT : les feuilles
    assert.ok(feuilles(jeune) < feuilles(moyen) && feuilles(moyen) < feuilles(plein), `${feuilles(jeune)} < ${feuilles(moyen)} < ${feuilles(plein)}`);
    assert.deepEqual(rue({ pousse: 200 }), rue({ pousse: 900 }), 'plein, il ne pousse plus');
    // les enseignes des boutiques restent lisibles
    for (let y = 290 - 30 - 22 + 1; y < 290 - 22 - 5; y++) for (const [x0, x1] of [[14, 98], [108, 204]]) for (let x = x0; x < x1; x++)   // (au pied : les fleurs)
        if (jeune[y * W + x] !== plein[y * W + x] && Math.abs(x - 98) > 4) assert.fail(`boutique touchée (${x}, ${y})`);
});

test("l'allée des disques d'or : un disque par numéro 1, un socle vide en attendant", () => {
    const rue = n => calcul.villePixels(false, 'nuit', 6, { version: 'd' + n, pousse: 0, serie: 0, disques: Array.from({ length: n }, (_, i) => ({ artiste: 'A' + i, titre: 'T' })) })[3];
    const or = L => { let c = 0; for (let y = 290 - 22 - 20; y < 290 - 22 - 9; y++) for (let x = 500; x < W; x++) if (L[y * W + x] - 1 === 11) c++; return c; };
    assert.equal(or(rue(0)), 0, 'pas de disque');
    assert.ok(or(rue(1)) > 10 && or(rue(3)) > 2.5 * or(rue(1)) && or(rue(12)) > or(rue(3)), `${or(rue(1))}, ${or(rue(3))}, ${or(rue(12))}`);
});

test('le panneau de la série en cours', () => {
    const a = calcul.villePixels(false, 'nuit', 6, { version: 's1', pousse: 0, serie: 18, disques: [] })[3], b = calcul.villePixels(false, 'nuit', 6, { version: 's2', pousse: 0, serie: 25, disques: [] })[3];
    let diff = 0;
    for (let i = 0; i < W * H; i++) if (a[i] !== b[i] && i / W < 270) { diff++; const x = i % W; assert.ok(x >= 200 && x < 250, `seul le panneau change (${x})`); }   // (plus bas : son reflet)
    assert.ok(diff > 5);
});

// ── Chez Phospho et le mur de la chambre (étape 11) ──
test('chez Phospho : sa chambre par ses fenêtres, le feu de sa cheminée à part', () => {
    const rue = calcul.villePixels(false, 'nuit', 7)[3], feu = calcul.villePixels(false, 'nuit', 'chez', { partie: 'feu' })[3];
    let palettes = 0;
    for (let y = 228 - 22; y < 242 - 22; y++) for (let x = 224; x < 236; x++) if ([11 + 1, 10 + 1].includes(rue[y * W + x])) palettes++;
    assert.ok(palettes >= 6, `le tableau de gare à la fenêtre de gauche (${palettes})`);
    let dedans = 0, dehors = 0;
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) if (feu[y * W + x]) { if (x >= 276 && x < 288 && y >= 228 - 22 && y < 242 - 22) dedans++; else dehors++; }
    assert.ok(dedans >= 10, 'le feu, dans la fenêtre de droite');
    assert.ok(dehors < 120, `et son halo seulement autour (${dehors})`);
});

test('le mur de la chambre : la rame du morceau en cours, éteinte en pause ; sans morceau, le mur d\'avant', () => {
    const avant = calcul.villePrete('nuit')[3], mur = d => calcul.villePixels(false, 'nuit', undefined, d)[3];
    assert.deepEqual(mur(null), avant, 'sans données : le mur ne change pas');
    const joue = mur({ texte: 'THEODORA - KO TOU', eteint: false }), pause = mur({ texte: 'THEODORA - KO TOU', eteint: true });
    let titre = 0;
    for (let y = 192 - 15 + 9; y < 192 - 15 + 14; y++) for (let x = 118; x < 316; x++) if (joue[y * W + x] - 1 === 9) titre++;
    assert.ok(titre > 25, `le titre sur le flanc (${titre}), en partie derrière les immeubles`);
    const vitres = L => L.filter(v => v === 14 + 1).length;
    assert.ok(vitres(pause) < vitres(joue) - 50, 'en pause, les fenêtres de la rame sont éteintes');
    let ailleurs = 0;
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) if (joue[y * W + x] !== avant[y * W + x] && (x < 100 || x > 340 || y < 150 || y > 215)) ailleurs++;
    assert.ok(ailleurs < 60, `seule la rame change (${ailleurs})`);
});
