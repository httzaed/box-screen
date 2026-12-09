// Page /phospho : le choix du visage. Lancer : node --test test_phospho_page.cjs
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const vm = require('node:vm');

const html = fs.readFileSync(__dirname + '/phospho_page.html', 'utf8');
const debut = html.indexOf('// ── Le choix du visage'), fin = html.indexOf('// ── Dessin ──');
assert.ok(debut > 0 && fin > debut, 'repères du choix du visage introuvables');
const ctx = {};
vm.runInNewContext(html.slice(debut, fin) + '\nthis.choisir = choisir; this.visageKit = visageKit; this.vitre = vitre;', ctx);
const { choisir, visageKit, vitre } = ctx;

test('une réaction au toucher passe avant tout', () => {
  assert.strictEqual(choisir({ reaction: 'rire', phase: 'écoute', joue: true }), 'rire');
});

test('la voix : il écoute, puis il réfléchit', () => {
  assert.strictEqual(choisir({ phase: 'écoute', joue: true }), 'ecoute');
  assert.strictEqual(choisir({ phase: 'réflexion' }), 'reflechit');
});

test('il parle avec le visage de sa bulle', () => {
  assert.strictEqual(choisir({ parle: true, humeurBulle: 'colere', joue: true }), 'colere');
});

test('en partie, il est concentré', () => {
  assert.strictEqual(choisir({ enJeu: true, joue: true, niveau: 'content' }), 'concentre');
});

test('la musique : il chante, sauf ce qui n\'est pas son truc', () => {
  assert.strictEqual(choisir({ joue: true }), 'chante');
  assert.strictEqual(choisir({ joue: true, affinite: 'pas_son_truc' }), 'grimace');
  assert.strictEqual(choisir({ joue: true, affinite: 'artiste_du_mois' }), 'kiffe');
});

test('la nuit sans musique, il dort ; sinon son humeur du jour', () => {
  assert.strictEqual(choisir({ nuit: true }), 'dodo');
  assert.strictEqual(choisir({ niveau: 'ronchon' }), 'boude');
  assert.strictEqual(choisir({ niveau: 'rayonnant' }), 'kiffe');
  assert.strictEqual(choisir({}), 'neutre');
});

test('sans le dessin, chaque visage a une image du kit', () => {
  assert.strictEqual(visageKit('chante'), 'chante');
  assert.strictEqual(visageKit('ecoute'), 'surpris');
  assert.strictEqual(visageKit('inconnu'), 'neutre');
});

test('la page ne fait que lire : aucun envoi au serveur', () => {
  assert.ok(!/method\s*:\s*['"]POST/i.test(html));
});

test('la page finit bien', () => {
  assert.ok(html.trimEnd().endsWith('</html>'));
});

test('le bouton ☀ : la vraie fonction en https, sinon l\'aide pour y passer', () => {
  assert.ok(html.includes('id="eveil"') && html.includes('id="aide"'));
  assert.ok(html.includes("navigator.wakeLock.request('screen')"));
  assert.ok(html.includes('/phospho/certificat'));
  assert.ok(!html.includes('data:video'), 'plus d\'astuce vidéo : elle ne marche pas sur iPhone');
});

test('le vrai Phospho en direct : la page écoute le flux et garde son animation en secours', () => {
  assert.ok(html.includes("new EventSource('/api/phospho/live')"));
  assert.ok(html.includes('function sortirDirect'));
  assert.ok(/if \(\/\^on\/i\.test\(n\)/.test(html), 'jamais d\'attribut d\'évènement venu du flux');
});

test('le mode vitre : rien sans ?vitre, puis trois niveaux de plus en plus clairs', () => {
  for (const r of ['', '?', '?vitre=0', '?autre=1', '?vitrex=1']) assert.strictEqual(vitre(r), null, r);
  assert.strictEqual(vitre('?vitre').niveau, 1);
  assert.strictEqual(vitre('?vitre=1').niveau, 1);
  assert.strictEqual(vitre('?a=b&vitre=2&c=d').niveau, 2);
  assert.strictEqual(vitre('?vitre=9').niveau, 3);
  const e = [1, 2, 3].map(n => vitre('?vitre=' + n).exposant);
  assert.ok(e[0] < 1 && e[1] < e[0] && e[2] < e[1] && e[2] > 0, 'plus le niveau monte, plus c\'est clair');
});

test('le mode vitre : fond noir pur, Phospho seul, et la page du téléphone ne change pas', () => {
  assert.ok(html.includes('body.vitre,body.vitre.valo{background:#000'));
  for (const id of ['haut', 'trucs', 'bulle', 'tiroir']) assert.ok(html.includes('body.vitre #' + id), id + ' reste affiché');
  assert.ok(html.includes('body.vitre #scene::after{display:none}'), 'plus de lignes sur le fond');
  assert.ok(html.includes('id="vitre-clair"') && html.includes('filter:url(#vitre-clair)'));
  assert.ok(/#ph\{[^}]*\}/.test(html) && !/^#ph\{[^}]*filter/m.test(html), 'pas de filtre hors du mode vitre');
  assert.ok(html.includes("document.body.classList.add('vitre')"));
});
