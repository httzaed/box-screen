    // ── Rue : mobilier, passants, véhicules, reflets ──
    const rp = RNG(valo ? 177 : 77);
    // Réverbère. Le soir et la nuit : cône de lumière tramé et tache au sol. o.sodium : lampe ambre, o.cam : caméra sur le mât
    const lamp = (x, side = 1, h = 36, o = {}) => {
      const top = SW - h, lx = x + side * 5;
      VL(x, top, h, 6); VL(x + 1, top + 2, h - 2, 3); R(x - 1, SW - 4, 4, 4, 5); HL(x - 1, SW - 4, 4, 7); HL(x - 1, SW - 12, 4, 5);
      for (let i = 0; i < 5; i++) P(x + side * i, top - (i > 0 && i < 4 ? 1 : 0), 6);
      HL(lx - 2, top, 5, 5); HL(lx - 1, top - 1, 3, 6);
      R(lx - 1, top + 1, 3, 3, dark ? (o.sodium ? AMB : INK) : GR1); HL(lx - 1, top + 3, 3, dark ? AMB : GR0); P(lx, top + 4, dark ? AMB : GR0);
      if (o.cam) { R(x - side * 4, top + 8, 4, 3, 1); P(x - side * 5, top + 9, RED); HL(x - side * 2, top + 9, 2, 5); }
      if (!dark) return;
      glow(lx - 1, top + 1, 3, 3, 18, 1.5);
      for (let k = 2; k < h - 2; k++) { const wd = k * .42; for (let dx = -Math.trunc(wd) - 1; dx < Math.trunc(wd) + 2; dx++) if (Math.abs(dx) <= wd && bay(lx + dx, top + 4 + k) < .72 * (1 - k / (h + 8))) lift(lx + dx, top + 4 + k, 1, 7); }
      for (let dx = -9; dx < 10; dx++) if (bay(lx + dx, SW) < .8 - Math.abs(dx) * .07) { lift(lx + dx, SW, 1, 7); lift(lx + dx, SW - 1, 1, 7); }
    };
    const tree = (x, h = 30, rad = 12, seed = 0, mort = false) => {
      const r = RNG(seed + 1), cy = SW - h + 2;
      VL(x, SW - (h >> 1) - 4, (h >> 1) + 4, 3); VL(x + 1, SW - (h >> 1) - 6, (h >> 1) + 6, 2); VL(x - 1, SW - 3, 3, 3);
      LN(x, SW - (h >> 1), x - 5, SW - (h >> 1) - 7, 3); LN(x + 1, SW - (h >> 1) - 2, x + 6, SW - (h >> 1) - 9, 2);
      HL(x - 3, SW, 8, 5); P(x - 3, SW, 6); P(x + 4, SW, 6);
      if (mort) { LN(x, SW - (h >> 1) - 4, x - 3, SW - h + 2, 3); LN(x + 1, SW - (h >> 1) - 6, x + 4, SW - h, 2); LN(x - 5, SW - (h >> 1) - 7, x - 8, SW - h + 6, 3); LN(x + 6, SW - (h >> 1) - 9, x + 9, SW - h + 3, 2); return; }
      const blobs = [];
      for (let k = 0; k < 6; k++) blobs.push([x + r.uni(-rad * .6, rad * .6), cy + r.uni(-rad * .35, rad * .3), rad * r.uni(.45, .75)]);
      blobs.push([x, cy, rad * .7]);
      for (let yy = Math.trunc(cy - rad - 4); yy < Math.trunc(cy + rad + 4); yy++) for (let xx = Math.trunc(x - rad * 1.6); xx < Math.trunc(x + rad * 1.6); xx++) {
        let edge = -1;
        for (const [bx, by, br] of blobs) { const d = Math.hypot(xx - bx, (yy - by) * 1.15); if (d <= br) edge = edge < 0 ? br - d : Math.min(edge, br - d); }
        if (edge < 0 || (edge < 1 && bay(xx, yy) < .35)) continue;
        const s = ((xx - x) * .55 + (yy - cy) * .85) / rad, b = bay(xx, yy);
        P(xx, yy, s < -.5 ? (b < .3 ? 8 : SAT) : s < -.1 ? (b < .75 ? SAT : b > .95 ? 8 : 5) : s < .35 ? (b < .55 ? 5 : SAT) : (b < .6 ? 3 : 5));
      }
    };
    const morris = x => {                                         // colonne d'affiches
      R(x, 270, 9, 24, 5); VL(x, 270, 24, 7); R(x + 7, 270, 2, 24, 3);
      R(x + 2, 273, 5, 14, GR1); HL(x + 2, 273, 5, GR2); R(x + 3, 275, 3, 3, RED); HL(x + 3, 280, 3, 2); HL(x + 3, 282, 3, 2); HL(x + 3, 284, 2, 2);
      HL(x - 1, 269, 11, 7); HL(x, 268, 9, SAT); HL(x + 1, 267, 7, SAT); HL(x + 2, 266, 5, SAT); HL(x + 3, 265, 3, 6); P(x + 4, 264, 7); P(x + 4, 263, 7);
      P(x + 1, 267, 8); P(x + 2, 266, 8);
      R(x - 1, 293, 11, 3, 4); HL(x - 1, 293, 11, 6);
      glow(x + 2, 273, 5, 14, 6, .6);
    };
    const metro = x => {                                          // bouche de métro : totem, escalier, plan
      VL(x, 262, 34, 6); VL(x + 1, 264, 32, 3);
      R(x - 11, 251, 25, 10, 1); HL(x - 11, 251, 25, SAT); HL(x - 11, 260, 25, SAT); VL(x - 11, 251, 10, SAT); VL(x + 13, 251, 10, SAT);
      T3(x - 8, 254, 'METRO', dark ? AMB : GR0); glow(x - 11, 251, 25, 10, 9, 1);
      ELL(x + 1, 247, 2, 2, dark ? INK : GR1); P(x + 1, 247, AMB); glow(x, 246, 3, 3, 10, 1);
      R(x + 5, 287, 30, 9, 0);
      for (let k = 0; k < 4; k++) HL(x + 8 + k * 5, 289 + k * 2, 24 - k * 5, 3);
      HL(x + 4, 283, 32, SAT); HL(x + 4, 284, 32, 5);
      for (let xx = x + 4; xx < x + 37; xx += 3) VL(xx, 284, 12, Math.floor(xx / 3) % 2 ? SAT : 5);
      VL(x + 36, 283, 13, 7); VL(x + 4, 283, 13, 7);
      R(x + 38, 272, 7, 14, 5); R(x + 39, 273, 5, 12, GR1); HL(x + 39, 273, 5, GR2); LN(x + 40, 276, x + 42, 282, SAT); LN(x + 42, 276, x + 40, 280, RED); VL(x + 41, 286, 10, 5);
      glow(x + 39, 273, 5, 12, 5, .5);
      R(x + 16, 285, 2, 2, GR1); R(x + 15, 287, 4, 3, 6);         // quelqu'un qui monte
    };
    const shelter = x => {                                        // abribus
      for (let yy = 271; yy < 292; yy++) for (let xx = x + 2; xx < x + 24; xx++) if (bay(xx, yy) < .3) lift(xx, yy, 1, 6);
      R(x - 1, 268, 36, 2, 6); HL(x - 1, 268, 36, 7); HL(x - 1, 270, 36, 3);
      VL(x + 1, 270, 26, 6); VL(x + 33, 270, 26, 6); VL(x + 24, 270, 26, 5);
      R(x + 25, 272, 8, 18, dark ? GR2 : 6); R(x + 26, 273, 6, 16, GR1); ELL(x + 29, 278, 2, 2, dark ? SIG : 8); HL(x + 27, 283, 4, 2); HL(x + 27, 285, 4, 2); HL(x + 27, 287, 3, 2);
      glow(x + 25, 272, 8, 18, 8, .8);
      HL(x + 5, 289, 15, 7); VL(x + 6, 290, 6, 5); VL(x + 18, 290, 6, 5);
      VL(x - 3, 262, 34, 5); R(x - 6, 258, 7, 6, 1); T3(x - 5, 259, 'B', AMB);
    };
    const kiosk = x => {                                          // kiosque à journaux
      R(x, 274, 20, 22, 5); VL(x, 274, 22, 7); R(x + 18, 274, 2, 22, 3);
      for (let i = 0; i < 5; i++) HL(x - 1 + i * 2, 273 - i, 22 - i * 4, i % 2 ? SAT : 6);
      P(x + 10, 268, 7); P(x + 10, 267, 7);
      R(x + 3, 279, 14, 8, AMB); D(x + 3, 279, 14, 8, GR0, .5, 1, 0); D(x + 3, 279, 14, 8, INK, .12);
      for (let xx = x + 4; xx < x + 16; xx += 2) R(xx, 280 + (xx % 3), 1, 2, rp.pick([2, RED, SAT, 3, 6]));
      R(x + 9, 283, 2, 2, 2); HL(x + 8, 285, 4, 2);
      for (let i = 0; i < 22; i++) VL(x - 1 + i, 276, 2, (i >> 1) % 2 ? SAT : 6);
      R(x + 2, 288, 16, 7, 4); D(x + 2, 288, 16, 7, 6, .4);
      glow(x + 3, 279, 14, 8, 8, .8);
    };
    const bin = x => { R(x, 289, 4, 7, 5); HL(x - 1, 289, 6, 7); VL(x, 290, 6, 6); };
    const traffic = (x, state = 'R', h = 30) => {                 // feu tricolore
      VL(x, SW - h, h, 5); VL(x + 1, SW - h + 6, h - 6, 3);
      R(x - 1, SW - h - 9, 4, 10, 1); VL(x - 2, SW - h - 9, 10, 4);
      ({ R: [RED, 3, 3], A: [3, AMB, 3], G: [3, 3, SIG] })[state].forEach((c, i) => { R(x, SW - h - 8 + i * 3, 2, 2, c); if (c !== 3) glow(x, SW - h - 8 + i * 3, 2, 2, 7, 1); });
      R(x + 2, SW - 16, 3, 5, 1); P(x + 3, SW - 15, state === 'R' ? SIG : RED); P(x + 3, SW - 13, 3);
    };
    const bike = (x, yb, c = 7) => {
      for (const cx of [x + 3, x + 11]) { for (let a = 0; a < 12; a++) P(Math.round(cx + 3 * Math.cos(a * Math.PI / 6)), Math.round(yb - 3 + 3 * Math.sin(a * Math.PI / 6)), 6); P(cx, yb - 3, 4); }
      LN(x + 3, yb - 3, x + 7, yb - 7, c); LN(x + 7, yb - 7, x + 11, yb - 3, c); LN(x + 7, yb - 7, x + 6, yb - 3, c); HL(x + 3, yb - 3, 4, c);
      HL(x + 5, yb - 8, 3, 3); VL(x + 11, yb - 9, 6, c); HL(x + 10, yb - 9, 3, GR1);
    };
    // Passant de 4 x 10 pixels : qui marche ou à l'arrêt, manteau, chapeau, écharpe, sac, parapluie. o.gris : manteaux ternes, o.casque : patrouille
    const PW = ['.hh.', '.hh.', 'cccc', 'cccc', 'cccc', '.cc.', '.ll.', '.ll.', 'l..l', 'l..l'], PS = ['.hh.', '.hh.', 'cccc', 'cccc', 'cccc', 'cccc', '.ll.', '.ll.', '.ll.', '.ll.'];
    const person = (x, yb = SW, o = {}) => {
      const r = rp, vif = r() < .35;
      const coat = o.coat ?? (o.gris ? r.pick([4, 5, 5, 6, GR0]) : r.pick(vif ? [6, 7, 7, SAT, GR0, 5, GR1, 7, 6, RED, 8, AMB] : [6, 7, 7, SAT, GR0, 5]));
      const head = o.casque ? GR2 : r.pick(o.gris ? [GR0, GR1, 7] : [GR2, GR1, GR2, 7, GR0]), leg = o.casque ? 1 : r.pick([3, 4, 2, 5]);
      const rows = (o.walk ?? r() < .6) ? PW : PS;
      rows.forEach((row, j) => { for (let i = 0; i < 4; i++) { const c = { h: head, c: coat, l: leg }[row[i]]; if (c != null) P(x + i, yb - 10 + j, c); } });
      if (o.casque) { HL(x, yb - 10, 4, GR2); P(x + 1, yb - 8, RED); return; }
      if (o.hat || r() < .3) HL(x + 1, yb - 10, 2, r.pick([3, 2, 6]));
      if (!o.gris && r() < .3) P(x + 1, yb - 8, r.pick([RED, AMB, INK, 8]));
      if (o.bag || r() < .25) R(r() < .5 ? x + 4 : x - 1, yb - 6, 1, 3, r.pick([3, GR1, AMB]));
      if (o.umb) {
        const c = r.pick([7, SAT, 6, RED]);
        HL(x - 3, yb - 12, 10, c); HL(x - 2, yb - 13, 8, c); HL(x, yb - 14, 4, c); P(x + 1, yb - 15, c); HL(x - 3, yb - 12, 10, c !== 7 ? c : 6);
        VL(x + 4, yb - 12, 6, GR1);
      }
    };
    const dog = (x, yb = SW, c = GR0) => { HL(x, yb - 3, 5, c); HL(x, yb - 2, 5, c); P(x, yb - 1, c); P(x + 4, yb - 1, c); P(x + 5, yb - 4, c); P(x + 5, yb - 3, c); P(x + 6, yb - 3, c); P(x - 1, yb - 4, c); };
    const sidewalk = () => {
      R(0, BASE, W, 7, 3);
      HL(0, BASE, W, 4);
      for (let x = 0; x < W; x += 8) VL(x + ((x >> 3) % 2 ? 3 : 0), BASE + 1, 6, 2);
      HL(0, BASE + 3, W, 2);
      for (let x = 0; x < W; x++) if (bay(x, BASE + 5) < .25) P(x, BASE + 5, 4);
      HL(0, 297, W, 6);
    };
    const road = o => {
      R(0, 298, W, 39, 1); HL(0, 298, W, 2);
      for (let y = 299; y < 337; y++) for (let x = 0; x < W; x++) { const q = rp(); if (q < .06) P(x, y, 2); else if (q < .075) P(x, y, 0); else if (q < .08) P(x, y, 3); }
      for (let x = 0; x < W; x += 20) { HL(x, 316, 10, 6); HL(x, 317, 10, 4); }   // ligne du milieu
      for (let x = 0; x < W; x++) if (bay(x, 300) < .6) P(x, 300, 3);
      if (o.passage != null) for (let y = 302; y < 335; y += 5) { R(o.passage, y, 38, 3, GR0); D(o.passage, y, 38, 3, 6, .3); HL(o.passage, y + 2, 38, 6); }
      if (o.mot) T5(o.motX, 322, o.mot, 6);
      ELL(300, 327, 5, 1.6, 3); HL(296, 327, 9, 2); P(300, 327, 4);   // plaque d'égout et vapeur
      for (let k = 0; k < 18; k++) { const wd = 1 + (k >> 2); for (let dx = -wd; dx <= wd; dx++) if (bay(300 + dx + k, 326 - k) < .55 * (1 - k / 18)) lift(300 + dx + Math.floor(k / 6), 326 - k, 1, 6); }
      for (const [px, py, rx, ry] of [[70, 326, 16, 2.5], [420, 308, 14, 2], [520, 330, 20, 2.5], [150, 306, 10, 1.5], [350, 322, 12, 2]]) { ELL(px, py, rx, ry, 0); ELL(px, py, rx - 1, ry - .6, 1, .5); }   // flaques
    };
    // Reflets sur la chaussée mouillée : chaque ligne reprend, étirées, les lumières de la rue au-dessus
    const reflections = () => {
      const m = { [SIG]: SAT, [INK]: GR1, [AMB]: AMB, [RED]: RED, 8: 7, [GR2]: GR0, [GR1]: GR0 };
      for (let y = 299; y < 337; y++) {
        const k = y - 298, sy = 296 - Math.trunc(k * 2.3) - 2, fade = 1 - k / 70;
        for (let x = 0; x < W; x++) {
          const s = G(x + Math.round(Math.sin(y * 1.9) * 1.3), sy), cur = G(x, y);
          if (s < 0 || cur < 0 || cur > 3) continue;
          if (s in m) {
            if ((y % 2 === 0 && bay(x, y * 3) < .8 * fade) || (cur === 0 && bay(x, y) < .8)) P(x, y, s === AMB ? (bay(x + 1, y) < .5 ? AMB : GR0) : s === RED ? (bay(x + 2, y) < .6 ? RED : 5) : m[s]);
            else if (y % 2 === 1 && bay(x, y) < .35 * fade) P(x, y, Math.min(5, cur + 2));
          } else if ((s === 7 || s === SAT || s === GR0 || s === 6) && y % 2 === 0 && bay(x, y) < .45 * fade) P(x, y, Math.min(4, cur + (s !== 6 ? 2 : 1)));
        }
      }
    };
    // Phares (devant) et feux (derrière) d'un véhicule : cône tramé et traînées sur la chaussée
    const phares = (front, back, dirn, y, yb, len) => {
      if (!dark) return;
      for (let k = 1; k < len; k++) { const px = front + dirn * k; for (let j = -Math.floor(k / 7); j < (k >> 2) + 2; j++) if (bay(px, y + j) < .62 * (1 - k / len)) lift(px, y + j, k > 6 ? 1 : 2, 7); }
      for (let k = 1; k < 8; k++) {
        if (bay(front, yb + k) < .75 - k * .08) P(front, yb + k, k < 3 ? GR2 : 7);
        if (bay(back, yb + k) < .75 - k * .08) { P(back, yb + k, RED); if (k < 4 && bay(back + 1, yb + k + 1) < .35) P(back - dirn, yb + k, RED); }
      }
    };
    const car = (x, yb, dirn, body = 6, hi = 7, lo = 5, o = {}) => {
      const Lc = 26, y = yb - 10, cab = dirn === 1 ? x + 6 : x + Lc - 19;
      HL(x + 1, yb, Lc - 2, 0); HL(x + 2, yb + 1, Lc - 4, 0);
      R(x, y + 4, Lc, 5, body); HL(x + 1, y + 4, Lc - 2, hi); HL(x, y + 8, Lc, lo);
      R(cab, y, 13, 4, body); HL(cab + 1, y, 11, hi);
      R(cab + 1, y + 1, 5, 3, 1); R(cab + 7, y + 1, 5, 3, 1); P(cab + 1, y + 1, 4); P(cab + 2, y + 1, 3); P(cab + 7, y + 1, 4);
      for (const sx of [cab - 1, cab + 13]) { P(sx, y + 2, body); P(sx, y + 3, body); }
      P(cab - 2, y + 3, body); P(cab + 14, y + 3, body);
      const dx = dirn === 1 ? cab + 9 : cab + 3;
      P(dx, y + 2, 5); P(dx, y + 3, 5); P(dx, y + 1, 6);
      VL(cab + 6, y + 4, 4, lo); P(cab + 4, y + 6, hi); P(cab + 10, y + 6, hi);
      for (const wxx of [x + 5, x + Lc - 6]) { ELL(wxx, yb - 2, 2.5, 2.5, 0); P(wxx, yb - 2, 6); P(wxx - 1, yb - 2, 4); P(wxx + 1, yb - 2, 4); }
      const front = dirn === 1 ? x + Lc - 1 : x, back = dirn === 1 ? x : x + Lc - 1;
      P(front, y + 5, dark ? INK : GR2); P(front, y + 6, dark ? INK : GR2); P(front - dirn, y + 5, AMB); P(back, y + 5, RED); P(back, y + 6, RED);
      if (o.taxi) { R(cab + 3, y - 2, 7, 2, AMB); P(cab + 4, y - 2, INK); P(cab + 8, y - 2, INK); glow(cab + 3, y - 2, 7, 2, 6, .9); }
      if (o.police) { R(cab + 3, y - 2, 7, 2, 1); R(cab + 3, y - 2, 3, 2, RED); R(cab + 7, y - 2, 3, 2, dark ? INK : GR2); glow(cab + 3, y - 2, 7, 2, 9, 1.2); HL(x + 2, y + 6, Lc - 4, GR2); }
      phares(front, back, dirn, y + 6, yb, 38);
    };
    const bus = (x, yb, dirn = -1, num = '38') => {
      const Lb = 64, y = yb - 21, vitre = dark ? GR1 : 6;
      HL(x + 1, yb, Lb - 2, 0); HL(x + 3, yb + 1, Lb - 6, 0);
      R(x, y, Lb, 19, SAT); HL(x + 1, y, Lb - 2, 8); HL(x, y + 1, Lb, 7);
      R(x, y + 13, Lb, 6, 5); HL(x, y + 12, Lb, dark ? SIG : 8); HL(x, y + 18, Lb, 3);
      for (let wxx = x + 3; wxx < x + Lb - 8; wxx += 9) {
        R(wxx, y + 3, 8, 7, vitre); HL(wxx, y + 3, 8, dark ? GR2 : 7);
        if (rp() < .75) { const hx = wxx + rp.int(1, 5); R(hx, y + 6, 2, 2, 2); HL(hx - 1, y + 8, 4, 3); HL(hx - 1, y + 9, 4, 3); }
        if (rp() < .35) { const hx = wxx + rp.int(1, 5); R(hx, y + 5, 2, 3, 3); }
      }
      for (const dx of [x + 12, x + 39]) { R(dx, y + 3, 8, 15, 4); VL(dx + 4, y + 3, 15, 2); R(dx + 1, y + 4, 2, 9, vitre); R(dx + 5, y + 4, 2, 9, vitre); }
      const fx = dirn === -1 ? x : x + Lb - 7;
      R(fx + 1, y + 3, 6, 8, GR0); HL(fx + 1, y + 3, 6, GR2); R(fx + 3, y + 6, 2, 2, 2); HL(fx + 2, y + 8, 4, 2); VL(fx, y + 2, 10, 7);
      R(x + 22, y + 1, 13, 1, 1);
      R(x + 22, y + 13, 11, 5, 1); T3(x + 24, y + 13, num, AMB);
      for (const wxx of [x + 11, x + Lb - 13]) { ELL(wxx, yb - 3, 3.4, 3.4, 0); ELL(wxx, yb - 3, 1.3, 1.3, 6); P(wxx, yb - 3, GR1); }
      const front = dirn === -1 ? x : x + Lb - 1, back = dirn === -1 ? x + Lb - 1 : x;
      P(front, y + 15, dark ? INK : GR2); P(front, y + 16, dark ? INK : GR2); P(front, y + 14, AMB); P(back, y + 14, RED); P(back, y + 15, RED); P(back, y + 16, RED);
      phares(front, back, dirn, y + 16, yb, 44);
      if (dark) for (let wxx = x + 3; wxx < x + Lb - 8; wxx += 9) for (let k = 2; k < 7; k++) for (let i = 0; i < 8; i++) if (bay(wxx + i, yb + k) < .3) lift(wxx + i, yb + k, 1, 5);   // lumière des vitres sur la chaussée
    };
    const scooter = (x, yb, dirn = 1) => {
      SPR(x, yb - 8, ['...GG....', '...GG....', '..777..7.', '..777.77.', '.667777..', '66666667.', '.0666.00.', '.00...00.'], dirn === -1);
      const front = dirn === 1 ? x + 8 : x;
      P(front, yb - 5, dark ? INK : GR2);
      if (dark) for (let k = 1; k < 20; k++) for (let j = 0; j <= k >> 2; j++) if (bay(front + dirn * k, yb - 4 + j) < .5 * (1 - k / 20)) lift(front + dirn * k, yb - 4 + j, 1, 7);
      P(dirn === 1 ? x : x + 8, yb - 4, RED);
    };
    const cyclist = (x, yb) => {
      bike(x, yb, 8);
      R(x + 6, yb - 13, 2, 2, GR2); R(x + 5, yb - 11, 3, 4, RED); LN(x + 7, yb - 10, x + 10, yb - 9, RED); LN(x + 6, yb - 7, x + 8, yb - 4, 4);
      P(x + 14, yb - 6, dark ? INK : GR2); P(x, yb - 5, RED);
    };
    const van = (x, yb, dirn = 1, mot = 'PAIN', o = {}) => {
      const Lv = 34, y = yb - 15, body = o.body ?? GR0, cabx = dirn === 1 ? x + Lv - 9 : x, tx = dirn === 1 ? x + 4 : x + 12;
      HL(x + 1, yb, Lv - 2, 0);
      R(x, y, Lv, 13, body); HL(x + 1, y, Lv - 2, o.hi ?? GR1); HL(x, y + 12, Lv, 6); R(x, y + 9, Lv, 3, o.bas ?? 7);
      R(cabx + 1, y + 2, 7, 5, 1); P(cabx + 2, y + 2, 4); P(cabx + 3, y + 3, 3);
      if (dirn === 1) R(x + Lv - 2, y, 2, 4, 6);
      T3(tx, y + 3, mot, o.encre ?? 2);
      HL(tx, y + 9, 15, o.trait ?? (dark ? SIG : 8));
      if (o.grille) for (let i = 0; i < 6; i += 2) VL(cabx + 2 + i, y + 2, 5, 4);
      for (const wxx of [x + 7, x + Lv - 8]) { ELL(wxx, yb - 2, 2.6, 2.6, 0); P(wxx, yb - 2, 6); }
      const front = dirn === 1 ? x + Lv - 1 : x, back = dirn === 1 ? x : x + Lv - 1;
      P(front, y + 9, dark ? INK : GR2); P(front, y + 10, AMB); P(back, y + 9, RED); P(back, y + 10, RED);
      if (o.gyro) { R(cabx + 2, y - 2, 4, 2, RED); P(cabx + 4, y - 2, dark ? INK : GR2); glow(cabx + 2, y - 2, 4, 2, 9, 1.2); }
      phares(front, back, dirn, y + 10, yb, 32);
    };
    const stall = (x, w) => {                                     // étal de marché sous le métro
      R(x, 280, w, 10, 2); HL(x, 283, w, 6); R(x, 284, w, 6, 3);
      for (let i = 0; i < w; i++) VL(x + i, 272, i % 3 !== 1 ? 3 : 2, Math.floor(i / 3) % 2 ? 6 : SAT);
      HL(x, 271, w, 7); VL(x, 274, 16, 5); VL(x + w - 1, 274, 16, 5);
      for (let xx = x + 2; xx < x + w - 2; xx++) { if (rp() < .7) P(xx, 282, rp.pick([AMB, RED, 8, SAT, INK, GR2])); if (rp() < .4) P(xx, 281, rp.pick([AMB, RED, 8, SAT])); }
      for (const lx of [x + Math.floor(w / 3), x + Math.floor(2 * w / 3)]) { P(lx, 275, dark ? INK : GR1); P(lx, 276, dark ? AMB : GR0); glow(lx, 275, 1, 2, 7, 1); }
      R(x + (w >> 1) - 1, 277, 2, 2, GR2); R(x + (w >> 1) - 2, 279, 4, 3, 7);
    };
    // Premier plan : le trottoir d'en face, ses dalles et ses potelets (presque tout est caché par les meubles)
    const devant = (trou0, trou1) => {
      R(0, 337, W, H, 3); HL(0, 337, W, 7); HL(0, 338, W, 5);
      for (let x = 0; x < W; x++) if (bay(x, 337) < .3) P(x, 337, GR0);
      for (const y of [347, 356, 365, 374]) HL(0, y, W, 2);
      for (let x = 0; x < W; x += 32) { VL(x + 7, 339, 8, 2); VL(x + 20, 348, 8, 2); VL(x + 2, 357, 8, 2); VL(x + 15, 366, 8, 2); VL(x + 9, 375, 8, 2); }
      for (let y = 339; y < 384; y++) for (let x = 0; x < W; x++) { const q = rp(); if (q < .06) P(x, y, 4); else if (q < .10) P(x, y, 2); }
      for (let x = 10; x < W; x += 18) { if (x > trou0 && x < trou1) continue; R(x, 330, 3, 9, 3); VL(x, 330, 9, 6); VL(x + 2, 330, 9, 1); HL(x, 329, 3, 6); P(x + 1, 328, 7); HL(x, 333, 3, 5); }
      SPR(250, 341, ['.66..', '6666.', '.6666', '.5.5.']);        // pigeon
      for (let x = 396; x < 410; x += 2) VL(x, 350, 5, 0);
      R(395, 349, 16, 1, 4); R(395, 355, 16, 1, 4);
    };

    const DY = -22;                             // la ville est remontée de 22 lignes : la rue reste visible au-dessus des meubles
    const DECK = VILLE_METRO - DY;              // ligne du tablier, avant le décalage
    // La rue du mur (plan 3) : métro aérien, marché, immeubles, trottoir, chaussée. C'est aussi le boulevard de l'écran de la ville
    // (quartier 5), sans le train : là-bas, la rame suit le morceau en cours. planViaduc : pour l'écran de la ville, le tablier
    // et ses lianes vont sur leur propre plan (la rame passe entre le tablier et les immeubles). tablier : sa ligne, ou pour
    // l'écran de la ville une fonction de la colonne (le tablier en pente).
    const rueDuMur = (avecTrain, planViaduc, tablier = DECK, o = {}) => {   // o.sansEtals : l'écran de la ville (le kiosque à musique)
      const pente = typeof tablier === 'function', D = pente ? tablier : () => tablier;
      on(planViaduc ?? 3, DY);                  // la rue : métro aérien, marché, immeubles, trottoir, chaussée
      if (pente) viaducPente(tablier); else viaduct(tablier);
      const rl = RNG(9);                        // lianes qui pendent du tablier
      for (let k = 0; k < 46; k++) { const vx = rl.int(0, W - 1), len = rl.int(4, 18), d = D(vx); if (rl() < .5) ELL(vx, d - 1, rl.int(1, 2), 1, 5); for (let j = 0; j < len; j++) P(vx + (j % 5 === 4 ? 1 : 0), d + 9 + j, j < 2 ? 8 : j % 3 ? SAT : 5); }
      if (planViaduc != null) { quai(QUAI, QUARTIERS_NOMS[5], D(QUAI)); applyGlow(); on(3, DY); }
      if (!o.sansEtals) { stall(202, 30); stall(246, 34); }
      else { on(0, DY); stall(202, 30); stall(246, 34); lum.fill(0); plans[0].fill(0); on(3, DY); }   // dessinés puis effacés : les passants gardent leurs couleurs
      if (avecTrain && o.texte != null) rame(o.texte, o.eteint, DECK, 118);   // le mur de la chambre : la rame du morceau en cours (étape 11)
      else if (avecTrain) train(DECK, 118, 3, RNG(5));
      applyGlow();
      f1(); f2(); f3(); f4(); f5(); f6(); tabacSign();
      guirlande(173, 240, 327, 236, 12, [AMB, INK, SIG]); guirlande(173, 252, 327, 250, 7, [INK, AMB, AMB, SIG]);
      for (const ax of [94, 418, 514, 600]) for (let yy = 262; yy < BASE; yy++) for (let xx = ax; xx < ax + 4; xx++) { const c = G(xx, yy); if (c < 0 || (c >= 3 && c <= 7)) P(xx, yy, 2); }   // ruelles
      sidewalk(); terrasse(); jardinieres(); cordons(); bacs(); cageots();
      tree(190, 30, 11, 1); tree(316, 32, 12, 2); tree(506, 30, 11, 3);
      for (const [lx, sd] of [[50, -1], [134, -1], [178, 1], [422, 1], [492, -1], [560, -1], [634, -1]]) lamp(lx, sd);
      traffic(193, 'R'); traffic(238, 'R');
      metro(246); morris(298); shelter(432); kiosk(470); bin(240); bin(520); bin(160);
      bike(404, SW + 1, 7); bike(410, SW + 1, GR1);
      for (const x of [5, 19, 33]) person(x, 294, { walk: false });
      for (const x of [58, 68, 104, 118, 150, 166, 184, 214, 222, 268, 286, 312]) person(x, SW, { umb: x === 118 || x === 268 });
      for (let x = 342; x < 378; x += 6) person(x, SW, { walk: false });   // la file du cinéma
      for (const x of [392, 424, 440, 446, 458, 500, 512, 528, 612, 626]) person(x, SW, { umb: x === 512 });
      dog(228); dog(618, SW, 7);
      LN(226, SW - 6, 231, SW - 4, GR1);
      applyGlow();
      road({ passage: 196, mot: 'BUS', motX: 560 }); reflections();
      if (o.sansVehicules) { devantSepare(() => devant(190, 240)); return; }   // l'écran de la ville : les véhicules roulent (la page), personne sur le passage
      bus(532, 314, -1);
      car(240, 313, -1, 6, 7, 5); scooter(306, 313, -1); van(64, 313, -1);
      car(140, 333, 1, 7, GR0, 6, { taxi: true }); car(372, 333, 1, 5, 6, 3); cyclist(300, 333); car(600, 334, 1, 6, 7, 5);
      person(208, 310, { walk: true, umb: true }); person(218, 322, { walk: true }); person(224, 324, { walk: true, coat: RED });
      devant(190, 240);
      applyGlow();
    };
    if (quartier != null) { rueQuartier(quartier, DECK, DY, rueDuMur, donnees); return plans; }   // l'écran de la ville : seulement la rue d'un quartier (ville_quartiers.js)
    if (!valo) {
      // ── Ville verte ──
      on(0); sky(7);
      if (nuit) { stars(); moon(); }
      else if (soir) sun(VILLE_SOLEIL, 150, 26);
      else sun(396, 60, 15);
      cloud(52, 104, 96, 13, 1); cloud(566, 100, 120, 15, 3); cloud(250, 128, 90, 10, 4, 6, 5, 4, 4);
      on(1);                                    // ce qui dérive : nuages, dirigeable, avion, oiseaux le jour
      cloud(350, 58, 120, 16, 2, 5, 4, 3, 2); cloud(440, 30, 70, 9, 5, 4, 3, 2, 2); cloud(120, 132, 80, 9, 6, 6, 5, 4, 3);
      stratus(20, 76, 90, 4); stratus(200, 112, 120, 5); stratus(500, 140, 110, 5); stratus(300, 30, 70, 3);
      plane(408, 84); airship(585, 48); airship(214, 98);
      if (!dark) birds(31, 9);
      applyGlow();
      on(2, DY);                                // ville du fond : faisceaux, deux rangs d'immeubles, tour radio
      beam(262, 60, -160 * Math.PI / 180, 170, .05, .85); beam(262, 60, -18 * Math.PI / 180, 190, .05, .85);
      beam(545, 238, -112 * Math.PI / 180, 190, .06, .7); beam(60, 246, -52 * Math.PI / 180, 150, .06, .55);
      farSkyline(3);
      midSkyline(21, ['RADIO', 'NEON', '24H', 'SYNC', 'LIVE', 'ZONE', 'BPM'], r => ({ topk: r.pick([0, 1, 2, 3, 4, 5, 6, 7, 7]) }));
      radioTower(262);
      applyGlow();
      rueDuMur(true, undefined, DECK, donnees && donnees.texte != null ? { texte: donnees.texte, eteint: !!donnees.eteint } : {});
    } else {
      // ── Ville rouge : la dystopie ──
      on(0); sky(7);
      if (nuit) { for (let y = 10; y < 110; y++) for (let x = 410; x < 530; x++) { const d = Math.hypot(x - 470, y - 58); if (d < 46) { const n = (bay(x, y) < .9 * (1 - d / 46) ? 1 : 0) + (d < 13 && bay(x + 1, y + 2) < .8 ? 1 : 0); if (n) lift(x, y, n, 7); } } }   // lune noyée dans le smog
      else if (soir) sun(VILLE_SOLEIL, 150, 28, true);
      else sun(150, 66, 18, true);
      for (const [cx, cy, w, h, sd] of [[60, 44, 150, 16, 71], [250, 86, 170, 18, 72], [470, 120, 150, 14, 73], [600, 40, 130, 17, 74], [360, 26, 110, 12, 75], [130, 128, 120, 12, 76], [540, 78, 90, 10, 77]]) cloud(cx, cy, w, h, sd, 5, 3, 3, 2);   // nuages lourds : corps sombre, crête éclairée
      on(1);                                    // ce qui dérive : bancs de smog, drones, dirigeable de la police
      const rs = RNG(52);
      for (let k = 0; k < 9; k++) {
        const cx = rs.int(0, W), cy = rs.int(60, 190), rx = rs.int(60, 130), ry = rs.int(6, 13);
        for (let y = -ry; y <= ry; y++) for (let x = -rx; x <= rx; x++) { const d = (x / rx) ** 2 + (y / ry) ** 2; if (d <= 1 && bay(cx + x, cy + y) < .42 * (1 - d) + .04) P(cx + x, cy + y, d < .4 ? 6 : 5); }
      }
      drone(96, 96); drone(318, 62); drone(520, 124);
      airship(420, 44); R(412, 42, 18, 5, 1); T3(414, 42, 'ZONE', dark ? SIG : 7);
      if (dark) for (let k = 2; k < 90; k++) for (let j = -(k >> 3); j <= k >> 3; j++) if (bay(420 + j - (k >> 2), 53 + k) < .5 * (1 - k / 90)) lift(420 + j - (k >> 2), 53 + k, 1, 7);   // son projecteur
      applyGlow();
      on(2, DY);                                // ville du fond : projecteurs, monolithes, écrans, grues, mirador
      beam(262, 60, -150 * Math.PI / 180, 180, .06, .85); beam(262, 60, -28 * Math.PI / 180, 200, .06, .85);
      beam(70, 250, -70 * Math.PI / 180, 200, .07, .7); beam(560, 250, -118 * Math.PI / 180, 210, .07, .7); beam(400, 250, -84 * Math.PI / 180, 170, .05, .5);
      farSkyline(13, 4, 5);
      midSkyline(41, ['OBEIS', 'ORDRE', 'DETTE', 'ZONE 7', 'CREDIT', '24H'], r => ({ style: r.pick(['dalle', 'dalle', 'dalle', 'band', 'grid']), topk: r.pick([9, 8, 8, 0, 6, 5, 3, 9]), oeil: r() < .6, lits: [7, 7, 8, AMB, GR0] }));
      radioTower(262);
      applyGlow();
      on(3, DY);                                // la rue : voie rapide, poste de contrôle, immeubles, trottoir, chaussée
      viaduct(DECK); convoi(DECK);
      applyGlow();
      bloc(0, 94, 150, 701);
      const rb = RNG(702);
      shop(0, 52, 'RATIONS', rb, { litc: 7, signc: INK, aw: null, door: 'r', items: 'k' });
      shop(52, 42, 'PRETS', rb, { signc: AMB, aw: null, door: 'l', ferme: true });
      ministere(98, 74, 84);
      usine(328, 90, 208);
      f4(422, 92, 78, 'KAPITAL');
      bloc(518, 82, 150, 705); panneau(518, 150, OEIL, 'ON TE', 'VOIT');
      shop(518, 44, 'CREDIT', rb, { litc: AMB, signc: AMB, aw: null, door: 'r', items: 'k' });
      shop(562, 38, 'JEUX', rb, { litc: 8, signc: SIG, aw: [5, 6], door: 'l', items: 'b' });
      f6();
      controle();
      for (const ax of [94, 418, 514, 600]) for (let yy = 262; yy < BASE; yy++) for (let xx = ax; xx < ax + 4; xx++) { const c = G(xx, yy); if (c < 0 || (c >= 3 && c <= 7)) P(xx, yy, 2); }   // ruelles
      sidewalk();
      tree(316, 30, 11, 2, true);
      for (const [lx, sd, cam] of [[50, -1, 1], [134, -1, 0], [178, 1, 1], [422, 1, 1], [492, -1, 0], [560, -1, 1], [634, -1, 0]]) lamp(lx, sd, 36, { sodium: true, cam });
      traffic(193, 'R'); morris(308); bin(160); bin(520);
      for (let x = 8; x < 50; x += 5) person(x, SW - (x % 2), { walk: false, gris: true });          // la file des rations
      for (let x = 262; x < 296; x += 5) person(x, SW, { walk: false, gris: true });                 // la file du contrôle
      for (let x = 372; x < 404; x += 5) person(x, SW - (x % 2), { walk: false, gris: true });       // l'équipe de nuit devant le four
      for (const x of [66, 110, 150, 226, 440, 470, 536, 584, 618]) person(x, SW, { gris: true });
      for (const x of [124, 130, 248, 322, 452, 458]) person(x, SW, { walk: false, casque: true });  // patrouilles
      dog(136, SW, 3);
      brume(232, 298, .02, .2);
      applyGlow();
      road({ mot: 'ZONE', motX: 556 }); reflections();
      bus(532, 314, -1, '07');
      van(64, 313, -1, 'POLICE'.slice(0, 5), { body: 2, hi: 5, bas: 4, encre: GR0, trait: RED, grille: true, gyro: true });
      car(240, 313, -1, 2, 5, 1, { police: true }); car(330, 313, -1, 4, 5, 3);
      car(140, 333, 1, 4, 5, 3); van(372, 333, 1, 'FRET', { body: 4, hi: 6, bas: 3, encre: 6, trait: 5 }); car(600, 334, 1, 5, 6, 3);
      devant(-1, -1);
      brume(300, 340, .1, .04);
      applyGlow();
    }
    return plans;
  }

