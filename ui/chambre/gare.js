  // ── Tableau de gare au-dessus de la cheminée ──
  // Le titre (2 rangées) puis l'artiste (2 rangées) du morceau en cours ; l'heure quand rien ne joue.
  // À chaque changement, seuls les volets dont la lettre change tournent : 7 à 11 lettres défilent dans l'ordre
  // de l'alphabet du tableau avant de tomber sur la bonne, et la vague part de la gauche.
  // Un tour de volet : le haut de l'ancienne lettre se rabat, puis le bas de la nouvelle se déplie.
  const FLAP = " ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789&'!?.,:+-/", FCOLS = 20, FROWS = 4;
  const FTURN = 92;                                    // millisecondes pour un tour de volet
  const FWAVE = 38;                                    // retard entre deux colonnes voisines
  const flapEl = $('ch-flap'), flaps = [];
  let flapKey = null, flapRaf = 0;
  for (let i = 0; i < FCOLS * FROWS; i++) {
    const cell = document.createElement('span'), part = {};
    cell.className = 'ft' + (i >= FCOLS * 2 ? ' ft-low' : '');
    for (const k of ['t', 'b', 'u', 'd']) {
      const half = document.createElement('b'), glyph = document.createElement('i');
      half.className = 'ft-' + k; half.append(glyph); cell.append(half);
      part[k] = half; part[k + 'g'] = glyph;
    }
    flapEl.append(cell);
    flaps.push({ ...part, now: 0, queue: [], at: 0, turning: false });
  }
  const flapShow = (f, v) => { f.now = v; f.tg.textContent = f.bg.textContent = FLAP[v]; };
  // Un tour : `from` → `to`. Les moitiés fixes montrent déjà la suite, les deux palettes font le mouvement.
  function flapTurn(f, to) {
    const from = f.now;
    f.now = to;
    f.ug.textContent = FLAP[from]; f.dg.textContent = FLAP[to];
    f.tg.textContent = FLAP[to];                        // sous la palette du haut : la lettre qui arrive
    if (f.ua) { f.ua.cancel(); f.da.cancel(); }         // les palettes du tour précédent sont libérées
    f.u.style.visibility = f.d.style.visibility = 'visible';
    f.ua = f.u.animate([{ transform: 'scaleY(1)', opacity: 1 }, { transform: 'scaleY(0)', opacity: .55 }],
      { duration: FTURN * .5, easing: 'ease-in', fill: 'forwards' });
    const down = f.da = f.d.animate([{ transform: 'scaleY(0)', opacity: .7 }, { transform: 'scaleY(1)', opacity: 1 }],
      { duration: FTURN * .5, delay: FTURN * .5, easing: 'ease-out', fill: 'both' });
    down.finished.then(() => {
      if (f.now !== to) return;                         // un autre tour a déjà pris la suite
      f.bg.textContent = FLAP[to];
      f.u.style.visibility = f.d.style.visibility = 'hidden';
    }, () => {});
  }
  function flapLoop(t) {
    let busy = false;
    for (const f of flaps) {
      if (!f.queue.length) continue;
      busy = true;
      if (t < f.at) continue;
      f.bg.textContent = FLAP[f.now];                   // la palette précédente est posée : le bas montre sa lettre
      flapTurn(f, f.queue.shift());
      f.at = t + FTURN;
    }
    flapRaf = busy && open ? requestAnimationFrame(flapLoop) : 0;
  }
  const flapClean = t => String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toUpperCase().replace(/[’`´]/g, "'")
    .split('').map(ch => FLAP.includes(ch) ? ch : ' ').join('').replace(/ +/g, ' ').trim();
  // Coupe aux espaces sur `rows` rangées de FCOLS volets ; un mot trop long est coupé net, le reste qui dépasse est abandonné
  function flapWrap(text, rows) {
    const out = [];
    let line = '';
    for (let word of flapClean(text).split(' ')) {
      while (word) {
        const room = FCOLS - line.length - (line ? 1 : 0);
        if (word.length <= room) { line += (line ? ' ' : '') + word; word = ''; }
        else if (!line && word.length > FCOLS) { out.push(word.slice(0, FCOLS)); word = word.slice(FCOLS); }
        else { out.push(line); line = ''; }
        if (out.length >= rows) return out.slice(0, rows);
      }
    }
    if (line) out.push(line);
    while (out.length < rows) out.push('');
    return out.slice(0, rows);
  }
  // Le titre sans les mentions de YouTube : « (Clip officiel) », « [Official Video] », « Visualizer » en fin de titre
  function flapTitle(t) {
    const short = String(t || '').replace(/[(\[][^)\]]*[)\]]/g, ' ')
      .replace(/\s+[-|·]?\s*(clip officiel|official (music )?video|official audio|official visualizer|visualizer|lyrics? video|audio|video)\s*$/i, ' ')
      .replace(/\s+/g, ' ').trim();
    return short || String(t || '');
  }
  function flapBoard() {
    let d = null;
    try { d = liveLyrics; } catch (_) {}
    if (d && d.active !== false && (d.artist || d.title)) return [...flapWrap(flapTitle(d.title), 2), ...flapWrap(d.artist, 2)];
    const n = new Date(), hm = String(n.getHours()).padStart(2, '0') + ':' + String(n.getMinutes()).padStart(2, '0');
    return ['', ' '.repeat((FCOLS - hm.length) >> 1) + hm, '', ''];   // l'heure au milieu de la 2e rangée
  }
  function drawFlap() {
    const rows = flapBoard(), key = rows.join('|');
    if (key === flapKey) return;
    flapKey = key;
    const want = rows.flatMap(r => r.padEnd(FCOLS).slice(0, FCOLS).split('').map(ch => FLAP.indexOf(ch)));
    flapEl.setAttribute('aria-label', 'Tableau de gare : ' + (rows.filter(Boolean).map(r => r.trim()).join(' ') || 'vide'));
    if (still.matches) {                                // mouvement réduit : les lettres changent d'un coup
      flaps.forEach((f, i) => { f.queue = []; flapShow(f, want[i]); });
      return;
    }
    const t0 = performance.now(), N = FLAP.length;
    flaps.forEach((f, i) => {
      const last = f.queue.length ? f.queue[f.queue.length - 1] : f.now;
      if (last === want[i]) return;                     // ce volet a déjà (ou aura) la bonne lettre : il ne bouge pas
      const col = i % FCOLS, row = Math.floor(i / FCOLS), turns = 7 + (col * 3 + row * 5) % 5;
      f.queue = [];
      for (let k = turns - 1; k >= 0; k--) f.queue.push((want[i] - k + N * 2) % N);
      if (f.queue[0] === f.now) f.queue.shift();        // pas de tour à vide sur la même lettre
      f.at = Math.max(f.at, t0 + col * FWAVE);
    });
    if (!flapRaf) flapRaf = requestAnimationFrame(flapLoop);
  }
  function flapReset() {                                // à la fermeture : tout s'arrête, les volets repartiront du vide
    cancelAnimationFrame(flapRaf); flapRaf = 0; flapKey = null;
    for (const f of flaps) {
      f.queue = []; f.at = 0;
      if (f.ua) { f.ua.cancel(); f.da.cancel(); f.ua = f.da = null; }
      f.u.style.visibility = f.d.style.visibility = 'hidden';
      flapShow(f, 0);
    }
  }

