  // ── Mobilier (7 décembre) ── console et porte au fond, table de montage et chariot dans l'allée, un pupitre par cabine,
  // bouteilles de gaz et arrêts d'urgence entre les cabines, établi et tableau transparent au premier plan, bras mobile au plafond.
  // Un meuble est dessiné une seule fois, avec des formes simples (rectangles, polygones, ronds, traits) et des teintes nommées.
  // Le style normal en fait un SVG lisse, le style pixels le trame à la taille voulue : les deux styles montrent le même objet.
  // Unités : celles de la pièce quand elle fait 1080 de haut (dans la page, 1 unité = --u). Teintes : celles des cabines,
  // plus MV (métal en dégradé) et V (verre : presque transparent, un pixel sur quatre en style pixels).
  const TN = { K, M1, M2, M3, MH, G1, G2, G3, F1, F2, LU, WH, MV: M2, V: 13 };
  function formes(w, h, dessin) {
    const f = [];
    dessin({ R: (x, y, lw, lh, t, r) => f.push(['r', t, x, y, lw, lh, r || 0]), P: (t, ...p) => f.push(['p', t, p]),
      C: (cx, cy, r, t) => f.push(['c', t, cx, cy, r]), L: (x1, y1, x2, y2, e, t) => f.push(['l', t, x1, y1, x2, y2, e]) });
    return { w, h, f };
  }
  // Une tête-écran de Phospho (pour la table, le chariot, le bras, les schémas)
  const tete = (o, x, y, w, allume) => { const h = w * .78; o.R(x, y, w, h, 'F1', w * .1); o.R(x + w * .12, y + h * .14, w * .76, h * .6, 'K', w * .06); if (allume) { o.R(x + w * .3, y + h * .32, w * .1, h * .14, 'LU'); o.R(x + w * .6, y + h * .32, w * .1, h * .14, 'LU'); } o.R(x + w * .76, y + h * .82, w * .1, h * .07, 'LU'); };
  // Le contour de Phospho en traits (schéma du tableau transparent et de l'écran de la console)
  const schema = (o, x, y, s, t) => { const l = (a, b, c, d) => o.L(x + a * s, y + b * s, x + c * s, y + d * s, 2.5, t);
    l(4, 6, 36, 6); l(36, 6, 36, 32); l(36, 32, 4, 32); l(4, 32, 4, 6); l(9, 11, 31, 11); l(31, 11, 31, 26); l(31, 26, 9, 26); l(9, 26, 9, 11); l(31, 6, 36, 0);
    l(17, 32, 17, 36); l(23, 32, 23, 36); l(9, 36, 31, 36); l(31, 36, 31, 54); l(31, 54, 9, 54); l(9, 54, 9, 36); l(9, 38, 3, 52); l(31, 38, 37, 52); l(14, 54, 14, 66); l(26, 54, 26, 66); l(10, 66, 18, 66); l(22, 66, 30, 66); };
  const MEUBLES = {
    // Grande console de contrôle : pupitre incliné, trois écrans (courbes, plan de Phospho, compteurs)
    console: formes(880, 640, o => {
      o.R(20, 606, 840, 34, 'M1', 4); o.R(0, 430, 880, 180, 'MV', 8);
      for (let i = 0; i < 3; i++) { o.R(36 + i * 282, 462, 244, 122, 'M1', 6); o.R(52 + i * 282, 478, 60, 8, 'K'); o.R(52 + i * 282, 496, 60, 8, 'K'); o.C(246 + i * 282, 486, 9, i === 1 ? 'LU' : 'M3'); o.L(60 + i * 282, 560, 256 + i * 282, 560, 4, 'K'); }
      o.P('M3', [0, 430], [880, 430], [846, 352], [34, 352]);
      for (let i = 0; i < 14; i++) o.R(64 + i * 55, 384, 32, 16, i % 4 === 1 ? 'LU' : i % 3 === 0 ? 'M1' : 'K', 3);
      for (let i = 0; i < 6; i++) { o.L(90 + i * 34, 364, 90 + i * 34, 376, 4, 'K'); }
      o.C(770, 372, 12, 'LU'); o.C(806, 372, 12, 'K');
      o.R(398, 296, 84, 60, 'M1');
      o.R(6, 40, 278, 262, 'M2', 10); o.R(18, 52, 254, 238, 'K', 6);
      o.R(290, 0, 300, 302, 'M2', 10); o.R(302, 12, 276, 278, 'K', 6);
      o.R(596, 40, 278, 262, 'M2', 10); o.R(608, 52, 254, 238, 'K', 6);
      for (let i = 0; i < 4; i++) o.L(30, 96 + i * 46, 260, 96 + i * 46, 1.5, 'M1');
      const pts = [262, 250, 244, 180, 212, 216, 196, 120, 168, 150, 150, 92, 118, 132, 92, 78, 60, 110, 30, 70];
      for (let i = 0; i + 3 < pts.length; i += 2) o.L(290 - pts[i], pts[i + 1] + 16, 290 - pts[i + 2], pts[i + 3] + 16, 5, 'LU');
      schema(o, 350, 40, 3.4, 'LU'); o.L(314, 150, 566, 150, 3, 'WH'); o.L(322, 262, 400, 262, 4, 'G3'); o.L(322, 274, 372, 274, 4, 'G3');
      for (let i = 0; i < 7; i++) { const hh = [120, 70, 150, 96, 176, 54, 132][i]; o.R(624 + i * 33, 262 - hh, 22, hh, i % 2 ? 'G3' : 'LU'); }
      o.L(624, 72, 760, 72, 6, 'WH'); o.L(624, 90, 716, 90, 4, 'G3');
    }),
    // Porte de sas : cadre, hublot rond, volant, bande de sécurité, voyant
    porte: formes(320, 660, o => {
      o.R(0, 0, 320, 660, 'M2', 12); o.R(22, 22, 276, 624, 'MV', 8);
      o.R(118, 40, 84, 30, 'K', 6); o.C(160, 55, 9, 'LU');
      o.C(160, 300, 116, 'M3'); o.C(160, 300, 100, 'M1'); o.C(160, 300, 52, 'K'); o.C(160, 300, 44, 'G2');
      for (let a = 0; a < 6; a++) { const ca = Math.cos(a * Math.PI / 3), sa = Math.sin(a * Math.PI / 3); o.L(160 + ca * 56, 300 + sa * 56, 160 + ca * 96, 300 + sa * 96, 9, 'MH'); o.C(160 + ca * 108, 300 + sa * 108, 6, 'K'); }
      o.R(22, 540, 276, 46, 'K');
      for (let i = 0; i < 7; i++) o.P('LU', [30 + i * 40, 586], [50 + i * 40, 586], [70 + i * 40, 540], [50 + i * 40, 540]);
      o.R(40, 470, 16, 50, 'M3', 4); o.R(264, 470, 16, 50, 'M3', 4); o.R(-8, 646, 336, 14, 'M3', 4);
    }),
    // Table de montage : un Phospho en pièces détachées, une lampe articulée, des outils
    table: formes(440, 330, o => {
      o.P('V', [330, 34], [210, 150], [420, 150]);
      o.R(18, 172, 20, 158, 'M2'); o.R(402, 172, 20, 158, 'M2'); o.R(30, 262, 380, 12, 'M1', 3); o.R(8, 322, 40, 8, 'K', 3); o.R(392, 322, 40, 8, 'K', 3);
      o.R(0, 150, 440, 24, 'MV', 5); o.R(6, 152, 428, 4, 'MH');
      tete(o, 26, 62, 112, false); o.L(138, 120, 176, 132, 4, 'LU');
      o.R(176, 92, 92, 58, 'F2', 10); o.R(204, 92, 36, 14, 'F1', 5); o.L(214, 106, 214, 124, 3, 'WH'); o.L(230, 106, 230, 124, 3, 'WH');
      o.R(280, 126, 64, 20, 'F2', 8); o.C(350, 136, 10, 'F1');
      o.R(60, 184, 26, 62, 'F1', 5); o.R(96, 184, 26, 62, 'F1', 5); o.R(56, 244, 34, 14, 'WH', 4); o.R(92, 244, 34, 14, 'WH', 4);
      o.L(170, 200, 236, 222, 7, 'MH'); o.C(170, 200, 9, 'M3'); o.R(270, 196, 70, 30, 'M1', 4); o.R(280, 186, 50, 10, 'K', 3);
      o.L(424, 150, 396, 70, 7, 'M1'); o.L(396, 70, 338, 30, 7, 'M1'); o.C(396, 70, 7, 'M3'); o.P('M3', [310, 14], [350, 22], [346, 48], [314, 44]); o.L(318, 46, 342, 48, 4, 'WH');
    }),
    // Chariot à roulettes : caisse à outils, pièces de rechange
    chariot: formes(240, 300, o => {
      o.R(12, 36, 10, 232, 'M2'); o.R(208, 36, 10, 232, 'M2'); o.L(218, 44, 238, 30, 7, 'M2'); o.L(238, 30, 238, 12, 7, 'M2');
      o.R(30, 0, 112, 38, 'M1', 5); o.R(66, -8, 40, 10, 'K', 4); o.R(30, 14, 112, 5, 'K'); o.R(78, 12, 16, 10, 'LU', 2);
      o.L(156, 30, 198, 12, 6, 'MH'); o.C(200, 11, 8, 'M3');
      o.R(0, 36, 230, 16, 'MV', 4);
      tete(o, 22, 76, 78, false); o.R(116, 96, 44, 40, 'M1', 4); o.R(122, 86, 32, 12, 'K', 3); o.R(170, 82, 30, 54, 'G2', 8); o.R(178, 72, 14, 12, 'M3', 3);
      o.R(0, 136, 230, 14, 'MV', 4);
      o.R(20, 196, 90, 50, 'M1', 4); o.L(30, 212, 100, 212, 3, 'K'); o.L(30, 228, 100, 228, 3, 'K'); o.R(128, 186, 70, 60, 'F2', 8); o.R(146, 186, 34, 12, 'F1', 5);
      o.R(0, 246, 230, 14, 'MV', 4);
      o.C(34, 282, 18, 'K'); o.C(34, 282, 8, 'M3'); o.C(196, 282, 18, 'K'); o.C(196, 282, 8, 'M3');
    }),
    // Pupitre d'une cabine : un petit écran sur pied, avec ses boutons
    pupitre: formes(96, 340, o => {
      o.R(16, 326, 64, 14, 'M1', 4); o.R(40, 150, 16, 178, 'M2'); o.P('M1', [28, 124], [68, 124], [60, 152], [36, 152]);
      o.R(2, 34, 92, 94, 'MV', 8); o.R(10, 42, 76, 52, 'K', 5);
      o.L(16, 72, 28, 72, 3, 'LU'); o.L(28, 72, 36, 54, 3, 'LU'); o.L(36, 54, 46, 84, 3, 'LU'); o.L(46, 84, 54, 66, 3, 'LU'); o.L(54, 66, 80, 66, 3, 'LU');
      o.C(20, 110, 6, 'LU'); o.C(38, 110, 6, 'M1'); o.C(56, 110, 6, 'M1'); o.R(68, 104, 18, 12, 'WH', 3);
    }),
    // Deux bouteilles de gaz sanglées au mur
    gaz: formes(150, 440, o => {
      o.R(0, 168, 150, 12, 'M1'); o.R(0, 318, 150, 12, 'M1');
      o.R(10, 84, 60, 356, 'MV', 28); o.R(28, 50, 24, 40, 'M1', 5); o.L(22, 50, 58, 50, 7, 'MH'); o.R(10, 214, 60, 44, 'G3'); o.R(18, 100, 6, 300, 'MH', 3);
      o.R(82, 116, 58, 324, 'MV', 27); o.R(99, 84, 24, 38, 'M1', 5); o.L(93, 84, 129, 84, 7, 'MH'); o.R(82, 232, 58, 40, 'LU'); o.R(90, 130, 6, 280, 'MH', 3);
      o.R(4, 166, 142, 8, 'K', 3); o.R(4, 316, 142, 8, 'K', 3); o.R(66, 160, 18, 20, 'M3', 3); o.R(66, 310, 18, 20, 'M3', 3);
    }),
    // Arrêt d'urgence : un gros bouton sur son boîtier, en haut d'un poteau
    arret: formes(100, 360, o => {
      o.R(22, 346, 56, 14, 'M1', 4); o.R(43, 124, 14, 224, 'M2');
      o.R(4, 22, 92, 108, 'MV', 8); o.R(12, 30, 76, 14, 'K', 3);
      for (let i = 0; i < 4; i++) o.P('LU', [14 + i * 19, 44], [24 + i * 19, 44], [32 + i * 19, 30], [22 + i * 19, 30]);
      o.C(50, 84, 30, 'K'); o.C(50, 82, 25, 'LU'); o.C(42, 74, 8, 'WH'); o.R(26, 116, 48, 6, 'K', 3);
    }),
    // Établi : tiroirs, microscope, fioles, tubes à essai, tasse, et la blouse accrochée à une patère au bout du plan de travail
    etabli: formes(590, 420, o0 => {
      const vers = (dx, dy) => ({ R: (x, y, w, h, t, r) => o0.R(x + dx, y + dy, w, h, t, r), P: (t, ...p) => o0.P(t, ...p.map(q => [q[0] + dx, q[1] + dy])), C: (x, y, r, t) => o0.C(x + dx, y + dy, r, t), L: (x1, y1, x2, y2, e, t) => o0.L(x1 + dx, y1 + dy, x2 + dx, y2 + dy, e, t) });
      let o = vers(-491, -20);                            // la patère et la blouse, à gauche
      o.R(540, 30, 12, 410, 'M2'); o.L(520, 44, 572, 44, 7, 'M3'); o.C(520, 44, 6, 'MH'); o.C(572, 44, 6, 'MH');
      o.P('F2', [500, 96], [522, 56], [570, 56], [592, 96], [598, 250], [576, 252], [572, 128], [570, 330], [522, 330], [520, 128], [516, 252], [494, 250]);
      o.L(546, 60, 546, 328, 2.5, 'F1'); o.L(534, 60, 546, 96, 3, 'F1'); o.L(558, 60, 546, 96, 3, 'F1'); o.R(552, 226, 16, 22, 'F1', 2); o.C(546, 150, 3, 'F1'); o.C(546, 200, 3, 'F1'); o.C(546, 250, 3, 'F1');
      o = vers(120, -50);                                 // l'établi
      o.R(440, 192, 20, 278, 'M2'); o.R(170, 300, 280, 12, 'M1', 3); o.R(10, 192, 156, 270, 'MV', 6);
      for (let i = 0; i < 3; i++) { o.R(20, 204 + i * 84, 136, 72, 'M1', 4); o.R(64, 232 + i * 84, 48, 10, 'MH', 4); }
      o.R(0, 462, 180, 8, 'K', 3); o.R(430, 462, 40, 8, 'K', 3);
      o.R(0, 170, 470, 24, 'MV', 5); o.R(6, 172, 458, 4, 'MH');
      o.R(34, 148, 96, 22, 'M1', 6); o.R(46, 138, 60, 12, 'K', 3); o.L(112, 150, 112, 60, 12, 'M2'); o.L(112, 62, 70, 40, 12, 'M2'); o.L(74, 46, 74, 120, 18, 'M3'); o.R(64, 118, 20, 12, 'K', 3); o.L(70, 40, 52, 14, 10, 'M1'); o.C(112, 96, 9, 'MH');
      o.P('V', [196, 170], [222, 104], [222, 76], [242, 76], [242, 104], [268, 170]); o.P('G3', [202, 170], [216, 132], [248, 132], [262, 170]); o.L(218, 76, 246, 76, 4, 'MH'); o.L(222, 104, 196, 170, 2.5, 'MH'); o.L(242, 104, 268, 170, 2.5, 'MH');
      o.R(290, 150, 110, 8, 'M2', 3); o.R(294, 158, 6, 12, 'M2'); o.R(390, 158, 6, 12, 'M2');
      for (let i = 0; i < 4; i++) { o.R(302 + i * 24, 92, 14, 62, 'V', 7); o.R(302 + i * 24, [118, 106, 128, 112][i], 14, 154 - [118, 106, 128, 112][i], i % 2 ? 'LU' : 'G3', 7); }
      o.R(420, 134, 34, 36, 'F2', 5); o.L(456, 142, 464, 150, 5, 'F2'); o.L(464, 150, 456, 160, 5, 'F2'); o.L(426, 144, 448, 144, 3, 'LU');
    }),
    // Tableau transparent sur roulettes : le schéma de Phospho tracé sur la vitre
    tableau: formes(400, 600, o => {
      o.R(0, 584, 130, 12, 'M1', 5); o.R(270, 584, 130, 12, 'M1', 5); o.C(16, 594, 7, 'K'); o.C(114, 594, 7, 'K'); o.C(286, 594, 7, 'K'); o.C(384, 594, 7, 'K');
      o.R(58, 96, 12, 490, 'M2'); o.R(330, 96, 12, 490, 'M2');
      o.R(70, 104, 260, 310, 'V'); o.R(52, 96, 296, 10, 'M3', 4); o.R(52, 412, 296, 10, 'M3', 4);
      schema(o, 96, 150, 3.6, 'LU');
      o.L(86, 388, 250, 388, 2.5, 'WH'); o.L(86, 380, 86, 396, 2.5, 'WH'); o.L(250, 380, 250, 396, 2.5, 'WH');
      o.L(262, 150, 262, 270, 2.5, 'WH'); o.L(254, 150, 270, 150, 2.5, 'WH'); o.L(254, 270, 270, 270, 2.5, 'WH');
      for (let i = 0; i < 5; i++) o.L(274, 300 + i * 18, 274 + [44, 30, 48, 22, 38][i], 300 + i * 18, 3, i === 3 ? 'WH' : 'G3');
      o.L(232, 176, 284, 136, 2.5, 'G3'); o.L(284, 136, 316, 136, 2.5, 'G3'); o.C(232, 176, 4, 'WH'); o.R(276, 118, 44, 6, 'G3');
    }),
  };
  // Bras mécanique du plafond : un chariot sur le rail, une colonne qui descend (pose : 0 rentrée, 1 sortie), une pince qui porte une tête
  const BRAS_W = 220, BRAS_H = 470, BRAS_COURSE = 150;
  const brasHaut = formes(BRAS_W, BRAS_H, o => { o.R(40, 0, 140, 16, 'K', 4); o.R(50, 10, 120, 44, 'MV', 8); o.C(70, 14, 9, 'M3'); o.C(150, 14, 9, 'M3'); o.R(60, 30, 14, 8, 'LU', 2); o.C(110, 60, 24, 'M3'); o.C(110, 60, 12, 'K'); });
  const brasBas = pose => formes(BRAS_W, BRAS_H, o => {
    const y = pose * BRAS_COURSE;
    o.R(100, 60 - 200, 20, 200 + 76 + y, 'M2'); o.R(96, 120 + y, 28, 22, 'M3', 4); o.C(110, 152 + y, 18, 'M3'); o.C(110, 152 + y, 8, 'K');
    o.L(110, 156 + y, 60, 196 + y, 12, 'M2'); o.L(60, 196 + y, 56, 262 + y, 10, 'M2'); o.L(110, 156 + y, 160, 196 + y, 12, 'M2'); o.L(160, 196 + y, 164, 262 + y, 10, 'M2');
    o.C(60, 196 + y, 8, 'MH'); o.C(160, 196 + y, 8, 'MH');
    tete(o, 62, 212 + y, 96, false);
    o.L(56, 262 + y, 70, 280 + y, 9, 'M3'); o.L(164, 262 + y, 150, 280 + y, 9, 'M3');
  });
  // Où est le bras à l'instant t : il roule le long du rail (5 s), glisse vers une cabine (1,5 s), descend (1,2 s), attend (2,5 s),
  // remonte, revient au milieu, puis repart vers une autre cabine. cote : -1 à gauche, 1 à droite. cote * ecart : son décalage (0 au milieu, 1 près de la cabine).
  const BRAS_TEMPS = [5, 1.5, 1.2, 2.5, 1.2, 1.5], BRAS_ARRETS = [[0, -1], [3, 1], [6, -1], [1, 1], [4, -1], [7, 1], [2, -1], [5, 1]];
  function bras(t) {
    const tour = BRAS_TEMPS.reduce((a, b) => a + b, 0), n = BRAS_ARRETS.length, T = (((Number(t) || 0) % (tour * n)) + tour * n) % (tour * n);
    const i = Math.floor(T / tour), arret = BRAS_ARRETS[i], avant = BRAS_ARRETS[(i + n - 1) % n], zc = k => PREMIERE - k * ECART;
    let r = T - i * tour, phase = 0;
    while (phase < 5 && r >= BRAS_TEMPS[phase]) r -= BRAS_TEMPS[phase++];
    const f = r / BRAS_TEMPS[phase], e = f * f * (3 - 2 * f);                 // départ et arrivée en douceur
    return { phase, reste: BRAS_TEMPS[phase] - r, cote: arret[1], z: phase === 0 ? zc(avant[0]) + (zc(arret[0]) - zc(avant[0])) * e : zc(arret[0]),
      ecart: phase === 1 ? e : phase === 5 ? 1 - e : phase === 0 ? 0 : 1, pose: phase === 2 ? e : phase === 4 ? 1 - e : phase === 3 ? 1 : 0,
      but: { z: zc(arret[0]), ecart: phase === 0 || phase === 5 ? 0 : 1, pose: phase === 2 || phase === 3 ? 1 : 0 } };
  }
  const BRAS_MARGE = 430;                                 // au plus près d'une cabine, le milieu du bras est à cette distance du mur
  // Où poser les meubles. ancre : contre le mur gauche ou droit (x : distance au mur), ou centre (x : bord gauche, compté depuis le milieu).
  // z : la profondeur, bas : hauteur au-dessus du sol, voile : part du voile du fond (sinon celle de sa profondeur),
  // echelle : taille par rapport au dessin (1 si rien n'est dit).
  function mobilier() {
    const m = [], zc = k => PREMIERE - k * ECART;
    m.push({ nom: 'console', ancre: 'centre', x: -640, z: PRES - LONG + 10, voile: .3 }, { nom: 'porte', ancre: 'centre', x: 330, z: PRES - LONG + 10, voile: .3 });
    m.push({ nom: 'table', ancre: 'centre', x: -MEUBLES.table.w / 2, z: -1200 }, { nom: 'chariot', ancre: 'centre', x: 300, z: -330 });        // la table : au milieu de l'allée, assez loin
    for (const cote of ['left', 'right']) for (let k = 0; k < PAR_MUR; k++) {
      m.push({ nom: 'pupitre', ancre: cote, x: 292, z: zc(k) + 20 });
      if (k === PAR_MUR - 1) continue;
      if ((k % 2 === 0) === (cote === 'left')) m.push({ nom: 'gaz', ancre: cote, x: 26, z: zc(k) - ECART / 2 });
      else if (k % 4 === (cote === 'left' ? 1 : 0)) m.push({ nom: 'arret', ancre: cote, x: 70, z: zc(k) - ECART / 2 });
    }
    m.push({ nom: 'tableau', ancre: 'centre', x: 120, z: -700 });                    // le tableau transparent : à mi-chemin, à droite de l'allée
    m.push({ nom: 'etabli', ancre: 'centre', x: -511, z: 130, echelle: .7 });        // l'établi, devant : plus petit et plus bas que son dessin
    return m;
  }
  // Ce qui est posé à plat au plafond et au sol, pour un point donné : la teinte à mettre, ou 0 s'il n'y a rien.
  // X : distance au milieu de la pièce, d : distance au bord de la pièce côté écran (0 à 3600), demi : demi-largeur de la pièce.
  const TUYAU = 157, CHEMIN = 430, BOUCHE = 215, BANDE = 345;          // distances au mur : tuyaux, chemins de câbles, bouches d'aération (au milieu près), bandes au sol
  function plafond(X, d, demi) {
    const a = Math.abs(X), mur = demi - a, c1 = PRES - PREMIERE;             // c1 : place de la première cabine
    let e = Math.abs(mur - TUYAU);                                           // tuyau qui relie le haut des cabines
    if (e < 22) { const col = ((d - c1) % ECART + ECART) % ECART; return e > 18 ? K : col < 14 || col > ECART - 14 ? M3 : e < 5 ? MH : e < 12 ? M3 : M1; }
    e = Math.abs(mur - CHEMIN);                                              // chemin de câbles : deux rives, des câbles, des traverses
    if (e < 36) return e > 30 ? K : d % 130 < 9 ? M3 : Math.floor((mur - CHEMIN + 30) / 6) % 2 ? M1 : M2;
    if (a < 34 && (d % 195 + 195) % 195 < 14) return M1;                     // traverses du rail
    if (a < 15) return a > 11 ? K : a < 4 ? MH : M2;                         // rail du bras
    e = Math.abs(a - BOUCHE);                                                // bouches d'aération
    const b = ((d - 500) % 780 + 780) % 780;
    if (e < 90 && b < 140 && d > 400) return e > 82 || b < 8 || b > 132 ? M3 : Math.floor(b / 11) % 2 ? K : M1;
    return 0;
  }
  // Câbles au sol : chacun va de (x0, d0) à (x1, d1) en ondulant. x en parts de la demi-largeur (-1 mur gauche, 1 mur droit).
  const CABLES = [{ d0: 380, d1: 3590, x0: .1, x1: -.06, a: 34, p: 250, f: 0 }, { d0: 1720, d1: 3590, x0: -.05, x1: -.3, a: 40, p: 330, f: 2 },
    { d0: 840, d1: 1380, x0: .34, x1: .66, a: 22, p: 150, f: 1 }, { d0: 1250, d1: 2150, x0: -.02, x1: -.66, a: 26, p: 190, f: 4 }, { d0: 420, d1: 760, x0: -.36, x1: .08, a: 16, p: 120, f: 3 }];
  const cableX = (c, d, demi) => (c.x0 + (c.x1 - c.x0) * (d - c.d0) / (c.d1 - c.d0)) * demi + c.a * Math.sin(d / c.p + c.f);
  function sol(X, d, demi) {
    const mur = demi - Math.abs(X), k = Math.round((d - (PRES - PREMIERE)) / ECART), dc = d - (PRES - PREMIERE) - k * ECART;
    if (Math.abs(mur - BANDE) < 18 && k >= 0 && k < PAR_MUR && Math.abs(dc) < 150) return Math.floor((mur + dc + 2000) / 28) % 2 ? LU : K;   // bandes de sécurité devant les cabines
    for (const c of CABLES) if (d >= c.d0 && d <= c.d1) { const e = Math.abs(X - cableX(c, d, demi)); if (e < 7) return e < 2.2 ? M3 : K; }
    return 0;
  }
  // Style normal : un meuble devient un dessin lisse. Chaque forme porte sa teinte en classe (lt- pour les aplats, ls- pour les traits).
  let nbSVG = 0;
  function meubleSVG(d, cls) {
    const n = v => Math.round(v * 10) / 10, id = 'lbm' + nbSVG++, mv = t => t === 'MV' ? ` fill="url(#${id})"` : '';
    return `<svg xmlns="${NS}" class="lb-ms${cls ? ' ' + cls : ''}" viewBox="0 0 ${d.w} ${d.h}" preserveAspectRatio="none"><defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" style="stop-color:var(--c-m3)"/><stop offset=".14" style="stop-color:var(--c-m2)"/><stop offset="1" style="stop-color:var(--c-m1)"/></linearGradient></defs>`
      + d.f.map(s => s[0] === 'r' ? `<rect class="lt-${s[1]}"${mv(s[1])} x="${n(s[2])}" y="${n(s[3])}" width="${n(s[4])}" height="${n(s[5])}" rx="${n(s[6])}"/>`
      : s[0] === 'p' ? `<polygon class="lt-${s[1]}" points="${s[2].map(p => n(p[0]) + ',' + n(p[1])).join(' ')}"/>`
      : s[0] === 'c' ? `<circle class="lt-${s[1]}" cx="${n(s[2])}" cy="${n(s[3])}" r="${n(s[4])}"/>`
      : `<line class="ls-${s[1]}" x1="${n(s[2])}" y1="${n(s[3])}" x2="${n(s[4])}" y2="${n(s[5])}" stroke-width="${n(s[6])}" stroke-linecap="round"/>`).join('') + '</svg>';
  }
  // Style pixels : le même meuble, tramé sur pw x ph cases (0 : vide). Un trait fait toujours au moins une case de large.
  function tramer(d, pw, ph) {
    const out = new Uint8Array(pw * ph), sx = d.w / pw, sy = d.h / ph, fin = Math.max(sx, sy) * .5;
    for (const s of d.f) {
      const t = TN[s[1]];
      let x0, y0, x1, y1, dans;
      if (s[0] === 'r') { x0 = s[2]; y0 = s[3]; x1 = s[2] + s[4]; y1 = s[3] + s[5]; dans = () => true; }
      else if (s[0] === 'c') { const [, , cx, cy, r] = s; x0 = cx - r; x1 = cx + r; y0 = cy - r; y1 = cy + r; dans = (x, y) => (x - cx) ** 2 + (y - cy) ** 2 <= r * r; }
      else if (s[0] === 'l') {
        const [, , ax, ay, bx, by, e] = s, r = Math.max(e / 2, fin), vx = bx - ax, vy = by - ay, l2 = vx * vx + vy * vy || 1;
        x0 = Math.min(ax, bx) - r; x1 = Math.max(ax, bx) + r; y0 = Math.min(ay, by) - r; y1 = Math.max(ay, by) + r;
        dans = (x, y) => { const k = Math.min(1, Math.max(0, ((x - ax) * vx + (y - ay) * vy) / l2)); return (x - ax - vx * k) ** 2 + (y - ay - vy * k) ** 2 <= r * r; };
      } else {
        const p = s[2];
        x0 = Math.min(...p.map(q => q[0])); x1 = Math.max(...p.map(q => q[0])); y0 = Math.min(...p.map(q => q[1])); y1 = Math.max(...p.map(q => q[1]));
        dans = (x, y) => { let in_ = false; for (let i = 0, j = p.length - 1; i < p.length; j = i++) if ((p[i][1] > y) !== (p[j][1] > y) && x < (p[j][0] - p[i][0]) * (y - p[i][1]) / (p[j][1] - p[i][1]) + p[i][0]) in_ = !in_; return in_; };
      }
      const i0 = Math.max(0, Math.floor(x0 / sx)), i1 = Math.min(pw - 1, Math.ceil(x1 / sx)), j0 = Math.max(0, Math.floor(y0 / sy)), j1 = Math.min(ph - 1, Math.ceil(y1 / sy));
      for (let j = j0; j <= j1; j++) for (let i = i0; i <= i1; i++) {
        const x = (i + .5) * sx, y = (j + .5) * sy;
        if (x < x0 || x > x1 || y < y0 || y > y1 || !dans(x, y)) continue;
        if (t === 13) { if (!(i & 1) && !(j & 1)) out[j * pw + i] = G1; } else out[j * pw + i] = t;
      }
    }
    return out;
  }
  // Place d'un meuble sur l'image du style pixels (même calcul que pour les cabines)
  function placeMeuble(WL, m, w, h) {
    const U = HL / 1080, s = PERS / (PERS - m.z), demi = WL / 2 / U, X = m.ancre === 'left' ? m.x - demi : m.ancre === 'right' ? demi - m.x - w : m.x;
    const pw = Math.max(1, Math.round(w * U * s)), ph = Math.max(1, Math.round(h * U * s));
    return { w: pw, h: ph, x: Math.round(WL / 2 + X * U * s), y: m.haut ? Math.round(HL / 2 - HL / 2 * s) : Math.round(HL / 2 + (540 - (m.bas || 0)) * U * s) - ph };
  }
  // Style normal : on pose les meubles dans la pièce (une fois), et ce qui est à plat sur le plafond et le sol
  const meubles = mobilier();
  let brasEl = null, brasBasEl = null, brasPhase = -1;
  function poserMobilier() {
    const u = v => `calc(${Math.round(v * 10) / 10} * var(--u))`;
    // Un meuble du fond est dessiné plus petit puis regrossi, comme les cabines (echelleDessin). zoom réduit de lui-même la largeur
    // et la hauteur (écrites en --u) ; la position et le recul, eux, sont écrits divisés par f. fixe : taille réelle (le bras, qui bouge).
    const plan = (m, w, h, html, fixe) => {
      const el = document.createElement('div'), f = fixe ? 1 : echelleDessin(m.z), sur = v => f === 1 ? v : `calc(${v} / ${f})`;
      el.className = 'lb-mb'; el.setAttribute('aria-hidden', 'true');
      el.style.width = u(w); el.style.height = u(h);
      if (m.ancre === 'left') el.style.left = sur(u(m.x)); else if (m.ancre === 'right') el.style.right = sur(u(m.x)); else el.style.left = `calc(50% + ${sur(u(m.x))})`;
      if (m.haut) el.style.top = '0'; else el.style.bottom = sur(u(m.bas || 0));
      if (f === 1) el.style.transform = `translateZ(${m.z}px)`;
      else { el.style.zoom = String(f); el.style.transformOrigin = (m.ancre === 'right' ? 'right' : 'left') + (m.haut ? ' top' : ' bottom'); el.style.transform = `translateZ(calc(${m.z}px / ${f})) scale(calc(1 / ${f}))`; }
      voiles(el, m.voile ?? brume(m.z));
      el.innerHTML = html; world.append(el);
      return el;
    };
    for (const m of meubles) { const d = MEUBLES[m.nom], e = m.echelle || 1; plan(m, d.w * e, d.h * e, meubleSVG(d)); }
    brasEl = plan({ ancre: 'centre', x: -BRAS_W / 2, z: PREMIERE, haut: true }, BRAS_W, BRAS_H, meubleSVG(brasBas(0), 'lb-bras-bas') + meubleSVG(brasHaut), true);
    brasEl.classList.add('lb-bras'); brasBasEl = brasEl.querySelector('.lb-bras-bas');
    // Plafond : tuyaux, chemins de câbles, rail, bouches d'aération. Sol : bandes de sécurité, câbles. Glissés sous le voile du fond.
    const a_plat = (face, cls, css) => { const e = document.createElement('div'); e.className = 'lb-dc ' + cls; e.setAttribute('aria-hidden', 'true'); Object.assign(e.style, css); root.querySelector(face).prepend(e); return e; };
    for (const cote of ['left', 'right']) {
      a_plat('.lb-wc', 'lb-tuyau', { [cote]: u(TUYAU - 22), width: u(44), top: '0', bottom: '0' });
      a_plat('.lb-wc', 'lb-chemin', { [cote]: u(CHEMIN - 36), width: u(72), top: '0', bottom: '0' });
      for (let d = 500; d + 140 < LONG; d += 780) a_plat('.lb-wc', 'lb-bouche', { left: `calc(50% + ${u((cote === 'left' ? -1 : 1) * BOUCHE - 90)})`, width: u(180), top: d + 'px', height: '140px' });
      for (let k = 0; k < PAR_MUR; k++) a_plat('.lb-wf', 'lb-bande', { [cote]: u(BANDE - 18), width: u(36), bottom: (PRES - PREMIERE + k * ECART - 150) + 'px', height: '300px' });
    }
    a_plat('.lb-wc', 'lb-rail', { left: `calc(50% - ${u(34)})`, width: u(68), top: '0', bottom: '0' });
    // Les câbles : un seul dessin sur tout le sol. En largeur, 1000 = toute la pièce ; en longueur, les pixels de la pièce.
    const demi = 500, chemin = c => { let p = ''; for (let d = c.d0; d <= c.d1; d += 20) p += (p ? ' L' : 'M') + (500 + cableX({ ...c, a: c.a * demi / 960 }, d, demi)).toFixed(1) + ' ' + (LONG - d); return p; };
    a_plat('.lb-wf', 'lb-cables', { inset: '0' }).innerHTML = `<svg xmlns="${NS}" viewBox="0 0 1000 ${LONG}" preserveAspectRatio="none">` + CABLES.map(c => `<path class="lb-cable" d="${chemin(c)}"/><path class="lb-cable-r" d="${chemin(c)}"/>`).join('') + '</svg>';
  }
  // Style normal : le bras suit son programme. À chaque changement d'étape, on lui donne sa prochaine position et le temps pour y aller.
  function majBras(t) {
    if (!brasEl) return;
    const b = bras(t);
    if (b.phase === brasPhase) return;
    const s = still.matches ? 0 : b.reste.toFixed(2);
    brasPhase = b.phase;
    brasEl.style.transition = `transform ${s}s cubic-bezier(.45,0,.55,1)`; brasBasEl.style.transition = `transform ${s}s cubic-bezier(.45,0,.55,1)`;
    voiles(brasEl, brume(b.but.z));
    brasEl.style.transform = `translateZ(${b.but.z}px) translateX(calc(${b.cote * b.but.ecart} * (50vw - ${BRAS_MARGE} * var(--u))))`;
    brasBasEl.style.transform = `translateY(calc(${b.but.pose * BRAS_COURSE} * var(--u)))`;
  }

