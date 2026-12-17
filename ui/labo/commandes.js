  // ── Le dessin, 8 fois par seconde quand le labo est ouvert : les cabines lisses, ou toute l'image en pixels ──
  // Pendant une naissance : 16 fois par seconde, pour que la marche soit souple.
  let cabTimer = 0;
  const rythmeDessin = () => { clearInterval(cabTimer); cabTimer = open ? setInterval(drawCabines, nais ? 62 : 125) : 0; };
  const naisBtn = document.getElementById('lb-nais-btn');
  naisBtn.addEventListener('click', () => { naitre(); naisBtn.blur(); });
  function drawCabines() {
    if (!cabines.length) return;
    const valo = document.body.classList.contains('valo'), t = still.matches ? 0 : performance.now() / 1000;
    const av = c => still.matches ? .62 : avancee(t, c.decalage);
    if (pixels) { dessinerPixels(blanc ? 'lumiere' : valo ? 'rouge' : (document.body.dataset || {}).couleur || 'vert', t, av); return; }
    const theme = valo ? 'rouge' : (document.body.dataset || {}).couleur || 'vert', cleP = theme + (blanc ? ' lumiere' : '');
    // Pas de photo prête pour ce thème (labo ouvert juste après le chargement, ou thème changé à l'instant) : on la prend une fois la pièce posée, pas pendant l'entrée
    if (photoTheme !== theme) { if (still.matches || performance.now() - ouvertA > 1800) photoPhospho(theme); }
    else if (photoCle !== cleP) developper(cleP);
    if (lisseCle !== cleP) couleursLisse(cleP);
    for (const c of cabines) majLisse(c, av(c), t);
    majBras(t);
  }
  for (const p of rangees()) poser(p.cote, p.z, p.decalage);
  poserMobilier();

  // ── Style (touche X) : normal (tout en lisse, comme la chambre) ou pixels (tout le labo en gros pixels). Le choix est gardé. ──
  const styleBtn = document.getElementById('lb-style-btn');
  let pixels = false;
  function setPixels(on) {
    pixels = !!on;
    if (!pixels && nais) { nais.retour = false; finNaissance(); }      // X pendant une naissance : elle s'arrête
    root.classList.toggle('lb-pixels', pixels);
    styleBtn.classList.toggle('lb-sel', pixels); styleBtn.setAttribute('aria-pressed', pixels ? 'true' : 'false');
    try { localStorage.setItem('labo-pixels', pixels ? '1' : '0'); } catch (_) {}
    if (open) drawCabines();
  }
  try { if (localStorage.getItem('labo-pixels') === '1') setPixels(true); } catch (_) {}
  styleBtn.addEventListener('click', () => { setPixels(!pixels); styleBtn.blur(); });
  // Taille de dessin des faces (--zf, voir le style) : la moitié, ou le quart quand l'écran dépasse 1500 points de haut (4K)
  const tailleFaces = () => ((window.innerHeight || 1080) * (window.devicePixelRatio || 1) > 1500 ? '.25' : '.5');
  let facesA = '';
  const reglerFaces = () => { const z = tailleFaces(); if (z !== facesA) { facesA = z; root.style.setProperty('--zf', z); } };
  reglerFaces();
  window.addEventListener('resize', () => { reglerFaces(); if (open && pixels) drawCabines(); });

  window.labo = { naitre, get naissance() { return !!nais; }, show, hide, toggle, setBlanc, setPixels, get open() { return open; }, get blanc() { return blanc; }, get pixels() { return pixels; },
    cabine: { W: CW, H: CH, TEINTES, dessin: cabine, teintes, balayage, avancee, CREATION, REPOS, LONG, brume, voiler, rangees, echelleDessin, tailleFaces,
      etatLisse, cabineLisse, HL, reduire, placePixels, fondPixels, couleursPixels, peindrePixels },
    mobilier: { MEUBLES, liste: mobilier, bras, brasBas, brasHaut, plafond, sol, CABLES, meubleSVG, tramer, placeMeuble },
    sortie: { scene: sceneNaissance, depart: sceneDepart, dureeDepart, distribution, etatScene, PARURES, D, TUBES_DEPART, cerner, bonhomme, BW, BH, N, vapeur, porteOuverte } };
  // ── Touches ── Ctrl+Alt+L : ouvrir ou fermer (e.code : la touche L, quelle que soit la lettre que donne AltGr). E : l'éclairage. X : le style. N : une naissance.
  window.addEventListener('keydown', e => {
    if (e.repeat) return;
    if (e.target && e.target.closest && e.target.closest('input, select, textarea, [contenteditable]')) return;
    if (window.generique && window.generique.open) return;   // le générique défile par-dessus : il garde les touches
    if (e.ctrlKey && e.altKey && !e.metaKey && e.code === 'KeyL') { e.preventDefault(); e.stopImmediatePropagation(); toggle(); return; }
    if (!open || e.ctrlKey || e.altKey || e.metaKey) return;
    const k = (e.key || '').toLowerCase();
    if (k === 'escape') { e.preventDefault(); e.stopImmediatePropagation(); hide(); }
    else if (k === 'e') { e.preventDefault(); e.stopImmediatePropagation(); setBlanc(!blanc); }
    else if (k === 'x') { e.preventDefault(); e.stopImmediatePropagation(); setPixels(!pixels); }
    else if (k === 'n') { e.preventDefault(); e.stopImmediatePropagation(); naitre(); }
    else if (k === 'r') finish();                            // R : on passe dans la chambre (sa touche arrive juste après)
  }, true);
})();
