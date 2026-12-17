// Phospho au lit (ui/phospho/lit.js) : après le générique de bonne nuit, il se couche dans le lit de la chambre ;
// un clic le réveille. Lancer : node --test test_phosphor_lit.cjs
// lit.js vit dans la fermeture de Phospho : on le charge seul avec les quelques noms dont il a besoin,
// une horloge à la main (setTimeout, requestAnimationFrame) et une fausse chambre.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const page = require('./ui_assemble.cjs').page();
const code = fs.readFileSync(path.join(__dirname, 'ui', 'phospho', 'lit.js'), 'utf8');

function classes() {
  const s = new Set();
  return { add: c => s.add(c), remove: c => s.delete(c), contains: c => s.has(c), toggle: (c, on) => { if (on === undefined) on = !s.has(c); if (on) s.add(c); else s.delete(c); return on; } };
}

function charger() {
  const ici = { t: 1000000, timeouts: [], rafs: [], tour: null, ecoute: {}, dits: [], reactions: [], sons: [], reveils: 0,
                chambreOuverte: false, ouvertures: 0, labo: { open: false, ouvertures: 0 }, theremine: 0, jeu: false, paroles: false };
  // Le lit vu par la chambre : la tête de 85 px de large au milieu de l'oreiller (458, 807), la couette à 819
  ici.geo = { x: 458, y: 807, w: 85, couette: 819 };
  const body = { classList: classes(), appendChild: () => {} };
  const sandbox = {
    ici, Math, JSON,
    setInterval: f => { ici.tour = f; },
    setTimeout: (f, ms) => { const id = ici.timeouts.length + 1; ici.timeouts.push({ id, at: ici.t + (ms || 0), f }); return id; },
    clearTimeout: id => { ici.timeouts = ici.timeouts.filter(x => x.id !== id); },
    requestAnimationFrame: f => { ici.rafs.push(f); return ici.rafs.length; },
    cancelAnimationFrame: () => { ici.rafs = []; },
    performance: { now: () => ici.t },
    innerWidth: 1920, innerHeight: 1080,
    document: { body, createElement: () => ({ setAttribute() {}, classList: classes(), style: {} }) },
    window: {
      addEventListener: (type, f) => { ici.ecoute[type] = f; },
      chambre: {
        get open() { return ici.chambreOuverte; },
        show() { ici.chambreOuverte = true; ici.ouvertures++; body.classList.add('chambre-open'); },
        lit: () => (ici.chambreOuverte ? ici.geo : null)
      },
      labo: { get open() { return ici.labo.open; }, show() { ici.labo.open = true; ici.labo.ouvertures++; }, hide() { ici.labo.open = false; } }
    }
  };
  vm.createContext(sandbox);
  vm.runInContext(`
    const now = () => ici.t;
    const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
    const pickOne = a => a[0];
    const reduce = { matches: false };
    const root = { hidden: false, style: { clipPath: '' }, classList: (${classes.toString()})() };
    let W = 120, H = 154, pos = { x: 1772, y: 906 };
    function setSize(w) { W = Math.round(clamp(w, 60, 360)); H = Math.round(W * 540 / 420); }
    function place() { pos.x = clamp(pos.x, 0, innerWidth - W); pos.y = clamp(pos.y, 0, innerHeight - H); }
    let reaction = null, lastActivity = 0, lastEvent = 0, wokeAt = 0, sitNow = false, visiting = false;
    const lyr = { get on() { return ici.paroles; }, saved: null };
    const th = { on: false };
    const hideBulle = () => {}, lyricsClose = () => {}, thStop = () => {};
    const thShow = () => { ici.theremine++; return false; };
    const say = (text) => ici.dits.push(text);
    const sfx = n => ici.sons.push(n);
    const react = (face, pose) => ici.reactions.push(face + '/' + pose);
    const wakeUp = () => { ici.reveils++; };
    const gameForMood = () => ici.jeu;
    ${code}
    ici.lit = lit; ici.etat = () => JSON.parse(JSON.stringify(litEtat())); ici.clic = litClic; ici.garder = litGarder; ici.dort = litDort;
    ici.boite = () => JSON.parse(JSON.stringify({ x: Math.round(pos.x), y: Math.round(pos.y), w: W }));
    ici.root = root;
  `, sandbox);
  ici.body = body;
  // avance de ms millisecondes : une image toutes les 16 ms, le tour de lit.js toutes les 250 ms
  ici.avance = ms => {
    const fin = ici.t + ms;
    while (ici.t < fin) {
      ici.t += 16;
      for (const x of ici.timeouts.filter(x => x.at <= ici.t)) { ici.timeouts = ici.timeouts.filter(y => y !== x); x.f(); }
      const r = ici.rafs; ici.rafs = []; r.forEach(f => f(ici.t));
      if (ici.t % 256 < 16) ici.tour();
    }
  };
  ici.fermerChambre = () => { ici.chambreOuverte = false; body.classList.remove('chambre-open'); };
  return ici;
}

// Le générique fini, puis le temps qu'il bâille et saute dans son lit
function couche(ici) {
  ici.ecoute['generique-fin']({ detail: { fin: true } });
  ici.avance(5000);
}

test('lit.js est dans la fermeture de Phospho, juste après la pause', () => {
  const a = page.indexOf('  // ── Pause en pleine danse'), b = page.indexOf('  // ── Au lit (11 décembre)'), c = page.indexOf('  window.phospho = window.bonhomme = {');
  assert.ok(a > 0 && b > a && c > b, 'ordre : pause.js, lit.js, puis theremine.js (dans la même fermeture)');
});

test('le générique prévient seulement quand la dernière carte est arrivée', () => {
  const g = page.slice(page.indexOf('<!-- ── Le générique de fin'), page.indexOf('window.generique = {'));
  assert.ok(g.includes("window.dispatchEvent(new CustomEvent('generique-fin', { detail: { fin } }))"));
  assert.ok(/anim\.finished\.then\(\(\) => \{\s*fini = true;/.test(g), 'fini passe à vrai à la fin du défilement');
});

test('la chambre donne la place du lit, et ses repères existent', () => {
  assert.ok(page.includes("const litTete = litRepere("), 'repère de la tête (decor.js)');
  assert.ok(page.includes("litCouette = litRepere("), 'repère de la couette (decor.js)');
  assert.ok(/ville: villePixels, lit[, ]/.test(page), 'window.chambre.lit');
  assert.ok(page.includes('body.phospho-au-lit #chambre::after{opacity:1}'), 'la chambre baisse ses lumières');
  assert.ok(page.includes('#bonhomme.au-lit svg *{pointer-events:visiblePainted'), 'au lit, seul son dessin se clique');
});

test('le sommeil passe avant ses autres états, et le clic le réveille', () => {
  const w = page.slice(page.indexOf('  function wanted() {'), page.indexOf('  // prio : 1 petit'));
  assert.ok(w.indexOf('litEtat()') > w.indexOf('th.state && !splash'), 'dans wanted(), après le thérémine');
  assert.ok(page.includes("if (dort) { if (e.type === 'pointerup' && !(await couperConversation())) litClic(); return; }"), 'position.js : le clic le réveille');
  assert.ok(page.includes("if (shownFace === 'dodo' && now() - wokeAt > 4000 && !lyr.on && !litDort())"), 'la souris ne le réveille pas');
});

test('générique coupé avant la fin : il reste debout', () => {
  const ici = charger();
  ici.ecoute['generique-fin']({ detail: { fin: false } });
  ici.avance(5000);
  assert.equal(ici.dort(), false);
  assert.equal(ici.ouvertures, 0);
});

test('générique vu jusqu\'au bout : la chambre s\'ouvre, il bâille, puis il se couche', () => {
  const ici = charger();
  ici.ecoute['generique-fin']({ detail: { fin: true } });
  ici.avance(400);
  assert.equal(ici.dort(), true);
  assert.equal(ici.lit.phase, 'attente');
  assert.equal(ici.ouvertures, 1);
  assert.deepEqual(ici.etat(), { face: 'fatigue', pose: 'etire' });
  assert.ok(ici.sons.includes('baille'));
  ici.avance(2000);
  assert.equal(ici.lit.phase, 'attente', 'il bâille avant de sauter');
  ici.avance(2600);
  assert.equal(ici.lit.phase, 'lit');
  assert.equal(ici.lit.auLit, true);
  assert.ok(ici.root.classList.contains('au-lit'));
  assert.ok(ici.body.classList.contains('phospho-au-lit'));
  // sa tête a la largeur du repère : 272 unités du dessin sur 420
  assert.equal(ici.boite().w, Math.round(85 * 420 / 272));
  // et la couette lui arrive aux épaules : coupé à la ligne de la couette
  assert.match(ici.root.style.clipPath, new RegExp(`${819 - ici.boite().y}px\\)$`));
  assert.deepEqual(ici.etat(), { face: 'fatigue', pose: 'couche' });
  ici.avance(2500);
  assert.deepEqual(ici.etat(), { face: 'dodo', pose: 'couche' });
});

test('chambre fermée pendant qu\'il dort : il dort assis à sa place ; rouverte : il retourne au lit', () => {
  const ici = charger();
  couche(ici);
  ici.fermerChambre();
  ici.avance(300);
  assert.equal(ici.dort(), true);
  assert.equal(ici.lit.auLit, false);
  assert.deepEqual(ici.boite(), { x: 1772, y: 906, w: 120 });
  assert.equal(ici.root.style.clipPath, '');
  assert.deepEqual(ici.etat(), { face: 'dodo', pose: 'assis' });
  ici.chambreOuverte = true; ici.body.classList.add('chambre-open');
  ici.avance(2000);
  assert.equal(ici.lit.auLit, true);
  assert.equal(ici.lit.phase, 'lit');
});

test('un clic sur lui : sursaut, étirement, il saute du lit et revient à sa place', () => {
  const ici = charger();
  couche(ici);
  ici.avance(3000);
  ici.clic();
  assert.equal(ici.lit.phase, 'reveil');
  assert.deepEqual(ici.etat(), { face: 'surpris', pose: 'sursaut' });
  ici.avance(1000);
  assert.deepEqual(ici.etat(), { face: 'fatigue', pose: 'etire' });
  ici.avance(1800);
  assert.equal(ici.lit.phase, 'sortie');
  ici.avance(1500);
  assert.equal(ici.dort(), false);
  assert.deepEqual(ici.boite(), { x: 1772, y: 906, w: 120 }, 'à sa place, à sa taille');
  assert.equal(ici.root.style.clipPath, '');
  assert.equal(ici.body.classList.contains('phospho-au-lit'), false);
  assert.ok(ici.reactions.includes('content/salut'));
  assert.equal(ici.dits.length, 1);
  assert.match(ici.dits[0], /Hedi/);
});

test('un clic pendant qu\'il saute dans son lit ne compte pas', () => {
  const ici = charger();
  ici.ecoute['generique-fin']({ detail: { fin: true } });
  ici.avance(3200);
  assert.equal(ici.lit.phase, 'saut');
  ici.clic();
  assert.equal(ici.lit.phase, 'saut');
});

test('il dormait assis (chambre fermée) : un clic, il sursaute et s\'étire sur place', () => {
  const ici = charger();
  couche(ici);
  ici.fermerChambre();
  ici.avance(300);
  ici.clic();
  assert.equal(ici.dort(), false);
  assert.equal(ici.reveils, 1, 'wakeUp : sursaut puis étirement');
  ici.avance(3000);
  assert.equal(ici.dits.length, 1);
});

test('ce qui arrive pendant qu\'il dort attend son réveil : la bulle, le labo, le thérémine', () => {
  const ici = charger();
  couche(ici);
  ici.garder({ bulle: { text: 'Briefing du matin', ms: 6000 } });
  ici.garder({ labo: true });
  ici.clic();
  ici.avance(5000);
  assert.equal(ici.labo.ouvertures, 0, 'pas avant la fin de sa phrase');
  ici.avance(5000);
  assert.deepEqual(ici.dits.slice(-1), ['Briefing du matin']);
  assert.equal(ici.labo.ouvertures, 1);
  assert.equal(ici.theremine, 1);
});

test('un clic le fait taire : conversation, ou ce qu\'il dit tout seul ; sinon c\'est un clic normal', async () => {
  const src = fs.readFileSync(path.join(__dirname, 'ui', 'phospho', 'position.js'), 'utf8');
  const debut = src.indexOf('async function couperConversation'), fin = src.indexOf('async function release');
  for (const [ok, voix, coupe, ferme] of [[true, '', true, 0], [true, 'v1', true, 1], ['annonce', '', true, 1], [false, '', false, 0]]) {
    const vu = { ferme: 0, react: 0 };
    const boite = { vu, fetch: async () => ({ ok: true, json: async () => ({ ok }) }), document: { getElementById: () => ({}) },
                    hideBulle: () => { vu.ferme++; }, react: () => { vu.react++; } };
    vm.createContext(boite);
    vm.runInContext(`let voiceLevels = 1, voicePhase = 'x', bulleVoiceId = '${voix}';` + src.slice(debut, fin) + ';this.f = couperConversation;', boite);
    assert.equal(await boite.f(), coupe);
    assert.deepEqual([vu.ferme, vu.react], [ferme, coupe ? 1 : 0]);
  }
});

test('un match qui commence le réveille, sans attendre de clic', () => {
  const ici = charger();
  couche(ici);
  ici.jeu = true;
  ici.avance(2500);
  assert.equal(ici.dort(), false);
  assert.match(ici.dits[0], /partie/);
  ici.ecoute['generique-fin']({ detail: { fin: true } });     // en match, le générique ne le couche pas
  ici.avance(1000);
  assert.equal(ici.dort(), false);
});

test('paroles en grand écran pendant qu\'il dort : il quitte le lit sans un mot', () => {
  const ici = charger();
  couche(ici);
  ici.paroles = true;
  ici.avance(300);
  assert.equal(ici.dort(), false);
  assert.equal(ici.dits.length, 0);
  assert.equal(ici.root.style.clipPath, '');
});
