/* Le phare (17 décembre) : le décor en bas du panneau 03 Éclairage, à la place des couleurs de la musique.
   Tout en caractères : un phare, sa lampe qui tourne et éclaire la mer là où elle passe, Phospho au pied.
   La mer gonfle avec le son (state.level), la lampe bat avec les temps (boxscreen:beat).
   Il prend la hauteur qui reste dans le panneau (#phare, flex) et disparaît sous 40 px : jamais de défilement.
   Couleur du thème, 14 images par seconde, arrêté quand le dashboard n'est pas à l'écran. */
(function () {
  const boite = document.getElementById('phare');
  if (!boite) return;
  const cv = boite.querySelector('canvas'), ctx = cv.getContext('2d');
  const CW = 5, CH = 8, TONS = 10, SIGNES = " .·:-~=+*oO#%@|/\\_[]()'^";
  const calme = matchMedia('(prefers-reduced-motion: reduce)');
  let W = 0, H = 0, dpr = 1, cw = CW, ch = CH, planche = null, signes = null, cases = null, vues = null, image_ = null, bruit = null, encre = '', houle = .35, eclat = 0, avant = 0;

  // La planche : chaque signe dans chaque ton, dessinée une fois par couleur
  function preparer(couleur) {
    encre = couleur;
    planche = document.createElement('canvas');
    planche.width = SIGNES.length * cw; planche.height = TONS * ch;
    const p = planche.getContext('2d', { willReadFrequently: true });
    p.scale(cw / CW, ch / CH); p.font = "700 8px 'JetBrains Mono',Consolas,monospace"; p.textBaseline = 'middle'; p.textAlign = 'center';
    for (let t = 0; t < TONS; t++) {
      const k = (t + 1) / TONS;
      p.fillStyle = t === TONS - 1 ? `color-mix(in srgb,${couleur} 35%,#fff)` : couleur;
      p.globalAlpha = .14 + .86 * Math.pow(k, 1.25);
      [...SIGNES].forEach((s, i) => p.fillText(s, i * CW + CW / 2, t * CH + CH / 2));
    }
    signes = new Uint32Array(p.getImageData(0, 0, planche.width, planche.height).data.buffer); vues = null;
  }
  function taille() {
    const w = boite.clientWidth, h = boite.clientHeight;
    boite.classList.toggle('trop-bas', h < 40);
    const d = Math.min(2, window.devicePixelRatio || 1);
    const x = Math.round(CW * d), y = Math.round(CH * d);          // des cases en pixels entiers : signes nets
    if (x !== cw || y !== ch) { cw = x; ch = y; encre = ''; }
    const nw = Math.floor(w * d / cw), nh = Math.floor(h * d / ch);
    if (nw === W && nh === H && d === dpr) return;
    dpr = d; W = nw; H = nh;
    cv.width = W * cw; cv.height = H * ch;
    cases = new Uint16Array(W * H); vues = null; image_ = ctx.createImageData(Math.max(1, cv.width), Math.max(1, cv.height));
    bruit = Float32Array.from({ length: W * H }, (_, n) => hasard(n % W, Math.floor(n / W)));
    cv.style.width = W * cw / dpr + 'px'; cv.style.height = H * ch / dpr + 'px';
  }
  const hasard = (x, y) => { const s = Math.sin(x * 127.1 + y * 311.7) * 43758.5453; return s - Math.floor(s); };
  const poser = (x, y, signe, force) => {
    if (x < 0 || y < 0 || x >= W || y >= H || force <= .02) return;
    const i = SIGNES.indexOf(signe), t = Math.min(TONS - 1, Math.max(0, Math.floor(force * TONS)));
    if (i > 0) cases[y * W + x] = i + t * SIGNES.length;
  };
  // Les cases sont recopiées à la main dans une seule image, et seulement celles qui ont changé : avant, mille petits dessins à chaque
  // fois, et toute la page (Skip compris) sautait une image (17 décembre).
  function montrer() {
    const px = new Uint32Array(image_.data.buffer), l = cv.width, lp = planche.width, N = SIGNES.length;
    if (!vues) { vues = new Uint16Array(W * H); px.fill(0); }
    for (let n = 0; n < cases.length; n++) {
      const c = cases[n];
      if (c === vues[n]) continue;
      vues[n] = c;
      const ou = Math.floor(n / W) * ch * l + n % W * cw, de = Math.floor(c / N) * ch * lp + c % N * cw;
      for (let y = 0; y < ch; y++) for (let x = 0; x < cw; x++) px[ou + y * l + x] = c ? signes[de + y * lp + x] : 0;
    }
    ctx.putImageData(image_, 0, 0);
  }

  function dessiner(T) {
    cases.fill(0);
    const hz = Math.max(3, Math.round(H * .56)), lx = Math.max(14, Math.round(W * .2));
    const haut = Math.max(3, Math.min(16, Math.round(hz * .8))), ly = hz - haut;      // la lampe
    const a = T * .55, ca = Math.cos(a), sa = Math.sin(a);                             // sa > 0 : elle regarde vers nous
    const face = Math.pow(Math.max(0, Math.abs(sa)), 14);
    const lampe = .75 + .25 * eclat;

    // Le ciel : des étoiles, et les deux faisceaux opposés
    for (let y = 0; y < hz; y++) for (let x = 0; x < W; x++) {
      const dx = x - lx, dy = (y - ly) * 1.6, long = Math.abs(dx);
      const portee = Math.abs(ca) * W * .95;
      let f = 0;
      if (long > 1 && long < portee) {
        const large = 1.1 + long * .13 * (.4 + .6 * Math.abs(ca));
        const bord = Math.abs(dy - long * .03) / large;
        if (bord < 1) f = (1 - bord * bord) * Math.pow(1 - long / portee, .55) * (dx * ca > 0 ? 1 : .6) * lampe;
      }
      const r = Math.hypot(dx, dy);
      f = Math.max(f, face * Math.max(0, 1 - r / (7 + 5 * eclat)), Math.max(0, .5 - r / 9) * lampe);
      const g = bruit[y * W + x];
      if (f > .04) poser(x, y, f > .75 ? '#' : f > .5 ? '*' : f > .3 ? '+' : f > .16 ? ':' : '·', f * (.8 + .2 * g));
      else if (g > .987) poser(x, y, g > .995 ? '+' : '.', .3 + .3 * Math.sin(T * (1 + g * 2) + g * 900));
    }

    // La mer en perspective ; chaque point est éclairé quand le faisceau passe dans sa direction
    for (let y = hz; y < H; y++) {
      const prof = 1 / (y - hz + .7), pres = (y - hz) / Math.max(1, H - hz);
      for (let x = 0; x < W; x++) {
        const X = (x - W / 2) * prof * 2.2, Z = prof * 26;
        const v = Math.sin(X * .9 + T * 1.1 + Z * .4) * .5 + Math.sin(Z * 1.7 - T * 1.7 + X * .35) * .55 + Math.sin(X * 2.3 - T * .8) * .25 * pres;
        const crete = v * (.45 + houle) + (bruit[y * W + x] - .5) * .35;
        const dir = Math.atan2((y - hz + .5) * 2.4, x - lx);
        const ecart = Math.abs(Math.atan2(Math.sin(dir - Math.atan2(sa, ca)), Math.cos(dir - Math.atan2(sa, ca))));
        const lumiere = Math.exp(-ecart * ecart * 9) * lampe;
        const reflet = Math.exp(-Math.pow((x - lx - v * 1.5) / (1.6 + pres * 3), 2)) * .4 * lampe;
        const f = .13 + .16 * pres + Math.max(0, crete) * .3 + (lumiere * .75 + reflet) * (.45 + Math.max(0, crete));
        poser(x, y, crete > 1 ? '#' : crete > .78 ? '*' : crete > .5 ? '=' : crete > .15 ? '~' : crete > -.2 ? '-' : crete > -.5 ? '·' : ' ', Math.min(.94, f));
      }
    }

    // Le rocher, le phare, et Phospho qui regarde la mer
    const efface = (x, y, n) => { if (y >= 0 && y < H) for (let i = Math.max(0, x); i < Math.min(W, x + n); i++) cases[y * W + i] = 0; };
    const ecrire = (x, y, texte, force) => { efface(x, y, texte.length); [...texte].forEach((s, i) => poser(x + i, y, s, force)); };
    for (let y = ly + 1; y < hz; y++) {
      const demi = haut > 7 && y > hz - haut * .4 ? 2 : 1;
      ecrire(lx - demi, y, demi === 2 ? ((y - ly) % 3 ? '|   |' : '|###|') : ((y - ly) % 3 ? '| |' : '|#|'), .62);
    }
    if (haut > 4) ecrire(lx - 2, ly + 1, '[___]', .7);
    ecrire(lx - 1, ly, '(@)', Math.min(.99, .7 + .3 * Math.max(face, eclat)));
    ecrire(lx - 1, ly - 1, '/^\\', .6);
    ecrire(lx - 6, hz, '_/##%###%##%##%\\_', .5);
    if (H - hz > 4) ecrire(lx - 8, hz + 1, '/#%##%####%###%##%#\\', .4);
    if (haut > 5) {                                                   // Phospho : un écran pour tête, il cligne
      const vu = Math.max(.5, Math.abs(ca) < .3 ? .9 : .6), cligne = T % 5.3 < .16;
      ecrire(lx + 6, hz - 3, cligne ? '[--]' : '[oo]', vu);
      ecrire(lx + 6, hz - 2, eclat > .5 ? '\\##/' : '/##\\', vu * .8);
      ecrire(lx + 6, hz - 1, ' || ', vu * .8);
    }
    montrer();
  }

  function visible() { return !document.hidden && boite.clientHeight >= 40 && !/(?:chambre|labo|dressing|ville)-open/.test(document.body.className); }
  function image(now) {
    requestAnimationFrame(image);
    if (now - avant < 70) return;
    const dt = Math.min(.2, (now - avant) / 1000); avant = now;
    if (!visible()) return;
    taille();
    const c = getComputedStyle(boite).color;
    if (c !== encre) preparer(c);
    let son = 0; try { son = state.playing ? Math.min(1, state.level || 0) : 0; } catch (_) {}
    houle += ((.2 + son * .95) - houle) * dt * 2.5;
    eclat = Math.max(0, eclat - dt * 3.2);
    dessiner(calme.matches ? 2.4 : now / 1000);
  }
  window.addEventListener('boxscreen:beat', () => { if (!calme.matches) eclat = 1; });
  new ResizeObserver(() => { boite.classList.toggle('trop-bas', boite.clientHeight < 40); }).observe(boite);
  if (document.fonts) document.fonts.ready.then(() => { encre = ''; });
  requestAnimationFrame(image);
})();
