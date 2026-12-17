  // ── Figurine (11 décembre) : ton agent du mois en hologramme ASCII, au-dessus d'un projecteur posé sur son bureau gaming ──
  // L'agent le plus joué depuis le 1er du mois (clé « figurine » de GET /api/phospho/chambre, phospho_chambre.figurine).
  // Le dessin vient de agents_ascii/<agent>.txt (GET /agents/<slug>.txt), sinon de son image (agents_icons, /agents/<slug>.img),
  // sinon de son nom. Il est réduit en HOLO_COLS x HOLO_ROWS caractères et dessiné une seule fois par agent et par thème
  // (vert, rouge en Valorant). Ensuite seuls transform et opacity bougent (style .ch-holo) : pas de redessin en continu.
  const HOLO_COLS = 40, HOLO_ROWS = 52, HOLO_CW = 5, HOLO_CH = 6, HOLO_RAMPE = ' .:-=+*#%@';
  const holoDensite = c => c === ' ' || c === ' ' ? 0 : HOLO_RAMPE.indexOf(c) > 0 ? HOLO_RAMPE.indexOf(c) / 9 : .5;
  // Un texte ASCII → rows lignes de cols valeurs (0 vide, 1 plein), proportions gardées (un caractère est à peu près
  // 0,55 fois plus large que haut), centré, posé en bas (il tient debout sur le projecteur).
  function holoGrille(texte, cols, rows) {
    const L = String(texte || '').replace(/\r/g, '').split('\n');
    while (L.length && !L[0].trim()) L.shift();
    while (L.length && !L[L.length - 1].trim()) L.pop();
    const out = Array.from({ length: rows }, () => new Array(cols).fill(0));
    if (!L.length) return out;
    let gauche = Infinity, droite = 0;
    for (const l of L) if (l.trim()) { gauche = Math.min(gauche, l.search(/\S/)); droite = Math.max(droite, l.replace(/\s+$/, '').length); }
    const src = L.map(l => l.slice(gauche, droite)), C = droite - gauche, R = src.length;
    const W = cols * HOLO_CW, H = rows * HOLO_CH, sw = C * .55, sh = R;
    const k = Math.min(W / sw, H / sh), ox = (W - sw * k) / 2, oy = H - sh * k;
    for (let y = 0; y < rows; y++) {
      const r0 = Math.max(0, Math.floor((y * HOLO_CH - oy) / k)), r1 = Math.min(R, Math.ceil(((y + 1) * HOLO_CH - oy) / k));
      for (let x = 0; x < cols; x++) {
        const c0 = Math.max(0, Math.floor((x * HOLO_CW - ox) / k / .55)), c1 = Math.min(C, Math.ceil(((x + 1) * HOLO_CW - ox) / k / .55));
        let s = 0, n = 0;
        for (let r = r0; r < r1; r++) for (let c = c0; c < c1; c++) { s += holoDensite(src[r][c] || ' '); n++; }
        out[y][x] = n ? Math.min(1, s / n) : 0;
      }
    }
    return out;
  }
  // Une image (icône de l'agent) ou un nom écrit en gros → la même grille, en lisant la lumière de chaque case.
  function holoDepuisDessin(dessiner, cols, rows) {
    const cv = document.createElement('canvas'), W = cols * HOLO_CW, H = rows * HOLO_CH;
    cv.width = W; cv.height = H;
    const ctx = cv.getContext('2d');
    dessiner(ctx, W, H);
    const d = ctx.getImageData(0, 0, W, H).data, out = [];
    for (let y = 0; y < rows; y++) {
      const ligne = [];
      for (let x = 0; x < cols; x++) {
        let s = 0;
        for (let py = y * HOLO_CH; py < (y + 1) * HOLO_CH; py++) for (let px = x * HOLO_CW; px < (x + 1) * HOLO_CW; px++) {
          const i = (py * W + px) * 4;
          s += (Math.max(d[i], d[i + 1], d[i + 2]) / 255) * (d[i + 3] / 255);
        }
        ligne.push(s / (HOLO_CW * HOLO_CH));
      }
      out.push(ligne);
    }
    return out;
  }
  // Le projecteur sur le bureau gaming (choix de Hedi), au bout du plateau côté pièce, derrière la souris, et l'hologramme
  // qui flotte au-dessus. Rangés dans le coin qui pivote (gaming, decor.js) ; l'hologramme est tourné d'un quart de tour
  // dans l'autre sens pour nous faire face.
  host = gaming;
  box(at(220), 32, 8, 32, -160, 82, 'var(--t3)', 'linear-gradient(var(--t4),var(--t2))', 'var(--t2)');
  mk({ left: at(224), bottom: '90px', width: '24px', height: '24px', borderRadius: '50%', transformOrigin: 'center bottom',
    transform: 'translateZ(-164px) rotateX(90deg)', background: 'radial-gradient(circle,var(--t8) 0 18%,rgba(var(--sr),.55) 38%,transparent 70%)' }, 'ch-flat');
  const holo = mk({ left: at(181), bottom: '92px', width: '110px', height: '165px', transform: 'translateZ(-176px) rotateY(90deg)' }, 'ch-flat ch-holo ch-ghost');
  host = world;
  holo.dataset.k = 'figurine';
  holo.innerHTML = '<i class="ch-holo-cone"></i><canvas width="' + HOLO_COLS * HOLO_CW + '" height="' + HOLO_ROWS * HOLO_CH + '"></canvas><i class="ch-holo-scan"></i>';
  const holoCv = holo.querySelector('canvas');
  let holoAgent = '', holoTheme = '', holoGrid = null, holoJeton = 0;
  const holoCouleur = () => document.body.classList.contains('valo') ? 'valo' : (document.body.dataset || {}).couleur || 'vert';
  function holoDessiner() {
    const ctx = holoCv.getContext('2d');
    ctx.clearRect(0, 0, holoCv.width, holoCv.height);
    if (!holoGrid) return;
    holoTheme = holoCouleur();
    const sig = getComputedStyle(root).getPropertyValue('--sig').trim() || '#2bff88';
    let max = 0;
    for (const ligne of holoGrid) for (const v of ligne) max = Math.max(max, v);
    if (!max) return;
    ctx.fillStyle = sig; ctx.shadowColor = sig; ctx.shadowBlur = 3;     // une lueur, dessinée une seule fois
    ctx.font = '700 ' + (HOLO_CH + 1) + 'px "JetBrains Mono",monospace';
    ctx.textBaseline = 'top';
    for (let y = 0; y < HOLO_ROWS; y++) for (let x = 0; x < HOLO_COLS; x++) {
      const v = Math.sqrt(holoGrid[y][x] / max);                     // contraste étiré : le plus dense est plein
      if (v < .2) continue;
      ctx.globalAlpha = .35 + .65 * v;
      ctx.fillText(HOLO_RAMPE[Math.max(1, Math.round(v * 9))], x * HOLO_CW, y * HOLO_CH);
    }
    ctx.globalAlpha = 1;
  }
  async function holoCharger(f) {
    const jeton = ++holoJeton;
    let grid = null;
    try {
      const r = await fetch('/agents/' + encodeURIComponent(f.slug) + '.txt', { cache: 'no-store' });
      if (r.ok) { const t = await r.text(); if (t.trim()) grid = holoGrille(t, HOLO_COLS, HOLO_ROWS); }
    } catch (_) {}
    if (!grid) grid = await new Promise(res => {
      const im = new Image();
      im.onload = () => res(holoDepuisDessin((ctx, W, H) => {
        const k = Math.min(W / im.width, H / im.height), w = im.width * k, h = im.height * k;
        ctx.drawImage(im, (W - w) / 2, H - h, w, h);
      }, HOLO_COLS, HOLO_ROWS));
      im.onerror = () => res(null);
      im.src = '/agents/' + encodeURIComponent(f.slug) + '.img';
    });
    if (!grid) grid = holoDepuisDessin((ctx, W, H) => {                // ni dessin ni image : son nom, en lettres debout
      ctx.fillStyle = '#fff'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      const nom = String(f.agent).toUpperCase().slice(0, 8);
      ctx.font = '800 ' + Math.floor(H / Math.max(4, nom.length) * .9) + 'px Oxanium,sans-serif';
      [...nom].forEach((c, i) => ctx.fillText(c, W / 2, (i + .5) * H / nom.length));
    }, HOLO_COLS, HOLO_ROWS);
    if (jeton !== holoJeton) return;                                   // un autre agent est arrivé entre-temps
    holoGrid = grid;
    holoDessiner();
  }
  // Appelé par render() d'objets.js à chaque chargement des données de la chambre, et par drawTele() (thème changé).
  const figurineDe = data => {
    const f = data && data.figurine;
    return f && typeof f.agent === 'string' && f.agent.trim() && typeof f.slug === 'string' && /^[a-z0-9-]{1,40}$/.test(f.slug)
      ? { agent: f.agent.trim(), slug: f.slug, parties: Math.max(1, Math.floor(Number(f.parties)) || 1) } : null;
  };
  function renderFigurine(data) {
    const f = figurineDe(data);
    setObj('figurine', !!f, f ? f.agent + ' · ' + plural(f.parties, 'partie') + ' ce mois-ci' : '', 'Pas encore de partie ce mois-ci');
    holo.title = f ? 'Ton agent du mois : ' + f.agent : '';
    if (!f) { holoAgent = ''; holoGrid = null; holoJeton++; holoDessiner(); return; }
    if (f.slug !== holoAgent) { holoAgent = f.slug; holoCharger(f); }
  }
  function holoSuitTheme() {
    if (holoGrid && holoTheme !== holoCouleur()) holoDessiner();
  }

