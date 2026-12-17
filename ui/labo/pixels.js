  // ── Style pixels ── tout le labo sur une seule image basse définition (306 lignes), agrandie sans lissage.
  // Le quadrillage est fixe : la pièce est calculée une fois, seules les lumières et les cabines sont redessinées.
  const pxc = document.getElementById('lb-px'), HL = 306, PERS = 900, PRES = 500;   // lignes de l'image, distance de l'œil, bord de la pièce côté écran
  // Réduit le dessin d'une cabine à w x h cases : pour chaque case, la teinte la plus fréquente parmi 9 points (à égalité, celle du centre)
  // (W x H : la taille du dessin de départ, celle d'une cabine si rien n'est dit ; clair : le blanc compte plus, pour garder un visage lisible de loin)
  function reduire(g, w, h, W = CW, H = CH, clair = 0) {
    if (w === W && h === H) return g;
    const out = new Uint8Array(w * h), cnt = new Uint8Array(TEINTES.length);
    for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) {
      cnt.fill(0);
      let best = 0, max = 0;
      for (let k = 0; k < 9; k++) {
        const x = Math.min(W - 1, Math.floor((i + (k % 3 + .5) / 3) * W / w)), y = Math.min(H - 1, Math.floor((j + (Math.floor(k / 3) + .5) / 3) * H / h)), c = g[y * W + x], n = ++cnt[c] * (clair && c === WH ? clair : 1) + (k === 4 ? .5 : 0);
        if (n > max) { max = n; best = c; }
      }
      out[j * w + i] = best;
    }
    return out;
  }
  // Place d'une cabine sur l'image : coin haut gauche, largeur, hauteur (elle occupe toute la hauteur du mur, à sa profondeur)
  function placePixels(WL, cote, z) {
    const s = PERS / (PERS - z), h = Math.round(HL * s), w = Math.round(h * CW / CH), marge = .03 * HL;
    return { w, h, x: Math.round(cote === 'left' ? WL / 2 + (marge - WL / 2) * s : WL / 2 + (WL / 2 - marge) * s - w), y: Math.round(HL / 2 - HL / 2 * s) };
  }
  // La pièce vue de face, case par case. Ne dépend ni des couleurs ni du temps : c'est ce qui rend le quadrillage fixe.
  // mat : la matière (0 mur du fond et sol, 1 murs de côté et plafond, 2 et 3 les mêmes sur une ligne du quadrillage, 4 arête, 5 plinthe, 6 son dessus,
  // 10 + teinte pour ce qui est posé à plat au plafond et au sol).
  // voile : part du voile du fond. lav : lumière des rubans (à multiplier par --lk). cab : lumière des cabines. halo et ruban : les rubans de LED.
  function fondPixels(WL, places) {
    const n = WL * HL, U = HL / 1080, hw = WL / 2, hh = HL / 2, sb = PERS / (PERS + LONG - PRES), demi = hw / U;
    const face = new Uint8Array(n), iz = new Int16Array(n), ix = new Int16Array(n), iy = new Int16Array(n);
    const mat = new Uint8Array(n), voile = new Float32Array(n), lav = new Float32Array(n), cab = new Float32Array(n), halo = new Float32Array(n), ruban = new Uint8Array(n);
    const clamp = v => Math.min(1, Math.max(0, v));
    for (let py = 0; py < HL; py++) for (let px = 0; px < WL; px++) {
      const i = py * WL + px, dx = px + .5 - hw, dy = py + .5 - hh, nx = Math.abs(dx) / hw, ny = Math.abs(dy) / hh, m = Math.max(nx, ny), s = Math.max(m, sb);
      const f = m <= sb ? 0 : nx >= ny ? (dx < 0 ? 1 : 2) : (dy < 0 ? 3 : 4);            // fond, gauche, droite, plafond, sol
      const z = PERS - PERS / s, X = dx / s / U, Y = dy / s / U, v = (Y + 540) / 1080, d = (PRES - z) / LONG, mur = f < 3;
      face[i] = f; iz[i] = Math.floor((PRES - z) / 80); ix[i] = Math.floor((X + demi) / 80); iy[i] = Math.floor((Y + 540) / 80);
      const fo = f === 0 ? .7 : .8 * clamp((d - .3) / .7), bord = Math.min(X + demi, demi - X) / (2 * demi);
      mat[i] = f === 0 || f === 4 ? 0 : 1; voile[i] = fo;
      if (mur && v > 1 - 18 / 1080) { mat[i] = v <= 1 - 14 / 1080 ? 6 : 5; voile[i] = fo * .6; }
      lav[i] = f === 0 ? .26 * clamp(1 - v / .34) : f < 3 ? .2 * clamp(1 - v / .3) : f === 3 ? .22 * clamp(1 - bord / .15) : .1 * clamp(1 - bord / .22);
      if (mur && v >= 12 / 1080 && v < 20 / 1080) ruban[i] = 1;
      if (mur && v >= 20 / 1080 && v < 84 / 1080) halo[i] = .6 * (1 - (v - 20 / 1080) / (64 / 1080));
      const plat = f === 3 ? plafond(X, PRES - z, demi) : f === 4 ? sol(X, PRES - z, demi) : 0;      // tuyaux, rail, bandes, câbles
      if (plat) mat[i] = 10 + plat;
      if (f === 1 || f === 2 || f === 4) for (const c of places) {
        const pres = 1 - brume(c.z);
        if (f === 4) cab[i] += pres * clamp(1 - Math.hypot((X - (c.cote === 'left' ? 162 - demi : demi - 162)) / 227, (z - c.z) / 119) / .7);
        else if ((f === 1) === (c.cote === 'left')) cab[i] += pres * clamp(1 - Math.hypot((z - c.z) / 173, (v - .59) / .25) / .7);
      }
    }
    // Quadrillage : une ligne là où la case change entre deux pixels voisins. Arêtes : là où le mur change.
    for (let py = 0; py < HL; py++) for (let px = 0; px < WL; px++) {
      const i = py * WL + px, f = face[i], r = px + 1 < WL ? i + 1 : i, b = py + 1 < HL ? i + WL : i;
      if (face[r] !== f || face[b] !== f) { mat[i] = 4; voile[i] = Math.min(voile[i], .6); continue; }
      if (mat[i] > 1) continue;
      const pas = (a, j) => Math.abs(a[i] - a[j]) === 1;
      if (f === 0 ? pas(ix, r) || pas(iy, b) : f < 3 ? pas(iz, r) || pas(iy, b) : pas(iz, b) || pas(ix, r)) mat[i] += 2;
    }
    return { WL, mat, voile, lav, cab, halo, ruban };
  }
  // Les couleurs du style pixels pour un éclairage : celles des matières, et la petite palette où toute l'image est ramenée
  function couleursPixels(K, blanc) {
    const mix = (a, b, k) => a.map((v, i) => v + (b[i] - v) * k);
    const T = teintes(K.void, K.sig, K.ink, blanc);        // les teintes des cabines et du mobilier font partie de la palette
    const pal = [0, .05, .1, .16, .24, .34, .46, .6, .78, 1].map(t => mix(K.void, K.sig, t)).concat([K.sunken, K.screen, K.l2, K.l3, K.mm, K.ml, K.fog, mix(K.sig, K.ink, .6)], T.slice(1));
    if (blanc) pal.push(...[.08, .18, .3, .45, .62, .8].map(t => mix(K.screen, K.sig, t)), [255, 255, 255]);
    // Table : pour chaque couleur (5 bits par composante), la couleur de la palette la plus proche
    const table = new Uint8Array(32768);
    for (let c = 0; c < 32768; c++) {
      const r = (c >> 10) * 8 + 4, g = (c >> 5 & 31) * 8 + 4, b = (c & 31) * 8 + 4;
      let best = 0, dmin = Infinity;
      for (let k = 0; k < pal.length; k++) { const p = pal[k], dd = (r - p[0]) ** 2 + (g - p[1]) ** 2 + (b - p[2]) ** 2; if (dd < dmin) { dmin = dd; best = k; } }
      table[c] = best;
    }
    return { pal: pal.map(c => c.map(Math.round)), table, sig: K.sig, fog: K.fog, tramage: blanc ? 10 : 14,
      mat: [K.screen, K.sunken, mix(K.screen, K.l2, .7), mix(K.sunken, K.l2, .7), K.l3, K.mm, K.ml, K.void, K.void, K.void].concat(T.map(c => c || K.void)) };
  }
  // La pièce en couleurs (4 octets par case), pour un niveau de lumière donné : matière, voile, lumières, puis palette avec tramage
  function peindrePixels(geo, C, lk, pool, led) {
    const n = geo.mat.length, out = new Uint8ClampedArray(n * 4), WL = geo.WL, S = C.sig, F = C.fog, kc = .24 + .1 * lk;
    for (let i = 0; i < n; i++) {
      const m = C.mat[geo.mat[i]], fo = geo.voile[i], a = Math.min(1, (lk * geo.lav[i] + kc * geo.cab[i]) * pool), h = geo.halo[i] * led, r = geo.ruban[i] ? Math.min(1, led + .35) : 0;
      const tr = ((BAY4[((i / WL | 0) & 3) * 4 + (i % WL & 3)] + .5) / 16 - .5) * C.tramage;
      let idx = 0;
      for (let k = 0; k < 3; k++) {
        let v = m[k] + (F[k] - m[k]) * fo; v += (S[k] - v) * a; v += (S[k] - v) * h; v += (S[k] - v) * r;
        idx = idx << 5 | Math.min(31, Math.max(0, (v + tr) / 8 | 0));
      }
      const p = C.pal[C.table[idx]];
      out[i * 4] = p[0]; out[i * 4 + 1] = p[1]; out[i * 4 + 2] = p[2]; out[i * 4 + 3] = 255;
    }
    return out;
  }
  let pxGeo = null, pxCouleurs = null, pxImg = null, pxCle = '', cabPal = null, pxFog = null, pxMeubles = null;
  const pxFonds = new Map();                             // les pièces déjà peintes, par niveau de lumière (au plus 24 gardées)
  function dessinerPixels(cle, t, av) {
    const WL = Math.max(160, Math.min(1100, Math.round(HL * (window.innerWidth || 16) / (window.innerHeight || 9))));
    if (!pxGeo || pxGeo.WL !== WL) {
      pxGeo = fondPixels(WL, cabines); pxFonds.clear(); pxc.width = WL; pxc.height = HL; pxImg = null;
      // Les meubles ne bougent pas : chacun est tramé une fois à sa taille
      pxMeubles = meubles.map(m => { const d = MEUBLES[m.nom], e = m.echelle || 1, pl = placeMeuble(WL, m, d.w * e, d.h * e); return { m, d, z: m.z, k: m.voile ?? brume(m.z), pl, sp: tramer(d, pl.w, pl.h), pal: null }; });
      pxCle = '';
    }
    const css = getComputedStyle(root), hex = v => { const h = css.getPropertyValue(v).trim(); return [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)); };
    if (cle !== pxCle) {                                 // l'éclairage a changé : on relit les couleurs de la pièce
      const K = {}; for (const v of ['void', 'sunken', 'screen', 'l2', 'l3', 'sig', 'ink', 'ml', 'mm', 'fog']) K[v] = hex('--' + v);
      if (K.fog.some(Number.isNaN)) K.fog = K.void;
      pxCle = cle; pxCouleurs = couleursPixels(K, blanc); pxFonds.clear();
      cabPal = teintes(K.void, K.sig, K.ink, blanc);
      for (const c of cabines) c.pal = voiler(cabPal, K.fog, brume(c.z));
      for (const m of pxMeubles) m.pal = voiler(cabPal, K.fog, m.k);
      pxFog = K.fog;
    }
    const sn = naissanceA(t, WL);                          // un Phospho sort de son tube (naissance.js) ? La pièce s'assombrit
    const lk = blanc ? 2.2 : 1, pool = Math.round(lumPool * (sn ? sn.sombre : 1) * 12) / 12, led = Math.round(lumLed * 12) / 12, k = pool + '|' + led;
    let fond = pxFonds.get(k);
    if (!fond) { if (pxFonds.size >= 24) pxFonds.delete(pxFonds.keys().next().value); fond = peindrePixels(pxGeo, pxCouleurs, lk, pool, led); pxFonds.set(k, fond); }
    const ctx = pxc.getContext('2d');
    if (!pxImg) pxImg = ctx.createImageData(WL, HL);
    const d = pxImg.data;
    d.set(fond);
    // Tout ce qui est debout dans la pièce, de l'objet le plus lointain au plus proche : cabines, meubles, bras
    const debout = pxMeubles.slice();
    for (const [i, c] of cabines.entries()) { const pl = placePixels(WL, c.cote, c.z), g = sn && sn.tubes.get(i); debout.push({ z: c.z, pl, sp: reduire(g ? cabine(g.tube.p, t, g.tube.p >= 1 ? g.tube : null) : cabine(av(c), t), pl.w, pl.h), pal: c.pal }); }
    if (sn) {
      debout.push(...naissanceObjets(sn, WL)); camera(sn);
      const i = debout.findIndex(o => o.m && o.m.nom === 'tableau'), q = debout[i];        // le tableau roule sur le côté
      if (i >= 0) debout[i] = { ...q, pl: placeMeuble(WL, { ...q.m, x: q.m.x + 470 * sn.tableau }, q.d.w, q.d.h) };
    }
    const b = bras(t), bm = { ancre: 'centre', x: b.cote * b.ecart * (WL / 2 / (HL / 1080) - BRAS_MARGE) - BRAS_W / 2, z: b.z, haut: true }, bp = placeMeuble(WL, bm, BRAS_W, BRAS_H);
    const bs = tramer(brasBas(b.pose), bp.w, bp.h), bh = tramer(brasHaut, bp.w, bp.h);
    for (let i = 0; i < bs.length; i++) if (bh[i]) bs[i] = bh[i];
    debout.push({ z: b.z + 1, pl: bp, sp: bs, pal: voiler(cabPal, pxFog, brume(b.z)) });
    for (const o of debout.sort((p, q) => p.z - q.z)) {
      const pl = o.pl, sp = o.sp;
      for (let j = 0; j < pl.h; j++) { const y = pl.y + j; if (y < 0 || y >= HL) continue;
        for (let i = 0; i < pl.w; i++) { const x = pl.x + i, col = o.pal[sp[j * pl.w + i]]; if (!col || x < 0 || x >= WL) continue; const q = (y * WL + x) * 4; d[q] = col[0]; d[q + 1] = col[1]; d[q + 2] = col[2]; }
      }
    }
    ctx.putImageData(pxImg, 0, 0);
  }

