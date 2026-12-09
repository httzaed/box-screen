// ── Gestion des lyrics ───────────────────────────────────────────────────────

let currentLyricsInfo = {artist: '', title: '', source: ''};

// Menu de choix des paroles
const lyricsMenu = document.getElementById('lyrics-menu');
const lyricsMenuList = document.getElementById('lyrics-menu-list');
const lyricsMenuStatus = document.getElementById('lyrics-menu-status');
const lyricsMenuReset = document.getElementById('lyrics-menu-reset');
let lyricsMenuToken = null, lyricsMenuQuery = {}, lyricsMenuBusy = false;
const fmtDur = sec => { sec = Math.round(Number(sec)); return Math.floor(sec / 60) + ':' + String(sec % 60).padStart(2, '0'); };
function lmEl(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }

function renderLyricsCandidates(data) {
  lyricsMenuList.replaceChildren();
  lyricsMenuToken = data.token;
  document.getElementById('lyrics-menu-title').textContent = `${data.artist} - ${data.title}`;
  lyricsMenuReset.hidden = !data.chosen;
  const list = data.candidates || [];
  const searched = data.searched && (data.searched.artist !== data.artist || data.searched.title !== data.title)
    ? ` pour « ${data.searched.artist} - ${data.searched.title} »` : '';
  lyricsMenuStatus.textContent = list.length
    ? `${list.length} version${list.length > 1 ? 's' : ''} trouvée${list.length > 1 ? 's' : ''}${searched}. Le meilleur choix s’affiche tout seul. Si ce n’est pas la bonne, clique sur une autre : elle sera gardée pour ce morceau.`
    : `Aucune version trouvée${searched}. Essaie une autre orthographe dans les champs Artiste et Titre.`;
  for (const c of list) {
    const li = lmEl('li'), btn = lmEl('button', 'lm-item' + (c.current ? ' current' : ''));
    btn.type = 'button';
    const tags = lmEl('div', 'lm-tags');
    if (c.best) tags.append(lmEl('span', 'lm-tag best', 'Meilleur choix'));
    if (c.current) tags.append(lmEl('span', 'lm-tag now', 'Affichées'));
    tags.append(lmEl('span', 'lm-tag', c.source));
    tags.append(lmEl('span', 'lm-tag ' + (c.kind === 'sync' ? 'sync' : 'plain'), c.kind === 'sync' ? 'Synchronisées' : 'Texte seul'));
    const meta = lmEl('div', 'lm-meta');
    const name = [c.artist, c.track].filter(Boolean).join(' - ');
    const bits = [name, c.album, `${c.lines} lignes`].filter(Boolean);
    meta.append(bits.join(' · '));
    if (c.duration) {
      meta.append(' · ' + fmtDur(c.duration));
      if (data.media_duration) {
        const diff = Math.round(c.duration - data.media_duration);
        meta.append(Math.abs(diff) <= 3 ? lmEl('span', 'ok', ' (même durée que le morceau)')
          : lmEl('span', 'warn', ` (écart ${diff > 0 ? '+' : '−'}${Math.abs(diff)} s)`));
      }
    }
    btn.append(tags, meta, lmEl('div', 'lm-preview', (c.preview || []).join('\n')));
    btn.addEventListener('click', () => chooseLyrics(c));
    li.append(btn);
    lyricsMenuList.append(li);
  }
}

async function loadLyricsCandidates(query = lyricsMenuQuery) {
  if (lyricsMenuBusy) return;
  lyricsMenuBusy = true;
  lyricsMenuQuery = query;
  lyricsMenuList.replaceChildren();
  lyricsMenuReset.hidden = true;
  lyricsMenuStatus.textContent = 'Recherche de toutes les versions… (jusqu’à 25 s)';
  try {
    const res = await fetch('/api/lyrics-candidates', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(query)});
    const data = await res.json();
    if (!data.ok) { lyricsMenuStatus.textContent = data.error || 'Recherche impossible.'; return; }
    renderLyricsCandidates(data);
  } catch (e) {
    lyricsMenuStatus.textContent = 'Erreur de connexion au serveur.';
    log(`[LYRICS] menu: ${e}`);
  } finally { lyricsMenuBusy = false; }
}

async function chooseLyrics(c) {
  if (lyricsMenuBusy) return;
  lyricsMenuBusy = true;
  lyricsMenuList.querySelectorAll('button').forEach(b => b.disabled = true);
  lyricsMenuStatus.textContent = 'Application des paroles…';
  try {
    const res = await fetch('/api/lyrics-choose', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({token: lyricsMenuToken, id: c.id})});
    const data = await res.json();
    if (!data.ok) { lyricsMenuStatus.textContent = data.error || 'Choix impossible.'; lyricsMenuList.querySelectorAll('button').forEach(b => b.disabled = false); return; }
    log(`[LYRICS] paroles choisies : ${c.source}`);
    lyricsMenuStatus.textContent = 'Paroles appliquées et gardées pour ce morceau.';
    setTimeout(() => lyricsMenu.close(), 700);
  } catch (e) {
    lyricsMenuStatus.textContent = 'Erreur de connexion au serveur.';
    lyricsMenuList.querySelectorAll('button').forEach(b => b.disabled = false);
  } finally { lyricsMenuBusy = false; }
}

function openLyricsMenu(query = {}) {
  if (!lyricsMenu.open) lyricsMenu.showModal();
  loadLyricsCandidates(query);
}

document.getElementById('lyrics-choose-btn')?.addEventListener('click', () => openLyricsMenu({}));
document.getElementById('lyrics-menu-close').addEventListener('click', () => lyricsMenu.close());
document.getElementById('lyrics-menu-refresh').addEventListener('click', () => loadLyricsCandidates());
lyricsMenu.addEventListener('click', e => { if (e.target === lyricsMenu) lyricsMenu.close(); });
lyricsMenuReset.addEventListener('click', async () => {
  if (lyricsMenuBusy) return;
  lyricsMenuBusy = true;
  lyricsMenuReset.disabled = true;
  lyricsMenuStatus.textContent = 'Retour à la recherche automatique…';
  try {
    const data = await (await fetch('/api/lyrics-choice-reset', {method: 'POST'})).json();
    lyricsMenuStatus.textContent = data.ok ? `Choix automatique rétabli (${data.source}).` : (data.error || 'Impossible.');
    if (data.ok) { lyricsMenuReset.hidden = true; setTimeout(() => lyricsMenu.close(), 900); }
  } catch (e) {
    lyricsMenuStatus.textContent = 'Erreur de connexion au serveur.';
  } finally { lyricsMenuBusy = false; lyricsMenuReset.disabled = false; }
});

// Recherche sous un autre nom : ouvre le menu avec les champs Artiste / Titre
document.getElementById('lyrics-search-btn')?.addEventListener('click', () => {
  const artist = document.getElementById('lyrics-artist').value.trim();
  const title = document.getElementById('lyrics-title').value.trim();
  openLyricsMenu(artist || title ? {artist, title} : {});
});

// Note: lyrics_position events sont gérés dans le code SSE existant (ligne 1835)

// Colorpickers removed - backend only accepts named colors (violet, cyan, blue, etc.)

function updateClock() {
  const clockEl = document.getElementById('clock');
  if (clockEl) clockEl.textContent = new Date().toLocaleTimeString('fr-FR');

  const elapsed = Math.floor((Date.now() - uptimeStart) / 1000);
  const h = Math.floor(elapsed / 3600);
  const m = Math.floor((elapsed % 3600) / 60);
  const s = elapsed % 60;
  const uptimeEl = document.getElementById('uptime');
  if (uptimeEl) uptimeEl.textContent = [h, m, s].map(v => String(v).padStart(2, '0')).join(':');
}
setInterval(updateClock, 1000);
updateClock();

