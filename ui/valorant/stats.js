  // ── Écran Stats (tout l'historique HenrikDev, suit l'option compétition) ──
  const statsEl = $('valo-stats');
  let statsOpen = false;
  const fr = x => String(x).replace('.', ',');
  const dateFr = iso => { const t = Date.parse(iso); return t ? new Date(t).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' }) : ''; };
  function statsData() {
    const st = last && last.stats; if (!st) return null;
    const key = (seasonOnly ? 'season_' : '') + (compOnly ? 'competitive' : 'all');
    return st[key] || (seasonOnly ? null : st[compOnly ? 'competitive' : 'all']);
  }
  function seasonLabel(sh) {
    const st = last && last.stats;
    if (st && st.season_label) return st.season_label;
    const m = /^e(\d+)a(\d+)$/i.exec(sh || '');
    return m ? 'Épisode ' + m[1] + ' · Acte ' + m[2] : (sh ? 'Saison ' + sh.toUpperCase() : 'Saison en cours');
  }
  function applyScope() {
    const sh = last && last.stats ? last.stats.season : '';
    const sb = $('vs-season'), cb = $('vs-comp');
    sb.setAttribute('aria-pressed', String(seasonOnly)); cb.setAttribute('aria-pressed', String(compOnly));
    sb.firstChild.textContent = seasonOnly ? seasonLabel(sh) + ' ' : 'Tout l’historique ';
    cb.firstChild.textContent = compOnly ? 'Compétition ' : 'Tous les modes ';
  }
  function setSeason(on) {
    seasonOnly = on; try { localStorage.setItem('valo-season-only', on ? '1' : '0'); } catch (e) {}
    const sh = last && last.stats ? last.stats.season : '';
    toast(on ? seasonLabel(sh) : 'Tout l’historique', on);
    applyScope();
    if (last) render(last);
    if (statsOpen) { fillStats(); statsEl.classList.remove('vd-enter'); void statsEl.offsetWidth; statsEl.classList.add('vd-enter'); setTimeout(() => statsEl.classList.remove('vd-enter'), 3200); }
  }
  $('vs-season').addEventListener('click', () => setSeason(!seasonOnly));
  $('vs-comp').addEventListener('click', () => setComp(!compOnly));
  window.addEventListener('keydown', e => {
    if (e.key.toLowerCase() !== 'a' || e.ctrlKey || e.altKey || e.metaKey || e.repeat) return;
    if (e.target.closest('input, select, textarea, [contenteditable]')) return;
    if (!body.classList.contains('valo-show')) return;
    e.preventDefault(); setSeason(!seasonOnly);
  });
  // Petits outils de dessin pour l'écran Stats (tout tient sur une page)
  const T = (tag, cls, text) => el(tag, (cls ? cls + ' ' : '') + 't', text);   // texte en police terminal
  const box = id => typeof id === 'string' ? $(id) : id;
  const sgn = n => (n > 0 ? '+' : '') + n;
  const clean = a => a.filter(x => x && x !== 'Unknown').join(' · ');
  const short = s => ({ 'après-midi': 'Aprèm' })[s] || (s ? s[0].toUpperCase() + s.slice(1) : s);
  function na(id, msg) { const b = box(id); b.replaceChildren(T('p', 'vs-na', msg || 'Pas encore de données')); }
  // Barres horizontales : nom · barre · valeur · détail (repère à 50 % si mid)
  function rows(id, items, opts) {
    const b = box(id); b.replaceChildren(); opts = opts || {};
    if (!items.length) return na(b, opts.empty);
    items.forEach((x, i) => {
      const r = el('div', 'vs-row' + (x.lo ? ' lo' : '') + (x.unsure ? ' unsure' : '') + (x.cls ? ' ' + x.cls : '')); r.style.setProperty('--i', i);
      const nm = el('span', 'nm');
      if (x.ico) { const ic = agentIcon(x.ico); if (ic) nm.append(ic); }
      nm.append(el('span', '', x.name));
      const trk = el('div', 'trk'); const f = el('i', 'f'); f.style.setProperty('--f', Math.max(1.5, Math.min(100, x.f)));
      trk.append(f); if (opts.mid) trk.append(el('i', 'm'));
      r.append(nm, trk, el('b', '', x.txt), T('small', 'cnt', x.cnt || ''));
      if (x.title) r.title = x.title;
      b.append(r);
    });
  }
  // Colonnes verticales : valeur en haut, libellé en bas (repère à 50 % si mid)
  function cols(id, items, opts) {
    const b = box(id); b.replaceChildren(); opts = opts || {};
    if (!items.length) return na(b, opts.empty);
    items.forEach((x, i) => {
      const c = el('div', 'vs-col' + (x.lo ? ' lo' : '') + (x.best ? ' best' : '') + (x.unsure ? ' unsure' : '')); c.style.setProperty('--i', i);
      const bx = el('div', 'bx'); const bar = el('i', 'f'); bar.style.setProperty('--f', Math.max(1.5, Math.min(100, x.f)));
      bx.append(bar); if (opts.mid) bx.append(el('i', 'm'));
      c.append(el('b', '', x.txt), bx, T('span', '', x.label));
      if (x.sub) c.append(T('em', '', x.sub));
      if (x.title) c.title = x.title;
      b.append(c);
    });
  }
  // Marge d'erreur (± points) : au-delà de 20, le % est encore très incertain (barre estompée)
  const pm = m => m != null ? ' ±' + m : '';
  const wrRow = (x, ico) => ({ name: x.name, ico: ico ? x.name : '', f: x.winrate ?? 0, txt: x.winrate != null ? x.winrate + '%' : '—', lo: x.winrate < 50,
    cnt: x.games + ' m' + pm(x.margin), unsure: x.margin > 20,
    title: x.games + ' matchs · ' + x.wins + ' V · ' + x.losses + ' D' + (x.margin != null ? ' · marge ±' + x.margin + ' pts' : '') + ' · K/D ' + fr(x.kd) + (x.rounds_diff != null ? ' · manches ' + sgn(x.rounds_diff) : '') });
  const wrCol = (label, wr, sub, extra) => wr == null ? null : ({ label, f: wr, txt: wr + '%', lo: wr < 50, sub, ...(extra || {}) });

  // ── Ton main en grand (artwork ASCII de agents_ascii/, sinon ton image, sinon son nom en géant) ──
  let heroSlug = '';
  function fitBox(pre, w, h) {
    const lines = pre.textContent.split('\n'), cols = Math.max(1, ...lines.map(r => r.length));
    pre.style.fontSize = '10px';
    const cw = pre.scrollWidth / cols / 10, lh = pre.scrollHeight / lines.length / 10;
    const size = Math.max(1, Math.min(h / (lines.length * lh), w / (cols * cw)));
    pre.style.fontSize = size.toFixed(2) + 'px';
    return size * lines.length * lh;
  }
  function fitHero() {
    const pre = $('vs-hero-art'), frame = pre.parentElement, foot = statsEl.querySelector('.vs-hero-foot');
    frame.classList.remove('short'); frame.style.paddingBottom = '';
    if (pre.hidden || !pre.textContent || !frame.clientHeight) return;
    const W = frame.clientWidth, H = frame.clientHeight;
    const h = fitBox(pre, W, H);
    if (h < H * 0.74) {                     // artwork en largeur : on le centre au-dessus du bloc de stats
      const fh = Math.max(0, foot.offsetHeight - 30);
      frame.classList.add('short'); frame.style.paddingBottom = fh + 'px';
      fitBox(pre, W, H - fh);
    }
  }
  async function fillHero(d) {
    const m = (d && d.mains || [])[0], hero = $('vs-hero');
    hero.classList.toggle('empty', !m);
    if (!m) {
      txt('vs-hero-name', '—'); txt('vs-hero-ghost', ''); txt('vs-hero-share', 'Pas encore de main');
      $('vs-hero-kpis').replaceChildren(); txt('vs-hero-sub', ''); $('vs-hero-art').textContent = ''; $('vs-hero-img').hidden = true; heroSlug = ''; return;
    }
    txt('vs-hero-name', m.name);
    txt('vs-hero-ghost', (m.name + ' · ').repeat(12));
    txt('vs-hero-share', m.share + '% de tes matchs · ' + m.games + ' matchs');
    const dl = $('vs-hero-kpis'); dl.replaceChildren();
    [['Victoires', m.winrate + '%', m.winrate < 50], ['K/D', fr(m.kd), m.kd < 1], ['ACS', m.acs], ['Headshots', m.hs != null ? m.hs + '%' : '—']]
      .forEach(([k, v, hot], i) => { const c = el('div', hot ? 'hot' : ''); c.style.setProperty('--i', i); c.append(T('dt', '', k), el('dd', '', String(v))); dl.append(c); });
    const others = (d.mains || []).slice(1).map(x => x.name);
    txt('vs-hero-sub', [m.wins + ' V · ' + m.losses + ' D', m.rounds_diff != null ? 'manches ' + sgn(m.rounds_diff) : '', 'KDA ' + fr(m.kda),
      others.length ? 'puis ' + others.join(' et ') : ''].filter(Boolean).join(' · '));
    const slug = agentSlug(m.name);
    const text = await loadArt(slug);
    const hasImg = !text && await loadImg(slug);
    if ($('vs-hero-name').textContent !== m.name) return;          // le filtre a changé entre-temps
    const pre = $('vs-hero-art'), img = $('vs-hero-img');
    pre.textContent = text || ''; pre.hidden = !text;
    img.hidden = !hasImg; if (hasImg && !img.src.endsWith('/agents/' + slug + '.img')) img.src = '/agents/' + slug + '.img';
    hero.classList.toggle('no-art', !text && !hasImg);
    if (heroSlug !== slug) { hero.classList.remove('reveal'); void hero.offsetWidth; hero.classList.add('reveal'); heroSlug = slug; }
    requestAnimationFrame(fitHero);
  }

