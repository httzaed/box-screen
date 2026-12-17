  // ── Skip, le copain de Phospho (17 décembre, demande de Hedi) : un grand robot gris debout entre le rideau et la cheminée ──
  // Deux planches d'images en gris (dossier skip/, GET /skip/<nom>.webp), calculées en 3D depuis l'œil exact de la pièce :
  // corps.webp (le corps, puis l'auréole) et tete.webp (la tête sous 14 angles x 4 hauteurs). Chaque image est en couches :
  // métal, reflets de la pièce, feu de la cheminée, lumières, forme. Ici on leur donne la couleur du dashboard (--sig).
  // Huit toiles posées l'une sur l'autre ; ensuite seule l'opacité bouge, sauf la tête (quand il la tourne) et l'auréole :
  // auréole, ses 4 traits (ils tournent), lui avec peu de feu, lui avec le feu fort (son opacité vacille en CSS), sa silhouette noire (le coup de noir),
  // le halo autour de ses lumières, ses lumières (le cœur bat), ses yeux. Son éclairage se règle dans SK_ECLAIRAGE.
  // Ce qu'il fait : il suit Phospho des yeux (même quand on le déplace), jette parfois un œil ailleurs, son cœur bat avec les
  // basses, son auréole fait un tour par morceau. Clic : morceau suivant (POST /api/skip/suivant).
  // Les 4 traits autour de l'auréole tournent, il respire, tape du pied, fait coucou : skip_mouv.js. Il danse : skip_danse.js.
  // Il monte aussi la garde avec Windows Defender : skip_garde.js, juste après.
  const SKIP = { l: 405, h: 746.8, bas: -13.5, x: 174, z: -470, yeux: 606, ech: 1.043,
    corps: { x: 0, y: 164, l: 422, h: 615 }, tete: { x: 141, y: 61, l: 150, h: 174 }, aur: { x: 75, y: 0, l: 272, h: 268 },
    cols: 14, rangs: 4, y0: -75, pasY: 7.5, p0: .02, pasP: .13, couches: ['metal', 'piece', 'feu', 'lum', 'forme'], max: 3 };
  // Le cercle de lumière de l'auréole, dans sa toile : centre, puis les deux demi-axes (vus de biais).
  const SKIP_ANNEAU = { x: 128.2, y: 124.9, ux: 88.02, uy: .11, vx: 0, vy: -78.2 };
  // Les 4 traits autour de l'auréole : tout ce qui est plus loin que 1,245 fois ce cercle. dehors : eux seuls, ou tout le reste.
  function skipTraits(aur, l, dehors) {
    const C = SKIP_ANNEAU, forme = aur.forme.slice();
    for (let i = 0; i < forme.length; i++) if ((Math.hypot((i % l - C.x) / C.ux, (Math.floor(i / l) - C.y) / C.vy) > 1.245) !== dehors) forme[i] = 0;
    return { ...aur, forme };
  }
  const skBorne = (v, a, b) => Math.max(a, Math.min(b, v));
  // corps.webp a été calculé avec un cou à lui, et chaque tête amène le sien : le câble lumineux du corps passait à travers le menton.
  // On l'efface dans ses lumières (haut : où il commence à rejoindre celui de la tête, bas : où ils se confondent), avec la lumière d'à côté.
  const SKIP_COU = { g: 190, d: 234, haut: 50, bas: 62 };
  function skipSansCou(lum, l) {
    const C = SKIP_COU, o = lum.slice();
    for (let y = 0; y < C.bas; y++) {
      const n = y * l, a = (o[n + C.g - 2] + o[n + C.g - 1] + o[n + C.g]) / 3, b = (o[n + C.d] + o[n + C.d + 1] + o[n + C.d + 2]) / 3, k = Math.min(1, (C.bas - y) / (C.bas - C.haut));
      for (let x = C.g; x <= C.d; x++) { const v = a + (b - a) * (x - C.g) / (C.d - C.g), ici = lum[n + x]; if (ici > v) o[n + x] = ici + (v - ici) * k; }
    }
    return o;
  }
  // Un point de la pièce (x depuis le milieu, y depuis le sol, z) → où tourner la tête : [colonne, rang] (nombres à virgule).
  function skipVers(p, demi) {
    const dx = p.x - (demi - SKIP.x), dz = p.z - SKIP.z, dy = SKIP.yeux - p.y;
    const tour = Math.atan2(dx, dz) * 180 / Math.PI, baisse = Math.atan2(dy, Math.hypot(dx, dz));
    const t = tour > 120 ? -75 : tour;                               // juste derrière lui : il regarde vers la pièce
    return [skBorne((t - SKIP.y0) / SKIP.pasY, 0, SKIP.cols - 1), skBorne((baisse - SKIP.p0) / SKIP.pasP, 0, SKIP.rangs - 1)];
  }
  // Son cou (17 décembre, Hedi : « on dirait qu'il a un torticolis ») : de FACE (bien droit sur ses épaules), il tourne la tête de MAX
  // colonnes au plus, environ 25°. Près de la face, rien ne change ; plus loin, il tourne de moins en moins. Toutes ses cibles y passent.
  const SKIP_NUQUE = { FACE: 6, MAX: 3.4 };
  const skipNuque = la => [SKIP_NUQUE.FACE + SKIP_NUQUE.MAX * Math.tanh((la[0] - SKIP_NUQUE.FACE) / SKIP_NUQUE.MAX), la[1]];
  // Phospho est posé par-dessus la pièce : ses pieds disent à quelle profondeur il est sur le sol. r : son rectangle à l'écran.
  function skipSol(r, W, H, dort) {
    const k = dort ? .667 : skBorne((r.bottom - H / 2) / (H / 2), .667, .97), y = r.top + r.height * .35;   // .667 : le fond de la pièce, là où est le lit
    return { x: ((r.left + r.right) / 2 - W / 2) / k, y: H / 2 - (y - H / 2) / k, z: 900 - 900 / k };
  }
  // Un pas vers la cible, une case à la fois (il tourne la tête, il ne saute pas). Garde sa case si la cible en est tout près.
  const skipPas = (ici, la) => ici.map((v, n) => Math.abs(la[n] - v) < .65 ? v : v + Math.sign(la[n] - v));
  // Battement d'un cœur au calme : deux coups rapprochés, puis du repos. phase de 0 à 1 → de 0 à 1.
  const skipBat = f => Math.min(1, Math.exp(-(((f - .12) / .05) ** 2)) + .7 * Math.exp(-(((f - .32) / .06) ** 2)));
  // Son cœur en musique (17 décembre, Hedi : « augmenter la réactivité »). Il ne suit pas la force des basses mais ce qui dépasse de leur
  // moyenne : une basse continue ne le tient plus allumé, chaque coup claque. MOY : durée de la moyenne, MONTE et TOMBE (secondes),
  // GAIN : plus haut, plus nerveux, BAS : ce qui reste entre deux coups. e : sa mémoire ; niveau : 0 à 1. Rend le coup, de 0 à 1.
  const SK_POULS = { MOY: .35, PART: .75, GAIN: 1.9, MONTE: .006, TOMBE: .09, BAS: .12 };
  function skipPouls(e, niveau, dt) {
    const P = SK_POULS, vers = skBorne((niveau - P.PART * e.moy) * P.GAIN, 0, 1);
    e.moy += (niveau - e.moy) * (1 - Math.exp(-dt / P.MOY));
    e.coup += (vers - e.coup) * (1 - Math.exp(-dt / (vers > e.coup ? P.MONTE : P.TOMBE)));
    return e.coup;
  }
  const skipCoeurDe = coup => SK_POULS.BAS + (1 - SK_POULS.BAS) * coup;
  const skipHaloDe = (coeur, coup) => Math.min(1, SK_ECLAIRAGE.halo * coeur + .45 * coup * coup);   // le halo éclate sur les coups
  // Couleur du thème (#rrggbb) → lumière (0 à 1 par teinte), la plus forte à 1.
  function skipTeinte(hex) {
    const m = /^#([0-9a-f]{6})$/i.exec(String(hex).trim()) || [0, '2bff88'], c = [0, 2, 4].map(i => (parseInt(m[1].slice(i, i + 2), 16) / 255) ** 2.2), M = Math.max(...c, .001);
    return c.map(v => v / M);
  }
  // Une image en couches (tableaux d'octets) → les octets à peindre. feu : force de la cheminée.
  const skDe = new Float32Array(256), skVers = new Uint8ClampedArray(4097), SK_E = 6, SK_FEU = [.03, .16];
  // Son éclairage (17 décembre, choix de Hedi : « plus badass »). teinte : la couleur du thème sur le métal ; pièce : les reflets
  // gris de la pièce ; dur, durPiece : plus haut, des ombres plus noires ; ombre : ce que perd le bas du corps, de ombreDe à ombreA
  // (hauteur dans la toile) ; contre : le trait de lumière sur le crâne et les épaules, éteint de contreDe à contreA ; halo : sa force.
  const SK_ECLAIRAGE = { teinte: .16, piece: .34, dur: 1.2, durPiece: 1.35, gain: 1.15, ombre: .75, ombreDe: 300, ombreA: 680, contre: 1.5, contreDe: 200, contreA: 530, halo: .5 };
  for (let i = 0; i < 256; i++) skDe[i] = ((i / 255) ** 2.2) * SKIP.max;
  for (let i = 0; i < 4097; i++) { const e = i / 4096 * SK_E * .6; skVers[i] = Math.min(1, e * (2.51 * e + .03) / (e * (2.43 * e + .59) + .14)) ** (1 / 2.2) * 255; }
  const skMetal = skDe.map(v => v ** SK_ECLAIRAGE.dur * SK_ECLAIRAGE.gain), skPiece = skDe.map(v => (v * .7) ** SK_ECLAIRAGE.durPiece);
  // Une lumière n'est pas du métal : là où il brille (le cœur, les yeux), pas de reflet. Avant, une tache blanche fixe restait sur le
  // verre de son cœur et cachait son battement (17 décembre). Par valeur de lumière : ce qui reste du métal, de 1 à 0.
  const skVerre = Float32Array.from({ length: 256 }, (_, v) => 1 - .94 * skBorne((v - 50) / 70, 0, 1));
  // Moyenne de la forme autour de chaque point (carré de rayon r), les bords de l'image prolongés
  function skipFlou(f, l, h, r) {
    const t = new Float32Array(l * h), o = new Float32Array(l * h), n = 2 * r + 1;
    const passe = (de, vers, nb, pas, nl, saut) => {
      for (let j = 0; j < nl; j++) {
        const b = j * saut; let s = 0;
        for (let i = -r; i <= r; i++) s += de[b + skBorne(i, 0, nb - 1) * pas];
        for (let i = 0; i < nb; i++) { vers[b + i * pas] = s / n; s += de[b + Math.min(nb - 1, i + r + 1) * pas] - de[b + Math.max(0, i - r) * pas]; }
      }
    };
    passe(f, t, l, 1, h, l); passe(t, o, h, l, l, 1);
    return o;
  }
  // Le contre-jour : un trait de lumière sur les bords du haut et des côtés, pas dans les fentes de la cape. b : sa place dans la toile.
  function skipContre(forme, b) {
    const { l, h } = b, E = SK_ECLAIRAGE, o = new Float32Array(l * h), pres = skipFlou(forme, l, h, 2), loin = skipFlou(forme, l, h, 8);
    for (let j = 0; j < h; j++) {
      const haut = 1 - skBorne((j + b.y - E.contreDe) / (E.contreA - E.contreDe), 0, 1);
      if (!haut) break;
      for (let i = 0; i < l; i++) {
        const n = j * l + i;
        if (!forme[n] || pres[n] > 250) continue;
        const gx = pres[n + (i < l - 1 ? 1 : 0)] - pres[n - (i ? 1 : 0)], gy = pres[n + (j < h - 1 ? l : 0)] - pres[n - (j ? l : 0)], g = Math.hypot(gx, gy) + .001;
        o[n] = E.contre * haut * skBorne((255 - pres[n]) / 125, 0, 1) * skBorne((218 - loin[n]) / 50, 0, 1) * skBorne((gy * .8 + Math.abs(gx) * .55) / g, 0, 1);
      }
    }
    return o;
  }
  // b : la place de l'image dans la toile de Skip ; sans elle (l'auréole), ni ombre ni contre-jour, et la teinte d'origine.
  function skipPeindre(c, T, feu, out, b) {
    const k = 4096 / SK_E, E = SK_ECLAIRAGE;
    if (b) {
      const R = c.contre || (c.contre = skipContre(c.forme, b));
      for (let y = 0, i = 0, j = 0; y < b.h; y++) {
        const f = 1 - E.ombre * skBorne((y + b.y - E.ombreDe) / (E.ombreA - E.ombreDe), 0, 1);
        for (let x = 0; x < b.l; x++, i++, j += 4) {
          const a = c.forme[i];
          if (!a) { out[j + 3] = 0; continue; }
          const q = f * skVerre[c.lum[i]], p = skPiece[c.piece[i]], r = R[i], g = (skMetal[c.metal[i]] * .66 + p * E.piece) * q + r * .4, t = (p * E.teinte + skDe[c.feu[i]] * feu) * q + r * .6;
          out[j] = skVers[Math.min(4096, (g + t * T[0]) * k) | 0]; out[j + 1] = skVers[Math.min(4096, (g + t * T[1]) * k) | 0];
          out[j + 2] = skVers[Math.min(4096, (g + t * T[2]) * k) | 0]; out[j + 3] = a;
        }
      }
      return out;
    }
    for (let i = 0, j = 0; i < c.forme.length; i++, j += 4) {
      const a = c.forme[i];
      if (!a) { out[j + 3] = 0; continue; }
      const p = skDe[c.piece[i]] * .7, g = skDe[c.metal[i]] * .66 + p * .4, t = p * .6 + skDe[c.feu[i]] * feu;   // du métal gris ; la couleur vient des lumières
      out[j] = skVers[Math.min(4096, (g + t * T[0]) * k) | 0]; out[j + 1] = skVers[Math.min(4096, (g + t * T[1]) * k) | 0];
      out[j + 2] = skVers[Math.min(4096, (g + t * T[2]) * k) | 0]; out[j + 3] = a;
    }
    return out;
  }
  // Ses lumières : la couleur du thème, plus claire au plus fort, transparente dans le noir. blanc : jusqu'où elle blanchit. Peu pour
  // le cœur : il bat en transparence, et du blanc à moitié transparent devient gris. Les yeux et l'auréole gardent leur blanc (SK_BLANC).
  const SK_BLANC = .8;
  function skipLumiere(lum, T, out, blanc = .3) {
    const de = new Uint8ClampedArray(1024);                            // calculé une fois pour chacune des 256 valeurs : la danse en repeint 34 par seconde
    for (let v = 0, j = 0; v < 256; v++, j += 4) {
      const e = skDe[v], b = skBorne((e - .7) / 1.5, 0, 1) * blanc;
      for (let n = 0; n < 3; n++) de[j + n] = 255 * ((T[n] ** (1 / 2.2)) * (1 - b) + b);
      de[j + 3] = v < 5 ? 0 : Math.min(255, (e ** .6) * 255);
    }
    for (let i = 0, j = 0; i < lum.length; i++, j += 4) { const v = lum[i] * 4; out[j] = de[v]; out[j + 1] = de[v + 1]; out[j + 2] = de[v + 2]; out[j + 3] = de[v + 3]; }
    return out;
  }

  const skEl = document.createElement('div');
  skEl.className = 'ch-flat ch-skip';
  Object.assign(skEl.style, { left: `calc(100% - ${SKIP.x + SKIP.l / 2}px)`, bottom: SKIP.bas + 'px', width: SKIP.l + 'px', height: SKIP.h + 'px', transform: `translateZ(${SKIP.z}px)` });
  skEl.innerHTML = '<canvas class="ch-sk-aur"></canvas><canvas class="ch-sk-arcs"></canvas><canvas></canvas><canvas class="ch-sk-feu"></canvas><canvas class="ch-sk-noir"></canvas><canvas class="ch-sk-halo"></canvas><canvas class="ch-sk-lum"></canvas><canvas class="ch-sk-yeux"></canvas>'
    + '<button class="ch-sk-prise" type="button" data-k="skip" aria-label="Skip : passer au morceau suivant" title="Skip"></button>';
  const skOmbre = document.createElement('div');                      // son ombre et un peu de sa lumière, au sol
  skOmbre.className = 'ch-flat ch-sk-ombre';
  Object.assign(skOmbre.style, { left: `calc(100% - ${SKIP.x + 170}px)`, bottom: '0', width: '340px', height: '200px', transformOrigin: 'center bottom', transform: `translateZ(${SKIP.z + 110}px) rotateX(90deg)` });
  world.append(skOmbre, skEl);
  const [skAur, skArcs, skBas, skFeu, skNoir, skHalo, skLum, skYeux] = skEl.querySelectorAll('canvas');
  const skW = Math.round(SKIP.l * SKIP.ech), skH = Math.round(SKIP.h * SKIP.ech);
  let skPl = null, skCharge = 0, skCle = '', skT = [0, 1, 0], skIci = [8, 1], skPasA = 0, skTour = -1, skLu = { pos: 0, t: 0 }, skTitre = null;
  let skOeil = null, skFin = 0, skProchain = 0, skCligne = 0, skPres = false, skDit = false, skRougi = -1e9, skClicA = 0, skPhase = 0, skTemps = 0, skVu = ['', '', ''];
  const skPouls = { moy: 0, coup: 0 };

  // Une planche (image grise, couches l'une sous l'autre) → { couche: octets } pour un morceau de l x h.
  async function skipLirePlanche(nom) {
    const r = await fetch('/skip/' + nom + '.webp');
    if (!r.ok) throw new Error('skip ' + nom + ' : ' + r.status);
    const im = await createImageBitmap(await r.blob()), cv = document.createElement('canvas');
    cv.width = im.width; cv.height = im.height;
    const cx = cv.getContext('2d', { willReadFrequently: true });
    cx.drawImage(im, 0, 0); im.close();
    const d = cx.getImageData(0, 0, cv.width, cv.height).data, g = new Uint8Array(cv.width * cv.height);
    for (let i = 0; i < g.length; i++) g[i] = d[i * 4 + 1];
    return { l: cv.width, h: cv.height, g };
  }
  const skipBout = (pl, x, y, l, h) => { const o = new Uint8Array(l * h); for (let j = 0; j < h; j++) o.set(pl.g.subarray((y + j) * pl.l + x, (y + j) * pl.l + x + l), j * l); return o; };
  async function skipCharger() {
    if (skPl || skCharge) return;
    skCharge = 1;
    try {
      const [c, t] = await Promise.all([skipLirePlanche('corps'), skipLirePlanche('tete')]), S = SKIP, pl = { corps: {}, aur: {}, tetes: [], yeux: [] };
      S.couches.forEach((k, n) => {
        pl.corps[k] = skipBout(c, 0, n * S.corps.h, S.corps.l, S.corps.h);
        pl.aur[k] = skipBout(c, S.corps.l, n * S.corps.h, S.aur.l, S.aur.h);
      });
      pl.corps.lum = skipSansCou(pl.corps.lum, S.corps.l);
      const cases = (n, j, i) => skipBout(t, i * S.tete.l, (n * S.rangs + j) * S.tete.h, S.tete.l, S.tete.h);
      for (let j = 0; j < S.rangs; j++) for (let i = 0; i < S.cols; i++) {
        const o = {}; S.couches.forEach((k, n) => { o[k] = cases(n, j, i); });
        pl.tetes.push(o); pl.yeux.push(cases(S.couches.length, j, i));
      }
      skPl = pl; skCle = '';
      for (const cv of [skBas, skFeu, skNoir, skLum]) { cv.width = skW; cv.height = skH; }
      skHalo.width = skW >> 2; skHalo.height = skH >> 2;              // tout flou : le quart de la taille suffit
      skYeux.width = S.tete.l; skYeux.height = S.tete.h; skAur.width = skArcs.width = S.aur.l; skAur.height = skArcs.height = S.aur.h;
      const place = (cv, b) => Object.assign(cv.style, { left: b.x / S.ech + 'px', top: b.y / S.ech + 'px', width: b.l / S.ech + 'px', height: b.h / S.ech + 'px' });
      place(skYeux, S.tete); place(skAur, S.aur); place(skArcs, S.aur);
      skArcs.style.transformOrigin = `${SKIP_ANNEAU.x / S.ech}px ${SKIP_ANNEAU.y / S.ech}px`;
      skipChargerGeste().then(skipChargerMouv);
    } catch (e) { skCharge = 0; skFin = performance.now() + 30000; }   // serveur pas encore relancé : on réessaie plus tard, la place reste vide
  }
  const skToile = (b, f) => { const cv = document.createElement('canvas'); cv.width = b.l; cv.height = b.h; const cx = cv.getContext('2d'), im = cx.createImageData(b.l, b.h); f(im.data); cx.putImageData(im, 0, 0); return cv; };
  let skCorps = null;                                                 // le corps aux couleurs du thème : [peu de feu, feu fort, lumières]
  function skipTete() {
    const S = SKIP, n = skTeteN(skPl, skIci, skM.hoche), c = skPl.tetes[n], T = S.tete;
    [skBas, skFeu].forEach((cv, k) => {
      const cx = cv.getContext('2d');
      cx.clearRect(T.x, T.y, T.l, T.h);
      cx.save(); cx.beginPath(); cx.rect(T.x, T.y, T.l, T.h); cx.clip();
      cx.drawImage(skCorps[k], S.corps.x, S.corps.y); skipMouvFond(cx, k);
      cx.drawImage(skToile(T, d => skipPeindre(c, skT, k ? SK_FEU[1] : SK_FEU[0], d, T)), T.x, T.y);
      cx.restore();
    });
    const lx = skLum.getContext('2d');
    lx.clearRect(T.x, T.y, T.l, T.h);
    lx.save(); lx.beginPath(); lx.rect(T.x, T.y, T.l, T.h); lx.clip();
    lx.drawImage(skCorps[2], S.corps.x, S.corps.y); skipMouvFond(lx, 2);
    lx.drawImage(skToile(T, d => skipLumiere(c.lum, skT, d)), T.x, T.y);
    lx.restore();
    const yx = skYeux.getContext('2d');
    yx.clearRect(0, 0, T.l, T.h);
    const yeux = skToile(T, d => skipLumiere(skPl.yeux[n], skT, d, SK_BLANC));
    yx.filter = 'blur(6px)'; yx.drawImage(yeux, 0, 0); yx.drawImage(yeux, 0, 0); yx.filter = 'none';   // leur halo, dessiné une fois par tête
    yx.drawImage(yeux, 0, 0);
  }
  // Le halo : ses lumières, floues, deux fois (près et loin). Dessiné une fois par couleur.
  function skipHalo() {
    const S = SKIP.corps, cx = skHalo.getContext('2d');
    cx.clearRect(0, 0, skHalo.width, skHalo.height);
    cx.globalCompositeOperation = 'lighter';
    for (const [flou, force] of [[1.5, .7], [6, 1]]) { cx.filter = `blur(${flou}px)`; cx.globalAlpha = force; cx.drawImage(skCorps[2], S.x / 4, S.y / 4, S.l / 4, S.h / 4); }
    cx.filter = 'none'; cx.globalAlpha = 1; cx.globalCompositeOperation = 'source-over';
  }
  // ── Le coup de noir (17 décembre) : sur un morceau analysé et calé (rythme_prevu.py), tout s'éteint sur une coupure et sur le
  // dernier temps avant un drop. Il ne reste que ses yeux, il ne bouge plus ; puis tout se rallume d'un coup.
  const skN = { d: null, t: 0, on: false, fin: -1e9 };
  window.addEventListener('boxscreen:structure', e => { const d = e && e.detail; skN.d = d && d.ok ? d : null; skN.t = performance.now(); });
  function skipCoupure(d, age) {                                      // d : le message « structure », age : ses secondes
    if (!d || age > 1.5) return false;
    const s = d.s + age, reste = d.drop_dans == null ? -1 : d.drop_dans - age;
    return !!(d.coupure && s >= d.coupure[0] && s < d.coupure[1]) || (reste > 0 && reste <= Math.min(.6, 60 / (d.tempo || 120)));
  }
  function skipNoir(t, libre) {
    const on = libre && skipCoupure(skN.d, (t - skN.t) / 1000);
    if (on === skN.on) return on;
    skN.on = on;
    if (on) {                                                         // sa silhouette du moment, en noir
      const cx = skNoir.getContext('2d');
      cx.globalCompositeOperation = 'source-over'; cx.clearRect(0, 0, skW, skH); cx.drawImage(skBas, 0, 0);
      cx.globalCompositeOperation = 'source-in'; cx.fillStyle = 'black'; cx.fillRect(0, 0, skW, skH);
    } else skN.fin = t;
    skEl.classList.toggle('ch-sk-eteint', on);
    return on;
  }
  // L'auréole : le métal, et la ligne de lumière allumée jusqu'où en est le morceau, avec un point blanc au bout.
  let skAurT = null;
  // depuis : où l'arc commence (0 à 1) ; force : sa lumière ; point : le point blanc au bout (skip_garde.js s'en sert aussi).
  function skipAureole(part, depuis = 0, force = 1, point = true) {
    const S = SKIP.aur, cx = skAur.getContext('2d'), C = SKIP_ANNEAU;
    cx.clearRect(0, 0, S.l, S.h);
    cx.drawImage(skAurT[0], 0, 0);
    cx.globalAlpha = .13; cx.drawImage(skAurT[1], 0, 0); cx.globalAlpha = 1;
    if (part <= 0) return;
    const pt = a => [C.x + C.ux * Math.sin(a) + C.vx * Math.cos(a), C.y + C.uy * Math.sin(a) + C.vy * Math.cos(a)], deb = depuis * 2 * Math.PI, fin = deb + part * 2 * Math.PI;
    cx.save(); cx.beginPath(); cx.moveTo(C.x, C.y);
    for (let a = deb; a <= fin + .001; a += Math.min(.1, Math.max(.01, fin - a || .01))) { const [x, y] = pt(a); cx.lineTo(C.x + (x - C.x) * 1.4, C.y + (y - C.y) * 1.4); if (a >= fin) break; }
    cx.closePath(); cx.clip(); cx.globalAlpha = skBorne(force, 0, 1); cx.drawImage(skAurT[1], 0, 0); cx.restore();
    if (!point) return;
    const [x, y] = pt(fin), g = cx.createRadialGradient(x, y, 0, x, y, 9), sig = skT.map(v => Math.round(255 * v ** (1 / 2.2))).join(',');
    g.addColorStop(0, '#fff'); g.addColorStop(.28, `rgba(${sig},.95)`); g.addColorStop(1, `rgba(${sig},0)`);
    cx.fillStyle = g; cx.fillRect(x - 9, y - 9, 18, 18);
  }
  function skipLecture(now) {
    let s = null, l = null;
    try { s = state; } catch (_) {}
    try { l = liveLyrics; } catch (_) {}
    const titre = l && l.active !== false ? (l.title || '') : '', joue = !!titre && !!s && (s.music_on === true || (s.music_on == null && !!s.playing));
    const pos = Number(s && s.position) || 0, duree = Number(s && s.duration) || 0;
    if (pos !== skLu.pos || !joue) skLu = { pos, t: now };           // la position n'arrive que par moments : on la prolonge, sauf en pause
    return { titre, joue, part: titre && duree > 0 ? skBorne((pos + (now - skLu.t) / 1000) / duree, 0, 1) : 0 };
  }
  // Quatre fois par seconde, avec le reste de la chambre (start, ouverture.js) : images, couleur, auréole, où il regarde.
  function drawSkip() {
    const now = performance.now(), B = document.body;
    if (!skPl) { if (now > skFin) skipCharger(); return; }
    const cle = (B.classList.contains('valo') ? 'valo' : (B.dataset || {}).couleur || 'vert') + (skipGardeAlerte() ? ' alerte' : '');
    if (cle !== skCle) {
      const S = SKIP;
      skCle = cle; skT = skipTeinte(getComputedStyle(root).getPropertyValue(skipGardeAlerte() ? '--amb' : '--sig'));
      skCorps = SK_FEU.map(f => skToile(S.corps, d => skipPeindre(skPl.corps, skT, f, d, S.corps))).concat(skToile(S.corps, d => skipLumiere(skPl.corps.lum, skT, d)));
      [skBas, skFeu, skLum].forEach((cv, k) => { const cx = cv.getContext('2d'); cx.clearRect(0, 0, skW, skH); cx.drawImage(skCorps[k], S.corps.x, S.corps.y); });
      skAurT = [skToile(S.aur, d => skipPeindre(skipTraits(skPl.aur, S.aur.l, false), skT, 1.2, d)), skToile(S.aur, d => skipLumiere(skPl.aur.lum, skT, d, SK_BLANC))];
      const ax = skArcs.getContext('2d'); ax.clearRect(0, 0, S.aur.l, S.aur.h);
      ax.drawImage(skToile(S.aur, d => skipPeindre(skipTraits(skPl.aur, S.aur.l, true), skT, 1.2, d)), 0, 0);
      skipMouvTheme(); skipTete(); skipHalo(); skTour = -1;
      skEl.classList.add('ch-sk-la');
      skipPresente(now);
    }
    const m = skipLecture(now), cran = Math.round(m.part * 360);
    if (skG.etat === 'calme' && !skG.fige && cran !== skTour) { skTour = cran; skipAureole(m.part); }
    if (m.titre !== skTitre) { if (skTitre !== null && m.titre && !skOeil) { skOeil = 'gare'; skFin = now + 2600; } skTitre = m.titre; }   // nouveau morceau : il lit le tableau
    skipProche(now);
  }
  const skPhospho = () => { const e = $('bonhomme'); if (!e || e.hidden) return null; const r = e.getBoundingClientRect(); return r.width ? r : null; };
  const skDort = () => document.body.classList.contains('phospho-au-lit');
  // Où il regarde : Phospho, presque toujours. Toutes les 15 à 45 s, quelques secondes ailleurs : toi, la ville, le tableau.
  function skipCible(now) {
    const W = root.clientWidth || innerWidth, H = root.clientHeight || innerHeight, demi = W / 2;
    const toi = { x: 0, y: H / 2, z: 900 };
    if (skOeil && now > skFin) skOeil = null;
    const r = skPhospho(), dort = skDort(), garde = skipGardeCible(now, toi, demi);
    if (garde) return garde;
    const jeu = window.phosphoJeu && window.phosphoJeu.regard;             // cache-cache (phospho/cachecache.js) : il le cherche partout
    if (jeu) return jeu === 'toi' || skOeil === 'toi' ? skipVers(toi, demi) : skipBalaye(now * .62);
    if (!skOeil && !dort && now > skProchain) {
      if (skProchain) { skOeil = ['toi', 'toi', 'ville', 'gare'][Math.floor(Math.random() * 4)]; skFin = now + 2200 + Math.random() * 2600; }
      skProchain = now + 15000 + Math.random() * 30000;
    }
    if (skOeil === 'toi' || (!r && !skOeil)) return skipVers(toi, demi);
    if (skOeil === 'ville') return [1, 0];
    if (skOeil === 'gare') return [SKIP.cols - 1, 0];
    return skipVers(skipSol(r, W, H, dort), demi);
  }
  // Phospho tout près de lui : le cœur de Skip s'emballe. Une fois que tu l'as lâché (pas pendant que tu le tiens : sa pose
  // « attrapé » passe devant tout, et le lâcher efface sa réaction), Phospho est gêné et Skip se tourne vers lui.
  function skipProche(now) {
    if (window.phosphoJeu && window.phosphoJeu.on) { skPres = false; return; }
    const r = skPhospho(), s = skEl.getBoundingClientRect();
    const pres = !!r && !skDort() && Math.hypot((r.left + r.right - s.left - s.right) / 2, Math.max(0, s.top + s.height * .45 - r.bottom, r.top - s.bottom)) < s.width * .62 + r.width * .4;
    const tenu = pres && $('bonhomme').classList.contains('drag');
    if (!pres) skDit = false;
    else if (!tenu && !skDit && skG.etat === 'calme' && !(window.phosphoCache && window.phosphoCache.on) && now - skRougi > 4000 && window.phospho) { skDit = true; skRougi = now; skOeil = null; skProchain = now + 15000; window.phospho.react('gene', 'gene', 3200); }
    skPres = pres;
  }
  function skipPresente(now) {
    try { if (localStorage.getItem('skip-vu')) return; } catch (_) { return; }
    if (skDort() || !window.phospho || !skPhospho()) return;
    setTimeout(() => {
      if (!open || skDort()) return;
      try { localStorage.setItem('skip-vu', '1'); } catch (_) {}
      window.phospho.react('content', 'salut', 2600); window.phospho.dire('Hedi, je te présente Skip. Il est grand, hein ?', 7000);
    }, 2600);
  }
  // À chaque image, avec les lumières de la pièce (pulse, ouverture.js) : la tête qui tourne, le cœur, les yeux.
  function skipVit(t, _, repos) {
    if (!skPl || !skCorps) return;
    const dt = skTemps ? Math.min(.2, (t - skTemps) / 1000) : 0;
    skTemps = t;
    let niveau = 0; try { niveau = skBorne(Number(state.level_peak ?? state.level) || 0, 0, 1); } catch (_) {}
    const coup = skipPouls(skPouls, niveau, dt);
    const noir = skipNoir(t, !still.matches && skG.etat === 'calme' && !skL.joue && !skB.quoi && !skB.vue && !skDort() && !skipDanseOn() && skipParle() === null);
    if (!noir && t - skPasA > 48) {
      skPasA = t;
      const la = skipNuque(skipCible(t)), neuf = still.matches ? la.map(Math.round) : skipPas(skIci, la);
      if (neuf[0] !== skIci[0] || neuf[1] !== skIci[1]) { skIci = neuf; skipTete(); }
    }
    const garde = skipGardeCoeur(), dort = skDort() && !garde;
    skPhase = (skPhase + dt * (garde ? garde.bpm : dort ? 42 : skPres ? 112 : 58) / 60) % 1;
    skipGardeTour(t, skipBat(skPhase));
    const temps = skipRythme(t);
    skipDanseTour(t);
    if (!noir) skipBouge(t, temps);                                   // avant le geste : il lui laisse la place
    skipGesteTour(t);
    if (!noir) { skipArcs(dt, dort); skipSouffle(dt, dort, skipDanseOn() ? null : temps); }
    skipFicheTour(t);
    const voix = skipParle(), signe = skipSigneCoeur(t);              // signe : il parle à Phospho (langue.js), son cœur bat le rythme
    // il parle (skip_voix.js) : le cœur et les yeux suivent sa voix
    if (voix !== null) { skOeil = 'toi'; skFin = t + 900; skProchain = Math.max(skProchain, t + 9000); }
    const calme = (skPres ? .8 : .7) + .3 * skipBat(skPhase), coeur = signe !== null ? signe : still.matches ? .8 : voix !== null ? .35 + .65 * voix : garde ? garde.bas + garde.haut * skipBat(skPhase) : repos * calme + (1 - repos) * Math.max(skPres ? calme : 0, skipCoeurDe(coup));
    if (t > skCligne + 130) { if (skCligne) skCligne = 0; if (!still.matches && !skipGardeAlerte() && Math.random() < dt / 5) skCligne = t; }
    const yeux = voix !== null && !still.matches ? .45 + .55 * voix : skCligne ? 0 : dort ? .4 : 1, vu = [(noir ? 0 : t - skN.fin < 420 ? 1 : dort ? coeur * .6 : coeur).toFixed(2), (noir ? 1 : yeux).toFixed(1)];
    const frappe = noir || voix !== null || signe !== null || garde || dort || still.matches ? 0 : coup * (1 - repos);
    vu[2] = (t - skN.fin < 420 ? +vu[0] : skipHaloDe(+vu[0], frappe)).toFixed(2);
    if (vu[0] !== skVu[0]) { skLum.style.opacity = skBToiles[2].style.opacity = skDToiles[2].style.opacity = vu[0]; }
    if (vu[2] !== skVu[2]) skHalo.style.opacity = skDHalo.style.opacity = vu[2];
    if (vu[1] !== skVu[1]) skYeux.style.opacity = vu[1];
    skVu = vu;
  }
  // Clic sur lui : morceau suivant (son signe sur le front). Rien ne joue : il te regarde et te fait coucou.
  async function skipClic() {
    const now = performance.now();
    if (reading) closeReader();
    if (skipGardeClic(now)) return;
    skOeil = 'toi'; skFin = now + 2400; skCligne = now;
    if (now - skClicA < 900) return;
    if (!skipLecture(now).joue) { skipSalut(now); return; }            // rien ne joue : il te fait coucou
    skClicA = now;
    try { await fetch('/api/skip/suivant', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }); } catch (_) {}
  }
  const skPrise = skEl.querySelector('.ch-sk-prise');
  skPrise.addEventListener('click', e => { e.stopPropagation(); skipClic(); });
  skPrise.addEventListener('pointerenter', () => { skOeil = 'toi'; skFin = performance.now() + 60000; });
  skPrise.addEventListener('pointerleave', () => { skFin = performance.now() + 500; });
  const skipCalcul = { SKIP, vers: skipVers, nuque: skipNuque, sol: skipSol, pas: skipPas, bat: skipBat, teinte: skipTeinte, peindre: skipPeindre, lumiere: skipLumiere, BLANC: SK_BLANC, pouls: skipPouls, coeurDe: skipCoeurDe, haloDe: skipHaloDe, coupure: skipCoupure, sansCou: skipSansCou };
