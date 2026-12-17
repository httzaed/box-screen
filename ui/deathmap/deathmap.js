(function () {
  const root = document.getElementById('deathmap');
  if (!root) return;
  const $ = id => document.getElementById(id);
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
  const STORE = 'deathmap-filters';
  const SIDES = ['', 'attaque', 'défense'];
  const f = { side: 0, comp: true, cur: false, first: false };          // filtres, gardés d'une fois sur l'autre
  try { const s = JSON.parse(localStorage.getItem(STORE) || '{}'); for (const k in f) if (typeof s[k] === typeof f[k]) f[k] = s[k]; } catch (_) {}
  let open = false, data = null, focus = -1, zoneSel = -1, hover = -1, view = null, timer = 0, tries = 0, raf = 0, tiles = [];
  const AUTO = 'deathmap-auto', AUTO_AFTER_MS = 10000, AUTO_MAX_MS = 75000;
  let autoOn = true, auto = null;                                       // auto = { at, hudAt } tant que l'écran s'est ouvert tout seul
  try { autoOn = localStorage.getItem(AUTO) !== '0'; } catch (_) {}
  const imgs = {};                                                      // plan de chaque map : image, ou false si elle manque
  const grid = $('dm-grid'), focusEl = $('dm-focus'), big = $('dm-big'), tip = $('dm-tip');

  // Une mort = [u, v, côté, 1re mort, compétition, acte en cours, u tueur, v tueur, zone, dixièmes de s, manche, match, arme]
  const keep = d => (!f.side || d[2] === f.side) && (!f.comp || d[4]) && (!f.cur || d[5]) && (!f.first || d[3]);
  const kept = m => m.deaths.filter(keep);
  const nb = (n, word) => n.toLocaleString('fr-FR') + ' ' + word + (n > 1 ? 's' : '');
  const pct = (a, b) => b ? Math.round(100 * a / b) + ' %' : '';
  const clock = t => Math.floor(t / 600) + ':' + String(Math.floor(t / 10) % 60).padStart(2, '0');
  const games = list => new Set(list.map(d => d[11])).size;
  function tally(list, key) {                                           // [[nom, nombre]] du plus au moins fréquent
    const c = new Map();
    for (const d of list) { const k = key(d); if (k) c.set(k, (c.get(k) || 0) + 1); }
    return [...c].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]));
  }
  function near(m, u, v) {                                              // le repère le plus proche d'un point du plan
    let best = '', bd = Infinity;
    for (const [name, lu, lv] of m.labels || []) { const q = (lu - u) ** 2 + (lv - v) ** 2; if (q < bd) { bd = q; best = name; } }
    return best;
  }
  function rgb(name, fallback) {
    const v = getComputedStyle(document.body).getPropertyValue(name).trim();
    const h = /^#[0-9a-f]{6}$/i.test(v) ? v : fallback;
    return [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  }

  // ── Carte de chaleur : chaque mort ajoute une tache douce, puis on colore du profond au clair ──
  const N = 160, R = 9, W = 2 * R + 1;
  const K = new Float32Array(W * W);
  for (let y = -R; y <= R; y++) for (let x = -R; x <= R; x++) K[(y + R) * W + x + R] = Math.exp(-(x * x + y * y) / (2 * (R / 2.4) ** 2));
  const heats = new Map();                                              // cartes déjà calculées (vidées à chaque rechargement)
  function heat(list, key) {
    key += '|' + list.length + '|' + JSON.stringify(f) + '|' + document.body.classList.contains('valo') + ((document.body.dataset || {}).couleur || 'vert');
    if (heats.has(key)) return heats.get(key);
    const g = new Float32Array(N * N);
    let max = 0;
    for (const d of list) {
      const cx = Math.round(d[0] * N), cy = Math.round(d[1] * N);
      for (let dy = -R; dy <= R; dy++) {
        const y = cy + dy; if (y < 0 || y >= N) continue;
        for (let dx = -R; dx <= R; dx++) {
          const x = cx + dx; if (x < 0 || x >= N) continue;
          const v = (g[y * N + x] += K[(dy + R) * W + dx + R]);
          if (v > max) max = v;
        }
      }
    }
    const c = document.createElement('canvas'); c.width = c.height = N;
    const ctx = c.getContext('2d'), im = ctx.createImageData(N, N);
    const lo = rgb('--g-deep', '#00793b'), mid = rgb('--g-neon', '#2bff88'), hi = rgb('--g-light', '#f0ede8');
    const top = Math.max(max, 2.4);                                     // une mort seule ne doit pas briller comme vingt
    for (let i = 0; i < N * N; i++) {
      const t = g[i] / top; if (t < .02) continue;
      const [a, b, p] = t < .5 ? [lo, mid, t / .5] : [mid, hi, (t - .5) / .5], o = i * 4;
      for (let k = 0; k < 3; k++) im.data[o + k] = a[k] + (b[k] - a[k]) * p;
      im.data[o + 3] = Math.min(1, t * 1.7) * 232;
    }
    ctx.putImageData(im, 0, 0);
    if (heats.size > 60) heats.clear();
    heats.set(key, c);
    return c;
  }
  function picture(m) {
    if (!m.icon) return null;
    let im = imgs[m.slug];
    if (im === false) return null;
    if (!im) {
      im = imgs[m.slug] = new Image();
      im.onload = () => { pnlKey = ''; schedule(); };
      im.onerror = () => { imgs[m.slug] = false; };
      im.src = '/maps/' + m.slug + '.png';
    }
    return im.complete && im.naturalWidth ? im : null;
  }
  function draw(cv, m, list, large, key) {
    const r = cv.getBoundingClientRect();
    if (r.width < 4 || r.height < 4) return null;
    const dpr = Math.min(2, window.devicePixelRatio || 1), w = Math.round(r.width * dpr), h = Math.round(r.height * dpr);
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
    const ctx = cv.getContext('2d');
    ctx.clearRect(0, 0, w, h);
    const pad = (large ? 14 : 8) * dpr, S = Math.max(10, Math.min(w, h) - 2 * pad), ox = (w - S) / 2, oy = (h - S) / 2;
    const img = picture(m);
    if (img) {                                                          // même sens pour toutes les maps : attaquants en bas (m.rot quarts de tour)
      ctx.save(); ctx.globalAlpha = .8;
      ctx.translate(ox + S / 2, oy + S / 2); ctx.rotate((m.rot || 0) * Math.PI / 2);
      ctx.drawImage(img, -S / 2, -S / 2, S, S);
      ctx.restore();
    }
    if (list.length) { ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'high'; ctx.drawImage(heat(list, m.name + '|' + (key || '')), ox, oy, S, S); }
    return { ox, oy, S, dpr, ctx };
  }
  function drawBig(m, list) {
    const v = draw(big, m, zoneSel >= 0 ? list.filter(d => d[8] === zoneSel) : list, true, 'z' + zoneSel);
    view = v && { ox: v.ox, oy: v.oy, S: v.S, dpr: v.dpr, list };
    if (!v) return;
    const { ctx, ox, oy, S, dpr } = v, ink = rgb('--g-light', '#f0ede8').join(',');
    ctx.font = `${Math.round(10.5 * dpr)}px 'JetBrains Mono',Consolas,monospace`;
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle'; ctx.lineJoin = 'round';
    ctx.lineWidth = 3 * dpr; ctx.strokeStyle = 'rgba(1,3,2,.75)'; ctx.fillStyle = `rgba(${ink},.62)`;
    for (const [name, u, vv] of m.labels || []) {                       // repères du jeu, écrits à leur place
      const x = ox + u * S, y = oy + vv * S;
      ctx.strokeText(name, x, y); ctx.fillText(name, x, y);
    }
    list.forEach((d, i) => {                                            // un point par mort
      const off = zoneSel >= 0 && d[8] !== zoneSel;
      ctx.fillStyle = `rgba(${ink},${off ? .12 : .7})`;
      ctx.beginPath(); ctx.arc(ox + d[0] * S, oy + d[1] * S, (i === hover ? 4 : 1.7) * dpr, 0, 6.3); ctx.fill();
    });
    const d = list[hover];
    if (d) {                                                            // la mort survolée : le trait part du tueur
      const x = ox + d[0] * S, y = oy + d[1] * S;
      ctx.strokeStyle = `rgba(${ink},.95)`; ctx.lineWidth = 1.5 * dpr;
      if (d[6] != null && d[7] != null) {
        const kx = ox + d[6] * S, ky = oy + d[7] * S;
        ctx.setLineDash([5 * dpr, 4 * dpr]); ctx.beginPath(); ctx.moveTo(kx, ky); ctx.lineTo(x, y); ctx.stroke(); ctx.setLineDash([]);
        ctx.beginPath(); ctx.arc(kx, ky, 6 * dpr, 0, 6.3); ctx.stroke();
      }
      ctx.beginPath(); ctx.arc(x, y, 8 * dpr, 0, 6.3); ctx.stroke();
    }
  }

  // ── Les maps du pool côte à côte, et la case de bilan ──
  function buildGrid() {
    grid.replaceChildren();
    const pool = data.maps.filter(m => m.pool);
    tiles = pool.map((m, i) => {
      const card = el('button', 'dm-card'); card.type = 'button';
      const cv = document.createElement('canvas'), wait = el('div', 'dm-wait'), cap = el('div', 'dm-cap');
      const name = el('b', '', m.name), n = el('em'), sub = el('span');
      cap.append(name, n, sub);
      card.append(cv, wait, cap);
      if (i < 9) card.append(el('span', 'dm-key', String(i + 1)));
      card.addEventListener('click', () => setFocus(data.maps.indexOf(m)));
      grid.append(card);
      return { m, card, cv, wait, n, sub };
    });
    const sum = el('div', 'dm-card dm-sum'); sum.id = 'dm-sum';
    grid.append(sum);
    grid.style.setProperty('--cols', Math.max(2, Math.ceil((pool.length + 1) / 2)));
  }
  function paintGrid() {
    let total = 0, firsts = 0, atk = 0, def = 0, best = null;
    const all = [];
    for (const t of tiles) {
      const m = t.m, list = kept(m);
      total += list.length; all.push(...list);
      const z = tally(list, d => m.zones[d[8]])[0];
      if (z && (!best || z[1] > best[2])) best = [m.name, z[0], z[1]];
      for (const d of list) { firsts += d[3]; atk += d[2] === 1; def += d[2] === 2; }
      t.n.textContent = list.length ? nb(list.length, 'mort') : '';
      t.sub.textContent = !m.ready ? 'Plan en cours de téléchargement'
        : list.length ? 'Surtout ' + (z ? z[0] + ' (' + z[1] + ')' : 'zone inconnue') + ' · ' + nb(games(list), 'match')
        : m.deaths.length ? 'Rien avec ces filtres' : m.games ? nb(m.games, 'match') + ' sans position pour l’instant' : 'Pas encore jouée';
      t.wait.textContent = !m.ready ? 'Plan en cours de téléchargement…' : !m.icon ? 'Image du plan en cours de téléchargement…' : '';
      t.wait.hidden = !t.wait.textContent;
      t.card.setAttribute('aria-label', m.name + ' : ' + (list.length ? nb(list.length, 'mort') : 'aucune mort localisée'));
      draw(t.cv, m, list, false);
    }
    const sum = $('dm-sum'); sum.replaceChildren();
    sum.append(el('p', 'dm-h', 'Sur les ' + tiles.length + ' maps du pool'));
    if (!total) {
      sum.append(el('div', 'dm-big', '0'), el('p', 'dm-small', data.total
        ? 'Aucune mort avec ces filtres. Enlève un filtre en haut à droite.'
        : 'Aucune mort localisée pour l’instant. Les positions arrivent avec le rattrapage de l’historique (quelques minutes après le lancement), puis à chaque nouveau match.'));
    } else {
      const line = (k, v) => { const l = el('div', 'dm-line'); l.append(el('span', '', k), el('b', '', v)); return l; };
      sum.append(el('div', 'dm-big', total.toLocaleString('fr-FR')), el('p', 'dm-small', 'sur ' + nb(tiles.reduce((s, t) => s + games(kept(t.m)), 0), 'match')));
      if (best) sum.append(line('Zone la plus mortelle', best[0] + ' · ' + best[1] + ' (' + best[2] + ')'));
      if (!f.side && atk + def) sum.append(line('Attaque / défense', pct(atk, atk + def) + ' / ' + pct(def, atk + def)));
      sum.append(line('Premières morts', firsts + ' (' + pct(firsts, total) + ')'));
      sum.append(line('Avant 20 secondes', pct(all.filter(d => d[9] < 200).length, total)));
    }
    const others = data.maps.filter(m => !m.pool && m.deaths.length);
    if (others.length) {
      const chips = el('div', 'dm-chips');
      for (const m of others) { const b = el('button', 'dm-b', m.name + ' ' + kept(m).length); b.type = 'button'; b.addEventListener('click', () => setFocus(data.maps.indexOf(m))); chips.append(b); }
      sum.append(el('p', 'dm-h', 'Hors pool'), chips);
    }
    return total;
  }

  // ── Une map en grand : zones, tueurs, détail au survol ──
  function rows(box, items, total, pick, max) {
    box.replaceChildren();
    if (!items.length) { box.append(el('li', 'dm-small', 'Rien à montrer.')); return; }
    const top = items[0][1];
    items.slice(0, max).forEach(([name, n, idx]) => {
      const li = document.createElement('li'), row = el(pick ? 'button' : 'div', 'dm-row'), bar = el('i'), fill = el('em');
      fill.style.width = Math.round(100 * n / top) + '%'; bar.append(fill);
      row.append(el('span', '', name), el('b', '', n + ' · ' + pct(n, total)), bar);
      if (pick) { row.type = 'button'; row.setAttribute('aria-pressed', String(zoneSel === idx)); row.addEventListener('click', () => { zoneSel = zoneSel === idx ? -1 : idx; hover = -1; schedule(); }); }
      li.append(row); box.append(li);
    });
  }
  function paintFocus() {
    const m = data.maps[focus], list = kept(m);
    if (zoneSel >= m.zones.length) zoneSel = -1;
    $('dm-name').textContent = m.name;
    $('dm-n').textContent = list.length.toLocaleString('fr-FR');
    const g = games(list);
    $('dm-n-sub').textContent = list.length ? 'sur ' + nb(g, 'match') + ' · ' + (list.length / g).toFixed(1).replace('.', ',') + ' par match'
      : !m.ready ? 'Plan en cours de téléchargement.' : m.deaths.length ? 'Rien avec ces filtres.' : 'Aucune mort localisée sur cette map pour l’instant.';
    const facts = $('dm-facts'); facts.replaceChildren();
    if (list.length) {
      const line = (k, v) => { const l = el('div', 'dm-line'); l.append(el('span', '', k), el('b', '', v)); facts.append(l); };
      const atk = list.filter(d => d[2] === 1).length, def = list.filter(d => d[2] === 2).length, fd = list.filter(d => d[3]).length;
      if (!f.side && atk + def) line('Attaque / défense', atk + ' / ' + def);
      line('Premières morts', fd + ' (' + pct(fd, list.length) + ')');
      line('Avant 20 secondes', pct(list.filter(d => d[9] < 200).length, list.length));
      const w = tally(list, d => m.weapons[d[12]])[0];
      if (w) line('Arme qui me tue le plus', w[0] + ' (' + w[1] + ')');
    }
    rows($('dm-zones'), tally(list, d => m.zones[d[8]]).map(([name, n]) => [name, n, m.zones.indexOf(name)]), list.length, true, 6);
    $('dm-zones-hint').textContent = list.length ? (zoneSel >= 0 ? 'Zone choisie : ' + m.zones[zoneSel] + '. Clique encore pour tout revoir.' : 'Clique une zone pour ne voir qu’elle sur la carte.') : '';
    const shown = zoneSel >= 0 ? list.filter(d => d[8] === zoneSel) : list;
    const src = shown.filter(d => d[6] != null && d[7] != null);
    rows($('dm-from'), tally(src, d => near(m, d[6], d[7])), src.length, false, 5);
    const wait = $('dm-big-wait');
    wait.textContent = !m.ready ? 'Plan en cours de téléchargement…' : !m.icon ? 'Image du plan en cours de téléchargement…' : '';
    wait.hidden = !wait.textContent;
    big.setAttribute('aria-label', 'Carte de mes morts sur ' + m.name + ' : ' + nb(list.length, 'mort'));
    drawBig(m, list);
    showTip();
    return list.length;
  }
  function showTip() {
    const m = data && data.maps[focus], d = m && view && view.list[hover];
    tip.hidden = !d;
    if (!d) return;
    const mt = m.matches[d[11]] || {}, when = Date.parse(mt.at);
    const from = d[6] != null && d[7] != null ? near(m, d[6], d[7]) : '';
    tip.replaceChildren(
      el('b', '', 'Manche ' + d[10] + ' · ' + clock(d[9]) + (SIDES[d[2]] ? ' · ' + SIDES[d[2]] : '') + (d[3] ? ' · première mort' : '')),
      el('div', '', (m.zones[d[8]] || 'Zone inconnue') + (from ? ', tué depuis ' + from : '')),
      el('div', '', m.weapons[d[12]] || ''),
      el('div', '', [when ? new Date(when).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' }) : '', mt.agent, mt.res && mt.res + ' ' + mt.score].filter(Boolean).join(' · ')));
    const stage = $('dm-stage'), x = (view.ox + d[0] * view.S) / view.dpr, y = (view.oy + d[1] * view.S) / view.dpr;
    tip.style.left = Math.max(6, Math.min(stage.clientWidth - tip.offsetWidth - 6, x + 16)) + 'px';
    tip.style.top = Math.max(6, Math.min(stage.clientHeight - tip.offsetHeight - 6, y + 16)) + 'px';
  }
  big.addEventListener('mousemove', e => {
    if (!view) return;
    const r = big.getBoundingClientRect(), x = (e.clientX - r.left) * view.dpr, y = (e.clientY - r.top) * view.dpr;
    let best = -1, bd = (14 * view.dpr) ** 2;
    view.list.forEach((d, i) => {
      if (zoneSel >= 0 && d[8] !== zoneSel) return;
      const q = (view.ox + d[0] * view.S - x) ** 2 + (view.oy + d[1] * view.S - y) ** 2;
      if (q < bd) { bd = q; best = i; }
    });
    if (best !== hover) { hover = best; schedule(); }
  });
  big.addEventListener('mouseleave', () => { if (hover !== -1) { hover = -1; schedule(); } });

  // ── Affichage ──
  function schedule() { if (!raf) raf = requestAnimationFrame(render); }
  function render() {
    raf = 0;
    if (!open) return;
    root.querySelectorAll('[data-side]').forEach(b => b.setAttribute('aria-pressed', String(Number(b.dataset.side) === f.side)));
    root.querySelectorAll('[data-tog]').forEach(b => b.setAttribute('aria-pressed', String(f[b.dataset.tog])));
    $('dm-auto').setAttribute('aria-pressed', String(autoOn));
    if (!data) { $('dm-count').textContent = 'Chargement…'; return; }
    $('dm-cur').title = data.season_label ? 'Garder seulement l’acte en cours : ' + data.season_label : 'Garder seulement l’acte en cours';
    const inFocus = focus >= 0 && data.maps[focus];
    grid.hidden = !!inFocus; focusEl.hidden = !inFocus;
    if (!inFocus) { focus = -1; tip.hidden = true; }
    const n = inFocus ? paintFocus() : paintGrid();
    $('dm-count').replaceChildren(el('b', '', nb(n, 'mort')), document.createTextNode(inFocus ? ' sur ' + data.maps[focus].name : ' sur le pool'));
    const missing = data.games - data.located;
    $('dm-note').textContent = auto && inFocus ? 'Chargement du match sur ' + data.maps[focus].name + '. Se ferme tout seul quand la partie commence.'
      : data.error ? data.error.charAt(0).toUpperCase() + data.error.slice(1) + '. Nouvel essai dans 10 minutes.'
      : data.backfill ? 'Rattrapage de l’historique en cours : les matchs arrivent petit à petit.'
      : missing > 0 ? 'Position connue pour ' + nb(data.located, 'match') + ' sur ' + data.games + '. Les plus anciens n’en ont pas.'
      : data.located ? 'Position connue pour tes ' + nb(data.located, 'match') + '.' : '';
  }
  function setFocus(i) {
    focus = i >= 0 && data && data.maps[i] ? i : -1;
    zoneSel = -1; hover = -1;
    schedule();
  }
  function step(dir) {
    if (!data || focus < 0) return;
    const n = data.maps.length;
    setFocus((focus + dir + n) % n);
  }
  async function pull() {                                               // lit les données (écran ouvert ou non)
    try {
      const r = await fetch('/api/valorant/deathmap', { cache: 'no-store' });
      const d = r.ok ? await r.json() : null;
      if (d && d.ok && Array.isArray(d.maps)) {
        const same = data && data.maps.length === d.maps.length && data.maps.every((m, i) => m.name === d.maps[i].name);
        const shown = focus >= 0 && data && data.maps[focus] ? data.maps[focus].name : '';
        data = d;
        heats.clear();
        for (const m of d.maps) if (m.icon && imgs[m.slug] === false) delete imgs[m.slug];
        if (!same || !tiles.length) { buildGrid(); focus = shown ? d.maps.findIndex(m => m.name === shown) : -1; }
        else tiles.forEach(t => { t.m = d.maps.find(m => m.name === t.m.name) || t.m; });
      }
    } catch (_) {}
  }
  async function load() {
    clearTimeout(timer);
    if (!open) return;
    await pull();
    if (!open) return;
    schedule();
    // Tant qu'il manque un plan, une image ou des matchs : on redemande doucement (4 s, 2 minutes au plus)
    const waiting = !data || data.loading || data.backfill || data.maps.some(m => m.pool && (!m.ready || !m.icon));
    if (waiting && ++tries < 30) timer = setTimeout(load, 4000);
  }
  function show(mapIndex) {
    if (open) return;
    open = true; tries = 0; focus = mapIndex >= 0 ? mapIndex : -1; zoneSel = -1; hover = -1; auto = null;
    root.hidden = false;
    schedule();
    load();
  }
  function hide() {
    if (!open) return;
    open = false; auto = null;
    clearTimeout(timer);
    root.hidden = true;
  }
  function back() { focus >= 0 && !auto ? setFocus(-1) : hide(); }

  // ── Chargement d'un match : la map qui arrive s'ouvre toute seule ──
  // Départ : la sélection d'agent (PREGAME) laisse place à la partie (INGAME). Fin : 10 s après que le HUD du jeu
  // est lu à l'écran (début de la phase d'achat), ou 75 s au plus, ou dès que la partie s'arrête.
  // Un clic dans l'écran = tu as pris la main : il ne se ferme plus tout seul.
  async function autoShow(name) {
    if (!data || !data.maps.some(m => m.name === name)) await pull();
    const i = data ? data.maps.findIndex(m => m.name === name) : -1;
    if (i < 0 || !data.maps[i].ready || !kept(data.maps[i]).length) return;     // rien à montrer sur cette map
    if (open || busy()) return;
    show(i);
    auto = { at: Date.now(), hudAt: 0 };
    schedule();
  }
  // ── Pendant la partie : panneau 07 de l'écran En partie, pour le côté joué (il bascule à la mi-temps) ──
  const pnl = $('vi-p-dm'), pcv = $('vi-dm-cv'), board = pnl && pnl.parentElement;
  let pnlKey = '';
  function paintPanel(L, st) {
    if (!pnl) return;
    const m = st === 'INGAME' && data && L.map ? data.maps.find(x => x.name === L.map) : null;
    const now = typeof window.valoCurrentSide === 'function' ? window.valoCurrentSide(L, st) : L.side;
    const side = now === 'attack' ? 1 : now === 'defense' ? 2 : 0;
    const list = m && m.ready ? m.deaths.filter(d => !side || d[2] === side) : [];
    const on = list.length > 0 && window.innerWidth >= 1500;             // écran trop étroit : l'écran En partie reste comme avant
    if (pnl.hidden === on) { pnl.hidden = !on; board.classList.toggle('dm', on); pnlKey = ''; }
    if (!on || $('valo-ingame').hidden) return;
    const r = pcv.getBoundingClientRect();
    const key = [m.name, side, list.length, Math.round(r.width), Math.round(r.height), document.body.classList.contains('valo'), (document.body.dataset || {}).couleur || 'vert', !!picture(m)].join('|');
    if (key === pnlKey || r.width < 4) return;
    pnlKey = key;
    draw(pcv, m, list, false, 'pnl' + side);
    $('vi-dm-src').textContent = (side ? 'en ' + SIDES[side] : 'attaque et défense') + ' · ' + nb(list.length, 'mort');
    const top = tally(list, d => m.zones[d[8]]).slice(0, 3);
    $('vi-dm-top').replaceChildren(document.createTextNode('Surtout '), ...top.flatMap(([z, n], i) => [document.createTextNode(i ? ', ' : ''), el('b', '', z), document.createTextNode(' (' + n + ')')]));
    $('vi-dm').setAttribute('aria-label', 'Mes morts sur ' + m.name + (side ? ' en ' + SIDES[side] : '') + ' : ' + nb(list.length, 'mort') + '. Ouvrir en grand.');
  }
  if (pnl) $('vi-dm').addEventListener('click', () => {
    const L = ((typeof valState !== 'undefined' && valState) || {}).live || {};
    const i = data ? data.maps.findIndex(m => m.name === L.map) : -1;
    if (!open && i >= 0) show(i);
  });

  let liveWas = null, pulledFor = '';
  setInterval(() => {
    const v = (typeof valState !== 'undefined' && valState) || {}, L = v.live || {};
    const st = L.running === false ? null : L.state || null;
    // Données lues dès la sélection d'agent (ou en arrivant en cours de partie) : prêtes pour le chargement et le panneau
    if (!open && (st === 'PREGAME' || st === 'INGAME') && L.map && pulledFor !== L.map) { pulledFor = L.map; pull().then(() => { pnlKey = ''; }); }
    if (st !== 'PREGAME' && st !== 'INGAME') pulledFor = '';
    paintPanel(L, st);
    if (autoOn && liveWas === 'PREGAME' && st === 'INGAME' && L.map && !open && !busy()) autoShow(L.map);
    if (auto && open) {
      const S = v.screen || {}, H = S.hud;
      const fresh = S.fresh != null ? S.fresh : Date.now() / 1000 - (+S.updated || 0) < 3;
      if (!auto.hudAt && fresh && H && (H.timer != null || H.health != null || H.credits != null)) auto.hudAt = Date.now();
      if (st !== 'INGAME' || (auto.hudAt && Date.now() - auto.hudAt > AUTO_AFTER_MS) || Date.now() - auto.at > AUTO_MAX_MS) hide();
    }
    liveWas = st;
  }, 500);
  root.addEventListener('pointerdown', () => { if (auto) { auto = null; schedule(); } });
  $('dm-auto').addEventListener('click', () => { autoOn = !autoOn; try { localStorage.setItem(AUTO, autoOn ? '1' : '0'); } catch (_) {} schedule(); });
  const save = () => { try { localStorage.setItem(STORE, JSON.stringify(f)); } catch (_) {} };
  root.querySelectorAll('[data-side]').forEach(b => b.addEventListener('click', () => { f.side = Number(b.dataset.side); hover = -1; save(); schedule(); }));
  root.querySelectorAll('[data-tog]').forEach(b => b.addEventListener('click', () => { f[b.dataset.tog] = !f[b.dataset.tog]; hover = -1; save(); schedule(); }));
  $('dm-close').addEventListener('click', hide);
  $('dm-back').addEventListener('click', () => setFocus(-1));
  $('dm-prev').addEventListener('click', () => step(-1));
  $('dm-next').addEventListener('click', () => step(1));
  window.addEventListener('resize', () => { if (open) schedule(); });
  window.deathmap = { show: () => show(), hide, get open() { return open; }, get auto() { return !!auto; } };

  // ── Touches ── D ouvre seulement si aucun autre grand écran n'est ouvert. Une fois ouvert, les autres raccourcis attendent.
  const busy = () => (window.generique && window.generique.open) || (window.chambre && window.chambre.open) || (window.labo && window.labo.open)
    || ['wrapped', 'lyrics-only'].some(id => { const e = document.getElementById(id); return e && !e.hidden; })
    || !!document.querySelector('dialog[open]');
  window.addEventListener('keydown', e => {
    if (e.ctrlKey || e.altKey || e.metaKey) return;
    if (e.target.closest && e.target.closest('input, select, textarea, [contenteditable]')) return;
    const k = e.key.toLowerCase();
    if (!open) {
      if (k !== 'd' || e.repeat || busy()) return;
      e.preventDefault(); e.stopImmediatePropagation(); show();
      return;
    }
    e.stopImmediatePropagation();
    if (e.repeat) return;
    if (k === 'd') { e.preventDefault(); hide(); }
    else if (k === 'escape') { e.preventDefault(); back(); }
    else if (k === 'arrowleft' || k === 'arrowright') { e.preventDefault(); if (focus >= 0) step(k === 'arrowleft' ? -1 : 1); }
    else if (/^[1-9]$/.test(k) && data) { const m = data.maps.filter(x => x.pool)[Number(k) - 1]; if (m) { e.preventDefault(); setFocus(data.maps.indexOf(m)); } }
  }, true);
})();
