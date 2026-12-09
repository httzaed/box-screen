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
    trackEl.textContent = state.track ? shortTrack(state.track) : 'En attente d’un morceau';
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
        playBtn.textContent = 'Lecture en cours';
        playBtn.classList.add('playing');
      } else {
        playBtn.textContent = 'En attente / pause';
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

