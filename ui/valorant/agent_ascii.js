  // ── Artwork ASCII de l'agent choisi (fichier agents_ascii/<agent>.txt servi par /agents/) ──
  const arts = {};             // slug → { text, at } (text null = pas de fichier)
  let pickSlug = '', flashKey = '', flashTimer = 0;
  function trimArt(t) {
    const lines = t.replace(/\r/g, '').split('\n');
    while (lines.length && !lines[0].trim()) lines.shift();
    while (lines.length && !lines[lines.length - 1].trim()) lines.pop();
    let left = Infinity, right = 0;
    lines.forEach(l => { if (l.trim()) { left = Math.min(left, l.search(/\S/)); right = Math.max(right, l.replace(/\s+$/, '').length); } });
    if (!isFinite(left)) return '';
    return lines.map(l => l.slice(left, right)).join('\n');
  }
  function fitPre(pre) {
    const frame = pre.parentElement;
    const rows = pre.textContent.split('\n'), cols = Math.max(1, ...rows.map(r => r.length));
    if (!frame.clientHeight || !rows.length) return;
    pre.style.fontSize = '10px';
    const cw = pre.scrollWidth / cols / 10, lh = pre.scrollHeight / rows.length / 10;
    const size = Math.min(frame.clientHeight / (rows.length * lh), frame.clientWidth / (cols * cw));
    pre.style.fontSize = Math.max(1, size).toFixed(2) + 'px';
  }
  async function loadArt(slug) {
    const c = arts[slug];
    if (c && c.pending) return c.pending;            // déjà en cours : on attend la même réponse (sinon l'icône passait devant l'ASCII)
    if (c && (c.text !== null || Date.now() - c.at < 60000)) return c.text;
    const entry = arts[slug] = { text: null, at: Date.now(), pending: null };
    entry.pending = (async () => {
      try {
        const r = await fetch('/agents/' + encodeURIComponent(slug) + '.txt', { cache: 'no-store' });
        if (r.ok) entry.text = trimArt(await r.text()) || null;
      } catch (e) {}
      entry.pending = null;
      return entry.text;
    })();
    return entry.pending;
  }
  const imgOk = {};            // slug → { ok, at }
  function loadImg(slug) {
    const c = imgOk[slug];
    if (c && c.pending) return c.pending;
    if (c && (c.ok || Date.now() - c.at < 60000)) return Promise.resolve(c.ok);
    const entry = imgOk[slug] = { ok: false, at: Date.now(), pending: null };
    return entry.pending = new Promise(res => {
      const im = new Image();
      im.onload = () => { imgOk[slug] = { ok: true, at: Date.now(), pending: null }; res(true); };
      im.onerror = () => { imgOk[slug] = { ok: false, at: Date.now(), pending: null }; res(false); };
      im.src = '/agents/' + slug + '.img';
    });
  }
  function flash(name, text, slug) {
    if (reduce.matches || !body.classList.contains('valo-show')) return;
    const f = $('valo-flash'), img = $('vf-img'), pre = $('vf-art');
    pre.textContent = text || ''; pre.hidden = !text;
    img.hidden = !!text; if (!text) img.src = '/agents/' + slug + '.img';
    txt('vf-name', name); txt('vf-ghost', (name + ' ').repeat(8));
    f.classList.remove('play'); void f.offsetWidth; f.classList.add('play');
    if (text) fitPre(pre);
    clearTimeout(flashTimer); flashTimer = setTimeout(() => f.classList.remove('play'), 3100);
  }
  async function renderAgent(live, st) {
    const inMatch = st === 'PREGAME' || st === 'INGAME';
    const name = inMatch ? (live.agent || '') : '';
    const slug = live.agent_slug || '';
    const state = name ? (live.agent_state || (st === 'INGAME' ? 'ingame' : 'selected')) : '';
    txt('vd-m-agent', name || '—');
    if (name) txt('vd-live-kicker', [state === 'locked' ? name + ' · verrouillé' : (state === 'selected' ? name + ' · en sélection' : name), live.mode || ''].filter(Boolean).join(' · '));
    if (!inMatch) flashKey = '';                 // nouvelle partie = nouveau flash
    const text = name && slug ? await loadArt(slug) : null;
    const hasImg = !text && name && slug ? await loadImg(slug) : false;
    const pick = $('vd-pick');
    if (!text && !hasImg) { dash.classList.remove('agent-mode'); pickSlug = ''; return; }
    const entering = !dash.classList.contains('agent-mode');
    dash.classList.add('agent-mode');
    pick.dataset.state = state;
    txt('vd-pick-name', name);
    txt('vd-pick-badge', { selected: 'En sélection', locked: 'Verrouillé', ingame: 'En partie' }[state] || '');
    if (pickSlug !== slug || entering) {
      const pre = $('vd-pick-art'), img = $('vd-pick-img');
      pre.textContent = text || ''; pre.hidden = !text;
      img.hidden = !!text; if (!text) img.src = '/agents/' + slug + '.img';
      pickSlug = slug;
      pick.classList.remove('reveal'); void pick.offsetWidth; pick.classList.add('reveal');
      if (text) requestAnimationFrame(() => fitPre($('vd-pick-art')));
    }
    if (state === 'locked' && st === 'PREGAME' && flashKey !== slug) {
      flashKey = slug; flash(name, text, slug);
      pick.classList.remove('reveal'); void pick.offsetWidth; pick.classList.add('reveal');
    }
  }
  window.addEventListener('resize', () => { if (pickSlug && !$('vd-pick-art').hidden) fitPre($('vd-pick-art')); if ($('valo-flash').classList.contains('play')) fitPre($('vf-art')); });

