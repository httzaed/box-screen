  // ── 02 Direct, dans les menus : stats générales et ton main (mêmes filtres que l'écran Stats, touches A et C), courbe de RR ──
  let homeSlug = '', homeHas = false, homeRR = null, homeRRKey = '';
  function fitHomeArt() { const pre = $('vd-home-art'); if (!pre.hidden && pre.textContent) fitPre(pre); }
  function drawHomeRR() {
    if (!homeRR) return;
    const b = $('vd-home-rr');
    const key = (homeRR[1] ? 'e' : 't') + homeRR[0].join(',') + '|' + b.clientWidth + 'x' + b.clientHeight;
    if (key === homeRRKey) return;
    const cap = plotRank(b, homeRR[0], homeRR[1], 'vd-rg');
    if (cap == null) return;                           // panneau pas encore à sa taille : on redessinera
    const h = homeRR[0], n = h.length;
    homeRRKey = key; txt('vd-home-rr-cap', homeRR[1] && n >= 2 ? 'Elo ' + h[n - 1] + ' · ' + sgn(h[n - 1] - h[0]) + ' sur ' + n + ' parties' : cap);
  }
  async function renderHome(st) {
    const on = st === 'MENUS' || st === 'OFF';
    $('vd-live').classList.toggle('home', on);
    if (!on) return;
    const d = statsData(), ok = !!(d && d.games);
    const sh = last && last.stats ? last.stats.season : '';
    txt('vd-home-scope', (seasonOnly ? seasonLabel(sh) : 'Tout l’historique') + ' · ' + (compOnly ? 'Compétition' : 'Tous les modes'));
    // Stats générales
    const fo = ok ? d.form : null;
    const items = ok ? [
      ['Victoires', d.winrate != null ? d.winrate + '%' : '—', d.wins + ' V · ' + d.losses + ' D', d.winrate < 50],
      ['Matchs', d.games, fo && fo.games && fo.winrate != null ? 'forme ' + fo.winrate + '%' : ''],
      ['K/D', fmt(d.kd, 2), '', d.kd < 1], ['KDA', fmt(d.kda, 2)],
      ['ACS', d.acs ?? '—'], ['ADR', d.adr || '—'],
      ['Headshots', d.hs != null ? d.hs + '%' : '—'], ['KAST', d.kast != null ? d.kast + '%' : '—']] : [];
    const why = ok ? '' : !(last && last.configured) ? 'Clé HenrikDev manquante'
      : !(last && last.stats) ? 'Historique en cours de chargement (quelques minutes après le démarrage)'
      : 'Aucune partie pour ce filtre (A ou C pour élargir)';
    const tiles = $('vd-home-tiles'), tkey = JSON.stringify(items) + why;
    if (tiles.dataset.key !== tkey) {
      tiles.dataset.key = tkey; tiles.replaceChildren();
      if (!ok) tiles.append(el('p', 'vd-home-na', why));
      items.forEach(([k, v, sub, hot]) => {
        const t = el('div', 'vd-tile' + (hot ? ' hot' : ''));
        t.append(el('span', '', k), el('b', '', String(v)));
        if (sub) t.append(el('em', '', sub));
        tiles.append(t);
      });
    }
    // Courbe de RR (Elo de chaque partie classée, sinon le palier)
    const eloH = ok ? d.elo_history || [] : [];
    homeRR = eloH.length >= 2 ? [eloH, true] : [ok ? d.rank_history || [] : [], false];
    drawHomeRR();
    // Ton main : artwork ASCII de agents_ascii/, sinon son image, sinon son nom seul
    const m = ok ? (d.mains || [])[0] : null, main = $('vd-home-main'), pre = $('vd-home-art'), img = $('vd-home-img');
    if (!m) {
      txt('vd-home-name', '—'); txt('vd-home-sub', ok ? 'Pas encore de main' : '');
      pre.textContent = ''; pre.hidden = true; img.hidden = true; main.classList.add('no-art'); homeSlug = ''; homeHas = false;
      return;
    }
    txt('vd-home-name', m.name);
    txt('vd-home-sub', [m.share != null ? m.share + '% de tes matchs' : '', m.winrate != null ? m.winrate + '% de victoires' : '', m.kd != null ? 'K/D ' + fmt(m.kd, 2) : '']
      .filter(Boolean).join(' · '));
    const slug = agentSlug(m.name);
    if (slug === homeSlug && homeHas) return;
    homeSlug = slug;
    const text = await loadArt(slug);
    const hasImg = !text && await loadImg(slug);
    if (homeSlug !== slug) return;                     // le filtre a changé entre-temps
    const had = homeHas; homeHas = !!text || hasImg;
    pre.textContent = text || ''; pre.hidden = !text;
    img.hidden = !hasImg; if (hasImg && !img.src.endsWith('/agents/' + slug + '.img')) img.src = '/agents/' + slug + '.img';
    main.classList.toggle('no-art', !homeHas);
    if (homeHas && !had) { main.classList.remove('reveal'); void main.offsetWidth; main.classList.add('reveal'); }
    requestAnimationFrame(fitHomeArt);
  }
  if (window.ResizeObserver) {
    const ro = new ResizeObserver(() => { if ($('vd-live').classList.contains('home')) { drawHomeRR(); fitHomeArt(); } });
    ro.observe($('vd-home-rr')); ro.observe($('vd-home-art').parentElement);
  }

  function renderSession(v) {
    // Rien depuis 8 h : on montre la dernière journée jouée (v.today.last), en le disant dans l'en-tête
    const pick = t => t ? (compOnly ? t.competitive : t.all) || {} : {};
    const useLast = !!(v.today && !pick(v.today).games && v.today.last && pick(v.today.last).games);
    const td = useLast ? v.today.last : v.today || null, day = pick(td);
    txt('vd-ses-h', useLast ? 'Dernière session' : 'Aujourd’hui');
    $('vd-ses-h').closest('section').classList.toggle('is-last', useLast);
    const ms = day.matches || [], n = day.games || 0;
    const w = day.wins || 0, l = day.losses || 0, d = day.draws || 0;
    const rec = $('vd-rec'); rec.replaceChildren();
    if (n) { rec.append(w + 'V ', el('em', '', '–'), ' ' + l + 'D' + (d ? ' ' + d + 'N' : '')); } else rec.textContent = '—';
    const wr = n ? day.winrate : null;
    countTo($('vd-wr'), wr, 0, '%');
    $('vd-ring').style.strokeDasharray = (wr == null ? 0 : 301.6 * wr / 100) + ' 302';
    // Note du jour : moyenne des notes de perf (/1000) des games, suit le filtre C
    const dn = $('vd-daynote'), pf = n ? day.perf : null;
    dn.hidden = pf == null;
    if (pf != null) {
      dn.className = 'vd-daynote' + (pf >= 750 ? ' top' : pf < 380 ? ' low' : '');
      countTo($('vd-daynote-n'), pf, 0);
      txt('vd-daynote-g', day.grade || '');
      dn.title = 'Note de perf moyenne de la journée (/1000, 500 = joueur moyen en classé), sur ' + day.perf_games
        + (day.perf_games > 1 ? ' games' : ' game') + (day.perf_games < n ? ' (les games sans détail n’ont pas de note)' : '');
    } else { $('vd-daynote-n').dataset.v = ''; }
    // Forme du jour : du plus ancien au plus récent (10 derniers au plus)
    const form = $('vd-form'), shown = ms.slice(-10);
    const fkey = shown.map(m => m.id + m.res).join('|');
    if (form.dataset.key !== fkey) { form.dataset.key = fkey; form.replaceChildren(); }
    form.classList.toggle('many', shown.length > 7);
    if (!form.children.length) shown.forEach((m, i) => {
      const f = el('i', m.res || '', { win: 'V', loss: 'D', draw: 'N' }[m.res] || '·');
      f.style.setProperty('--i', i);
      f.title = [m.agent, m.map, m.score, m.perf != null ? 'note ' + m.perf : '', m.rr != null ? (m.rr > 0 ? '+' : '') + m.rr + ' RR' : ''].filter(Boolean).join(' · ');
      form.append(f);
    });
    const sk = $('vd-streak'); sk.replaceChildren();
    if (n) {
      const lastRes = ms[ms.length - 1].res;
      let k = 0; while (k < ms.length && ms[ms.length - 1 - k].res === lastRes) k++;
      const word = { win: k > 1 ? 'victoires' : 'victoire', loss: k > 1 ? 'défaites' : 'défaite', draw: k > 1 ? 'égalités' : 'égalité' }[lastRes];
      sk.append(useLast ? 'Fin de session : ' : 'Série en cours : ', el('b', '', k + ' ' + word));
    } else sk.textContent = td ? 'Pas encore de match depuis 8 h' : '';
    countTo($('vd-kd'), n ? day.kd : null, 2);
    countTo($('vd-kda'), n ? day.kda : null, 2);
    countTo($('vd-acs'), n ? day.acs : null, 0);
    countTo($('vd-kpm'), n ? day.kpm : null, 1);
    countTo($('vd-rwr'), n ? day.rwr : null, 0, '%');
    countTo($('vd-hs'), n ? day.hs : null, 0, '%');
    const others = day.others || 0;
    const dayFr = s => { const [y, mo, dd] = String(s || '').split('-').map(Number); return y ? new Date(y, mo - 1, dd).toLocaleDateString('fr-FR', { weekday: 'short', day: 'numeric', month: 'short' }) : ''; };
    txt('vd-ses-src', (useLast ? dayFr(td.date) + ' · ' : '') + (n ? n + (n > 1 ? ' matchs' : ' match') + (compOnly ? ' compétitifs' : '') + ' · ' : '') + (useLast ? 'rien depuis 8 h' : 'depuis 8 h'));
    $('vd-ses-src').title = 'La journée va de 8 h à 8 h le lendemain' + (others ? ' · ' + others + ' partie' + (others > 1 ? 's' : '') + ' sans manches pas comptée' + (others > 1 ? 's' : '') + ' (deathmatch, escarmouche…)' : '')
      + (compOnly ? ' · compétition uniquement (C)' : '');
    renderRRDay(td, v.rank, useLast);
  }
  // Récap RR du jour : écart total, rang de départ → rang actuel, un bâton par match classé
  function renderRRDay(td, rank, past) {
    const rr = td && td.rr, nEl = $('vd-rrday-n'), tag = $('vd-rrday-tag'), path = $('vd-rrday-path'), bars = $('vd-rrday-bars');
    path.replaceChildren();
    if (!rr) {
      nEl.textContent = td ? '0 RR' : '—'; nEl.className = 'vd-rrday-n'; tag.textContent = ''; tag.className = 'vd-rrday-tag';
      if (rank && rank.tier) path.append('Rang actuel : ', el('b', '', rank.tier + (rank.rr != null ? ' · ' + rank.rr + ' RR' : '')), td ? (past ? ' · aucun match classé ce jour-là' : ' · aucun match classé depuis 8 h') : '');
      bars.dataset.key = ''; bars.replaceChildren();
      return;
    }
    const dlt = rr.delta;
    nEl.textContent = (dlt > 0 ? '+' : dlt < 0 ? '−' : '') + Math.abs(dlt) + ' RR';
    nEl.className = 'vd-rrday-n ' + (dlt > 0 ? 'up' : dlt < 0 ? 'down' : '');
    const moved = rr.now_tier - rr.start_tier;
    tag.textContent = moved > 0 ? 'Promu' : moved < 0 ? 'Rétrogradé' : '';
    tag.className = 'vd-rrday-tag ' + (moved > 0 ? 'up' : moved < 0 ? 'down' : '');
    const lbl = (t, r) => tierName(t) + ' · ' + r + ' RR';
    path.append(lbl(rr.start_tier, rr.start_rr) + ' → ', el('b', '', lbl(rr.now_tier, rr.now_rr)), ' · ' + rr.games + (rr.games > 1 ? ' matchs classés' : ' match classé'));
    path.title = 'Elo ' + rr.start + ' → ' + rr.now;
    const list = (rr.list || []).slice(-12), key = list.join(',');
    if (bars.dataset.key === key) return;
    bars.dataset.key = key; bars.replaceChildren();
    const mx = Math.max(25, ...list.map(x => Math.abs(x || 0)));
    list.forEach((x, i) => {
      const b = el('i', x > 0 ? 'up' : 'down'); b.style.setProperty('--i', i);
      const bar = el('em'); bar.style.setProperty('--h', x == null ? 0 : Math.max(.06, Math.abs(x) / mx).toFixed(3));
      b.append(bar, el('b', '', x == null ? '?' : (x > 0 ? '+' : '') + x));
      b.title = x == null ? 'RR inconnu' : (x > 0 ? '+' : '') + x + ' RR';
      bars.append(b);
    });
  }

  function renderMatches(v) {
    const ms = v.matches || [];
    const key = JSON.stringify(ms.map(m => [m.match_id, m.perf]));
    const list = $('vd-cards');
    if (list.dataset.key === key && list.children.length) { list.querySelectorAll('[data-ago]').forEach(e => { e.textContent = ago(e.dataset.ago); }); return; }
    list.dataset.key = key; list.replaceChildren();
    if (!ms.length) { list.append(el('li', 'empty', compOnly ? 'Aucun match compétitif récupéré pour l’instant (touche C pour tout afficher).' : v.configured ? 'Aucun match récupéré pour l’instant.' : 'Les derniers matchs arrivent avec la clé HenrikDev (valorant_config.json).')); return; }
    ms.slice(0, 5).forEach((m, i) => {
      const li = el('li', 'vd-card ' + (m.result || '')); li.style.setProperty('--i', i);
      const res = el('div', 'vd-card-res');
      res.append(el('span', '', { win: 'Victoire', loss: 'Défaite', draw: 'Égalité' }[m.result] || 'Match'), el('b', '', m.rounds_won != null ? m.rounds_won + '–' + m.rounds_lost : ''));
      const kda = el('div', 'vd-card-kda');
      [['kills', 'K'], ['deaths', 'D'], ['assists', 'A']].forEach(([k, s]) => { const sp = el('span'); sp.append(el('b', '', m[k] != null ? String(m[k]) : '—'), s); kda.append(sp); });
      const bar = el('div', 'vd-kdbar'); bar.setAttribute('aria-hidden', 'true');
      bar.style.setProperty('--k', Math.max(1, +m.kills || 0)); bar.style.setProperty('--dd', Math.max(1, +m.deaths || 0));
      bar.append(el('i', 'k'), el('i', 'd'));
      const rounds = (m.rounds_won || 0) + (m.rounds_lost || 0);
      const foot = el('div', 'vd-card-foot');
      const acs = el('span'); acs.append('ACS ', el('b', '', rounds && m.score != null ? String(Math.round(m.score / rounds)) : '—'));
      const when = el('span', '', ago(m.started_at)); when.dataset.ago = m.started_at || '';
      foot.append(acs, when);
      const rb = el('div', 'vd-card-rounds'); rb.setAttribute('aria-hidden', 'true');
      for (let r = 0; r < (m.rounds_won || 0); r++) rb.append(el('i', 'w'));
      for (let r = 0; r < (m.rounds_lost || 0); r++) rb.append(el('i', 'l'));
      const ag = el('div', 'vd-card-agent'); const ico = agentIcon(m.agent); if (ico) ag.append(ico); ag.append(el('span', '', !m.agent || /^unknown$/i.test(m.agent) ? 'Agent ?' : m.agent));
      const note = el('div', 'vd-card-note' + (m.perf >= 750 ? ' top' : m.perf != null && m.perf < 380 ? ' low' : ''));
      if (m.perf != null) {
        note.append(el('b', '', String(m.perf)), el('strong', '', m.grade || ''));
        if (m.perf_rank) note.append(el('small', '', '#' + m.perf_rank));
        note.title = 'Note de perf : ' + m.perf + ' / 1000' + (m.perf_rank ? ' · ' + (m.perf_rank === 1 ? '1er' : m.perf_rank + 'e') + ' du lobby' : '');
      } else note.append(el('small', '', 'Note —'));
      li.append(res, ag, el('div', 'vd-card-where', whereShort(m.map, m.mode)), note, rb, kda, bar, foot);
      li.title = [!m.agent || /^unknown$/i.test(m.agent) ? 'Agent inconnu' : m.agent, m.map, pretty(m.mode), m.hs_pct != null ? 'HS ' + m.hs_pct + ' %' : ''].filter(Boolean).join(' · ');
      list.append(li);
    });
  }

  // Bas du dashboard : K/D match par match (traits autour de 1,0) et moyenne glissante sur 10 matchs (ligne).
  // Suit le filtre C. Données : v.kd_trend (valorant_source.kd_trend, 60 derniers matchs à manches).
  function renderKdTrend(v) {
    const svg = $('vd-kdt-svg'), NS = 'http://www.w3.org/2000/svg';
    const pts = v.kd_trend ? (compOnly ? v.kd_trend.competitive : v.kd_trend.all) || [] : [];
    const key = (compOnly ? 'c' : 'a') + pts.map(p => p.k + '/' + p.d).join(',');
    if (svg.dataset.key === key) return;
    svg.dataset.key = key; svg.replaceChildren();
    const n = pts.length, fr = x => x.toFixed(2).replace('.', ',');
    txt('vd-kdt-n', n ? n + (compOnly ? ' classés' : ' matchs') : '');
    if (n < 2) { txt('vd-kdt-v', !v.kd_trend ? 'courbe au prochain lancement' : n ? '' : 'pas encore de match'); return; }
    const kd = pts.map(p => p.k / Math.max(1, p.d));
    const avg = pts.map((p, i) => { const w = pts.slice(Math.max(0, i - 9), i + 1); return w.reduce((s, q) => s + q.k, 0) / Math.max(1, w.reduce((s, q) => s + q.d, 0)); });
    // Échelle serrée sur les valeurs (1,0 toujours visible) : la tendance se lit même sur 50 px de haut
    const lo = Math.max(0, Math.min(0.8, ...kd) - 0.05), hi = Math.min(3, Math.max(1.2, ...kd) + 0.05);
    const X = i => (i / (n - 1) * 996 + 2).toFixed(1), Y = x => (38 - (Math.min(hi, Math.max(lo, x)) - lo) / (hi - lo) * 36).toFixed(1);
    const mk = (tag, at) => { const e = document.createElementNS(NS, tag); for (const k in at) e.setAttribute(k, at[k]); e.setAttribute('vector-effect', 'non-scaling-stroke'); svg.append(e); return e; };
    mk('line', { x1: 0, x2: 1000, y1: Y(1), y2: Y(1), class: 'one' });
    kd.forEach((x, i) => { const t = mk('line', { x1: X(i), x2: X(i), y1: Y(1), y2: Y(x), class: 'm ' + (x >= 1 ? 'up' : 'down') }); const ti = document.createElementNS(NS, 'title'); ti.textContent = 'K/D ' + fr(x) + ' (' + pts[i].k + '/' + pts[i].d + ')'; t.append(ti); });
    mk('polyline', { points: avg.map((a, i) => X(i) + ',' + Y(a)).join(' '), class: 'avg' });
    const now = avg[n - 1], before = n > 10 ? avg[n - 11] : null, dlt = before == null ? null : now - before;
    const out = $('vd-kdt-v'); out.replaceChildren(el('small', '', 'moy. 10'), el('b', '', fr(now)));
    if (dlt != null && Math.abs(dlt) >= 0.01) out.append(el('em', dlt > 0 ? 'up' : 'down', (dlt > 0 ? '▲ +' : '▼ −') + fr(Math.abs(dlt))));
    out.title = 'K/D sur les 10 derniers matchs' + (dlt != null ? ', comparé aux 10 d’avant' : '');
  }

  function renderFoot(v) {
    const acc = v.account || {}, r = v.rank, ms = v.matches || [], h = v.henrik || {};
    txt('vd-player', acc.name || 'Joueur'); txt('vd-tag', acc.tag ? '#' + acc.tag : '');
    txt('vd-level', 'Niv. ' + (acc.level || (v.live || {}).level || '—'));
    const w = ms.filter(m => m.result === 'win').length;
    const parts = [acc.name ? acc.name + '#' + (acc.tag || '') : '', r ? r.tier + (r.rr != null ? ' · ' + r.rr + ' RR' : '') : '',
      r && r.peak_tier ? 'Peak ' + r.peak_tier : '', ms.length ? w + 'V ' + (ms.length - w) + 'D sur ' + ms.length : '', (v.live || {}).mode || ''].filter(Boolean);
    renderKdTrend(v);
    const s = $('vd-status');
    let src;
    if (!v.configured) src = 'Ajoute ta clé HenrikDev dans valorant_config.json';
    else if (h.error) src = h.error;
    else if (h.updated) src = 'HenrikDev · màj ' + new Date(h.updated * 1000).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' }) +
      (h.next ? ' · prochaine ' + new Date(h.next * 1000).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' }) : '');
    else src = 'HenrikDev · chargement…';
    txt('vd-status', src); s.classList.toggle('err', !!(h.error || !v.configured));
    txt('vd-mt-src', h.updated ? 'Mis à jour ' + ago(new Date(h.updated * 1000).toISOString()) : '');
  }

  function view(v) {
    return compOnly ? { ...v, matches: v.matches_comp || [], recap: v.recap_comp || null } : v;
  }
  function toast(msg, on) {
    const t = $('vd-toast'); t.textContent = msg; t.classList.toggle('off', !on);
    t.classList.remove('show'); void t.offsetWidth; t.classList.add('show');
  }
  function applyComp() {
    const b = $('vd-comp'); b.setAttribute('aria-pressed', String(compOnly));
    dash.classList.toggle('comp-only', compOnly);
    txt('vd-mt-h', compOnly ? 'Derniers matchs compétitifs' : 'Derniers matchs');
  }
  function setComp(on) {
    compOnly = on; try { localStorage.setItem('valo-comp-only', on ? '1' : '0'); } catch (e) {}
    applyComp();
    toast(on ? 'Compétition uniquement' : 'Tous les modes', on);
    pickRefresh();                       // la liste des games du récap suit l'option
    ['vd-form', 'vd-cards'].forEach(id => { $(id).dataset.key = ''; $(id).replaceChildren(); });
    dash.querySelectorAll('.vd-session [data-v]').forEach(e => { e.dataset.v = ''; });
    dash.classList.add('vd-enter'); clearTimeout(enterTimer); enterTimer = setTimeout(() => dash.classList.remove('vd-enter'), 1600);
    if (last) render(last);
    if (statsOpen) { fillStats(); statsEl.classList.remove('vd-enter'); void statsEl.offsetWidth; statsEl.classList.add('vd-enter'); setTimeout(() => statsEl.classList.remove('vd-enter'), 3200); }
  }
