  // ── Cabine de création : fonctions de calcul (sans la page, pour les tests) ──
  // Un tube de verre sur son socle, relié au plafond par un tuyau. Dedans, un Phospho en cours de création :
  // il est construit des pieds vers la tête. Sous la ligne de balayage il est plein, au-dessus il n'est qu'un contour en pointillés.
  // Dessin en pixels : CW x CH cases, une teinte par case (0 : vide, sinon un rang du tableau TEINTES).
  const CW = 64, CH = 275, CAB_Y = 99;                // largeur, hauteur (toute la hauteur du mur), début de la cabine sous le tuyau
  // Teintes : contour, métal (3 tons + reflet), liquide (bord, milieu, cœur), Phospho (sombre, clair), lumière, blanc
  const K = 1, M1 = 2, M2 = 3, M3 = 4, MH = 5, G1 = 6, G2 = 7, G3 = 8, F1 = 9, F2 = 10, LU = 11, WH = 12;
  const TEINTES = ['vide', 'contour', 'métal sombre', 'métal', 'métal clair', 'reflet', 'liquide bord', 'liquide', 'liquide cœur', 'Phospho sombre', 'Phospho clair', 'lumière', 'blanc'];
  const BAY4 = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];
  const CHIFFRES = ['111101101101111', '010110010010111', '111001111100111', '111001111001111', '101101111001001', '111100111001111', '111100111101111', '111001010010010', '111101111101111', '111101111001111'];
  // Phospho en petit (30 x 50) : k le tour de l'écran, m ses reflets, s l'écran éteint, e le visage, a ses petites lumières
  // (antenne, voyant, baskets), h le sweat, H ses reflets, c les cordons, g les gants et le bas du sweat, d le pantalon, w les semelles
  const PHOSPHO = [
    '.........................a....',
    '........................k.....',
    '.......................k......',
    '...kkkkkkkkkkkkkkkkkkkkkkkk...',
    '..kkmmmmmmmmmmmmmmmmmmmmmmkk..',
    '.kkkkkkkkkkkkkkkkkkkkkkkkkkkk.',
    '.kkkksssssssssssssssssssskkkk.',
    '.kkksssssssssssssssssssssskkk.',
    '.kkksssssssssssssssssssssskkk.',
    '.kkksssssssssssssssssssssskkk.',
    '.kkkssssseeesssssseeessssskkk.',
    '.kkkssssseeesssssseeessssskkk.',
    '.kkkssssseeesssssseeessssskkk.',
    '.kkksssssssssssssssssssssskkk.',
    '.kkksssssssssssssssssssssskkk.',
    '.kkksssssssessssssessssssskkk.',
    '.kkksssssssseeeeeesssssssskkk.',
    '.kkksssssssssssssssssssssskkk.',
    '.kkksssssssssssssssssssssskkk.',
    '.kkksssssssssssssssssssssskkk.',
    '.kkkksssssssssssssssssssskkkk.',
    '.kkkkkkkkkkkkkkkkkkkkkkkkkkkk.',
    '.kkkmmmmmkkkkkkkkkkkkkkaaakkk.',
    '.kkkmmmmmkkkkkkkkkkkkkkaaakkk.',
    '..kkkkkkkkkkkkkkkkkkkkkkkkkk..',
    '...kkkkkkkkkkkkkkkkkkkkkkkk...',
    '.............dddd.............',
    '.............dddd.............',
    '...hhhhhhHHHHddddHHHHhhhhhh...',
    '..hhhhhhhhhhhddddhhhhhhhhhhh..',
    '..hhhhhhhhhhchhhhchhhhhhhhhh..',
    '..hhhh.hhhhhchhhhchhhhh.hhhh..',
    '..hhhh.hhhhhchhhhchhhhh.hhhh..',
    '..hhhh.hhhhhchhhhchhhhh.hhhh..',
    '..hhhh.hhhhhhhhhhhhhhhh.hhhh..',
    '..hhhh.hhhHHHHHHHHHHhhh.hhhh..',
    '..hhhh.hhhHhhhhhhhhHhhh.hhhh..',
    '..hhhh.hhhHhhhhhhhhHhhh.hhhh..',
    '..hhhh.hhhHhhhhhhhhHhhh.hhhh..',
    '..gggg.hhhhhhhhhhhhhhhh.gggg..',
    '..gggg.gggggggggggggggg.gggg..',
    '..gggg...ddddd..ddddd...gggg..',
    '.........ddddd..ddddd.........',
    '.........ddddd..ddddd.........',
    '.........ddddd..ddddd.........',
    '.........ddddd..ddddd.........',
    '.........ddddd..ddddd.........',
    '........daaddd..dddaad........',
    '........dddddd..dddddd........',
    '........wwwwww..wwwwww........'];
  const PW = 30, PH = PHOSPHO.length, PX = (CW - PW) / 2, PY = CAB_Y + 46;   // place de Phospho dans le tube
  const plein = (x, y) => y >= 0 && y < PH && x >= 0 && x < PW && PHOSPHO[y][x] !== '.';
  // Rangée de la ligne de balayage (dans le dessin de Phospho) : tout en bas à 0, au-dessus de l'antenne à 1
  const balayage = p => Math.round(PH * (1 - Math.min(1, Math.max(0, p))));
  // Le dessin : p la progression (0 à 1), t le temps en secondes (bulles, clignotements). Rend CW x CH teintes.
  // sortie (facultatif, voir naissance.js) : { niveau, verre, corps, pied, alerte } quand le tube se vide et s'ouvre.
  function cabine(p, t, sortie) {
    p = Math.min(1, Math.max(0, Number(p) || 0)); t = Number(t) || 0;
    const g = new Uint8Array(CW * CH), fini = p >= 1, pas = Math.floor(t * 8);
    const put = (x, y, c) => { x = Math.round(x); y = Math.round(y); if (x >= 0 && x < CW && y >= 0 && y < CH) g[y * CW + x] = c; };
    const rect = (x, y, w, h, c) => { for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) put(x + i, y + j, c); };
    const cadre = (x, y, w, h, c, bord) => { rect(x, y, w, h, bord); rect(x + 1, y + 1, w - 2, h - 2, c); };
    const dith = (x, y, c, d) => { if (d > (BAY4[(y & 3) * 4 + (x & 3)] + .5) / 16) put(x, y, c); };
    const Y = CAB_Y;

    // Tuyau jusqu'au plafond, avec ses colliers
    rect(27, 0, 10, Y, K); rect(28, 0, 8, Y, M1); rect(29, 0, 2, Y, M2); rect(30, 0, 1, Y, M3);
    for (let y = 6; y < Y - 6; y += 24) { rect(26, y, 12, 4, K); rect(27, y + 1, 10, 2, M2); put(28, y + 1, MH); }
    // Tête : bloc de machine, grilles d'aération, voyant
    cadre(12, Y, 40, 17, M2, K); rect(13, Y + 1, 38, 1, MH); rect(13, Y + 2, 4, 14, M1); rect(47, Y + 2, 4, 14, M1);
    for (let y = Y + 5; y <= Y + 11; y += 3) { rect(20, y, 24, 1, K); rect(20, y + 1, 24, 1, M3); }
    put(15, Y + 4, pas % 16 < 8 ? LU : M3); put(48, Y + 4, K); put(15, Y + 13, K); put(48, Y + 13, K);
    cadre(15, Y + 17, 34, 4, M1, K); for (let x = 19; x < 46; x += 5) rect(x, Y + 18, 2, 2, K);
    cadre(11, Y + 21, 42, 5, M3, K); rect(12, Y + 22, 40, 1, MH);
    // Tube : verre, liquide plus clair au milieu, lampe en haut
    const T0 = Y + 26, T1 = Y + 119;                    // haut et bas du tube
    rect(13, T0, 38, T1 - T0, K);
    for (let y = T0; y < T1; y++) for (let x = 14; x < 50; x++) {
      const d = Math.abs(x - 31.5) / 18;                // 0 au milieu, 1 au bord
      if (sortie && y < T1 - (T1 - T0) * sortie.niveau) { put(x, y, K); dith(x, y, M1, .9 - d * .7); continue; }      // au-dessus du liquide : le tube vide
      put(x, y, G1); dith(x, y, G2, 1.15 - d * 1.5); dith(x, y, G3, .5 - d * 2.2);
      if (y > T1 - 12) dith(x, y, G1, (y - (T1 - 12)) / 12);                 // le fond du tube s'assombrit
    }
    if (sortie && sortie.niveau > 0 && sortie.niveau < 1) { const ys = Math.round(T1 - (T1 - T0) * sortie.niveau); for (let x = 14; x < 50; x++) put(x, ys + (Math.sin(x * .6 + t * 9) > .4 ? 1 : 0), WH); }
    rect(14, T0, 36, 4, sortie && sortie.alerte && pas % 4 < 2 ? LU : WH); rect(14, T0, 2, 4, LU); rect(48, T0, 2, 4, LU);
    for (let y = T0 + 4; y < T0 + 14; y++) for (let x = 14; x < 50; x++) dith(x, y, y < T0 + 8 ? WH : G3, 1 - (y - T0 - 4) / 10);
    // Bulles : elles montent, chacune à sa vitesse
    if (!sortie) for (let b = 0; b < 9; b++) {
      const bx = 16 + (b * 37 % 32), v = 5 + (b * 13 % 7), by = T1 - 3 - ((t * v + b * 23) % (T1 - T0 - 10));
      put(bx + Math.round(Math.sin(t * 2 + b) * .7), by, WH); if (b % 3 === 0) put(bx + 1, by - 1, G3);
    }
    // Phospho : plein sous la ligne de balayage, contour en pointillés au-dessus
    const ligne = balayage(p), flotte = fini ? Math.round(Math.sin(t * 1.3)) : 0, cligne = fini && pas % 40 < 2;
    const TON = { k: F1, m: F2, s: K, e: fini && !cligne ? WH : K, a: fini ? LU : F2, h: F2, H: G3, c: WH, g: F1, d: F1, w: WH };
    if (sortie && fini) { if (sortie.corps) for (let y = 0; y < BH; y++) for (let x = 0; x < BW; x++) { const c = sortie.corps[y * BW + x], Yc = sortie.pied - BH + 1 + y; if (c && Yc > T0 + 3) put(32 - BW / 2 + x, Yc, c); } }
    else for (let y = 0; y < PH; y++) for (let x = 0; x < PW; x++) {
      const ch = PHOSPHO[y][x];
      if (ch === '.') continue;
      if (y >= ligne) { put(PX + x, PY + y + flotte, TON[ch]); continue; }
      const bord = !plein(x - 1, y) || !plein(x + 1, y) || !plein(x, y - 1) || !plein(x, y + 1);
      if (bord && (x + y + pas) % 2 === 0) put(PX + x, PY + y, WH);
    }
    if (!fini) {                                         // la ligne de balayage, et quelques étincelles juste au-dessus
      const ly = PY + ligne;
      for (let x = 14; x < 50; x++) put(x, ly, Math.abs(x - 31.5) < 13 ? WH : LU);
      for (let k = 0; k < 5; k++) { const sx = 17 + ((pas * 7 + k * 11) % 30); if (plein(sx - PX, ligne - 1 - (k % 2))) put(sx, ly - 1 - (k % 2), WH); }
    }
    // Reflet du verre, à gauche
    const bordVerre = sortie ? Math.round(T1 - (T1 - T0 - 8) * sortie.verre) : T1;          // le bas du verre, quand il se lève
    if (sortie && sortie.verre > 0) { rect(13, bordVerre - 2, 38, 1, MH); rect(13, bordVerre - 1, 38, 1, M3); }
    for (let y = T0 + 16; y < Math.min(T1 - 14, bordVerre - 2); y++) if (y < T0 + 52 || (y > T0 + 58 && y < T0 + 68)) put(16, y, WH);
    // Collier du bas
    cadre(11, T1, 42, 5, M3, K); rect(12, T1 + 1, 40, 1, MH);
    cadre(15, T1 + 5, 34, 4, M1, K);
    // Socle : carter, cadran rond avec le pourcentage, voyants, pieds
    const S = T1 + 9;
    cadre(8, S, 48, 30, M2, K); put(8, S, 0); put(55, S, 0); put(8, S + 29, 0); put(55, S + 29, 0);
    rect(10, S + 1, 44, 1, MH); rect(9, S + 2, 4, 26, M1); rect(51, S + 2, 4, 26, M1);
    for (let y = -10; y <= 10; y++) for (let x = -10; x <= 10; x++) { const r = x * x + y * y; if (r <= 110) put(32 + x, S + 15 + y, r > 82 ? M3 : r > 58 ? K : M1); }
    for (let y = -7; y <= 7; y++) for (let x = -7; x <= 7; x++) if (x * x + y * y <= 56) put(32 + x, S + 15 + y, K);
    const pct = Math.min(99, Math.floor(p * 100));
    const ecrit = (c, x0) => { for (let i = 0; i < 15; i++) if (c[i] === '1') put(x0 + i % 3, S + 13 + Math.floor(i / 3), fini ? WH : LU); };
    if (!fini) { ecrit(CHIFFRES[Math.floor(pct / 10)], 28); ecrit(CHIFFRES[pct % 10], 33); }
    else if (pas % 8 < 6) { ecrit(CHIFFRES[0], 28); ecrit('101101110101101', 33); }                 // « OK », qui clignote
    for (let k = 0; k < 3; k++) { rect(14, S + 8 + k * 5, 5, 1, K); rect(14, S + 9 + k * 5, 5, 1, M3); }
    for (let k = 0; k < 3; k++) { rect(46, S + 7 + k * 5, 3, 3, K); put(47, S + 8 + k * 5, p * 3 > 2 - k || fini ? LU : M1); }
    cadre(11, S + 30, 42, 7, M1, K); for (let x = 15; x < 50; x += 4) rect(x, S + 32, 1, 3, K);
    for (let k = 0; k < 14; k++) {                       // deux pieds qui s'écartent
      const dx = Math.round(k * .62);
      rect(8 - dx, S + 33 + k, 7, 1, K); rect(9 - dx, S + 33 + k, 5, 1, k < 2 ? MH : M2); put(9 - dx, S + 33 + k, M1);
      rect(49 + dx, S + 33 + k, 7, 1, K); rect(50 + dx, S + 33 + k, 5, 1, k < 2 ? MH : M2); put(54 + dx, S + 33 + k, M1);
    }
    cadre(0, CH - 4, 12, 4, M3, K); cadre(52, CH - 4, 12, 4, M3, K);
    cadre(22, S + 37, 20, CH - S - 37, M1, K); rect(26, S + 39, 1, CH - S - 41, K); rect(37, S + 39, 1, CH - S - 41, K); rect(30, S + 40, 4, 2, M3);
    return g;
  }
  // Les 13 couleurs pour un éclairage, à partir du fond, de la lumière et de l'encre (trois couleurs [r, v, b]).
  // Thème sombre : métal teinté par la lumière, liquide sombre, Phospho clair. Labo blanc : métal blanc et gris, contour sombre, liquide bleu, Phospho en sweat blanc.
  function teintes(fond, lum, encre, blanc) {
    const mix = (a, b, k) => a.map((v, i) => Math.round(v + (b[i] - v) * k)), W = [255, 255, 255], N = [0, 0, 0];
    return blanc
      ? [null, mix(fond, encre, .82), mix(fond, encre, .34), mix(fond, encre, .16), mix(fond, W, .55), W,
        mix(fond, lum, .78), mix(fond, lum, .56), mix(fond, lum, .34), mix(lum, encre, .62), mix(fond, W, .7), lum, W]
      : [null, mix(fond, N, .45), mix(fond, lum, .13), mix(fond, lum, .22), mix(fond, lum, .34), mix(fond, lum, .52),
        mix(fond, lum, .2), mix(fond, lum, .3), mix(fond, lum, .42), mix(fond, lum, .5), mix(fond, lum, .8), lum, mix(lum, encre, .7)];
  }

