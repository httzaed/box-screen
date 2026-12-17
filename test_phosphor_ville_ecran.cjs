// L'écran de la ville de Phospho (touche Y, dossier ui/ville/, PLAN_VILLE.md étape 1).
// Vérifie : la place du bloc (avant le dressing, ses touches passent en premier), la touche Y libre ailleurs, le dessin repris
// du mur de la chambre (window.chambre.villePrete, pas un deuxième calcul), le défilement (le ciel ne bouge pas, la rue passe
// d'un écran par quartier, le tour de la ville), et les règles des pièces (seul transform bouge, pas de filtre CSS).
// Lancer : node --test test_phosphor_ville_ecran.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const test = require('node:test');
const vm = require('node:vm');

const page = require('./ui_assemble.cjs').page();
const lire = f => fs.readFileSync(f, 'utf8');
const js = lire('ui/ville/ville.js'), css = lire('ui/ville/ville.css'), html = lire('ui/ville/ville.html');

// Les fonctions de calcul du bloc (sans page) : les quartiers, le décalage des plans, le chemin sur le tour.
const calcul = {};
vm.runInNewContext(js.slice(js.indexOf('  const QUARTIERS'), js.indexOf('  let open = false')) +
  '\nObject.assign(calcul, { QUARTIERS, N, COPIES, VITESSE, decalage, quartierDe, chemin });', { calcul, Math });

test('le bloc de la ville est juste avant le dressing, ses touches passent en premier', () => {
  const v = page.indexOf('<!-- ── La ville de Phospho (touche Y)'), d = page.indexOf('<!-- ── Le dressing de Phospho (touche H)');
  assert.ok(v > 0 && v < d);
  assert.ok(page.indexOf('<div id="ville"') > v && page.indexOf('<div id="ville"') < d);
  assert.match(js, /window\.addEventListener\('keydown', [\s\S]*\}, true\);\s*\}\)\(\);\s*$/, 'touches lues à la capture, comme le dressing');
});

test("la touche Y n'est prise nulle part ailleurs", () => {
  const autres = page.slice(0, page.indexOf('<!-- ── La ville de Phospho (touche Y)')) + page.slice(page.indexOf('<!-- ── Le dressing de Phospho (touche H)'));
  assert.doesNotMatch(autres, /(k|key|e\.key)\s*===\s*'y'|KeyY/);
  assert.match(page, /<span class="kc">Y<\/span><\/dt><dd>Ville de Phospho<\/dd>/, "la touche est dans l'aide (?)");
});

test('le dessin est celui du mur de la chambre, calculé une seule fois', () => {
  assert.ok(page.includes('villePalette, villePhase: phase, villeTaille: { W: VILLE_W, H: VILLE_H },'), 'window.chambre donne la ville du mur');
  assert.match(js, /ch\.villePrete\(ph\)/);
  assert.doesNotMatch(js, /villePixels\(/, "l'écran ne recalcule pas la ville lui-même");
  assert.match(js, /cv\.width = W \* COPIES/, 'la toile suit la taille du dessin');
  const toiles = [...html.matchAll(/<canvas class="vl-art vl-l(\d)" width="(\d+)" height="(\d+)"/g)];
  assert.deepEqual(toiles.map(t => Number(t[1])), [0, 1, 2, 3, 3, 3], 'trois plans de fond, puis la rue en trois cases');
  for (const t of toiles.slice(0, 3)) { assert.equal(Number(t[2]), 640 * calcul.COPIES); assert.equal(Number(t[3]), 360); }
  for (const t of toiles.slice(3)) { assert.equal(Number(t[2]), 640); assert.equal(Number(t[3]), 360); }
  assert.match(html, /<div class="vl-pl vl-rue">/);
});

test('chaque quartier a sa rue, calculée au calme et jamais en route', () => {
  assert.match(js, /ch\.villeRue\(ph, q, donnees\(q\)\)/, 'la rue vient de la chambre (ville_quartiers.js), avec les données du quartier');
  assert.match(js, /fetch\('\/api\/ville'/, 'les données viennent de ville.py');
  assert.match(js, /const SECTIONS = \[null, 'artistes', null, 'mairie', 'arene', 'boulevard', 'jardins', null\];/, 'chaque quartier lit sa partie');
  assert.match(js, /dansCase\.set\(cv, cleCase\(q\)\)/, 'une rue dont les données changent est repeinte');
  assert.ok(page.includes('villePrete, villeRue, villeRuePrete, villeRame, villeTablier, villeEscalators, villeMarches, villeSprite, villeVehicules, villeTrafic, villeTraficRegles: VILLE_TRAFIC, villeArene: VILLE_ARENE, villeBoulevard: VILLE_BOULEVARD, villePalette'), 'window.chambre donne les rues, la rame, le tablier, les escalators et les dessins de l\'arène');
  assert.match(js, /requestIdleCallback/, 'les rues qui manquent sont calculées au calme');
  assert.match(js, /function aller\(c\) \{[\s\S]{0,400}ch\.villeRue\(ph, mod\(q\), donnees\(mod\(q\)\)\)/, 'le trajet est calculé avant de partir');
  assert.match(js, /pos = N - 1, cible = N - 1/, 'on arrive chez Phospho');
  // Les mêmes quartiers, dans le même ordre, ici et dans le dessin (en capitales sans accent)
  const dessin = page.match(/const QUARTIERS_NOMS = \[([^\]]+)\]/)[1].match(/'([^']+)'/g).map(m => m.slice(1, -1));
  assert.deepEqual(dessin, [...calcul.QUARTIERS].map(q => q.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toUpperCase()));
});

test('les 8 quartiers du tour, dans l\'ordre du plan', () => {
  assert.deepEqual([...calcul.QUARTIERS], ['Labo', 'Artistes', 'Gare', 'Mairie', 'Arène', 'Boulevard', 'Jardins', 'Chez Phospho']);
  assert.equal(calcul.quartierDe(0), 0);
  assert.equal(calcul.quartierDe(8), 0, 'après Chez Phospho, on revient au labo');
  assert.equal(calcul.quartierDe(-1), 7);
  assert.equal(calcul.quartierDe(2.4), 2);
  assert.equal(calcul.chemin(7, 0), 1, 'de Chez Phospho au labo : un pas vers la droite');
  assert.equal(calcul.chemin(0, 7), -1);
  for (let de = 0; de < 8; de++) for (let vers = 0; vers < 8; vers++) {
    const d = calcul.chemin(de, vers);
    assert.ok(d >= -3 && d <= 4, `chemin ${de} → ${vers} : ${d}`);
    assert.equal(calcul.quartierDe(de + d), vers);
  }
});

test('le défilement : le ciel reste, la rue passe d\'un écran par quartier, le fond moins vite', () => {
  const L = 1920;
  assert.deepEqual([...calcul.VITESSE], [0, 0.25, 0.5, 1]);
  for (const p of [-9, -2.5, -1, 0, 0.3, 1, 3.7, 8, 15]) for (const v of calcul.VITESSE) {
    const d = calcul.decalage(p, v, L);
    assert.ok(d >= 0 && d < L, `décalage hors du dessin (${p}, ${v}) : ${d}`);
  }
  for (const p of [0, 0.5, 3, -4]) assert.equal(calcul.decalage(p, 0, L), 0, 'le ciel ne bouge pas');
  for (const p of [-3, 0, 1, 2, 7]) assert.equal(calcul.decalage(p, 1, L), 0, 'à un quartier pile, la rue retombe juste');
  assert.equal(calcul.decalage(1, 0.5, L), L / 2);
  assert.equal(calcul.decalage(0.5, 1, L), L / 2);
  // Le plan qui défile le plus (rue) plus la dérive des nuages ne laissent jamais de vide sur un écran 32/9.
  assert.ok(calcul.COPIES * L - 2 * L >= L * 2, 'assez de dessins bout à bout');
  assert.match(css, /@keyframes vl-drift\{to\{transform:translateX\(-25%\)\}\}/, 'la dérive des nuages fait un dessin (1 sur 4)');
});

test('règles des pièces : seul transform bouge, pas de filtre CSS, une seule pièce à la fois', () => {
  assert.doesNotMatch(css, /filter\s*:/);
  const classes = [...css.matchAll(/#ville \.([a-z]+)-/g), ...[...html.matchAll(/class="([^"]+)"/g)].flatMap(m => m[1].split(' ').map(c => [0, c.split('-')[0]]))].map(m => m[1]);
  assert.ok(classes.length && classes.every(c => c === 'vl'), 'classes vl- seulement : ' + [...new Set(classes)]);
  assert.match(css, /body\.valo #ville\{[^}]*--sig:#ff2b3f/, 'en mode Valorant, la même ville passe au rouge');
  assert.match(js, /plans\[n\]\.style\.transform = `translate3d\(/);
  assert.match(js, /rue\.style\.transform = viaduc\.style\.transform = premier\.style\.transform = `translate3d\(/, 'le tablier, la rue et le premier plan bougent ensemble');
  assert.match(js, /el\.style\.transform = `translate3d\([^`]*skewY\(/, 'chaque voiture ne bouge que par transform, penchée sur la pente');
  assert.match(js, /escal\.style\.transform = `translate3d\(/, 'les marches des escalators suivent la rue');
  assert.doesNotMatch(js.slice(js.indexOf('function poserEscalators'), js.indexOf("// ── L'arène (étape 6")), /requestAnimationFrame|setInterval/, 'les marches : aucun calcul à chaque image');
  for (const piece of ['chambre', 'labo', 'dressing']) assert.match(js, new RegExp(`window\\.${piece}\\.hide\\(\\)`), `ouvrir la ville ferme ${piece}`);
  for (const cl of ['chambre-open', 'labo-ici', 'dressing-ici']) assert.ok(js.includes(`'${cl}'`), `la ville se ferme quand ${cl} arrive`);
  assert.match(css, /body\.ville-ici #bonhomme\{z-index:9002!important\}/, 'Phospho passe au-dessus');
});

test('la rame roule entre le tablier et les immeubles, avec le morceau en cours', () => {
  const v = html.indexOf('class="vl-pl vl-viaduc"'), r = html.indexOf('id="vl-rame"'), u = html.indexOf('class="vl-pl vl-rue"'), e = html.indexOf('id="vl-escal"');
  assert.ok(v > 0 && v < r && r < u && u < e, 'tablier, puis rame, puis rue, puis les marches des escalators');
  assert.match(js, /window\.chambre\.villeRame\(ph, m\.texte \|\| ' '\)/, 'la rame est dessinée par la chambre, avec son texte');
  assert.match(js, /const LARGE = 640, TOUR = N \* LARGE, QUAI = 320, GARE = 2 \* LARGE \+ QUAI;/, 'le tour, les stations, la gare');
  assert.match(js, /if \(!m\.texte\) return GARE;/, 'rien ne joue : en gare');
  assert.match(js, /return GARE \+ Math\.min\(1, p \/ m\.duree\) \* TOUR;/, 'pendant le morceau : un tour de la ville');
  // Le texte du flanc : capitales sans accent, artiste puis titre
  const texte = vm.runInNewContext(js.slice(js.indexOf('  const texteRame = '), js.indexOf('  // Ce qui joue, lu dans')) + '\ntexteRame("Beyoncé", "Ko Tou & co $")', {});
  assert.equal(texte, 'BEYONCE - KO TOU CO S');
});

// ── La rame sur la pente, et en pause (demande de Hedi, 11 décembre) : le code de la rame tourne seul, sans page ──
function rameSeule() {
  const anims = [], tablier = x => 100 + 0.25 * (x - 300);              // une pente fictive : 0,25 pixel par pixel
  const toile = () => ({ className: '', style: {}, width: 0, height: 0, append() {},
    getContext: () => ({ createImageData: (w, h) => ({ data: new Uint8ClampedArray(w * h * 4) }), putImageData() {} }),
    animate(frames, opts) { const a = { frames, opts, cancel() { a.annulee = true; } }; anims.push(a); return a; } });
  const voitures = [0, 1, 2].map(c => ({ x: c ? 1 + 66 * c : 0, w: c < 2 ? (c ? 66 : 67) : 110, a: 13 + 66 * c, b: 53 + 66 * c }));
  const R = { allumee: new Uint8Array(210 * 30), eteinte: new Uint8Array(210 * 30), w: 210, h: 30, x: 39, y: 60, voitures, ref: 82 };
  const ctx = { Math, Number, String, performance: { now: () => 0 }, anims,
    document: { createElement: toile }, rameCv: { hidden: true, append() {} }, root: { clientWidth: 1920 }, largeur: () => 1920,
    window: { chambre: { villeRame: () => R, villeTablier: tablier } }, shortTrack: t => t,
    N: 8, open: true, pos: 0, ph: 'nuit', pal: Array.from({ length: 17 }, () => [0, 0, 0]), still: { matches: false },
    state: { music_on: true, position: 0, duration: 200 }, liveLyrics: { active: true, artist: 'Theodora', title: 'Ko Tou' } };
  vm.runInNewContext(js.slice(js.indexOf('  // ── La rame : le morceau en cours'), js.indexOf("  // ── Entrée et sortie")) +
    '\nglobalThis.R = { avancerRame, placerRame, get x() { return rameX; }, set x(v) { rameX = v; }, get v() { return rameV; }, get lumiere() { return lumiere; }, voits, FREIN, CLIGNE_OFF, CLIGNE_ON };', ctx);
  return ctx;
}

test('chaque voiture est posée sur la pente : le milieu de ses bogies sur le tablier, penchée comme lui', () => {
  const c = rameSeule(), R = c.R;
  R.avancerRame(0);
  R.x = 400; R.placerRame();
  const s = 3;                                                            // 1920 / 640
  for (const [i, v] of [[0, { a: 13, b: 53 }], [1, { a: 79, b: 119 }]]) {
    const t = R.voits[i].el.style.transform, m = t.match(/translate3d\((-?\d+)px,(-?\d+)px,0\) skewY\((-?[\d.]+)rad\)/);
    assert.ok(m, t);
    const gauche = 400 - 105, ya = 100 + .25 * (gauche + v.a - 300), yb = 100 + .25 * (gauche + v.b - 300);
    assert.ok(Math.abs(Number(m[2]) - (ya + yb) / 2 * s) <= 1, `voiture ${i} : à la hauteur du tablier`);
    assert.ok(Math.abs(Number(m[3]) - Math.atan(.25)) < 1e-3, `voiture ${i} : penchée comme le tablier`);
  }
});

test('pause : les fenêtres clignotent puis s\'éteignent, la rame ralentit puis s\'arrête ; au play tout repart', () => {
  const c = rameSeule(), R = c.R;
  let t = 0;
  const avance = (s) => { for (const fin = t + s * 1000; t < fin; t += 16) { c.state.position += .016; R.avancerRame(t); } };
  avance(20);                                                             // elle rattrape le morceau
  assert.equal(R.lumiere, true);
  const v0 = R.v;
  assert.ok(v0 > 10, `elle roule (${v0})`);
  c.state.music_on = false;                                               // pause
  const x0 = R.x;
  for (let k = 0; k < 4; k++) { R.avancerRame(t += 16); }
  assert.equal(R.lumiere, false, 'les lumières s\'éteignent');
  const off = c.anims.filter(a => a.frames.length === R.CLIGNE_OFF.length && a.frames.at(-1).opacity === 0);
  assert.equal(off.length, 3, 'chaque voiture clignote puis s\'éteint');
  assert.ok(off.every(a => a.opts.duration === R.FREIN * 1000), 'le clignotement dure le freinage');
  assert.ok(R.v > 0 && R.v < v0, 'elle ralentit');
  for (let k = 0; k < (R.FREIN * 1000) / 16 + 5; k++) R.avancerRame(t += 16);
  assert.equal(R.v, 0, 'elle s\'arrête');
  const arret = R.x;
  assert.ok(arret > x0 && arret - x0 < v0 * R.FREIN, `elle a freiné sur ${Math.round(arret - x0)} pixels, là où elle était`);
  for (let k = 0; k < 120; k++) R.avancerRame(t += 16);
  assert.equal(R.x, arret, 'en pause, elle ne bouge plus');
  c.state.music_on = true;                                                // play
  R.avancerRame(t += 16);
  assert.equal(R.lumiere, true, 'les lumières se rallument');
  assert.ok(c.anims.some(a => a.frames.length === R.CLIGNE_ON.length && a.frames.at(-1).opacity === 1), 'en clignotant un peu');
  avance(3);
  assert.ok(R.x > arret && R.v > 0, 'elle repart');
});

test('les escalators : la même planche partout, sur la même horloge, rien à calculer à chaque image', () => {
  const bout = js.slice(js.indexOf('function poserCase'), js.indexOf("// ── L'arène (étape 6"));
  assert.match(bout, /img\.src = marches\.url/, 'chaque volée montre la même planche');
  assert.match(bout, /easing: `steps\(\$\{marches\.images\}\)`/, 'les marches avancent d\'un pixel à la fois');
  assert.match(bout, /a\.startTime = 0;/, 'toutes les volées sur la même horloge');
  assert.match(bout, /if \(slot\.dataset\.cle === cle\) return;/, 'une case qui montre déjà le bon quartier est gardée');
  assert.match(js, /voulus\.forEach\(\(q, i\) => poserCase\(slots\[i\], q\)\);/, 'les marches suivent les cases de la rue');
  assert.match(css, /#ville \.vl-esc\.vl-gauche\{transform:scaleX\(-1\)\}/, 'une volée vers la gauche : la même, retournée');
  assert.match(js, /if \(still\.matches \|\| !img\.animate\) continue;/, 'mouvement réduit : les marches ne bougent pas');
});

// ── L'arène (étape 6) : le match vu par la page (valState), et ce que l'arène montre ──
function areneSeule() {
  const horloge = { t: 1_800_000_000_000 };
  const ctx = { Math, Number, String, Array, Object, isNaN, setInterval() {}, open: true, pos: 0, busy: false, still: { matches: false },
    quartierDe: p => ((Math.round(p) % 8) + 8) % 8, window: {}, valState: { live: { state: 'MENUS' }, matches: [] },
    Date: { now: () => horloge.t, parse: s => Date.parse(s) } };
  vm.runInNewContext(js.slice(js.indexOf("  // ── L'arène (étape 6 du plan)"), js.indexOf('  // ── Le boulevard (étape 9 du plan)')) +
    '\nglobalThis.A = { suivreMatch, etatArene, get match() { return match; }, FIN_VUE, FEUX };', ctx);
  return { ctx, A: ctx.A, horloge, live: (state, a, b) => { ctx.valState.live = { state, score_ally: a ?? null, score_enemy: b ?? null }; ctx.A.suivreMatch(); } };
}

test("l'arène pendant un match : VS à la sélection, puis le score de la manche", () => {
  const { A, live, horloge } = areneSeule();
  assert.equal(A.etatArene(horloge.t).etat, 'eteinte', 'hors partie : éteinte');
  live('PREGAME');
  assert.deepEqual({ ...A.etatArene(horloge.t) }, { etat: 'match', texte: 'VS' });
  live('INGAME', 7, 5);
  assert.deepEqual({ ...A.etatArene(horloge.t) }, { etat: 'match', texte: '7-5' });
});

test("victoire : le stade reste allumé jusqu'à ce que tu arrives, puis le feu d'artifice, puis il s'éteint", () => {
  const { ctx, A, live, horloge } = areneSeule();
  live('INGAME', 13, 9); live('MENUS');
  assert.equal(A.match.fin.resultat, 'victoire');
  ctx.pos = 2;                                                            // tu es à la gare
  horloge.t += 60_000;
  assert.deepEqual({ ...A.etatArene(horloge.t) }, { etat: 'attente', texte: '13-9' });
  ctx.pos = 4;                                                            // tu arrives à l'arène
  assert.equal(A.etatArene(horloge.t).etat, 'victoire');
  horloge.t += A.FEUX + 1;
  assert.equal(A.etatArene(horloge.t).etat, 'eteinte', 'le feu d\'artifice ne dure pas');
});

test("défaite : les lumières s'éteignent une à une ; trop tard (15 min), il n'y a plus rien à voir", () => {
  const { ctx, A, live, horloge } = areneSeule();
  ctx.pos = 4;
  live('INGAME', 9, 13); live('MENUS');
  assert.deepEqual({ ...A.etatArene(horloge.t) }, { etat: 'defaite', texte: '9-13' });
  horloge.t += 20_000;
  assert.equal(A.etatArene(horloge.t).etat, 'eteinte');
  const b = areneSeule();
  b.live('INGAME', 13, 2); b.live('MENUS');
  b.horloge.t += b.A.FIN_VUE + 1; b.ctx.pos = 4;
  assert.equal(b.A.etatArene(b.horloge.t).etat, 'eteinte', 'plus de 15 min après : rien');
});

test("la page ouverte après le match : le dernier match de l'historique, s'il vient de finir", () => {
  const { ctx, A, horloge } = areneSeule();
  const fin = horloge.t - 5 * 60_000;
  ctx.valState.matches = [{ started_at: new Date(fin - 1800_000).toISOString(), duration_s: 1800, result: 'loss', rounds_won: 8, rounds_lost: 13 }];
  A.suivreMatch();
  assert.equal(A.match.fin.resultat, 'defaite');
  assert.equal(A.etatArene(horloge.t).texte, '8-13');
  const vieux = areneSeule();
  vieux.ctx.valState.matches = [{ started_at: new Date(vieux.horloge.t - 3 * 3600_000).toISOString(), duration_s: 1800, result: 'win', rounds_won: 13, rounds_lost: 3 }];
  vieux.A.suivreMatch();
  assert.equal(vieux.A.match.fin, null, 'un vieux match ne rallume rien');
});

test("l'arène dans la page : seuls transform et opacité bougent, la foule et les feux sur des planches partagées", () => {
  const bout = js.slice(js.indexOf("  // ── L'arène (étape 6 du plan)"), js.indexOf('  // ── Le défilement'));
  assert.doesNotMatch(bout, /requestAnimationFrame/, 'aucun calcul à chaque image');
  assert.match(bout, /img\.src = planches\.feu/); assert.match(bout, /img\.src = planches\.foule/);
  assert.match(bout, /b\.startTime = 0;/, 'les pas de la foule sur la même horloge');
  assert.match(bout, /if \(texte !== arene\.scoreTexte\)/, 'le score se repeint seulement quand il change');
  assert.match(css, /#ville \.vl-lum\{opacity:0\}/, 'éteint au départ');
});

// ── Le boulevard (étape 9) : le soir, la marquise et la file du cinéma ──
function boulevardSeul() {
  const ecoute = {}, memoire = {};
  const ctx = { Math, Number, String, Array, Date, setInterval() {}, open: false, still: { matches: false },
    window: { addEventListener: (n, f) => { ecoute[n] = f; } }, localStorage: { getItem: k => memoire[k] ?? null, setItem: (k, v) => { memoire[k] = v; } } };
  vm.runInNewContext(js.slice(js.indexOf('  // ── Le boulevard (étape 9 du plan)'), js.indexOf('  // ── Le défilement')) + '\nglobalThis.B = { etatBoulevard };', ctx);
  return { B: ctx.B, ecoute, memoire };
}

test('le cinéma du boulevard : le soir, « TA JOURNEE » et la file ; « COMPLET » quand tu as vu le générique', () => {
  const { B, ecoute, memoire } = boulevardSeul();
  assert.deepEqual({ ...B.etatBoulevard(14) }, { marquise: null, file: false }, 'le jour : la marquise du mur');
  assert.deepEqual({ ...B.etatBoulevard(21) }, { marquise: 'TA JOURNEE', file: true });
  ecoute['generique-fin']({ detail: { fin: false } });
  assert.equal(B.etatBoulevard(21).marquise, 'TA JOURNEE', 'générique fermé avant la fin : rien');
  ecoute['generique-fin']({ detail: { fin: true } });
  assert.deepEqual({ ...B.etatBoulevard(21) }, { marquise: 'COMPLET', file: false });
  assert.ok(memoire['ville-generique'], 'gardé pour la soirée');
  const b2 = boulevardSeul();
  assert.equal(b2.B.etatBoulevard(23).marquise, 'TA JOURNEE', 'un autre écran ne l\'a pas vu');
});

test('le mur de la chambre écrit le titre comme la rame de la ville, et chez Phospho son feu vacille', () => {
  const murs = fs.readFileSync(require('node:path').join(__dirname, 'ui', 'chambre', 'murs.js'), 'utf8');
  for (const regle of [".normalize('NFD')", "toUpperCase()", ".replace(/\\$/g, 'S').replace(/[^A-Z0-9 .-]/g, ' ').replace(/\\s+/g, ' ').trim()"])
    assert.ok(murs.includes(regle) && js.includes(regle), `même texte sur les deux rames : ${regle}`);
  assert.match(murs, /if \(n < 3 && !tout\) return;/, 'un morceau qui change ne redessine que la rue du mur');
  assert.match(js, /if \(q === CHEZ\) poserChez\(slot\);/);
  assert.match(js.slice(js.indexOf('function poserChez')), /a\.startTime = 0;/);
});

test('la circulation : les véhicules font le tour de la ville, sur la même horloge, par transform seulement', () => {
  // Les deux copies d'un véhicule, à un tour d'écart, roulent de -marge à 2 tours - marge. On fait rouler le temps : chaque copie
  // est là où le véhicule doit être sur le tour, et l'écran (un tour au plus, plus sa largeur) voit toujours l'une des deux.
  const bloc = js.slice(js.indexOf('  const vueTrafic'), js.indexOf('  function poserTrafic'));
  const c = {};
  vm.runInNewContext('const LARGE = 640, TOUR = 5120;\n' + bloc + '\nObject.assign(c, { trajet, vueTrafic });', { c, Math });
  const TOUR = 5120, marge = 200, mod = (a, m) => ((a % m) + m) % m;
  for (const [sens, vitesse] of [[-1, 34], [1, 42]]) for (const x of [0, 77, 2600, 5119]) {
    const copies = [0, 1].map(k => c.trajet(x, k, sens, vitesse, marge));
    for (let t = 0; t < 400000; t += 3917) {
      const u = copies.map(p => { const f = mod(p.depart + t / p.duree, 1); return p.de + (p.a - p.de) * f; });
      const monde = mod(x + sens * vitesse * t / 1000, TOUR);
      for (const v of u) {
        assert.ok(v >= -marge - 1e-6 && v <= 2 * TOUR - marge + 1e-6);
        assert.ok(Math.abs(mod(v - monde + 1, TOUR) - 1) < 1e-3, `sens ${sens}, x ${x}, t ${t} : ${v} au lieu de ${monde}`);
      }
      assert.ok(Math.abs(mod(u[1] - u[0], 2 * TOUR) - TOUR) < 1e-3, 'les deux copies sont à un tour l\'une de l\'autre');
      for (const P of [0, 1500, 4900]) if (mod(monde - P, TOUR) <= 1500) assert.ok(u.some(v => v >= P && v <= P + 1500), `écran à ${P} : le véhicule à ${monde} est visible`);
      // l'écran va de P à P + 1500 au plus : la copie qui y tombe n'est jamais au bord de son trajet (le saut est caché)
      for (const P of [0, 1500, 4900]) for (const v of u) if (v >= P - 120 && v <= P + 1500) assert.ok(v > -marge + 60 && v < 2 * TOUR - marge - 60);
    }
  }
  assert.equal(c.vueTrafic(8), 0); assert.equal(c.vueTrafic(-1), TOUR - 640); assert.equal(c.vueTrafic(2.5), 1600);
  assert.match(js, /a\.startTime = 0;\s+\/\/ la même horloge pour tous/);
  assert.match(js, /iterations: Infinity, iterationStart: t\.depart/);
  assert.match(js, /trafic\.style\.transform = `translate3d\(/);
  assert.match(css, /\.vl-auto\{[^}]*background-image:var\(--planche\)[^}]*will-change:transform/, 'une seule planche pour tous');
  assert.ok(html.indexOf('id="vl-escal"') < html.indexOf('id="vl-trafic"') && html.indexOf('id="vl-trafic"') < html.indexOf('vl-devant'), 'la circulation entre la rue et le premier plan');
  assert.match(js, /peindrePixels\(devants\[cases\.indexOf\(cv\)\], r\.devant, W, H\)/);
});

// ── Les habitants dans la ville (ui/ville/habitants.js) ──
const gensJs = lire('ui/ville/habitants.js'), H = (() => {
  const el = () => ({ addEventListener() {}, style: {}, children: [] }), w = {};
  vm.runInNewContext(gensJs, { window: w, document: { getElementById: el, createElement: el }, matchMedia: () => ({ matches: false }), Math, Date, Map, setInterval() {}, clearInterval() {} });
  return w.villeHabitants.calcul;
})();
const FONDATEURS = [...lire('phospho_habitants.toml').matchAll(/id = "(\w+)"[\s\S]*?quartier = (\d)[\s\S]*?dort = \[(\d+), (\d+)\](?:\nailleurs = \[(.*)\])?/g)].map(m => ({ id: m[1], quartier: +m[2], dort: [+m[3], +m[4]],
  ailleurs: [...(m[5] || '').matchAll(/de = (\d+), a = (\d+), quartier = (\d)/g)].map(a => ({ de: +a[1], a: +a[2], quartier: +a[3] })) }));

test('habitants : chacun a ses deux endroits, et des heures qui tiennent debout', () => {
  assert.equal(FONDATEURS.length, 12);
  for (const f of FONDATEURS) {
    const [a, b] = H.ENDROITS[f.id];
    assert.ok(a >= 40 && a <= 600 && b >= 40 && b <= 600, f.id);
    for (const x of f.ailleurs) assert.equal(H.lieuDe(f, x.de), x.quartier, f.id + ' dort quand il devrait être ailleurs');
    assert.equal(H.lieuDe(f, f.dort[0]), null);
  }
  const soir = FONDATEURS.filter(f => H.lieuDe(f, 0.5) != null);
  assert.equal(soir.length, 12, 'à minuit et demi, tout le monde est encore dehors');
  const bilal = FONDATEURS.find(f => f.id === 'bilal');
  assert.equal(H.lieuDe(bilal, 12.5), 6); assert.equal(H.lieuDe(bilal, 15), 1);
});

test('habitants : ils marchent sans jamais se téléporter, et restent dans leur rue', () => {
  for (const f of FONDATEURS) for (const q of [f.quartier, ...f.ailleurs.map(a => a.quartier)]) {
    const avec = FONDATEURS.filter(o => o.quartier === q || o === f).map(o => o.id);
    let x = null;
    for (let T = 0; T < H.CYCLE * 2; T += .1) {
      const e = H.etatHabitant(f, T, q, avec);
      if (x != null) assert.ok(Math.abs(e.x - x) < 4, `${f.id} saute à ${T.toFixed(1)} s dans le quartier ${q} (${x} puis ${e.x})`);
      assert.ok(e.x > 20 && e.x < 620);
      x = e.x;
    }
  }
});

test('habitants : au point de rencontre, un seul parle à la fois', () => {
  const avec = FONDATEURS.filter(f => f.quartier === 6);
  let dit = 0;
  for (let T = 0; T < H.CYCLE; T += .25) { const n = avec.filter(f => H.etatHabitant(f, T, 6, avec.map(a => a.id)).parle).length; assert.ok(n <= 1); dit += n; }
  assert.ok(dit > 10, 'ils discutent');
});

test("habitants : l'écran de la ville les appelle, une seule toile, et rien de leurs secrets", () => {
  for (const appel of ['villeHabitants.placer(pos, l)', 'villeHabitants.ouvrir()', 'villeHabitants.fermer()', 'villeHabitants.fermerFiche()']) assert.ok(js.includes(appel), appel);
  assert.ok(html.indexOf('id="vl-gens"') > html.indexOf('vl-devant'), 'devant tout le reste');
  assert.equal(html.split('<canvas class="vl-gens"').length, 2);
  assert.ok(!/secret|camp\b/.test(gensJs));
});
