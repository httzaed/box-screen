  // ── Ville en pixels : fonctions de calcul ──
  // La ville du mur du fond, dessinée à partir de la base de Hedi (ville_pixel_art.py, 8 décembre) : mêmes outils
  // (tramage 4 x 4, halos, deux polices en pixels, petits dessins lettre par lettre) et même niveau de détail.
  // 640 x 360 pixels par plan, 17 couleurs du système Phosphor : 11 tons du fond jusqu'au blanc (0 à 10),
  // puis ambre, rouge, vert moyen et trois gris.
  // 4 plans : 0 le ciel (fixe), 1 ce qui dérive, 2 la ville du fond, 3 la rue et ses immeubles.
  // Chaque plan se répète bord à bord : tout ce qui dépasse à droite revient à gauche.
  // Rend la couleur de chaque pixel de chaque plan : 0 pour un pixel vide, sinon le numéro de la couleur plus 1.
  // Sans page ni toile : la fonction se teste seule (test_phosphor_ville.cjs).
  const VILLE_W = 640, VILLE_H = 360;
  const VILLE_ETAGERE = 222;                  // ligne de l'étagère des objets, en pixels du dessin
  const VILLE_METRO = 192;                    // ligne du tablier du métro aérien (vert) et de la voie rapide (rouge)
  const VILLE_SOLEIL = 523;                   // colonne du soleil du soir : à droite des objets de l'étagère
  function villePixels(valo, ph) {
    const W = VILLE_W, H = VILLE_H, nuit = ph === 'nuit', soir = ph === 'couchant', dark = nuit || soir;
    const SIG = 9, INK = 10, AMB = 11, RED = 12, SAT = 13, GR1 = 14, GR2 = 15, GR0 = 16, RMAX = 10;
    const plans = [0, 1, 2, 3].map(() => new Uint8Array(W * H)), lum = new Float32Array(W * H);
    let I = plans[0], oy = 0;
    const on = (n, dy) => { I = plans[n]; oy = dy || 0; };      // choisit le plan, et un décalage vers le haut ou le bas
    // Tirage à graine fixe : la ville est la même à chaque ouverture.
    const RNG = s => {
      let a = s >>> 0;
      const f = () => { a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
      f.int = (lo, hi) => lo + Math.floor(f() * (hi - lo + 1));
      f.pick = l => l[Math.floor(f() * l.length)];
      f.uni = (lo, hi) => lo + f() * (hi - lo);
      return f;
    };
    const B4 = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];
    const bay = (x, y) => (B4[((y & 3) << 2) | (x & 3)] + .5) / 16;
    const wx = x => ((x % W) + W) % W;
    const at = (x, y) => { y = Math.trunc(y) + oy; return y >= 0 && y < H ? y * W + wx(Math.trunc(x)) : -1; };
    const P = (x, y, c) => { const i = at(x, y); if (i >= 0) I[i] = c + 1; };
    const G = (x, y) => { const i = at(x, y); return i < 0 ? -1 : I[i] - 1; };
    const R = (x, y, w, h, c) => {
      x = Math.trunc(x); y = Math.trunc(y) + oy; w = Math.trunc(w); h = Math.trunc(h);
      for (let j = Math.max(0, y); j < Math.min(H, y + h); j++) for (let i = 0; i < w; i++) I[j * W + wx(x + i)] = c + 1;
    };
    const HL = (x, y, w, c) => R(x, y, w, 1, c), VL = (x, y, h, c) => R(x, y, 1, h, c);
    // Tramé : la couleur c sur une part t des pixels du rectangle
    const D = (x, y, w, h, c, t, ox = 0, oyy = 0) => {
      for (let yy = Math.trunc(y); yy < Math.trunc(y + h); yy++) for (let xx = Math.trunc(x); xx < Math.trunc(x + w); xx++) if (bay(xx + ox, yy + oyy) < t) P(xx, yy, c);
    };
    // Éclaircit un pixel de n tons, sans dépasser cap. Sur un pixel vide (fumée, faisceau devant le ciel) : un ton moyen.
    const lift = (x, y, n = 1, cap = RMAX) => {
      const i = at(x, y); if (i < 0) return;
      const v = I[i];
      if (!v) { I[i] = Math.min(cap, 3 + n) + 1; return; }
      if (v - 1 <= RMAX && v - 1 < cap) I[i] = Math.min(cap, v - 1 + n) + 1;
    };
    const LN = (x0, y0, x1, y1, c) => {
      x0 = Math.round(x0); y0 = Math.round(y0); x1 = Math.round(x1); y1 = Math.round(y1);
      const dx = Math.abs(x1 - x0), dy = -Math.abs(y1 - y0), sx = x0 < x1 ? 1 : -1, sy = y0 < y1 ? 1 : -1;
      for (let e = dx + dy; ;) {
        P(x0, y0, c);
        if (x0 === x1 && y0 === y1) break;
        const e2 = 2 * e;
        if (e2 >= dy) { e += dy; x0 += sx; }
        if (e2 <= dx) { e += dx; y0 += sy; }
      }
    };
    const ELL = (cx, cy, rx, ry, c, t) => {
      for (let yy = Math.trunc(cy - ry - 1); yy < Math.trunc(cy + ry + 2); yy++) for (let xx = Math.trunc(cx - rx - 1); xx < Math.trunc(cx + rx + 2); xx++)
        if (((xx - cx) / Math.max(rx, .01)) ** 2 + ((yy - cy) / Math.max(ry, .01)) ** 2 <= 1 && (t == null || bay(xx, yy) < t)) P(xx, yy, c);
    };
    // Halo : la lumière s'ajoute dans lum, puis applyGlow éclaircit les pixels touchés. Rien en plein jour.
    const glow = (x, y, w, h, r, a) => {
      if (!dark) return;
      const x0 = Math.trunc(x - r), x1 = Math.trunc(x + w + r), y0 = Math.max(-oy, Math.trunc(y - r)), y1 = Math.min(H - oy, Math.trunc(y + h + r));
      for (let ys = y0; ys < y1; ys++) for (let xs = x0; xs < x1; xs++) {
        const dx = Math.max(x - xs, xs - (x + w - 1), 0), dy = Math.max(y - ys, ys - (y + h - 1), 0), k = 1 - Math.hypot(dx, dy) / r;
        if (k > 0) lum[(ys + oy) * W + wx(xs)] += a * k * k;
      }
    };
    const applyGlow = (cap = 7) => {
      for (let y = 0, i = 0; y < H; y++) for (let x = 0; x < W; x++, i++) {
        const v = lum[i];
        if (v <= .02) continue;
        lum[i] = 0;
        const c = I[i] - 1;
        if (c >= cap) continue;
        let n = Math.floor(v);
        if (bay(x, y) < v - n) n++;
        n = Math.min(n, 2);
        if (n) I[i] = (c < 0 ? 3 + n : Math.min(cap, c + n)) + 1;   // sur un pixel vide : un point de halo devant le ciel
      }
      lum.fill(0);
    };

    // Feu rouge de signalisation et son halo. En rouge, deux sur trois restent un simple point : sinon il y en a trop autour des objets de l'étagère.
    let nfeu = 0;
    const feu = (x, y, r = 6, a = .9) => { if (valo && nfeu++ % 3) { P(x, y, 7); return; } P(x, y, RED); glow(x, y, 1, 1, r, a); };

    // Deux polices en pixels : 5 x 7 et 3 x 5
    const F5 = { A: '01110 10001 10001 11111 10001 10001 10001', B: '11110 10001 10001 11110 10001 10001 11110', C: '01110 10001 10000 10000 10000 10001 01110',
      D: '11110 10001 10001 10001 10001 10001 11110', E: '11111 10000 10000 11110 10000 10000 11111', F: '11111 10000 10000 11110 10000 10000 10000',
      G: '01110 10001 10000 10111 10001 10001 01111', H: '10001 10001 10001 11111 10001 10001 10001', I: '11111 00100 00100 00100 00100 00100 11111',
      J: '00111 00010 00010 00010 00010 10010 01100', K: '10001 10010 10100 11000 10100 10010 10001', L: '10000 10000 10000 10000 10000 10000 11111',
      M: '10001 11011 10101 10101 10001 10001 10001', N: '10001 11001 10101 10011 10001 10001 10001', O: '01110 10001 10001 10001 10001 10001 01110',
      P: '11110 10001 10001 11110 10000 10000 10000', Q: '01110 10001 10001 10001 10101 10010 01101', R: '11110 10001 10001 11110 10100 10010 10001',
      S: '01111 10000 10000 01110 00001 00001 11110', T: '11111 00100 00100 00100 00100 00100 00100', U: '10001 10001 10001 10001 10001 10001 01110',
      V: '10001 10001 10001 10001 10001 01010 00100', W: '10001 10001 10001 10101 10101 11011 10001', X: '10001 10001 01010 00100 01010 10001 10001',
      Y: '10001 10001 01010 00100 00100 00100 00100', Z: '11111 00001 00010 00100 01000 10000 11111',
      0: '01110 10001 10011 10101 11001 10001 01110', 1: '00100 01100 00100 00100 00100 00100 01110', 2: '01110 10001 00001 00010 00100 01000 11111',
      3: '11110 00001 00001 01110 00001 00001 11110', 4: '00010 00110 01010 10010 11111 00010 00010', 5: '11111 10000 11110 00001 00001 10001 01110',
      6: '00110 01000 10000 11110 10001 10001 01110', 7: '11111 00001 00010 00100 01000 01000 01000', 8: '01110 10001 10001 01110 10001 10001 01110',
      9: '01110 10001 10001 01111 00001 00010 01100', ' ': '00000 00000 00000 00000 00000 00000 00000' };
    const F3 = { A: '010 101 111 101 101', B: '110 101 110 101 110', C: '011 100 100 100 011', D: '110 101 101 101 110', E: '111 100 110 100 111',
      F: '111 100 110 100 100', G: '011 100 101 101 011', H: '101 101 111 101 101', I: '111 010 010 010 111', J: '001 001 001 101 010',
      K: '101 101 110 101 101', L: '100 100 100 100 111', M: '101 111 111 101 101', N: '110 101 101 101 101', O: '111 101 101 101 111',
      P: '110 101 110 100 100', Q: '111 101 101 111 001', R: '110 101 110 101 101', S: '011 100 010 001 110', T: '111 010 010 010 010',
      U: '101 101 101 101 111', V: '101 101 101 101 010', W: '101 101 111 111 101', X: '101 101 010 101 101', Y: '101 101 010 010 010',
      Z: '111 001 010 100 111', 0: '111 101 101 101 111', 1: '010 110 010 010 111', 2: '110 001 010 100 111', 3: '110 001 010 001 110',
      4: '101 101 111 001 001', 5: '111 100 110 001 110', 6: '011 100 111 101 111', 7: '111 001 010 010 010', 8: '111 101 111 101 111',
      9: '111 101 111 001 110', ' ': '000 000 000 000 000', '.': '000 000 000 000 010', '-': '000 000 111 000 000' };
    const glyph = (F, ch, x, y, c) => (F[ch] || F[' ']).split(' ').forEach((row, j) => { for (let i = 0; i < row.length; i++) if (row[i] === '1') P(x + i, y + j, c); });
    const T5 = (x, y, s, c, sp = 1) => { for (let k = 0; k < s.length; k++) glyph(F5, s[k], x + k * (5 + sp), y, c); };
    const T3 = (x, y, s, c) => { for (let k = 0; k < s.length; k++) glyph(F3, s[k], x + k * 4, y, c); };
    const VT5 = (x, y, s, c, sp = 1) => { for (let k = 0; k < s.length; k++) glyph(F5, s[k], x, y + k * (7 + sp), c); };
    // Petit dessin, une lettre par pixel : chiffres 0 à 9 pour les tons, I blanc, A ambre, R rouge, S vert moyen, g G z gris
    const CH = { 0: 0, 1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6, 7: 7, 8: 8, 9: 9, I: 10, A: AMB, R: RED, S: SAT, g: GR1, G: GR2, z: GR0 };
    const SPR = (x, y, rows, flip) => rows.forEach((row, j) => { for (let i = 0; i < row.length; i++) { const ch = row[flip ? row.length - 1 - i : i]; if (ch in CH) P(x + i, y + j, CH[ch]); } });

    const BASE = 290, SW = 296;                 // pied des immeubles et ligne où marchent les passants (avant le décalage du plan)
    const PL = nuit ? 1 : soir ? .85 : .3;      // part des fenêtres allumées selon l'heure
    const FEN = [AMB, AMB, 7, 7, 8, GR1, GR1, SAT, GR0];  // couleurs d'une fenêtre allumée : peu de tons très clairs, la ville doit rester plus sombre que la pièce

