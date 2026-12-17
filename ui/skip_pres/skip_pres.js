(function () {
  'use strict';
  // ── Skip de près (17 décembre, idée choisie par Hedi) ── son visage en grand, plein écran, et les pièces de sa tête qui bougent.
  // Garder le clic appuyé sur Skip, dans la chambre ou sur le dashboard (panneau 05) : la vue glisse jusqu'à son visage.
  // Relâcher : retour. Espace pendant qu'on tient : il reste (puis un clic ou Échap pour sortir). Un clic court garde son rôle.
  // Trois planches grises calculées en 3D (skip/source/pres_rendu.py puis pres_planche.py, à lancer par Hedi sur sa 4090) :
  //   pres.webp   le visage : métal, reflets, lumière de côté, lumières, yeux, forme (6 couches l'une sous l'autre)
  //   presa.webp  l'auréole seule (5 couches)
  //   presm.webp  les pièces qui bougent : un bloc par pièce, ses images côte à côte, 6 couches (métal, reflets, côté, yeux, masque, forme)
  // Ici on leur donne la couleur du dashboard, avec les calculs de la chambre (window.chambre.skip). Sans les planches : rien ne s'ouvre.
  // Une pièce qui tourne et se répète (26 ailettes, 32 traits) n'a que les images d'un pas : la suite boucle.
  // ── SECRET : chaque pièce suit une chose vraie (MESURES, plus bas). Hedi veut trouver lui-même ce que chacune mesure :
  //    ne jamais le lui dire, ni le citer dans une réponse, un commit, un test ou une doc. ──
  // Les mesures des images : écrites par pres_planche.py entre les deux repères, ne pas les changer à la main.
  const SKP = /*GEO*/{"l":2560,"h":1440,"aur":[930,0,2300,1440],"anneau":{"x":1511.6,"y":682.8,"ux":484.1,"uy":-86.32,"vx":-3.56,"vy":-929.08},"heure":{"x":1300.7,"y":802.8,"ux":-4.55,"uy":-93.14,"vx":62.01,"vy":-0.56},"yeux":{"g":[736.8,718.1],"d":[998.1,690.7]},"pieces":[{"nom":"turbine","b":[1199,671,1381,936],"n":8},{"nom":"bagueg","b":[617,596,817,839],"n":4},{"nom":"bagued","b":[857,562,1126,816],"n":4},{"nom":"irisg","b":[683,651,795,786],"n":7},{"nom":"irisd","b":[924,620,1074,761],"n":7},{"nom":"cling","b":[635,610,839,826],"n":5},{"nom":"clind","b":[874,577,1122,804],"n":5}]}/*FIN*/;
  const APPUI = 320, CLIN = 230, GROUPES = [['turbine'], ['bagued', 'irisd', 'clind'], ['bagueg', 'irisg', 'cling']], RANGS = 6;
  const borne = (v, a, b) => Math.max(a, Math.min(b, v));

  // ── Calculs (testés) ──
  // Les blocs de presm.webp, l'un sous l'autre : pour chaque pièce sa place dans l'image (x, y, l, h) et le haut de son bloc (y0).
  function blocs(pieces) {
    let y = 0;
    return pieces.map(p => { const l = p.b[2] - p.b[0], h = p.b[3] - p.b[1], o = { nom: p.nom, n: p.n, x: p.b[0], y: p.b[1], l, h, y0: y }; y += RANGS * h; return o; });
  }
  // Remplir l'écran sans déformer : [largeur, hauteur, gauche, haut] de l'image.
  function couvre(W, H, l, h) { const k = Math.max(W / l, H / h); return [l * k, h * k, (W - l * k) / 2, (H - h * k) / 2]; }
  // Un cercle vu de biais (E : son centre et ses deux demi-axes) : le point à l'angle a.
  const sur = (E, a) => [E.x + E.ux * Math.sin(a) + E.vx * Math.cos(a), E.y + E.uy * Math.sin(a) + E.vy * Math.cos(a)];
  // L'angle d'une part de tour (0 à 1), en partant du haut de l'écran et dans le sens d'une montre.
  function cadran(E, part) {
    const haut = Math.atan2(-E.uy, -E.vy), sens = Math.sign(E.ux * Math.cos(haut) - E.vx * Math.sin(haut)) || 1;
    return haut + sens * part * 2 * Math.PI;
  }
  // Un cran : n images jouées en duree ms après le top, puis l'image 0 (le cran suivant a pris la place du premier).
  const imageCran = (age, n, duree) => age < 0 || age >= duree ? 0 : Math.min(n - 1, 1 + Math.floor(age / duree * (n - 1)));
  // Un clin d'œil : la paupière descend puis remonte. -1 : l'œil est ouvert.
  function imageClin(age, n) {
    if (age < 0 || age >= CLIN) return -1;
    const f = age / CLIN;
    return borne(Math.floor((f < .5 ? f : 1 - f) * 2 * n), 0, n - 1);
  }
  // ── Ce que mesure chaque pièce (secret, voir en haut) ──
  const MESURES = {
    turbine: charge => 1.5 + 38 * borne(charge, 0, 1) ** 1.4,           // images par seconde, selon le travail de la carte graphique (0 à 1)
    iris: niveau => borne(Math.round(1 + niveau * 5), 0, 6),            // les lames s'ouvrent avec la force du son
    heure: d => (d.getHours() % 12 + d.getMinutes() / 60) / 12          // le point de lumière de l'oreille : un tour en 12 heures
  };                                                                    // et : la bague de chaque œil avance d'un trait par temps, l'auréole suit le morceau

  // ── Peinture ──
  const DE = new Float32Array(256), VERS = new Uint8ClampedArray(4097), ME = new Float32Array(256), E_MAX = 6;
  for (let i = 0; i < 256; i++) { DE[i] = ((i / 255) ** 2.2) * 3; ME[i] = DE[i] ** 1.15 * .8; }
  for (let i = 0; i < 4097; i++) { const e = i / 4096 * E_MAX * .6; VERS[i] = Math.min(1, e * (2.51 * e + .03) / (e * (2.43 * e + .59) + .14)) ** (1 / 2.2) * 255; }
  // Des couches grises → les octets à peindre. Le métal reste gris : la couleur vient de la lumière de côté et un peu des reflets.
  function peindre(c, T, out, forme) {
    const k = 4096 / E_MAX;
    for (let i = 0, j = 0; i < forme.length; i++, j += 4) {
      const a = forme[i];
      if (!a) { out[j + 3] = 0; continue; }
      const p = DE[c.piece[i]], g = ME[c.metal[i]] + p * .26, t = p * .2 + DE[c.cote[i]] * .5;
      out[j] = VERS[Math.min(4096, (g + t * T[0]) * k) | 0]; out[j + 1] = VERS[Math.min(4096, (g + t * T[1]) * k) | 0];
      out[j + 2] = VERS[Math.min(4096, (g + t * T[2]) * k) | 0]; out[j + 3] = a;
    }
    return out;
  }
  // Mélange de deux gris selon un masque : là où le masque est plein, la pièce ; ailleurs, la grande image.
  function meler(fond, piece, masque) {
    const o = new Uint8Array(fond.length);
    for (let i = 0; i < o.length; i++) { const m = masque[i]; o[i] = m ? (fond[i] * (255 - m) + piece[i] * m + 127) / 255 : fond[i]; }
    return o;
  }
  window.skipPres = { calcul: { blocs, couvre, sur, cadran, imageCran, imageClin, peindre, meler, MESURES, SKP, GROUPES } };
  if (typeof document === 'undefined' || !document.body || !SKP.l) return;

  // ── La page ──
  const fixe = matchMedia('(prefers-reduced-motion: reduce)');
  const root = document.createElement('div');
  root.id = 'skp'; root.hidden = true; root.setAttribute('aria-hidden', 'true');
  root.innerHTML = '<div class="skp-scene"><canvas class="skp-aur"></canvas><canvas class="skp-face"></canvas><canvas class="skp-lum"></canvas><canvas class="skp-oeil"></canvas><canvas class="skp-oeil"></canvas><canvas class="skp-point"></canvas></div><div class="skp-aide"></div>';
  document.body.appendChild(root);
  const scene = root.querySelector('.skp-scene'), aide = root.querySelector('.skp-aide');
  const [cAur, cFace, cLum, cOeilG, cOeilD, cPoint] = scene.querySelectorAll('canvas');
  const P = blocs(SKP.pieces), parNom = Object.fromEntries(P.map(p => [p.nom, p]));
  const pc = (cv, x, y, l, h) => Object.assign(cv.style, { left: x / SKP.l * 100 + '%', top: y / SKP.h * 100 + '%', width: l / SKP.l * 100 + '%', height: h / SKP.h * 100 + '%' });
  const toile = (l, h) => { const cv = document.createElement('canvas'); cv.width = l; cv.height = h; return cv; };
  const peinte = (l, h, f) => { const cv = toile(l, h), cx = cv.getContext('2d'), im = cx.createImageData(l, h); f(im.data); cx.putImageData(im, 0, 0); return cv; };
  const AB = { x: SKP.aur[0], y: SKP.aur[1], l: SKP.aur[2] - SKP.aur[0], h: SKP.aur[3] - SKP.aur[1] };
  const AN = { ...SKP.anneau, x: SKP.anneau.x - AB.x, y: SKP.anneau.y - AB.y };
  const HE = (() => { const r = Math.hypot(SKP.heure.ux, SKP.heure.uy) + Math.hypot(SKP.heure.vx, SKP.heure.vy) + 16; return { x: Math.round(SKP.heure.x - r), y: Math.round(SKP.heure.y - r), l: Math.round(2 * r), h: Math.round(2 * r) }; })();
  let gris = null, charge = 0, absent = 0, cle = '', T = [0, 1, 0], base = null, aurT = null, ouvert = false, tenu = false, reste = false, raf = 0, avale = false, appui = null, fin = 0;
  const E = { turbine: 0, tempsA: -1e9, niv: 0, clinA: -1e9, clinApres: 0, vu: {}, t: 0, phase: 0, lum: '', part: -1, heure: -1, gpu: 0, gpuA: -1e9, oeil: { g: '', d: '' } };

  async function planche(nom) {
    const r = await fetch('/skip/' + nom + '.webp');
    if (!r.ok) throw new Error('skip ' + nom + ' : ' + r.status);
    return createImageBitmap(await r.blob());
  }
  // Un morceau d'une planche → ses octets gris
  function bout(im, x, y, l, h) {
    const cv = toile(l, h), cx = cv.getContext('2d', { willReadFrequently: true });
    cx.drawImage(im, x, y, l, h, 0, 0, l, h);
    const d = cx.getImageData(0, 0, l, h).data, g = new Uint8Array(l * h);
    for (let i = 0; i < g.length; i++) g[i] = d[i * 4 + 1];
    return g;
  }
  async function charger() {
    if (gris || charge) return;
    if (!(window.chambre && window.chambre.skip) || performance.now() < absent) return;
    charge = 1;
    try {
      const [f, a, m] = await Promise.all(['pres', 'presa', 'presm'].map(planche)), g = { face: {}, aur: {}, pieces: {} };
      if (f.width !== SKP.l || f.height !== SKP.h * 6 || a.width !== AB.l) throw new Error('skip de près : les planches ne vont pas avec les mesures');
      ['metal', 'piece', 'cote', 'lum', 'yeux', 'forme'].forEach((k, n) => { g.face[k] = bout(f, 0, n * SKP.h, SKP.l, SKP.h); });
      ['metal', 'piece', 'cote', 'lum', 'forme'].forEach((k, n) => { g.aur[k] = bout(a, 0, n * AB.h, AB.l, AB.h); });
      for (const p of P) {
        const im = [];
        for (let i = 0; i < p.n; i++) { const o = {}; ['metal', 'piece', 'cote', 'yeux', 'masque', 'forme'].forEach((k, q) => { o[k] = bout(m, i * p.l, p.y0 + q * p.h, p.l, p.h); }); im.push(o); }
        g.pieces[p.nom] = im;
      }
      f.close(); a.close(); m.close();
      gris = g; cle = '';
      for (const cv of [cFace, cLum]) { cv.width = SKP.l; cv.height = SKP.h; pc(cv, 0, 0, SKP.l, SKP.h); }
      cAur.width = AB.l; cAur.height = AB.h; pc(cAur, AB.x, AB.y, AB.l, AB.h);
      cPoint.width = HE.l; cPoint.height = HE.h; pc(cPoint, HE.x, HE.y, HE.l, HE.h);
      [['g', cOeilG], ['d', cOeilD]].forEach(([q, cv]) => { const b = parNom['clin' + q]; cv.width = b.l; cv.height = b.h; pc(cv, b.x, b.y, b.l, b.h); });
    } catch (e) { absent = performance.now() + 20000; }                // pas encore calculées, ou serveur absent : on réessaie plus tard
    charge = 0;
  }
  // Un rectangle d'une grande couche grise
  function coin(g, b) { const o = new Uint8Array(b.l * b.h); for (let j = 0; j < b.h; j++) o.set(g.subarray((b.y + j) * SKP.l + b.x, (b.y + j) * SKP.l + b.x + b.l), j * b.l); return o; }
  // Tout aux couleurs du thème : le visage, ses lumières, l'auréole, chaque image de chaque pièce, les lumières des yeux.
  function colorier() {
    const K = window.chambre.skip, F = gris.face;
    T = K.teinte(getComputedStyle(document.body).getPropertyValue('--grn'));
    base = peinte(SKP.l, SKP.h, d => peindre(F, T, d, F.forme));
    cFace.getContext('2d').drawImage(base, 0, 0);
    const lx = cLum.getContext('2d'); lx.clearRect(0, 0, SKP.l, SKP.h); lx.drawImage(peinte(SKP.l, SKP.h, d => K.lumiere(F.lum, T, d)), 0, 0);
    aurT = [peinte(AB.l, AB.h, d => peindre(gris.aur, T, d, gris.aur.forme)), peinte(AB.l, AB.h, d => K.lumiere(gris.aur.lum, T, d, K.BLANC))];
    for (const p of P) {
      const im = gris.pieces[p.nom], cv = toile(p.l * p.n, p.h), cx = cv.getContext('2d');
      im.forEach((c, i) => cx.drawImage(peinte(p.l, p.h, d => peindre(c, T, d, c.masque.map((m, n) => (m * c.forme[n] + 127) / 255))), i * p.l, 0));
      p.cv = cv;
      p.trou = peinte(p.l, p.h, d => { const m = im[0].masque; for (let n = 0; n < m.length; n++) d[n * 4 + 3] = m[n]; });   // son rond : là, la grande image s'efface
    }
    for (const q of ['g', 'd']) {                                     // la lumière de chaque œil, pour chaque image de ses lames et de sa paupière
      const C = parNom['clin' + q], I = parNom['iris' + q], fond = coin(F.yeux, C), dx = I.x - C.x, dy = I.y - C.y;
      const lum = g => peinte(C.l, C.h, d => K.lumiere(g, T, d, K.BLANC));
      C.yeux = gris.pieces['clin' + q].map(c => lum(meler(fond, c.yeux, c.masque)));
      I.yeux = gris.pieces['iris' + q].map(c => {
        const g = fond.slice();
        for (let j = 0; j < I.h; j++) for (let i = 0; i < I.l; i++) { const n = j * I.l + i, m = c.masque[n], k = (j + dy) * C.l + i + dx; if (m) g[k] = (g[k] * (255 - m) + c.yeux[n] * m + 127) / 255; }
        return lum(g);
      });
    }
    E.vu = {}; E.oeil = { g: '', d: '' }; E.part = -1; E.heure = -1; E.lum = '';
  }
  // Les pièces d'un même coin se recouvrent : on remet la grande image sous tout le groupe, puis chaque pièce à son image.
  // Dans son rond, une pièce remplace la grande image (une bague au bord de sa tête dépasse dans le vide : il ne doit rien rester dessous).
  function montrer(groupe, images) {
    const sig = images.join(','), nom = groupe[0];
    if (E.vu[nom] === sig) return;
    E.vu[nom] = sig;
    const cx = cFace.getContext('2d');
    for (const n of groupe) { const p = parNom[n]; cx.clearRect(p.x, p.y, p.l, p.h); cx.drawImage(base, p.x, p.y, p.l, p.h, p.x, p.y, p.l, p.h); }
    groupe.forEach((n, i) => {
      const p = parNom[n], k = images[i];
      if (k < 0) return;
      cx.globalCompositeOperation = 'destination-out'; cx.drawImage(p.trou, p.x, p.y);
      cx.globalCompositeOperation = 'lighter'; cx.drawImage(p.cv, k * p.l, 0, p.l, p.h, p.x, p.y, p.l, p.h);       // effacer puis ajouter : un vrai fondu, sans trait sombre au bord du rond
    });
    cx.globalCompositeOperation = 'source-over';
  }
  function oeil(q, cv, clin, iris) {
    const sig = clin + ',' + iris;
    if (E.oeil[q] === sig) return;
    E.oeil[q] = sig;
    const C = parNom['clin' + q], cx = cv.getContext('2d');
    cx.clearRect(0, 0, C.l, C.h); cx.drawImage(clin >= 0 ? C.yeux[clin] : parNom['iris' + q].yeux[iris], 0, 0);
  }
  // L'auréole : le métal, et sa ligne de lumière allumée jusqu'où en est le morceau, avec un point blanc au bout.
  function aureole(part) {
    const cx = cAur.getContext('2d');
    cx.clearRect(0, 0, AB.l, AB.h); cx.drawImage(aurT[0], 0, 0);
    cx.globalAlpha = .13; cx.drawImage(aurT[1], 0, 0); cx.globalAlpha = 1;
    if (part <= 0) return;
    const de = cadran(AN, 0), a = cadran(AN, part), pas = (a - de) / Math.max(8, Math.ceil(part * 90));
    cx.save(); cx.beginPath(); cx.moveTo(AN.x, AN.y);
    for (let i = 0, n = Math.max(8, Math.ceil(part * 90)); i <= n; i++) { const [x, y] = sur(AN, de + pas * i); cx.lineTo(AN.x + (x - AN.x) * 1.5, AN.y + (y - AN.y) * 1.5); }
    cx.closePath(); cx.clip(); cx.drawImage(aurT[1], 0, 0); cx.restore();
    point(cx, sur(AN, a), 26);
  }
  function point(cx, [x, y], r) {
    const g = cx.createRadialGradient(x, y, 0, x, y, r), sig = T.map(v => Math.round(255 * v ** (1 / 2.2))).join(',');
    g.addColorStop(0, '#fff'); g.addColorStop(.28, `rgba(${sig},.95)`); g.addColorStop(1, `rgba(${sig},0)`);
    cx.fillStyle = g; cx.fillRect(x - r, y - r, 2 * r, 2 * r);
  }
  function lecture(now) {
    let s = null, l = null;
    try { s = state; } catch (_) {}
    try { l = liveLyrics; } catch (_) {}
    const titre = l && l.active !== false ? (l.title || '') : '', joue = !!titre && !!s && (s.music_on === true || (s.music_on == null && !!s.playing));
    const pos = Number(s && s.position) || 0, duree = Number(s && s.duration) || 0;
    if (pos !== E.pos || !joue) { E.pos = pos; E.posA = now; }
    return { joue, niveau: s ? borne(Number(s.level_peak ?? s.level) || 0, 0, 1) : 0, part: titre && duree > 0 ? borne((pos + (now - E.posA) / 1000) / duree, 0, 1) : 0 };
  }
  async function lireCarte(now) {
    E.gpuA = now;
    try { const j = await (await fetch('/api/pc')).json(); E.gpu = borne(Number(j && j.gpu && j.gpu.util) / 100 || 0, 0, 1); } catch (_) {}
  }
  function tour(t) {
    raf = requestAnimationFrame(tour);
    if (!gris) return;
    const B = document.body, c = (B.classList.contains('valo') ? 'valo' : (B.dataset || {}).couleur || 'vert');
    if (c !== cle) { cle = c; colorier(); }
    const dt = E.t ? Math.min(.2, (t - E.t) / 1000) : 0, K = window.chambre.skip, m = lecture(t), d = new Date();
    E.t = t;
    if (t - E.gpuA > 4000) lireCarte(t);
    E.turbine += dt * MESURES.turbine(E.gpu);
    montrer(GROUPES[0], [fixe.matches ? 0 : Math.floor(E.turbine) % parNom.turbine.n]);
    E.niv += ((m.joue ? m.niveau : 0) - E.niv) * (1 - Math.exp(-dt / ((m.joue ? m.niveau : 0) > E.niv ? .05 : .4)));
    const iris = fixe.matches ? 1 : m.joue ? MESURES.iris(E.niv) : 1 + (Math.sin(t / 2600) > .86 ? 1 : 0);
    if (!fixe.matches && t > E.clinApres) { E.clinA = t; E.clinApres = t + 2400 + Math.random() * 4600; }
    [['d', cOeilD, GROUPES[1]], ['g', cOeilG, GROUPES[2]]].forEach(([q, cv, g]) => {
      const clin = imageClin(t - E.clinA, parNom['clin' + q].n);
      montrer(g, [fixe.matches ? 0 : imageCran(t - E.tempsA, parNom['bague' + q].n, 120), clin >= 0 ? -1 : iris, clin]);
      oeil(q, cv, clin, iris);
    });
    E.phase = (E.phase + dt * 58 / 60) % 1;
    const lum = (fixe.matches ? .9 : .74 + .26 * K.bat(E.phase)).toFixed(2);
    if (lum !== E.lum) { E.lum = lum; cLum.style.opacity = lum; }
    const cran = Math.round(m.part * 720);
    if (cran !== E.part) { E.part = cran; aureole(m.part); }
    const h = Math.round(MESURES.heure(d) * 1440);
    if (h !== E.heure) { E.heure = h; const cx = cPoint.getContext('2d'), [x, y] = sur(SKP.heure, cadran(SKP.heure, h / 1440)); cx.clearRect(0, 0, HE.l, HE.h); point(cx, [x - HE.x, y - HE.y], 13); }
  }
  function poser() {
    const [l, h, x, y] = couvre(root.clientWidth || innerWidth, root.clientHeight || innerHeight, SKP.l, SKP.h);
    Object.assign(scene.style, { width: l + 'px', height: h + 'px', left: x + 'px', top: y + 'px' });
    return [x, y];
  }
  // x, y : d'où part la vue (là où on a cliqué). Rend vrai si elle s'ouvre.
  function ouvrir(x, y) {
    if (ouvert) return true;
    if (!gris) { charger(); return false; }
    clearTimeout(fin);
    ouvert = true; reste = false; root.hidden = false; root.classList.remove('skp-reste');
    const [gauche, haut] = poser();
    scene.style.transformOrigin = `${(x ?? innerWidth / 2) - gauche}px ${(y ?? innerHeight / 2) - haut}px`;      // la vue part de là où on a cliqué
    aide.textContent = 'Espace : rester';
    E.t = 0; E.clinApres = performance.now() + 1600;
    void root.offsetWidth;                                             // la place de départ est prise avant le glissement
    root.classList.add('skp-la');
    document.body.classList.add('skp-ici');
    if (!raf) raf = requestAnimationFrame(tour);
    return true;
  }
  function fermer() {
    if (!ouvert) return;
    ouvert = false; tenu = false; reste = false;
    root.classList.remove('skp-la', 'skp-reste');
    document.body.classList.remove('skp-ici');
    fin = setTimeout(() => { root.hidden = true; cancelAnimationFrame(raf); raf = 0; }, fixe.matches ? 0 : 520);
  }
  // Le clic gardé appuyé sur Skip (chambre ou dashboard). Le clic court passe : morceau suivant, comme avant.
  document.addEventListener('pointerdown', e => {
    avale = false;
    if (ouvert || e.button !== 0 || !e.target || !e.target.closest) return;
    if (!e.target.closest('.ch-sk-prise, #skip-panneau .sk-prise')) return;
    clearTimeout(appui);
    const x = e.clientX, y = e.clientY;
    appui = setTimeout(() => { appui = null; if (ouvrir(x, y)) { tenu = true; avale = true; } }, APPUI);
  }, true);
  const lache = () => { clearTimeout(appui); appui = null; if (ouvert && tenu && !reste) fermer(); tenu = false; };
  window.addEventListener('pointerup', lache, true);
  window.addEventListener('pointercancel', lache, true);
  window.addEventListener('click', e => { if (avale) { avale = false; e.stopImmediatePropagation(); e.preventDefault(); } }, true);   // ce clic-là n'est pas « morceau suivant »
  root.addEventListener('click', () => { if (ouvert && !tenu) fermer(); });
  window.addEventListener('keydown', e => {
    if (!ouvert) return;
    e.stopImmediatePropagation(); e.preventDefault();                  // ouvert, il garde toutes les touches
    if (e.key === ' ' && !reste) { reste = true; root.classList.add('skp-reste'); aide.textContent = 'Clic ou Échap : sortir'; }
    else if (e.key === 'Escape') fermer();
  }, true);
  window.addEventListener('resize', () => { if (ouvert) poser(); });
  window.addEventListener('blur', () => { if (ouvert && tenu && !reste) fermer(); });
  window.addEventListener('boxscreen:beat', () => { if (ouvert) E.tempsA = performance.now(); });
  // Les planches sont lues au calme, après le chargement : le premier appui n'attend pas.
  setTimeout(() => (window.requestIdleCallback || (f => setTimeout(f, 0)))(() => { charger(); }, { timeout: 15000 }), 9000);
  Object.assign(window.skipPres, { ouvrir, fermer, charger });
  Object.defineProperties(window.skipPres, { ouvert: { get: () => ouvert }, pret: { get: () => !!gris } });
})();
