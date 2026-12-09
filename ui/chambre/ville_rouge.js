    // ── Immeubles et mobilier de la ville rouge ──
    const OEIL = ['....7777....', '..77222277..', '.7222992227.', '72229II92227', '.7222992227.', '..77222277..', '....7777....'];
    // Drone de surveillance et son pinceau de lumière
    const drone = (x, y) => {
      R(x - 2, y, 5, 2, 1); HL(x - 6, y - 1, 5, 3); HL(x + 2, y - 1, 5, 3); P(x - 6, y - 2, 5); P(x + 6, y - 2, 5); P(x, y + 2, dark ? INK : GR2);
      glow(x, y + 2, 1, 1, 7, .9);
      if (dark) for (let k = 2; k < 30; k++) for (let j = -(k >> 3); j <= k >> 3; j++) if (bay(x + j, y + k) < .4 * (1 - k / 30)) lift(x + j, y + 2 + k, 1, 6);
    };
    // Smog : éclaircit un pixel sur k, de plus en plus vers le bas
    const brume = (y0, y1, k0, k1, cap = 5) => { for (let y = y0; y < y1; y++) { const k = k0 + (k1 - k0) * (y - y0) / (y1 - y0); for (let x = 0; x < W; x++) if (bay(x + (y >> 1), y) < k) lift(x, y, 1, cap); } };
    // Panache d'usine : des bouffées de plus en plus larges, poussées par le vent
    const panache = (x, y, n, seed, cap = 6) => {
      const r = RNG(seed);
      for (let s = 0, cx = x, cy = y; s < n; s++, cx += 2 + s * .35, cy -= 4 + r.int(0, 2)) {
        const rr = 3 + s * .9;
        for (let dy = -rr; dy <= rr; dy++) for (let dx = -rr * 1.4; dx <= rr * 1.4; dx++) { const d = Math.hypot(dx / 1.4, dy) / rr; if (d <= 1 && bay(cx + dx, cy + dy) < .8 * (1 - d) * (1 - s / (n + 3))) lift(cx + dx, cy + dy, 1, cap); }
      }
    };
    // Grillage et barbelés
    const barbele = (x0, x1, y, h) => {
      for (let yy = y; yy < y + h; yy++) for (let xx = x0; xx < x1; xx++) if ((xx + yy) % 4 === 0 || (xx - yy + 400) % 4 === 0) P(xx, yy, 4);
      for (let xx = x0; xx < x1; xx += 13) { VL(xx, y - 4, h + 4, 5); P(xx - 1, y - 5, 5); P(xx + 1, y - 5, 5); }
      HL(x0, y, x1 - x0, 5);
      for (let xx = x0; xx < x1; xx += 3) { P(xx, y - 3 - (Math.floor(xx / 3) % 2), 6); P(xx + 1, y - 2, 4); }
    };
    // Barre de logements : béton à joints, coulures, petites fenêtres toutes pareilles, barreaux en bas, antennes
    const bloc = (x0, w, top, seed) => {
      const r = RNG(seed), x1 = x0 + w;
      R(x0, top, w, BASE - top, 3);
      for (let yy = top + 5; yy < 266; yy += 13) HL(x0 + 2, yy, w - 5, 2);
      VL(x0, top, BASE - top, 5); VL(x0 + 1, top, BASE - top, 4); R(x1 - 3, top, 3, BASE - top, 2);
      R(x0 - 1, top, w + 2, 3, 4); HL(x0 - 1, top, w + 2, 6);
      for (let k = 0; k < 10; k++) { const sx = x0 + r.int(4, w - 6), len = r.int(12, 44); for (let j = 0; j < len; j++) if (bay(sx + j, top + 3 + j) < .7 * (1 - j / len)) P(sx, top + 3 + j, 2); }   // coulures
      const cols = Math.floor((w - 9) / 10);
      for (let y = top + 9, fi = 0; y < 256; y += 13, fi++) for (let i = 0; i < cols; i++) {
        const xx = x0 + 6 + i * 10;
        win(xx, y, 6, 7, r, null, 2, 4, .2, { lits: [AMB, 7, GR0, 7, GR1], triste: true, barreaux: y > 226 || r() < .25 });
        if (r() < .1) acUnit(xx, y + 9);
        if (r() < .07) dish(xx + 7, y + 2);
      }
      for (let k = 0, n = Math.floor(w / 16); k < n; k++) antenna(x0 + 7 + k * 16 + r.int(-2, 2), top, r.int(7, 19), k === 2);
      R(x1 - 26, top - 9, 16, 9, 2); HL(x1 - 26, top - 9, 16, 5); VL(x1 - 26, top - 9, 9, 4); D(x1 - 24, top - 6, 12, 4, 1, .5);
      dish(x0 + 12, top - 4);
    };
    // Tour du ministère : monolithe à nervures, fentes, grand écran à l'œil, projecteur sur le toit, porte gardée
    const ministere = (x0, w, top) => {
      const r = RNG(909), x1 = x0 + w, mx = x0 + (w >> 1);
      R(x0, top, w, BASE - top, 2);
      for (let xx = x0 + 6; xx < x1 - 4; xx += 6) for (let yy = top + 4; yy < 262; yy++) if (bay(xx, yy) < .5) P(xx, yy, 3);
      VL(x0, top, BASE - top, 5); VL(x0 + 1, top, BASE - top, 4); R(x1 - 3, top, 3, BASE - top, 1);
      for (let i = 0; i < 4; i++) { R(x0 + 4 + i * 5, top - 5 - i * 5, w - 8 - i * 10, 5, 2); HL(x0 + 4 + i * 5, top - 5 - i * 5, w - 8 - i * 10, 5); VL(x0 + 4 + i * 5, top - 5 - i * 5, 5, 4); }   // gradins
      VL(mx, top - 44, 24, 5); VL(mx + 1, top - 34, 14, 3); feu(mx, top - 45, 7, 1);
      R(mx - 15, top - 24, 6, 4, 4); P(mx - 16, top - 22, dark ? INK : GR2);   // projecteur
      const ex = x0 + 12, ey = top + 14, ew = w - 24, eh = 34;    // grand écran
      R(ex - 2, ey - 2, ew + 4, eh + 4, 1); R(ex - 1, ey - 1, ew + 2, eh + 2, 5);
      for (let j = 0; j < eh; j++) HL(ex, ey + j, ew, j & 1 ? 3 : 4);
      ELL(mx, ey + 13, 17, 8, dark ? 8 : 7); ELL(mx, ey + 13, 14, 5.5, 2); ELL(mx, ey + 13, 5, 5, dark ? SIG : 8); ELL(mx, ey + 13, 2, 2, 1); P(mx - 1, ey + 12, INK);
      T5(mx - 14, ey + 25, 'ORDRE', dark ? INK : GR2);
      glow(ex, ey, ew, eh, 12, .9);
      for (let yy = top + 60; yy < 250; yy += 9) for (let xx = x0 + 9; xx < x1 - 8; xx += 6) { const q = r(); if (q < .2 * PL) VL(xx, yy, 5, q < .03 ? AMB : q < .09 ? 7 : 5); else VL(xx, yy, 5, 1); }   // fentes
      for (const cx of [x0 + 3, x1 - 7]) { R(cx, 244, 4, 3, 1); P(cx + (cx < mx ? 4 : -1), 245, RED); }   // caméras
      R(x0, 256, w, BASE - 256, 2); HL(x0, 256, w, 5); HL(x0, 257, w, 3);
      T3(mx - 17, 260, 'MINISTERE', dark ? INK : GR2);
      for (const cx of [mx - 16, mx - 9, mx + 7, mx + 14]) { R(cx, 267, 3, BASE - 267, 4); VL(cx, 267, BASE - 267, 6); }   // colonnes
      R(mx - 5, 269, 11, BASE - 269, 1); R(mx - 4, 270, 9, BASE - 270, dark ? AMB : GR0); D(mx - 4, 270, 9, BASE - 270, 2, .5); VL(mx, 270, BASE - 270, 2);
      glow(mx - 4, 270, 9, 20, 8, .6);
    };
    // Usine : toit en dents de scie, vitres d'atelier, tuyaux, cuve, deux cheminées, four qui rougeoie
    const usine = (x0, w, top) => {
      const r = RNG(808), x1 = x0 + w;
      R(x0, top, w, BASE - top, 2); VL(x0, top, BASE - top, 5); VL(x0 + 1, top, BASE - top, 3); R(x1 - 3, top, 3, BASE - top, 1);
      for (let k = 0; k < 5; k++) { const sx = x0 + k * 18; for (let i = 0; i < 18; i++) { const hh = Math.floor(i * 12 / 18); VL(sx + i, top - hh, hh + 1, 2); P(sx + i, top - hh, 5); } VL(sx + 17, top - 10, 10, dark ? 7 : 4); glow(sx + 17, top - 10, 1, 10, 6, .5); }
      brick(x0 + 2, top + 3, w - 6, BASE - top - 30, 3, r, .4);
      for (let xx = x0 + 6; xx < x1 - 8; xx += 6) { const c = r() < .55 * PL ? r.pick([AMB, GR0, 7, 7]) : 1; R(xx, top + 7, 4, 9, c); HL(xx, top + 11, 4, 2); if (c === AMB) glow(xx, top + 7, 4, 9, 6, .4); }
      HL(x0 + 2, top + 21, w - 6, 5); HL(x0 + 2, top + 22, w - 6, 6); HL(x0 + 2, top + 23, w - 6, 3);   // tuyaux
      for (let xx = x0 + 10; xx < x1 - 6; xx += 14) R(xx, top + 20, 2, 5, 4);
      VL(x1 - 12, top + 23, BASE - top - 23, 5); VL(x1 - 11, top + 23, BASE - top - 23, 3);
      for (const [cx, ch, sd] of [[x0 + 16, 96, 61], [x0 + 38, 74, 62]]) {                      // cheminées
        const ct = top - ch;
        for (let yy = ct; yy < top - 4; yy++) { const hw = 3 + Math.floor((yy - ct) / 34); HL(cx - hw, yy, hw * 2 + 1, 3); P(cx - hw, yy, 5); P(cx + hw, yy, 2); }
        R(cx - 4, ct, 9, 3, 4); HL(cx - 4, ct, 9, 6);
        R(cx - 3, ct + 9, 7, 4, RED); R(cx - 3, ct + 19, 7, 4, GR0);
        feu(cx, ct - 1, 6, 1);
        panache(cx + 2, ct - 4, 13, sd);
      }
      ELL(x0 + 66, top - 8, 9, 9, 3); ELL(x0 + 64, top - 10, 6, 6, 4, .5); HL(x0 + 57, top - 8, 19, 2); VL(x0 + 60, top, 2, 2); VL(x0 + 72, top, 2, 2);   // cuve
      const py = 262;                                             // portail du four
      R(x0 + 44, py, 36, BASE - py, 1); HL(x0 + 44, py, 36, 5);
      R(x0 + 47, py + 3, 30, BASE - py - 3, AMB); D(x0 + 47, py + 3, 30, BASE - py - 3, RED, .55, 1, 0); D(x0 + 47, py + 3, 30, 12, 2, .45); D(x0 + 47, py + 15, 30, 10, GR0, .2, 2, 1);
      for (let xx = x0 + 47; xx < x0 + 77; xx += 10) VL(xx, py + 3, BASE - py - 3, 2);
      glow(x0 + 47, py + 3, 30, BASE - py - 3, 14, 1);
      R(x0 + 5, py + 2, 34, 10, 1); HL(x0 + 5, py + 2, 34, 5); T5(x0 + 8, py + 4, 'USINE', dark ? AMB : GR0); glow(x0 + 8, py + 4, 29, 7, 7, .6);
      R(x0 + 8, py + 15, 12, 13, 1); R(x0 + 9, py + 16, 10, 12, 3); for (let yy = py + 17; yy < BASE; yy += 2) HL(x0 + 9, yy, 10, 4);   // rideau de fer
      R(x0 + 24, py + 15, 10, 13, 4); R(x0 + 25, py + 16, 8, 5, dark ? GR0 : 5); HL(x0 + 24, py + 15, 10, 6);   // pointeuse
    };
    // Poste de contrôle sous la voie rapide : portique, panneau à l'œil, guérite, barrière, grillages
    const controle = () => {
      barbele(173, 200, 268, 22); barbele(300, 328, 268, 22);
      for (const px of [200, 298]) { R(px, 246, 3, BASE - 246, 4); VL(px, 246, BASE - 246, 6); R(px - 1, BASE - 4, 5, 4, 3); }
      R(200, 244, 101, 4, 3); HL(200, 244, 101, 6); HL(200, 247, 101, 2);
      for (let xx = 204; xx < 298; xx += 6) LN(xx, 245, xx + 3, 246, 5);
      R(232, 226, 66, 18, 1); R(233, 227, 64, 16, 5); R(234, 228, 62, 14, 2);   // panneau sur le portique
      SPR(238, 231, OEIL); T5(254, 231, 'OBEIS', dark ? SIG : 8); HL(254, 240, 29, dark ? INK : GR2);
      glow(232, 226, 66, 18, 9, .7);
      R(205, 250, 27, 8, 1); T3(207, 251, 'ZONE 7', dark ? AMB : GR0);
      for (const lx of [222, 276]) { R(lx, 248, 4, 2, 5); P(lx + 1, 250, dark ? INK : GR1); P(lx + 2, 250, dark ? INK : GR1); if (dark) for (let k = 1; k < 34; k++) for (let j = -(k >> 2); j <= k >> 2; j++) if (bay(lx + 1 + j, 250 + k) < .55 * (1 - k / 40)) lift(lx + 1 + j, 250 + k, 1, 7); }
      R(238, 266, 14, 24, 4); VL(238, 266, 24, 6); R(250, 266, 2, 24, 2); HL(237, 265, 16, 6); HL(238, 264, 14, 5);   // guérite
      R(240, 270, 9, 8, dark ? AMB : GR0); D(240, 270, 9, 8, GR0, .5); R(243, 273, 2, 2, 2); HL(242, 275, 4, 2); glow(240, 270, 9, 8, 7, .7);
      VL(256, 278, 12, 5); R(255, 276, 3, 3, 6);                  // barrière rayée
      for (let i = 0; i < 40; i++) P(258 + i, 277 - Math.floor(i / 20), Math.floor(i / 4) % 2 ? RED : GR2);
      P(298, 276, RED);
    };
    // Lampes au sodium sur la voie rapide, et le convoi qui passe
    const convoi = D0 => {
      for (let x = 20; x < W; x += 80) { VL(x, D0 - 20, 20, 5); HL(x, D0 - 20, 6, 5); P(x + 5, D0 - 19, dark ? AMB : GR0); P(x + 6, D0 - 19, dark ? AMB : GR0); glow(x + 5, D0 - 19, 2, 1, 12, 1); }
      van(120, D0 - 1, 1, 'FRET', { body: 4, hi: 6, bas: 3, encre: 6, trait: 5 });
      van(196, D0 - 1, 1, 'ZONE', { body: 2, hi: 5, bas: 4, encre: GR0, trait: RED, grille: true, gyro: true });
      van(236, D0 - 1, 1, 'ZONE', { body: 2, hi: 5, bas: 4, encre: GR0, trait: RED, grille: true });
      car(286, D0 - 1, 1, 2, 5, 1, { police: true });
      car(470, D0 - 1, 1, 4, 5, 3); van(560, D0 - 1, 1, 'FRET', { body: 4, hi: 6, bas: 3, encre: 6, trait: 5 });
    };

