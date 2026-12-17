  // ── Cabines dans la pièce ── 8 le long de chaque mur de côté, de l'entrée jusqu'au fond.
  // z : la profondeur dans la pièce (500 au bord de l'écran, de plus en plus petit vers le fond). decalage : avance dans le cycle, en secondes.
  const CREATION = 48, REPOS = 12, cabines = [];      // secondes pour créer un Phospho, puis secondes où il reste fini
  const LONG = 3600, PAR_MUR = 8, PREMIERE = -100, ECART = 390;   // longueur de la pièce (comme --len), cabines par mur, place de la première, distance entre deux
  // Voile du fond, comme sur les murs (.lb-fog) : 0 près de nous, jusqu'à 0,8 contre le mur du fond
  const brume = z => .8 * Math.min(1, Math.max(0, ((500 - z) / LONG - .3) / .7));
  // Les 13 couleurs d'une cabine, tirées vers la couleur du voile selon sa distance
  const voiler = (pal, fog, k) => pal.map(c => c && c.map((v, i) => Math.round(v + (fog[i] - v) * k)));
  // Où poser les cabines : sur chaque mur, toutes les étapes de la création sont là, mélangées (pas deux voisines au même point)
  function rangees() {
    const ordre = { left: [0, 5, 2, 7, 4, 1, 6, 3], right: [4, 1, 6, 3, 0, 5, 2, 7] }, pas = (CREATION + REPOS) / PAR_MUR, places = [];
    for (const cote of ['left', 'right']) for (let k = 0; k < PAR_MUR; k++)
      places.push({ cote, z: PREMIERE - k * ECART, decalage: ordre[cote][k] * pas + (cote === 'right' ? pas / 2 : 0) });
    return places;
  }
  // Où en est une cabine à l'instant t (secondes) : 0 à 1 pendant la création, puis 1 pendant le repos
  const avancee = (t, decalage) => Math.min(1, ((((t + decalage) % (CREATION + REPOS)) + CREATION + REPOS) % (CREATION + REPOS)) / CREATION);

  // ── Cabines, style normal ── un dessin lisse par cabine (SVG de 256 x 1100) : métal en dégradés, verre transparent,
  // et le vrai dessin de Phospho dans le tube. Même principe que la version en pixels : une ligne monte, Phospho est plein dessous.
  const NS = 'http://www.w3.org/2000/svg';
  const PHW = 134, PHH = PHW * 540 / 420, PHX = 128 - PHW / 2, PHY = 604;      // place de Phospho dans le tube
  const TX = 50, TY = 500, TW = 160, TH = 530;           // la toile de ce qui bouge : sa place dans le dessin (elle a 2 points par unité)
  function cabineLisse(n) {
    const id = 'lbc' + n, lignes = (ys, x1, x2, w, o) => ys.map(y => `<line x1="${x1}" x2="${x2}" y1="${y}" y2="${y}" style="stroke:var(--c-void)" stroke-width="${w}" stroke-linecap="round" opacity="${o}"/>`).join('');
    const metal = `style="stroke:var(--c-edge)" stroke-width="1.5"`;
    const arriere = `<svg xmlns="${NS}" class="lb-cs" viewBox="0 0 256 1100" preserveAspectRatio="none">
      <defs>
        <linearGradient id="${id}h" x1="0" x2="1"><stop offset="0" style="stop-color:var(--c-m1)"/><stop offset=".3" style="stop-color:var(--c-m3)"/><stop offset=".55" style="stop-color:var(--c-m2)"/><stop offset="1" style="stop-color:var(--c-m1)"/></linearGradient>
        <linearGradient id="${id}v" x1="0" y1="0" x2="0" y2="1"><stop offset="0" style="stop-color:var(--c-m3)"/><stop offset=".12" style="stop-color:var(--c-m2)"/><stop offset="1" style="stop-color:var(--c-m1)"/></linearGradient>
        <linearGradient id="${id}l" x1="0" x2="1"><stop offset="0" style="stop-color:rgba(var(--sr),calc(var(--c-la) * var(--pr,1)))"/><stop offset=".5" style="stop-color:rgba(var(--sr),calc(var(--c-lb) * var(--pr,1)))"/><stop offset="1" style="stop-color:rgba(var(--sr),calc(var(--c-la) * var(--pr,1)))"/></linearGradient>
        <radialGradient id="${id}g"><stop offset="0" style="stop-color:rgba(var(--sr),calc(.34 * var(--pr,1)))"/><stop offset=".55" style="stop-color:rgba(var(--sr),calc(.16 * var(--pr,1)))"/><stop offset="1" style="stop-color:rgba(var(--sr),0)"/></radialGradient>
      </defs>
      <rect x="113" y="0" width="30" height="398" fill="url(#${id}h)" style="stroke:var(--c-edge)" stroke-width="1"/>
      ${[0, 1, 2, 3].map(i => `<rect x="105" y="${24 + i * 96}" width="46" height="14" rx="3" fill="url(#${id}v)" style="stroke:var(--c-edge)" stroke-width="1"/>`).join('')}
      <rect x="48" y="396" width="160" height="68" rx="8" fill="url(#${id}v)" ${metal}/>
      ${lignes([418, 432, 446], 82, 174, 5, .75)}
      <circle cx="63" cy="412" r="3.5" style="fill:var(--c-sig)"/>
      <rect x="62" y="464" width="132" height="18" style="fill:var(--c-m1)"/>
      <rect x="44" y="480" width="168" height="22" rx="5" fill="url(#${id}v)" ${metal}/>
      <ellipse cx="128" cy="688" rx="150" ry="250" fill="url(#${id}g)"/>
      <rect x="58" y="502" width="140" height="372" rx="4" style="fill:var(--c-void);opacity:var(--c-glass)"/>
      <rect x="58" y="502" width="140" height="372" rx="4" fill="url(#${id}l)"/>
      <rect x="44" y="872" width="168" height="20" rx="5" fill="url(#${id}v)" ${metal}/>
      <rect x="62" y="892" width="132" height="18" style="fill:var(--c-m1)"/>
      <polygon points="52,1040 80,1040 36,1092 8,1092" fill="url(#${id}v)" ${metal} stroke-linejoin="round"/>
      <polygon points="204,1040 176,1040 220,1092 248,1092" fill="url(#${id}v)" ${metal} stroke-linejoin="round"/>
      <rect x="0" y="1088" width="50" height="12" rx="4" style="fill:var(--c-m3);stroke:var(--c-edge)" stroke-width="1"/>
      <rect x="206" y="1088" width="50" height="12" rx="4" style="fill:var(--c-m3);stroke:var(--c-edge)" stroke-width="1"/>
      <rect x="90" y="1052" width="76" height="48" rx="3" style="fill:var(--c-m1);stroke:var(--c-edge)" stroke-width="1.5"/>
      <rect x="44" y="1026" width="168" height="28" rx="4" style="fill:var(--c-m1);stroke:var(--c-edge)" stroke-width="1.5"/>
      ${[0, 1, 2, 3, 4, 5, 6, 7, 8].map(i => `<line x1="${64 + i * 16}" x2="${64 + i * 16}" y1="1034" y2="1046" style="stroke:var(--c-void)" stroke-width="3" stroke-linecap="round" opacity=".6"/>`).join('')}
      <rect x="32" y="908" width="192" height="120" rx="12" fill="url(#${id}v)" ${metal}/>
      ${lignes([948, 968, 988], 50, 74, 4, .7)}
      <circle cx="128" cy="968" r="43" style="fill:var(--c-m1);stroke:var(--c-edge)" stroke-width="2"/>
      <circle cx="128" cy="968" r="33" style="fill:var(--c-void);stroke:rgba(var(--sr),calc(.7 * var(--pr,1)))" stroke-width="1.5"/>
    </svg>`;
    // Ce qui bouge est tracé sur cette toile (Phospho, ligne de balayage, cadran, voyants) : elle couvre le tube et le socle
    const toile = `<canvas class="lb-cv" width="${TW * 2}" height="${TH * 2}"></canvas>`;
    // Les bulles : une bande de points qui monte en boucle dans le tube, à une vitesse propre à chaque cabine
    const bulles = `<div class="lb-bub"><i style="animation-duration:${9 + n * 5 % 7}s;animation-delay:-${n * 3 % 11}s"></i></div>`;
    const avant = `<svg xmlns="${NS}" class="lb-cs" viewBox="0 0 256 1100" preserveAspectRatio="none">
      <defs><linearGradient id="${id}c" x1="0" y1="0" x2="0" y2="1"><stop offset="0" style="stop-color:var(--c-lamp);stop-opacity:.75"/><stop offset=".3" style="stop-color:var(--c-lamp);stop-opacity:0"/><stop offset=".8" style="stop-color:var(--c-void);stop-opacity:0"/><stop offset="1" style="stop-color:var(--c-void);stop-opacity:.45"/></linearGradient></defs>
      <rect x="58" y="502" width="140" height="372" rx="4" fill="url(#${id}c)"/>
      <rect x="58" y="502" width="140" height="13" rx="4" style="fill:var(--c-lamp)"/>
      <rect x="58" y="502" width="140" height="372" rx="4" fill="none" style="stroke:rgba(var(--sr),calc(.85 * var(--pr,1)))" stroke-width="2"/>
      <line x1="70" x2="70" y1="560" y2="716" stroke="#fff" stroke-width="3" stroke-linecap="round" opacity=".5"/>
      <line x1="70" x2="70" y1="736" y2="772" stroke="#fff" stroke-width="3" stroke-linecap="round" opacity=".4"/>
    </svg>`;
    return arriere + toile + bulles + avant;
  }
  // Ce que montre une cabine lisse à l'avancée p et à l'instant t : hauteur de la ligne, texte du cadran, voyants allumés, flottement
  function etatLisse(p, t) {
    p = Math.min(1, Math.max(0, Number(p) || 0));
    const fini = p >= 1;
    return { fini, ligne: Math.round((PHY + PHH * (1 - p) + (fini ? 0 : 4)) / 2) * 2, texte: fini ? 'OK' : String(Math.min(99, Math.floor(p * 100))).padStart(2, '0'),
      voyants: fini ? 3 : Math.min(3, Math.ceil(p * 3)), flotte: fini ? Math.round(Math.sin((Number(t) || 0) * 1.3) * 3) : 0 };
  }
  // Met une cabine lisse à jour, seulement si ce qu'elle montre a changé. On retrace sa toile ; son dessin (les deux SVG) ne change jamais.
  // Avant, on modifiait le SVG : la carte graphique devait redessiner toute la cabine, qui disparaissait un instant (elle clignotait).
  function majLisse(c, p, t) {
    const e = etatLisse(p, t), cle = e.texte + '|' + e.ligne + '|' + e.flotte + '|' + lisseCle;
    if (cle === c.cle || !c.col) return;
    c.cle = cle;
    const g = c.cv.getContext('2d'), X = v => (v - TX) * 2, Y = v => (v - TY) * 2, rgb = (k, o) => `rgba(${k[0]},${k[1]},${k[2]},${o ?? 1})`;
    g.clearRect(0, 0, TW * 2, TH * 2);
    if (photo) {                                         // Phospho : un fantôme pâle en entier, et lui en plein sous la ligne
      if (!e.fini) { g.globalAlpha = .22; g.drawImage(photo, X(PHX), Y(PHY), PHW * 2, PHH * 2); g.globalAlpha = 1; }
      g.save(); g.beginPath(); g.rect(0, Y(e.ligne), TW * 2, TH * 2); g.clip(); g.drawImage(photo, X(PHX), Y(PHY + e.flotte), PHW * 2, PHH * 2); g.restore();
      if (c.k > 0) { g.globalCompositeOperation = 'source-atop'; g.fillStyle = rgb(c.col.fog, c.k * .85); g.fillRect(0, 0, TW * 2, TH * 2); g.globalCompositeOperation = 'source-over'; }   // le voile du fond, sur lui seulement
    }
    if (!e.fini) { g.fillStyle = rgb(c.col.lamp, .28); g.fillRect(X(58), Y(e.ligne - 5), 280, 20); g.fillStyle = rgb(c.col.lamp); g.fillRect(X(58), Y(e.ligne - 1.5), 280, 6); }
    g.fillStyle = rgb(c.col.sig); g.font = '800 60px Oxanium, "JetBrains Mono", sans-serif'; g.textAlign = 'center'; g.fillText(e.texte, X(128), Y(979));
    for (let i = 0; i < 3; i++) { g.beginPath(); g.arc(X(200), Y(948 + i * 20), 9, 0, 7); g.fillStyle = i >= 3 - e.voyants ? rgb(c.col.sig) : rgb(c.col.sombre, .6); g.fill(); }
  }
  // Les couleurs de la toile pour l'éclairage du moment (lues dans la pièce), tirées vers le voile du fond pour chaque cabine
  let lisseCle = '';
  function couleursLisse(cle) {
    const css = getComputedStyle(root), hex = v => { const h = css.getPropertyValue(v).trim(); return [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)); };
    const mix = (x, y, k) => x.map((v, i) => Math.round(v + (y[i] - v) * k)), sig = hex('--sig'), sombre = hex('--void'), f = hex('--fog'), fog = f.some(Number.isNaN) ? sombre : f;
    const lamp = blanc ? [255, 255, 255] : mix(hex('--ink'), sig, .45);
    for (const c of cabines) c.col = { sig: mix(sig, fog, c.k), lamp: mix(lamp, fog, c.k), sombre: mix(sombre, fog, c.k), fog };
    lisseCle = cle;
  }
  // Le vrai dessin de Phospho, pris en photo une fois avec ses couleurs du moment, puis posé dans les 16 tubes.
  // Refaite quand le thème ou l'éclairage change. Une image vaut mieux que 32 copies du dessin : c'est bien plus léger.
  // Dans le labo blanc, son sweat passe au bleu (vert d'habitude, rouge en mode Valorant) : la teinte est tournée dans la photo.
  const PHOTO = ['fill', 'stroke', 'strokeWidth', 'strokeLinecap', 'strokeLinejoin', 'strokeDasharray', 'opacity', 'fillOpacity', 'strokeOpacity', 'display', 'visibility', 'transform', 'transformOrigin', 'transformBox', 'filter', 'mixBlendMode', 'stopColor', 'stopOpacity'];
  // La photo coûte environ un dixième de seconde, pendant lequel la page se fige. Elle est donc prise au calme, labo fermé
  // (peu après le chargement de la page, puis à chaque changement de thème), jamais pendant l'ouverture : Phospho, qui est
  // visible par-dessus le labo, se figeait puis sautait. Passer au labo blanc ne reprend pas de photo : on tourne la teinte de celle qu'on a.
  let photoBase = null, photoTheme = '', photo = null, photoCle = null, photoEnCours = false;
  function photoPhospho(theme) {
    const src = document.querySelector('#bonhomme svg');
    if (!src || photoEnCours) return;
    photoEnCours = true;
    const fin = () => { photoEnCours = false; photoTheme = theme; };
    try {
      const copie = src.cloneNode(true), A = [src, ...src.querySelectorAll('*')], B = [copie, ...copie.querySelectorAll('*')];
      A.forEach((a, i) => { const cs = getComputedStyle(a); for (const p of PHOTO) B[i].style[p] = cs[p]; });
      copie.setAttribute('xmlns', NS); copie.setAttribute('width', '420'); copie.setAttribute('height', '540');
      const svgUrl = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(copie)], { type: 'image/svg+xml' })), img = new Image();
      img.onload = () => {
        const cv = document.createElement('canvas');
        cv.width = 420; cv.height = 540; cv.getContext('2d').drawImage(img, 0, 0);
        URL.revokeObjectURL(svgUrl);
        photoBase = cv; photoCle = null;                   // la photo du thème : elle sera développée pour l'éclairage au prochain dessin
        fin();
      };
      img.onerror = () => { URL.revokeObjectURL(svgUrl); fin(); };
      img.src = svgUrl;
    } catch (_) { fin(); }
  }
  // Le réglage qui amène la couleur du thème au bleu du labo blanc (teinte 212). Le thème blanc n'a pas de teinte : on lui en donne une.
  function versLeBleu(theme) {
    const connu = { vert: 66, rouge: -142 }[theme];
    if (connu) return `hue-rotate(${connu}deg)`;
    const h = getComputedStyle(document.body).getPropertyValue('--grn').trim();
    const [r, v, b] = /^#[0-9a-f]{6}$/i.test(h) ? [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)) : [43, 255, 136];
    const max = Math.max(r, v, b), d = max - Math.min(r, v, b);
    if (d < 40) return 'sepia(1) saturate(4) hue-rotate(172deg)';
    const teinte = 60 * (max === r ? ((v - b) / d + 6) % 6 : max === v ? (b - r) / d + 2 : (r - v) / d + 4);
    return `hue-rotate(${Math.round(212 - teinte)}deg)`;
  }
  // La photo pour l'éclairage du moment : telle quelle, ou avec le sweat tourné au bleu dans le labo blanc. Rapide (une copie d'image).
  function developper(cle) {
    photoCle = cle;
    if (!photoBase) return;
    if (!cle.endsWith(' lumiere')) photo = photoBase;
    else { const cv = document.createElement('canvas'), g = cv.getContext('2d'); cv.width = 420; cv.height = 540; g.filter = versLeBleu(cle.split(' ')[0]); g.drawImage(photoBase, 0, 0); photo = cv; }
    for (const c of cabines) c.cle = '';                   // toutes les toiles seront retracées avec cette photo
  }
  // Prendre la photo au calme, labo fermé : après le chargement de la page, et quand le thème change (vert ou rouge)
  let photoPrevue = false;
  function photoAuCalme() {
    if (photoPrevue) return;
    const theme = () => document.body.classList.contains('valo') ? 'rouge' : (document.body.dataset || {}).couleur || 'vert';
    if (photoTheme === theme()) return;
    photoPrevue = true;
    const prendre = () => { photoPrevue = false; if (!open && photoTheme !== theme()) photoPhospho(theme()); };
    if (window.requestIdleCallback) window.requestIdleCallback(prendre, { timeout: 6000 }); else { const m = setTimeout(prendre, 3000); if (m && m.unref) m.unref(); }
  }
  { const m = setTimeout(photoAuCalme, 4000); if (m && m.unref) m.unref(); }
  if (typeof MutationObserver === 'function') new MutationObserver(photoAuCalme).observe(document.body, { attributes: true, attributeFilter: ['class', 'data-couleur'] });
  // Le voile du fond sur une cabine ou un meuble : --k (0 à 0,8), --kp (le même en pourcentage, pour mélanger les couleurs), --pr (ce qui reste des lumières)
  const voiles = (el, k) => { el.style.setProperty('--k', k.toFixed(2)); el.style.setProperty('--kp', Math.round(k * 100) + '%'); el.style.setProperty('--pr', (1 - k).toFixed(2)); };
  // Taille de dessin d'une cabine selon sa profondeur (mémoire graphique, voir le style des faces). Une cabine du fond est vue 4 fois
  // plus petite que celle de devant : inutile de garder son image en grand. On la dessine à cette échelle (par huitièmes, jamais
  // plus petite que sa taille à l'écran) et la transformation la regrossit d'autant. 1 = taille réelle (les deux cabines de devant).
  const echelleDessin = z => Math.min(1, Math.ceil(900 / (900 - z) * 8) / 8);
  function poser(cote, z, decalage) {
    const el = document.createElement('div'), n = cabines.length, f = echelleDessin(z);
    el.className = 'lb-cab'; el.setAttribute('aria-hidden', 'true');
    if (f === 1) { el.style[cote] = '3vh'; el.style.transform = `translateZ(${z}px)`; }
    else {                                                 // zoom réduit aussi le décalage et le recul : on les écrit divisés par f
      el.style.zoom = String(f); el.style.height = (100 * f) + '%'; el.style.transformOrigin = cote + ' bottom';
      el.style[cote] = `calc(3vh / ${f})`; el.style.transform = `translateZ(calc(${z}px / ${f})) scale(calc(1 / ${f}))`;
    }
    voiles(el, brume(z));
    el.innerHTML = cabineLisse(n);
    world.append(el);
    // Sa lumière sur le mur derrière elle et sur le sol (elles battent avec les basses, comme les rubans)
    const lueur = (face, css) => { const l = document.createElement('div'); l.className = 'lb-lt lb-pulse lb-cab-l'; Object.assign(l.style, css); l.style.setProperty('--pres', (1 - brume(z)).toFixed(2)); root.querySelector(face).append(l); };
    lueur(cote === 'left' ? '.lb-wl' : '.lb-wr', { [cote]: `calc(${500 - z}px - 16vh)`, width: '32vh', top: '34%', height: '50%' });
    lueur('.lb-wf', { [cote]: '-6vh', width: '42vh', bottom: `calc(${500 - z}px - 11vh)`, height: '22vh' });
    cabines.push({ cote, z, k: brume(z), decalage: decalage || 0, pal: null, cle: '', col: null, cv: el.querySelector('.lb-cv') });
  }

