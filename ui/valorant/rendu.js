  // ── Rendu ──
  function ago(iso) {
    const t = Date.parse(iso); if (!t) return '';
    const m = Math.round((Date.now() - t) / 60000);
    if (m < 1) return 'à l’instant';
    if (m < 60) return 'il y a ' + m + ' min';
    const h = Math.round(m / 60);
    if (h < 24) return 'il y a ' + h + ' h';
    return new Date(t).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' });
  }

  function renderRank(v) {
    const r = v.rank;
    const tid = r && r.tier_id != null ? +r.tier_id : null;
    const color = (r && r.color) || '#8a8f99';
    dash.style.setProperty('--tier', color);
    dash.style.setProperty('--peak', (r && r.peak_color) || color);
    txt('vd-tier', r ? r.tier : 'Rang inconnu');
    const div = tid >= 3 && tid <= 26 ? (tid - 3) % 3 + 1 : 0;
    txt('vd-div', div ? String(div) : (tid === 27 ? 'R' : ''));
    [1, 2, 3].forEach(i => $('vd-dv' + i).classList.toggle('on', i <= div));
    // Emblème dessiné exprès pour l'Or (Or 1 à 3) ; les autres rangs gardent le losange
    dash.querySelector('.vd-emblem').classList.toggle('gold', tid >= 12 && tid <= 14);
    [1, 2, 3].forEach(i => $('vd-gdv' + i).classList.toggle('on', i <= div));
    const rr = r && r.rr != null ? +r.rr : null;
    countTo($('vd-rr'), rr, 0);
    const on = rr == null ? 0 : Math.round(Math.max(0, Math.min(100, rr)) / 5);
    seg.querySelectorAll('i').forEach((s, i) => s.classList.toggle('on', i < on));
    const d = $('vd-delta');
    if (r && r.last_change) { d.textContent = (r.last_change > 0 ? '▲ +' : '▼ ') + r.last_change; d.className = 'vd-delta ' + (r.last_change > 0 ? 'up' : 'down'); d.title = 'Dernier match classé'; }
    else { d.textContent = ''; d.className = 'vd-delta'; }
    const elo = r && r.elo != null ? +r.elo : (tid >= 3 && rr != null ? (tid - 3) * 100 + rr : null);
    countTo($('vd-elo'), elo, 0);
    if (tid != null && tid >= 3 && tid < 27 && rr != null) txt('vd-next', (100 - rr) + ' RR → ' + tierName(tid + 1));
    else if (tid === 27) txt('vd-next', r.leaderboard ? 'Top ' + r.leaderboard : 'Sommet');
    else txt('vd-next', '—');
    txt('vd-peak', r && r.peak_tier ? r.peak_tier + (r.peak_season ? ' · ' + r.peak_season : '') : '—');
    if (r && r.peak_tier_id && elo != null) {
      const gap = (+r.peak_tier_id - 3) * 100 - elo;
      txt('vd-gap', gap > 0 ? gap + ' RR' : 'Peak atteint');
    } else txt('vd-gap', '—');
    const pk = r && r.peak_tier_id != null ? +r.peak_tier_id : null;
    for (let t = 3; t <= 27; t++) {
      cells[t].classList.toggle('done', tid != null && t < tid);
      cells[t].classList.toggle('cur', t === tid);
      cells[t].classList.toggle('pk', t === pk);
    }
    Object.keys(labels).forEach(i => labels[i].classList.toggle('here', tid != null && (tid === 27 ? +i === 8 : Math.floor((tid - 3) / 3) === +i)));
    txt('vd-rank-src', r && r.source === 'local' ? 'Vu dans le client · RR avec HenrikDev' : (r ? '' : (v.configured ? 'Chargement…' : 'Clé HenrikDev manquante')));
  }

  function renderLive(v) {
    const live = v.live || {}, acc = v.account || {}, ms = v.matches || [];
    const running = !!live.running;
    const st = !running ? 'OFF' : (live.state === 'INGAME' || live.state === 'PREGAME' ? live.state : 'MENUS');
    const box = $('vd-live'); box.dataset.state = st;
    const chip = { OFF: 'Jeu fermé', MENUS: 'Menu', PREGAME: 'Sélection d’agent', INGAME: 'En partie' }[st];
    txt('vd-live-chip', chip); txt('vd-state', chip);
    $('vd-state').classList.toggle('menu', st === 'MENUS' || st === 'OFF');
    const party = live.party_size > 1 ? 'Groupe de ' + live.party_size : (live.party_size === 1 ? 'Solo' : '—');
    const mode = live.mode || '';
    const hasScore = st === 'INGAME' && live.score_ally != null;
    let title, kicker = '', sub = '';
    if (st === 'OFF') { title = 'Jeu fermé'; sub = 'Le direct s’active quand Valorant est lancé.'; }
    else if (st === 'MENUS') {
      title = 'Dans les menus'; kicker = [party !== '—' ? party : '', mode].filter(Boolean).join(' · ');
      const m = ms[0];
      if (m) sub = 'Dernier match : ' + ({ win: 'victoire', loss: 'défaite', draw: 'égalité' }[m.result] || 'résultat inconnu') +
        (m.rounds_won != null ? ' ' + m.rounds_won + '-' + m.rounds_lost : '') + (m.agent ? ' avec ' + m.agent : '') + (m.map ? ' sur ' + m.map : '') + ' · ' + ago(m.started_at);
    } else if (st === 'PREGAME') { title = live.map || 'Sélection d’agent'; kicker = ['Sélection d’agent', mode].filter(Boolean).join(' · '); sub = 'Choisis ton agent.'; }
    else { title = live.map || 'En partie'; kicker = [mode, party !== '—' ? party : ''].filter(Boolean).join(' · '); sub = !hasScore ? 'Score indisponible pour ce mode.' : live.custom ? 'Partie perso jouée comme une compétition. Elle ne compte nulle part.' : ''; }
    txt('vd-live-title', title); txt('vd-live-kicker', kicker); txt('vd-live-sub', sub);
    const ghost = (st === 'INGAME' || st === 'PREGAME') && live.map ? live.map : (acc.name || 'Valorant');
    txt('vd-ghost', (ghost + ' ').repeat(6));
    $('vd-score').hidden = !hasScore; $('vd-pips').hidden = !hasScore; $('vd-scanbars').hidden = st !== 'PREGAME';
    if (hasScore) {
      const a = +live.score_ally, e = +live.score_enemy;
      [['vd-ally', a], ['vd-enemy', e]].forEach(([id, val]) => {
        const n = $(id);
        if (prev[id] != null && prev[id] !== val) { n.classList.remove('kick'); void n.offsetWidth; n.classList.add('kick'); }
        prev[id] = val; n.textContent = pad2(val);
      });
      const target = roundsToWin(live.queue_id);
      $('vd-pips').hidden = !target;
      const n = Math.max(target || 0, a, e);
      [['vd-pips-a', a], ['vd-pips-e', e]].forEach(([id, val]) => {
        const row = $(id); row.style.setProperty('--n', n);
        if (row.children.length !== n) { row.replaceChildren(); for (let i = 0; i < n; i++) row.append(el('i')); }
        [...row.children].forEach((p, i) => p.classList.toggle('on', i < val));
      });
      txt('vd-m-round', String(a + e + 1));
    } else { prev = {}; txt('vd-m-round', '—'); }
    txt('vd-m-map', (st === 'INGAME' || st === 'PREGAME') && live.map ? live.map : '—');
    txt('vd-m-mode', mode || '—');
    txt('vd-m-party', party);
    renderAgent(live, st);
    renderChips(live, st, hasScore);
    renderRoster(live, st);
    renderHome(st);
  }

  // ── Badges (côté, chrono, verrous adverses, classée) et équipes ──
  const SIDE = { attack: ['Attaque', 'atk'], defense: ['Défense', 'def'] };
  function currentSide(live, st) {
    let side = live.side || '';
    if (!side || st !== 'INGAME' || live.score_ally == null) return side;
    const q = String(live.queue_id || '').toLowerCase();
    if (!['competitive', 'unrated', 'premier'].includes(q)) return side;
    const n = live.score_ally + live.score_enemy + 1;        // manche en cours
    const swapped = n > 24 ? (n - 25) % 2 === 1 : n > 12;
    return swapped ? (side === 'attack' ? 'defense' : 'attack') : side;
  }
  window.valoCurrentSide = currentSide;                      // lu par le panneau « Où je meurs » (bloc Deathmap)
  function renderChips(live, st, hasScore) {
    const box = $('vd-chips');
    const items = [];
    const side = currentSide(live, st);
    if ((st === 'PREGAME' || st === 'INGAME') && SIDE[side]) items.push([SIDE[side][0], SIDE[side][1]]);
    if (st === 'PREGAME' && live.phase_end) items.push(['', 'timer']);
    if (st === 'PREGAME' && live.enemy_locks != null) items.push(['Adversaires verrouillés ' + live.enemy_locks + '/' + (live.enemy_size || 5), '']);
    if ((st === 'PREGAME' || st === 'INGAME') && live.ranked != null) items.push([live.ranked ? 'Classée' : 'Non classée', '']);
    const key = items.map(x => x.join(':')).join('|');
    if (box.dataset.key !== key) {
      box.dataset.key = key; box.replaceChildren();
      items.forEach(([t, c]) => { const e = el('span', c, t); if (c === 'timer') e.id = 'vd-timer'; box.append(e); });
    }
    box.dataset.end = live.phase_end || '';
    tickTimer();
  }
  function tickTimer() {
    const t = $('vd-timer'); if (!t) return;
    const end = +$('vd-chips').dataset.end;
    const left = Math.max(0, Math.round(end - Date.now() / 1000));
    t.textContent = left + ' s';
    t.classList.toggle('low', left <= 10);
  }
  setInterval(tickTimer, 250);
  function slot(p, i) {
    const cls = 'vd-slot ' + (p.state === 'locked' ? 'locked' : p.state === 'selected' ? 'selected' : (p.agent ? '' : 'empty')) + (p.self ? ' me' : p.party ? ' mate' : '');
    const s = el('div', cls); s.style.setProperty('--i', i);
    const ico = p.agent ? agentIcon(p.agent) : null;
    const txtBox = el('div');
    txtBox.append(el('b', '', p.agent || '…'),
      el('small', '', p.level != null ? 'Niv. ' + p.level : (p.state === 'locked' ? 'Verrouillé' : p.state === 'selected' ? 'Survole' : 'En attente')));
    if (ico) s.append(ico);
    s.append(txtBox);
    s.title = [p.agent || 'Pas encore choisi', p.state === 'locked' ? 'verrouillé' : p.state === 'selected' ? 'survolé' : ''].filter(Boolean).join(' · ');
    return s;
  }
  function renderRoster(live, st) {
    const box = $('vd-roster'), panel = $('vd-live');
    let rows = [];
    if (st === 'PREGAME' && (live.team || []).length) rows = [['Ton équipe', 'ally', live.team]];
    else if (st === 'INGAME' && (live.players || []).length) {
      rows = [['Alliés', 'ally', live.players.filter(p => p.team === 'ally')], ['Adversaires', 'enemy', live.players.filter(p => p.team === 'enemy')]];
    }
    const party = (live.party || []);
    const key = st + JSON.stringify(rows) + (st === 'MENUS' ? JSON.stringify(party) : '');
    if (box.dataset.key === key) return;
    const first = !box.dataset.key || box.dataset.key.slice(0, 5) !== key.slice(0, 5);
    box.dataset.key = key; box.replaceChildren();
    if (rows.length) {
      rows.forEach(([label, cls, list]) => {
        const r = el('div', 'row ' + cls);
        r.append(el('span', 'lbl', label));
        list.slice(0, 5).forEach((p, i) => r.append(slot(p, i)));
        box.append(r);
      });
    } else if (st === 'MENUS' && party.length > 1) {
      const wrap = el('div', 'vd-party');
      party.forEach(p => {
        const d = el('div', 'p' + (p.self ? ' me' : '')); d.style.setProperty('--c', p.color || '#8a8f99');
        const t = el('div'); t.append(el('b', '', (p.name || 'Joueur') + (p.tag ? ' #' + p.tag : '')), el('small', '', [p.tier, p.level ? 'Niv. ' + p.level : ''].filter(Boolean).join(' · ')));
        const ic = el('i'); ic.setAttribute('aria-hidden', 'true');
        d.append(ic, t); wrap.append(d);
      });
      const r = el('div'); r.append(el('span', 'lbl', 'Ton groupe'), wrap); box.append(r);
    }
    panel.classList.toggle('has-roster', rows.length > 0);
    if (first) { box.classList.remove('pop'); void box.offsetWidth; box.classList.add('pop'); }
  }

