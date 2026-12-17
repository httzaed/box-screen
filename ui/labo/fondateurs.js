  // ── Les fondateurs (15 décembre) ── ce qui les distingue : un chapeau, un sac, un outil (les teintes sont celles du thème, donc
  // c'est la forme qui compte). Qui ils sont vient du serveur (phospho_habitants.toml, GET /api/habitants). Même id des deux côtés.
  // d : les outils donnés par bonhomme(). R : un rectangle sur le corps, T : sur la tête (suit sa place et son penché),
  // M : dans sa main droite (0, 0 : le gant). vue : face, dos ou cote (de côté, il regarde à droite). Cases du dessin de Phospho.
  const PARURES = {
    nour(d) { d.T(-3, 2, 36, 2, F2); d.T(-1, 4, 32, 1, F1); d.T(6, -5, 18, 7, F2); d.T(7, -6, 16, 1, F2); d.T(6, -1, 18, 2, M1); },                                  // chapeau de paille
    josette(d) { d.T(6, -3, 18, 7, WH); d.T(4, -10, 22, 8, WH); d.T(6, -12, 8, 2, WH); d.T(16, -12, 8, 2, WH); d.T(6, 1, 18, 1, F2); d.T(11, -8, 1, 6, MH); d.T(18, -8, 1, 6, MH);   // toque
      d.M(-1, -9, 2, 10, MH); d.M(-3, -13, 6, 4, WH); },                                                                                                              // louche
    malik(d) { d.T(3, -2, 24, 6, F1); d.T(5, -4, 20, 2, F1); d.T(3, 2, 24, 2, K); d.vue === 'cote' ? d.T(20, 4, 12, 2, WH) : d.vue === 'face' && d.T(4, 4, 22, 2, WH); if (d.vue !== 'dos') d.T(13, -2, 4, 3, LU); },   // casquette
    sacha(d) { d.T(0, 0, 30, 4, G3); d.T(3, -3, 24, 3, G3); d.T(9, -5, 12, 2, G3); if (d.vue === 'dos') d.T(1, 4, 28, 18, G3); else if (d.vue === 'cote') d.T(1, 3, 13, 20, G3); else { d.T(-1, 2, 3, 21, G3); d.T(28, 2, 3, 21, G3); }   // capuche
      d.M(-1, -8, 2, 9, MH); d.M(-2, -12, 4, 4, LU); },                                                                                                               // pinceau
    tarek(d) { d.T(4, -2, 22, 2, LU); d.T(1, 0, 4, 4, LU); d.T(25, 0, 4, 4, LU); if (d.vue === 'cote') { d.T(11, 8, 8, 11, WH); d.T(13, 10, 4, 7, K); } else { d.T(-3, 7, 5, 12, WH); d.T(28, 7, 5, 12, WH); } },     // casque audio
    rosa(d) { d.T(1, 1, 28, 3, WH); d.T(3, -1, 24, 2, WH); if (d.vue === 'dos') { d.T(12, 3, 6, 6, WH); } d.M(0, -3, 4, 5, MH); d.M(4, -5, 3, 9, WH); d.M(7, -7, 3, 13, WH); },                                     // bandeau, mégaphone
    ines(d) { d.T(5, -2, 22, 4, M3); d.T(3, 0, 24, 3, M3); d.T(14, -4, 3, 2, M3); for (let i = 0; i < 14; i++) d.R(8 + i, 28 + i * .8, 2, 2, WH); d.R(-1, 37, 9, 9, WH); d.R(0, 39, 7, 1, K); d.R(0, 41, 5, 1, K); d.R(0, 43, 6, 1, K); },     // béret, sac de journaux
    bilal(d) { d.T(4, -4, 22, 6, WH); d.T(1, 2, 28, 2, WH); d.T(13, -6, 4, 8, LU); d.R(9, 28, 2, 12, WH); d.R(19, 28, 2, 12, WH); d.R(7, 36, 16, 2, WH); d.M(-4, 2, 10, 6, MH); d.M(-1, 0, 4, 2, K); },                          // casque de chantier, gilet, boîte à outils
    awa(d) { d.R(7, 29, 4, 15, WH); d.R(19, 29, 4, 15, WH); if (d.vue === 'dos') d.R(7, 29, 16, 15, WH); d.M(-5, 1, 12, 9, WH); d.M(0, 2, 2, 7, F1); d.M(-3, 4, 8, 2, F1); d.M(-1, -1, 4, 2, MH); },                                  // blouse, sacoche à croix
    simone(d) { d.T(0, 1, 30, 4, F2); d.T(4, -2, 22, 3, F2); d.T(6, 0, 2, 2, WH); d.T(13, -1, 2, 2, WH); d.T(21, 1, 2, 2, WH); if (d.vue !== 'cote') { d.T(-1, 4, 3, 20, F2); d.T(28, 4, 3, 20, F2); } else d.T(2, 4, 8, 20, F2); d.T(11, 26, 8, 3, F2);   // foulard
      d.M(-7, 1, 15, 11, M3); d.M(-7, 1, 15, 1, MH); d.M(-4, 1, 1, 11, MH); d.M(4, 1, 1, 11, MH); d.M(-2, -1, 5, 2, K); },                                              // valise
    mimi(d) { const r = x => { d.T(x, 7, 9, 1, LU); d.T(x, 15, 9, 1, LU); d.T(x - 1, 8, 1, 7, LU); d.T(x + 9, 8, 1, 7, LU); }; if (d.vue === 'face') { r(6); r(16); } else if (d.vue === 'cote') { d.T(20, 7, 7, 1, LU); d.T(20, 15, 7, 1, LU); d.T(19, 8, 1, 7, LU); d.T(13, 11, 6, 1, LU); }   // lunettes
      d.T(9, -5, 12, 6, WH); d.T(11, -7, 8, 2, WH); if (d.chat) chat(d); },                                                                                              // chignon, et son chat
    edmond(d) { d.T(0, 1, 30, 2, MH); d.T(6, -14, 18, 15, M3); d.T(6, -14, 18, 1, MH); d.T(6, -3, 18, 3, LU); d.R(7, 29, 16, 11, M3); if (d.vue === 'face') { d.R(12, 29, 6, 8, WH); d.R(14, 29, 2, 7, K); d.R(13, 29, 4, 2, K); } d.M(-1, -2, 5, 2, WH); d.M(1, 0, 1, 9, WH); },                // haut-de-forme, costume, cravate, canne
  };
  // Le chat de Mimi : il trotte derrière elle
  function chat(d) {
    const x = d.vue === 'cote' ? -11 : 31, p = d.allure ? Math.round(Math.sin(d.allure * 2)) : 0;
    d.S(x + 2, 43, 8, 4, WH); d.S(x + 8, 40, 5, 4, WH); d.S(x + 8, 39, 1, 1, WH); d.S(x + 12, 39, 1, 1, WH); d.S(x + 9, 41, 1, 1, K); d.S(x + 11, 41, 1, 1, K);
    d.S(x + 2 + p, 47, 1, 3, WH); d.S(x + 4 - p, 47, 1, 3, WH); d.S(x + 7 + p, 47, 1, 3, WH); d.S(x + 9 - p, 47, 1, 3, WH); d.S(x, 39, 1, 4, WH); d.S(x + 1, 42, 1, 2, WH);
  }

  // ── Le grand départ ── après la première, les autres sortent de leurs tubes et filent vers la ville, l'un après l'autre.
  // Seulement les six tubes proches, deux fois chacun (au fond, on ne les reconnaît plus) : 0 à 7 à gauche, 8 à 15 à droite.
  // Le dernier, Verrier, sort du grand tube de devant, celui de la première.
  const TUBES_DEPART = [9, 1, 10, 2, 0, 8, 9, 1, 10, 2, 8], ENTRE = 3.1;
  const D = { verre: .9, eveil: 1.3, saut: 2.3, sol: 2.9, marche: 3.8 };
  const cheminDepart = (demi, cote, z) => {
    const s = cote === 'left' ? -1 : 1, allee = s < 0 ? -300 : 340, z0 = Math.min(-45, z + 55), pts = [[s * (demi - 265), z0], [allee, z0 - 90]];
    if (z0 > -1250) pts.push([allee, -1500]);
    return pts.concat([[490, -2900], [490, -3075]]);
  };
  // Un départ, t secondes après l'ouverture de son tube. hab : qui. Même forme que sceneNaissance ; null quand il est dehors.
  const vitesseDepart = hab => hab === 'edmond' ? 400 : hab === 'simone' || hab === 'mimi' ? 500 : 600;
  const dureeDepart = (demi, cote, z, hab) => D.marche + longueur(cheminDepart(demi, cote, z)) / vitesseDepart(hab);
  function sceneDepart(t, demi, cote, z, hab) {
    if (t < 0 || t >= dureeDepart(demi, cote, z, hab)) return null;
    const pts = cheminDepart(demi, cote, z), s = { t, dans: t < D.saut, X: 0, Y: 0, z: 0, hab,
      tube: { niveau: 1 - doux(t / D.verre), verre: doux((t - D.verre) / .5) * (1 - doux((t - D.marche - 1) / .8)), finir: Math.min(1, t / .5), alerte: t < D.eveil, pied: Math.round(194 + 24 * doux((t - .2) / .8)) } };
    if (s.dans) { const e = t - D.eveil; s.pose = { yeux: e < 0 ? 'eteint' : e < .25 ? 'neige' : 'ouvert', t, acc: t > D.saut - .3 ? 6 : 0 }; }
    else if (t < D.sol) {
      const k = (t - D.saut) / (D.sol - D.saut), x0 = (cote === 'left' ? -1 : 1) * (demi - 158);
      s.X = x0 + (pts[0][0] - x0) * k; s.z = z + (pts[0][1] - z) * k; s.Y = (CH - 219) * CASE * (1 - k) + 260 * k * (1 - k);
      s.pose = { yeux: 'rond', bouche: 'o', mains: [[-4, 22], [34, 22]], pied: [4, 2] };
    } else if (t < D.marche) {                           // au sol : il se présente (Verrier, lui, ne sourit pas)
      [s.X, s.z] = pts[0]; const e = t - D.sol;
      s.pose = hab === 'edmond' ? { yeux: 'ferme', bouche: 'trait', acc: e < .2 ? 5 : 0, mains: [[4, 40], [31, 40]] } : { yeux: 'content', bouche: 'rire', acc: e < .2 ? 5 : 0, mains: [[4, 40], [32, 30 - Math.abs(Math.sin(e * 9)) * 3]] };
    } else marcheSur(s, pts, (t - D.marche) * vitesseDepart(hab), hab === 'edmond' ? 75 : 95, vitesseDepart(hab) >= 600);
    return s;
  }
