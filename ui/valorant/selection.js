  // ── Écran de sélection d'agent : s'ouvre tout seul pendant la sélection (Échap pour basculer avec le dashboard) ──
  const selEl = $('valo-select');
  let selOpen = false, selHidden = false, selTotal = 0;
  const selKeys = {};
  const ROLES = ['Duelliste', 'Contrôleur', 'Initiateur', 'Sentinelle'];
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
  const plural = (n, w) => n + ' ' + w + (n > 1 ? 's' : '');
  const changed = (k, val) => { const j = JSON.stringify(val); if (selKeys[k] === j) return false; selKeys[k] = j; return true; };
  function roleCount(team, roleOf) {
    const c = {}; team.filter(t => t.agent).forEach(t => { const r = roleOf[t.agent]; if (r) c[r] = (c[r] || 0) + 1; });
    return c;
  }
  function selTips(L, s) {
    const tips = [], roleOf = s.role_of || {}, me = L.agent || '', team = L.team || [];
    const picked = team.filter(t => t.agent), count = roleCount(team, roleOf), myRole = roleOf[me];
    const here = s.agents || [], all = s.agents_all || [];
    // Compo de l'équipe
    if (picked.length >= 2) {
      const missing = ROLES.filter(r => !count[r]);
      const r = missing.includes('Contrôleur') ? 'Contrôleur' : missing[0];
      if (r && myRole !== r) {
        const a = here.find(x => x.role === r && x.games >= 2 && x.winrate >= 50) || all.find(x => x.role === r && x.games >= 3 && x.winrate >= 50);
        tips.push(['Compo', a ? `Personne en <b>${esc(r)}</b>. ${esc(a.name)} te réussit${here.includes(a) ? ' ici' : ''} : ${a.winrate} % sur ${plural(a.games, 'match')}.`
          : `Personne en <b>${esc(r)}</b> dans l’équipe pour l’instant.`, 'bad']);
      }
      if (myRole === 'Duelliste' && (count.Duelliste || 0) >= 3) tips.push(['Compo', `Déjà <b>${count.Duelliste} duellistes</b>. Un autre rôle aiderait l’équipe.`, 'bad']);
    }
    // Ton agent sur cette map
    const mine = me ? here.find(x => x.name === me) : null;
    if (mine && mine.games >= 3 && mine.winrate < 40) tips.push(['Ton choix', `Avec ${esc(me)} ici : <b>${mine.wins} sur ${mine.games}</b>. Un autre choix ?`, 'bad']);
    else if (mine && mine.games >= 3 && mine.winrate >= 60) tips.push(['Ton choix', `Bon choix : ${esc(me)} ici, <b>${mine.wins} sur ${mine.games}</b>.`, 'good']);
    const best = here.find(x => x.games >= 3 && x.winrate >= 55);
    if (best && best.name !== me) tips.push(['Ton meilleur', `Ton meilleur agent ici : <b>${esc(best.name)}</b>, ${best.winrate} % sur ${plural(best.games, 'match')}.`, 'good']);
    // La map
    const ov = (s.overall || {}).winrate;
    if (s.games >= 3 && ov != null) {
      const d = s.winrate - ov;
      if (d >= 8) tips.push(['Ta map', `Une de tes meilleures maps : <b>${s.winrate} %</b> (ta moyenne : ${ov} %). Joue ton jeu.`, 'good']);
      else if (d <= -8) tips.push(['Ta map', `Map compliquée pour toi : <b>${s.winrate} %</b> sur ${s.games} matchs (ta moyenne : ${ov} %). Joue simple, avec l’équipe.`, 'bad']);
      else tips.push(['Ta map', `Map dans ta moyenne : <b>${s.winrate} %</b> sur ${s.games} matchs.`, '']);
    } else if (s.games > 0) tips.push(['Ta map', `Seulement ${plural(s.games, 'match')} ici en ${esc(s.scope.toLowerCase())} : pas encore de tendance.`, '']);
    else tips.push(['Ta map', `Aucun match ici en ${esc(s.scope.toLowerCase())} dans ton historique.`, '']);
    // Côté de départ
    const sd = s.sides || {};
    if ((L.side === 'attack' || L.side === 'defense') && sd.atk != null && sd.def != null && sd.atk_rounds + sd.def_rounds >= 40) {
      const startAtk = L.side === 'attack', first = startAtk ? sd.atk : sd.def, second = startAtk ? sd.def : sd.atk;
      tips.push(['Côté', `Tu commences en <b>${startAtk ? 'attaque' : 'défense'}</b>. Ici tu gagnes ${sd.atk} % de tes manches en attaque, ${sd.def} % en défense.`
        + (second - first >= 8 ? ' Ta meilleure moitié vient après la mi-temps.' : first - second >= 8 ? ' Tu démarres sur ton point fort : prends de l’avance.' : ''), first < second - 7 ? 'bad' : '']);
    }
    // Ta forme
    const f = s.form || {};
    if (f.streak >= 3 && f.streak_kind === 'D') tips.push(['Forme', `<b>${f.streak} défaites d’affilée</b>. Respire avant de verrouiller, et parle à ton équipe.`, 'bad']);
    else if (f.streak >= 3 && f.streak_kind === 'V') tips.push(['Forme', `<b>${f.streak} victoires d’affilée</b>. Garde le même rythme.`, 'good']);
    return tips.slice(0, 5);
  }
  // Héros « ton agent » partagé par la sélection (vx) et la partie (vi)
  const agSlug = {}, heroKeys = { vx: {}, vi: {} };
  function heroFit(p) {
    const pre = $(p + '-art'), frame = pre.parentElement, foot = $(p + '-hero').querySelector('.vs-hero-foot');
    frame.classList.remove('short'); frame.style.paddingBottom = '';
    if (pre.hidden || !pre.textContent || !frame.clientHeight) return;
    const W = frame.clientWidth, H = frame.clientHeight;
    if (fitBox(pre, W, H) < H * 0.74) {
      const fh = Math.max(0, foot.offsetHeight - 30);
      frame.classList.add('short'); frame.style.paddingBottom = fh + 'px';
      fitBox(pre, W, H - fh);
    }
  }
  const fitSel = () => heroFit('vx');
  async function heroAgent(p, me, st, stateLabel, s) {
    const hero = $(p + '-hero');
    hero.dataset.state = st; hero.classList.toggle('empty', !me);
    txt(p + '-name', me || 'Survole un agent');
    txt(p + '-ghost', me ? (me + ' · ').repeat(12) : '');
    txt(p + '-state', stateLabel);
    const role = me ? (s.role_of || {})[me] || '' : '';
    txt(p + '-role', me ? [role, s.map ? 'sur ' + s.map : ''].filter(Boolean).join(' · ') : 'Tes stats s’affichent dès que tu survoles un agent');
    const key = JSON.stringify([me, s.map, s.games]);
    if (heroKeys[p].me !== key) {
      heroKeys[p].me = key;
      const dl = $(p + '-me-stats'); dl.replaceChildren();
      const all = me ? (s.agents_all || []).find(x => x.name === me) : null, here = me ? (s.agents || []).find(x => x.name === me) : null;
      if (me) {
        const cell = (k, val, lo, i) => { const c = el('div', lo ? 'hot' : ''); c.style.setProperty('--i', i); c.append(T('dt', '', k), el('dd', '', String(val))); dl.append(c); };
        cell('Partout', all ? all.winrate + '%' : '—', all && all.winrate < 50, 0);
        cell('Ici', here ? here.winrate + '%' : '—', here && here.winrate < 50, 1);
        cell('K/D ici', here ? fr(here.kd) : '—', here && here.kd < 1, 2);
        cell('ACS ici', here ? here.acs : '—', false, 3);
      }
      txt(p + '-me-sub', !me ? '' : [all ? plural(all.games, 'match') + ' avec ' + me + ' · K/D ' + fr(all.kd) : 'jamais joué',
        here ? here.wins + ' V · ' + here.losses + ' D sur ' + s.map : 'jamais joué sur ' + s.map].join(' · '));
    }
    const slug = me ? agentSlug(me) : '';
    if (slug === agSlug[p]) return;
    agSlug[p] = slug;
    const pre = $(p + '-art'), img = $(p + '-img');
    if (!slug) { pre.textContent = ''; pre.hidden = true; img.hidden = true; $(p + '-q').hidden = false; hero.classList.add('no-art'); return; }
    const text = await loadArt(slug);
    const hasImg = !text && await loadImg(slug);
    if (agSlug[p] !== slug) return;
    pre.textContent = text || ''; pre.hidden = !text;
    img.hidden = !hasImg; if (hasImg) img.src = '/agents/' + slug + '.img';
    $(p + '-q').hidden = !!(text || hasImg);
    hero.classList.toggle('no-art', !text && !hasImg);
    hero.classList.remove('reveal'); void hero.offsetWidth; hero.classList.add('reveal');
    requestAnimationFrame(() => heroFit(p));
  }
  function selAgent(L, s) {
    const me = L.agent || '', st = me ? (L.agent_state || 'selected') : '';
    return heroAgent('vx', me, st, { selected: 'En sélection', locked: 'Verrouillé' }[st] || 'Ton agent', s);
  }
  function fillSelect(v) {
    const L = v.live || {}, s = v.select || { map: L.map || '', scope: '', agents: [], agents_all: [], role_of: {}, games: 0, overall: {}, sides: {}, recent: [], form: {} };
    const map = L.map || s.map || 'Sélection';
    txt('vx-map', map);
    txt('vx-kicker', ['Sélection d’agent', L.mode].filter(Boolean).join(' · '));
    txt('vx-tip', s.tip || '');
    const side = $('vx-side'); side.hidden = !(L.side === 'attack' || L.side === 'defense');
    side.classList.toggle('atk', L.side === 'attack'); txt('vx-side-b', L.side === 'attack' ? 'Attaque' : 'Défense');
    txt('vx-enemy', (L.enemy_locks ?? '—') + ' / ' + (L.enemy_size || 5));
    // Chiffres clés sur la map
    const sd = s.sides || {}, ov = (s.overall || {}).winrate;
    if (changed('kpis', [s.map, s.games, s.winrate, sd, ov])) {
      const g = $('vx-kpis'); g.replaceChildren();
      const wr = el('div', 'wr'); const ring = el('i', 'vs-ring'); ring.style.setProperty('--p', s.winrate || 0);
      const wt = el('div'); wt.append(T('span', '', 'Victoires ici'), el('b', s.winrate != null && s.winrate < 50 ? 'hot' : '', s.games ? s.winrate + '%' : '—'),
        T('em', '', s.games ? s.wins + ' V · ' + s.losses + ' D' : 'jamais joué ici'));
      wr.append(ring, wt); g.append(wr);
      [['Matchs ici', s.games, s.scope ? s.scope.toLowerCase() : ''], ['K/D', s.kd != null ? fr(s.kd) : '—', '', s.kd != null && s.kd < 1], ['ACS', s.acs ?? '—'],
       ['Classement', s.map_rank ? s.map_rank + (s.map_rank === 1 ? 're' : 'e') : '—', s.maps_ranked ? 'sur ' + s.maps_ranked + ' maps' : ''],
       ['Attaque', sd.atk != null ? sd.atk + '%' : '—', sd.atk_rounds ? sd.atk_rounds + ' manches' : '', sd.atk != null && sd.atk < 50],
       ['Défense', sd.def != null ? sd.def + '%' : '—', sd.def_rounds ? sd.def_rounds + ' manches' : '', sd.def != null && sd.def < 50],
       ['Manches', s.games ? sgn(s.rounds_diff || 0) : '—', 'gagnées − perdues', (s.rounds_diff || 0) < 0],
       ['Ta moyenne', ov != null ? ov + '%' : '—', 'toutes maps']]
        .forEach(([k, val, sub, hot], i) => { const c = el('div', hot ? 'hot' : ''); c.style.setProperty('--i', i + 1); c.append(T('span', '', k), el('b', '', String(val))); if (sub) c.append(T('em', '', sub)); g.append(c); });
    }
    selAgent(L, s);
    // Ton équipe
    const roleOf = s.role_of || {}, team = L.team || [];
    if (changed('team', team)) {
      const ol = $('vx-slots'); ol.replaceChildren();
      team.slice(0, 5).forEach((t, i) => {
        const li = el('li', 'vx-slot ' + (t.agent ? (t.state === 'locked' ? 'locked' : 'selected') : 'none') + (t.self ? ' me' : ''));
        li.style.setProperty('--i', i);
        const ic = el('span', 'ic'); const ico = t.agent ? agentIcon(t.agent) : null; if (ico) ic.append(ico);
        const nm = el('span', 'nm'); const b = el('b', '', t.agent || 'Pas encore choisi');
        if (t.self) b.append(T('span', 'tag', 'Toi')); else if (t.party) b.append(T('span', 'tag pa', 'Groupe'));
        nm.append(b, T('span', '', t.agent ? roleOf[t.agent] || '' : ''));
        li.append(ic, nm, T('span', 'st', t.agent ? (t.state === 'locked' ? 'Verrouillé' : 'En sélection') : 'Attente'));
        ol.append(li);
      });
      if (!team.length) ol.append(T('li', 'vs-na', 'Ton équipe apparaît ici dès que la sélection commence'));
      const picked = team.filter(t => t.agent).length, cnt = roleCount(team, roleOf);
      txt('vx-team-src', picked + ' / ' + (team.length || 5) + ' choisis');
      const cv = $('vx-cover'); cv.replaceChildren();
      ROLES.forEach((r, i) => {
        const n = cnt[r] || 0, c = el('div', picked >= 2 && !n ? 'miss' : (r === 'Duelliste' && n >= 3 ? 'many' : ''));
        c.style.setProperty('--i', i); c.title = n ? plural(n, r.toLowerCase()) : 'Personne en ' + r.toLowerCase();
        c.append(T('span', '', r), el('b', '', n ? String(n) : '0')); cv.append(c);
      });
    }
    // Tes meilleurs agents ici
    const missing = team.filter(t => t.agent).length >= 2 ? ROLES.filter(r => !roleCount(team, roleOf)[r]) : [];
    if (changed('best', [s.map, s.agents, L.agent, missing])) {
      let list = (s.agents || []).slice(0, 5), title = 'Tes meilleurs agents sur ' + map;
      txt('vx-best-src', 'victoires · ' + (s.scope || '').toLowerCase());
      if (!list.length) { list = (s.agents_all || []).filter(a => a.games >= 3).slice(0, 5); title = 'Tes meilleurs agents (toutes maps)'; }
      txt('vx-h-best', title);
      rows('vx-best', list.map(a => ({ ...wrRow(a, true), name: a.name, cnt: plural(a.games, 'match').replace(' matchs', ' m').replace(' match', ' m') })),
        { mid: true, empty: 'Pas encore de données' });
      [...$('vx-best').children].forEach((r, i) => { const a = list[i]; if (!a) return; r.classList.toggle('rec', missing.includes(a.role) && a.winrate >= 50 && a.games >= 2); r.classList.toggle('cur', a.name === L.agent); });
    }
    // Derniers matchs ici et tes rôles sur la map
    if (changed('recent', [s.map, s.recent, s.roles])) {
      txt('vx-h-rec', 'Derniers matchs sur ' + map); txt('vx-rec-src', s.scope ? s.scope.toLowerCase() : '');
      const rc = $('vx-recent'); rc.replaceChildren();
      const rec = (s.recent || []).slice(-5);
      rec.forEach((r, i) => { const c = el('i', r.res); c.style.setProperty('--i', i); c.title = dateFr(r.at); c.append(el('b', '', r.res), T('small', '', r.score), T('em', '', r.agent || '')); rc.append(c); });
      for (let i = rec.length; i < 5; i++) { const c = el('i', 'none'); c.append(el('b', '', '·'), T('small', '', '—')); rc.append(c); }
      rows('vx-roles', (s.roles || []).map(r => ({ name: r.role, f: r.winrate, txt: r.winrate + '%', lo: r.winrate < 50, cnt: r.games + ' m', title: plural(r.games, 'match') + ' · K/D ' + fr(r.kd) })),
        { mid: true, empty: 'Pas encore de match ici' });
    }
    // Conseils
    // Calculés par valorant_source.pregame_tips (repli sur l’ancien calcul si le serveur est plus vieux)
    const tips = Array.isArray(s.tips) ? s.tips.map(t => [t.k, t.t, t.cls]) : selTips(L, s);
    if (changed('tips', tips)) {
      const ol = $('vx-tips'); ol.replaceChildren();
      tips.forEach(([k, html, cls], i) => { const li = el('li', cls); li.style.setProperty('--i', i); const p = el('p'); p.innerHTML = html; li.append(T('span', '', k), p); ol.append(li); });
      if (!tips.length) ol.append(T('li', 'vs-na', 'Les conseils arrivent avec ton historique'));
    }
    // Verdict : les 4 infos à retenir d'un coup d'œil
    const vd = [], bestHere = (s.agents || []).find(x => x.games >= 3 && x.winrate >= 55);
    if (s.map_rank) vd.push(['Ta place', (s.map_rank === 1 ? '1re' : s.map_rank + 'e') + ' map sur ' + s.maps_ranked, ov != null && s.winrate < ov - 7]);
    if (bestHere) vd.push(['Ton meilleur ici', bestHere.name + ' · ' + bestHere.winrate + '%']);
    const miss = team.filter(t => t.agent).length >= 2 ? ROLES.filter(r => !roleCount(team, roleOf)[r]) : [];
    if (miss.length) vd.push(['Il manque', miss.join(', '), true]);
    const f = s.form || {};
    if (f.streak) vd.push(['Ta série', plural(f.streak, f.streak_kind === 'V' ? 'victoire' : f.streak_kind === 'D' ? 'défaite' : 'égalité'), f.streak_kind === 'D' && f.streak >= 2]);
    if (changed('verdict', vd)) {
      const v2 = $('vx-verdict'); v2.replaceChildren();
      vd.forEach(([k, val, bad], i) => { const c = el('span', bad ? 'bad' : ''); c.style.setProperty('--i', i); c.append(T('em', '', k), el('b', '', val)); v2.append(c); });
    }
    // Bas : ta journée, ta forme, ton rang
    const rk = v.rank;
    if (changed('foot', [f, rk && rk.tier_id, rk && rk.rr, (L.team || []).filter(t => t.party).length])) {
      const ft = $('vx-foot'); ft.replaceChildren();
      const cell = (k, val, sub, hot, cls) => { const c = el('div', [hot ? 'hot' : '', cls || ''].join(' ').trim()); c.style.setProperty('--i', ft.children.length); c.append(T('span', '', k)); if (val != null) c.append(el('b', '', String(val))); if (sub) c.append(T('em', '', sub)); ft.append(c); return c; };
      const td = f.today || {};
      cell('Aujourd’hui', td.games ? td.wins + ' V · ' + td.losses + ' D' : '0', td.games ? plural(td.games, 'match') : 'premier match du jour', td.games && td.losses > td.wins);
      cell('Série en cours', f.streak ? f.streak + ' ' + (f.streak_kind || '') : '—', f.streak ? (f.streak_kind === 'V' ? 'victoires' : f.streak_kind === 'D' ? 'défaites' : 'égalités') + ' d’affilée' : '', f.streak_kind === 'D' && f.streak >= 2);
      const ten = cell('10 derniers matchs', null, '', false, 'wide'); const ch = el('span', 'chips'); (f.last || []).forEach(x => ch.append(el('i', x, x))); ten.append(ch);
      if (rk && rk.tier_id) {
        const c = cell('Rang', rk.tier, rk.rr != null ? rk.rr + ' RR' : '', false, 'rk'); c.style.setProperty('--tier', rk.color || tierColor(rk.tier_id));
        if (rk.rr != null && rk.tier_id < 27) cell('Avant ' + tierName(rk.tier_id + 1), (100 - rk.rr) + ' RR', 'à gagner');
      }
      const pa = (L.team || []).filter(t => t.party && !t.self).length;
      cell('Groupe', pa ? 'À ' + (pa + 1) : 'Solo', pa ? 'avec ' + plural(pa, 'partenaire') : 'pas de groupe');
    }
  }
  setInterval(() => {
    if (!selOpen || !last) return;
    const end = (last.live || {}).phase_end, t = $('vx-timer');
    if (!end) { txt('vx-sec', '—'); t.style.setProperty('--t', 100); t.classList.remove('low'); return; }
    const left = Math.max(0, end - Date.now() / 1000);
    selTotal = Math.max(selTotal, left);
    txt('vx-sec', String(Math.ceil(left)));
    t.style.setProperty('--t', selTotal ? (left / selTotal * 100).toFixed(1) : 100);
    t.classList.toggle('low', left <= 10);
  }, 250);
  function closeSelect() { selOpen = false; selEl.hidden = true; body.classList.remove('vx-on'); }
  function openSelect(v) {
    selOpen = true; selTotal = 0; agSlug.vx = null; heroKeys.vx = {}; Object.keys(selKeys).forEach(k => delete selKeys[k]);
    if (recapOpen) closeRecap();
    if (statsOpen) closeStats();
    wipeThen('Sélection d’agent', (v.live || {}).map || 'Prépare-toi', () => {
      if (!selOpen) return;
      fillSelect(last || v); selEl.hidden = false; body.classList.add('vx-on');
      selEl.classList.remove('vd-enter'); void selEl.offsetWidth; selEl.classList.add('vd-enter');
      setTimeout(() => selEl.classList.remove('vd-enter'), 3000);
      requestAnimationFrame(fitSel);
    });
  }
  function selUpdate(v) {
    const L = v.live || {};
    if (!(active && L.state === 'PREGAME')) { selHidden = false; if (selOpen) closeSelect(); return; }
    if (!showDash || selHidden) { if (selOpen) closeSelect(); return; }
    if (!selOpen) openSelect(v); else if (!selEl.hidden) fillSelect(v);
  }
  function toggleSelect() { selHidden = !selHidden; if (last) selUpdate(last); }
  $('vx-close').addEventListener('click', toggleSelect);
  window.addEventListener('keydown', e => {
    if (e.key !== 'Escape' || e.ctrlKey || e.altKey || e.metaKey || e.repeat) return;
    if (!body.classList.contains('valo-show') || !last || (last.live || {}).state !== 'PREGAME') return;
    if (statsOpen || recapOpen) return;
    e.preventDefault(); toggleSelect();
  });
  if (window.ResizeObserver) new ResizeObserver(() => { if (selOpen) fitSel(); }).observe(selEl);

