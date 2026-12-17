  // ── Naissance (15 décembre) ── un Phospho fini sort de son tube et quitte le labo par la porte du fond (touche N, style pixels).
  // Tout est calculé à partir de l'instant t de la scène (secondes) : sceneNaissance(t, demi) dit où il est, sa pose, le tube et la porte.
  // bonhomme(o) dessine une pose, avec les mêmes teintes que le Phospho des tubes : BW x BH cases, les pieds sur la dernière ligne.
  const BW = 56, BH = 74, TUBE = 8;                      // TUBE : la cabine qui s'ouvre (la première du mur de droite, bien visible)
  function bonhomme(o = {}) {
    const g = new Uint8Array(BW * BH), ox = 13, oy = BH - 50, vue = o.vue || 'face', miroir = vue === 'cote' && o.sens < 0;
    const acc = Math.round(o.acc || 0), pen = o.penche || 0, bob = Math.round(o.bob || 0), pied = o.pied || [0, 0];
    const put = (x, y, c) => { x = Math.round(x); y = Math.round(y); if (miroir) x = BW - 1 - x; if (x >= 0 && x < BW && y >= 0 && y < BH) g[y * BW + x] = c; };
    const rect = (x, y, w, h, c) => { for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) put(ox + x + i, oy + y + j, c); };
    const trait = (x0, y0, x1, y1, w, h, c, bout) => {   // un membre : une file de petits blocs, le bout (gant) dans une autre teinte
      const n = Math.max(1, Math.round(Math.hypot(x1 - x0, y1 - y0)));
      for (let k = 0; k <= n; k++) rect(Math.round(x0 + (x1 - x0) * k / n - w / 2), Math.round(y0 + (y1 - y0) * k / n - h / 2), w, h, bout && k > n - 3 ? bout : c);
    };
    const H = acc - bob;                                   // de combien descend le haut du corps
    const chaussure = (x, y, w) => { rect(x, y, w, 2, F1); rect(x, y + 2, w, 1, WH); };
    if (vue === 'cote') {
      const p = o.pas || 0, amp = o.course ? 9 : 6, jambe = (s, c) => {
        const dx = Math.sin(p + s) * amp, leve = Math.max(0, Math.cos(p + s)) * (o.course ? 7 : 4) * (o.pas == null ? 0 : 1);
        trait(15, 42 + H, 15 + dx, 45 - leve, 5, 3, c); chaussure(Math.round(12 + dx), Math.round(47 - leve), 7);
      };
      jambe(Math.PI, M3); jambe(0, F1);
      rect(10, 28 + H, 11, 12, F2); rect(10, 40 + H, 11, 1, F1); rect(8, 28 + H, 4, 4, G3); rect(17, 34 + H, 4, 1, G3); rect(13, 25 + H, 4, 3, F1);
      const m = o.main || [15 - Math.sin(p) * (o.pas == null ? 0 : amp), o.course ? 36 : 40];
      trait(15, 31 + H, m[0], m[1] + H, 6, 3, K); trait(15, 31 + H, m[0], m[1] + H, 4, 3, F2, F1);
      const T = H + Math.round(o.tete || 0);
      for (let y = 3; y < 26; y++) { const r = y < 4 || y > 24 ? 2 : y < 5 || y > 23 ? 1 : 0; rect(12 + r, y + T, 16 - r * 2, 1, F1); }
      for (let y = 6; y < 23; y++) { const r = Math.max(0, Math.abs(y - 14.5) - 5) * .6; rect(Math.round(3 + r), y + T, Math.round(10 - r), 1, M3); }
      for (let y = 9; y < 20; y += 3) rect(5, y + T, 5, 1, K);
      rect(13, 4 + T, 13, 1, F2); rect(21, 6 + T, 7, 15, K); rect(14, 22 + T, 4, 2, F2); rect(22, 22 + T, 3, 2, LU);
      put(ox + 9, oy + 1 + T, F1); put(ox + 8, oy + T, F1); put(ox + 7, oy - 1 + T, LU);
      if (o.yeux === 'rond') rect(23, 9 + T, 4, 5, WH); else if (o.yeux === 'ferme') rect(23, 12 + T, 4, 1, WH); else rect(24, 10 + T, 3, 3, WH);
      rect(24, (o.yeux === 'rond' ? 17 : 16) + T, o.yeux === 'rond' ? 2 : 4, o.yeux === 'rond' ? 2 : 1, WH);
    } else {
      const dos = vue === 'dos', ec = acc > 3 ? 2 : 0;
      for (const i of [0, 1]) { const b = Math.round(47 - pied[i]), x = i ? 16 + ec : 9 - ec; rect(x, 41 + H, 5, Math.max(1, b - 41 - H), F1); chaussure(i ? 16 + ec : 8 - ec, b, 6); if (!dos) put(ox + (i ? 20 + ec : 9 - ec), oy + b, LU); }
      rect(8, 28 + H, 14, 1, F2); rect(7, 29 + H, 16, 11, F2); rect(8, 40 + H, 14, 1, F1);
      if (dos) { rect(9, 28 + H, 12, 4, G3); rect(11, 32 + H, 8, 1, G3); }
      else { rect(12, 30 + H, 1, 4, WH); rect(17, 30 + H, 1, 4, WH); rect(10, 35 + H, 10, 1, G3); rect(10, 36 + H, 1, 4, G3); rect(19, 36 + H, 1, 4, G3); }
      rect(13, 26 + H, 4, 3, F1);
      const mains = o.mains || [[4, 40], [26, 40]], devant = !!o.devant;
      const bras = i => { if (devant) trait(i ? 26 : 4, 30.5 + H, mains[i][0], mains[i][1] + H, 6, 5, K); trait(i ? 26 : 4, 30.5 + H, mains[i][0], mains[i][1] + H, 4, 3, F2, F1); };
      if (!devant) { bras(0); bras(1); }
      const T = H + Math.round(o.tete || 0), cx = y => Math.round(pen * (26 - y) / 26);
      for (let y = 0; y < 26; y++) for (let x = 0; x < 30; x++) {
        const ch = PHOSPHO[y][x]; if (ch === '.') continue;
        put(ox + x + cx(y), oy + y + T, dos ? (ch === 'a' && y > 4 ? F1 : ch === 'a' ? LU : ch === 'm' && y > 4 ? F1 : ch === 'm' ? F2 : F1) : ch === 'k' ? F1 : ch === 'm' ? F2 : ch === 'a' ? (o.yeux === 'eteint' ? F2 : LU) : K);
      }
      const r2 = (x, y, w, h, c) => { for (let j = 0; j < h; j++) rect(x + cx(y + j), y + j + T, w, 1, c); };
      if (dos) { r2(6, 8, 18, 13, M3); r2(7, 7, 16, 1, M3); for (let y = 10; y < 19; y += 3) r2(10, y, 10, 1, K); r2(20, 18, 2, 2, LU); }
      else {
        const [dx, dy] = (o.regard || [0, 0]).map(Math.round), E = o.yeux || 'ouvert';
        if (E === 'neige') { const k = Math.floor((o.t || 0) * 16); for (let y = 7; y < 20; y++) for (let x = 6; x < 24; x++) if ((x * 7 + y * 13 + k * 5 + (x * y + k) % 5) % 4 === 0) r2(x, y, 1, 1, (x + y + k) % 3 ? G3 : WH); }
        else if (E === 'ferme') { r2(8, 12, 5, 1, WH); r2(17, 12, 5, 1, WH); }
        else if (E === 'content') for (const x of [8, 17]) { r2(x, 12, 1, 1, WH); r2(x + 1, 11, 1, 1, WH); r2(x + 2, 10, 1, 1, WH); r2(x + 3, 11, 1, 1, WH); r2(x + 4, 12, 1, 1, WH); }
        else if (E === 'rond') for (const x of [8, 17]) { r2(x + dx, 9 + dy, 5, 5, WH); r2(x + 2 + dx, 11 + dy, 1, 1, K); }
        else if (E === 'ouvert') { r2(9 + dx, 10 + dy, 3, 3, WH); r2(18 + dx, 10 + dy, 3, 3, WH); }
        const B = o.bouche || (E === 'eteint' || E === 'neige' ? '' : 'sourire');
        if (B === 'sourire') { r2(11 + dx, 15 + dy, 1, 1, WH); r2(18 + dx, 15 + dy, 1, 1, WH); r2(12 + dx, 16 + dy, 6, 1, WH); }
        else if (B === 'rire') { r2(11, 15, 8, 1, WH); r2(12, 16, 6, 2, WH); }
        else if (B === 'trait') r2(12 + dx, 16 + dy, 6, 1, WH);
        else if (B === 'o') { r2(13 + dx, 15 + dy, 4, 3, WH); r2(14 + dx, 16 + dy, 2, 1, K); }
      }
      if (devant) { bras(0); bras(1); }
    }
    if (o.hab && PARURES[o.hab]) {                          // ce qui le distingue (fondateurs.js)
      const T = H + Math.round(o.tete || 0), cx = y => vue === 'cote' ? 0 : Math.round(pen * (26 - y) / 26);
      const main = vue === 'cote' ? (o.main || [15 - Math.sin(o.pas || 0) * (o.pas == null ? 0 : o.course ? 9 : 6), o.course ? 36 : 40]) : (o.mains || [[4, 40], [26, 40]])[1];
      PARURES[o.hab]({ vue, chat: o.chat, allure: o.allure || 0, R: (x, y, w, h, c) => rect(Math.round(vue === 'cote' ? 10 + (x - 7) * .7 : x), Math.round(y + H), vue === 'cote' ? Math.max(1, Math.round(w * .7)) : w, h, c), S: (x, y, w, h, c) => rect(x, y, w, h, c),
        T: (x, y, w, h, c) => { for (let j = 0; j < h; j++) rect(x + cx(y + j), y + j + T, w, 1, c); }, M: (x, y, w, h, c) => rect(Math.round(main[0] + x), Math.round(main[1] + H + y), w, h, c) });
    }
    if (o.bulle) { const b = miroir ? 14 : 15; rect(b - 2, -24, 8, 18, K); rect(b - 1, -23, 6, 10, WH); rect(b - 1, -11, 6, 4, WH); }
    return g;
  }

  // Dans le labo blanc, un trait sombre autour de lui : son sweat blanc se perdait sur le sol blanc
  function cerner(g) {
    const out = g.slice();
    for (let y = 0; y < BH; y++) for (let x = 0; x < BW; x++) { const i = y * BW + x; if (!g[i] && ((x && g[i - 1]) || (x < BW - 1 && g[i + 1]) || (y && g[i - BW]) || (y < BH - 1 && g[i + BW]))) out[i] = K; }
    return out;
  }

  // Le faire marcher le long d'un chemin : sa place après d, et la pose qui va avec (de côté s'il traverse, de dos s'il s'éloigne)
  function marcheSur(s, pts, d, l, course) {
    const p = surChemin(pts, d), a = d / l * Math.PI;
    s.X = p.X; s.z = p.z;
    if (Math.abs(p.dx) > Math.abs(p.dz)) s.pose = { vue: 'cote', sens: Math.sign(p.dx), pas: a, course, bob: Math.abs(Math.cos(a)) * 1.6 };
    else { const b = Math.sin(a), h = course ? 8 : 5; s.pose = { vue: 'dos', pied: [Math.max(0, b) * h, Math.max(0, -b) * h], bob: Math.abs(b) * 1.6, penche: b * 1.5, mains: course ? [[1, 34 + b * 6], [29, 34 - b * 6]] : [[3, 39 + b * 3], [27, 39 - b * 3]] }; }
    s.pose.allure = a;
  }

  // Le programme de la scène : les étapes et leur début, en secondes
  const N = { vide: 1.4, verre: 3.6, eveil: 4.9, vacille: 6.7, accroupi: 8.2, saut: 8.55, sol: 9.2, mains: 9.9, marche: 12 };
  const CHEMIN_N = demi => [[demi - 265, -45], [70, -170], [60, -640], [340, -1120]], ELAN_N = [[340, -1120], [400, -1400]], SORTIE_N = [[400, -1400], [490, -2900], [490, -3075]];
  const doux = v => { v = Math.min(1, Math.max(0, v)); return v * v * (3 - 2 * v); };
  // Avancer de d le long d'un chemin : la place, et la direction du moment
  function surChemin(pts, d) {
    for (let i = 1; i < pts.length; i++) {
      const dx = pts[i][0] - pts[i - 1][0], dz = pts[i][1] - pts[i - 1][1], l = Math.hypot(dx, dz);
      if (d <= l || i === pts.length - 1) { const k = Math.min(1, d / l); return { X: pts[i - 1][0] + dx * k, z: pts[i - 1][1] + dz * k, dx, dz, fini: d >= l && i === pts.length - 1 }; }
      d -= l;
    }
  }
  const longueur = pts => pts.slice(1).reduce((s, p, i) => s + Math.hypot(p[0] - pts[i][0], p[1] - pts[i][1]), 0);
  const CASE = 1080 / CH;                                // une case du dessin d'une cabine, en unités de la pièce
  // Ce qui se passe à l'instant t. demi : la demi-largeur de la pièce. Rend null quand la scène est finie.
  // tableau : il roule sur le côté (1) pour dégager la porte. zoom : la caméra avance vers la porte (1) quand il s'en va.
  // tube : niveau du liquide (1 plein), verre (0 fermé, 1 levé), pied (rangée des pieds dans le dessin de la cabine, si Phospho est dedans).
  function sceneNaissance(t, demi) {
    const L1 = longueur(CHEMIN_N(demi)), L2 = longueur(ELAN_N), L3 = longueur(SORTIE_N), V1 = 320, V2 = 640;
    const tArret = N.marche + L1 / V1 + .35, tCourse = tArret + 2.7, tSigne = tCourse + L2 / V2, tPorte = tSigne + 2.2, tSorti = tPorte + L3 / V2, tFin = tSorti + 1.5;
    if (t >= tFin) return null;
    const s = { t, sombre: 1 - .5 * doux(t / 1.2) * (1 - doux((t - tSorti) / 1.2)), porte: doux((t - tSigne - .2) / 1) * (1 - doux((t - tFin + .9) / .8)),
      tableau: doux((t - N.marche) / 2.2) * (1 - doux((t - tFin + 1.6) / 1.5)), zoom: doux((t - tCourse) / 2.4) * (1 - doux((t - tFin + .9) / .8)),
      tube: { niveau: 1 - doux((t - N.vide) / 2), verre: doux((t - N.verre) / 1.1) * (1 - doux((t - N.marche - 2) / 1.4)), finir: Math.min(1, t / 1.2), alerte: t > N.vide && t < N.eveil }, pose: null, dans: false, X: 0, Y: 0, z: 0, signe: tSigne, fin: tFin };
    if (t < N.saut) {                                      // dans le tube
      s.dans = true;
      const bas = 218, chute = doux((t - N.vide - .3) / 1.6);
      s.tube.pied = Math.round(194 + (bas - 194) * chute + (t < N.vide ? Math.sin(t * 2) : 0));
      const pose = s.pose = { yeux: 'eteint', tete: t < N.eveil ? 2 * chute : 0, acc: chute > .95 && t < N.vide + 2.2 ? 3 : 0 };
      if (t >= N.eveil) { const e = t - N.eveil; pose.yeux = e < .45 ? 'neige' : e < .65 ? 'ferme' : e < 1 ? 'ouvert' : e < 1.15 ? 'ferme' : 'rond'; pose.t = t; pose.bouche = e < .65 ? '' : e > 1.15 ? 'o' : 'trait'; if (e > 1.15) pose.regard = [Math.round(Math.sin((e - 1.15) * 9) * 2), 0]; }
      if (t >= N.vacille) { const e = t - N.vacille, v = Math.sin(e * 8) * (1 - e / 1.8); pose.yeux = 'rond'; pose.regard = [Math.round(v * 2), 0]; pose.penche = v * 5; pose.mains = [[-5, 34 - v * 5], [35, 34 + v * 5]]; pose.pied = [Math.max(0, v * 4), Math.max(0, -v * 4)]; pose.bouche = 'o'; }
      if (t >= N.accroupi) s.pose = { yeux: 'ouvert', acc: 6, mains: [[-1, 41], [31, 41]], bouche: 'trait', regard: [-1, 2] };
      return s;
    }
    const [atX, atZ] = CHEMIN_N(demi)[0];
    if (t < N.sol) {                                       // le saut : du fond du tube jusqu'au sol, devant
      const k = (t - N.saut) / (N.sol - N.saut), x0 = demi - 158;
      s.X = x0 + (atX - x0) * k; s.z = -98 + (atZ + 98) * k; s.Y = (CH - 219) * CASE * (1 - k) + 260 * k * (1 - k);
      s.pose = { yeux: 'rond', bouche: 'o', mains: [[-4, 20], [34, 20]], pied: [4, 2], bob: 1 };
      return s;
    }
    if (t < N.marche) {                                    // au sol : il amortit, regarde ses mains, puis il est content
      s.X = atX; s.z = atZ;
      const e = t - N.sol, m = t - N.mains;
      if (m < 0) s.pose = { yeux: e < .3 ? 'ferme' : 'ouvert', bouche: 'trait', acc: e < .35 ? 7 : 7 * (1 - doux((e - .35) / .3)), mains: [[-1, 41], [31, 41]] };
      else if (m < 1.3) { const q = Math.floor(m * 5) % 2; s.pose = { yeux: 'rond', bouche: 'o', regard: [m < .65 ? -2 : 2, 2], tete: 1, devant: true, mains: [[10, 33 + q], [20, 33 + 1 - q]] }; }
      else { const h = Math.abs(Math.sin((m - 1.3) * 7.8)); s.Y = h * 46; s.pose = { yeux: 'content', bouche: 'rire', mains: [[-3, 19], [33, 19]], pied: [h * 2, h * 2] }; }
      return s;
    }
    const marcher = (pts, d, l, course) => marcheSur(s, pts, d, l, course);
    if (t < tArret) {                                      // ses premiers pas, puis l'allée
      const d = (t - N.marche) * V1; marcher(CHEMIN_N(demi), Math.min(d, L1), 62, false);
      if (d >= L1) s.pose = { vue: 'cote', sens: -1 };
      return s;
    }
    if (t < tCourse) {                                     // devant la table de montage : un Phospho en pièces détachées
      const e = t - tArret; [s.X, s.z] = ELAN_N[0];
      if (e < 1) s.pose = { vue: 'cote', sens: -1, tete: 1 };
      else if (e < 1.9) { s.Y = e < 1.3 ? Math.sin((e - 1) / .3 * Math.PI) * 50 : 0; s.pose = { vue: 'cote', sens: -1, yeux: 'rond', bulle: true, main: [22, 22] }; }
      else s.pose = { yeux: 'rond', bouche: 'o', regard: [Math.sin(e * 16) > 0 ? 2 : -2, 0], mains: [[1, 24], [29, 24]], devant: true };
      return s;
    }
    if (t < tSigne) { marcher(ELAN_N, (t - tCourse) * V2, 105, true); return s; }
    if (t < tPorte) {                                      // la porte s'ouvre : il se retourne et fait un dernier signe
      const e = t - tSigne; [s.X, s.z] = SORTIE_N[0];
      s.pose = e < .6 ? { vue: 'dos' } : { yeux: 'content', bouche: 'rire', mains: [[4, 40], [34 + Math.sin(e * 14) * 5, 14]] };
      return s;
    }
    if (t < tSorti) marcher(SORTIE_N, (t - tPorte) * V2, 105, true);      // et il file vers la ville
    return s;
  }

  // La vapeur qui sort du tube quand le verre se lève, et la poussière de l'atterrissage : des bulles floues, tramées
  const VW = 150, VH = 70;
  function vapeur(age, duree, force, graine) {
    const g = new Uint8Array(VW * VH); if (age < 0 || age > duree) return g;
    const b = [];
    for (let k = 0; k < 14; k++) { const r = n => ((Math.sin((k + 1) * n + graine) * 43758.5) % 1 + 1) % 1, a = age - r(12.9) * duree * .35; if (a < 0) continue;
      const v = a / (duree * .65); if (v > 1) continue; b.push([VW / 2 + (r(78.2) - .5) * 2 * (14 + 60 * Math.sqrt(v)), VH - 5 - r(37.7) * 34 * v, (5 + 9 * v) * force, (1 - v) * .95]); }
    for (let y = 0; y < VH; y++) for (let x = 0; x < VW; x++) { let d = 0; for (const [bx, by, r, f] of b) d = Math.max(d, f * (1 - ((x - bx) ** 2 + ((y - by) * 1.3) ** 2) / (r * r))); if (d > (BAY4[(y & 3) * 4 + (x & 3)] + .5) / 16) g[y * VW + x] = d > .55 ? WH : F2; }
    return g;
  }
  // La ville derrière la porte : un ciel clair, des tours, des fenêtres (w x h cases, ouverte de bas en haut selon p)
  function porteOuverte(w, h, p) {
    const g = new Uint8Array(w * h), haut = Math.round(h * (1 - p));
    for (let y = haut; y < h; y++) for (let x = 1; x < w - 1; x++) {
      const t = [.5, .34, .62, .3, .7, .4, .56][Math.floor(x / w * 7)], tour = y > h * (1 - t) && y < h - 3, v = y / h * 1.5, b = (BAY4[(y & 3) * 4 + (x & 3)] + .5) / 16;
      g[y * w + x] = tour ? (x % 2 && y % 3 === 1 && (x * 5 + y * 3) % 7 < 4 ? WH : M1) : y >= h - 3 ? WH : v < .5 ? (b < v * 2 ? F2 : F1) : v < 1 ? (b < v * 2 - 1 ? LU : F2) : b < v - 1 ? WH : LU;
    }
    for (let x = 0; x < w; x++) if (haut < h && haut > 0) g[haut * w + x] = K;
    return g;
  }

  // La scène en cours. acteurs : qui sort, de quelle cabine, à quel instant (t0, en secondes depuis le début). Le premier fait la
  // grande scène (grand), les autres le départ rapide. debut : l'instant du début. retour : revenir au style normal à la fin.
  let nais = null;
  let fondateurs = null;                                 // la liste du serveur (null : pas encore lue, ou serveur absent)
  const demiPiece = WL => WL / 2 / (HL / 1080);
  function lireFondateurs() {
    if (typeof fetch !== 'function') return;
    fetch('/api/habitants').then(r => r.ok ? r.json() : null).then(d => { if (d && Array.isArray(d.fondateurs) && d.fondateurs.length) fondateurs = d.fondateurs; }).catch(() => {});
  }
  // Qui va naître : ceux qui sont encore dans leur tube ; tout le monde est né (ou pas de liste) : on revoit la scène, sans rien noter
  function distribution(liste) {
    const reste = (liste || []).filter(f => !f.ne && PARURES[f.id]), revoir = !reste.length, gens = revoir ? (liste || []).filter(f => PARURES[f.id]) : reste;
    if (!gens.length) return { acteurs: [{ grand: true, cabine: TUBE, t0: 0 }], revoir: true };
    const grand = gens[0].id === liste[0].id, acteurs = [], fin = grand ? sceneNaissance(0, 960).fin + 1 : 0;
    gens.forEach((qui, i) => {
      if (grand && !i) acteurs.push({ qui, grand: true, cabine: TUBE, t0: 0 });
      else { const k = grand ? i - 1 : i; acteurs.push({ qui, cabine: TUBES_DEPART[k % TUBES_DEPART.length], t0: fin + k * ENTRE }); }
    });
    return { acteurs, revoir };
  }
  // L'état de toute la scène à l'instant t : les acteurs présents, les tubes ouverts, la pièce (lumière, porte, tableau, caméra)
  function etatScene(t, demi, acteurs) {
    const out = { t, gens: [], tubes: new Map(), sombre: 1, porte: 0, tableau: 0, zoom: 0, fin: false };
    const departs = acteurs.filter(a => !a.grand), duree = a => dureeDepart(demi, rangees()[a.cabine].cote, rangees()[a.cabine].z, a.qui && a.qui.id);
    let dernier = 0;
    for (const a of acteurs) {
      const hab = a.qui && a.qui.id, c = rangees()[a.cabine], e = t - a.t0;
      const s = a.grand ? sceneNaissance(e, demi) : sceneDepart(e, demi, c.cote, c.z, hab);
      dernier = Math.max(dernier, a.t0 + (a.grand ? sceneNaissance(0, demi).fin : duree(a)));
      if (!s) continue;
      if (a.grand) { out.sombre = s.sombre; out.porte = s.porte; out.tableau = s.tableau; out.zoom = s.zoom; }
      if (s.pose) { s.pose.hab = hab; s.pose.chat = !s.dans && s.Y === 0; }
      s.acteur = a; out.gens.push(s); out.tubes.set(a.cabine, s);
    }
    if (departs.length) {                                  // pendant le grand départ : la porte reste ouverte, le tableau rangé
      const t1 = departs[0].t0, t2 = Math.max(...departs.map(a => a.t0 + duree(a))), dans = (a, b, l) => doux((t - a) / l) * (1 - doux((t - b) / l));
      out.porte = Math.max(out.porte, dans(t1 + 3, t2 + .2, .9)); out.tableau = Math.max(out.tableau, dans(t1, t2 - .5, 1.5)); out.sombre = Math.min(out.sombre, 1 - .4 * dans(t1 - .5, t2, 1));
      const d = departs[departs.length - 1];               // la caméra suit le dernier jusqu'à la porte
      if (departs.length > 1) out.zoom = Math.max(out.zoom, dans(d.t0 + D.marche + 1.5, t2 + .5, 1.6));
      dernier = t2 + 2.4;
    }
    out.fin = t >= dernier;
    return out;
  }
  function naissanceA(t, WL) {
    if (!nais) return null;
    if (nais.debut == null) nais.debut = t;
    const s = etatScene(t - nais.debut, demiPiece(WL), nais.acteurs);
    if (s.fin) { finNaissance(t); return null; }
    let dit = null;
    for (const g of s.gens) {
      const a = g.acteur, c = cabines[a.cabine];
      if (a.p0 == null) a.p0 = avancee(t, c.decalage);
      g.tube.p = a.p0 + (1 - a.p0) * g.tube.finir;
      if (g.dans && g.tube.p >= 1) g.tube.corps = blanc ? cerner(bonhomme(g.pose)) : bonhomme(g.pose);
      const eveil = a.grand ? N.mains : D.saut, naissance = a.grand ? N.saut : D.saut;
      if (g.t >= eveil && g.t < (a.grand ? eveil + 7 : eveil + (a === nais.acteurs[nais.acteurs.length - 1] ? 6 : ENTRE))) dit = a.qui;
      if (g.t >= naissance && !a.ne) { a.ne = true; noterNaissance(a.qui); }
      if (a.grand) for (const [quand, visage, pose] of [[N.saut, 'surpris', 'sursaut'], [N.mains + 1.3, 'etoiles', 'fete'], [g.signe + .6, 'content', 'salut']])
        if (g.t >= quand && nais.vu < quand) { nais.vu = quand; reagir(visage, pose); }       // le grand Phospho regarde naître le petit
      if (!a.grand && g.t >= D.sol && !a.salue) { a.salue = true; a.qui.id === 'edmond' ? reagir('surpris', 'menton') : reagir('content', 'salut'); }
    }
    for (const a of nais.acteurs) if (a.p0 != null && !a.vide && !s.tubes.has(a.cabine)) { a.vide = true; cabines[a.cabine].decalage = -t; }      // parti : un nouveau Phospho commence dans son tube
    presenter(dit);
    return s;
  }
  const reagir = (visage, pose) => { try { window.phospho.react(visage, pose, 2600); } catch (_) {} };
  // Il existe maintenant pour de bon : le serveur garde sa date (habitants.json)
  function noterNaissance(qui) {
    if (!qui || nais.revoir) return;
    qui.ne = Date.now() / 1000;
    if (typeof fetch === 'function') fetch('/api/habitants/nes', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: qui.id }) }).catch(() => {});
  }
  // Son nom en bas de l'écran, son métier, et ce qu'il ou elle veut
  const carton = document.getElementById('lb-nom');
  let presente = null;
  function presenter(qui) {
    if (qui === presente) return;
    presente = qui; carton.hidden = !qui;
    if (qui) { carton.children[0].textContent = qui.nom; carton.children[1].textContent = qui.metier; carton.children[2].textContent = 'Veut ' + qui.veut; }
  }
  // Tout ce qui s'ajoute à la pièce : lui, son ombre, la vapeur, la porte. Même forme que les meubles (z, place, dessin, couleurs).
  function naissanceObjets(s, WL) {
    const out = [], U = HL / 1080, poser = (g, w, h, X, Y, z, v, devant, clair) => {      // X : milieu, Y : hauteur du bas au-dessus du sol
      const e = PERS / (PERS - z), k = HL * e / CH, pw = Math.max(1, Math.round(w * k)), ph = Math.max(1, Math.round(h * k));
      out.push({ z: z + (devant || 0), pl: { w: pw, h: ph, x: Math.round(WL / 2 + X * U * e - pw / 2), y: Math.round(HL / 2 + (540 - Y) * U * e) - ph }, sp: reduire(g, pw, ph, w, h, clair), pal: voiler(cabPal, pxFog, v) });
    };
    for (const g of s.gens) {                              // la vapeur de chaque tube qui s'ouvre, la poussière de chaque atterrissage
      const c = cabines[g.acteur.cabine], xc = (c.cote === 'left' ? -1 : 1) * (demiPiece(WL) - 158), P = g.acteur.grand ? N : D, dv = g.acteur.grand ? 3.4 : 1.8, k = brume(c.z);
      if (g.t > P.verre && g.t < P.verre + dv) poser(vapeur(g.t - P.verre, dv, 1, 1 + g.acteur.cabine), VW, VH, xc, 50 * CASE, c.z, k, 50);
      if (g.t > P.sol && g.t < P.sol + .9) poser(vapeur(g.t - P.sol, .9, .55, 4), VW, VH, g.X, -8, g.z, k, 1);
    }
    if (s.porte > 0) {
      const m = meubles.find(q => q.nom === 'porte'), pl = placeMeuble(WL, { ...m, x: m.x + 22 }, 276, 638), sol = { w: pl.w * 4, h: 16 };
      out.push({ z: m.z + 1, pl, sp: porteOuverte(pl.w, pl.h, s.porte), pal: voiler(cabPal, pxFog, .05) });
      const g = new Uint8Array(sol.w * sol.h);             // sa lumière s'étale sur le sol
      for (let y = 0; y < sol.h; y++) for (let x = 0; x < sol.w; x++) { const d = Math.abs(x - sol.w / 2) / (pl.w * (.5 + y / sol.h * 1.3)); if (d < 1 && s.porte * (1 - y / sol.h) * (1.1 - d * .6) > (BAY4[(y & 3) * 4 + (x & 3)] + .5) / 16) g[y * sol.w + x] = y < 5 ? F2 : F1; }
      out.push({ z: m.z + 2, pl: { ...sol, x: Math.round(pl.x + pl.w / 2 - sol.w / 2), y: pl.y + pl.h - 1 }, sp: g, pal: voiler(cabPal, pxFog, .1) });
    }
    for (const g of s.gens) if (!g.dans && g.pose) {
      const o = new Uint8Array(30 * 6); for (let y = 0; y < 6; y++) for (let x = 0; x < 30; x++) if (((x - 14.5) / 15) ** 2 + ((y - 2.5) / 3) ** 2 < 1 && (g.Y < 20 || (x + y) % 2)) o[y * 30 + x] = K;
      poser(o, 30, 6, g.X, -10, g.z, 0, -1);
      poser(blanc ? cerner(bonhomme(g.pose)) : bonhomme(g.pose), BW, BH, g.X, g.Y, g.z, Math.max(0, brume(g.z) - .5), 0, 1.5);          // un peu moins voilé que les murs : on le suit des yeux jusqu'au bout
    }
    return out;
  }
  // Lancer la scène (labo ouvert). En style normal, le labo passe en pixels le temps de la scène.
  function naitre() {
    if (!open || busy || nais || still.matches) return false;
    const retour = !pixels;
    nais = { debut: null, ...distribution(fondateurs), retour: false, vu: 0 };
    if (retour) { setPixels(true); if (nais) nais.retour = true; }
    naisBtn.classList.toggle('lb-sel', true); rythmeDessin(); drawCabines();
    return true;
  }
  // La caméra avance vers la porte : l'image est seulement agrandie autour d'elle (transform, rien à redessiner)
  function camera(s) {
    const z = s ? s.zoom : 0;
    pxc.style.transformOrigin = '63% 58%'; pxc.style.transform = z > 0 ? `scale(${(1 + z * 1.6).toFixed(3)})` : '';
  }
  function finNaissance(t) {
    if (!nais) return;
    camera(null);
    const n = nais; nais = null;
    presenter(null);
    for (const a of n.acteurs) if (a.p0 != null && !a.vide) cabines[a.cabine].decalage = -(t ?? performance.now() / 1000);      // tube vide : un nouveau Phospho commence
    naisBtn.classList.toggle('lb-sel', false); rythmeDessin();
    if (n.retour) setPixels(false);
  }
