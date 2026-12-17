// Artiste et titre du morceau en cours (ui/tableau/etat.js) : node --test test_phosphor_titre.cjs
const { test } = require('node:test');
const assert = require('node:assert/strict');
const s = require('node:fs').readFileSync(require('node:path').join(__dirname, 'ui/tableau/etat.js'), 'utf8').replace(/\r/g, '');
const prendre = nom => { const i = s.indexOf('function ' + nom); return s.slice(i, s.indexOf('\n}\n', i) + 3); };
const separer = new Function(['shortTrack', 'remettreInvite', 'separerMorceau'].map(prendre).join('') + 'return separerMorceau')();
const cas = [
  ['Lil Nas X', 'Old Town Road  Ray Cyrus ft.  billy', 'Lil Nas X ft. Billy Ray Cyrus', 'Old Town Road'],
  ['KAYTRANADA', 'Video (Visualizer)  Lenae ft.  ravyn', 'KAYTRANADA ft. Ravyn Lenae', 'Video'],
  ['Ronisia', 'Cuenta (Clip officiel) , Shay ft.  meryl', 'Ronisia ft. Meryl, Shay', 'Cuenta'],
  ['LinLin', 'D GA ( ft.  theodora)', 'LinLin ft. Theodora', 'D GA'],
  ['Little Simz', 'Game On ft.  jt', 'Little Simz ft. JT', 'Game On'],
  ['Little Simz', 'Woman feat. Cleo Sol', 'Little Simz ft. Cleo Sol', 'Woman'],
  ['Doja Cat', 'Agora Hills', 'Doja Cat', 'Agora Hills'],
  ['Doja Cat', 'Doja Cat - Agora Hills (Official Video)', 'Doja Cat', 'Agora Hills'],
];
test('artiste, invité et titre remis dans l’ordre', () => {
  for (const [artiste, recu, nom, titre] of cas)
    assert.deepEqual(separer(`${artiste} - ${recu}`, artiste), { artiste: nom, titre });
});
test('sans artiste ou sans morceau', () => {
  assert.deepEqual(separer(' - Agora Hills', ''), { artiste: '', titre: 'Agora Hills' });
  assert.deepEqual(separer(null, null), { artiste: '', titre: '' });
});
