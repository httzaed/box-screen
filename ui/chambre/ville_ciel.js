    // ── Ciel ──
    const lvSky = valo
      ? (x, y) => { const t = Math.min(1, y / 250); return (nuit ? 1.6 : soir ? 2.1 : 2.4) + (nuit ? 3.4 : 3.9) * t ** 1.5 + (soir ? 1.6 * Math.exp(-(((x - VILLE_SOLEIL) / 170) ** 2)) * t * t : 0); }
      : (x, y) => {
        const t = Math.min(1, y / 240);
        if (nuit) return .25 + 4.3 * t ** 1.35 + 2 * Math.exp(-(((x - 290) / 240) ** 2)) * t ** 2.2;
        if (soir) return .9 + 3.4 * t ** 1.2 + 3.3 * Math.exp(-(((x - VILLE_SOLEIL) / 230) ** 2) - ((y - 160) / 110) ** 2);
        return 3.1 + 3.2 * t ** 1.3 + .7 * Math.exp(-(((x - 396) / 200) ** 2) - ((y - 60) / 90) ** 2);
      };
    const sky = max => { for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const lv = lvSky(x, y), n = Math.floor(lv); I[y * W + x] = Math.min(max, n + (bay(x, y) < lv - n ? 1 : 0)) + 1; } };
    const MX = 140, MY = 58, MR = 24;
    const stars = () => {
      const rs = RNG(11);
      for (let k = 0; k < 330; k++) {
        const x = rs.int(0, W - 1), y = rs.int(0, 169), c = rs.pick([6, 7, 7, GR0, GR1, 8, 8, 10]);
        if (Math.hypot(x - MX, y - MY) < MR + 22 || lvSky(x, y) > 3.6) continue;
        P(x, y, c);
      }
      for (const [x, y] of [[38, 22], [232, 34], [300, 14], [392, 26], [560, 22], [610, 70], [470, 12], [84, 118], [214, 96], [360, 92]]) {
        P(x, y, INK);
        for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) { P(x + dx, y + dy, 8); P(x + 2 * dx, y + 2 * dy, 6); }
      }
      const tr = [10, 10, 8, 8, 8, 7, 7, 7, 6, 6, 6, 5, 5, 4, 4, 3];           // étoile filante
      for (let k = 0; k < 16; k++) { P(250 + k * 2, 60 - k, tr[k]); if (k < 8) P(251 + k * 2, 60 - k, [8, 8, 7, 7, 6, 6, 5, 5][k]); }
    };
    const moon = () => {
      for (let y = MY - MR - 50; y < MY + MR + 50; y++) for (let x = MX - MR - 50; x < MX + MR + 50; x++) {
        if (y < 0 || y >= H) continue;
        const dx = x - MX, dy = y - MY, d = Math.hypot(dx, dy);
        if (d <= MR + .3) {
          const s = (dx * .6 + dy * .8) / MR;
          let c = bay(x, y) < .3 + Math.max(0, s) * .5 ? GR2 : INK;            // lune tramée : moins de blanc pur
          if (s > .15 && bay(x, y) < (s - .15) * 1.5) c = GR1;
          if (s > .62 && bay(x + 1, y) < (s - .62) * 2.6) c = 8;
          P(x, y, c);
        } else if (d < MR + 46) {
          const p = (1 - (d - MR) / 46) ** 2;
          const n = (bay(x, y) < p * .95 ? 1 : 0) + (d < MR + 16 && bay(x + 2, y + 1) < p * .75 ? 1 : 0) + (d < MR + 5 && bay(x + 1, y + 2) < .5 ? 1 : 0);
          if (n) lift(x, y, n, 7);
        }
      }
      for (const [cx, cy, rx, ry] of [[131, 50, 5, 3.5], [149, 67, 4.5, 3.5], [138, 73, 3, 2], [151, 48, 3, 2.5], [125, 64, 3.5, 3], [142, 57, 2, 2], [134, 40, 3, 1.5], [155, 58, 2, 3]])
        for (let yy = Math.trunc(cy - ry - 1); yy < Math.trunc(cy + ry + 2); yy++) for (let xx = Math.trunc(cx - rx - 1); xx < Math.trunc(cx + rx + 2); xx++) {
          const u = (xx - cx) / rx, v = (yy - cy) / ry;
          if (u * u + v * v <= 1 && Math.hypot(xx - MX, yy - MY) < MR - 1) P(xx, yy, u + v < -.45 ? 8 : GR1);
        }
    };
    // Soleil : disque tramé et halo. raye : barré par le smog (rouge)
    const sun = (cx, cy, r, raye) => {
      for (let y = cy - r - 40; y < cy + r + 40; y++) for (let x = cx - r - 40; x < cx + r + 40; x++) {
        if (y < 0 || y >= H) continue;
        const d = Math.hypot(x - cx, y - cy);
        if (d <= r) { if (!(raye && (y - cy + r) % 9 < 3 && bay(x, y) < .8)) P(x, y, d < r * .55 && bay(x, y) < .5 ? GR2 : bay(x + 1, y + 1) < .5 + .5 * (1 - d / r) ? 8 : 7); }
        else if (d < r + 40) { const p = (1 - (d - r) / 40) ** 2, n = (bay(x, y) < p * .9 ? 1 : 0) + (d < r + 12 && bay(x + 2, y + 1) < p * .7 ? 1 : 0); if (n) lift(x, y, n, 7); }
      }
    };
    // Nuage en bosses : crête claire, corps, ventre plus sombre
    const cloud = (cx, cy, w, h, seed, top = 6, hi = 5, body = 4, low = 3) => {
      if (!dark && !valo) { top = Math.min(7, top + 1); hi++; body++; low++; }                 // le jour, les nuages sont plus clairs que le ciel
      const r = RNG(seed), n = Math.max(3, Math.floor(w / 9)), mw = 2 * w, mh = Math.ceil(h * 1.2) + 4, m = new Uint8Array(mw * mh), x0 = cx - w, y0 = cy - mh + 1;
      for (let i = 0; i < n; i++) {
        const ex = cx - w / 2 + (i + .5) * w / n + r.uni(-3, 3), k = 1 - Math.abs((i + .5) / n - .5) * 1.5;
        const ry = Math.max(2, h * Math.max(.25, k) * r.uni(.7, 1.15)), rx = w / n * r.uni(1, 1.7);
        for (let yy = Math.trunc(cy - ry - 1); yy <= cy; yy++) for (let xx = Math.trunc(ex - rx - 1); xx < Math.trunc(ex + rx + 2); xx++)
          if (xx >= x0 && xx < x0 + mw && yy >= y0 && ((xx - ex) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1) m[(yy - y0) * mw + xx - x0] = 1;
      }
      for (let i = 0; i < mw; i++) {
        let t0 = -1;
        for (let j = 0; j < mh; j++) {
          if (!m[j * mw + i]) continue;
          if (t0 < 0) t0 = j;
          const xx = x0 + i, yy = y0 + j, k = j - t0, dep = cy - yy;
          const c = k === 0 ? top : k <= 2 ? (bay(xx, yy) < .35 ? top : hi) : dep <= 1 ? (bay(xx, yy) < .6 ? low : -1) : dep <= 3 ? (bay(xx, yy) < .55 ? low : body) : bay(xx, yy) < .3 ? hi : body;
          if (c >= 0) P(xx, yy, c);
        }
      }
    };
    const stratus = (x, y, w, c = 4, t = .7) => {
      for (let xx = x; xx < x + w; xx++) {
        const e = Math.min(1, (xx - x) / 14, (x + w - xx) / 14);
        if (bay(xx, y) < t * e) P(xx, y, c);
        if (bay(xx + 1, y + 1) < t * e * .7) P(xx, y + 1, c > 1 ? c - 1 : c);
      }
    };
    // Faisceau de projecteur, seulement le soir et la nuit
    const beam = (x0, y0, ang, length, spread, strength = .5) => {
      if (!dark) return;
      const ca = Math.cos(ang), sa = Math.sin(ang);
      for (let y = Math.trunc(y0 - length); y <= Math.trunc(y0); y++) for (let x = Math.trunc(x0 - length); x < Math.trunc(x0 + length); x++) {
        const dx = x - x0, dy = y - y0, al = dx * ca + dy * sa;
        if (al <= 2 || al > length) continue;
        const pe = Math.abs(-dx * sa + dy * ca), wd = 1 + al * spread;
        if (pe <= wd && bay(x, y) < strength * (1 - al / length) * (1 - .5 * pe / wd)) lift(x, y, 1, 7);
      }
    };
    const plane = (x, y) => {
      HL(x, y, 7, 7); P(x + 7, y, 8); P(x + 2, y - 1, 7); P(x + 3, y - 1, 7); P(x + 1, y + 1, 6); P(x, y - 1, 6);
      P(x + 3, y + 1, RED); P(x + 8, y, INK);
      for (let k = 0; k < 40; k++) if (bay(x - k, y) < .5 * (1 - k / 40)) P(x - 1 - k, y, k < 20 ? 5 : 4);
    };
    const airship = (x, y) => {
      for (let yy = y - 6; yy < y + 7; yy++) for (let xx = x - 17; xx < x + 18; xx++) {
        const u = (xx - x) / 17, v = (yy - y) / 5.5;
        if (u * u + v * v > 1) continue;
        P(xx, yy, v < -.45 ? (bay(xx, yy) < .6 ? 7 : 6) : v < .1 ? (bay(xx, yy) < .5 ? 6 : 5) : v > .55 ? 3 : 5);
      }
      for (let xx = x - 12; xx < x + 13; xx += 6) VL(xx, y - 4, 9, 4);
      for (let i = 0; i < 5; i++) { VL(x - 15 - i, y - 1 - i, 2 + i, 5); VL(x - 15 - i, y + 1, 1 + i, 4); }   // empennage
      R(x - 4, y + 6, 9, 3, 3); HL(x - 4, y + 6, 9, 6); P(x - 2, y + 7, AMB); P(x, y + 7, AMB); P(x + 2, y + 7, AMB);   // nacelle
      HL(x - 9, y, 19, 1);
      for (let k = 0, xx = x - 8; xx < x + 9; xx += 2, k++) P(xx, y, k % 4 !== 3 ? (dark ? SIG : 7) : (dark ? INK : GR1));
      glow(x - 9, y, 19, 1, 6, .6);
      P(x + 17, y, RED); P(x - 19, y - 5, RED); glow(x + 17, y, 1, 1, 5, .9);
    };
    const birds = (seed, n) => { const r = RNG(seed); for (let k = 0; k < n; k++) { const x = r.int(0, W), y = r.int(40, 150); P(x - 2, y, 2); P(x - 1, y - 1, 2); P(x, y, 2); P(x + 1, y - 1, 2); P(x + 2, y, 2); } };

