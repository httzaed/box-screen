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

test('le mode vitre : la taille de Phospho se règle, entre 40 et 100 %', () => {
  assert.strictEqual(vitre('?vitre=1').taille, 85);
  assert.strictEqual(vitre('?vitre=1&taille=70').taille, 70);
  assert.strictEqual(vitre('?taille=60&vitre=2').taille, 60);
  assert.strictEqual(vitre('?vitre=1&taille=5').taille, 40);
  assert.strictEqual(vitre('?vitre=1&taille=300').taille, 100);
  assert.strictEqual(vitre('?vitre=1&taille=abc').taille, 85);
  assert.strictEqual(vitre('?taille=70'), null, 'sans ?vitre, la taille ne fait rien');
  assert.ok(html.includes('body.vitre #ph{height:var(--vitre-taille,85%)'));
  assert.ok(html.includes("setProperty('--vitre-taille', modeVitre.taille + '%')"));
});

test('le mode hologramme : seulement avec le mode vitre, et dans la couleur du thème', () => {
  assert.strictEqual(vitre('?vitre=1').holo, false);
  assert.strictEqual(vitre('?vitre=1&holo=1').holo, true);
  assert.strictEqual(vitre('?holo&vitre=2').holo, true);
  assert.strictEqual(vitre('?vitre=1&holo=0').holo, false);
  assert.strictEqual(vitre('?holo=1'), null, 'sans ?vitre, pas d\'hologramme');
  assert.strictEqual(vitre('?vitre=1&holo=1&taille=70').taille, 70);
  assert.ok(html.includes('body.holo #ph svg *{fill:none!important;stroke:var(--grn)!important'), 'au trait, dans la couleur du thème');
  assert.ok(html.includes("classList.toggle('holo', modeVitre.holo)"));
  assert.ok(/prefers-reduced-motion:reduce\)\{body\.holo/.test(html), 'pas d\'animation si le système le demande');
});

test('le rouge suit le dashboard : Valorant ouvert, pas seulement en partie', () => {
  assert.ok(html.includes("const t = (co.valo ?? co.in_game) ? 'valo' : 'normal';"));
});

test('le mode vitre : tous les effets hors partie, coupés en partie (30 images/s)', () => {
  assert.ok(html.includes('const VITRE_IPS_JEU = 30;'));
  assert.ok(html.includes('const jeu = !!(modeVitre && S.co && S.co.in_game);'), 'la page du téléphone ne ralentit jamais');
  assert.ok(html.includes("document.body.classList.toggle('repos', jeu)"));
  assert.ok(html.includes('body.holo #ph{filter:drop-shadow(0 0 3px var(--grn))'), 'la lueur est revenue');
  assert.ok(html.includes('body.holo.repos #ph{filter:none}'), 'plus de lueur en partie');
  assert.ok(html.includes('body.vitre.repos #holo-balai{display:none}'), 'plus de halo qui monte en partie');
  assert.ok(html.includes('mix-blend-mode:color-dodge'));
});

test('hologramme : bras et jambes fondus en une silhouette chacun', () => {
  for (const id of ['bxm-arml', 'bxm-armr', 'bxm-legl', 'bxm-legr']) assert.ok(html.includes('#' + id), id);
  assert.ok(html.includes('{filter:url(#holo-union)!important}'));
  assert.ok(html.includes('id="holo-union"') && html.includes('operator="erode"'));
});

test('hologramme : pas de sacoche devant le kilt, l\'épingle reste', () => {
  assert.ok(html.includes('body.holo #ph svg .kilt-sporran{display:none!important}'));
  assert.ok(!/kilt-avant>g\[transform/.test(html));
});

test('hologramme : tête à une seule épaisseur, pas de pantalon sous le kilt', () => {
  assert.ok(html.includes('#bxm-head>rect[fill="url(#bxm-side)"]:not([x="82"])'));
  assert.ok(html.includes('#bxm-head>rect[fill="url(#bxm-case)"]{fill:#000!important}'));
  assert.ok(html.includes(':is(#bxm-thighl,#bxm-thighr,#bxm-shinl>path,#bxm-shinr>path){display:none!important}'));
});

test("« Sa ville » : l'arrêté du jour en clair, et la ville en quelques lignes", async () => {
  assert.match(html, /\['ville', 'Sa ville'\]\];/);
  const corps = html.slice(html.indexOf('async ville() {') + 'async ville() {'.length, html.indexOf('\n  };', html.indexOf('async ville() {')));
  const c = { esc: s => String(s).replace(/</g, '&lt;'), bloc: (t, h) => `<h3>${t}</h3>${h}`, lignes: r => r.map(([a, b]) => `${a}=${b}`).join(';'), lu: null };
  c.getJSON = async url => { c.lu = url; return c.donnees; };
  vm.runInNewContext('globalThis.vue = async function () {' + corps.replace(/\}\s*,?\s*$/, '') + '};', c);
  c.donnees = { mairie: { numero: 3, texte: 'LE METRO', phrase: 'Le métro est gratuit.' }, jardins: { serie: 18, pousse: 31, disques: [] },
    arene: { statue: { agent: 'Hush' }, montees: 15 }, boulevard: { lecons: 7, kiosque: true }, artistes: { tours: [{ artiste: 'Theodora', ecoutes: 239 }, { artiste: 'B', ecoutes: 300 }] } };
  const h = await c.vue();
  assert.equal(c.lu, '/api/ville', 'elle lit seulement /api/ville');
  assert.ok(h.includes('Arrêté du jour · n° 3') && h.includes('Le métro est gratuit.'), h);
  assert.ok(h.includes("Jours de musique d'affilée=18") && h.includes("Statue devant l'arène=Hush") && h.includes('leçon 7, il y joue ce matin'));
  assert.ok(h.indexOf('B=300') < h.indexOf('Theodora=239'), 'les tours, de la plus haute');
  c.donnees = {};
  assert.match(await c.vue(), /La ville dort encore/);
});
