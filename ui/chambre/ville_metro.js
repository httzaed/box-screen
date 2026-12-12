    // ── Métro aérien, fenêtres, boutiques ──
    const viaduct = DECK => {
      for (let k = 0; k < 13; k++) {                               // 13 piles : l'écart tombe juste sur la largeur du plan
        const cx = Math.round(42 + k * W / 13);
        R(cx - 3, DECK + 9, 6, BASE - DECK - 9, 4); VL(cx - 3, DECK + 9, BASE - DECK - 9, 6); VL(cx + 2, DECK + 9, BASE - DECK - 9, 2);
        HL(cx - 5, DECK + 9, 10, 5); HL(cx - 4, DECK + 10, 8, 4);
        for (let yy = DECK + 14; yy < BASE - 2; yy += 5) { P(cx - 1, yy, 3); P(cx, yy, 3); }
        R(cx - 4, BASE - 4, 8, 4, 3); HL(cx - 4, BASE - 4, 8, 5);
        for (let i = 0; i < 9; i++) { VL(cx - 4 - i, DECK + 9, 9 - i, 4); VL(cx + 3 + i, DECK + 9, 9 - i, 3); }   // consoles sous le tablier
      }
      R(0, DECK + 1, W, 8, 3);
      HL(0, DECK, W, 6); HL(0, DECK + 1, W, 5); HL(0, DECK + 8, W, 5); HL(0, DECK + 9, W, 2);
      for (let x = 0; x < W; x += 8) { VL(x, DECK + 2, 6, 5); LN(x + 1, DECK + 2, x + 7, DECK + 7, 4); LN(x + 7, DECK + 2, x + 1, DECK + 7, 4); P(x, DECK + 8, 7); }
      for (let x = 4; x < W; x += 8) VL(x, DECK - 3, 3, 4);
      HL(0, DECK - 3, W, 5);
    };
    // o.eteint : la même rame, lumières éteintes (fenêtres sombres, ni halo ni phare) : l'écran de la ville la montre en pause.
    const train = (DECK, x0, cars, rv, o = {}) => {
      const y = DECK - 15, off = !!o.eteint, vitre = off ? (dark ? 1 : 3) : dark ? GR1 : 6;
      const halo = (...a) => { if (!off) glow(...a); };
      for (let c = 0; c < cars; c++) {
        const cx = x0 + c * 66;
        R(cx, y + 2, 64, 12, 6); HL(cx + 1, y + 1, 62, 7); HL(cx + 2, y, 60, GR0);
        R(cx, y + 10, 64, 4, 5); HL(cx, y + 9, 64, dark ? SIG : 8);
        R(cx + 8, y - 1, 10, 1, 4); R(cx + 40, y - 1, 12, 1, 4);
        for (let wxx = cx + 3; wxx < cx + 60; wxx += 10) {
          const n = (wxx - cx - 3) / 10;
          if (n === 1 || n === 4) { R(wxx, y + 3, 8, 10, 4); VL(wxx + 4, y + 3, 10, 2); R(wxx + 1, y + 4, 2, 4, vitre); R(wxx + 5, y + 4, 2, 4, vitre); P(wxx + 1, y + 4, off ? vitre : dark ? INK : 7); }
          else {
            R(wxx, y + 3, 8, 5, vitre); HL(wxx, y + 3, 8, off ? 2 : dark ? GR2 : 7);
            if (rv() < .7) { const hx = wxx + rv.int(1, 5); R(hx, y + 5, 2, 2, 3); HL(hx - 1, y + 7, 4, 3); }
            if (rv() < .3) { const hx = wxx + rv.int(1, 5); R(hx, y + 4, 2, 3, 2); }
            halo(wxx, y + 3, 8, 5, 5, .35);
          }
        }
        for (const bx of [cx + 6, cx + 46]) { R(bx, y + 14, 12, 2, 1); P(bx + 2, y + 15, 5); P(bx + 9, y + 15, 5); }
        VL(cx + 64, y + 3, 10, 2); VL(cx + 65, y + 3, 10, 2);
      }
      const nx = x0 + cars * 66 - 2;                              // nez de la rame et phare
      for (let i = 0; i < 7; i++) VL(nx + i, y + 2 + (i >> 1), 12 - (i >> 1), 6);
      R(nx, y + 3, 4, 5, vitre); HL(nx, y + 3, 4, off ? 2 : dark ? GR2 : 7); P(nx + 5, y + 10, off ? 5 : INK); P(nx + 6, y + 10, off ? 5 : INK); P(nx + 5, y + 11, off ? 4 : AMB);
      HL(nx, y + 9, 6, dark ? SIG : 8);
      halo(nx + 6, y + 10, 1, 1, 16, 1.3);
      if (dark && !off) for (let k = 0; k < 34; k++) for (let j = -Math.floor(k / 5); j <= Math.floor(k / 5); j++) if (bay(nx + 8 + k, y + 10 + j) < .55 * (1 - k / 34)) lift(nx + 8 + k, y + 10 + j, 1, 7);
      P(x0 - 1, y + 10, off ? 2 : RED); P(x0 - 1, y + 11, off ? 2 : RED); VL(x0, y + 2, 12, 5);
    };
    const guirlande = (x0, y0, x1, y1, sag, cols) => {
      const n = x1 - x0;
      for (let i = 0; i <= n; i++) {
        const t = i / n, y = y0 + (y1 - y0) * t + sag * 4 * t * (1 - t);
        P(x0 + i, y, 6);
        if (i % 7 === 3) { const c = dark ? cols[Math.floor(i / 7) % cols.length] : 7; P(x0 + i, y + 1, c); P(x0 + i, y + 2, c); P(x0 + i + 1, y + 1, c); P(x0 + i + 1, y + 2, c); glow(x0 + i, y + 1, 2, 2, 5, .6); }
      }
    };
    // Fenêtre : cadre, appui, et quand elle est allumée des rideaux, un store, quelqu'un, une plante, une télé ou une lampe
    const win = (x, y, w, h, r, lit, frame = 5, sill = 6, pl = .4, o = {}) => {
      if (lit == null) lit = r() < pl * PL;
      R(x - 1, y - 1, w + 2, h + 2, frame);
      if (lit) {
        const c = r.pick(o.lits || FEN), k = r(), vif = c === AMB || c === 8;
        R(x, y, w, h, c);
        if (k < .22) {
          for (let yy = y; yy < y + h; yy++) { P(x, yy, vif ? GR0 : 6); P(x + w - 1, yy, vif ? GR0 : 6); if (yy - y < h * .5 && w > 5) { P(x + 1, yy, GR0); P(x + w - 2, yy, GR0); } }
        } else if (k < .42) { for (let yy = y, e = y + Math.trunc(h * r.uni(.3, .8)); yy < e; yy += 2) HL(x, yy, w, vif ? GR0 : 6); }
        else if (k < .6) { const hx = x + r.int(1, Math.max(1, w - 4)); R(hx, y + h - 6, 2, 2, 2); R(hx - 1, y + h - 4, 4, 4, 2); }
        else if (k < .72 && !o.triste) { const px = x + r.int(0, w - 3); R(px, y + h - 2, 3, 2, 3); P(px + 1, y + h - 3, SAT); P(px, y + h - 4, SAT); P(px + 2, y + h - 4, SAT); P(px + 1, y + h - 5, SAT); }
        else if (k < .8) { R(x, y, w, h, 6); D(x, y, w, h, 8, .5); R(x + 1, y + h - 4, w - 2, 3, GR1); HL(x + 1, y + h - 4, w - 2, GR2); }
        else if (k < .88) { P(x + w - 2, y + 2, INK); HL(x + w - 3, y + 3, 3, INK); VL(x + w - 2, y + 4, h - 4, 3); }
        if (vif) glow(x, y, w, h, 6, .42);
      } else {
        R(x, y, w, h, 1);
        if (r() < .6) for (let i = 0; i < Math.min(w, h) - 1; i++) P(x + i, y + Math.min(w, h) - 2 - i, 3);
        if (r() < .25) R(x, y, w, Math.trunc(h * .4), 2);
        if (o.barreaux) for (let i = 1; i < w; i += 2) VL(x + i, y, h, 3);
      }
      VL(x + (w >> 1), y, h, frame);
      if (h > 9) HL(x, y + Math.floor(h / 3), w, frame);
      HL(x - 1, y + h + 1, w + 2, sill);
      return lit;
    };
    const acUnit = (x, y) => { R(x, y, 6, 4, 5); HL(x, y, 6, 7); D(x + 1, y + 1, 4, 2, 3, .5); P(x + 5, y + 3, 3); };
    const antenna = (x, y, h, red = true) => {
      VL(x, y - h, h, 5);
      for (let k = 3; k < h - 2 && k < 12; k += 4) HL(x - 2, y - h + k, 5, 5);
      if (red) feu(x, y - h - 1, 6, 1);
    };
    const dish = (x, y) => { ELL(x, y, 3, 3, GR0); ELL(x + 1, y - 1, 2, 2, GR1); P(x - 1, y + 1, 6); VL(x, y + 3, 2, 5); };
    const smoke = (x, y, n = 26, seed = 1, cap = 6) => {
      const r = RNG(seed);
      for (let k = 0, cx = x; k < n; k++) {
        cx += r.pick([-1, 0, 0, 1, 1]);
        const wd = 1 + Math.floor(k / 5);
        for (let dx = -wd; dx <= wd; dx++) for (let dy = 0; dy < 2; dy++) if (bay(cx + dx + k, Math.trunc(y - k * 1.4) + dy) < .5 * (1 - k / n)) lift(cx + dx, Math.trunc(y - k * 1.4) + dy, 1, cap);
      }
    };
    const brick = (x0, y0, w, h, c, r, dens = .5) => {
      for (let yy = y0; yy < y0 + h; yy += 3) for (let xx = x0 + (Math.floor((yy - y0) / 3) % 2) * 3; xx < x0 + w - 2; xx += 6) if (r() < dens) { P(xx, yy, c); P(xx + 1, yy, c); }
    };
    const awning = (x, y, w, c1, c2, h = 5) => { for (let i = 0; i < w; i++) VL(x + i, y, h - (i % 3 === 1 ? 1 : 0), Math.floor(i / 3) % 2 === 0 ? c1 : c2); HL(x, y, w, 7); };
    // Boutique : enseigne, store, vitrine éclairée et tramée, marchandises (b bouteilles, f fleurs ou fruits, k boîtes), porte
    const shop = (x, w, name, r, o = {}) => {
      const y0 = o.y0 ?? 266, litc = o.litc ?? AMB, signc = o.signc ?? SIG, aw = o.aw === undefined ? [6, SAT] : o.aw, door = o.door || 'r', items = o.items || 'b';
      R(x, y0, w, BASE - y0, 2);
      R(x, y0, w, 7, 1); HL(x, y0, w, 5); HL(x, y0 + 7, w, 4);
      const tw = name.length * 4 - 1, tx = x + ((w - tw) >> 1);
      T3(tx, y0 + 1, name, signc); glow(tx, y0 + 1, tw, 5, 5, .55);
      if (aw) awning(x + 1, y0 + 8, w - 2, aw[0], aw[1]);
      const wy = y0 + 14, wh = BASE - wy - 2, dx = door === 'r' ? x + w - 9 : x + 2, wxx = door === 'r' ? x + 2 : x + 11, ww = w - 13;
      R(wxx - 1, wy - 1, ww + 2, wh + 2, 5);
      if (o.ferme) { R(wxx, wy, ww, wh, 3); for (let yy = wy; yy < wy + wh; yy += 2) HL(wxx, yy, ww, 4); }                 // rideau de fer
      else {
        R(wxx, wy, ww, wh, litc);
        D(wxx, wy, ww, wh, litc === AMB ? GR0 : 7, .6, 1, 0);       // vitrine à moitié tramée : la lumière reste douce
        D(wxx, wy, ww, 2, dark ? INK : GR1, .5);
        for (let xx = wxx + Math.floor(ww / 3); xx < wxx + ww - 1; xx += Math.max(4, Math.floor(ww / 3))) VL(xx, wy, wh, 5);
        for (let xx = wxx + 1; xx < wxx + ww - 1; xx++) {
          const q = r();
          if (items === 'b' && q < .45) VL(xx, wy + wh - r.int(2, 4), 4, 3);
          if (items === 'f' && q < .7) P(xx, wy + wh - r.int(1, 4), r.pick([SAT, SAT, RED, INK, 3]));
          if (items === 'k' && q < .5) R(xx, wy + r.int(2, wh - 3), 1, 2, r.pick([3, 7, 2]));
        }
        glow(wxx, wy, ww, wh, 10, .7);
      }
      R(dx, y0 + 12, 7, BASE - y0 - 12, 5); R(dx + 1, y0 + 13, 5, BASE - y0 - 14, 1); R(dx + 1, y0 + 13, 5, 6, o.ferme ? 2 : litc !== AMB ? litc : GR0); P(dx + 5, y0 + 21, INK);
      HL(x, BASE - 1, w, 4);
    };
    const waterTower = (x, y, dk = 2, mid = 3) => {
      for (const lx of [x + 1, x + 6, x + 11, x + 16]) VL(lx, y - 9, 9, dk);
      LN(x + 1, y - 1, x + 6, y - 8, dk); LN(x + 16, y - 1, x + 11, y - 8, dk); HL(x, y - 5, 18, dk);
      R(x, y - 24, 18, 15, mid);
      for (let xx = x + 2; xx < x + 18; xx += 3) VL(xx, y - 24, 15, dk);
      VL(x, y - 24, 15, 6); VL(x + 1, y - 24, 15, 5);
      HL(x, y - 20, 18, 1); HL(x, y - 13, 18, 1); HL(x - 1, y - 9, 20, dk);
      for (let i = 0; i < 5; i++) HL(x - 1 + 2 * i, y - 25 - i, 20 - 4 * i, dk);
      HL(x - 1, y - 25, 20, mid); P(x + 9, y - 30, dk); P(x + 8, y - 30, dk);
      VL(x + 19, y - 22, 22, dk);
      for (let yy = y - 22; yy < y; yy += 3) P(x + 20, yy, dk);
    };
    // Petit arbre ou buisson de toit
    const bush = (x, y, rr) => { VL(x, y - 3, 3, 3); ELL(x, y - rr - 2, rr, rr, 5); ELL(x - 1, y - rr - 3, rr - 1, rr - 1, SAT, .7); P(x - 1, y - rr * 2 - 1, 8); };

