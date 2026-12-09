/* Wrapped (W) et Paroles seules (P).
   - window.renderWrapped(data, root) et window.renderLyricsOnly(data, root) dessinent :
     le design peut les remplacer sans toucher au reste (chargement, touches, navigation).
   - L'évènement « wrapped:data » est envoyé à chaque chargement (detail = données). */
(function () {
  const $ = id => document.getElementById(id);
  const T = (tag, text, cls) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
  const busyKeys = e => e.ctrlKey || e.altKey || e.metaKey || e.repeat;
  const typing = e => e.target.closest && e.target.closest('input, select, textarea, [contenteditable]');

  // ── Mise en forme ──
  const NB = ' ';
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const nf = n => Math.round(n || 0).toLocaleString('fr-FR');
  const dec = (n, d = 1) => (Math.round(n * 10 ** d) / 10 ** d).toLocaleString('fr-FR', { maximumFractionDigits: d });
  const dur = m => { m = Math.round(m || 0); const h = Math.floor(m / 60), r = m % 60; return h ? h + NB + 'h' + NB + String(r).padStart(2, '0') : r + NB + 'min'; };
  const pct = x => Math.round((x || 0) * 100) + NB + '%';
  const plural = (n, one, many) => nf(n) + ' ' + (Math.round(n) > 1 ? many : one);
  const parseDay = s => { const [y, m, d] = String(s).slice(0, 10).split('-').map(Number); return new Date(y, (m || 1) - 1, d || 1); };
  const dayLabel = s => parseDay(s).toLocaleDateString('fr-FR', { weekday: 'short', day: 'numeric', month: 'short' });
  const monthLabel = (s, opts = { month: 'short' }) => parseDay(s + '-01').toLocaleDateString('fr-FR', opts);
  const clock = s => { const t = String(s || '').split('T')[1] || ''; const [h, mi] = t.split(':'); return h ? Number(h) + NB + 'h' + NB + mi : ''; };
  const hash = s => { let h = 7; for (const c of String(s)) h = (h * 31 + c.charCodeAt(0)) >>> 0; return h; };
  const initials = s => String(s || '?').replace(/\(.*?\)|\[.*?\]/g, '').split(/[\s\-_.,]+/).filter(w => /[\p{L}\p{N}]/u.test(w)).slice(0, 2).map(w => [...w.match(/[\p{L}\p{N}]/u)[0]][0]).join('').toUpperCase() || '♪';
  const KIND = { week: 'Semaine', month: 'Mois', year: 'Année', all: 'Depuis le début' };
  const isMonthly = k => k === 'year' || k === 'all';

  // Pochette : miniature si elle existe, sinon motif tiré du titre (même morceau = même pochette).
  function cover(t, cls = '') {
    if (t && t.thumbnail) return `<span class="cov ${cls}"><img src="${esc(t.thumbnail)}" alt="" loading="lazy" referrerpolicy="no-referrer"></span>`;
    const h = hash((t && (t.artist + t.title)) || '');
    const a = [-45, 45, 0, 90, -30, 60][h % 6], w = 4 + (h >> 3) % 6, s = 14 + (h >> 6) % 20;
    return `<span class="cov gen ${cls}" style="--a:${a}deg;--w:${w}px;--s:${s}%" aria-hidden="true"><i>${esc(initials(t && t.title))}</i></span>`;
  }
  const svgX = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M5.6 5.6l12.8 12.8"/></svg>';

  // ── Wrapped ──
  const wr = $('wrapped');
  const PERIODS = [['week', 'Semaine'], ['month', 'Mois'], ['year', 'Année'], ['all', 'Tout']];
  let wOpen = false, period = 'week', offset = 0, wData = null, wReq = 0;
  let storyOpen = false, storyIndex = 0, storyCards = [];
  PERIODS.forEach(([k, label], i) => {
    const b = T('button', null, 'save-btn'); b.type = 'button'; b.dataset.period = k;
    b.append(label + ' ', T('span', String(i + 1), 'kc'));
    b.title = label + ' (touche ' + (i + 1) + ')';
    b.addEventListener('click', () => { period = k; offset = 0; wLoad(); });
    $('wr-periods').append(b);
  });

  async function wLoad() {
    const id = ++wReq;
    const st = $('wr-status'); st.classList.remove('err');
    st.textContent = 'Chargement…';
    $('wr-story-toggle').disabled = !storyOpen;
    try {
      const r = await fetch('/api/wrapped?period=' + period + '&offset=' + offset, { cache: 'no-store' });
      if (!r.ok) throw new Error('HTTP ' + r.status);
      const data = await r.json();
      if (id !== wReq) return;
      wData = data; window.wrappedData = data;
      st.textContent = '';
      window.renderWrapped(data, wr);
      storyCards = makeStory(data);
      storyIndex = 0;
      if (!storyCards.length && storyOpen) setStory(false, $('wr-close'));
      if (storyOpen) renderStory();
      $('wr-story-toggle').disabled = !storyCards.length;
      window.dispatchEvent(new CustomEvent('wrapped:data', { detail: data }));
    } catch (e) {
      if (id === wReq) { st.classList.add('err'); st.textContent = 'Wrapped indisponible (' + e.message + ')'; }
    }
  }

  async function excludeArtist(name) {
    if (!confirm('Ne plus compter « ' + name + ' » dans le Wrapped ? (ce n’est pas de la musique)')) return;
    await fetch('/api/wrapped/exclude', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ artist: name, excluded: true }) }).catch(() => {});
    wLoad();
  }
  window.wrappedExclude = excludeArtist;

  function makeStory(d) {
    if (d.empty) return [];
    const t = d.totals;
    const [track] = d.top_tracks;
    const [artist] = d.top_artists;
    const cards = [{ label: 'Temps d’écoute', title: dur(t.minutes),
      detail: [plural(t.plays, 'écoute', 'écoutes'), plural(t.tracks, 'morceau', 'morceaux'),
        plural(t.days_active, 'jour actif', 'jours actifs')].join(' · ') }];
    if (track) cards.push({ label: 'Morceau le plus joué', title: track.title, track,
      detail: track.artist + ' · ' + plural(track.plays, 'écoute', 'écoutes') });
    if (artist) cards.push({ label: 'Artiste le plus écouté', title: artist.artist,
      detail: dur(artist.minutes) + ' · ' + pct(artist.share) + ' du temps d’écoute' });
    const discovery = d.discoveries[0];
    if (discovery) cards.push({ label: 'Découverte la plus écoutée', title: discovery.artist,
      detail: dur(discovery.minutes) + ' · Première écoute le ' + dayLabel(discovery.first_heard) });
    const back = d.comeback;
    if (back) cards.push({ label: 'Le retour', title: back.title, track: back,
      detail: back.artist + ' · Ressorti le ' + dayLabel(back.date) + ' après ' + nf(back.gap_days) + ' jours' });
    const session = d.longest_session;
    if (session) cards.push({ label: 'Plus longue session', title: dur(session.minutes),
      detail: dayLabel(session.start) + ' à ' + clock(session.start) + ' · ' + plural(session.tracks, 'écoute', 'écoutes') });
    return cards;
  }

  function renderStory() {
    const card = storyCards[storyIndex];
    const last = storyIndex === storyCards.length - 1;
    $('wr-story-card').innerHTML = `<div class="wr-story-copy"><span class="wr-k on">${esc(card.label)}</span>` +
      `<h3>${esc(card.title)}</h3><p>${esc(card.detail)}</p></div>` +
      (card.track ? cover(card.track, 'wr-story-cover') : '');
    $('wr-story-progress').innerHTML = storyCards.map((_, i) => i <= storyIndex ? '<span class="seen"></span>' : '<span></span>').join('');
    $('wr-story-count').textContent = (storyIndex + 1) + ' / ' + storyCards.length;
    $('wr-story-prev').disabled = storyIndex === 0;
    const next = $('wr-story-next');
    next.textContent = last ? 'Voir les stats' : 'Suivante →';
    next.setAttribute('aria-label', last ? 'Voir les stats' : 'Carte suivante');
  }

  function setStory(open, focusTarget = $('wr-story-toggle')) {
    storyOpen = open;
    wr.classList.toggle('wr-story-open', open);
    $('wr-story').hidden = !open;
    const toggle = $('wr-story-toggle');
    toggle.setAttribute('aria-pressed', String(open));
    toggle.textContent = open ? 'Voir les stats' : 'Voir le récap';
    if (open) { storyIndex = 0; renderStory(); wr.scrollTop = 0; }
    focusTarget?.focus();
  }

  function moveStory(step) {
    const index = storyIndex + step;
    if (index < 0 || index >= storyCards.length) return;
    storyIndex = index;
    renderStory();
    if ($('wr-story-prev').disabled && document.activeElement === $('wr-story-prev')) $('wr-story-next').focus();
  }
  $('wr-story-toggle').addEventListener('click', () => setStory(!storyOpen));
  $('wr-story-prev').addEventListener('click', () => moveStory(-1));
  $('wr-story-next').addEventListener('click', () => {
    if (storyIndex === storyCards.length - 1) setStory(false);
    else moveStory(1);
  });

  // Colonnes verticales (jours, mois ou heures). items : [{v, label, cls}]
  function columns(el, items, opts = {}) {
    const max = Math.max(1, ...items.map(x => x.v));
    let best = -1; items.forEach((x, i) => { if (x.v > 0 && (best < 0 || x.v > items[best].v)) best = i; });
    el.classList.toggle('dense', items.length > 12 || !!opts.dense);
    el.classList.toggle('solo', items.length <= 3);
    el.innerHTML = (opts.extra || '') + items.map((x, i) => {
      const cls = ['wr-col', x.cls || '', i === best ? 'best' : '', x.v <= 0 ? 'zero' : ''].join(' ');
      return `<div class="${cls}" style="--i:${i}" title="${esc(x.title || x.label)} : ${esc(dur(x.v))}"><b>${x.v > 0 ? esc(opts.fmt ? opts.fmt(x.v) : dur(x.v)) : ''}</b>` +
        `<div class="bx"><i style="--f:${(x.v / max * 100).toFixed(1)};--z:${x.v > 0 ? '3px' : '0px'}"></i></div><span>${esc(x.label)}</span></div>`;
    }).join('');
  }

  window.renderWrapped = function (d) {
    const p = d.period, t = d.totals || {}, empty = !!d.empty;
    const tracks = d.top_tracks || [], artists = d.top_artists || [];
    wr.classList.toggle('wr-empty', empty);

    // En-tête et commandes
    const MOIS = { janvier: 'janv.', février: 'févr.', avril: 'avr.', juillet: 'juil.', septembre: 'sept.', octobre: 'oct.', novembre: 'nov.', décembre: 'déc.' };
    $('wr-title').textContent = p.kind === 'week' ? p.label.replace(/^Semaine du /i, '').replace(' au ', ' → ').replace(/janvier|février|avril|juillet|septembre|octobre|novembre|décembre/gi, m => MOIS[m.toLowerCase()] || m).replace(new RegExp(' ' + new Date().getFullYear() + '$'), '') : p.label;
    $('wr-title').classList.toggle('long', $('wr-title').textContent.length > 22);
    $('wr-title').title = p.label;
    $('wr-kicker').textContent = 'Wrapped · ' + KIND[p.kind] + (p.is_current && p.kind !== 'all' ? ' en cours' : '');
    document.querySelectorAll('#wr-periods button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.period === p.kind)));
    $('wr-prev').disabled = !p.has_previous; $('wr-next').disabled = !p.has_next;

    // Héros
    const hours = (t.minutes || 0) >= 60;
    const big = hours ? ((t.minutes / 60) >= 100 ? nf(t.minutes / 60) : dec(t.minutes / 60)) : nf(t.minutes || 0);
    const ghost = artists[0] ? artists[0].artist : 'Wrapped';
    const one = tracks[0];
    const prof = d.profile;
    $('wr-hero').innerHTML =
      `<div class="wr-ghost" aria-hidden="true"><span>${esc((ghost + ' · ').repeat(6))}</span></div>` +
      `<div class="wr-tag"><b>Wrapped</b><span class="hz" aria-hidden="true"></span></div>` +
      `<div class="wr-big"><span class="wr-k on">Temps d’écoute</span>` +
        `<div class="num" aria-label="${esc(dur(t.minutes))} d’écoute">${big}<small>${hours ? 'h' : 'min'}</small></div>` +
        (empty ? `<p>Rien d’écouté sur cette période.</p>` : `<p><b>${nf(t.minutes)}${NB}min</b> · ${plural(t.plays, 'écoute', 'écoutes')} · du ${esc(dayLabel(t.first_play))} au ${esc(dayLabel(t.last_play))}</p>`) +
      `</div>` +
      `<dl class="wr-kpis">` +
        [['Écoutes', t.plays], ['Morceaux', t.tracks], ['Artistes', t.artists], ['Jours', t.days_active]]
          .map(([k, v], i) => `<div style="--i:${i}"><dt>${k}</dt><dd>${nf(v)}</dd></div>`).join('') +
      `</dl>` +
      (prof ? `<div class="wr-profile"><span class="wr-k">Ton profil</span><b>${esc(prof.label)}</b><span>${esc(String(prof.detail || '').replace(/(\d)\.(\d)/g, '$1,$2'))}</span></div>` : '') +
      (one ? `<div class="wr-one" style="--i:6"><span class="wr-k on">N°1 de la période</span>${cover(one)}<div><h4 title="${esc(one.title)}">${esc(one.title)}</h4>` +
        `<p>${esc(one.artist)}${one.featuring && one.featuring.length ? ' feat. ' + esc(one.featuring.join(', ')) : ''}</p>` +
        `<small>${plural(one.plays, 'écoute', 'écoutes')} · ${esc(dur(one.minutes))}</small></div></div>` : '');

    // Bandeau
    const chips = [];
    const vp = d.vs_previous;
    if (vp && vp.minutes_delta_pct != null && vp.minutes > 0) {
      const x = vp.minutes_delta_pct;
      const txt = x >= 200 ? '×' + dec(1 + x / 100) : (x >= 0 ? '+' : '−') + Math.abs(x) + NB + '%';
      chips.push(`<span class="${x < 0 ? 'down' : ''}" title="${esc(vp.label)}${vp.partial ? ' jusqu’au ' + esc(dayLabel(vp.until)) + ' ' + esc(clock(vp.until)) + ' (même moment de la période)' : ''} : ${esc(dur(vp.minutes))}"><em>vs ${esc(vp.label.replace(/^Semaine du /, 'sem. du ').toLowerCase())}${vp.partial ? ' à la même heure' : ''}</em><b>${txt}</b></span>`);
    }
    if (vp && vp.top_artist && artists[0] && vp.top_artist !== artists[0].artist) chips.push(`<span class="down"><em>N°1 avant</em><b>${esc(vp.top_artist)}</b></span>`);
    if (!empty && t.approx_share > 0.2) chips.push(`<span class="note" title="Avant le 25 novembre, l’heure des écoutes est estimée (ancien journal). Totaux et tops restent justes."><em>Heures estimées</em><b>${pct(t.approx_share)} des écoutes</b></span>`);
    $('wr-chips').innerHTML = chips.map((c, i) => c.replace('<span', `<span style="--i:${i}"`)).join('');

    // Tops
    const maxPlays = Math.max(1, ...tracks.map(x => x.plays));
    $('wr-tracks').innerHTML = !tracks.length ? `<li class="wr-na">Aucun morceau sur cette période.</li>` : tracks.map((x, i) =>
      `<li class="wr-row" style="--i:${i}"><span class="rk">${String(x.rank).padStart(2, '0')}</span>${cover(x)}` +
      `<span class="nm"><b><span title="${esc(x.title)}">${esc(x.title)}</span>${x.new ? '<i class="wr-new">Nouveau</i>' : ''}</b>` +
      `<em>${esc(x.artist)}${x.featuring && x.featuring.length ? ' feat. ' + esc(x.featuring.join(', ')) : ''}</em></span>` +
      `<span class="trk"><i style="--f:${(x.plays / maxPlays * 100).toFixed(1)}"></i></span>` +
      `<span class="val"><b>${nf(x.plays)}</b><small>écoutes · ${esc(dur(x.minutes))}</small></span></li>`).join('');

    const maxShare = Math.max(0.0001, ...artists.map(x => x.share || 0));
    $('wr-artists').innerHTML = !artists.length ? `<li class="wr-na">Aucun artiste sur cette période.</li>` : artists.map((x, i) =>
      `<li class="wr-row" style="--i:${i}"><span class="rk">${String(x.rank).padStart(2, '0')}</span>` +
      `<span class="nm"><b><span title="${esc(x.artist)}">${esc(x.artist)}</span>${x.new ? '<i class="wr-new">Nouveau</i>' : ''}</b>` +
      `<em>surtout « ${esc(x.top_track)} » · ${plural(x.tracks, 'morceau', 'morceaux')}</em></span>` +
      `<span class="trk"><i style="--f:${((x.share || 0) / maxShare * 100).toFixed(1)}"></i></span>` +
      `<span class="val"><b>${pct(x.share)}</b><small>${esc(dur(x.minutes))}</small></span>` +
      `<button type="button" class="wr-x" data-artist="${esc(x.artist)}" aria-label="Pas de la musique : ne plus compter ${esc(x.artist)}" title="Pas de la musique : ne plus compter cet artiste">${svgX}</button></li>`).join('');
    $('wr-artists').querySelectorAll('.wr-x').forEach(b => b.addEventListener('click', () => excludeArtist(b.dataset.artist)));

    // Colonnes
    const monthly = isMonthly(p.kind);
    const years = new Set((d.timeline || []).map(b => String(b.date).slice(0, 4)));
    $('wr-timeline-h').innerHTML = (monthly ? 'Par mois' : 'Par jour') + (empty ? '' : ` <small>${plural(t.days_active, 'jour actif', 'jours actifs')}</small>`);
    const tl = (d.timeline || []).map(b => {
      if (monthly) return { v: b.minutes, label: monthLabel(b.date, years.size > 1 ? { month: 'short', year: '2-digit' } : { month: 'short' }).replace('.', ''), title: monthLabel(b.date, { month: 'long', year: 'numeric' }) };
      const dd = parseDay(b.date), we = dd.getDay() === 0 || dd.getDay() === 6;
      return { v: b.minutes, label: p.kind === 'month' ? String(dd.getDate()) : b.label, title: dayLabel(b.date), cls: we ? 'we' : '' };
    });
    columns($('wr-timeline'), tl, { fmt: m => (m >= 60 ? dec(m / 60) + NB + 'h' : Math.round(m) + NB + 'min') });

    const hrs = (d.by_hour || []).map((v, h) => ({ v, label: h % 6 === 0 ? h + 'h' : '', title: h + NB + 'h', cls: h < 5 ? 'night' : '' }));
    const hPeak = hrs.reduce((b, x, i) => (x.v > (hrs[b] ? hrs[b].v : 0) ? i : b), -1);
    if (hPeak >= 0 && hrs[hPeak].v > 0) { [-2, -1, 1, 2].forEach(o => { if (hrs[hPeak + o]) hrs[hPeak + o].label = ''; }); hrs[hPeak].label = hPeak + 'h'; }
    $('wr-h-hours').innerHTML = 'Par heure' + (d.night_share > 0 ? ` <small>${pct(d.night_share)} la nuit</small>` : '');
    columns($('wr-hours'), hrs, { dense: true, fmt: m => Math.round(m) + NB + 'min' });

    // Faits marquants
    const facts = [];
    const fact = (k, v, sub, txt) => facts.push(`<div style="--i:${facts.length}" title="${esc(k + ' : ' + (sub ? v + ' · ' + sub : v))}"><span>${esc(k)}</span><b class="${txt ? 'txt' : ''}">${esc(v)}</b>${sub ? `<em>${esc(sub)}</em>` : ''}</div>`);
    if (!empty) {
      const r = d.on_repeat;
      if (r) fact('En boucle', r.title, `${r.plays} fois le ${r.weekday} ${parseDay(r.date).getDate()} · ${r.artist}`, true);
      const pk = d.peak;
      if (pk) {
        const isMonth = String(pk.date).length === 7;
        fact(isMonth ? 'Mois record' : 'Jour record', dur(pk.minutes), (isMonth ? monthLabel(pk.date, { month: 'long', year: 'numeric' }) : dayLabel(pk.date)) + ' · surtout vers ' + pk.hour + NB + 'h');
      }
      const ls = d.longest_session;
      if (ls) fact('Plus longue session', dur(ls.minutes), `${plural(ls.tracks, 'morceau', 'morceaux')} · ${dayLabel(ls.start)} dès ${clock(ls.start)}`);
      const tp = d.tempo;
      if (tp) fact('Tempo moyen', tp.avg_bpm + NB + 'BPM', tp.fastest ? `le plus rapide : ${tp.fastest.title} (${tp.fastest.bpm})` : '');
      if (d.streak_days > 0) fact('Série', plural(d.streak_days, 'jour', 'jours'), 'd’affilée avec de la musique');
      fact('La nuit', pct(d.night_share), 'entre minuit et 5' + NB + 'h');
      const disc = d.discoveries || [];
      const count = d.discovery_count ?? disc.length;
      fact('Découvertes', count ? (count > 1 ? plural(count, 'artiste', 'artistes') : disc[0].artist) : 'Aucune', count > 1 ? disc.map(x => x.artist).join(', ') : count ? dur(disc[0].minutes) + ' écoutées, depuis le ' + parseDay(disc[0].first_heard).getDate() : 'que des artistes déjà connus');
    }
    $('wr-moments').innerHTML = facts.slice(0, 7).join('');
    $('wr-moments').style.setProperty('--n', Math.max(1, Math.min(7, facts.length)));

    // Animation d'entrée rejouée. Pendant l'ouverture, on attend la fin de l'allumage.
    const d0 = wr.classList.contains('wr-open') ? Math.max(0, 0.75 - (performance.now() - openedAt) / 1000) : 0;
    wr.style.setProperty('--wr-d0', d0.toFixed(2) + 's');
    const numEl = wr.querySelector('.wr-big .num');
    if (numEl && !empty) {
      const target = hours ? t.minutes / 60 : (t.minutes || 0);
      const fmt = v => hours ? (target >= 100 ? nf(v) : dec(v)) : nf(v);
      const ms = 1100;
      numEl.classList.add('wr-counted');
      wr.style.setProperty('--wr-glitch', (d0 + 0.15 + ms / 1000).toFixed(2) + 's');
      countUp(numEl, target, fmt, big, ms, d0 * 1000 + 150);
    }
    wr.classList.remove('wr-enter'); void wr.offsetWidth; wr.classList.add('wr-enter');
  };

  // Le gros chiffre compte de 0 jusqu'au total (ralentit à la fin), puis affiche la valeur exacte.
  let countId = 0;
  function countUp(el, target, fmt, final, ms, delay) {
    const node = el.firstChild, id = ++countId;
    if (!node || node.nodeType !== 3 || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    node.nodeValue = fmt(0);
    let t0 = null;
    const step = now => {
      if (id !== countId || !node.isConnected) return;
      if (t0 === null) t0 = now + delay;
      const k = Math.max(0, Math.min(1, (now - t0) / ms));
      node.nodeValue = k >= 1 ? final : fmt(target * (1 - Math.pow(1 - k, 4)));
      if (k < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  let openedAt = 0, openTimer = 0, leaveTimer = 0;
  function wShow() {
    clearTimeout(leaveTimer); clearTimeout(openTimer);
    const wasHidden = wr.hidden;
    wOpen = true; wr.hidden = false; wr.classList.remove('wr-leave');
    document.body.classList.add('wrapped-open');
    if (wasHidden) {                                   // allumage seulement quand il était fermé
      openedAt = performance.now();
      wr.classList.remove('wr-open'); void wr.offsetWidth; wr.classList.add('wr-open');
      openTimer = setTimeout(() => wr.classList.remove('wr-open'), 2000);
    }
    wLoad();
  }
  function wHide() {
    wOpen = false; ++wReq; ++countId;
    if (storyOpen) setStory(false, null);
    clearTimeout(openTimer); wr.classList.remove('wr-open');
    wr.classList.add('wr-leave');
    clearTimeout(leaveTimer);
    leaveTimer = setTimeout(() => {
      wr.hidden = true; wr.classList.remove('wr-leave');
      document.body.classList.remove('wrapped-open');
    }, 180);
  }
  function wMove(step) {
    if (!wData) return;
    if (step < 0 && !wData.period.has_previous) return;
    if (step > 0 && !wData.period.has_next) return;
    offset += step; wLoad();
  }
  $('wr-prev').addEventListener('click', () => wMove(-1));
  $('wr-next').addEventListener('click', () => wMove(1));
  $('wr-close').addEventListener('click', wHide);
  window.wrappedOpen = wShow; window.wrappedClose = wHide;

  // ── Paroles seules (P) : l'écran du boîtier ET, sur le dashboard, l'écran de Phospho qui s'agrandit (plein écran si Phospho est caché) ──
  const lo = $('lyrics-only');
  let lOpen = false, lData = null, lLast = null;
  const mmss = s => { s = Math.max(0, Math.round(s || 0)); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };
  window.renderLyricsOnly = function (d) {
    const active = !!d && d.active !== false && !!(d.artist || d.title);
    const synced = active && !d.loading && (d.total_lines || 0) > 0;
    const tr = $('lo-track');
    const trKey = active ? (d.artist || '') + '\u0000' + (d.title || '') : '';
    if (tr.dataset.k !== trKey) {
      tr.dataset.k = trKey;
      tr.innerHTML = active ? `<b>${esc(d.artist || '')}</b><span>${esc(d.title || '')}</span>` : '<span>En attente d’un morceau</span>';
    }
    const status = !active ? 'En attente d’un morceau…' : d.loading ? 'Recherche des paroles…' : !synced ? 'Pas de paroles pour ce morceau' : '';
    const text = status || d.current_line || '♪';
    const cur = $('lo-cur');
    const n = [...text].length;
    const size = status ? 'status' : text === '♪' ? 'note' : n <= 18 ? 'xs' : n <= 32 ? 's' : n <= 56 ? 'm' : 'l';
    if (text !== lLast) {
      cur.textContent = text;
      cur.className = size;
      if (lLast !== null && !status) { void cur.offsetWidth; cur.classList.add('in'); const ln = $('lo-lines'); ln.classList.remove('in'); void ln.offsetWidth; ln.classList.add('in'); }
      lLast = text;
    }
    const before = synced ? (d.before || [d.previous_line]).slice().reverse() : [];
    const after = synced ? (d.after || [d.next_line]) : [];
    ['1', '2', '3'].forEach((k, i) => { $('lo-p' + k).textContent = before[i] || ''; $('lo-n' + k).textContent = after[i] || ''; });
    const pos = active ? (d.raw_position ?? d.position) : null;
    const has = typeof pos === 'number' && d.duration > 0;
    $('lo-progress').style.setProperty('--p', has ? Math.max(0, Math.min(100, pos / d.duration * 100)).toFixed(2) : 0);
    $('lo-progress').classList.toggle('off', !has);
    $('lo-pos').textContent = has ? mmss(pos) : '';
    $('lo-dur').textContent = has ? mmss(d.duration) : '';
  };
  let lPhospho = false;   // true : les paroles s'affichent dans l'écran de Phospho au lieu du plein écran
  window.lyricsOnlyUpdate = d => {
    lData = d;
    if (window.phospho && window.phospho.lyricsData) window.phospho.lyricsData(d);
    if (lOpen && !lPhospho) window.renderLyricsOnly(d, lo);
  };
  function lApply(on) {
    lOpen = on;
    const ph = window.phospho && window.phospho.lyrics && !window.phospho.el.hidden;
    if (on && ph) { lPhospho = true; lo.hidden = true; document.body.classList.remove('lyrics-only-open'); window.phospho.lyrics(true, lData); return; }
    if (lPhospho) { lPhospho = false; window.phospho.lyrics(false); }
    lo.hidden = !on; document.body.classList.toggle('lyrics-only-open', on);
    if (on) { lLast = null; window.renderLyricsOnly(lData, lo); }
  }
  window.lyricsOnlyRefresh = () => lApply(lOpen);
  async function lSet(on) {
    lApply(on);
    try {
      const r = await fetch('/api/cascade/lyrics-only/' + (on ? 'on' : 'off'), { method: 'POST' });
      const j = await r.json();
      if (!j.ok) throw new Error(j.error || 'refusé');
    } catch (e) { console.warn('paroles seules :', e); }
  }
  async function lSync() {
    try {
      const j = await (await fetch('/api/cascade/lyrics-only', { cache: 'no-store' })).json();
      if (!!j.lyrics_only !== lOpen) lApply(!!j.lyrics_only);
    } catch (e) {}
  }
  lSync();
  document.addEventListener('visibilitychange', () => { if (!document.hidden) lSync(); });
  window.lyricsOnlySet = lSet;

  // ── Touches (phase de capture : passe avant les autres raccourcis) ──
  window.addEventListener('keydown', e => {
    if (busyKeys(e) || typing(e)) return;
    if (window.generique && window.generique.open) return;   // le générique défile par-dessus : il garde les touches
    const k = e.key.toLowerCase();
    if (k === 'w') { e.preventDefault(); e.stopImmediatePropagation(); wOpen ? wHide() : wShow(); return; }
    if (wOpen) {
      if (k === 'escape') storyOpen ? setStory(false) : wHide();
      else if (k === 'arrowleft') storyOpen ? moveStory(-1) : wMove(-1);
      else if (k === 'arrowright') storyOpen ? moveStory(1) : wMove(1);
      else if (/^[1-4]$/.test(k)) { period = PERIODS[Number(k) - 1][0]; offset = 0; wLoad(); }
      else if (k.length > 1 && !k.startsWith('arrow')) return;   // Tab, etc.
      e.preventDefault(); e.stopImmediatePropagation();          // les autres raccourcis attendent la fermeture
      return;
    }
    if (k === 'p') { e.preventDefault(); e.stopImmediatePropagation(); lSet(!lOpen); return; }
    if (k === 't' && typeof window.translationToggle === 'function') { e.preventDefault(); e.stopImmediatePropagation(); window.translationToggle(); return; }
    if (lOpen && k === 'escape') { e.preventDefault(); e.stopImmediatePropagation(); lSet(false); return; }
    if (lOpen && (k.length === 1 || k.startsWith('arrow'))) { e.preventDefault(); e.stopImmediatePropagation(); }
  }, true);
})();
