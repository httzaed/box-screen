    // ── Villes du fond ──
    const farSkyline = (seed, c = 5, e = 6) => {
      const r = RNG(seed);
      for (let x = -6; x < W;) {
        const w = r.int(9, 24);
        let top = r.int(196, 244);
        if (r() < .12) top = r.int(168, 192);
        R(x, top, w, BASE - top, c);
        let top2 = top;
        if (r() < .4) { const h2 = r.int(3, 9); R(x + 2, top - h2, w - 4, h2, c); top2 = top - h2; }
        if (r() < .3) VL(x + (w >> 1), top2 - r.int(5, 14), 14, c);
        VL(x, top, BASE - top, e);
        for (let yy = top + 2; yy < 286; yy += 3) for (let xx = x + 2; xx < x + w - 1; xx += 2) {
          const q = r() / PL;
          if (q < .10) P(xx, yy, 4); else if (q < .15) P(xx, yy, 7); else if (q < .165) P(xx, yy, 8); else if (q < .17) P(xx, yy, AMB);
        }
        x += w + r.int(-2, 3);
      }
      for (let y = 262; y < 290; y++) for (let x = 0; x < W; x++) if (G(x, y) === c && bay(x, y) < (y - 250) / 45) P(x, y, e);   // brume au pied
    };
    // Immeuble du plan moyen : façade, fenêtres (4 styles), et quelque chose sur le toit
    const midb = (x, w, top, r, words, o = {}) => {
      const wall = o.wall ?? 3, hi = wall + 2, lits = o.lits || [8, 7, 7, 7, 7, AMB, GR0, GR0];
      R(x, top, w, BASE - top, wall);
      VL(x, top, BASE - top, hi); VL(x + 1, top, BASE - top, wall + 1);
      R(x + w - 3, top, 3, BASE - top, wall - 1);
      HL(x, top, w, hi);
      const style = o.style || r.pick(['grid', 'grid', 'grid', 'band', 'vert', 'grid2']);
      if (style === 'grid') {
        for (let yy = top + 4; yy < BASE - 6; yy += 5) {
          const lf = r.pick([.04, .15, .2, .3, .55]) * PL;
          for (let xx = x + 4; xx < x + w - 6; xx += 4) { const c = r() < lf ? r.pick(lits) : wall - 1; R(xx, yy, 2, 3, c); if (c === 8 || c === AMB) glow(xx, yy, 2, 3, 5, .25); }
        }
      } else if (style === 'grid2') {
        for (let yy = top + 4; yy < BASE - 6; yy += 6) {
          const lf = r.pick([.1, .2, .35, .6]) * PL;
          for (let xx = x + 4; xx < x + w - 7; xx += 6) {
            const c = r() < lf ? r.pick(lits) : wall - 1;
            R(xx, yy, 4, 3, c);
            if (c !== wall - 1 && r() < .4) P(xx + r.int(0, 3), yy + 2, 3);
            if (c === 8 || c === AMB) glow(xx, yy, 4, 3, 5, .25);
          }
        }
      } else if (style === 'band') {
        for (let yy = top + 4; yy < BASE - 5; yy += 4) {
          HL(x + 3, yy, w - 7, wall - 1);
          for (let xx = x + 3; xx < x + w - 6;) { const seg = r.int(2, 9); if (r() < .35 * PL) HL(xx, yy, Math.min(seg, x + w - 5 - xx), r.pick([7, 7, 8, GR0])); xx += seg + r.int(1, 4); }
        }
      } else if (style === 'vert') {
        for (let xx = x + 4; xx < x + w - 5; xx += 3) {
          VL(xx, top + 4, BASE - top - 8, wall - 1);
          for (let yy = top + 4; yy < BASE - 8;) { const seg = r.int(2, 7); if (r() < .3 * PL) VL(xx, yy, seg, r.pick([7, 7, 8])); yy += seg + r.int(1, 5); }
        }
      } else if (style === 'dalle') {                             // monolithe : joints de dalles, rares fentes allumées
        for (let yy = top + r.int(8, 14); yy < BASE; yy += r.int(9, 16)) HL(x + 2, yy, w - 5, wall - 1);
        for (let yy = top + 5; yy < BASE - 6; yy += 7) for (let xx = x + 5; xx < x + w - 7; xx += 5) { const q = r(); if (q < .16 * PL) HL(xx, yy, 3, q < .03 ? 8 : q < .08 ? 7 : wall + 2); }
      }
      const k = o.topk ?? r.int(0, 6), cx = x + (w >> 1);
      if (k === 0) { R(x + 4, top - 4, 8, 4, wall); HL(x + 4, top - 4, 8, hi); R(x + w - 12, top - 3, 6, 3, wall); HL(x + w - 12, top - 3, 6, hi); }
      else if (k === 1) {
        R(x + 5, top - 8, w - 10, 8, wall); HL(x + 5, top - 8, w - 10, hi); VL(x + 5, top - 8, 8, wall + 1);
        R(x + 10, top - 14, w - 20, 6, wall); HL(x + 10, top - 14, w - 20, hi);
        for (let xx = x + 7; xx < x + w - 7; xx += 4) P(xx, top - 5, r.pick([2, 7, dark ? 8 : 7]));
        VL(cx, top - 28, 14, hi); feu(cx, top - 29);
      } else if (k === 2) {
        for (let i = 0; i < 12; i++) HL(cx - 6 + (i >> 1), top - 1 - i, 12 - (i >> 1) * 2, wall);
        VL(cx, top - 26, 14, hi); feu(cx, top - 27);
      } else if (k === 3) { for (let i = 0; i < w; i++) { const hh = Math.floor(i * 10 / w); VL(x + i, top - hh, hh, wall); P(x + i, top - hh, hi); } }
      else if (k === 4) {                                         // château d'eau
        const tx = x + r.int(4, Math.max(5, w - 16));
        VL(tx + 1, top - 5, 5, 4); VL(tx + 8, top - 5, 5, 4); R(tx, top - 14, 10, 9, 2); VL(tx, top - 14, 9, 4); HL(tx, top - 11, 10, 4);
        for (let i = 0; i < 5; i++) HL(tx + i, top - 15 - i, 10 - 2 * i, 2);
        P(tx + 5, top - 20, 4);
      } else if (k === 5) {                                       // enseigne lumineuse sur le toit
        const s = r.pick(words), bw = s.length * 4 + 3;
        if (bw < w - 2) {
          const bx = x + ((w - bw) >> 1);
          VL(bx + 2, top - 3, 3, 4); VL(bx + bw - 3, top - 3, 3, 4);
          R(bx, top - 12, bw, 9, 1); HL(bx, top - 12, bw, hi); HL(bx, top - 4, bw, hi);
          T3(bx + 2, top - 10, s, dark ? r.pick([SIG, SIG, AMB]) : 7); glow(bx, top - 12, bw, 9, 7, .7);
        }
      } else if (k === 6) {
        VL(x + 6, top - 12, 12, hi); HL(x + 4, top - 9, 5, hi); feu(x + 6, top - 13, 5, .8);
        ELL(x + w - 9, top - 4, 3, 3, 4); P(x + w - 9, top - 4, 6);
      } else if (k === 7) {                                       // jardin sur le toit
        for (let i = 3; i < w - 4; i += r.int(4, 7)) { const rr = r.int(2, 3); VL(x + i, top - 2, 2, 2); ELL(x + i, top - rr - 2, rr, rr, 5); ELL(x + i - 1, top - rr - 3, rr - 1, rr - 1, SAT, .6); }
      } else if (k === 8) {                                       // écran géant accroché à la façade
        const bw = Math.min(w - 8, r.int(14, 22)), bh = r.int(14, 22), bx = x + 4 + r.int(0, Math.max(0, w - 8 - bw)), by = top + r.int(8, 30);
        R(bx - 1, by - 1, bw + 2, bh + 2, 1);
        for (let j = 0; j < bh; j++) HL(bx, by + j, bw, j & 1 ? 4 : 6);
        if (o.oeil) { ELL(bx + bw / 2, by + bh / 2, bw * .34, bh * .22, dark ? 8 : 7); ELL(bx + bw / 2, by + bh / 2, 2, 2, 1); } else R(bx + 2, by + (bh >> 1) - 1, bw - 4, 3, dark ? 8 : 7);
        glow(bx, by, bw, bh, 8, .5);
      } else if (k === 9) {                                       // grue
        const gx = x + r.int(6, Math.max(7, w - 10)), gh = r.int(14, 24), jl = r.int(18, 30), dir = r() < .5 ? 1 : -1;
        R(gx, top - gh - 4, 2, gh + 4, hi); LN(gx - dir * 6, top - gh, gx + dir * jl, top - gh, hi); LN(gx, top - gh - 4, gx + dir * jl, top - gh, wall + 1);
        VL(gx + dir * (jl - 4), top - gh + 1, r.int(5, 12), wall + 1); feu(gx, top - gh - 5, 5, .8);
      }
    };
    const midSkyline = (seed, words, o) => {
      const r = RNG(seed);
      for (let x = -12; x < W - 8;) {
        const w = Math.min(r.int(28, 56), W - 6 - x), top = r.int(150, 228);
        if (w >= 14) midb(x, w, top, r, words, typeof o === 'function' ? o(r) : o);
        x += w + r.int(-5, 6);
      }
    };
    // Tour radio en treillis, plates-formes, mât et feux rouges
    const radioTower = (cx = 262) => {
      const top = 96, hw = y => 2 + (y - top) * .105;
      for (let y = top, sec = 8; y < BASE;) {
        const y2 = Math.min(BASE, y + sec), a = hw(y), b = hw(y2);
        LN(cx - a, y, cx + b, y2, 5); LN(cx + a, y, cx - b, y2, 6);
        HL(Math.trunc(cx - a), y, Math.trunc(2 * a) + 1, 6);
        LN(cx - a, y, cx - b, y2, 7); LN(cx + a, y, cx + b, y2, 6);
        y = y2; sec = Math.trunc(sec * 1.18) + 1;
      }
      R(cx - 7, 124, 15, 5, 3); HL(cx - 7, 124, 15, 6); HL(cx - 6, 126, 13, 2);
      for (let xx = cx - 6; xx < cx + 7; xx += 2) P(xx, 126, (xx >> 1) % 3 ? (dark ? AMB : GR0) : 8);
      glow(cx - 6, 126, 13, 1, 6, .5);
      R(cx - 11, 168, 23, 6, 3); HL(cx - 11, 168, 23, 6); HL(cx - 10, 171, 21, dark ? SIG : 7); glow(cx - 10, 171, 21, 1, 7, .6);
      ELL(cx - 12, 164, 2, 2, GR0); ELL(cx + 12, 163, 2, 2, GR0); P(cx - 12, 164, GR2);
      VL(cx, 62, 34, 7);
      for (let yy = 62; yy < 96; yy += 6) R(cx, yy, 1, 3, GR1);
      HL(cx - 2, 84, 5, 5); HL(cx - 1, 74, 3, 5);
      for (const yy of [61, 84, 96]) { P(cx, yy, RED); glow(cx, yy, 1, 1, 6, 1); }
      P(cx - Math.trunc(hw(124)) - 1, 124, RED); P(cx + Math.trunc(hw(124)) + 1, 124, RED);
      P(cx - 12, 168, RED); P(cx + 12, 168, RED);
      P(cx, 60, INK); glow(cx, 60, 1, 1, 9, 1.2);
    };

