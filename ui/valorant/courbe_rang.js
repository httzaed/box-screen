  // ── Tendance du tir dans les cases K/D, ACS et headshots (trend_stats côté serveur) ──
  // Petite courbe : tes 60 derniers matchs en moyenne sur 10 matchs, les 20 derniers en clair, ceux d'avant en gris,
  // le pointillé = ta moyenne d'avant. Dessous : l'écart des 20 derniers matchs, flèche seulement s'il dépasse la marge d'erreur.
  const TREND_FMT = { kd: x => fr((+x).toFixed(2)), acs: x => String(x), hs: x => x + '%' };
  const TREND_DIFF = { kd: x => (x > 0 ? '+' : '') + fr((+x).toFixed(2)), acs: x => sgn(x), hs: x => sgn(x) };
  const ptsTxt = x => sgn(x) + (Math.abs(x) > 1 ? ' points' : ' point');
  const dateCourte = iso => { const t = Date.parse(iso); return t ? new Date(t).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' }) : ''; };
  function trendSpark(t, nNew) {
    const NS = 'http://www.w3.org/2000/svg', s = t.serie, n = s.length;
    const mk = (tag, attrs) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); return e; };
    const all = t.before != null ? [...s, t.before] : s, lo = Math.min(...all), hi = Math.max(...all);
    const pad = (hi - lo) * 0.08 || Math.abs(hi) * 0.05 || 1;
    const X = i => (i / (n - 1) * 100).toFixed(2), Y = v => (2 + (hi + pad - v) / (hi - lo + 2 * pad) * 16).toFixed(2);
    const pts = (a, b) => s.slice(a, b).map((v, j) => X(a + j) + ',' + Y(v)).join(' ');
    const svg = mk('svg', { class: 'vs-spark', viewBox: '0 0 100 20', preserveAspectRatio: 'none', 'aria-hidden': 'true' });
    if (t.before != null) svg.append(mk('line', { class: 'ref', x1: 0, x2: 100, y1: Y(t.before), y2: Y(t.before) }));
    const cut = nNew ? Math.max(0, n - nNew) : 0;
    if (cut > 0) svg.append(mk('polyline', { class: 'old', points: pts(0, cut + 1), pathLength: 1 }));
    svg.append(mk('polyline', { class: 'new', points: pts(cut, n), pathLength: 1 }));
    return svg;
  }
  function trendTile(c, t, key, tr, sub) {
    const f = TREND_FMT[key], nNew = t.recent != null ? Math.min(tr.n || 20, t.serie.length) : 0;
    c.classList.add('tr');
    c.dataset.tr = key; c.tabIndex = 0; c.setAttribute('role', 'button');
    c.setAttribute('aria-haspopup', 'dialog'); c.setAttribute('aria-label', TREND_NOM[key] + ' : le détail de tes derniers matchs');
    c.append(trendSpark(t, nNew));
    const parts = ['Courbe : tes ' + t.serie.length + ' derniers matchs, chaque point est ta moyenne sur ' + (tr.win || 10) + ' matchs'];
    if (t.recent == null) {
      if (sub) c.append(T('em', '', sub));
      parts.push('La comparaison arrive à ' + 2 * (tr.n || 20) + ' matchs pour ce filtre');
    } else {
      const d = TREND_DIFF[key](t.diff), dl = key === 'hs' ? ptsTxt(t.diff) : d;
      c.append(T('em', t.net ? (t.diff > 0 ? 'up' : 'down') : '', (t.net ? (t.diff > 0 ? '▲ ' : '▼ ') + d : 'stable') + ' · ' + tr.n + ' m.'));
      parts.push('En clair : tes ' + tr.n + ' derniers matchs, ' + f(t.recent) + '. En gris : les ' + tr.before_n + ' d’avant, ' + f(t.before) + ' (pointillé)',
        'Écart ' + dl + (t.net ? ', plus grand que la marge d’erreur : une vraie tendance' : ', dans la marge d’erreur : pas encore une tendance'));
    }
    parts.push('Clic : le détail match par match');
    c.title = parts.join('\n');
  }
  // Textes de la fenêtre de détail (sans DOM, testés à part)
  const TREND_NOM = { kd: 'K/D', acs: 'ACS', hs: 'Headshots' };
  const TREND_MARGE = { kd: x => fr((+x).toFixed(2)), acs: x => String(x), hs: x => x + (x > 1 ? ' points' : ' point') };
  function trendVerdict(key, t, tr) {
    const d = key === 'hs' ? ptsTxt(t.diff) : TREND_DIFF[key](t.diff);
    const m = t.marge != null ? ' (marge d’erreur ±' + TREND_MARGE[key](t.marge) + ')' : '';
    if (t.recent == null) return { cls: 'flat', text: 'Pas encore assez de matchs pour comparer : il en faut ' + 2 * (tr.n || 20) + ' pour ce filtre.' };
    if (t.net) return { cls: t.diff > 0 ? 'up' : 'down', text: (t.diff > 0 ? '▲ En hausse : ' : '▼ En baisse : ') + d + ' sur tes ' + tr.n + ' derniers matchs. Plus que le hasard' + m + '.' };
    return { cls: 'flat', text: 'Stable : ' + d + ' sur tes ' + tr.n + ' derniers matchs. Ça reste dans le hasard' + m + '.' };
  }
  function trendNums(key, d, t, tr) {
    const f = TREND_FMT[key], out = [], ms = (tr.matchs || []).filter(m => m[key] != null);
    const quand = m => [m.agent, m.map, dateCourte(m.at)].filter(Boolean).join(' · ');
    out.push(['Ce filtre', d[key] != null ? f(key === 'kd' ? d[key] : Math.round(d[key])) : '—', d.games + ' matchs']);
    if (t.recent != null) {
      out.push([tr.n + ' derniers', f(t.recent), 'en blanc'], ['Les ' + tr.before_n + ' d’avant', f(t.before), 'en pointillé']);
      out.push(['Écart', key === 'hs' ? ptsTxt(t.diff) : TREND_DIFF[key](t.diff), t.marge != null ? 'marge ±' + TREND_MARGE[key](t.marge) : '', t.net && t.diff < 0]);
    }
    if (ms.length) {
      const best = ms.reduce((a, b) => b[key] > a[key] ? b : a), worst = ms.reduce((a, b) => b[key] < a[key] ? b : a);
      const v = m => f(key === 'hs' || key === 'acs' ? Math.round(m[key]) : m[key]);
      const sous = m => (key === 'kd' ? m.k + '/' + m.d + ' · ' : '') + quand(m);
      out.push(['Meilleur match', v(best), sous(best)], ['Pire match', v(worst), sous(worst), true]);
    }
    if (key === 'kd' && t.recent != null && ms.length) {
      const pos = a => a.filter(m => m.kd >= 1).length, rec = ms.slice(-tr.n), av = ms.slice(0, -tr.n);
      out.push(['K/D de 1 ou plus', pos(rec) + ' sur ' + rec.length, 'avant : ' + pos(av) + ' sur ' + av.length]);
    }
    return out;
  }

  // ── Courbe du rang (en pixels réels, redessinée au redimensionnement) ──
  // Avec l'Elo de chaque match : vraie courbe (100 points par palier, RR compris). Sinon : le palier, en escalier.
  let rankHist = [], rankElo = false;
  function drawRank(hist, elo) {
    rankHist = hist || []; rankElo = !!elo;
    const cap = plotRank($('vs-rank'), rankHist, rankElo, 'vs-rg');
    if (cap != null) txt('vs-rank-cap', cap);
  }
  // Dessine la courbe dans b. Renvoie la légende, ou null si b n'a pas encore de taille.
  function plotRank(b, rankHist, rankElo, gid) {
    const NS = 'http://www.w3.org/2000/svg';
    if (rankHist.length < 2) { na(b, 'Pas assez de parties classées pour ce filtre'); return ''; }
    const W = b.clientWidth, H = b.clientHeight;
    if (!W || !H) return null;
    b.replaceChildren();
    const s = (tag, attrs, text) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (text != null) e.textContent = text; return e; };
    const svg = s('svg', { viewBox: `0 0 ${W} ${H}`, 'aria-hidden': 'true' });
    const defs = s('defs', {}); const g = s('linearGradient', { id: gid, x1: 0, y1: 0, x2: 0, y2: 1 });
    g.append(s('stop', { offset: '0', 'stop-color': '#D0021B', 'stop-opacity': '.42' }), s('stop', { offset: '1', 'stop-color': '#D0021B', 'stop-opacity': '0' }));
    defs.append(g); svg.append(defs);
    const vals = rankElo ? rankHist.map(e => 3 + e / 100) : rankHist;          // Elo → palier « décimal »
    const tierOf = v => Math.min(27, Math.max(3, Math.floor(v + 1e-9)));
    const n = vals.length, mn = Math.min(...vals), mx = Math.max(...vals);
    let lo = Math.max(3, Math.floor(mn) - (rankElo ? 0 : 1)), hi = Math.min(rankElo ? 28 : 27, Math.ceil(mx) + (rankElo ? 0 : 1));
    if (rankElo && hi - lo < 2) { hi = Math.min(28, lo + 2); lo = Math.max(3, hi - 2); }
    if (!rankElo && hi - lo < 4) { hi = Math.min(27, lo + 4); lo = Math.max(3, hi - 4); }
    const L = 92, R = 18, TP = 12, B = 24;
    const X = i => L + i / (n - 1) * (W - L - R), Y = t => TP + (hi - t) / (hi - lo) * (H - TP - B);
    const every = hi - lo <= 8 ? 1 : 3;
    for (let t = lo; t <= hi; t++) {
      const fam = (t - 3) % 3 === 0;
      svg.append(s('line', { class: 'gl' + (fam ? ' fam' : ''), x1: L, x2: W - R, y1: Y(t), y2: Y(t) }));
      if ((every === 1 || fam) && t <= 27) svg.append(s('text', { class: 'tl', x: L - 12, y: Y(t) + 4, 'text-anchor': 'end', fill: tierColor(t) }, tierName(t)));
    }
    let p = `M${X(0).toFixed(1)},${Y(vals[0]).toFixed(1)}`;
    for (let i = 1; i < n; i++) p += rankElo ? ` L${X(i).toFixed(1)},${Y(vals[i]).toFixed(1)}`
      : ` L${X(i).toFixed(1)},${Y(vals[i - 1]).toFixed(1)} L${X(i).toFixed(1)},${Y(vals[i]).toFixed(1)}`;
    svg.append(s('path', { class: 'ar', style: 'fill:url(#' + gid + ')', d: p + ` L${X(n - 1).toFixed(1)},${H - B} L${X(0).toFixed(1)},${H - B} Z` }));
    svg.append(s('path', { class: 'ln', d: p, pathLength: 1 }));
    const iMax = vals.lastIndexOf(mx), cur = vals[n - 1], curT = tierOf(cur);
    if (mx !== cur) {
      svg.append(s('circle', { class: 'pk', cx: X(iMax), cy: Y(mx), r: 5 }));
      svg.append(s('text', { class: 'tl pkt', x: X(iMax), y: Y(mx) - 12, 'text-anchor': 'middle' }, 'max'));
    }
    const curTxt = rankElo ? tierName(curT) + ' · ' + Math.round((cur - curT) * 100) + ' RR' : tierName(curT);
    svg.append(s('circle', { class: 'now', cx: X(n - 1), cy: Y(cur), r: 8, fill: tierColor(curT) }));
    svg.append(s('text', { class: 'cur', x: X(n - 1) - 16, y: Y(cur) - 14, 'text-anchor': 'end', fill: tierColor(curT) }, curTxt));
    svg.append(s('text', { class: 'tl', x: L, y: H - 4 }, 'il y a ' + n + ' parties'), s('text', { class: 'tl', x: W - R, y: H - 4, 'text-anchor': 'end' }, 'maintenant'));
    b.append(svg);
    if (rankElo) {
      const d = rankHist[n - 1] - rankHist[0];
      return n + ' parties classées · Elo ' + rankHist[n - 1] + ' (' + sgn(d) + ' sur la période) · plus haut ' + tierName(tierOf(mx));
    }
    return n + ' parties classées · plus haut ' + tierName(mx) + ' · plus bas ' + tierName(mn);
  }
  // Cache les dernières lignes d'une liste quand la place manque (petits écrans)
  function fitRows() {
    statsEl.querySelectorAll('.vs-rows').forEach(b => {
      const kids = [...b.children].filter(c => c.classList.contains('vs-row'));
      kids.forEach(c => { c.hidden = false; });
      while (kids.length > 2 && b.scrollHeight > b.clientHeight + 1) kids.pop().hidden = true;
    });
  }
  if (window.ResizeObserver) new ResizeObserver(() => { if (statsOpen) { drawRank(rankHist, rankElo); fitHero(); fitRows(); } }).observe(statsEl);

  function verdict(d) {
    const out = [], v = $('vs-verdict'); v.replaceChildren();
    const bm = (d.best_maps || [])[0], wm = (d.worst_maps || [])[0];
    if (bm) out.push(['Ta map', bm.name + ' · ' + bm.winrate + '%']);
    if (wm && (!bm || wm.name !== bm.name)) out.push(['Ta bête noire', wm.name + ' · ' + wm.wins + ' sur ' + wm.games, true]);
    const ba = (d.best_agents || [])[0];
    if (ba) out.push(['Ton arme secrète', ba.name + ' · ' + ba.winrate + '%']);
    // Créneau, solo ou groupe : seulement si l'écart est net (10 points, 40 matchs de chaque côté), sinon c'est du hasard
    const hs = (d.hours || []).filter(h => h.sig && h.diff > 0).sort((a, b) => b.diff - a.diff)[0];
    if (hs) out.push(['Ton créneau', short(hs.slot) + ' · ' + hs.winrate + '%']);
    const pt = d.party;
    if (pt && pt.sig) out.push(['Tu gagnes plus', pt.diff > 0 ? 'en solo' : 'en groupe']);
    const fo = d.form;
    if (fo && fo.diff_wr != null && Math.abs(fo.diff_wr) >= 10)
      out.push(['Ta forme', (fo.diff_wr > 0 ? 'en hausse · ' : 'en baisse · ') + fo.winrate + '% sur ' + fo.games, fo.diff_wr < 0]);
    out.slice(0, 5).forEach(([k, val, bad], i) => { const c = el('span', bad ? 'bad' : ''); c.style.setProperty('--i', i); c.append(T('em', '', k), el('b', '', val)); v.append(c); });
  }

  function fillStats() {
    const d = statsData();
    applyScope();
    const sh = last && last.stats ? last.stats.season : '';
    const scope = (seasonOnly ? seasonLabel(sh) : 'Tout l’historique') + ' · ' + (compOnly ? 'Compétition uniquement' : 'Tous les modes');
    if (!d || !d.games) {
      const why = !(last && last.configured) ? 'Clé HenrikDev manquante'
        : !(last && last.stats) ? 'Historique en cours de chargement (quelques minutes après le démarrage)'
        : seasonOnly && !last.stats.v ? 'Stats en cours de mise à jour, réessaie dans une minute (ou Actualiser)'
        : 'Aucune partie pour ce filtre (A ou C pour élargir)';
      txt('vs-kicker', scope + ' · ' + why);
      fillHero(null); $('vs-global').replaceChildren(); $('vs-verdict').replaceChildren(); $('vs-facts').replaceChildren();
      ['vs-maps', 'vs-agents', 'vs-duels', 'vs-weapons', 'vs-eco', 'vs-sides', 'vs-hours', 'vs-party'].forEach(id => na(id));
      $('vs-roles').replaceChildren(); $('vs-mates').replaceChildren(); rankHist = []; rankElo = false; na('vs-rank', ' '); txt('vs-rank-cap', '');
      return;
    }
    const src = last.stats.sources;
    txt('vs-kicker', [d.games + ' matchs', dateFr(d.first) + ' → ' + dateFr(d.last)].join(' · '));
    $('vs-kicker').title = (src ? src.total + ' matchs connus (HenrikDev ' + src.henrik_stored + ', historique local ' + src.local + ')' : '')
      + (d.other_games ? ' · ' + d.other_games + ' matchs sans manches écartés (deathmatch, escarmouche, Gauntlet…)' : '');
    fillHero(d);
    verdict(d);
    // Chiffres clés
    const g = $('vs-global'); g.replaceChildren();
    const wr = el('div', 'wr'); const ring = el('i', 'vs-ring'); ring.style.setProperty('--p', d.winrate);
    const wtx = el('div'); wtx.append(T('span', '', 'Victoires'), el('b', d.winrate < 50 ? 'hot' : '', (d.winrate ?? '—') + '%'), T('em', '', d.wins + ' V · ' + d.losses + ' D'));
    wr.append(ring, wtx); g.append(wr);
    const dm = d.damage || {}, tr = d.trend || {};
    g.classList.toggle('tr-on', ['kd', 'acs', 'hs'].some(k => tr[k] && (tr[k].serie || []).length >= 5));
    [['Matchs', d.games, d.agents_count ? d.agents_count + ' agents' : ''],
     ['K/D', fr(d.kd), '', d.kd < 1, 'kd'], ['KDA', fr(d.kda)], ['ACS', d.acs, 'score de combat', false, 'acs'], ['ADR', d.adr || '—', 'dégâts / manche'],
     ['Headshots', d.hs != null ? d.hs + '%' : '—', '', false, 'hs'], ['KAST', d.kast != null ? d.kast + '%' : '—', 'manches utiles'],
     ['DDΔ', dm.ddelta != null ? sgn(dm.ddelta) : '—', 'donnés − reçus', dm.ddelta < 0]]
      .forEach(([k, v, sub, hot, tk], i) => {
        const c = el('div', hot ? 'hot' : ''); c.style.setProperty('--i', i + 1); c.append(T('span', '', k), el('b', '', String(v)));
        const t = tk && tr[tk];
        if (t && t.serie && t.serie.length >= 5) { trendTile(c, t, tk, tr, sub); g.append(c); return; }
        if (sub) c.append(T('em', '', sub));
        g.append(c);
      });
    // Rang (dessiné une fois la page affichée, pour connaître sa taille)
    const eloH = d.elo_history || [];
    requestAnimationFrame(() => { eloH.length >= 2 ? drawRank(eloH, true) : drawRank(d.rank_history || []); fitRows(); });
    // Maps : meilleures et pires, triées par victoires
    const seen = new Set(), maps = [...(d.best_maps || []), ...(d.worst_maps || [])].filter(x => !seen.has(x.name) && seen.add(x.name)).sort((a, b) => b.winrate - a.winrate);
    txt('vs-maps-src', 'victoires · repère à 50 % · ' + d.min_games + ' matchs min.');
    rows('vs-maps', maps.slice(0, 7).map(x => wrRow(x)), { mid: true, empty: 'Aucune map jouée ' + d.min_games + ' fois' });
    // Agents et rôles
    const seenA = new Set(), ags = [...(d.mains || []), ...(d.best_agents || [])].filter(x => !seenA.has(x.name) && seenA.add(x.name)).sort((a, b) => b.games - a.games);
    rows('vs-agents', ags.slice(0, 6).map(x => wrRow(x, true)), { mid: true });
    const rl = $('vs-roles'); rl.replaceChildren();
    (d.roles || []).slice(0, 4).forEach((r, i) => {
      const c = el('div', r.winrate < 50 ? 'lo' : ''); c.style.setProperty('--i', i); c.style.setProperty('--s', r.share);
      c.title = r.games + ' matchs · ' + r.share + '% de tes matchs · K/D ' + fr(r.kd);
      c.append(T('span', '', r.role), el('b', '', r.winrate + '%'), T('em', '', r.share + '% des matchs'), el('i'));
      rl.append(c);
    });
    // Duels, en % des manches (un match peut faire 15 ou 26 manches)
    const du = d.duels, dd = $('vs-duels'); dd.replaceChildren();
    if (!du) na(dd, 'Le détail des matchs arrive avec le rattrapage');
    else {
      const perRound = du.fb_pct != null && du.fd_pct != null;
      const fbv = perRound ? du.fb_pct : du.fb_per_game, fdv = perRound ? du.fd_pct : du.fd_per_game;
      const unit = v => perRound ? Math.round(v) + '%' : fr(v);
      const ags = d.duels_agents || [];
      const ab = el('div', 'vs-duel-ab'), mx = Math.max(fbv, fdv, 0.1);
      rows(ab, [{ name: 'Premier kill', f: fbv / mx * 100, txt: unit(fbv), title: du.fb + ' au total' + (perRound ? ' sur ' + du.rounds + ' manches' : '') },
                { name: 'Première mort', f: fdv / mx * 100, txt: unit(fdv), title: du.fd + ' au total' + (perRound ? ' sur ' + du.rounds + ' manches' : ''), lo: true }]);
      if (perRound && ags.length) {                   // première mort par agent, sur une ligne
        const line = el('p', 'vs-duel-ag'); line.append(T('em', '', 'Première mort'));
        ags.slice(0, 3).forEach(a => {
          const c = el('span', a.fd_pct > a.fb_pct ? 'hot' : '');
          c.title = a.games + ' matchs · ' + a.rounds + ' manches · premier kill ' + fr(a.fb_pct) + '% · première mort ' + fr(a.fd_pct) + '% · ' + a.winrate + '% de victoires';
          c.append(el('i', '', a.name), el('b', '', Math.round(a.fd_pct) + '%')); line.append(c);
        });
        ab.append(line);
      }
      const cl = el('div', 'vs-cols vs-duel-cl'), c = du.clutch || {}, ct = du.clutch_try;
      if (ct && Object.keys(ct).length) {             // clutchs tentés : vrai taux de réussite
        cols(cl, ['1', '2', '3', '4', '5'].map(k => {
          const x = ct[k] || { won: 0, tried: 0, rate: null };
          return { label: '1v' + k, f: x.rate || 0, txt: x.tried ? x.rate + '%' : '—', sub: x.won + '/' + x.tried, lo: k >= '3',
                   title: x.won + ' gagnés sur ' + x.tried + ' tentés (dernier en vie contre ' + k + ')' };
        }));
      } else {
        const cmx = Math.max(1, ...['1', '2', '3', '4', '5'].map(k => c[k] || 0));
        cols(cl, ['1', '2', '3', '4', '5'].map(k => ({ label: '1v' + k, f: (c[k] || 0) / cmx * 100, txt: String(c[k] || 0), lo: k >= '3' })));
      }
      const mk = el('div', 'vs-duel-mk'); const mu = du.multis || {};
      [['Ratio', fr(du.fb_ratio), du.fb_ratio < 1, du.fb_ratio >= 1 ? 'Tu ouvres plus que tu ne tombes' : 'Tu tombes plus souvent en premier que tu n’ouvres'], ['3K', mu['3K'] || 0], ['4K', mu['4K'] || 0], ['Ace', mu.ACE || 0]]
        .forEach(([k, v, hot, tip]) => { const r = el('div', hot ? 'hot' : ''); if (tip) r.title = tip; r.append(T('span', '', k), el('b', '', String(v))); mk.append(r); });
      const h1 = T('p', 'vs-sub', ct && Object.keys(ct).length ? 'Clutchs réussis' : 'Clutchs gagnés'), h2 = T('p', 'vs-sub', 'Ratio · multi-kills');
      dd.append(ab, h1, h2, cl, mk);
    }
    // Armes
    const ws = d.weapons || [], wmx = Math.max(1, ...ws.map(w => w.share));
    rows('vs-weapons', ws.slice(0, 5).map(w => ({ name: w.name, f: w.share / wmx * 100, txt: w.share + '%', cnt: w.kills.toLocaleString('fr-FR') + ' kills' })), { empty: 'Le détail des matchs arrive avec le rattrapage' });
    // Économie, côtés, moments, solo ou groupe : même langage (colonnes, repère à 50 %)
    const ec = d.economy || {}, te = d.team_economy;
    if (te && te.games) {                           // achat de toute l'équipe (format 4), plus juste que ton seul équipement
      txt('vs-eco-src', 'achat de l’équipe');
      const v = te.vs || {};
      cols('vs-eco', [
        te.eco.rounds ? wrCol('Éco', te.eco.winrate, te.eco.rounds + ' m.', { title: 'Équipe à moins de 7 500 crédits d’équipement' }) : null,
        te.force.rounds ? wrCol('Force', te.force.winrate, te.force.rounds + ' m.', { title: 'Entre 7 500 et 19 500 crédits · contre une équipe en full : ' + (v.force_full ? v.force_full.winrate + '% (' + v.force_full.rounds + ' m.)' : '—') }) : null,
        te.full.rounds ? wrCol('Full', te.full.winrate, te.full.rounds + ' m.', { title: 'Plus de 19 500 crédits · full contre full : ' + (v.full_full ? v.full_full.winrate + '% (' + v.full_full.rounds + ' m.)' : '—') }) : null,
        v.anti_eco && v.anti_eco.rounds ? wrCol('Anti-éco', v.anti_eco.winrate, v.anti_eco.rounds + ' m.', { title: 'Manches où l’équipe adverse économise' }) : null,
      ].filter(Boolean), { mid: true });
    } else {
      txt('vs-eco-src', 'manches gagnées');
      cols('vs-eco', [['eco', 'Eco'], ['force', 'Force'], ['full', 'Full']].map(([k, l]) => ec[k] && ec[k].rounds ? wrCol(l, ec[k].winrate, ec[k].rounds + ' m.', { title: fr(ec[k].kpr) + ' kill par manche' }) : null).filter(Boolean), { mid: true, empty: 'Le détail arrive avec le rattrapage' });
    }
    const sd = d.sides;
    cols('vs-sides', sd ? [wrCol('Attaque', sd.atk, sd.atk_rounds + ' m.'), wrCol('Défense', sd.def, sd.def_rounds + ' m.'), wrCol('Pistolet', sd.pistol, sd.pistol_rounds + ' m.')].filter(Boolean) : [], { mid: true, empty: 'Le détail arrive avec le rattrapage' });
    const hrs = d.hours || [], bestH = hrs.filter(h => h.sig && h.diff > 0).sort((a, b) => b.diff - a.diff)[0];
    cols('vs-hours', hrs.map(h => wrCol(short(h.slot), h.winrate, h.games + ' m.' + pm(h.margin), { best: bestH && h.slot === bestH.slot, unsure: h.margin > 20,
      title: h.games + ' matchs · marge ±' + h.margin + ' pts · K/D ' + fr(h.kd) + (h.sig ? '' : ' · écart avec le reste trop petit pour conclure') })), { mid: true });
    const pt = d.party;
    const ptTip = pt && !pt.sig ? ' · écart trop petit pour conclure' : '';
    cols('vs-party', pt ? [wrCol('Solo', pt.solo.winrate, pt.solo.games + ' m.' + pm(pt.solo.margin), { unsure: pt.solo.margin > 20, title: pt.solo.games + ' matchs · marge ±' + pt.solo.margin + ' pts' + ptTip }),
                           wrCol('Groupe', pt.group.winrate, pt.group.games + ' m.' + pm(pt.group.margin), { unsure: pt.group.margin > 20, title: pt.group.games + ' matchs · marge ±' + pt.group.margin + ' pts' + ptTip })].filter(Boolean) : [], { mid: true, empty: 'Arrive avec le rattrapage' });
    const mt = $('vs-mates'); mt.replaceChildren();
    if (pt && (pt.mates || []).length) {
      mt.append(T('li', 'h', 'Avec'));
      pt.mates.slice(0, 3).forEach(m => { const li = el('li', m.winrate < 50 ? 'lo' : ''); if (m.margin != null) li.title = 'marge ±' + m.margin + ' pts'; li.append(el('b', '', m.name), T('small', '', m.games + ' m · ' + m.winrate + '%')); mt.append(li); });
    }
    // Records et faits
    const rc = d.records || {}, gt = d.game_types || {}, sp = d.spike, cb = (d.combos || {}).best || [], cw = (d.combos || {}).worst || [];
    const fo = d.form, ap = d.team_economy && d.team_economy.after_pistol;
    const facts = [
      fo && ['Forme', fo.winrate + '%', fo.games + ' derniers · ' + (fo.diff_wr != null ? sgn(fo.diff_wr) + ' pts' : ''), fo.diff_wr < 0,
             'Tes ' + fo.games + ' derniers matchs comparés à ta moyenne · K/D ' + fr(fo.kd) + ' (' + sgn(fo.diff_kd) + ') · ACS ' + fo.acs + ' (' + sgn(fo.diff_acs) + ')'],
      rc.kills && ['Record de kills', rc.kills.value, clean([rc.kills.agent, rc.kills.map]), false, dateFr(rc.kills.at)],
      rc.acs && ['Meilleur ACS', rc.acs.value, clean([rc.acs.agent, rc.acs.map]), false, dateFr(rc.acs.at)],
      ['Séries', (rc.win_streak ?? 0) + ' V · ' + (rc.loss_streak ?? 0) + ' D', 'les plus longues', false, 'Plus longue série de victoires et de défaites'],
      gt.overtime && gt.overtime.games ? ['Prolongations', gt.overtime.wins + ' / ' + gt.overtime.games, 'gagnées' + pm(gt.overtime.margin), gt.overtime.wins * 2 < gt.overtime.games,
        (gt.overtime.winrate ?? '—') + '% · marge ±' + gt.overtime.margin + ' pts'] : null,
      ap && ap.won.rounds ? ['Après un pistol', ap.won.winrate + '%', 'gagné · ' + ap.lost.winrate + '% après un perdu', false, 'Manche 2 (ou 14) gagnée après la manche pistolet'] : null,
      cb[0] && ['Meilleur combo', cb[0].winrate + '%', cb[0].agent + ' × ' + cb[0].map + ' · ' + cb[0].games + ' m', false, cb[0].margin != null ? 'marge ±' + cb[0].margin + ' pts' : ''],
      cw[0] && ['Combo à éviter', cw[0].winrate + '%', clean([cw[0].agent]) ? cw[0].agent + ' × ' + cw[0].map + ' · ' + cw[0].games + ' m' : cw[0].map + ' · ' + cw[0].games + ' m', true, cw[0].margin != null ? 'marge ±' + cw[0].margin + ' pts' : ''],
      gt.close && ['Matchs serrés', gt.close.winrate + '%', gt.close.games + ' matchs', gt.close.winrate < 50, 'à 2 manches près'],
      sp && ['Spikes posés', sp.plants, sp.defuses + ' désamorçages'],
    ].filter(Boolean).slice(0, 8);
    const fc = $('vs-facts'); fc.replaceChildren();
    facts.forEach(([k, v, sub, hot, tip], i) => { const c = el('div', hot ? 'hot' : ''); c.style.setProperty('--i', i); if (tip) c.title = tip; c.append(T('span', '', k), el('b', '', String(v))); if (sub) c.append(T('em', '', sub)); fc.append(c); });
    if (!popEl.hidden && popKey) trendOpen(popKey);                // filtre changé (A, C) : la fenêtre suit
  }
  // ── Fenêtre de détail d'une tendance (clic sur la case K/D, ACS ou headshots, ou Entrée) ──
  // Un point par match, la moyenne sur 10 matchs (ligne rouge), la moyenne d'avant (pointillé) et celle des 20 derniers.
  // ← → : la tendance voisine ; Échap, la croix ou un clic à côté : fermer.
  const popEl = $('vs-pop'), TREND_ORDRE = ['kd', 'acs', 'hs'];
  let popKey = '', popFrom = null;
  function trendOpen(key, from) {
    const d = statsData(), tr = d && d.trend, t = tr && tr[key];
    if (!t || !(t.serie || []).length) return trendClose();
    popKey = key; if (from) popFrom = from;
    const sh = last && last.stats ? last.stats.season : '';
    txt('vs-pop-k', TREND_NOM[key]);
    txt('vs-pop-h', 'Tes ' + ((tr.matchs || []).length || t.serie.length) + ' derniers matchs');
    txt('vs-pop-src', (seasonOnly ? seasonLabel(sh) : 'Tout l’historique') + ' · ' + (compOnly ? 'Compétition' : 'Tous les modes'));
    const v = trendVerdict(key, t, tr), vp = $('vs-pop-verdict');
    vp.className = 'vs-pop-verdict ' + v.cls; vp.textContent = v.text;
    const dl = $('vs-pop-nums'); dl.replaceChildren();
    trendNums(key, d, t, tr).forEach(([k, val, sub, hot], i) => {
      const c = el('div', hot ? 'hot' : ''); c.style.setProperty('--i', i);
      c.append(T('dt', '', k), el('dd', '', String(val))); if (sub) c.append(T('em', '', sub)); dl.append(c);
    });
    const autres = TREND_ORDRE.filter(k => k !== key && tr[k] && (tr[k].serie || []).length).map(k => TREND_NOM[k]);
    txt('vs-pop-foot', 'Un point par match' + (t.recent != null ? ' (en blanc : tes ' + tr.n + ' derniers)' : '') + '. Ligne rouge : ta moyenne sur '
      + (tr.win || 10) + ' matchs. Survole un point pour voir le match.' + (autres.length ? ' ← → : ' + autres.join(', ') + '.' : '') + ' Échap : fermer.');
    const was = popEl.hidden;
    popEl.hidden = false;
    if (was) { popEl.classList.remove('vs-pop-in'); void popEl.offsetWidth; popEl.classList.add('vs-pop-in'); $('vs-pop-x').focus({ preventScroll: true }); }
    requestAnimationFrame(() => plotTrend($('vs-pop-chart'), key, t, tr));
  }
  function trendClose() {
    if (popEl.hidden) return;
    popEl.hidden = true; popKey = '';
    if (popFrom && popFrom.isConnected) popFrom.focus({ preventScroll: true });
    else { const c = $('vs-global').querySelector('[data-tr]'); if (c) c.focus({ preventScroll: true }); }
    popFrom = null;
  }
  // Le graphique, en pixels réels (comme la courbe du rang)
  function plotTrend(b, key, t, tr) {
    const NS = 'http://www.w3.org/2000/svg', W = b.clientWidth, H = b.clientHeight;
    if (!W || !H) return;
    b.replaceChildren();
    const s = (tag, attrs, text) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (text != null) e.textContent = text; return e; };
    const f = TREND_FMT[key], ms = tr.matchs || [], S = t.serie.length, N = ms.length || S;
    const vals = ms.map(m => m[key]).filter(v => v != null).sort((a, b) => a - b);
    const q = p => vals[Math.min(vals.length - 1, Math.floor(p * (vals.length - 1)))];
    const extra = [t.before, t.recent].filter(v => v != null).concat(vals.length ? [q(0.04), q(0.96)] : [], key === 'kd' ? [1] : []);
    let lo = Math.min(...t.serie, ...extra), hi = Math.max(...t.serie, ...extra);
    const pad = (hi - lo) * 0.08 || 1; lo = Math.max(0, lo - pad); hi += pad;
    const L = 52, R = 62, TP = 22, B = 24;
    const X = i => L + (N > 1 ? i / (N - 1) : 0.5) * (W - L - R), Y = v => TP + (hi - Math.min(hi, Math.max(lo, v))) / (hi - lo) * (H - TP - B);
    const svg = s('svg', { viewBox: `0 0 ${W} ${H}`, 'aria-hidden': 'true' });
    const raw = (hi - lo) / 4, p10 = Math.pow(10, Math.floor(Math.log10(raw))), m10 = raw / p10;
    const step = (m10 < 1.5 ? 1 : m10 < 3 ? 2 : m10 < 7 ? 5 : 10) * p10;
    const lab = v => key === 'kd' ? fr(v.toFixed(step < 0.1 ? 2 : 1)) : key === 'hs' ? Math.round(v) + '%' : String(Math.round(v));
    for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) {
      svg.append(s('line', { class: 'g', x1: L, x2: W - R, y1: Y(v), y2: Y(v) }), s('text', { x: L - 8, y: Y(v) + 4, 'text-anchor': 'end' }, lab(v)));
    }
    if (key === 'kd') svg.append(s('line', { class: 'one', x1: L, x2: W - R, y1: Y(1), y2: Y(1) }));
    const nNew = t.recent != null ? Math.min(tr.n || 20, N) : 0, cut = N - nNew;
    if (nNew && cut > 0) {
      const xc = (X(cut - 1) + X(cut)) / 2;
      svg.append(s('line', { class: 'cut', x1: xc, x2: xc, y1: TP - 14, y2: H - B }), s('text', { class: 'cap', x: xc + 6, y: TP - 6 }, tr.n + ' derniers'));
      svg.append(s('line', { class: 'avant', x1: X(0), x2: X(cut - 1), y1: Y(t.before), y2: Y(t.before) }));
      svg.append(s('text', { class: 'val dim', x: X(0), y: Y(t.before) - 8 }, 'avant ' + f(t.before)));
      svg.append(s('line', { class: 'recent', x1: X(cut), x2: X(N - 1), y1: Y(t.recent), y2: Y(t.recent) }));
      svg.append(s('text', { class: 'val', x: W - R + 8, y: Y(t.recent) + 4 }, f(t.recent)));
    }
    const RES = { V: 'victoire', D: 'défaite', N: 'nul' };
    ms.forEach((m, i) => {
      const v = m[key]; if (v == null) return;
      const clip = v > hi || v < lo;
      const c = s('circle', { class: 'pt' + (nNew && i >= cut ? ' new' : '') + (clip ? ' clip' : ''), cx: X(i), cy: Y(v), r: 3.4 });
      c.append(s('title', {}, [dateCourte(m.at), m.agent, m.map, RES[m.res]].filter(Boolean).join(' · ') + ' · ' + TREND_NOM[key] + ' '
        + f(key === 'kd' ? v : Math.round(v)) + (key === 'kd' ? ' (' + m.k + '/' + m.d + ')' : '')));
      svg.append(c);
    });
    svg.append(s('polyline', { class: 'moy', points: t.serie.map((v, j) => X(N - S + j).toFixed(1) + ',' + Y(v).toFixed(1)).join(' ') }));
    svg.append(s('text', { x: L, y: H - 6 }, 'il y a ' + N + ' matchs'), s('text', { x: W - R, y: H - 6, 'text-anchor': 'end' }, 'maintenant'));
    b.append(svg);
  }
  $('vs-global').addEventListener('click', e => { const c = e.target.closest('[data-tr]'); if (c) trendOpen(c.dataset.tr, c); });
  $('vs-global').addEventListener('keydown', e => {
    const c = e.target.closest('[data-tr]');
    if (c && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); trendOpen(c.dataset.tr, c); }
  });
  $('vs-pop-x').addEventListener('click', trendClose);
  popEl.addEventListener('click', e => { if (e.target === popEl) trendClose(); });
  window.addEventListener('keydown', e => {                          // avant les autres touches de l'écran
    if (popEl.hidden || statsEl.hidden || body.classList.contains('rg-ici')) return;      // réglages ouverts par-dessus
    if (e.key === 'Escape') { e.preventDefault(); e.stopImmediatePropagation(); trendClose(); return; }
    if ((e.key === 'ArrowLeft' || e.key === 'ArrowRight') && !e.ctrlKey && !e.altKey && !e.metaKey) {
      const d = statsData(), tr = (d && d.trend) || {}, ks = TREND_ORDRE.filter(k => tr[k] && (tr[k].serie || []).length);
      const i = ks.indexOf(popKey);
      if (i >= 0 && ks.length > 1) { e.preventDefault(); e.stopImmediatePropagation(); trendOpen(ks[(i + (e.key === 'ArrowRight' ? 1 : ks.length - 1)) % ks.length]); }
    }
  }, true);
  window.addEventListener('resize', () => { if (!popEl.hidden && popKey) trendOpen(popKey); });
  function openStats() {
    if (statsOpen) return;
    if (recapOpen) closeRecap();
    wipeThen(compOnly ? 'Compétition' : 'Historique', 'Tes stats', () => {
      fillStats(); statsEl.hidden = false; statsOpen = true;
      statsEl.classList.remove('vd-enter'); void statsEl.offsetWidth; statsEl.classList.add('vd-enter');
      setTimeout(() => statsEl.classList.remove('vd-enter'), 3200);
    });
  }
  function closeStats() { trendClose(); statsEl.hidden = true; statsOpen = false; }
  $('vd-stats-btn').addEventListener('click', openStats);
  $('vs-close').addEventListener('click', closeStats);
  window.addEventListener('keydown', e => {
    if (e.key.toLowerCase() !== 's' || e.ctrlKey || e.altKey || e.metaKey || e.repeat) return;
    if (e.target.closest('input, select, textarea, [contenteditable]')) return;
    if (!body.classList.contains('valo-show')) return;
    e.preventDefault(); statsOpen ? closeStats() : openStats();
  });

