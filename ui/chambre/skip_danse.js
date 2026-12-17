  // ── Skip essaie de danser (17 décembre, demande de Hedi) : sur ton morceau le plus écouté, et sur le chouchou de Phospho ──
  // Tout son corps calculé en 3D (skip/source/danse_lib.py), pile en rythme, la tête qui hoche à chaque temps, mais il ne sait pas
  // quoi faire de son corps (choix de Hedi) : 64 images en boucle sur 8 temps (skip/pasaa.webp à pascr.webp), puis 6 images pour y
  // entrer (à l'envers pour en sortir). Quel morceau : « skip » dans les goûts de Phospho
  // (phospho_gouts.py : « hedi », « phospho » ou rien), reçu par boxscreen:gouts.
  // Il danse dans un plan à part, plus large que lui ; pendant ce temps son corps normal est caché, son auréole suit sa tête.
  // Une alerte, un fichier à inspecter : il s'arrête net.
  // Le mur est tout près de son bras : il s'en écarte de ECART pixels en entrant, et y revient à la fin.
  // Les images ne sont lues qu'au moment de danser, et oubliées 30 s après.
  const SKD = { x: -48, y: 0, l: 520, h: 779, double: false, n: 64, temps: 8, entree: 6, OUBLI: 30000, ECART: 72,
    TETE: [[1.6,7.1],[2.7,5.8],[5.3,5.1],[8.5,4.7],[10.5,4.7],[11.7,4.7],[12.3,4.8],[13.7,5.2],[16.8,7],[13.3,5.7],[19.4,5.3],[32.2,5.1],[34.3,5.1],[31.6,4.9],[28.6,4.8],[26.3,5.3],[24.6,7],[21,5.7],[-0.4,5],[-30.1,5.2],[-38.4,5.4],[-39.5,5.4],[-40,5.5],[-38.3,6],[-33.1,7.8],[-35,6.5],[-28.8,5.5],[-15.9,5],[-9.6,4.9],[-6.9,4.9],[-3.9,4.9],[0.9,5.4],[8.5,7.2],[8.3,5.9],[17.4,5.3],[33,5.2],[39,5.3],[40.1,5.4],[40.7,5.4],[41.6,5.9],[42.7,7.7],[40.4,6.4],[18.5,5.2],[-11.9,4.5],[-20.8,4.4],[-23.5,4.6],[-26.4,4.7],[-27.7,5.4],[-25.9,7.5],[-31.7,6.3],[-22.7,5.4],[2.1,4.6],[9.2,4.4],[8.1,4.4],[7.5,4.4],[8.4,4.9],[10.8,6.8],[10.9,5.5],[2,5],[-11.5,4.9],[-13.5,4.9],[-10.7,4.9],[-7.8,4.9],[-3.9,5.3],[0.1,0.3],[0.4,1.3],[0.7,2.6],[1,4.1],[1.3,5.5],[1.5,6.6]] };   // où va sa tête, image par image (pixels)
  // Deux fois plus fluide : une image d'entre-deux après chacune des 64 (skip/pasaai.webp à pascli.webp). i : la même, en plus fin.
  const SKD_ENTRE = [[2.1,6.4],[3.8,5.4],[6.9,4.9],[9.7,4.7],[11.2,4.7],[12,4.7],[12.8,4.9],[15,5.8],[15,6.3],[14.4,5.4],[26.2,5.2],[35.3,5.1],[33,5],[30.1,4.9],[27.4,4.9],[25.4,5.9],[22.8,6.2],[13.8,5.2],[-16.7,5.1],[-37.1,5.3],[-39,5.4],[-39.8,5.5],[-39.5,5.6],[-36.3,6.7],[-34.2,7.1],[-33.4,6],[-22.4,5.2],[-11.2,4.9],[-8.3,4.9],[-5.4,4.9],[-1.8,5],[4.3,6],[8.3,6.5],[11.1,5.5],[25.4,5.2],[37.9,5.3],[39.6,5.4],[40.5,5.4],[41.1,5.6],[42.1,6.6],[41.6,7],[33.2,5.8],[1.7,4.8],[-19.1,4.4],[-22.1,4.5],[-25,4.6],[-27.3,4.9],[-27.3,6.2],[-29,6.8],[-30.4,5.8],[-10.4,4.9],[9.2,4.5],[8.6,4.4],[7.7,4.4],[7.7,4.6],[9.4,5.6],[10.8,6.1],[8.1,5.2],[-5.4,4.9],[-14.4,4.9],[-12.1,4.9],[-9.3,4.9],[-6,5],[-1.4,6]];
  function skDanseDouble() {
    if (SKD.double) return;
    Object.assign(SKD, { double: true, n: 128, TETE: SKD_ENTRE.flatMap((v, i) => [SKD.TETE[i], v]).concat(SKD.TETE.slice(64)) });
  }
  fetch('/skip/pascli.webp').then(r => { if (r.ok) skDanseDouble(); }).catch(() => {});   // la dernière d'entre-deux est là : toutes y sont
  function skDanseNom(i) {
    const entre = SKD.double && i < SKD.n && i % 2, j = !SKD.double ? i : i < SKD.n ? i >> 1 : i - SKD.n / 2;
    return 'pas' + String.fromCharCode(97 + Math.floor(j / 26), 97 + j % 26) + (entre ? 'i' : '');
  }
  const skDanseImage = b => { const f = b / SKD.temps; return Math.min(SKD.n - 1, Math.floor((f - Math.floor(f)) * SKD.n)); };
  // La suite de la danse, sans rien dessiner : aussi pour Skip sur le dashboard (ui/tableau/skip_tableau.js), chacun avec son état D
  // { etat: entre, danse, finit ou sort, t, f, b, pas }. b : où en est le rythme, ou null ; veut : le morceau joue toujours.
  const skDanseEntre = b => { const n = SKD.temps; return ((b % n) + n) % n >= n - 1; };   // il entre sur le dernier temps de la boucle
  function skDanseDebut(D, b) { D.etat = 'entre'; D.b = (Math.floor(b / SKD.temps) + 1) * SKD.temps; D.f = 0; D.t = 0; }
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
      D.f += dt * SKD.n / 2048;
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
  // D'abord une image sur deux : il peut danser ; celles d'entre-deux arrivent une par une pendant qu'il danse.
  async function skipDanseCharger() {
    if (skD.charge || skD.pl || performance.now() < skD.plusTard) return;
    skD.charge = true;
    try {
      const pl = [], tout = SKD.TETE.map((_, i) => i), entre = i => SKD.double && i < SKD.n && i % 2;
      const lire = async i => { const p = await skipLirePlanche(skDanseNom(i)); if (p.l !== SKD.l || p.h !== SKD.h * 5) throw new Error('taille'); pl[i] = p; };
      await Promise.all(tout.filter(i => !entre(i)).map(lire));
      skD.pl = pl; skD.finA = performance.now();
      for (const i of tout.filter(entre)) { if (skD.pl !== pl) break; await lire(i); }
    } catch (_) { skD.plusTard = performance.now() + 120000; }         // pas encore calculées : il se contente de taper du pied
    skD.charge = false;
  }
  // Le contour lumineux (skipContre) : presque que des zéros, on n'en garde que les points qui comptent
  const skDContre = new Float32Array(SKD.l * SKD.h);
  function skDanseContre(p, forme) {
    if (!p.contre) { const o = skipContre(forme, SKD), ou = []; for (let i = 0; i < o.length; i++) if (o[i]) ou.push(i); p.contre = [Uint32Array.from(ou), Float32Array.from(ou, i => o[i])]; }
    const [ou, v] = p.contre;
    skDContre.fill(0);
    for (let i = 0; i < ou.length; i++) skDContre[ou[i]] = v[i];
    return skDContre;
  }
  function skipDansePeindre(i) {
    if (!skD.pl[i]) i--;                                               // celle d'entre-deux n'est pas encore là
    if (i === skD.vue && skD.cle === skCle) return;
    skD.vue = i; skD.cle = skCle;
    const n = SKD.l * SKD.h, c = {}, cx = skDToiles.map(cv => { if (cv.width !== SKD.l) { cv.width = SKD.l; cv.height = SKD.h; } return cv.getContext('2d'); });
    SKIP.couches.forEach((k, j) => { c[k] = skD.pl[i].g.subarray(j * n, (j + 1) * n); });
    c.contre = skDanseContre(skD.pl[i], c.forme);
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
      if (!skDanseEntre(b) || skM.va.salut || skM.va.coeur) return;
      skipMouvStop(); skDanseDebut(skD, b);
      skipDansePeindre(SKD.n); skipDanseMontre(true); skipDanseDit();
    }
    if (net) { skipDanseFin(t); return; }
    const i = skDanseSuite(skD, t, b, veut);
    if (i === -1) skipDanseFin(t); else if (i !== null) skipDansePeindre(i);
  }
