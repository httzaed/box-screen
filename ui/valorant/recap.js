  // ── Récap de fin de match ──
  const recapEl = $('valo-recap');
  let recapSeen = null, recapOpen = false;
  try { recapSeen = localStorage.getItem('valo-recap-seen'); } catch (e) {}
  function fmtDur(s) { if (!s) return ''; const m = Math.round(s / 60); return m + ' min'; }
  function tile(label, value, sub) { const t = el('div', 'vd-tile'); t.append(el('span', '', label), el('b', '', value)); if (sub) t.append(el('em', '', sub)); return t; }
  function fillRecap(r, picked) {
    const me = r.me || {};
    recapEl.dataset.result = r.result || '';
    txt('vr-kicker', [picked ? 'Récap' : 'Fin de match', r.map, r.mode, fmtDur(r.duration_s), picked ? whenFr(r.started_at, true) : ago(r.started_at)].filter(Boolean).join(' · '));
    txt('vr-result', { win: 'Victoire', loss: 'Défaite', draw: 'Égalité' }[r.result] || 'Match');
    txt('vr-score', r.rounds_won != null ? r.rounds_won + '–' + r.rounds_lost : '');
    txt('vr-agent', r.agent || '—');
    fillRR(r);
    recapCur = r; closeRound();
    const note = $('vr-note');
    note.hidden = me.perf == null;
    if (me.perf != null) {
      note.dataset.tier = me.perf >= 750 ? 'top' : me.perf < 380 ? 'low' : '';
      txt('vr-note-n', String(me.perf)); txt('vr-note-g', me.grade || '');
      txt('vr-note-rank', me.perf_rank ? (me.perf_rank === 1 ? '1er' : me.perf_rank + 'e') + ' sur ' + (me.lobby || 10) + ' joueurs' : '');
      const parts = $('vr-parts'); parts.replaceChildren();
      [['combat', 'Kills'], ['degats', 'Dégâts'], ['kast', 'KAST'], ['survie', 'Survie'], ['entrees', 'Entrées'], ['impact', 'Impact'], ['assists', 'Assists']].forEach(([k, label], i) => {
        const v = (me.perf_parts || {})[k]; if (v == null) return;
        const row = el('div', 'p' + (v < 50 ? ' low' : '')); row.style.setProperty('--i', i);
        const bar = el('i'); bar.style.setProperty('--f', Math.min(1, v / 100));
        row.title = label + ' : ' + v + ' (50 = dans la moyenne)';
        row.append(el('span', '', label), bar, el('span', '', String(v))); parts.append(row);
      });
    }
    const kda = $('vr-kda'); kda.replaceChildren(el('b', '', String(me.kills ?? '—')), el('i', '', '/'), el('b', '', String(me.deaths ?? '—')), el('i', '', '/'), el('b', '', String(me.assists ?? '—')), el('small', '', 'K / D / A'));
    const badges = $('vr-badges'); badges.replaceChildren();
    if (me.mvp_match) badges.append(el('span', 'alt', 'MVP du match')); else if (me.mvp_team) badges.append(el('span', 'alt', 'MVP d’équipe'));
    const mu = me.multis || {};
    if (mu.ACE) badges.append(el('span', '', 'Ace' + (mu.ACE > 1 ? ' ×' + mu.ACE : '')));
    if (mu['4K']) badges.append(el('span', '', '4K' + (mu['4K'] > 1 ? ' ×' + mu['4K'] : '')));
    if (mu['3K']) badges.append(el('span', '', '3K' + (mu['3K'] > 1 ? ' ×' + mu['3K'] : '')));
    (me.clutches || []).forEach(c => badges.append(el('span', '', 'Clutch 1v' + c.vs)));
    const tiles = $('vr-tiles'); tiles.replaceChildren(
      tile('ACS', me.acs != null ? String(me.acs) : '—'),
      tile('ADR', me.adr != null ? String(me.adr) : '—', 'dégâts par manche'),
      tile('Headshots', me.hs != null ? me.hs + '%' : '—'),
      tile('First bloods', String(me.fb ?? 0), (me.fd ?? 0) + ' first death' + ((me.fd || 0) > 1 ? 's' : '')),
      tile('Clutchs', String((me.clutches || []).length), (me.clutches || []).map(c => 'M' + c.round + ' 1v' + c.vs).join(' · ') || ' '),
      tile('Meilleure manche', me.best_round ? 'M' + me.best_round.n : '—', me.best_round ? me.best_round.kills + ' kill' + (me.best_round.kills > 1 ? 's' : '') : ' '));
    const wp = $('vr-weapons'); wp.replaceChildren();
    const wmax = Math.max(1, ...(me.weapons || []).map(w => w[1]));
    (me.weapons || []).forEach(([name, n], i) => {
      const row = el('div', 'w'); const bar = el('i'); bar.style.setProperty('--f', n / wmax); row.style.setProperty('--i', i);
      row.append(el('span', '', weaponFr(name)), bar, el('span', '', String(n))); wp.append(row);
    });
    if ((me.weapons || []).length) wp.prepend(el('div', 'vd-eye', 'Kills par arme'));
    const rounds = r.rounds || [];
    const strip = $('vr-strip'); strip.replaceChildren(); strip.style.setProperty('--n', Math.max(rounds.length, 1));
    const cuts = new Set(rcSegs(r).slice(1).map(s => s.a));
    rounds.forEach((x, i) => {
      const d = el('div', 'vr-r ' + (x.win ? 'win' : 'loss') + (cuts.has(i) ? ' half' : '')); d.style.setProperty('--i', i);
      d.title = 'Manche ' + x.n + ' · ' + (x.win ? 'gagnée' : 'perdue') + (x.weapon ? ' · ' + x.weapon : '') + (x.ceremony ? ' · ' + x.ceremony : '');
      const k = el('div', 'k'); for (let j = 0; j < Math.min(5, x.my_kills || 0); j++) k.append(el('i'));
      d.append(el('b', '', { elim: 'E', spike: 'S', defuse: 'D', time: 'T' }[x.kind] || '·'), el('small', '', String(x.n)), k, el('div', 'c', x.ceremony || ''));
      if (x.pl || x.kf) {
        d.tabIndex = 0; d.setAttribute('role', 'button'); d.title += ' · clic : détail';
        d.addEventListener('click', () => rdSel === i ? closeRound() : showRound(i));
        d.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); rdSel === i ? closeRound() : showRound(i); } });
      }
      strip.append(d);
    });
    drawEco(r);
    poulsRecap(r);
    const board = $('vr-board'); board.replaceChildren();
    [['ally', 'Ton équipe', r.rounds_won], ['enemy', 'Adversaires', r.rounds_lost]].forEach(([team, label, score]) => {
      const t = el('div', 'vr-team ' + team); const h = el('h3'); h.append(el('span', '', label), el('span', '', score != null ? String(score) : '')); t.append(h);
      const head = el('div', 'vr-row head'); ['Agent', 'Rang', 'K / D / A', 'ACS', 'ADR', 'HS', 'FB / FD', 'Note'].forEach(c => head.append(el('span', '', c))); t.append(head);
      (r.players || []).filter(p => p.team === team).forEach((p, i) => {
        const row = el('div', 'vr-row' + (p.self ? ' me' : p.party ? ' mate' : '')); row.style.setProperty('--i', i + (team === 'enemy' ? 5 : 0));
        const who = el('span');
        const ico = agentIcon(p.agent); if (ico) who.append(ico);
        who.append(p.agent || '—');
        if (p.group) { const g = el('i', 'grp', 'G' + p.group); g.title = p.self || p.party ? 'Ton groupe' : 'Joueurs en groupe'; who.append(g); }
        const spk = [p.plants ? '▲' + p.plants : '', p.defuses ? '▼' + p.defuses : ''].filter(Boolean).join(' ');
        if (spk) { const sp = el('small', 'sp', spk); sp.title = 'Spike : posé ' + (p.plants || 0) + ' fois, désamorcé ' + (p.defuses || 0) + ' fois'; who.append(sp); }
        if (p.name) who.append(el('small', '', p.name));
        if (p.mvp_match) who.append(el('em', '', 'MVP')); else if (p.mvp_team) who.append(el('em', '', 'MVP éq.'));
        const rk = el('span', 'rk', p.rank || '—'); if (p.rank_color) rk.style.color = p.rank_color;
        row.title = [p.agent + (p.name ? ' (' + p.name + ')' : ''), p.rank || '', p.dmg != null ? p.dmg.toLocaleString('fr-FR') + ' dégâts' : '', p.kast != null ? 'KAST ' + p.kast + '%' : '',
          'First bloods ' + (p.fb ?? 0) + ' · first deaths ' + (p.fd ?? 0),
          p.plants ? 'Spike posé ×' + p.plants : '', p.defuses ? 'Spike désamorcé ×' + p.defuses : ''].filter(Boolean).join(' · ');
        row.append(who, rk, el('span', '', [p.kills, p.deaths, p.assists].map(x => x ?? '—').join(' / ')), el('span', '', p.acs != null ? String(p.acs) : '—'),
          el('span', '', p.adr != null ? String(p.adr) : '—'), el('span', '', p.hs != null ? p.hs + '%' : '—'), el('span', '', (p.fb ?? 0) + ' / ' + (p.fd ?? '—')));
        const nt = el('span', '', p.perf != null ? String(p.perf) : '—');
        if (p.grade) nt.append(el('b', 'g' + (p.perf >= 750 ? ' top' : p.perf < 380 ? ' low' : ''), p.grade));
        if (p.perf_rank) nt.title = (p.perf_rank === 1 ? '1er' : p.perf_rank + 'e') + ' du lobby';
        row.append(nt);
        t.append(row);
      });
      board.append(t);
    });
  }
  // Ton cœur pendant le match (pouls.py, lu par la caméra) : sous chaque manche, ton pouls le plus haut,
  // d'autant plus coloré qu'il monte au-dessus de ton repos. Rien sans mesure (regard éteint, réglage à non).
  function poulsRecap(r) {
    const strip = $('vr-strip'), eye = $('vr-rounds-h');
    strip.querySelectorAll('.hb').forEach(e => e.remove());
    eye.querySelectorAll('.hb').forEach(e => e.remove());
    if (!r || !r.match_id) return;
    fetch('/api/pouls?match=' + encodeURIComponent(r.match_id)).then(x => x.json()).then(d => {
      const m = d && d.match;
      if (recapCur !== r || !m || !m.manches) return;
      (r.rounds || []).forEach((x, i) => {
        const v = m.manches[String(x.n)], tuile = strip.children[i];
        if (!v || !tuile) return;
        const h = el('em', 'hb', '\u2665' + v.max);
        h.style.setProperty('--f', Math.max(0, Math.min(1, (v.max - m.repos) / 40)));
        h.title = 'Manche ' + x.n + ' · ton cœur : ' + v.moy + ' en moyenne, ' + v.max + ' au plus haut (repos ' + m.repos + ')';
        tuile.append(h);
      });
      const resume = el('span', 'hb', '\u2665 repos ' + m.repos + ' · moyenne ' + m.moy + ' · plus haut ' + m.max
        + (m.pic ? ' (M' + m.pic.manche + ')' : ''));
      resume.title = 'Ton pouls lu par la caméra, une estimation à quelques battements près';
      eye.append(resume);
    }).catch(() => {});
  }
  // RR du match : arrive quelques secondes après le récap (lu chez Riot), on le pose sans tout redessiner
  let recapCur = null, rdSel = null;
  function fillRR(r) {
    const box = $('vr-rr'), rr = r && r.rr;
    box.hidden = !rr || rr.earned == null;
    if (box.hidden) return;
    const n = rr.earned;
    box.classList.toggle('neg', n < 0); box.classList.toggle('down', rr.move === 'down');
    txt('vr-rr-n', (n > 0 ? '+' : n < 0 ? '−' : '±') + Math.abs(n));
    const sub = $('vr-rr-sub'); sub.replaceChildren(document.createTextNode((rr.tier || '') + (rr.after != null ? ' · ' + rr.after + ' RR' : '')));
    if (rr.move) sub.append(el('em', '', rr.move === 'up' ? 'Promu' : 'Rétrogradé'));
    box.title = 'RR avant : ' + (rr.before ?? '—') + (rr.tier_before && rr.move ? ' (' + rr.tier_before + ')' : '') + (rr.afk ? ' · pénalité AFK ' + rr.afk : '');
  }
  const mss = ms => { const t = Math.max(0, Math.round((ms || 0) / 1000)); return Math.floor(t / 60) + ':' + String(t % 60).padStart(2, '0'); };
  const armorFr = a => /heavy/i.test(a || '') ? 'Lourd' : /light/i.test(a || '') ? 'Léger' : /regen/i.test(a || '') ? 'Régén' : (a ? a : '—');
  const weaponFr = w => !w ? '—' : /^melee$/i.test(w) ? 'Couteau' : w;
  function showRound(i) {
    const r = recapCur, x = r && (r.rounds || [])[i];
    if (!x) return;
    rdSel = i;
    document.querySelectorAll('#vr-strip .vr-r').forEach((d, j) => d.classList.toggle('sel', j === i));
    const P = r.players || [];
    const nameOf = j => { const p = P[j]; return p ? (p.agent || '—') + (p.self ? ' (toi)' : '') : '—'; };
    const box = $('vr-rd'); box.replaceChildren();
    const head = el('div', 'vr-rd-head');
    head.append(el('b', x.win ? 'win' : 'loss', 'Manche ' + x.n + ' · ' + (x.win ? 'gagnée' : 'perdue')));
    const end = { elim: 'Élimination', spike: 'Spike explosé', defuse: 'Spike désamorcé', time: 'Temps écoulé' }[x.kind] || '';
    const bits = [end, x.ceremony];
    if (x.plant) bits.push('spike posé' + (x.plant.site ? ' en ' + x.plant.site : '') + ' par ' + nameOf(x.plant.p) + (x.plant.t != null ? ' à ' + mss(x.plant.t) : ''));
    if (x.defuse) bits.push('désamorcé par ' + nameOf(x.defuse.p) + (x.defuse.t != null ? ' à ' + mss(x.defuse.t) : ''));
    head.append(el('span', '', bits.filter(Boolean).join(' · ')));
    const back = el('button', 'vd-btn', 'Économie'); back.type = 'button'; back.title = 'Revenir à la courbe d’économie (Échap)';
    back.addEventListener('click', closeRound); head.append(back);
    const cols = el('div', 'vr-rd-cols');
    // Équipement de chaque joueur
    const left = el('div', 'vr-rd-col');
    [['ally', 'Ton équipe'], ['enemy', 'Adversaires']].forEach(([team, label]) => {
      left.append(el('h4', team, label));
      const hd = el('div', 'vr-ld head'); ['Agent', 'Arme', 'Bouclier', 'Valeur', 'Dégâts'].forEach(c => hd.append(el('span', '', c))); left.append(hd);
      P.forEach((p, j) => {
        if (p.team !== team) return;
        const q = (x.pl || [])[j] || {};
        const row = el('div', 'vr-ld' + (p.self ? ' me' : '') + (q.dead ? ' dead' : ''));
        const who = el('span'); const ico = agentIcon(p.agent); if (ico) who.append(ico); who.append(p.agent || '—');
        if (q.k) { const kd = el('span', 'kd'); for (let n = 0; n < Math.min(5, q.k); n++) kd.append(el('i')); who.append(kd); }
        row.title = (p.agent || '') + (q.k ? ' · ' + q.k + ' kill' + (q.k > 1 ? 's' : '') : '') + (q.dead ? ' · mort' : ' · en vie') + (q.rem != null ? ' · ' + q.rem.toLocaleString('fr-FR') + ' crédits restants' : '');
        row.append(who, el('span', '', weaponFr(q.w)), el('span', '', armorFr(q.ar)),
          el('span', '', q.val != null ? q.val.toLocaleString('fr-FR') : '—'), el('span', '', q.dmg != null ? String(q.dmg) : '—'));
        left.append(row);
      });
    });
    // Fil des kills
    const right = el('div', 'vr-rd-col');
    right.append(el('h4', '', 'Kills'));
    const feed = x.kf || [];
    if (!feed.length) right.append(el('div', 'vr-more', 'Aucun kill sur cette manche.'));
    const side = j => (P[j] || {}).team || '';
    const MAX = 13;
    feed.slice(0, MAX).forEach(f => {
      const row = el('div', 'vr-kf' + (f.k == null ? ' sys' : ''));
      const k = el('span', side(f.k) + ((P[f.k] || {}).self ? ' me' : ''), f.k != null ? (P[f.k] || {}).agent || '—' : '');
      if (f.a && f.a.length) k.append(el('small', '', '+' + f.a.map(a => (P[a] || {}).agent || '').filter(Boolean).join(', ')));
      const v = el('span', side(f.v) + ((P[f.v] || {}).self ? ' me' : ''), (P[f.v] || {}).agent || '—');
      row.title = (f.k != null ? nameOf(f.k) + ' tue ' : '') + nameOf(f.v) + ' · ' + weaponFr(f.w) + ' · ' + mss(f.t) + (f.tk ? ' · tir allié' : '');
      row.append(el('span', 't', mss(f.t)), k, el('span', 'w', f.k == null ? (f.w === 'Chute' ? 'chute' : 'spike') : weaponFr(f.w) + (f.tk ? ' (allié)' : '')), v);
      right.append(row);
    });
    if (feed.length > MAX) right.append(el('div', 'vr-more', '+ ' + (feed.length - MAX) + ' autres'));
    cols.append(left, right);
    box.append(head, cols);
    $('vr-eco-eye').hidden = true; $('vr-eco-box').hidden = true; box.hidden = false;
  }
  function closeRound() {
    rdSel = null;
    document.querySelectorAll('#vr-strip .vr-r.sel').forEach(d => d.classList.remove('sel'));
    const box = $('vr-rd'); if (box) { box.hidden = true; box.replaceChildren(); }
    if ($('vr-eco-eye')) { $('vr-eco-eye').hidden = false; $('vr-eco-box').hidden = false; }
  }
  window.addEventListener('keydown', e => {
    if (!recapOpen || e.ctrlKey || e.altKey || e.metaKey) return;
    if (e.target.closest('input, select, textarea, [contenteditable]')) return;
    if (recapEl.dataset.view === 'pick') return;
    const n = ((recapCur || {}).rounds || []).length;
    if (!n || !((recapCur.rounds[0] || {}).pl)) return;
    if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
      e.preventDefault();
      const d = e.key === 'ArrowRight' ? 1 : -1;
      showRound(rdSel == null ? (d > 0 ? 0 : n - 1) : (rdSel + d + n) % n);
    } else if (e.key === 'Escape' && rdSel != null) { e.preventDefault(); closeRound(); }
  });
