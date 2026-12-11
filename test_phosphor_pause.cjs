// Pause en pleine danse côté page (ui/phospho/pause.js). Lancer : node --test test_phosphor_pause.cjs
// pause.js vit dans la fermeture de Phospho : on le charge seul avec les quelques noms dont il a besoin.
// Le bug corrigé (11 décembre) : il faisait la tête triste à chaque changement de morceau.
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

function charger() {
  const ici = { t: 1000000, reactions: [], tour: null, joue: true, track: 'Artiste - Titre', duree: 200, pos: 60, paroles: false };
  const code = fs.readFileSync(path.join(__dirname, 'ui', 'phospho', 'pause.js'), 'utf8');
  const sandbox = { setInterval: f => { ici.tour = f; }, ici, Math, Object };
  vm.createContext(sandbox);
  vm.runInContext(`
    const now = () => ici.t;
    let lastBeat = ici.t, wasPlaying = false, mediaPos = ici.pos;
    const lyr = { get on() { return ici.paroles; } };
    const mediaKnown = () => true, mediaPosKnown = () => true, mediaPlaying = () => ici.joue;
    const react = (face, pose) => ici.reactions.push(face + '/' + pose);
    let state = { track: ici.track, duration: ici.duree };
    ${code}
    ici.maj = () => { state.track = ici.track; state.duration = ici.duree; mediaPos = ici.pos; };
    ici.beat = () => { lastBeat = ici.t; };
  `, sandbox);
  // avance de ms millisecondes, un tour toutes les 250 ms ; les beats continuent tant que ça joue
  ici.avance = ms => {
    for (let fait = 0; fait < ms; fait += 250) {
      ici.t += 250;
      if (ici.joue) ici.beat();
      ici.maj();
      ici.tour();
    }
  };
  return ici;
}

test('vraie pause en pleine danse : déçu, mais seulement après 3 s', () => {
  const ici = charger();
  ici.avance(2000);                        // il danse
  ici.joue = false;                        // pause
  ici.avance(2500);
  assert.deepEqual(ici.reactions, []);
  ici.avance(750);
  assert.deepEqual(ici.reactions, ['triste/triste']);
  ici.avance(5000);                        // une seule fois
  assert.equal(ici.reactions.length, 1);
});

test('changement de morceau : la lecture coupe un instant, pas de tête triste', () => {
  const ici = charger();
  ici.avance(2000);
  ici.joue = false;                        // le suivant se charge
  ici.avance(750);
  ici.track = 'Autre - Morceau'; ici.pos = 0;
  ici.avance(1000);
  ici.joue = true;
  ici.avance(3000);
  assert.deepEqual(ici.reactions, []);
});

test('chargement plus long que 3 s au début du morceau suivant : rien non plus', () => {
  const ici = charger();
  ici.avance(2000);
  ici.track = 'Autre - Morceau'; ici.pos = 0.4;   // le titre a déjà changé quand la lecture se fige
  ici.avance(250);
  ici.joue = false;
  ici.avance(5000);
  assert.deepEqual(ici.reactions, []);
});

test('la lecture repart avant 3 s : rien', () => {
  const ici = charger();
  ici.avance(2000);
  ici.joue = false;
  ici.avance(1500);
  ici.joue = true;
  ici.avance(4000);
  assert.deepEqual(ici.reactions, []);
});

test('morceau fini (dernières secondes) : pas déçu', () => {
  const ici = charger();
  ici.pos = 197;
  ici.avance(2000);
  ici.joue = false;
  ici.avance(5000);
  assert.deepEqual(ici.reactions, []);
});

test('paroles en plein écran : pas de réaction', () => {
  const ici = charger();
  ici.avance(2000);
  ici.paroles = true;
  ici.joue = false;
  ici.avance(5000);
  assert.deepEqual(ici.reactions, []);
});
