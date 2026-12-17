  // ── Le fichier que Skip inspecte, en hologramme ASCII (17 décembre, demande de Hedi) ──
  // Un petit objet en 3D, dessiné en caractères au-dessus de sa main, côté ville : une page, une archive et sa fermeture éclair,
  // un engrenage (programme), un tableau (image), des notes (son), une pellicule (vidéo), un dossier, ou un point d'interrogation.
  // Skip balaie sa main devant lui (skip_geste.js) : les caractères s'allument dans son sillage. Puis l'objet se balance au-dessus de
  // sa paume pendant qu'une ligne de lumière le lit.
  // Propre : il se défait vers le haut. Louche : il passe à la couleur d'alerte, il saute, puis il disparaît.
  // Le dashboard a le sien (skHolo, prêté par skipCalcul) : panneau 05, ui/tableau/skip_tableau.js.
  // skipFiche(objet, fin) est appelé par skip_garde.js ; skipFicheTour(t) par skipVit (skip.js), à 15 images par seconde,
  // seulement quand il y a quelque chose à montrer. Test : node --test test_phosphor_skip_garde.cjs
  const SKF = { C: 34, L: 32, CW: 5, CH: 6, MX: 44, MY: 52, PAS: 66, PART: 1100, LOUCHE: 1700, RAMPE: ' .:-=+*#%@' };
  const SKF_FAMILLES = {
    archive: 'zip rar 7z tar gz bz2 xz iso cab tgz', programme: 'exe msi bat cmd ps1 scr jar dll apk dmg msix appx vbs js py sh',
    image: 'jpg jpeg png gif webp svg bmp tif tiff heic avif psd ico raw', son: 'mp3 wav flac ogg m4a aac opus aiff mid wma',
    video: 'mp4 mov mkv avi webm mxf m4v wmv mpg mpeg srt', dossier: 'dossier', inconnu: 'fichier' };
  const skFamille = ext => Object.keys(SKF_FAMILLES).find(k => SKF_FAMILLES[k].split(' ').includes(ext)) || 'page';
  // Le dessin à plat d'une famille : MX x MY cases, 0 (vide) à 1 (plein feu)
  function skDessin(famille) {
    const { MX, MY } = SKF, g = new Float32Array(MX * MY);
    const mets = (f, v) => { for (let y = 0; y < MY; y++) for (let x = 0; x < MX; x++) if (f(x + .5, y + .5)) g[y * MX + x] = v; };
    const rect = (a, b, c, d, v) => mets((x, y) => x > a && x < c && y > b && y < d, v);
    const cadre = (a, b, c, d, fond) => { rect(a, b, c, d, 1); rect(a + 2, b + 2, c - 2, d - 2, fond); };
    const rond = (cx, cy, r, v) => mets((x, y) => Math.hypot(x - cx, y - cy) < r, v);
    if (famille === 'archive') {
      cadre(5, 2, 39, 50, .24);
      mets((x, y) => y > 4 && y < 33 && (Math.floor(y / 2) % 2 ? x > 18 && x < 22 : x > 22 && x < 26), 1);
      cadre(17, 33, 27, 45, 0); rect(20, 35, 24, 38, 1);
    } else if (famille === 'programme') {
      const dent = (x, y) => 17 + 4.5 * Math.max(-1, Math.min(1, 3 * Math.cos(8 * Math.atan2(y - 26, x - 22))));
      mets((x, y) => Math.hypot(x - 22, y - 26) < dent(x, y), 1);
      mets((x, y) => Math.hypot(x - 22, y - 26) < dent(x, y) - 2.5, .4);
      rond(22, 26, 9.5, 1); rond(22, 26, 6.5, 0);
    } else if (famille === 'image') {
      cadre(1, 7, 43, 45, .14); rond(31, 17, 4.5, 1);
      mets((x, y) => y < 42.5 && x > 3 && x < 41 && y > 27 + Math.abs(x - 30) * .9, .5);
      mets((x, y) => y < 42.5 && x > 3 && x < 41 && y > 19 + Math.abs(x - 15) * 1.05, .78);
    } else if (famille === 'son') {
      mets((x, y) => x > 14 && x < 41 && y > 11 - (x - 14) * .2 && y < 19 - (x - 14) * .2, 1);
      rect(14, 12, 18, 43, .85); rect(37, 8, 41, 38, .85); rond(11.5, 43, 6.5, 1); rond(34.5, 38, 6.5, 1);
    } else if (famille === 'video') {
      cadre(1, 6, 43, 46, .16); rect(1, 12, 43, 14, 1); rect(1, 38, 43, 40, 1);
      mets((x, y) => (y > 8 && y < 12 || y > 40 && y < 44) && x > 3 && x < 41 && Math.floor(x / 3) % 2 === 0, .85);
      mets((x, y) => x > 16 && x < 32 && Math.abs(y - 26) < (32 - x) * .58, 1);
    } else if (famille === 'dossier') {
      rect(3, 9, 20, 17, 1); cadre(2, 14, 42, 45, .3); rect(2, 20, 42, 22, 1); rect(8, 28, 26, 30, .7); rect(8, 34, 20, 36, .7);
    } else if (famille === 'inconnu') {
      mets((x, y) => { const r = Math.hypot(x - 22, y - 16); return r < 13 && r > 8 && !(x < 22 && y > 17); }, 1);
      rect(19.5, 24, 24.5, 37, 1); rect(19, 42, 25, 48, 1);
    } else {
      cadre(5, 2, 39, 50, .22);
      mets((x, y) => x > 27 && y < 2 + (x - 27) + 1, 0); mets((x, y) => x > 27 && x < 39 && y > 2 + (x - 27) && y < 14, .9);
      [[19, 33], [26, 30], [33, 33], [40, 25]].forEach(([y, a]) => rect(11, y, a, y + 2.2, .85));
    }
    return g;
  }
  // L'objet tourné de « tour » (radians) → C x L cases de lumière (0 à 1). Le dessin a une épaisseur : devant, derrière, tranches.
  function skTourne(g, tour) {
    const { C, L, MX, MY } = SKF, out = new Float32Array(C * L), prof = new Float32Array(C * L).fill(-99), c = Math.cos(tour), s = Math.sin(tour), E = 3.2;
    const point = (x, y, z, v) => {
      const X = x * c + z * s, Z = z * c - x * s, i = Math.floor(C / 2 + X * .72), j = Math.floor(y * .6 + .4);
      if (i < 0 || i >= C || j < 0 || j >= L) return;
      const n = j * C + i;
      if (Z > prof[n] + 1.6) { prof[n] = Z; out[n] = v; } else if (Z > prof[n] - 1.6) out[n] = Math.max(out[n], v);
    };
    const face = .72 + .28 * Math.abs(c), cote = .5 + .3 * Math.abs(s);
    for (let y = 0; y < MY; y++) for (let x = 0; x < MX; x++) {
      const v = g[y * MX + x];
      if (!v) continue;
      const u = x + .5 - MX / 2;
      point(u, y, E, v * face); point(u, y, -E, v * face * .8);
      if (!x || !g[y * MX + x - 1] || x === MX - 1 || !g[y * MX + x + 1]) for (let z = -E; z <= E; z += .8) point(u, y, z, cote);
    }
    return out;
  }

  const skFiche = document.createElement('div');
  skFiche.className = 'ch-sk-fiche'; skFiche.setAttribute('aria-hidden', 'true');
  skFiche.innerHTML = '<i></i><canvas></canvas><b></b>';
  skPlan.appendChild(skFiche);
  const skHasard = (i, n) => { const v = Math.sin(i * 127.1 + n * 311.7) * 43758.5453; return v - Math.floor(v); };
  // Où en est l'hologramme, e ms après le début de la phase : { tour, ligne (lue, en cases), main (où en est
  // la main, en colonnes : ce qui est à sa droite est allumé), fini }
  function skFEtat(phase, e, calme, quoi = 'leve') {
    const balance = x => calme ? .35 : .62 * Math.sin(x / 1100);
    if (phase === 'nait') {
      if (calme) return { tour: .35, main: -9, ligne: -9, fini: true };
      const o = skGesteOu(quoi, e), efface = quoi === 'encore' && e < SKB.RETOUR;
      return { tour: .62 * Math.sin(e / 1100), efface, main: efface ? skDoux(e / SKB.RETOUR) * (SKF.C + 4) - 2 : o.balaie < 0 ? SKF.C + 2 : SKF.C + 2 - Math.max(0, o.balaie - .22) / .78 * (SKF.C + 4), ligne: -9, fini: o.fini };
    }
    if (phase === 'part') return { tour: balance(e), part: Math.min(1, e / (calme ? 250 : SKF.PART)), ligne: -9, fini: e >= (calme ? 250 : SKF.PART) };
    if (phase === 'louche') return { tour: balance(e), saute: !calme, ligne: -9, fini: e >= SKF.LOUCHE };
    return { tour: balance(e + SKB.REVELE), ligne: calme ? -9 : (e / 1500 % 1) * (SKF.L + 6) - 3, fini: false };
  }
  // Un hologramme, dans « el » (<i>, <canvas>, <b>) : celui de la chambre (skF) et celui du dashboard (ui/tableau/skip_tableau.js).
  // geste(quoi) : le bras à lancer ; couleurs(louche) : { cle, sig, encre } ; calme() : mouvements réduits.
  function skHolo(el, geste, couleurs, calme) {
    const [, cv, mot] = el.children, F = { g: null, suivant: null, phase: '', quoi: 'leve', t: 0, pasA: 0, encre: null, cle: '' };
    // Les caractères, dessinés une fois par couleur : une ligne à la couleur du thème (avec sa lueur), une ligne presque blanche
    function encre() {
      const o = couleurs(F.phase === 'louche'), cle = o.cle + F.phase.slice(0, 6), K = 2;
      if (F.encre && F.cle === cle) return F.encre;
      const { CW, CH, RAMPE } = SKF, im = document.createElement('canvas'), l = (CW + 4) * K, h = (CH + 4) * K;
      im.width = l * RAMPE.length; im.height = h * 2;
      const cx = im.getContext('2d');
      cx.font = `700 ${(CH + 1.5) * K}px "JetBrains Mono",monospace`; cx.textBaseline = 'middle'; cx.textAlign = 'center';
      [o.sig, o.encre].forEach((coul, r) => {
        cx.fillStyle = coul; cx.shadowColor = o.sig; cx.shadowBlur = 3 * K;
        for (let i = 1; i < RAMPE.length; i++) cx.fillText(RAMPE[i], (i + .5) * l, (r + .5) * h);
      });
      F.cle = cle; F.encre = { cv: im, l, h, K };
      return F.encre;
    }
    // Un nouvel objet, ou plus rien (fin : comment ça s'est fini, « louche » pour une menace)
    F.dit = (objet, fin) => {
      const now = performance.now();
      if (objet) {
        const g = skDessin(skFamille(objet)), nom = objet === 'dossier' ? 'TOUT' : objet === 'fichier' ? '???' : objet.toUpperCase();
        const encore = F.g && (F.phase === 'la' || F.phase === 'nait');           // il en tient déjà un : il rebalaie
        if (encore) { F.quoi = 'encore'; F.suivant = { g, nom }; } else { F.quoi = 'leve'; F.suivant = null; F.g = g; mot.textContent = nom; }
        F.phase = 'nait'; F.t = now; el.classList.toggle('ch-encore', !!encore);
        el.classList.add('ch-la'); geste(F.quoi);
        return;
      }
      if (!F.g || F.phase === 'part' || F.phase === 'louche') return;
      F.phase = fin === 'louche' ? 'louche' : 'part'; F.t = now;
      el.classList.remove('ch-la');
      setTimeout(() => { if (F.phase !== 'nait' && F.phase !== 'la') geste('baisse'); }, F.phase === 'louche' ? 650 : 260);
    };
    F.tour = t => {
      if (!F.g) return;
      if (t - F.pasA < SKF.PAS) return;
      F.pasA = t;
      const { C, L, CW, CH, RAMPE } = SKF, e = Math.max(0, t - F.t), s = skFEtat(F.phase, e, calme(), F.quoi), cx = cv.getContext('2d');
      if (s.fini) {
        if (F.phase === 'nait') { F.phase = 'la'; F.t = t; }
        else { F.g = null; F.phase = ''; cx.clearRect(0, 0, cv.width, cv.height); return; }
      }
      if (F.suivant && !s.efface) { F.g = F.suivant.g; mot.textContent = F.suivant.nom; F.suivant = null; }
      const a = encre(), K = a.K, n = Math.floor(t / SKF.PAS);
      if (cv.width !== C * CW * K) { cv.width = C * CW * K; cv.height = L * CH * K; }
      cx.clearRect(0, 0, cv.width, cv.height);
      const v = skTourne(F.g, s.tour), panne = skHasard(n, 7) < .05 ? .6 : 1;
      for (let j = 0; j < L; j++) {
        const saut = s.saute && skHasard(j, n >> 1) < .3 ? Math.round((skHasard(j, n) - .5) * 9) : 0;
        for (let i = 0; i < C; i++) {
          let f = v[j * C + i], y = j, hasard = skHasard(j * C + i, 3);
          if (!f) continue;
          let k = Math.max(1, Math.min(9, Math.round(f * 9))), blanc = Math.abs(j - s.ligne) < 1.3;
          if (s.main !== undefined) { const d = i - s.main - 3 * hasard; if (d < 0) continue; if (d < 3) { k = 1 + Math.floor(skHasard(i + j, n) * 9); blanc = true; } }
          if (s.part) { if (hasard < s.part * 1.15) continue; y -= s.part * (3 + 12 * hasard); }
          cx.globalAlpha = Math.min(1, (.3 + .75 * f) * (blanc ? 1 : panne) * (s.saute ? 1 - .7 * Math.max(0, e / SKF.LOUCHE - .6) / .4 : 1));
          cx.drawImage(a.cv, k * a.l, blanc ? a.h : 0, a.l, a.h, ((i + saut) * CW - 2) * K, (y * CH - 2) * K, a.l, a.h);
        }
      }
      cx.globalAlpha = 1;
    };
    return F;
  }
  function skipFicheTour(t) { skF.tour(t); }
  const skF = skHolo(skFiche, skipGeste, louche => {
    const st = getComputedStyle(root);
    return { cle: skCle, sig: st.getPropertyValue(louche ? '--amb' : '--sig').trim(), encre: st.getPropertyValue('--ink').trim() };
  }, () => still.matches);
  const skipFiche = (objet, fin) => skF.dit(objet, fin);
