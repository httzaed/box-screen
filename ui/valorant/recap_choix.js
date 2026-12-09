  // ── Choix de la game (bouton « Récap » hors fin de match) ──
  // Liste : /api/valorant/matches (toutes les games connues). Détail : /api/valorant/recap/<id>,
  // lu chez Riot ou HenrikDev au premier clic, puis gardé par le serveur (valorant_recaps.json).
  const pickEl = $('vr-pick');
  const PICK_HINT = 'Clic ou Entrée : ouvrir le récap · flèches : se déplacer · C : compétition · Échap : fermer';
  let pickRows = null, pickAt = 0, pickLoading = false, pickBusy = null, pickFocus = null, pickErr = '';
  const recapMem = {};                 // match_id → récap déjà ouvert dans cette page
  const DAY_SHIFT = 8 * 3600e3;        // une journée va de 8 h à 8 h le lendemain, comme « Aujourd'hui »
  const dayKey = iso => { const d = new Date((Date.parse(iso) || 0) - DAY_SHIFT); return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()); };
  const hhmm = iso => { const t = Date.parse(iso); return t ? new Date(t).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' }) : ''; };
  function whenFr(iso, short) {
    const t = Date.parse(iso); if (!t) return '';
    const d = new Date(t), y = d.getFullYear() !== new Date().getFullYear();
    return d.toLocaleDateString('fr-FR', { weekday: short ? undefined : 'short', day: 'numeric', month: 'short', year: y ? 'numeric' : undefined }) + ' ' + hhmm(iso);
  }
  function dayLabel(k) {
    const today = dayKey(new Date().toISOString()), yest = dayKey(new Date(Date.now() - 864e5).toISOString());
    if (k === today) return 'Aujourd’hui';
    if (k === yest) return 'Hier';
    const [y, m, d] = k.split('-').map(Number), dt = new Date(y, m - 1, d);
    return dt.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', year: y !== new Date().getFullYear() ? 'numeric' : undefined });
  }
  let pickGrades = [];                  // barème des lettres, envoyé par le serveur (PERF_GRADES)
  const pickGrade = s => (pickGrades.find(([floor]) => s >= floor) || [0, ''])[1];
  function pickMsg(t, err) { const m = $('vr-pick-msg'); m.textContent = t || PICK_HINT; m.classList.toggle('err', !!err); }
  function pickCard(m, first, i) {
    const b = el('button', 'vr-g' + (m.result ? ' ' + m.result : '')); b.type = 'button'; b.dataset.id = m.id;
    b.style.setProperty('--i', Math.min(i, 24));
    const ph = el('span', 'ph', (m.agent || '?').slice(0, 1)); const ico = agentIcon(m.agent); if (ico) ph.append(ico);
    const res = { win: 'Victoire', loss: 'Défaite', draw: 'Égalité' }[m.result] || '';
    const kd = el('span', 'kd'); kd.append(el('b', '', [m.k, m.d, m.a].map(x => x ?? '—').join(' / ')));
    if (m.acs != null) kd.append(document.createTextNode(' · ' + m.acs + ' ACS'));
    if (m.rr != null) kd.append(el('span', 'rr' + (m.rr < 0 ? ' neg' : ''), (m.rr > 0 ? '+' : m.rr < 0 ? '−' : '±') + Math.abs(m.rr) + ' RR'));
    b.append(ph, el('span', 'm', m.map || '—'), el('span', 'sc', m.rw != null && m.mode !== 'deathmatch' ? m.rw + '–' + m.rl : (res || '—')),
      el('span', 'sub', [m.agent, m.mode_name, hhmm(m.at)].filter(Boolean).join(' · ')), kd);
    if (first) b.append(el('span', 'tag', 'Dernière'));
    b.title = [res, m.map, m.mode_name, whenFr(m.at)].filter(Boolean).join(' · ') + (m.cached ? '' : ' · détail chargé au clic');
    b.addEventListener('click', () => pickOpen(m.id, b));
    return b;
  }
  function fillPick(anim) {
    const list = $('vr-pick-list'); list.replaceChildren();
    $('vr-pick-comp').setAttribute('aria-pressed', String(compOnly));
    txt('vr-pick-kicker', compOnly ? 'Récap · compétition uniquement' : 'Récap · tous les modes');
    if (!pickRows) { txt('vr-pick-count', ''); list.append(el('div', 'vr-pick-empty', pickErr ? 'Liste des games indisponible : ' + pickErr : 'Chargement des games…')); return; }
    const rows = pickRows.filter(m => !compOnly || m.comp);
    txt('vr-pick-count', rows.length + (rows.length > 1 ? ' games' : ' game'));
    if (!rows.length) { list.append(el('div', 'vr-pick-empty', compOnly ? 'Aucune game classée connue. Touche C pour voir tous les modes.' : 'Aucune game connue pour l’instant.')); return; }
    const days = {};
    rows.forEach(m => {
      const k = dayKey(m.at), d = days[k] || (days[k] = { n: 0, w: 0, l: 0, rr: 0, hasRR: false, sc: 0, rd: 0, pf: 0, np: 0 });
      d.n++; if (m.result === 'win') d.w++; if (m.result === 'loss') d.l++;
      if (m.rounds > 0) { d.sc += m.score || 0; d.rd += m.rounds; }   // ACS du jour = score total / manches jouées
      if (m.perf != null) { d.pf += m.perf; d.np++; }                 // note du jour = moyenne des notes des games
      if (m.rr != null) { d.rr += m.rr; d.hasRR = true; }
    });
    let day = null, grid = null;
    rows.forEach((m, i) => {
      const k = dayKey(m.at);
      if (k !== day) {
        day = k; const d = days[k], sec = el('section', 'vr-day'), h = el('h3');
        h.append(el('b', '', dayLabel(k)));
        if (d.np) {
          const note = Math.round(d.pf / d.np), g = el('span', 'note');
          g.append(document.createTextNode('Note ' + note), el('i', '', pickGrade(note)));
          g.title = 'Note de perf moyenne de la journée (/1000), sur ' + d.np + (d.np > 1 ? ' games' : ' game');
          h.append(g);
        }
        if (d.rd) h.append(el('span', 'acs', Math.round(d.sc / d.rd) + ' ACS moy.'));
        h.append(el('span', '', [d.n + (d.n > 1 ? ' games' : ' game'), d.w || d.l ? d.w + ' V · ' + d.l + ' D' : '',
          d.hasRR ? (d.rr > 0 ? '+' : d.rr < 0 ? '−' : '±') + Math.abs(d.rr) + ' RR' : ''].filter(Boolean).join(' · ')));
        grid = el('div', 'vr-day-grid'); sec.append(h, grid); list.append(sec);
      }
      grid.append(pickCard(m, i === 0, i));
    });
    if (anim) { pickEl.classList.remove('enter'); void pickEl.offsetWidth; pickEl.classList.add('enter'); setTimeout(() => pickEl.classList.remove('enter'), 1600); }
  }
  function focusPick() {
    const cards = [...pickEl.querySelectorAll('.vr-g')];
    const c = cards.find(x => x.dataset.id === pickFocus) || cards[0];
    if (!c) return;
    c.focus({ preventScroll: true }); c.scrollIntoView({ block: 'nearest' });
  }
  function movePick(dx, dy) {
    const cards = [...pickEl.querySelectorAll('.vr-g')]; if (!cards.length) return;
    const cur = cards.indexOf(document.activeElement);
    if (cur < 0) { cards[0].focus(); return; }
    let next = null;
    if (dx) next = cards[Math.max(0, Math.min(cards.length - 1, cur + dx))];
    else {
      // Ligne du dessus ou du dessous, puis la carte la plus proche à l'horizontale
      const a = cards[cur].getBoundingClientRect(), cx = a.left + a.width / 2;
      const gap = c => { const b = c.getBoundingClientRect(); return dy > 0 ? b.top - a.bottom : a.top - b.bottom; };
      const cand = cards.filter(c => c !== cards[cur] && gap(c) >= -2);
      if (cand.length) {
        const g0 = Math.min(...cand.map(gap));
        const row = cand.filter(c => gap(c) <= g0 + 4);
        next = row.reduce((p, c) => { const b = c.getBoundingClientRect(), d = Math.abs(b.left + b.width / 2 - cx); return !p || d < p.d ? { c, d } : p; }, null).c;
      }
    }
    if (next) { next.focus({ preventScroll: true }); next.scrollIntoView({ block: 'nearest' }); }
  }
  async function loadPick() {
    if (pickLoading) return; pickLoading = true;
    try {
      const r = await fetch('/api/valorant/matches', { cache: 'no-store' });
      const d = r.ok ? await r.json() : { ok: false, error: 'HTTP ' + r.status };
      if (!d.ok) throw new Error(d.error || 'liste indisponible');
      const key = x => (x || []).map(m => m.id + ':' + (m.rr ?? '')).join(',');
      const changed = key(pickRows) !== key(d.matches);
      pickRows = d.matches || []; pickAt = Date.now(); pickErr = '';
      if (Array.isArray(d.grades)) pickGrades = d.grades;
      if (recapOpen && recapEl.dataset.view === 'pick' && changed) { fillPick(false); focusPick(); }
    } catch (e) {
      pickErr = e.message || String(e);
      if (recapOpen && recapEl.dataset.view === 'pick') { if (!pickRows) fillPick(false); pickMsg('Liste des games indisponible : ' + pickErr, true); }
    } finally { pickLoading = false; }
  }
  function openPick() {
    const go = () => {
      recapEl.dataset.view = 'pick'; closeRound(); recapEl.hidden = false; recapOpen = true;
      fillPick(true); focusPick(); pickMsg(pickBusy ? 'Chargement du récap…' : '');
      if (!pickRows || Date.now() - pickAt > 30000) loadPick();
    };
    if (recapOpen) go(); else wipeThen('Récap', 'Tes games', go);
  }
  function showPicked(r) {
    pickFocus = r.match_id || null;
    recapEl.dataset.view = 'recap';
    fillRecap(r, true); replayRecap();
    $('vr-pick-btn').focus({ preventScroll: true });
  }
  async function pickOpen(id, btn) {
    if (pickBusy) return;
    pickFocus = id;
    const now = [last && last.recap, last && last.recap_comp].find(x => x && x.match_id === id);
    if (now) { showPicked(now); return; }
    if (recapMem[id]) { showPicked(recapMem[id]); return; }
    pickBusy = id; if (btn) btn.classList.add('busy');
    pickMsg('Chargement du récap…');
    try {
      const r = await fetch('/api/valorant/recap/' + encodeURIComponent(id), { cache: 'no-store' });
      const d = r.ok ? await r.json() : { ok: false, error: 'serveur, HTTP ' + r.status };
      if (!d.ok || !d.recap) throw new Error(d.error || 'récap indisponible');
      recapMem[id] = d.recap;
      const m = (pickRows || []).find(x => x.id === id); if (m) m.cached = true;
      if (recapOpen && recapEl.dataset.view === 'pick') { pickMsg(''); showPicked(d.recap); }
    } catch (e) {
      if (recapOpen && recapEl.dataset.view === 'pick') pickMsg('Impossible d’ouvrir ce récap (' + (e.message || e) + ')', true);
    } finally { pickBusy = null; if (btn) btn.classList.remove('busy'); }
  }
  function pickRefresh() { if (recapOpen && recapEl.dataset.view === 'pick') { fillPick(false); focusPick(); } }
  $('vr-pick-btn').addEventListener('click', openPick);
  $('vr-pick-close').addEventListener('click', closeRecap);
  $('vr-pick-comp').addEventListener('click', () => setComp(!compOnly));
  window.addEventListener('keydown', e => {
    if (!recapOpen || e.defaultPrevented || e.ctrlKey || e.altKey || e.metaKey) return;
    if (e.target.closest('input, select, textarea, [contenteditable]')) return;
    if (recapEl.dataset.view === 'pick') {
      const dirs = { ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowDown: [0, 1], ArrowUp: [0, -1] };
      if (e.key === 'Escape') { e.preventDefault(); closeRecap(); }
      else if (dirs[e.key]) { e.preventDefault(); movePick(...dirs[e.key]); }
      return;
    }
    if (e.key === 'Escape' && rdSel == null && !e.repeat) { e.preventDefault(); openPick(); }   // récap → liste des games
  });

  function checkRecap(v) {
    const r = v.recap;
    if (!r) return;
    if (recapSeen === null) { recapSeen = r.match_id || ''; try { localStorage.setItem('valo-recap-seen', recapSeen); } catch (e) {} return; }
    const st = (v.live || {}).state;
    if (statsOpen && (st === 'PREGAME' || st === 'INGAME')) closeStats();
    if (recapOpen && (st === 'PREGAME' || st === 'INGAME')) { closeRecap(); return; }
    if (recapOpen && recapCur && r.match_id === recapCur.match_id && r.rr && !recapCur.rr) { recapCur = r; fillRR(r); }
    const fresh = Date.now() - (Date.parse(r.started_at) || 0) < 3 * 3600e3;
    if (active && showDash && !recapOpen && r.match_id && r.match_id !== recapSeen && fresh && st !== 'PREGAME' && st !== 'INGAME') openRecap(r);
  }
  $('vd-recap-btn').addEventListener('click', openPick);
  $('vr-close').addEventListener('click', closeRecap);
  

