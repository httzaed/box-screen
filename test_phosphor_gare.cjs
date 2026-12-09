// Tableau de gare au-dessus de la cheminée de la chambre (ui/chambre/gare.js, page assemblée par ui_assemble).
// Vérifie le nombre de cases, la coupe du titre et de l'artiste, et la place du tableau sur le mur.
// Lancer : node --test test_phosphor_gare.cjs
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const page = require('./ui_assemble.cjs').page();   // la page du dashboard, assemblée depuis ui/

// Les réglages du tableau : l'alphabet des volets, le nombre de colonnes et de rangées.
const reglages = page.match(/const FLAP = "([^"\r\n]*)", FCOLS = (\d+), FROWS = (\d+);/);
assert.ok(reglages, 'la ligne « const FLAP = ..., FCOLS = ..., FROWS = ...; » doit rester dans la page');
const FLAP = reglages[1], FCOLS = Number(reglages[2]), FROWS = Number(reglages[3]);

// Les fonctions de texte, sorties de la page et lancées sans navigateur.
const start = page.indexOf('  const flapClean = ');
const end = page.indexOf('  function flapBoard() {');
assert.ok(start > 0 && end > start, 'flapClean, flapWrap et flapTitle doivent rester juste avant flapBoard');
const contexte = { FLAP, FCOLS };
vm.runInNewContext(page.slice(start, end) + '\nthis.flapClean = flapClean; this.flapWrap = flapWrap; this.flapTitle = flapTitle;', contexte);
const { flapClean, flapWrap, flapTitle } = contexte;
const lignes = (texte, n) => Array.from(flapWrap(texte, n));

test('le tableau a 20 colonnes et 4 rangées, soit 80 cases', () => {
    assert.equal(FCOLS, 20);
    assert.equal(FROWS, 4);
    assert.equal(FCOLS * FROWS, 80);
});

test('la grille du style a le même nombre de cases que le script', () => {
    const css = page.match(/#chambre \.ch-flap\{[^}]*grid-template-columns:repeat\((\d+),1fr\);grid-template-rows:repeat\((\d+),1fr\)/);
    assert.ok(css, 'style de .ch-flap introuvable');
    assert.equal(Number(css[1]), FCOLS, 'colonnes');
    assert.equal(Number(css[2]), FROWS, 'rangées');
});

test('le script partage bien les rangées : 2 pour le titre, 2 pour l\'artiste', () => {
    assert.ok(page.includes('[...flapWrap(flapTitle(d.title), 2), ...flapWrap(d.artist, 2)]'));
    assert.equal(2 + 2, FROWS);
});

test('un titre qui débordait à 14 colonnes tient maintenant en entier', () => {
    assert.deepEqual(lignes('The Less I Know The Better', 2), ['THE LESS I KNOW THE', 'BETTER']);
    assert.deepEqual(lignes("Ce que l'on s'aime", 2), ["CE QUE L'ON S'AIME", '']);
    assert.deepEqual(lignes('Smells Like Teen Spirit', 2), ['SMELLS LIKE TEEN', 'SPIRIT']);
});

test('aucune rangée ne dépasse la largeur du tableau', () => {
    const textes = [
        '', 'A', 'Tame Impala', 'Supercalifragilisticexpialidocious',
        'Anticonstitutionnellement et autres mots beaucoup trop longs pour un tableau de gare',
        'Godspeed You! Black Emperor', 'Été 90 (feat. Quelqu’un) – version longue',
    ];
    for (const t of textes) for (const n of [1, 2, 3]) {
        const out = lignes(t, n);
        assert.equal(out.length, n, `« ${t} » sur ${n} rangées`);
        for (const l of out) assert.ok(l.length <= FCOLS, `« ${l} » dépasse ${FCOLS} cases`);
    }
});

test('un mot plus long que le tableau est coupé net', () => {
    const mot = 'A'.repeat(FCOLS + 5);
    assert.deepEqual(lignes(mot, 2), ['A'.repeat(FCOLS), 'A'.repeat(5)]);
});

test('le texte est nettoyé pour les volets : majuscules, sans accent, signes inconnus retirés', () => {
    assert.equal(flapClean('Été à l’ombre ★ n°2'), "ETE A L'OMBRE N 2");
    for (const ch of flapClean('Beyoncé – Déjà Vu (Live) ¡olé!')) assert.ok(FLAP.includes(ch), `« ${ch} » n'est pas sur les volets`);
});

test('le titre perd les mentions de YouTube', () => {
    assert.equal(flapTitle('The Less I Know The Better (Official Audio)'), 'The Less I Know The Better');
    assert.equal(flapTitle('Nightcall [Official Video]'), 'Nightcall');
    assert.equal(flapTitle('(Intro)'), '(Intro)');
});

test('l\'heure est posée au milieu de la rangée', () => {
    assert.ok(page.includes("' '.repeat((FCOLS - hm.length) >> 1) + hm"), 'le calcul du centrage doit suivre FCOLS');
    const debut = (FCOLS - 5) >> 1, fin = FCOLS - debut - 5;
    assert.ok(Math.abs(debut - fin) <= 1, `${debut} cases vides à gauche, ${fin} à droite`);
});

test('le cadre du tableau reste centré sur la cheminée et dans le lambris', () => {
    // Lambris du dessus de cheminée : de 96 à 664 px sur le mur. Cheminée : de 110 à 650 px, centre à 380 px.
    const cadre = page.match(/left:(\d+)px;width:(\d+)px;bottom:calc\(50% \+ 70px\);height:240px;box-sizing:border-box;padding:10px/);
    assert.ok(cadre, 'cadre du tableau introuvable');
    const gauche = Number(cadre[1]), largeur = Number(cadre[2]);
    assert.equal(gauche + largeur / 2, 380, 'centre du cadre');
    assert.ok(gauche >= 96 + 20 && gauche + largeur <= 664 - 20, `cadre de ${gauche} à ${gauche + largeur} px`);
    // Une case reste assez large pour une lettre de 31 px en JetBrains Mono (environ 19 px).
    const caseLargeur = (largeur - 2 * (10 + 9) - (FCOLS - 1) * 3) / FCOLS;
    assert.ok(caseLargeur >= 20, `case de ${caseLargeur.toFixed(1)} px`);
});
