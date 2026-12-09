  // ── Widget paroles : en bas à gauche, par-dessus tous les écrans Valorant (même en partie) ──
  const vlEl = $('valo-lyrics');
  let vlKey = '';
  // Où ranger le panneau : sous l'agent si un écran plein (Stats, sélection, partie) est ouvert, sinon sous le rang
  function vlPlace() {
    const hero = statsOpen && !statsEl.hidden ? statsEl : selOpen && !selEl.hidden ? selEl : igOpen && !igEl.hidden ? igEl : null;
    const host = hero ? hero.querySelector('.vs-hero-foot') : document.querySelector('#valo-dash .vd-col1');
    if (!host) return;
    const inHero = !!hero;
    if (vlEl.parentElement !== host) {
      host.append(vlEl);
      if (inHero) { const p = hero.id === 'valo-stats' ? 'stats' : hero.id === 'valo-select' ? 'vx' : 'vi'; requestAnimationFrame(() => p === 'stats' ? fitHero() : heroFit(p)); }
    }
    vlEl.classList.toggle('in-hero', inHero); vlEl.classList.toggle('in-dash', !inHero);
    vlEl.classList.toggle('vd-pnl', !inHero);
  }
  // Touche L : automatique (seulement avec des paroles synchronisées) → toujours affiché → masqué
  let vlMode = 'auto', vlData = null;
  try { vlMode = localStorage.getItem('valo-lyrics-mode') || 'auto'; } catch (e) {}
  if (!['auto', 'force', 'off'].includes(vlMode)) vlMode = 'auto';
  // Entrée et sortie en motion design : un aplat rouge balaie le panneau, puis tout se pose ligne par ligne
  let vlOutT = 0;
  function vlHide() {
    if (vlEl.hidden || vlEl.classList.contains('leave')) return;
    if (reduce.matches) { vlEl.hidden = true; return; }
    vlEl.classList.remove('enter'); vlEl.classList.add('leave');
    clearTimeout(vlOutT);
    vlOutT = setTimeout(() => { vlEl.hidden = true; vlEl.classList.remove('leave'); }, 860);
  }
  function vlRender() {
    const data = vlData;
    const hasTrack = !!data && data.active !== false && !!(data.artist || data.title);
    const synced = hasTrack && !data.loading && (data.total_lines || 0) > 0 && !!data.synced;
    if (vlMode === 'off' || (!synced && vlMode !== 'force')) { vlKey = ''; vlHide(); return; }
    vlPlace();
    const appearing = vlEl.hidden || vlEl.classList.contains('leave');
    clearTimeout(vlOutT); vlEl.classList.remove('leave'); vlEl.hidden = false;
    if (appearing && !reduce.matches) {
      vlKey = '';                                  // la ligne en cours rejoue son entrée avec le panneau
      vlEl.classList.remove('enter'); void vlEl.offsetWidth; vlEl.classList.add('enter');
      clearTimeout(vlEl._t); vlEl._t = setTimeout(() => vlEl.classList.remove('enter'), 2000);
    }
    txt('vl-mode', vlMode === 'force' ? 'toujours affiché · L' : 'automatique · L');
    txt('vl-track', hasTrack ? [data.artist, data.title].filter(Boolean).join(' · ') : 'Paroles');
    const status = !hasTrack ? 'En attente d’un morceau' : data.loading ? 'Recherche des paroles…' : !(data.total_lines > 0) ? 'Pas de paroles pour ce morceau' : !data.synced ? 'Paroles sans synchronisation' : '';
    const cur = synced ? (data.current_line || '') : '', key = status || ((data.current_idx ?? -1) + '|' + cur);
    if (key !== vlKey) {
      vlKey = key;
      const c = $('vl-cur'), shown = status || cur || '♪ ♪';
      txt('vl-cur-t', shown);
      c.classList.toggle('idle', !status && !cur); c.classList.toggle('st', !!status);
      c.classList.toggle('short', !status && !!cur && cur.length <= 22); c.classList.toggle('long', !status && cur.length > 56);
      const ln = c.parentElement;
      [c, ln].forEach(x => { x.classList.remove('in'); void x.offsetWidth; x.classList.add('in'); });
      txt('vl-prev', synced ? (data.previous_line || ((data.before || []).slice(-1)[0]) || '') : '');
      txt('vl-next', synced ? (data.next_line || ((data.after || [])[0]) || '') : '');
    }
    const pos = hasTrack ? (data.raw_position ?? data.position) : null, dur = hasTrack ? data.duration : 0;
    $('vl-fill').style.setProperty('--p', typeof pos === 'number' && dur ? Math.max(0, Math.min(100, pos / dur * 100)).toFixed(1) : 0);
    const mm = x => Math.floor(x / 60) + ':' + String(Math.floor(x % 60)).padStart(2, '0');
    txt('vl-time', typeof pos === 'number' && dur ? mm(Math.max(0, pos)) + ' / ' + mm(dur) : '');
  }
  window.valoLyricsUpdate = data => { vlData = data; vlRender(); };
  window.addEventListener('keydown', e => {
    if (e.key.toLowerCase() !== 'l' || e.ctrlKey || e.altKey || e.metaKey || e.repeat) return;
    if (e.target.closest('input, select, textarea, [contenteditable]')) return;
    if (!body.classList.contains('valo-show')) return;
    e.preventDefault();
    vlMode = { auto: 'force', force: 'off', off: 'auto' }[vlMode];
    try { localStorage.setItem('valo-lyrics-mode', vlMode); } catch (err) {}
    toast({ auto: 'Paroles : automatique', force: 'Paroles : toujours affichées', off: 'Paroles : masquées' }[vlMode], vlMode !== 'off');
    vlRender();
  });

  $('vd-comp').addEventListener('click', () => setComp(!compOnly));
  window.addEventListener('keydown', e => {
    if (e.key.toLowerCase() !== 'c' || e.ctrlKey || e.altKey || e.metaKey || e.repeat) return;
    if (e.target.closest('input, select, textarea, [contenteditable]')) return;
    if (!body.classList.contains('valo-show')) return;      // seulement quand le dashboard est affiché
    e.preventDefault(); setComp(!compOnly);
  });
  applyComp();

  function render(v) {
    if (!active || !showDash) return;
    const vv = view(v);
    renderRank(v); renderLive(v); renderSession(vv); renderMatches(vv); renderFoot(vv);
    checkRecap(vv);
  }

