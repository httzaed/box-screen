// Réécrire le même texte ne fait plus rien (17 décembre). Les paroles, le tempo, les réglages réécrivent leur texte jusqu'à 17 fois par
// seconde, presque toujours le même, et chaque fois le navigateur refaisait la mise en page : tout saccadait, Skip le premier.
(() => {
  const d = Object.getOwnPropertyDescriptor(Node.prototype, 'textContent');
  Object.defineProperty(Node.prototype, 'textContent', { ...d, set(v) {
    const e = this.firstChild, s = v == null ? '' : String(v);
    if (this.nodeType === 1 && (e ? e.nodeType === 3 && !e.nextSibling && e.data === s && s : !s)) return;
    d.set.call(this, v);
  } });
})();

// ── State ─────────────────────────────────────────────────────────────────────
let state = {
  mode: null,
  hud: null,
  bpm: 0,
  level: 0,
  beat_seq: 0,
  led: {},
  track: null,
  position: 0,
  duration: 0,
  playing: false
};

// Track sliders being actively dragged to prevent poll overwrites
let activeSliders = new Set();

// Titre lisible : sans « [Official Video] », « (Clip officiel) »… (le titre complet reste en info-bulle)
function shortTrack(t) {
  const s = String(t || '').replace(/\s*[(\[][^)\]]*\b(official|officiel|clip|video|vidéo|audio|lyrics?|visualizer|hd|4k)\b[^)\]]*[)\]]/gi, ' ')
    .replace(/\s+[-|·]\s*(clip officiel|official (music )?video|official audio|official visualizer|visualizer|lyrics? video)\s*$/i, ' ')
    .replace(/\s+/g, ' ').trim();
  return s || String(t || '');
}

// L'extension YouTube abîme les invités : « Video ft. Ravyn Lenae » arrive en « Video  Lenae ft.  ravyn » (premier
// mot en minuscules, déplacé à la fin). Les deux espaces après « ft. » signent ce cas ; le trou est l'endroit d'où
// il vient. On remet le nom dans l'ordre, pour l'affichage seulement : les paroles et les décalages choisis
// sont rangés sous le nom abîmé.
function remettreInvite(titre) {
  const m = /^(.*?)\s*ft\. {2,}(\S+)\s*$/i.exec(String(titre || ''));
  if (!m) return titre;
  const corps = m[1], trou = /\( | {2,}| (?=,)/.exec(corps);
  let avant = trou ? corps.slice(0, trou.index) : corps.replace(/\s*\($/, '');
  let suite = trou ? corps.slice(trou.index + trou[0].length) : '', apres = '';
  const fin = /\s+[–—|]\s|\s*[(\[]/.exec(suite);                 // « La Mas Viral – JETSKI » : le titre reprend au tiret
  if (fin) { apres = suite.slice(fin.index); suite = suite.slice(0, fin.index); }
  suite = suite.replace(/[)\]]\s*$/, '').trim();
  let mot = m[2].replace(/[)\]]+$/, '');
  const crie = suite.length > 1 && suite === suite.toUpperCase() && suite !== suite.toLowerCase();
  mot = crie || /^[a-z]{1,3}$/.test(mot) ? mot.toUpperCase() : mot.charAt(0).toUpperCase() + mot.slice(1);
  return `${avant.trim()}${apres} ft. ${mot}${suite.startsWith(',') || !suite ? '' : ' '}${suite}`;
}

// Le serveur envoie « artiste - titre » : on sépare les deux, et l'invité (« ft. ») passe à côté de l'artiste.
// `artiste` (s'il est connu) évite de couper au mauvais endroit un nom qui contient « - ». Si le titre répète
// l'artiste (YouTube), on l'enlève.
function separerMorceau(track, artiste) {
  const s = String(track || '');
  const a = artiste && s.startsWith(artiste + ' - ') ? artiste : s.includes(' - ') ? s.slice(0, s.indexOf(' - ')) : '';
  let titre = shortTrack(remettreInvite(s.includes(' - ') ? s.slice(a.length + 3) : s)), nom = a.trim();
  const debut = nom.toLowerCase() + ' - ';
  if (nom && titre.toLowerCase().startsWith(debut)) titre = titre.slice(debut.length).trim() || titre;
  const ft = /\s*[(\[]?\s*\b(?:ft|feat|featuring)\b\.?\s+([^()\[\]]+)[)\]]?/i.exec(titre);
  if (nom && ft && ft.index > 0) {
    titre = (titre.slice(0, ft.index) + ' ' + titre.slice(ft.index + ft[0].length)).replace(/\s+/g, ' ').replace(/\s-\s*$/, '').trim();
    nom += ' ft. ' + ft[1].trim();
  }
  return { artiste: nom, titre };
}

// Aide des raccourcis : bouton « ? » de la barre du haut ou touche ?
(() => {
  const dlg = document.getElementById('help-keys');
  if (!dlg) return;
  const open = () => { if (!dlg.open) dlg.showModal(); };
  document.getElementById('help-btn').addEventListener('click', open);
  document.getElementById('help-close').addEventListener('click', () => dlg.close());
  dlg.addEventListener('click', e => { if (e.target === dlg) dlg.close(); });   // clic hors de la fenêtre
  window.addEventListener('keydown', e => {
    if (e.key !== '?' || e.ctrlKey || e.altKey || e.metaKey || e.repeat) return;
    if (e.target.closest && e.target.closest('input, select, textarea, [contenteditable]')) return;
    e.preventDefault(); dlg.open ? dlg.close() : open();
  });
})();

// ── Transport UI Updates ───────────────────────────────────────────────────────────
function updateTransport() {
  // Update track name
  const trackEl = document.getElementById('trackname');
  if (trackEl) {
    const morceau = separerMorceau(state.track, liveLyrics && liveLyrics.artist);
    trackEl.textContent = state.track ? morceau.titre : 'En attente d’un morceau';
    const artistEl = document.getElementById('trackartist');
    artistEl.textContent = morceau.artiste;
    artistEl.title = morceau.artiste;
    artistEl.hidden = !morceau.artiste;
    trackEl.title = state.track || '';
  }

  // Update play button state
  const playBtn = document.getElementById('play');
  if (playBtn) {
    // Only update text if playing state changed (avoid flickering)
    const shouldBePlaying = !!state.playing;
    const isCurrentlyPlaying = playBtn.classList.contains('playing');
    if (shouldBePlaying !== isCurrentlyPlaying) {
      if (shouldBePlaying) {
        playBtn.textContent = 'En lecture';
        playBtn.classList.add('playing');
      } else {
        playBtn.textContent = state.track ? 'En pause' : 'En attente';
        playBtn.classList.remove('playing');
      }
    }
  }

  updateProgress();
}

// Position « 1:23 / 3:45 » et barre de progression (vide si la durée est inconnue)
function updateProgress() {
  const clock = t => { const s = Math.max(0, Math.floor(t)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; };
  const position = Number(state.position) || 0;
  const duration = state.track ? Number(state.duration) || 0 : 0;
  document.getElementById('ptime').textContent = duration > 0 ? `${clock(position)} / ${clock(duration)}` : clock(position);
  const progress = duration > 0 ? Math.min(100, Math.max(0, position / duration * 100)) : 0;
  const pbarEl = document.getElementById('pbar');
  pbarEl.style.width = progress + '%';
  pbarEl.parentElement.setAttribute('aria-valuenow', String(Math.round(progress)));
}

let lastBeatSeq = -1;
let lastBeatTime = 0;
let displayLevels = [0, 0];   // niveaux gauche / droite lissés pour les VU (rendu 60 fps)
let dashboardViz = 'ambience';  // visuel du DASHBOARD (independant du viz du panel)
const vuLEl = document.getElementById('vuL');
const vuREl = document.getElementById('vuR');  // Timestamp du dernier beat pour impulsion decroissante
let uptimeStart = Date.now();
let lastAmbienceClick = 0;  // Timestamp du dernier clic sur mode ambience (pour timeout 30s)

// SSE audio activity tracking
let sseAudioActive = false;
let sseAudioTimestamp = 0;

// LED zone selection state
let ledZoneTarget = 'case'; // 'case', 'fans', or 'both'

