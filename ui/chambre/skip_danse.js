  // ── Skip essaie de danser (17 décembre, demande de Hedi) : sur ton morceau le plus écouté, et sur le chouchou de Phospho ──
  // La danse du robot, tout son corps calculé en 3D (skip/danseaa.webp à danseb..webp : skip/source/danse_lib.py) : 32 images en
  // boucle sur 4 temps, puis 6 images pour y entrer (à l'envers pour en sortir). Quel morceau : « skip » dans les goûts de Phospho
  // (phospho_gouts.py : « hedi », « phospho » ou rien), reçu par boxscreen:gouts.
  // Il danse dans un plan à part, plus large que lui ; pendant ce temps son corps normal est caché, son auréole suit sa tête.
  // Il essaie : toutes les 8 mesures il se perd un temps, puis il se rattrape. Une alerte, un fichier à inspecter : il s'arrête net.
  // Le mur est tout près de son bras : il s'en écarte de ECART pixels en entrant, et y revient à la fin.
  // Les images ne sont lues qu'au moment de danser, et oubliées 30 s après.
  const SKD = { x: -48, y: 0, l: 520, h: 779, n: 32, entree: 6, OUBLI: 30000, ECART: 72,
    TETE: [[0.9,9.7],[7.1,8.7],[11.5,6.7],[15.2,4.9],[19.8,4.2],[25.9,5],[32.7,7],[38.3,9.1],[40.7,10.1],[39.2,9.2],[35,7.1],[29.9,5.2],[25.3,4.5],[21.3,5.1],[17.3,6.9],[12.3,8.8],[5.7,9.7],[-2,8.8],[-9.8,6.9],[-16.9,5.1],[-22.7,4.5],[-27.3,5.3],[-30.6,7.3],[-32.6,9.4],[-33.5,10.4],[-33.7,9.5],[-33.2,7.4],[-31.7,5.5],[-28.6,4.8],[-23.3,5.3],[-15.9,7],[-7.3,8.9],[-0.1,0.5],[-0.2,1.8],[-0.2,3.6],[0,5.6],[0.3,7.6],[0.7,9.1]] };   // où va sa tête, image par image (pixels)
  const skDanseNom = i => 'danse' + String.fromCharCode(97 + Math.floor(i / 26), 97 + i % 26);
  // Il se perd au temps 28 de chaque tour de 32, reste figé un temps, et se rattrape au suivant.
  function skDanseTemps(b) { const q = ((b % 32) + 32) % 32; return q < 28 || q >= 30 ? b : b - q + (q < 29 ? 28 : 28 + 2 * skDoux(q - 29)); }
  const skDanseImage = b => { const f = skDanseTemps(b) / 4; return Math.min(SKD.n - 1, Math.floor((f - Math.floor(f)) * SKD.n)); };
  // La suite de la danse, sans rien dessiner : aussi pour Skip sur le dashboard (ui/tableau/skip_tableau.js), chacun avec son état D
  // { etat: entre, danse, finit ou sort, t, f, b, pas }. b : où en est le rythme, ou null ; veut : le morceau joue toujours.
  const skDanseEntre = b => ((b % 4) + 4) % 4 >= 3;                    // il entre sur le dernier temps de la mesure
  function skDanseDebut(D, b) { D.etat = 'entre'; D.b = Math.floor(b / 4) * 4 + 4; D.f = 0; D.t = 0; }
  // L'image à montrer, null : garder la même, -1 : c'est fini.
  function skDanseSuite(D, t, b, veut) {
    const dt = D.t ? Math.min(100, t - D.t) : 16; D.t = t;
    if (D.etat === 'entre') {
      if (b === null || !veut) { D.etat = 'sort'; D.f = SKD.n; return null; }
      D.pas = skDoux(b - D.b + 1);
      if (b < D.b) return SKD.n + Math.max(0, Math.min(SKD.entree - 1, Math.floor((b - D.b + 1) * SKD.entree)));
      D.etat = 'danse'; D.pas = 1;
    }
    if (D.etat === 'danse') {
      if (veut) return D.f = skDanseImage(b);
      D.etat = 'finit';
    }
    if (D.etat === 'finit') {                                          // la musique s'arrête : il finit son pas, puis il revient à sa pose
      D.f += dt / 32;
      if (D.f < SKD.n) return Math.floor(D.f);
      D.etat = 'sort';
    }
    D.f += dt / 55;
    const i = Math.floor(D.f) - SKD.n;
    D.pas = Math.min(D.pas, 1 - skDoux((D.f - SKD.n) / SKD.entree));
    return i >= SKD.entree ? -1 : SKD.n + SKD.entree - 1 - Math.max(0, i);
  }
  const skScene = document.createElement('div');
  skScene.className = 'ch-flat ch-sk-plan ch-sk-scene'; skScene.setAttribute('aria-hidden', 'true'); skScene.hidden = true;
  Object.assign(skScene.style, { left: `calc(100% - ${SKIP.x + SKIP.l / 2 - SKD.x / SKIP.ech}px)`, bottom: SKIP.bas + 'px', width: SKD.l / SKIP.ech + 'px', height: SKIP.h + 'px', transform: `translateZ(${SKIP.z + 1}px)`, transformOrigin: 'center bottom' });
  world.append(skScene);
  const skDToiles = ['', 'ch-sk-feu', 'ch-sk-lum'].map(c => { const cv = document.createElement('canvas'); cv.className = c; cv.width = cv.height = 1; Object.assign(cv.style, { left: 0, top: 0, width: '100%', height: '100%' }); skScene.appendChild(cv); return cv; });
  const skDHalo = document.createElement('canvas');
  skDHalo.width = SKD.l >> 2; skDHalo.height = SKD.h >> 2; Object.assign(skDHalo.style, { left: 0, top: 0, width: '100%', height: '100%' });
  skScene.insertBefore(skDHalo, skDToiles[2]);
  const skD = { qui: null, etat: '', pl: null, charge: false, plusTard: 0, finA: 0, vue: -1, cle: '', im: null, t: 0, f: 0, b: 0, pas: 0 };
  const skipDanseOn = () => skD.etat !== '';
  window.addEventListener('boxscreen:gouts', e => { skD.qui = (e.detail && e.detail.skip) || null; });
  async function skipDanseCharger() {
    if (skD.charge || skD.pl || performance.now() < skD.plusTard) return;
    skD.charge = true;
    try {
      const pl = await Promise.all(SKD.TETE.map((_, i) => skipLirePlanche(skDanseNom(i))));
      if (pl.some(p => p.l !== SKD.l || p.h !== SKD.h * 5)) throw new Error('taille');
      skD.pl = pl; skD.finA = performance.now();
    } catch (_) { skD.plusTard = performance.now() + 120000; }         // pas encore calculées : il se contente de taper du pied
    skD.charge = false;
  }
  function skipDansePeindre(i) {
    if (i === skD.vue && skD.cle === skCle) return;
    skD.vue = i; skD.cle = skCle;
    const n = SKD.l * SKD.h, c = skD.pl[i].c || (skD.pl[i].c = {}), cx = skDToiles.map(cv => { if (cv.width !== SKD.l) { cv.width = SKD.l; cv.height = SKD.h; } return cv.getContext('2d'); });
    SKIP.couches.forEach((k, j) => { c[k] = skD.pl[i].g.subarray(j * n, (j + 1) * n); });
    skD.im = skD.im || cx[0].createImageData(SKD.l, SKD.h);
    skipPeindre(c, skT, SK_FEU[0], skD.im.data, SKD); cx[0].putImageData(skD.im, 0, 0);
    skipPeindre(c, skT, SK_FEU[1], skD.im.data, SKD); cx[1].putImageData(skD.im, 0, 0);
    skipLumiere(c.lum, skT, skD.im.data); cx[2].putImageData(skD.im, 0, 0);
    const hx = skDHalo.getContext('2d');                               // le halo de ses lumières, comme skipHalo (skip.js), en plus petit
    hx.globalCompositeOperation = 'copy'; hx.filter = 'blur(4px)'; hx.drawImage(skDToiles[2], 0, 0, skDHalo.width, skDHalo.height); hx.filter = 'none';
    [skArc.dx, skArc.dy] = SKD.TETE[i];
  }
  function skipDanseMontre(on) { skScene.hidden = !on; skEl.classList.toggle('ch-sk-cache', on); if (!on) { skArc.dx = skArc.dy = 0; skD.vue = -1; } }
  function skipDanseFin(now) { if (!skD.etat) return; skD.etat = ''; skD.finA = now; skD.pas = 0; skipDanseMontre(false); }
  function skipDanseDit() {
    try { if (localStorage.getItem('skip-danse-vu')) return; localStorage.setItem('skip-danse-vu', '1'); } catch (_) { return; }
    if (window.phospho && skPhospho()) window.phospho.dire('Hedi, regarde, Skip essaie de danser !', 6000);
  }
  // À chaque image (skipVit)
  function skipDanseTour(t) {
    const net = !!skB.quoi || !!skB.vue || !!skF.g || skG.etat !== 'calme' || skDort() || still.matches, b = skipRythme(t, 8);
    const veut = !net && !!skCorps && !!skD.qui && b !== null && skipLecture(t).joue;
    if (!skD.etat) {
      if (!veut) { if (skD.pl && t - skD.finA > SKD.OUBLI) { skD.pl = null; skD.im = null; } return; }
      if (!skD.pl) { skipDanseCharger(); return; }
      skD.finA = t;
      if (!skDanseEntre(b) || skM.va.salut || skM.va.coeur) return;   // il entre sur le dernier temps de la mesure
      skipMouvStop(); skDanseDebut(skD, b);
      skipDansePeindre(SKD.n); skipDanseMontre(true); skipDanseDit();
    }
    if (net) { skipDanseFin(t); return; }
    const i = skDanseSuite(skD, t, b, veut);
    if (i === -1) skipDanseFin(t); else if (i !== null) skipDansePeindre(i);
  }
