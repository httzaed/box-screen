// Le jeu de Phospho (phospho_jeu.html) : le langage des bots et la vie du quartier.
// Les fonctions de calcul sont sorties de la page et lancées sans navigateur.
// Lancer : node --test test_phospho_jeu.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const page = fs.readFileSync(path.join(__dirname, 'phospho_jeu.html'), 'utf8');

const debut = page.indexOf('// ── Jeu : fonctions de calcul ──');
const fin = page.indexOf('// ── Jeu : fin des fonctions de calcul ──');
assert.ok(debut > 0 && fin > debut, 'les deux repères « Jeu : fonctions de calcul » doivent rester dans la page');
const contexte = {};
vm.runInNewContext(page.slice(debut, fin) + '\nthis.jeu = jeu;', contexte);
const jeu = contexte.jeu;

// Les objets viennent d'un autre contexte : on les compare par leur texte.
const pareil = (a, b, m) => assert.equal(JSON.stringify(a), JSON.stringify(b), m);
const lire = t => { const r = jeu.lire(t); assert.ok(r.ok, r.erreur && r.erreur.message); return r.programme; };
const faute = t => { const r = jeu.lire(t); assert.equal(r.ok, false, `« ${t} » aurait dû être refusé`); return r.erreur; };
// Fait tourner le quartier un certain temps, par pas de 0,05 s, avec un hasard fixe.
function tourner(etat, secondes) {
    const faits = [];
    for (let i = 0; i < Math.round(secondes / 0.05); i++) faits.push(...jeu.pas(etat, 0.05, () => 0));
    return faits;
}
// Fait tourner le quartier jusqu'à ce qu'un fait de ce type arrive (30 s au plus). Rend ce fait.
function jusqua(etat, type) {
    for (let i = 0; i < 600; i++) { const f = jeu.pas(etat, 0.05, () => 0).find(x => x.type === type); if (f) return f; }
    assert.fail(`aucun fait « ${type} » en 30 s`);
}
// Le temps qu'il faut au bot le plus tenace pour revenir à lui, cœur éteint.
const TOUS_REVENUS = () => jeu.R.soin * 1.45 + 0.5;
const REGLE = 'while alive, if corrupted, stop';
const GARDE = 'while alive:\n    if corrupted:\n        stop\n    work\n';

test('la règle de Hedi se lit sur une ligne', () => {
    pareil(lire(REGLE), [{ type: 'while', non: false, etat: 'alive', corps: [{ type: 'if', non: false, etat: 'corrupted', corps: [{ type: 'action', nom: 'stop' }] }] }]);
});

test('la même règle sur trois lignes donne le même programme', () => {
    pareil(lire('while alive:\n    if corrupted:\n        stop\n'), lire(REGLE));
    pareil(lire('while alive\n  if corrupted\n    stop'), lire(REGLE), 'sans les deux-points, avec un autre retrait');
    pareil(lire('while alive:\n\tif corrupted, stop'), lire(REGLE), 'avec une tabulation et une virgule');
});

test('majuscules, point final et commentaires sont acceptés', () => {
    pareil(lire('While alive, if corrupted, stop.'), lire(REGLE));
    pareil(lire('# ma règle\nwhile alive, if corrupted, stop   # garde-fou\n\n'), lire(REGLE));
});

test('not retourne un état', () => {
    pareil(lire('while alive, if not corrupted, work'), [{ type: 'while', non: false, etat: 'alive', corps: [{ type: 'if', non: true, etat: 'corrupted', corps: [{ type: 'action', nom: 'work' }] }] }]);
});

test('les fautes sont expliquées, avec le numéro de la ligne', () => {
    assert.equal(faute('').ligne, 0);
    assert.match(faute('while alive:\n    wrok').message, /Je ne connais pas le mot « wrok »/);
    assert.equal(faute('while alive:\n    wrok').ligne, 2);
    assert.match(faute('while happy, stop').message, /l'état « happy »/);
    assert.match(faute('while, stop').message, /il faut un état/);
    assert.match(faute('while alive').message, /dis au bot quoi faire/);
    assert.match(faute('while alive:\n    if corrupted:\nstop').message, /dis au bot quoi faire/);
    assert.match(faute('stop, work').message, /rien d'autre sur la ligne/);
    assert.match(faute('stop work').message, /une action à la fois/);
    assert.match(faute('alive').message, /se place après while ou if/);
    assert.match(faute('while alive, stop,').message, /virgule en trop/);
    assert.match(faute('work\n    stop').message, /trop décalée/);
    assert.match(faute('while alive:\n        work\n    stop').message, /trop décalée|alignée/);
});

test('skip n\'est pas encore dans la librairie', () => {
    assert.ok(jeu.PAS_ENCORE.includes('skip'));
    assert.match(faute('while alive, skip').message, /« skip » n'est pas encore dans ta librairie/);
    assert.ok(!jeu.ACTIONS.includes('skip') && !jeu.ETATS.includes('skip') && !jeu.STRUCTURE.includes('skip'));
});

test('le programme du capitaliste fait travailler tout le monde', () => {
    const p = lire(jeu.CAPITALISTE);
    assert.equal(jeu.decider(p, { alive: true, corrupted: true }), 'work');
    assert.equal(jeu.decider(p, { alive: true, corrupted: false }), 'work');
});

test('la règle de Hedi arrête les corrompus, les autres attendent', () => {
    const p = lire(REGLE);
    assert.equal(jeu.decider(p, { alive: true, corrupted: true }), 'stop');
    assert.equal(jeu.decider(p, { alive: true, corrupted: false }), null);
});

test('avec work après le garde-fou, les bots revenus à eux travaillent', () => {
    const p = lire(GARDE);
    assert.equal(jeu.decider(p, { alive: true, corrupted: true }), 'stop');
    assert.equal(jeu.decider(p, { alive: true, corrupted: false }), 'work');
});

test('sans while, une action ne se fait qu\'une fois', () => {
    const p = lire('work'), bot = { alive: true, corrupted: false };
    assert.equal(jeu.decider(p, bot), 'work');
    assert.equal(jeu.decider(p, bot), null);
    assert.equal(jeu.decider(p, bot), null);
    const q = lire('if corrupted, stop\nwork'), b2 = { alive: true, corrupted: true };
    assert.equal(jeu.decider(q, b2), 'stop');
    assert.equal(jeu.decider(q, b2), 'work');
    assert.equal(jeu.decider(q, b2), null);
});

test('avec while, le bot recommence à chaque instant', () => {
    const p = lire(GARDE), bot = { alive: true, corrupted: false };
    for (let i = 0; i < 5; i++) assert.equal(jeu.decider(p, bot), 'work');
    bot.corrupted = true;
    assert.equal(jeu.decider(p, bot), 'stop');
});

test('au début : huit bots corrompus, cœur éteint, programme du capitaliste', () => {
    const e = jeu.nouveau();
    assert.equal(e.bots.length, 8);
    assert.ok(e.bots.every(b => b.corrupted && b.alive && b.cote === 'tour'));
    assert.equal(e.coeur, 0);
    assert.equal(e.reserve, 0);
    assert.equal(jeu.libres(e), 0);
    pareil(e.programme, lire(jeu.CAPITALISTE));
});

test('si on ne change rien, le capitaliste se sert et personne ne revient à soi', () => {
    const e = jeu.nouveau();
    const faits = tourner(e, 60);
    assert.equal(e.coeur, 0);
    assert.ok(e.reserve >= 100, `réserve : ${e.reserve}`);
    assert.equal(jeu.libres(e), 0);
    assert.ok(faits.every(f => f.type === 'vol'));
    assert.equal(jeu.verdict({ coeur: 0, reserve: 0, libres: 0 }, jeu.photo(e)).visage, 'triste');
});

test('une faute ne change pas le programme des bots', () => {
    const e = jeu.nouveau(), avant = JSON.stringify(e.programme);
    assert.equal(jeu.reprogrammer(e, 'while alive, dance').ok, false);
    assert.equal(JSON.stringify(e.programme), avant);
});

test('la règle de Hedi seule : tous reviennent à eux, mais le cœur reste éteint', () => {
    const e = jeu.nouveau();
    tourner(e, 3);
    const avant = jeu.photo(e);
    assert.ok(jeu.reprogrammer(e, REGLE).ok);
    const faits = tourner(e, jeu.R.bilan);
    assert.equal(e.reserve, avant.reserve, 'le capitaliste ne prend plus rien');
    assert.equal(jeu.libres(e), 8);
    const retours = faits.filter(f => f.type === 'libre');
    assert.equal(retours.length, 8);
    assert.equal(retours.map(f => f.libres).join(' '), '1 2 3 4 5 6 7 8', 'ils reviennent un par un');
    assert.equal(e.coeur, 0);
    assert.equal(e.gagne, false);
    const v = jeu.verdict(avant, jeu.photo(e));
    assert.equal(v.visage, 'inquiet');
    assert.equal(v.phrase, 'Ils attendent');
});

test('garde-fou + work : le cœur se rallume et le capitaliste ne prend plus rien', () => {
    const e = jeu.nouveau();
    tourner(e, 3);
    const avant = jeu.photo(e);
    assert.ok(jeu.reprogrammer(e, GARDE).ok);
    tourner(e, jeu.R.bilan);
    assert.equal(jeu.verdict(avant, jeu.photo(e)).visage, 'content');
    let faits = [];
    for (let s = 0; s < 240 && !e.gagne; s += 5) faits = faits.concat(tourner(e, 5));
    assert.ok(e.gagne, `cœur à ${e.coeur} % après ${Math.round(e.temps)} s`);
    assert.ok(e.temps < 150, `trop long : ${Math.round(e.temps)} s`);
    assert.equal(e.coeur, 100);
    assert.equal(e.reserve, avant.reserve);
    assert.equal(jeu.libres(e), 8);
    assert.equal(faits.filter(f => f.type === 'gagne').length, 1);
});

test('coup bas du capitaliste : le garde-fou arrête le bot, qui revient à lui', () => {
    const e = jeu.nouveau();
    assert.ok(jeu.reprogrammer(e, REGLE).ok);       // personne ne travaille : le cœur reste à 0, on isole le coup bas
    tourner(e, TOUS_REVENUS());
    assert.equal(jeu.libres(e), 8);
    assert.ok(e.prochainCoup > 0, 'le premier retour à soi lance le compte à rebours du coup bas');
    const coup = jusqua(e, 'coup');
    assert.ok(Math.abs(e.temps - e.prochainCoup + jeu.R.coup) < 0.1, 'le coup bas suivant est remis à plus tard');
    assert.equal(jeu.libres(e), 7);
    const touche = e.bots.find(b => b.id === coup.bot);
    assert.equal(touche.corrupted, true);
    jeu.pas(e, 0.05, () => 0);
    assert.equal(touche.action, 'stop');
    const faits = tourner(e, TOUS_REVENUS());
    assert.equal(faits.filter(f => f.type === 'libre').length, 1);
    assert.equal(jeu.libres(e), 8);
});

test('sans garde-fou, un bot corrompu de nouveau vole le cœur', () => {
    const e = jeu.nouveau();
    assert.ok(jeu.reprogrammer(e, 'while alive, stop').ok);
    tourner(e, TOUS_REVENUS());
    assert.equal(jeu.libres(e), 8);
    assert.ok(jeu.reprogrammer(e, 'while alive, work').ok);
    const faits = tourner(e, jeu.R.coup + 2 * jeu.R.tour);
    assert.ok(faits.some(f => f.type === 'coup'));
    assert.ok(faits.some(f => f.type === 'vol'), 'le bot corrompu continue de travailler pour le capitaliste');
    assert.ok(e.reserve > 0);
});

test('un bot qui revient à lui en route vers la tour fait demi-tour', () => {
    const e = jeu.nouveau();
    assert.ok(jeu.reprogrammer(e, GARDE).ok);
    const reserve = e.reserve;
    let demiTours = 0;
    for (let i = 0; i < Math.round(TOUS_REVENUS() / 0.05); i++) {
        for (const f of jeu.pas(e, 0.05, () => 0)) {
            if (f.type !== 'libre') continue;
            const b = e.bots.find(x => x.id === f.bot);
            if (b.cote === 'tour' && b.t < 0.5) { assert.equal(b.sens, -1); demiTours++; }
        }
    }
    assert.ok(demiTours > 0);
    tourner(e, jeu.R.tour);
    assert.ok(e.bots.every(b => b.cote === 'coeur' || b.t >= 0.5), 'plus personne ne va vers la tour');
    assert.equal(e.reserve, reserve);
});

test('le temps pour revenir à soi raccourcit quand le cœur se charge', () => {
    assert.equal(jeu.tempsDeSoin({ coeur: 0 }), jeu.R.soin);
    assert.equal(jeu.tempsDeSoin({ coeur: 100 }), jeu.R.soinMin);
    assert.ok(jeu.tempsDeSoin({ coeur: 50 }) < jeu.R.soin && jeu.tempsDeSoin({ coeur: 50 }) > jeu.R.soinMin);
    assert.equal(jeu.tempsDeSoin({ coeur: 0 }, { tenace: 0.5 }), jeu.R.soin / 2);
    const tenaces = jeu.nouveau().bots.map(b => b.tenace);
    assert.equal(new Set(tenaces).size, 8, 'chaque bot a son temps à lui');
    assert.ok(Math.max(...tenaces) <= 1.45 + 1e-9 && Math.min(...tenaces) >= 0.55 - 1e-9);
});

test('le verdict regarde le cœur et les habitants contre ce que prend le capitaliste', () => {
    const v = (a, b) => jeu.verdict(a, b).visage;
    assert.equal(v({ coeur: 0, reserve: 0, libres: 0 }, { coeur: 12, reserve: 0, libres: 8 }), 'content');
    assert.equal(v({ coeur: 10, reserve: 5, libres: 4 }, { coeur: 12, reserve: 9, libres: 4 }), 'triste');
    assert.equal(v({ coeur: 10, reserve: 5, libres: 4 }, { coeur: 20, reserve: 6, libres: 4 }), 'content');
    assert.equal(v({ coeur: 0, reserve: 5, libres: 0 }, { coeur: 0, reserve: 5, libres: 0 }), 'inquiet');
});

test('les boucles partent de l\'arrivée des données et vont au cœur ou à la tour', () => {
    pareil(jeu.place('coeur', 0), jeu.DEPART);
    pareil(jeu.place('tour', 0), jeu.DEPART);
    pareil(jeu.place('coeur', 0.5), [170, 210]);
    pareil(jeu.place('tour', 0.5), [830, 210]);
    pareil(jeu.place('coeur', 1), jeu.DEPART);
    for (const cote of ['coeur', 'tour']) for (let t = 0; t < 1; t += 0.01) {
        const [x, y] = jeu.place(cote, t);
        assert.ok(x >= 170 && x <= 830 && y >= 210 && y <= 470, `${cote} ${t} : ${x}, ${y}`);
    }
});

test('la page est entière et garde ses repères', () => {
    assert.ok(!page.includes('\u0000'), 'pas d\'octet nul');
    assert.ok(page.trimEnd().endsWith('</body></html>'), 'la page doit finir par </body></html>');
    assert.ok(page.includes('window.jeu = jeu;'));
    assert.ok(page.includes('// ── Jeu : écran ──'));
    assert.ok(page.includes('id="code"') && page.includes('id="ville"') && page.includes('id="cine"'));
});

test('les couleurs et les polices viennent du dashboard', () => {
    const dashboard = path.join(__dirname, 'phosphor_ui.html');
    if (!fs.existsSync(dashboard)) return;       // la page du jeu peut être testée seule
    const tableau = fs.readFileSync(dashboard, 'utf8').toLowerCase();
    const sansPolices = page.split(/\r?\n/).filter(l => !l.startsWith('@font-face')).join('\n');
    const couleurs = new Set((sansPolices.match(/#[0-9a-fA-F]{6}\b/g) || []).map(c => c.toLowerCase()));
    assert.ok(couleurs.size >= 10);
    for (const c of couleurs) assert.ok(tableau.includes(c), `la couleur ${c} n'existe pas dans le dashboard`);
    for (const police of ['JetBrains Mono', 'Oxanium']) {
        const ligne = page.split(/\r?\n/).find(l => l.startsWith(`@font-face{font-family:'${police}'`));
        assert.ok(ligne, `police ${police} absente de la page du jeu`);
        assert.ok(tableau.includes(ligne.toLowerCase()), `la police ${police} n'est pas celle du dashboard`);
    }
});
