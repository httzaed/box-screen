/* Skip sur le dashboard, panneau 05 (17 décembre, demande de Hedi) : la colonne du boîtier coupée en deux.
   Les mêmes images que dans la chambre (GET /skip/corps.webp, tete.webp) et les mêmes calculs, pris dans
   window.chambre.skip (skipCalcul, ui/chambre/skip.js) : changer son éclairage là-bas le change ici aussi.
   Des toiles l'une sur l'autre : auréole, ses 4 traits, métal, halo, lumières, yeux.
   Il bouge comme dans la chambre (17 décembre). Le rythme, les images, les zones (SKM, SKD) et la suite de la danse
   viennent de skip_mouv.js et skip_danse.js, rien n'est recopié ici : il respire, tape du pied gauche, pianote (une
   phrase de 16 temps sur quatre), main sur le cœur quand Phospho est posé contre lui, coucou quand le dashboard
   s'affiche (une fois par demi-heure) ou si tu cliques et que rien ne joue. Il danse sur les deux morceaux choisis
   (boxscreen:gouts). Les images de la danse sont coloriées une fois en les lisant (danser ne coûte alors presque
   rien), et oubliées 30 s après. Une alerte ou un fichier inspecté : il s'arrête net.
   Il suit Phospho des yeux sur le dashboard, te regarde si tu passes la souris sur lui, son cœur bat avec les basses,
   son auréole fait un tour par morceau, coup de noir avant un drop. Clic : morceau suivant.
   Il chante (skip_voix.js joue le son, même chambre fermée) : son cœur et ses yeux suivent sa voix, et il te regarde.
   Un téléchargement analysé : il balaie sa main et le fichier apparaît en hologramme (skip_geste.js, skip_fichier.js).
   Windows Defender (SSE « skip_garde ») : son état est écrit en bas, couleur d'alerte en cas de menace, et un clic
   ouvre alors Sécurité Windows. Arrêté quand le dashboard n'est pas à l'écran.
   Test : node --test test_phosphor_skip_tableau.cjs */
(function () {
  const panneau = document.getElementById('skip-panneau');
  if (!panneau) return;
  const corps = panneau.querySelector('.sk-corps'), souffle = panneau.querySelector('.sk-souffle'), prise = panneau.querySelector('.sk-prise'), mot = panneau.querySelector('.sk-etat span');
  const [cAur, cArcs, cMetal, cHalo, cLum, cYeux, cDanse, cDanseLum, cBras, cBrasLum] = souffle.querySelectorAll('canvas');
  const scene = souffle.querySelector('.sk-danse'), choc = souffle.querySelector('.sk-choc');
  const fixe = matchMedia('(prefers-reduced-motion: reduce)');
  const MOTS = { calme: 'Calme', analyse: 'Inspecte', menace: 'Menace', garde: 'Protection coupée' };
  // De face, sa tête n'est pas tournée à 0° : les images sont prises depuis l'œil de la chambre, à sa gauche. FACE, BAISSE : te regarder.
  const FACE = -30, BAISSE = .04, LOIN = 600, FEU = .1;
  const COTE = 15;                                                    // il danse : un petit pas à gauche, ses deux mains débordent autant
  const borne = (v, a, b) => Math.max(a, Math.min(b, v));
  // ── Calculs (testés) ──
  // Un point de l'écran → où tourner la tête [colonne, rang]. dx, dy : depuis sa tête, en points de l'écran (dy vers le bas).
  function vise(S, dx, dy) {
    const tour = FACE + Math.atan2(dx, LOIN) * 180 / Math.PI, baisse = BAISSE + Math.atan2(dy, Math.hypot(dx, LOIN));
    return [borne((tour - S.y0) / S.pasY, 0, S.cols - 1), borne((baisse - S.p0) / S.pasP, 0, S.rangs - 1)];
  }
  // Son arc de lumière : les points de l'anneau (A : SKIP_ANNEAU), de « de » à « a » (0 à 1), un peu au-delà (pour découper)
  function arc(A, de, a, marge) {
    const o = [], n = Math.max(2, Math.ceil((a - de) * 72));
    for (let i = 0; i <= n; i++) { const t = (de + (a - de) * i / n) * 2 * Math.PI; o.push([A.x + (A.ux * Math.sin(t) + A.vx * Math.cos(t)) * marge, A.y + (A.uy * Math.sin(t) + A.vy * Math.cos(t)) * marge]); }
    return { x: A.x, y: A.y, points: o };
  }
  const part = (pos, duree) => duree > 0 ? borne(pos / duree, 0, 1) : 0;
  window.skipTableau = { calcul: { vise, arc, part } };

  let K = null, S = null, pl = null, T = [0, 1, 0], metal = null, lum = null, aur = null, charge = false, essaiA = 0;
  let cle = '', ici = [12, 1], pasA = 0, cran = -1, raf = 0, avant = 0, repos = 1, son = 0, phase = 0, vu = '';
  let oeil = false, toiFin = 0, prochain = 0, cligne = 0, clicA = 0, lu = { pos: -1, t: 0 }, struct = { d: null, t: 0 }, eteint = false;
  let garde = { etat: 'calme', n: -1, objet: null, t: 0 }, holo = null, tourne = 0, tourneA = 0;
  const bras = { pl: null, quoi: '', t: 0, vue: 0, pasA: 0 };       // le geste de la main (SKB) ; vue : l'image montrée, 0 au repos
  // Ses mouvements. va : les gestes en cours ; vue : l'image montrée pour chaque bout du corps (0 : au repos)
  const M = { pl: {}, peint: new Map(), va: {}, vue: { pied: 0, main: 0, coeur: 0, salut: 0 }, pasA: 0, piedA: 0, main: 0, hoche: 0, mesure: -1, choc: -1e9, chocVu: '', coucou: 0, charge: false };
  const D = { etat: '', t: 0, f: 0, b: 0, pas: 0, im: null, cle: '', charge: false, plusTard: 0, finA: 0, vue: -1 };
  const arcs = { a: 0, elan: 0, vu: '' }, air = { f: 0, b: 0, joue: 0 };
  const pouls = { moy: 0, coup: 0 };
  let teteIm = null, pres = false, presDit = false, rougi = -1e9, souffleVu = '';

  // ── Images ──
  async function charger() {
    K = window.chambre && window.chambre.skip;
    if (!K || !K.SKM || charge) return;
    charge = true;
    try {
      const [c, t] = await Promise.all([K.planche('corps'), K.planche('tete')]), P = K.SKIP, o = { corps: {}, aur: {}, tetes: [], yeux: [] };
      P.couches.forEach((k, n) => { o.corps[k] = K.bout(c, 0, n * P.corps.h, P.corps.l, P.corps.h); o.aur[k] = K.bout(c, P.corps.l, n * P.corps.h, P.aur.l, P.aur.h); });
      o.corps.lum = K.sansCou(o.corps.lum, P.corps.l);              // le câble du cou en trop (skip.js)
      for (let j = 0; j < P.rangs; j++) for (let i = 0; i < P.cols; i++) {
        const une = n => K.bout(t, i * P.tete.l, (n * P.rangs + j) * P.tete.h, P.tete.l, P.tete.h), e = {};
        P.couches.forEach((k, n) => { e[k] = une(n); });
        o.tetes.push(e); o.yeux.push(une(P.couches.length));
      }
      S = P; pl = o; cle = '';
      for (const cv of [cAur, cMetal, cHalo, cLum, cYeux]) { cv.width = P.corps.l; cv.height = P.corps.y + P.corps.h; }
      cArcs.width = P.aur.l; cArcs.height = P.aur.h;
      chargerMouv();
    } catch (_) { essaiA = performance.now() + 30000; }              // serveur pas prêt : on réessaie plus tard
    charge = false;
  }
  async function chargerMouv() {
    if (M.charge) return;
    M.charge = true;
    K.hocheLire(pl);                                                  // sa tête qui hoche (skip_mouv.js)
    for (const nom of K.SKM_NOMS) {
      try { const p = await K.planche(nom); if (K.mouvN(nom, p)) M.pl[nom] = p; } catch (_) {}   // pas là : il s'en passe
    }
    try { const Z = K.SKB, p = await K.planche('geste'); if (p.l === Z.l * Z.n && p.h === Z.h * S.couches.length) bras.pl = p; } catch (_) {}   // sans elle, l'hologramme vient sans le geste
  }
  // Où se pose un bout du corps qui bouge, dans sa toile
  const place = nom => { const Z = K.SKM[nom]; return { x: S.corps.x + Z.x, y: S.corps.y + Z.y, l: Z.l, h: Z.h }; };
  // Son image i, coloriée une fois par couleur : [métal, lumières]
  function morceau(nom, i) {
    const n = nom + i;
    if (!M.peint.has(n)) {
      const Z = K.SKM[nom], c = {};
      S.couches.forEach((k, j) => { c[k] = K.bout(M.pl[nom], i * Z.l, j * Z.h, Z.l, Z.h); });
      if (nom === 'pied') K.piedLumiere(c, i / (K.mouvN(nom, M.pl.pied) - 1));
      M.peint.set(n, [K.toile(Z, d => K.peindre(c, T, FEU, d, place(nom))), K.toile(Z, d => K.lumiere(c.lum, T, d))]);
    }
    return M.peint.get(n);
  }
  // Repeint un rectangle : le corps, les bouts qui bougent, puis la tête
  function repeindre(b) {
    [cMetal, cLum].forEach((cv, k) => {
      const cx = cv.getContext('2d');
      cx.save(); cx.beginPath(); cx.rect(b.x, b.y, b.l, b.h); cx.clip(); cx.clearRect(b.x, b.y, b.l, b.h);
      cx.drawImage(k ? lum : metal, S.corps.x, S.corps.y);
      for (const nom of K.SKM_NOMS) if (M.vue[nom]) { const p = place(nom); cx.clearRect(p.x, p.y, p.l, p.h); cx.drawImage(morceau(nom, M.vue[nom])[k], p.x, p.y); }
      if (teteIm) cx.drawImage(teteIm[k], S.tete.x, S.tete.y);
      if (bras.vue) cx.clearRect(0, K.SKB.y, K.SKB.l + K.SKB.x, K.SKB.h);   // ce bout du corps est dessiné avec le bras
      cx.restore();
    });
  }
  function tete() {
    const n = K.teteN(pl, ici, M.hoche), B = S.tete, c = pl.tetes[n];
    teteIm = [K.toile(B, d => K.peindre(c, T, FEU, d, B)), K.toile(B, d => K.lumiere(c.lum, T, d))];
    repeindre(B);
    const y = K.toile(B, d => K.lumiere(pl.yeux[n], T, d, K.BLANC)), cx = cYeux.getContext('2d');
    cx.clearRect(0, 0, cYeux.width, cYeux.height);
    cx.filter = 'blur(6px)'; cx.drawImage(y, B.x, B.y); cx.drawImage(y, B.x, B.y); cx.filter = 'none'; cx.drawImage(y, B.x, B.y);
  }
  function colorier() {
    T = K.teinte(getComputedStyle(document.body).getPropertyValue(alerte() ? '--amb' : '--grn'));
    metal = K.toile(S.corps, d => K.peindre(pl.corps, T, FEU, d, S.corps)); lum = K.toile(S.corps, d => K.lumiere(pl.corps.lum, T, d));
    aur = [K.toile(S.aur, d => K.peindre(K.traits(pl.aur, S.aur.l, false), T, 1.2, d)), K.toile(S.aur, d => K.lumiere(pl.aur.lum, T, d, K.BLANC))];
    const ax = cArcs.getContext('2d');
    ax.clearRect(0, 0, S.aur.l, S.aur.h); ax.drawImage(K.toile(S.aur, d => K.peindre(K.traits(pl.aur, S.aur.l, true), T, 1.2, d)), 0, 0);
    M.peint.clear(); teteIm = null; danseOublier();
    repeindre({ x: 0, y: 0, l: cMetal.width, h: cMetal.height });
    if (bras.vue) brasPeindre(bras.vue);
    const hx = cHalo.getContext('2d');
    hx.clearRect(0, 0, cHalo.width, cHalo.height); hx.globalCompositeOperation = 'lighter';
    for (const [flou, force] of [[6, .7], [24, 1]]) { hx.filter = `blur(${flou}px)`; hx.globalAlpha = force; hx.drawImage(lum, S.corps.x, S.corps.y); }
    hx.filter = 'none'; hx.globalAlpha = 1; hx.globalCompositeOperation = 'source-over';
    tete(); cran = -1;
    corps.classList.add('sk-la');
  }
  // p : la part allumée, depuis « de » (0 à 1)
  function aureole(p, de = 0) {
    const cx = cAur.getContext('2d'), B = S.aur;
    cx.clearRect(0, 0, cAur.width, cAur.height);
    cx.save(); cx.translate(B.x, B.y);
    cx.drawImage(aur[0], 0, 0); cx.globalAlpha = .13; cx.drawImage(aur[1], 0, 0); cx.globalAlpha = 1;
    if (p > 0) {
      const a = arc(K.ANNEAU, de, de + p, 1.4);
      cx.save(); cx.beginPath(); cx.moveTo(a.x, a.y); a.points.forEach(q => cx.lineTo(q[0], q[1])); cx.closePath(); cx.clip();
      cx.drawImage(aur[1], 0, 0); cx.restore();
      if (p < 1) {
        const [x, y] = arc(K.ANNEAU, de, de + p, 1).points.pop(), g = cx.createRadialGradient(x, y, 0, x, y, 9), c = T.map(v => Math.round(255 * v ** (1 / 2.2))).join(',');
        g.addColorStop(0, '#fff'); g.addColorStop(.28, `rgba(${c},.95)`); g.addColorStop(1, `rgba(${c},0)`);
        cx.fillStyle = g; cx.fillRect(x - 9, y - 9, 18, 18);
      }
    }
    cx.restore();
  }

  // ── Ses mouvements ──
  const tient = () => !!(holo && holo.g) || !!bras.quoi || !!bras.vue;   // un fichier au-dessus de sa main, ou le bras pas encore redescendu
  const occupe = () => garde.etat !== 'calme' || tient() || fixe.matches || document.body.classList.contains('phospho-au-lit');
  function montrer(nom, i) { if (i !== M.vue[nom]) { M.vue[nom] = i; repeindre(place(nom)); } }
  function hocher(k) { if (k !== M.hoche) { M.hoche = k; if (pl.hoche) tete(); } }
  function arreter() { hocher(0); M.va = {}; for (const nom of K.SKM_NOMS) montrer(nom, 0); M.choc = -1e9; }
  function geste(nom, now) {
    if (!M.pl[nom] || M.va[nom] || occupe() || D.etat || M.va.coeur || (nom === 'coeur' && (M.va.salut || M.va.main))) return false;
    M.va[nom] = { t: now, fin: Infinity };
    if (nom === 'salut') toiFin = now + 3200;
    return true;
  }
  // b : où en est le rythme, ou null
  function bouger(now, b) {
    const libre = !occupe() && !D.etat, phrase = b === null ? -1 : Math.floor(b / 16) % 4;
    if (M.pl.pied && now - M.piedA >= K.SKM.PAS_PIED) {                // le pied à chaque image de l'écran, comme dans la chambre
      M.piedA = now;
      const i = M.vue.pied;
      montrer('pied', M.va.coeur ? 0 : K.piedOu(K.mouvN('pied', M.pl.pied), libre && phrase !== 3 ? b : null, i));
      if (i && !M.vue.pied && libre && b !== null) M.choc = now;
    }
    if (now - M.pasA < K.SKM.PAS) return;
    M.pasA = now;
    hocher(libre && b !== null ? K.hoche(b) : 0);
    if (M.coucou && now > M.coucou && libre && M.pl.salut && geste('salut', now)) {
      M.coucou = 0;
      try { localStorage.setItem('skip-coucou-tableau', String(Date.now())); } catch (_) {}
    }
    // Les doigts : de temps en temps ; une phrase sur quatre, ils remplacent le pied, une vague par mesure
    const mesure = b === null ? -1 : Math.floor(b / 4);
    if (phrase === 3 ? mesure !== M.mesure : now > M.main) { if (M.main || phrase === 3) geste('main', now); M.main = now + 9000 + Math.random() * 14000; }
    M.mesure = mesure;
    for (const nom of ['main', 'coeur', 'salut']) {
      const v = M.va[nom];
      if (!v) continue;
      const e = now - v.t;
      if (v.fin === Infinity && (!libre || nom === 'coeur' && e > 2800 && (!pres || e > 7000))) v.fin = Math.max(e, nom === 'coeur' ? K.SKM.MONTE : K.SKM.SALUT);
      const o = K.mouvOu(nom, e, v.fin);
      montrer(nom, o.image);
      if (o.fini) delete M.va[nom];
    }
  }
  // Phospho posé contre lui, une fois que tu l'as lâché : il est gêné, et Skip met la main sur son cœur
  function proche(now) {
    const e = document.getElementById('bonhomme'), r = e && !e.hidden && e.getBoundingClientRect(), s = souffle.getBoundingClientRect();
    pres = !!r && !!r.width && Math.hypot((r.left + r.right - s.left - s.right) / 2, Math.max(0, s.top + s.height * .45 - r.bottom, r.top - s.bottom)) < s.width * .5 + r.width * .4;
    if (!pres) { presDit = false; return; }
    if (presDit || e.classList.contains('drag') || occupe() || now - rougi < 4000 || !window.phospho) return;
    presDit = true; rougi = now;
    window.phospho.react('gene', 'gene', 3200); geste('coeur', now);
  }

  // ── Le fichier qu'il inspecte ── Le bras : les images de skip_geste.js ; l'hologramme : skHolo (skip_fichier.js).
  function lever(quoi) { bras.quoi = bras.pl && !fixe.matches ? quoi : ''; bras.t = performance.now(); }
  function brasPeindre(i) {
    const Z = K.SKB, c = {};
    if (i) S.couches.forEach((k, j) => { c[k] = K.bout(bras.pl, i * Z.l, j * Z.h, Z.l, Z.h); });
    [cBras, cBrasLum].forEach((cv, k) => {
      if (cv.width !== Z.l) { cv.width = Z.l; cv.height = Z.h; }
      const cx = cv.getContext('2d');
      if (!i) { cx.clearRect(0, 0, Z.l, Z.h); return; }
      const im = cx.createImageData(Z.l, Z.h);
      if (k) K.lumiere(c.lum, T, im.data); else K.peindre(c, T, FEU, im.data, Z);
      cx.putImageData(im, 0, 0);
    });
  }
  function brasTour(now) {
    if (!bras.quoi || now - bras.pasA < K.SKB.PAS) return;
    bras.pasA = now;
    const g = K.gesteOu(bras.quoi, Math.max(0, now - bras.t)), avant = bras.vue;
    if (g.image !== avant) {
      bras.vue = g.image; brasPeindre(g.image);
      if (!avant || !g.image) repeindre({ x: 0, y: K.SKB.y, l: K.SKB.l + K.SKB.x, h: K.SKB.h });
    }
    if (g.fini) bras.quoi = '';
  }
  function inspecter(objet, fin) {
    if (!holo) holo = K.holo(souffle.querySelector('.sk-fiche'), lever, louche => {
      const st = getComputedStyle(document.body);
      return { cle, sig: st.getPropertyValue(louche ? '--amb' : '--grn').trim(), encre: st.getPropertyValue('--ink').trim() || '#fff' };
    }, () => fixe.matches);
    if (objet && D.etat) danseFin(performance.now());
    if (objet) arreter();
    holo.dit(objet, fin);
  }

  // ── La danse ── Les images sont lues une par une et coloriées tout de suite, à sa taille à l'écran : [métal, lumières et leur halo].
  // D'abord une sur huit : il peut déjà danser, par à-coups ; puis celles d'entre-deux arrivent pendant qu'il danse.
  const souffler = () => new Promise(r => setTimeout(r, 8));
  function danseOublier() { if (D.etat) danseFin(performance.now()); D.im = null; }
  async function danseCharger() {
    if (D.charge || D.im || performance.now() < D.plusTard) return;
    D.charge = true;
    const couleur = cle, Z = K.SKD, tout = Z.n + Z.entree, im = [], vues = new Set(), lues = new Map(), k = Math.min(1, souffle.clientHeight * (window.devicePixelRatio || 1) / Z.h), l = Math.round(Z.l * k), h = Math.round(Z.h * k);
    const reduire = (src, f) => { const cv = document.createElement('canvas'); cv.width = l; cv.height = h; f(cv.getContext('2d'), src); return cv; };
    try {
      for (const saut of [8, 4, 2, 1]) for (let i = 0; i < tout; i += saut) if (!vues.has(i)) vues.add(i);
      const ordre = [...vues], lire = j => { if (j < tout && !lues.has(j)) { const q = K.planche(K.danseNom(ordre[j])); q.catch(() => {}); lues.set(j, q); } return lues.get(j); };
      for (let j = 0; j < tout; j++) {
        lire(j + 1); lire(j + 2);                                      // les deux suivantes arrivent pendant qu'il colorie celle-ci
        const i = ordre[j], p = await lire(j), c = {}, n = Z.l * Z.h;
        lues.set(j, null);
        if (p.l !== Z.l || p.h !== Z.h * S.couches.length) throw new Error('taille');
        S.couches.forEach((nom, j) => { c[nom] = p.g.subarray(j * n, (j + 1) * n); });
        await souffler();
        const m = reduire(K.toile(Z, d => K.peindre(c, T, FEU, d, Z)), (x, s) => x.drawImage(s, 0, 0, l, h));
        await souffler();
        const e = reduire(K.toile(Z, d => K.lumiere(c.lum, T, d)), (x, s) => { x.globalAlpha = .5; x.filter = 'blur(9px)'; x.drawImage(s, 0, 0, l, h); x.filter = 'none'; x.globalAlpha = 1; x.drawImage(s, 0, 0, l, h); });
        if (cle !== couleur || (D.pret ? D.im !== im : !K.danseQui())) break;   // la couleur ou le morceau a changé, ou il a tout oublié
        im[i] = [m, e];
        if (i === 0) im.length = tout;
        if (j === Math.ceil(tout / 8) - 1) { D.im = im; D.pret = true; D.finA = performance.now(); for (const cv of [cDanse, cDanseLum]) { cv.width = l; cv.height = h; } }
        await souffler();
      }
    } catch (_) { D.plusTard = performance.now() + 120000; }          // pas là : il se contente de taper du pied
    D.charge = D.pret = false;
  }
  function danseMontrer(i) {
    while (i > 0 && !D.im[i]) i--;                                     // pas encore coloriée : celle d'avant
    if (i === D.vue) return;
    D.vue = i;
    [cDanse, cDanseLum].forEach((cv, k) => { const cx = cv.getContext('2d'); cx.clearRect(0, 0, cv.width, cv.height); cx.drawImage(D.im[i][k], 0, 0); });
  }
  function danseScene(on) { scene.hidden = !on; souffle.classList.toggle('sk-danse-on', on); if (!on) D.vue = -1; }
  function danseFin(now) { D.etat = ''; D.pas = 0; D.finA = now; danseScene(false); }
  function danser(now) {
    const net = occupe(), b = K.rythme(now, 8), veut = !net && !!K.danseQui() && b !== null && lecture(now).joue;
    if (!D.etat) {
      if (!veut) { if (D.im && now - D.finA > K.SKD.OUBLI) D.im = null; return; }
      if (!D.im) { danseCharger(); return; }
      D.finA = now;
      if (!K.danseEntre(b) || M.va.salut || M.va.coeur) return;
      arreter(); K.danseDebut(D, b); danseMontrer(K.SKD.n); danseScene(true); K.danseDit();
    }
    if (net) { danseFin(now); return; }
    D.finA = now;
    const i = K.danseSuite(D, now, b, veut);
    if (i === -1) danseFin(now); else if (i !== null) danseMontrer(i);
  }
  // Les 4 traits tournent dans le plan de l'auréole, un coup d'élan à chaque temps. Pendant la danse, l'auréole suit sa tête.
  function tournerArcs(dt) {
    arcs.elan *= Math.exp(-dt / .22);
    if (!fixe.matches) arcs.a = (arcs.a + dt * (alerte() ? 1.5 : .13 + 1.1 * arcs.elan)) % (2 * Math.PI);
    const [dx, dy] = D.etat && D.vue >= 0 ? K.SKD.TETE[D.vue] : [0, 0], m = K.anneauTourne(arcs.a).map(x => x.toFixed(4)).join(',');
    const v = `translate(${(dx / S.aur.l * 100).toFixed(2)}%,${(dy / S.aur.h * 100).toFixed(2)}%) matrix(${m},0,0)`;
    if (v === arcs.vu) return;
    arcs.vu = v; cArcs.style.transform = v;
    cAur.style.transform = dx || dy ? `translate(${(dx / cAur.width * 100).toFixed(2)}%,${(dy / cAur.height * 100).toFixed(2)}%)` : '';
  }

  // ── Ce qui se passe ──
  const alerte = () => garde.etat === 'menace' || garde.etat === 'garde';
  function lecture(now) {
    let s = null; try { s = state; } catch (_) {}
    const joue = !!s && !!s.track && (s.music_on === true || (s.music_on == null && !!s.playing)), pos = Number(s && s.position) || 0;
    if (pos !== lu.pos || !joue) lu = { pos, t: now };               // la position n'arrive que par moments : on la prolonge, sauf en pause
    return { joue, part: s && s.track ? part(pos + (now - lu.t) / 1000, Number(s.duration) || 0) : 0 };
  }
  // Le dashboard est-il devant ? Pas derrière la chambre, la ville, Valorant...
  function visible() {
    if (document.hidden) return false;
    const r = panneau.getBoundingClientRect();
    if (!r.width || r.bottom < 0 || r.top > innerHeight) return false;
    return !/(^|\s)(chambre-open|labo-open|ville-open|dressing-open|valo-show|ry-ici)(\s|$)/.test(document.body.className);
  }
  function cible(now) {
    const toi = vise(S, 0, 0);
    if (alerte() || oeil || now < toiFin) return toi;
    if (garde.etat === 'analyse') return fixe.matches ? (garde.objet ? [3, 3] : toi) : garde.objet ? K.lit(now - garde.t) : K.balaye(now - garde.t);
    const jeu = window.phosphoJeu && window.phosphoJeu.regard;             // cache-cache (phospho/cachecache.js) : il le cherche partout
    if (jeu) return jeu === 'toi' ? toi : K.balaye(now * .62);
    if (now > prochain) { if (prochain) toiFin = now + 2200 + Math.random() * 2600; prochain = now + 15000 + Math.random() * 30000; }
    const p = document.getElementById('bonhomme'), r = p && !p.hidden && p.getBoundingClientRect();
    if (!r || !r.width) return toi;
    const c = corps.getBoundingClientRect();
    return vise(S, (r.left + r.right - c.left - c.right) / 2, r.top + r.height * .35 - (c.top + c.height * .17));
  }
  // Le dashboard s'affiche : coucou, une fois par demi-heure
  function arriver(now) {
    let vu = 0; try { vu = Number(localStorage.getItem('skip-coucou-tableau')) || 0; } catch (_) {}
    M.coucou = Date.now() - vu > K.SKM.COUCOU ? now + 1500 : 0;
    if (garde.objet) inspecter(garde.objet);                          // il inspectait déjà, derrière un autre écran
  }
  function image(now) {
    raf = requestAnimationFrame(image);
    const dt = avant ? Math.min(.2, (now - avant) / 1000) : 0, calme = fixe.matches;
    avant = now;
    let niveau = 0; try { niveau = borne(Number(state.level_peak ?? state.level) || 0, 0, 1); } catch (_) {}
    const coup = K.pouls(pouls, niveau, dt);                           // ce qui dépasse de la basse ambiante (SK_POULS, skip.js)
    if (niveau > .03) son = now;
    const silence = calme || now - son > 1000;
    repos += ((silence ? 1 : 0) - repos) * (1 - Math.exp(-dt / (silence ? .6 : .05)));
    const voix = K.parle();                                           // la force de sa voix (0 à 1), null quand il se tait
    if (voix !== null) { toiFin = now + 900; prochain = Math.max(prochain, now + 9000); }
    danser(now);
    const b = K.rythme(now), noir = !calme && garde.etat === 'calme' && !D.etat && !tient() && voix === null && K.coupure(struct.d, (now - struct.t) / 1000);
    if (noir !== eteint) { eteint = noir; corps.classList.toggle('sk-eteint', noir); }
    if (!noir) { if (garde.etat !== 'calme' || tient()) arreter(); else if (!D.etat) bouger(now, b); }
    if (!noir && !D.etat && now - pasA > 48) {
      pasA = now;
      const la = K.nuque(cible(now)), neuf = calme ? la.map(Math.round) : K.pas(ici, la);
      if (neuf[0] !== ici[0] || neuf[1] !== ici[1]) { ici = neuf; tete(); }
    }
    brasTour(now);
    if (holo) holo.tour(now);
    if (garde.etat === 'analyse' && now - tourneA > K.SKG.PAS) {      // pendant une analyse, l'auréole est un arc qui tourne
      if (!calme && tourneA) tourne = (tourne + Math.min(200, now - tourneA) / K.SKG.TOUR) % 1;
      tourneA = now; cran = -1; aureole(K.SKG.ARC, tourne);
    }
    phase = (phase + dt * (garde.etat === 'menace' || pres ? 112 : 58) / 60) % 1;
    const bat = .7 + .3 * K.bat(phase), coeur = noir ? 0 : calme ? .8 : voix !== null ? .35 + .65 * voix : alerte() ? .5 + .5 * K.bat(phase) : repos * bat + (1 - repos) * K.coeurDe(coup);
    if (now > cligne + 130) { cligne = 0; if (!calme && !noir && !alerte() && Math.random() < dt / 5) cligne = now; }
    const yeux = (voix !== null && !calme ? .45 + .55 * voix : cligne ? 0 : 1).toFixed(1), halo = K.haloDe(coeur, noir || calme || voix !== null || alerte() ? 0 : coup * (1 - repos)).toFixed(2), cleVu = coeur.toFixed(2) + halo + yeux;
    if (cleVu !== vu) { vu = cleVu; cLum.style.opacity = cDanseLum.style.opacity = cBrasLum.style.opacity = coeur.toFixed(2); cHalo.style.opacity = halo; cYeux.style.opacity = yeux; }
    const o = (.75 * Math.exp(-(now - M.choc) / 170)).toFixed(2);
    if (o !== M.chocVu) { M.chocVu = o; choc.style.opacity = o; }
    if (noir) return;                                                 // figé pendant le coup de noir
    tournerArcs(dt);
    if (calme) return;
    const v = (D.pas ? `translateX(${(-COTE * D.pas).toFixed(1)}px) ` : '') + K.souffle(air, dt, false, D.etat ? null : b);
    if (v !== souffleVu) { souffleVu = v; souffle.style.transform = v; }
  }
  // Quatre fois par seconde : images, couleur, auréole ; et l'animation seulement quand on le voit
  function tour() {
    const now = performance.now(), ici_ = visible();
    if (!ici_) {
      if (raf) { cancelAnimationFrame(raf); raf = 0; avant = 0; }
      if (D.im && now - D.finA > K.SKD.OUBLI) danseOublier();         // caché : il garde ses images 30 s
      return;
    }
    if (!pl) { if (now > essaiA) charger(); return; }
    const c = (document.body.classList.contains('valo') ? 'valo' : document.body.dataset.couleur || 'vert') + (alerte() ? ' alerte' : '');
    if (c !== cle) { cle = c; colorier(); }
    const p = alerte() ? 1 : lecture(now).part, n = Math.round(p * 360);
    if (n !== cran && garde.etat !== 'analyse') { cran = n; aureole(p); }
    const etat = garde.etat === 'calme' && window.phosphoJeu && window.phosphoJeu.on ? 'Cherche' : MOTS[garde.etat];   // cache-cache
    if (mot.textContent !== etat) mot.textContent = etat;
    proche(now);
    if (!raf) { arriver(now); raf = requestAnimationFrame(image); }
  }
  function surGarde(d) {
    if (!d || !MOTS[d.etat] || (d.n === garde.n && d.etat === garde.etat)) return;
    if (d.etat === 'calme' && garde.etat !== 'calme') toiFin = performance.now() + 2600;
    const now = performance.now(), objet = d.etat === 'analyse' && /^[a-z0-9]{1,7}$/.test(d.objet || '') ? d.objet : null, change = objet !== garde.objet;
    garde = { etat: d.etat, n: d.n, objet, t: d.etat === garde.etat && !change ? garde.t : now };
    if (S && change && (raf || !objet)) inspecter(objet, d.etat === 'menace' ? 'louche' : d.fin);
    mot.textContent = MOTS[d.etat];
    panneau.classList.toggle('sk-alerte', alerte());
    prise.setAttribute('aria-label', alerte() ? 'Skip : ouvrir Sécurité Windows' : 'Skip : passer au morceau suivant');
    prise.title = alerte() ? 'Ouvrir Sécurité Windows' : 'Clic : morceau suivant';
  }
  const envoyer = url => fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }).catch(() => {});
  prise.addEventListener('click', () => {
    const now = performance.now();
    toiFin = now + 2400; cligne = now;
    if (now - clicA < 900 || !S) return;
    if (alerte()) { clicA = now; envoyer('/api/skip/garde/vu'); }
    else if (lecture(now).joue) { clicA = now; envoyer('/api/skip/suivant'); }
    else geste('salut', now);                                         // rien ne joue : il te fait coucou
  });
  prise.addEventListener('pointerenter', () => { oeil = true; });
  prise.addEventListener('pointerleave', () => { oeil = false; });
  window.addEventListener('boxscreen:beat', () => { arcs.elan = Math.min(1, arcs.elan + .55); });
  window.addEventListener('boxscreen:structure', e => { const d = e.detail; struct = { d: d && d.ok ? d : null, t: performance.now() }; });
  window.addEventListener('boxscreen:skip_dit', () => { toiFin = performance.now() + 2000; });   // le temps que le son arrive ; ensuite, tant qu'il chante
  window.addEventListener('boxscreen:skip_garde', e => surGarde(e.detail));
  async function lireGarde() {
    if (document.hidden) return;
    try { const r = await fetch('/api/skip/garde', { cache: 'no-store' }); if (r.ok) surGarde(await r.json()); } catch (_) {}
  }
  lireGarde(); setInterval(lireGarde, 20000);
  setInterval(tour, 250);
})();
