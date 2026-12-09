    // ── Immeubles du premier rang (ville verte) ──
    // Immeuble haussmannien : toit en zinc, lucarnes, cheminées, balcons filants, volets, café et tabac
    const f1 = (x0 = 0, w = 94) => {
      const r = RNG(101), eave = 172, x1 = x0 + w;
      R(x0, eave, w, BASE - eave, 4);
      for (let yy = eave + 3; yy < 266; yy += 4) for (let xx = x0; xx < x1 - 3; xx++) if (bay(xx, yy) < .25) P(xx, yy, 3);
      R(x1 - 3, eave, 3, BASE - eave, 3); VL(x1 - 1, eave, BASE - eave, 2);
      for (let yy = 150; yy < eave; yy++) {                       // toit mansardé
        const xr = x1 - 2 - Math.trunc((eave - yy) * .45);
        HL(x0, yy, xr - x0, 6);
        for (let xx = x0; xx < xr; xx++) { if (xx % 7 === 3) P(xx, yy, 5); else if (bay(xx, yy) < .42 - (yy - 150) * .014) P(xx, yy, GR0); }
        P(xr - 1, yy, 7);
      }
      HL(x0, 149, w - 12, 7); HL(x0, 150, w - 12, GR0);
      R(x0, eave - 2, w + 2, 3, 6); HL(x0, eave - 2, w + 2, 7); HL(x0, eave + 1, w + 1, 3);
      for (let xx = x0 + 1; xx < x1; xx += 3) P(xx, eave + 1, 6);
      for (let dx = x0 + 7; dx < x1 - 18; dx += 15) {             // lucarnes
        R(dx - 1, 155, 9, 15, 5); HL(dx - 2, 154, 11, 7); HL(dx - 1, 153, 9, 6);
        const lit = r() < .5 * PL;
        R(dx + 1, 157, 5, 10, lit ? AMB : 1); VL(dx + 3, 157, 10, 5); HL(dx + 1, 161, 5, 5);
        if (lit) glow(dx + 1, 157, 5, 10, 6, .5); else { P(dx + 1, 158, 3); P(dx + 2, 157, 3); }
      }
      for (const cx of [x0 + 24, x0 + 62]) {                      // cheminées
        R(cx, 136, 11, 14, 5); VL(cx, 136, 14, 7); R(cx + 9, 136, 2, 14, 3); HL(cx - 1, 136, 13, 6); brick(cx + 1, 139, 8, 10, 4, r, .6);
        for (let px = cx + 1; px < cx + 10; px += 3) { R(px, 132, 2, 4, 6); P(px, 132, 7); }
      }
      smoke(x0 + 29, 131, 30, 4); smoke(x0 + 68, 131, 22, 9);
      antenna(x0 + 48, 149, 12, false); HL(x0 + 45, 139, 7, 5); HL(x0 + 46, 142, 5, 5);
      const fy = [eave + 4, eave + 23, eave + 42, eave + 61, eave + 79];
      fy.forEach((y, fi) => {
        const balcon = fi === 0 || fi === 3;
        HL(x0, y - 3, w - 2, 5);
        for (let i = 0; i < 6; i++) {
          const xx = x0 + 6 + i * 15;
          win(xx, y + 1, 7, 12, r, null, 6, 6, .45);
          for (let yy = y + 1; yy < y + 13; yy++) { P(xx - 2, yy, yy % 2 ? 6 : 5); P(xx + 8, yy, yy % 2 ? 6 : 5); }   // volets
          if (!balcon) { HL(xx - 1, y + 12, 9, 7); for (let k = 0; k < 9; k += 2) P(xx - 1 + k, y + 13, 7); }
        }
        if (balcon) {
          HL(x0, y + 14, w - 1, 7); HL(x0, y + 15, w - 1, 3);
          HL(x0, y + 9, w - 2, 7);
          for (let xx = x0; xx < x1 - 2; xx += 2) for (let yy = y + 10; yy < y + 14; yy++) P(xx, yy, ((xx >> 1) + yy) % 2 ? 7 : 6);
          for (let xx = x0 + 2; xx < x1 - 2; xx += 15) VL(xx, y + 9, 5, GR0);
        }
      });
      for (const bx of [x0 + 12, x0 + 40, x0 + 70]) for (let k = 0; k < 6; k++) { P(bx + k, fy[3] + 8 - (k % 2), SAT); P(bx + k, fy[3] + 7 - (k % 3 === 0 ? 1 : 0), k % 3 === 0 ? 8 : SAT); }   // plantes aux balcons
      for (const bx of [x0 + 24, x0 + 55]) for (let k = 0; k < 5; k++) P(bx + k, fy[0] + 8 - (k % 2), SAT);
      VL(x1 - 5, eave + 2, BASE - eave - 2, 6);                   // gouttière
      for (let yy = eave + 10; yy < BASE; yy += 18) HL(x1 - 6, yy, 3, 7);
      shop(x0, 52, 'CAFE', r, { litc: AMB, signc: AMB, aw: [SAT, 7], door: 'r', items: 'b' });
      shop(x0 + 52, w - 52, 'TABAC', r, { litc: 8, signc: INK, aw: null, door: 'l', items: 'k' });
    };
    const terrasse = () => {                                      // terrasse du café et ardoise du menu, sur le trottoir
      for (const tx of [4, 18, 32]) {
        HL(tx, BASE + 2, 6, GR0); VL(tx + 3, BASE + 3, 4, 5); HL(tx + 1, BASE + 6, 4, 5);
        P(tx + 1, BASE + 1, AMB); P(tx + 4, BASE + 1, INK);
        for (const cxx of [tx - 3, tx + 7]) { VL(cxx, BASE + 1, 6, 5); HL(cxx, BASE + 4, cxx < tx ? 3 : 1, 5); }
      }
      R(46, BASE - 2, 5, 8, 1); R(47, BASE - 1, 3, 5, 3); P(48, BASE, INK); P(48, BASE + 2, GR2); VL(46, BASE + 6, 2, 4); VL(50, BASE + 6, 2, 4);
    };
    // Immeuble de brique : château d'eau, escaliers de secours, hôtel et fleuriste
    const f2 = (x0 = 98, w = 74, top = 95) => {
      const r = RNG(202), x1 = x0 + w;
      R(x0, top, w, BASE - top, 2);
      brick(x0 + 1, top + 4, w - 4, BASE - top - 28, 3, r, .55);
      VL(x0, top, BASE - top, 5); VL(x0 + 1, top, BASE - top, 4); R(x1 - 3, top, 3, BASE - top, 1);
      R(x0 - 2, top, w + 4, 4, 4); HL(x0 - 2, top, w + 4, 7); HL(x0 - 2, top + 1, w + 4, 5);
      for (let xx = x0 - 1; xx < x1 + 2; xx += 3) P(xx, top + 4, 4);
      waterTower(x0 + 26, top);
      R(x0 + 52, top - 12, 14, 12, 3); HL(x0 + 52, top - 12, 14, 6); VL(x0 + 52, top - 12, 12, 5); R(x0 + 56, top - 8, 4, 8, 1); P(x0 + 58, top - 4, 7);
      P(x0 + 59, top - 10, AMB); glow(x0 + 59, top - 10, 1, 1, 7, .9);
      antenna(x0 + 68, top, 22); dish(x0 + 8, top - 4);
      R(x0 + 14, top - 5, 7, 5, 4); HL(x0 + 14, top - 5, 7, 6); D(x0 + 15, top - 3, 5, 2, 2, .5);
      smoke(x0 + 17, top - 7, 12, 6);
      for (const px of [x0 + 47, x0 + 50]) { P(px, top - 1, GR1); P(px + 1, top - 2, GR1); }   // pigeons
      const xs = [0, 1, 2, 3].map(i => x0 + 7 + i * 17);
      for (let y = top + 9, fl = 0; y < 262; y += 16, fl++) {
        xs.forEach((xx, i) => {
          win(xx, y, 9, 10, r, null, 5, 6, .42);
          if ((i === 0 || i === 3) && r() < .35) acUnit(xx + 2, y + 12);
          if (r() < .2) for (let k = 0; k < 8; k++) P(xx + k, y + 10, k % 2 ? SAT : 8);
        });
        const px0 = xs[1] - 3, px1 = xs[2] + 12;                  // escalier de secours
        HL(px0, y + 12, px1 - px0, 7); HL(px0, y + 13, px1 - px0, 3);
        HL(px0, y + 7, px1 - px0, 6);
        for (let xx = px0; xx < px1; xx += 3) VL(xx, y + 7, 5, 6);
        if (fl % 2 === 0) { LN(px0 + 3, y + 12, px1 - 6, y + 28, 7); LN(px0 + 4, y + 12, px1 - 5, y + 28, 5); }
        else { LN(px1 - 4, y + 12, px0 + 5, y + 28, 7); LN(px1 - 5, y + 12, px0 + 4, y + 28, 5); }
      }
      const sx = x1 + 1, sy = 118;                                // enseigne verticale
      R(sx, sy - 2, 9, 45, 1); VL(sx, sy - 2, 45, 5); VL(sx + 8, sy - 2, 45, 5); HL(sx, sy - 2, 9, 5); HL(sx, sy + 42, 9, 5);
      HL(x1 - 1, sy + 4, 2, 6); HL(x1 - 1, sy + 34, 2, 6);
      VT5(sx + 2, sy + 1, 'HOTEL', dark ? SIG : 8); glow(sx, sy, 9, 42, 10, 1);
      shop(x0, 34, 'FLEURS', r, { litc: 8, signc: SIG, aw: [5, 6], door: 'l', items: 'f' });
      const hx = x0 + 36, hw = w - 36, hm = hx + (hw >> 1);       // entrée de l'hôtel
      R(hx, 266, hw, 24, 2); R(hx, 266, hw, 6, 1); HL(hx, 266, hw, 5);
      R(hx + 4, 272, hw - 8, 3, 5); HL(hx + 4, 272, hw - 8, 7);
      for (let xx = hx + 5; xx < hx + hw - 5; xx += 3) P(xx, 275, dark ? AMB : GR0);
      glow(hx + 5, 275, hw - 10, 1, 8, .9);
      R(hx + 9, 277, hw - 18, 13, AMB); D(hx + 9, 277, hw - 18, 13, GR0, .5, 1, 0); D(hx + 9, 277, hw - 18, 13, INK, .12); VL(hm, 277, 13, 5); VL(hm - 1, 277, 13, 3);
      R(hx + 9, 277, hw - 18, 1, 5);
      P(hm - 2, 284, INK); P(hm + 1, 284, INK);
      T3(hm - 9, 267, 'HOTEL', AMB);
      glow(hx + 9, 277, hw - 18, 13, 10, .8);
    };
    const jardinieres = () => {                                   // devant le fleuriste et l'hôtel, sur le trottoir
      const r = RNG(212), x0 = 98, hx = x0 + 36, hw = 38;
      for (let bx = x0 + 10; bx < x0 + 32; bx += 5) { R(bx, BASE - 1, 4, 4, 4); HL(bx, BASE - 1, 4, 6); for (let k = 0; k < 4; k++) { P(bx + k, BASE - 2 - (k % 2), r.pick([SAT, RED, AMB, INK, 8])); P(bx + k, BASE - 3, SAT); } }
      for (const px of [hx + 3, hx + hw - 7]) { R(px, BASE - 5, 4, 6, 4); HL(px, BASE - 5, 4, 6); for (let k = 0; k < 4; k++) { P(px + k, BASE - 6 - (k % 2), SAT); P(px + k, BASE - 8 + (k % 2), SAT); } P(px + 1, BASE - 9, 8); }
    };
    // Cinéma : fronton à gradins, enseigne verticale à ampoules, marquise, affiches, cordons
    const f3 = (x0 = 328, w = 90, top = 196) => {
      const r = RNG(303), x1 = x0 + w;
      R(x0, top, w, BASE - top, 3);
      VL(x0, top, BASE - top, 5); R(x1 - 3, top, 3, BASE - top, 2);
      for (let xx = x0 + 6; xx < x1 - 4; xx += 8) VL(xx, top + 3, 58, 4);
      R(x0 + 20, top - 5, w - 40, 5, 3); HL(x0 + 20, top - 5, w - 40, 6);
      R(x0 + 30, top - 10, w - 60, 5, 3); HL(x0 + 30, top - 10, w - 60, 6);
      HL(x0, top, 20, 6); HL(x1 - 20, top, 20, 6);
      HL(x0 + 22, top - 2, w - 44, dark ? SIG : 7); glow(x0 + 22, top - 2, w - 44, 1, 6, .6);
      [x0 + 36, x0 + 50, x0 + 64].forEach((xx, i) => win(xx, top + 8, 7, 16, r, dark && i !== 1, 5, 6));
      const ax = x0 + 76;                                         // affiche
      R(ax, top + 6, 10, 22, 1); R(ax + 1, top + 7, 8, 20, 6); D(ax + 1, top + 7, 8, 9, 8, .5); ELL(ax + 5, top + 14, 2, 2, AMB); HL(ax + 2, top + 22, 6, GR2); HL(ax + 2, top + 24, 4, GR2);
      glow(ax, top + 6, 10, 22, 5, .35);
      const sx = x0 + 10, sy = top - 36;                          // enseigne verticale
      R(sx, sy, 13, 86, 1);
      for (let yy = sy; yy < sy + 86; yy += 2) { const a = (yy >> 1) % 2; P(sx, yy, dark ? (a ? AMB : INK) : GR0); P(sx + 12, yy, dark ? (a ? INK : AMB) : GR0); }
      for (let xx = sx; xx < sx + 13; xx += 2) { P(xx, sy, dark ? AMB : GR0); P(xx, sy + 85, dark ? AMB : GR0); }
      SPR(sx + 2, sy + 3, ['....I....', '...III...', 'IIIIIIIII', '.IIIIIII.', '..IIIII..', '.III.III.', '.I.....I.']);
      for (let k = 0; k < 6; k++) glyph(F5, 'CINEMA'[k], sx + 4, sy + 14 + k * 11, dark ? SIG : 8);
      glow(sx, sy, 13, 86, 12, 1);
      HL(sx + 13, sy + 30, 3, 5); HL(sx + 13, sy + 60, 3, 5);
      const my = 254;                                             // marquise
      R(x0 + 26, my, w - 30, 13, 1); HL(x0 + 26, my, w - 30, 6);
      R(x0 + 28, my + 2, w - 34, 8, GR1); HL(x0 + 28, my + 2, w - 34, GR2);
      T3(x0 + 30, my + 4, 'SEANCE MINUIT', 1);
      for (let xx = x0 + 26; xx < x1 - 4; xx += 2) P(xx, my + 12, dark ? ((xx >> 1) % 2 ? AMB : INK) : GR0);
      glow(x0 + 26, my + 2, w - 30, 10, 12, 1);
      for (let i = 0; i < 6; i++) P(x0 + 26 - i, my + i, 4);
      const ey = 268;                                             // entrée
      R(x0 + 4, ey, w - 8, BASE - ey, 2);
      R(x0 + 30, ey, w - 38, BASE - ey, AMB); D(x0 + 30, ey, w - 38, BASE - ey, GR0, .6, 1, 0); D(x0 + 30, ey, w - 38, BASE - ey, INK, .14); D(x0 + 30, ey + 12, w - 38, 10, 7, .3);
      for (let xx = x0 + 30; xx < x1 - 8; xx += 13) { VL(xx, ey, BASE - ey, 5); VL(xx + 1, ey, BASE - ey, 3); }
      R(x0 + 52, ey + 8, 10, 14, 3); R(x0 + 53, ey + 9, 8, 6, GR2); R(x0 + 56, ey + 11, 2, 2, 2); HL(x0 + 55, ey + 13, 4, 2); HL(x0 + 52, ey + 8, 10, 6);   // guichet
      for (const xx of [x0 + 6, x0 + 17]) {
        R(xx, ey + 3, 9, 15, 1); R(xx + 1, ey + 4, 7, 13, 5); D(xx + 1, ey + 4, 7, 6, 8, .5);
        ELL(xx + 4, ey + 9, 2, 2, xx === x0 + 6 ? RED : SIG); HL(xx + 2, ey + 13, 5, INK); HL(xx + 2, ey + 15, 3, GR2);
        glow(xx, ey + 3, 9, 15, 4, .4);
      }
      glow(x0 + 30, ey, w - 38, BASE - ey, 12, .8);
      R(x0 + 70, top - 9, 12, 9, 3); HL(x0 + 70, top - 9, 12, 6); D(x0 + 71, top - 6, 10, 4, 2, .5);
      antenna(x0 + 84, top, 14);
      for (const bx of [x0 + 34, x0 + 46, x0 + 58]) bush(bx, top - 10, 3);   // jardin sur le fronton
    };
    const cordons = () => { for (let xx = 360; xx < 378; xx += 6) { VL(xx, BASE - 1, 5, AMB); P(xx, BASE - 2, INK); for (let k = 1; k < 6; k++) P(xx + k, BASE + (k > 1 && k < 5 ? 1 : 0), RED); } };
    // Tour de verre : cases allumées par étages, reflet de lune, couronne, nacelle de lavage, hall
    const f4 = (x0 = 422, w = 92, top = 78, nom = 'PHOSPHO') => {
      const r = RNG(404), x1 = x0 + w, side = 16, lits = dark ? [7, 7, 7, 8, GR1, GR1, AMB, GR0, GR0] : [7, 7, 6, GR0, 6];
      R(x0, top, w, BASE - top, 2);
      R(x0, top, side, BASE - top, 3);
      for (let yy = top + 14; yy < 262; yy += 5) {
        HL(x0, yy + 4, w, 3);
        const lf = r.pick([.05, .1, .2, .2, .4, .75]) * (dark ? 1 : .5);
        let run = -1;
        for (let xx = x0 + side + 2; xx < x1 - 3; xx += 6) {
          if (r() < lf) {
            const c = run < 0 || r() < .4 ? r.pick(lits) : run;
            run = c;
            R(xx, yy, 5, 4, c);
            if (c === 8 || c === GR1 || c === AMB || c === GR2) { if (r() < .4) { P(xx + r.int(0, 3), yy + 3, 3); P(xx + r.int(0, 3), yy + 2, 3); } if (c !== GR1) glow(xx, yy, 5, 4, 5, .3); }
            if (c === GR1) HL(xx, yy, 5, GR2);
          } else { R(xx, yy, 5, 4, 1); run = -1; }
        }
        for (let xx = x0 + 2; xx < x0 + side - 1; xx += 5) R(xx, yy, 4, 4, r() < lf * .6 ? r.pick([7, 7, GR0]) : 2);
        HL(x0, yy + 4, side, 4);
      }
      for (let xx = x0 + side + 1; xx < x1 - 2; xx += 6) VL(xx, top + 14, 250 - top, 3);
      VL(x0 + side, top, BASE - top, 6); VL(x0, top, BASE - top, 6); R(x1 - 2, top, 2, BASE - top, 1);
      for (let yy = top + 14; yy < 262; yy++) for (let xx = x0 + side + 1; xx < x1 - 2; xx++) {   // reflet en biais sur le verre
        const k = (xx - x0) + (yy - top) * .55;
        if (k > 96 && k < 112 && bay(xx, yy) < .55) lift(xx, yy, 1, 7);
        if (k > 120 && k < 126 && bay(xx, yy) < .4) lift(xx, yy, 1, 7);
      }
      R(x0, top, w, 13, 1); HL(x0, top, w, 6); HL(x0, top + 13, w, 5); R(x0, top, side, 13, 2); VL(x0 + side, top, 13, 6); HL(x0, top, side, 7);   // bandeau du nom
      const tw = nom.length * 6 - 1;
      T5(x0 + side + ((w - side - tw) >> 1), top + 3, nom, dark ? SIG : 8); glow(x0 + side + 16, top + 3, 41, 7, 12, 1.1);
      R(x0 + 10, top - 10, w - 20, 10, 2); R(x0 + 10, top - 10, 10, 10, 3); HL(x0 + 10, top - 10, w - 20, 6); VL(x0 + 10, top - 10, 10, 6);   // couronne
      for (let xx = x0 + 22; xx < x1 - 12; xx += 4) VL(xx, top - 8, 6, 1);
      HL(x0 + 10, top - 1, w - 20, dark ? SIG : 7); glow(x0 + 10, top - 1, w - 20, 1, 6, .7);
      R(x0 + 24, top - 18, w - 48, 8, 2); R(x0 + 24, top - 18, 8, 8, 3); HL(x0 + 24, top - 18, w - 48, 6);
      HL(x0 + 24, top - 11, w - 48, dark ? SIG : 7);
      R(x0 + 38, top - 24, w - 76, 6, 3); HL(x0 + 38, top - 24, w - 76, 6);
      VL(x0 + (w >> 1), top - 44, 20, 6); VL(x0 + (w >> 1) + 1, top - 36, 12, 4);
      for (const yy of [top - 45, top - 34]) feu(x0 + (w >> 1), yy, 7, 1);
      dish(x0 + 30, top - 22); R(x0 + 56, top - 22, 6, 4, 4); HL(x0 + 56, top - 22, 6, 6);
      if (!valo) {
        const gx = x0 + 58, gy = top + 104;                       // nacelle de lavage des vitres
        VL(gx, top + 13, gy - top - 13, 4); VL(gx + 9, top + 13, gy - top - 13, 4);
        R(gx - 1, gy, 12, 5, 5); HL(gx - 1, gy, 12, 7); HL(gx - 1, gy + 4, 12, 3); P(gx + 3, gy - 2, GR2); R(gx + 2, gy - 1, 3, 2, 6); P(gx + 7, gy - 1, AMB);
      }
      const ly = 262;                                             // hall
      R(x0, ly, w, BASE - ly, 2); R(x0, ly, w, 4, 5); HL(x0, ly, w, 7); HL(x0, ly + 4, w, 3);
      R(x0 + 4, ly + 6, w - 8, BASE - ly - 7, 7); D(x0 + 4, ly + 6, w - 8, BASE - ly - 7, 8, .3); D(x0 + 4, ly + 6, w - 8, 8, GR2, .12, 1, 1); D(x0 + 4, ly + 18, w - 8, BASE - ly - 19, 6, .5, 1, 0);
      for (let xx = x0 + 4; xx < x1 - 4; xx += 11) R(xx, ly + 5, 2, BASE - ly - 5, 3);
      HL(x0 + 4, ly + 15, w - 8, 6);
      const dx = x0 + (w >> 1) - 6;                               // porte tambour
      R(dx, ly + 10, 13, BASE - ly - 10, 3); R(dx + 1, ly + 11, 11, BASE - ly - 12, GR1); VL(dx + 6, ly + 11, 16, 3); HL(dx, ly + 10, 13, 6);
      R(x0 + 30, ly + 3, 32, 3, 1);
      R(x0 + 18, ly + 20, 10, 4, 3); R(x0 + 21, ly + 16, 2, 2, 2); HL(x0 + 20, ly + 18, 4, 2);   // accueil
      if (!valo) for (const px of [x0 + 8, x0 + 70, x0 + 80]) { VL(px, ly + 18, 6, SAT); P(px - 1, ly + 17, SAT); P(px + 1, ly + 16, SAT); P(px - 2, ly + 19, SAT); P(px + 2, ly + 19, SAT); R(px - 1, ly + 24, 3, 3, 3); }
      glow(x0 + 4, ly + 6, w - 8, 20, 12, .7);
    };
    const bacs = () => { for (const px of [428, 500]) { R(px, BASE - 3, 8, 5, 4); HL(px, BASE - 3, 8, 6); for (let k = 0; k < 8; k++) { P(px + k, BASE - 4 - (k % 2), SAT); P(px + k, BASE - 6 + (k % 3 === 0 ? 1 : 0), k % 3 ? SAT : 8); } } };
    // Immeuble au grand panneau : la tête de Phospho et « BOX SCREEN » sur le toit, pharmacie et épicerie
    const PHOSPHO = ['..77777777..', '.7222222227.', '722222222227', '722992299227', '722992299227', '722222222227', '722292292227', '722229922227', '.7222222227.', '..77777777..', '....7..7....', '...77..77...'];
    // Grand panneau sur un toit : un petit dessin et deux lignes de texte, éclairés par des rampes
    const panneau = (x0, top, spr, l1, l2) => {
      const bx = x0 + 6, by = top - 34, bw = 70, bh = 28;
      for (const lx of [bx + 8, bx + bw - 9, bx + (bw >> 1)]) VL(lx, by + bh, 34 - bh, 5);
      LN(bx + 8, top - 1, bx + (bw >> 1), by + bh, 4); LN(bx + bw - 9, top - 1, bx + (bw >> 1), by + bh, 4);
      R(bx, by, bw, bh, 1); R(bx + 1, by + 1, bw - 2, bh - 2, 5); R(bx + 2, by + 2, bw - 4, bh - 4, 2);
      HL(bx, by, bw, 7);
      SPR(bx + 6, by + 14 - (spr.length >> 1), spr);
      T5(bx + 24, by + 6, l1, dark ? SIG : 8); T5(bx + 24, by + 15, l2, dark ? INK : GR2);
      HL(bx + 26 + l1.length * 6, by + 12, 35 - l1.length * 6, dark ? SIG : 8);
      for (let lx = bx + 8; lx < bx + bw - 4; lx += 14) {         // rampes d'éclairage
        VL(lx, by - 4, 4, 5); HL(lx - 1, by - 5, 3, 6); P(lx, by - 4, dark ? INK : GR1);
        if (dark) for (let k = 0; k < 8; k++) for (let j = -(k >> 1); j <= k >> 1; j++) if (bay(lx + j, by + k) < .5) lift(lx + j, by + 1 + k, 1, 6);
      }
      glow(bx, by, bw, bh, 10, .6);
    };
    const f5 = (x0 = 518, w = 82, top = 150) => {
      const r = RNG(505), x1 = x0 + w;
      R(x0, top, w, BASE - top, 3);
      for (let yy = top + 5; yy < 266; yy += 5) for (let xx = x0 + 2; xx < x1 - 3; xx++) if (bay(xx + yy, yy) < .12) P(xx, yy, 2);
      VL(x0, top, BASE - top, 6); VL(x0 + 1, top, BASE - top, 4); R(x1 - 3, top, 3, BASE - top, 2);
      R(x0 - 1, top, w + 2, 3, 5); HL(x0 - 1, top, w + 2, 7);
      const xs = [0, 1, 2, 3].map(i => x0 + 8 + i * 19);
      for (let y = top + 10, fi = 0; y < 262; y += 19, fi++) {
        HL(x0 + 2, y - 5, w - 5, 4);
        xs.forEach((xx, i) => {
          win(xx, y, 9, 11, r, null, 6, 7, .45);
          if (r() < .4) { R(xx - 1, y + 13, 11, 2, 5); for (let k = 0; k < 11; k++) P(xx - 1 + k, y + 12 - (k % 2), k % 3 === 0 ? r.pick([SAT, SAT, 8, SAT, RED, AMB]) : SAT); }   // jardinière
          if (i === 3 && fi % 2 === 0) dish(xx + 13, y + 3);
        });
      }
      VL(x1 - 5, top + 3, BASE - top - 28, 6);
      panneau(x0, top, PHOSPHO, 'BOX', 'SCREEN');
      antenna(x0 + 3, top, 10, false);
      R(x1 - 14, top - 7, 9, 7, 3); HL(x1 - 14, top - 7, 9, 6); VL(x1 - 14, top - 7, 7, 5);
      shop(x0, 44, 'PHARMACIE', r, { litc: 8, signc: SIG, aw: null, door: 'r', items: 'k' });
      shop(x0 + 44, w - 44, 'EPICERIE', r, { litc: AMB, signc: AMB, aw: [6, 5], door: 'l', items: 'f' });
      const cx = x0 - 1, cy = 236;                                // croix de pharmacie
      HL(x0, cy + 5, 3, 6);
      R(cx - 9, cy, 11, 11, 1);
      R(cx - 6, cy + 1, 5, 9, dark ? SIG : 8); R(cx - 8, cy + 3, 9, 5, dark ? SIG : 8); R(cx - 5, cy + 4, 3, 3, dark ? INK : GR2);
      glow(cx - 9, cy, 11, 11, 10, 1.2);
    };
    const cageots = () => { const r = RNG(515); for (let bx = 574; bx < 596; bx += 7) { R(bx, BASE - 2, 6, 5, 4); HL(bx, BASE - 2, 6, 6); for (let k = 0; k < 6; k++) P(bx + k, BASE - 3, r.pick([AMB, RED, 8, SAT, AMB])); for (let k = 1; k < 5; k++) P(bx + k, BASE - 4, r.pick([AMB, RED, 8, SAT])); } };
    // Immeuble étroit couvert de lierre, avec le bar
    const f6 = (x0 = 604, w = 36, top = 112) => {
      const r = RNG(606);
      R(x0, top, w, BASE - top, 2); brick(x0 + 1, top + 4, w - 2, BASE - top - 28, 3, r, .45);
      VL(x0, top, BASE - top, 5); VL(x0 + 1, top, BASE - top, 4);
      R(x0, top, w, 3, 4); HL(x0, top, w, 7);
      for (let y = top + 9; y < 260; y += 17) for (const xx of [x0 + 12, x0 + 25]) win(xx, y, 8, 10, r, null, 5, 6, .4);
      if (!valo) for (let yy = top + 3; yy < 250; yy++) for (let xx = x0 + 22; xx < x0 + w; xx++) {   // lierre
        const d = (xx - x0 - 22) / 12 + (Math.sin(yy * .21) + 1) * .25, c = G(xx, yy);
        if (bay(xx, yy) < .42 * d && (c === 2 || c === 3)) P(xx, yy, bay(xx + 1, yy + 2) < .7 ? SAT : 5);
      }
      const sx = x0 + 2, sy = 150, cs = dark ? SIG : 7;           // enseigne verticale
      R(sx, sy, 9, 29, 1); VL(sx, sy, 29, cs); VL(sx + 8, sy, 29, cs); HL(sx, sy, 9, cs); HL(sx, sy + 28, 9, cs);
      VT5(sx + 2, sy + 3, 'BAR', dark ? AMB : GR0); glow(sx, sy, 9, 29, 10, 1);
      antenna(x0 + 10, top, 18); antenna(x0 + 22, top, 11, false); dish(x0 + 30, top - 4);
      R(x0 + 14, top - 6, 6, 6, 3); HL(x0 + 14, top - 6, 6, 6);
      const y0 = 264;                                             // devanture
      R(x0, y0, w, BASE - y0, 1); HL(x0, y0, w, 5);
      R(x0 + 3, y0 + 3, 22, 7, 1); T5(x0 + 5, y0 + 3, 'BAR', RED); glow(x0 + 5, y0 + 3, 17, 7, 8, .9);
      R(x0 + 4, y0 + 13, 14, 11, AMB); D(x0 + 4, y0 + 13, 14, 11, GR0, .6); VL(x0 + 11, y0 + 13, 11, 5);
      R(x0 + 7, y0 + 17, 2, 2, 2); HL(x0 + 6, y0 + 19, 4, 2); R(x0 + 13, y0 + 16, 2, 2, 2); HL(x0 + 12, y0 + 18, 4, 2);
      R(x0 + 22, y0 + 11, 9, BASE - y0 - 11, 5); R(x0 + 23, y0 + 12, 7, BASE - y0 - 12, 2); R(x0 + 24, y0 + 13, 5, 6, AMB); P(x0 + 24, y0 + 21, INK);
      glow(x0 + 4, y0 + 13, 14, 11, 9, .7);
    };
    const tabacSign = (sx = 93, sy = 249) => {                    // la carotte du tabac
      HL(sx - 2, sy + 5, 3, 6);
      [1, 1, 3, 3, 5, 5, 5, 3, 3, 1, 1].forEach((wd, i) => HL(sx + 2 - (wd >> 1), sy + i, wd, RED));
      P(sx + 2, sy + 4, INK); P(sx + 2, sy + 5, INK); P(sx + 2, sy + 6, INK);
      glow(sx, sy, 5, 11, 7, .9);
    };

