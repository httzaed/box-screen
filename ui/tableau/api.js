// ── API Communication ───────────────────────────────────────────────────────────
function showRhythmValue(el) {
  if (el.type !== 'range') return;
  const output = el.closest('.music-control').querySelector('output');
  output.textContent = el.dataset.rhythmKey === 'keyboard_min_brightness'
    ? Math.round(Number(el.value) * 100) + ' %'
    : el.dataset.rhythmKey === 'rhythm_release'
    ? Math.round(Number(el.value) * 1000) + ' ms'
    : Number(el.value).toFixed(2).replace(/0$/, '') + '×';
}
function updateRhythmLayout(mode) {
  const zone = ledZoneTarget === 'fans' ? 'fan' : ledZoneTarget;
  const routing = document.getElementById('music-routing');
  routing.hidden = mode !== 'split';
  for (const select of routing.querySelectorAll('select')) {
    select.closest('label').hidden = select.dataset.rhythmKey !== zone + '_rhythm';
  }
  const classic = mode === 'legacy';
  document.getElementById('music-settings').hidden = classic;
  document.getElementById('classic-effects').hidden = !classic;
  document.getElementById('keyboard-floor').hidden = zone !== 'keyboard';

  let behavior = 'Cette zone pulse sur les kicks avec sa couleur principale. La synchro remplace son effet.';
  if (mode === 'split') {
    behavior = 'Cette zone pulse sur le son choisi avec sa couleur principale. La synchro remplace son effet.';
  } else if (mode === 'legacy') {
    behavior = state.led?.[zone + '_mode'] === 'beat' && zone !== 'keyboard'
      ? 'Rythme : couleur principale sur les kicks, couleur secondaire sur la caisse claire, léger scintillement sur les charleys. Persistance règle la traîne. Au silence, la zone respire.'
      : 'Cette zone utilise l’effet sélectionné.';
  }
  if (state.led?.[zone + '_mode'] === 'off') behavior = classic ? 'Cette zone est éteinte.' : 'Zone éteinte. Choisis un effet dans Effets classiques pour la rallumer.';
  document.getElementById('zone-behavior').textContent = behavior;
}
async function changeRhythm(el) {
  const key = el.dataset.rhythmKey;
  if (key === 'rhythm_mode') {
    state.led.rhythm_mode = el.value;
    updateRhythmLayout(el.value);
  }
  await post('/api/led/' + key + '/' + encodeURIComponent(el.value));
}
document.querySelectorAll('.music-control input').forEach(showRhythmValue);

async function post(path) {
  try {
    const r = await fetch(path, { method: 'POST' });
    const result = await r.json();
    if (!r.ok || result.ok === false) {
      log(`[err] ${path} → ${r.status}`);
      return;
    }
    log(`[cmd] ${path}`);
  } catch (e) {
    log(`[err] ${e.message}`);
  }
}

async function poll() {
  try {
    const res = await fetch('/api/status');
    const data = await res.json();

    state = { ...state, ...data };

    // Update UI — bandeau cascade
    const cascadeLabels = { lyrics: '♪ lyrics', valorant: '◆ valorant', audio: '≋ audio viz', idle: '▒ ascii' };
    const csEl = document.getElementById('cascade-state');
    if (csEl) csEl.textContent = cascadeLabels[state.cascade] || '--';
    const ctEl = document.getElementById('cascade-track');
    if (ctEl) ctEl.textContent = (state.cascade !== 'idle' && state.track) ? '· ' + state.track : '';
    const fvEl = document.getElementById('force-viz-btn');
    if (fvEl) fvEl.setAttribute('aria-checked', String(!!state.force_viz));
    updateAudioMeters();
    updateLeds();
    updateConnection(true);
    updateTransport();
    document.getElementById('modename').textContent = ({lyrics:'Paroles',valorant:'Valorant',audio:'Visualisation',idle:'Ambiance'})[state.cascade] || 'Automatique';
    document.querySelectorAll('#cascade-steps [data-step]').forEach(step => {
      const on = step.dataset.step === state.cascade;
      step.classList.toggle('active', on);
      if (on) step.setAttribute('aria-current', 'step'); else step.removeAttribute('aria-current');
    });
    document.getElementById('screen-mode').textContent = document.getElementById('modename').textContent;

  } catch (e) {
    updateConnection(false);
  }
}

function updateConnection(connected) {
  const conn = document.getElementById('conn');
  conn.className = connected ? 'on' : 'off';
  conn.textContent = connected ? '● Connecté' : '● Hors ligne';

  // Update host IP display
  const hostIp = document.getElementById('hostip');
  if (hostIp) {
    hostIp.textContent = connected ? location.host : '--';
    document.getElementById('conn').title = 'Serveur ' + location.host;
  }
}

// (cascade only : plus de boutons mode/hud/viz à mettre à jour)

function updateAudioMeters() {
  const bpm = Number(state.bpm);
  const level = state.level || 0;

  document.getElementById('bpm').textContent = Number.isFinite(bpm) && bpm > 0 ? Math.round(bpm) : '—';
  document.getElementById('peak').textContent = level > 0 ? `-${Math.round((1 - level) * 20)} dB` : '-inf dB';

  // Beat dot animation
  if (state.beat_seq !== lastBeatSeq) {
    lastBeatSeq = state.beat_seq;
    lastBeatTime = performance.now();  // Met à jour le timestamp pour impulsion decroissante
    const dot = document.getElementById('beatdot');
    dot.style.transform = 'scale(1.5)';
    setTimeout(() => dot.style.transform = 'scale(1)', 100);
  }

  // VU meters
  // VU meters : mis a jour a 60 fps dans drawAudioViz (displayLevels)

  // Only generate synthetic data if no SSE audio event received in the last 2 seconds
  const timeSinceLastSSE = Date.now() - sseAudioTimestamp;
  if (timeSinceLastSSE > 2000) {
    // Update target audio data for canvas (synthetic fallback)
    // Note: interpolation to audioData.bands happens in drawSpectrum/drawWaveform rAF
    for (let i = 0; i < targetBands.length; i++) {
      targetBands[i] = level * (1 - i / targetBands.length);
    }

    for (let i = 0; i < targetWave.length; i++) {
      targetWave[i] = Math.sin(Date.now() / 200 + i * 0.1) * level * 0.5;
    }
  }
  // When SSE is active (within 2s), targetBands and targetWave are updated directly by SSE handler
  // and interpolated to audioData.bands/audioData.wave in rAF draw functions
}

// Color mapping from backend names to display hex values
const COLOR_MAP = {
  "red": "#ff0000",
  "coral": "#ff503c",
  "orange": "#ff2800",
  "peach": "#ffa064",
  "amber": "#ff3800",
  "gold": "#ffaf00",
  "yellow": "#ffc800",
  "lime": "#a0ff00",
  "green": "#00ff64",
  "emerald": "#00b45a",
  "mint": "#64ffb4",
  "teal": "#00d296",
  "cyan": "#00c8ff",
  "ice": "#96e6ff",
  "azure": "#0082ff",
  "blue": "#0050ff",
  "indigo": "#4b00ff",
  "lavender": "#b482ff",
  "violet": "#b400ff",
  "magenta": "#ff00ff",
  "rose": "#ff69b4",
  "pink": "#ff1464",
  "warm_white": "#ffd296",
  "white": "#ffffff",
  "silver": "#969696",
  "black": "#000000"
};
const COLOR_FIELDS = {case:'case_color',case2:'case_color2',fans:'fan_color',fans2:'fan_color2',keyboard:'keyboard_color',keyboard2:'keyboard_color2'};
const COLOR_DEFAULTS = {case:'green',case2:'cyan',fans:'green',fans2:'cyan',keyboard:'violet',keyboard2:'cyan'};
const COLOR_LABELS = {violet:'Violet',cyan:'Cyan',blue:'Bleu',teal:'Turquoise',green:'Vert',yellow:'Jaune',orange:'Orange',red:'Rouge',pink:'Rose vif',white:'Blanc',lavender:'Lavande',indigo:'Indigo',magenta:'Magenta',rose:'Rose pastel',coral:'Corail',peach:'Pêche',amber:'Orange vif',lime:'Citron vert',mint:'Menthe',ice:'Bleu glacier',warm_white:'Blanc chaud',black:'Noir',gold:'Or',emerald:'Émeraude',azure:'Azur',silver:'Gris argent'};
function colorHex(value) { return /^#[0-9a-f]{6}$/i.test(value || '') ? value.toLowerCase() : COLOR_MAP[value] || '#b400ff'; }
function setCustomColor(zone, value) {
  if (!/^#[0-9a-f]{6}$/i.test(value)) return;
  value = value.toLowerCase();
  const field = COLOR_FIELDS[zone];
  post('/api/led/' + field + '/' + encodeURIComponent(value));
  if (!state.led) state.led = {};
  state.led[field] = value;
  updateLeds();
}
// Add the secondary colors already supported by the LED engine.
for (const zone of ['case', 'keyboard']) {
  const primary = document.getElementById('palette-' + zone).closest('.palette');
  const secondary = document.createElement('div');
  secondary.className = 'palette';
  const heading = document.createElement('h3');
  heading.textContent = (zone === 'case' ? 'Boîtier' : 'Clavier') + ' · couleur secondaire';
  const row = document.createElement('div');
  row.id = 'palette-' + zone + '2';
  secondary.append(heading, row);
  primary.after(secondary);
}
for (const zone of Object.keys(COLOR_FIELDS)) {
  const row = document.getElementById('palette-' + zone);
  row.replaceChildren();
  for (const [name, hex] of Object.entries(COLOR_MAP)) {
    const swatch = document.createElement('button');
    swatch.type = 'button';
    swatch.className = 'color-swatch';
    swatch.dataset.zone = zone;
    swatch.dataset.color = name;
    swatch.style.background = hex;
    swatch.title = COLOR_LABELS[name] || 'Arc-en-ciel';
    row.append(swatch);
  }
  const custom = document.createElement('label');
  custom.className = 'custom-color';
  const caption = document.createElement('span'); caption.textContent = 'Couleur libre';
  const picker = document.createElement('input');
  picker.type = 'color'; picker.dataset.customZone = zone; picker.setAttribute('aria-label', 'Couleur libre : ' + zone);
  const hex = document.createElement('input');
  hex.type = 'text'; hex.dataset.hexZone = zone; hex.maxLength = 7; hex.pattern = '#[0-9a-fA-F]{6}'; hex.setAttribute('aria-label', 'Code hexadécimal : ' + zone); hex.placeholder = '#B400FF';
  picker.addEventListener('input', () => { hex.value = picker.value; });
  picker.addEventListener('change', () => setCustomColor(zone, picker.value));
  hex.addEventListener('change', () => { hex.setCustomValidity(/^#[0-9a-f]{6}$/i.test(hex.value) ? '' : 'Entre un code comme #FF0080'); if (hex.reportValidity()) setCustomColor(zone, hex.value); });
  custom.append(caption, picker, hex); row.append(custom);
}


function updateLeds() {
  if (!state.led) state.led = {};

  document.querySelectorAll('[data-rhythm-key]').forEach(el => {
    const value = state.led[el.dataset.rhythmKey];
    if (value === undefined || document.activeElement === el) return;
    if (el.type === 'radio') el.checked = el.value === value;
    else el.value = value;
    showRhythmValue(el);
  });
  updateRhythmLayout(state.led.rhythm_mode || 'impacts');
  document.querySelectorAll('.palette').forEach(p => {const z=p.querySelector('[data-zone]')?.dataset.zone;p.hidden=ledZoneTarget==='keyboard' ? !['keyboard','keyboard2'].includes(z) : ledZoneTarget==='case' ? !['case','case2'].includes(z) : !['fans','fans2'].includes(z);});
  document.getElementById('decay').closest('.slider-row').hidden=!(ledZoneTarget==='case' || ledZoneTarget==='both' || (ledZoneTarget==='fans' && state.led.fan_mode==='beat'));
  const mixed = ledZoneTarget === 'both' && state.led.fan_mode !== state.led.case_mode;
  document.querySelectorAll('.led-mode-btn').forEach(btn => {
    const mode = state.led[ledZoneTarget === 'fans' ? 'fan_mode' : ledZoneTarget === 'keyboard' ? 'keyboard_mode' : 'case_mode'];
    btn.hidden=ledZoneTarget==='keyboard' ? !['off','static','wave','beat_pulse','sync_fans'].includes(btn.dataset.ledMode) : btn.dataset.ledMode==='sync_fans';
    const selected = !mixed && btn.dataset.ledMode === mode;
    btn.classList.toggle('active', selected);
    btn.setAttribute('aria-pressed', String(selected));
  });

  // Cartes de zone : effet en cours et les deux couleurs, pour les trois zones d'un coup
  const rhythmLabels = {kick: 'kicks', snare: 'caisse claire', high: 'charleys'};
  document.querySelectorAll('.zone-btn').forEach(card => {
    const key = card.dataset.zone, zone = key === 'fans' ? 'fan' : key;
    if (key === 'gpu') return;   // la case GPU est tenue par ui/carte_graphique/carte_graphique.js
    const mode = state.led[zone + '_mode'];
    const rhythm = state.led.rhythm_mode || 'impacts';
    let effect = document.querySelector(`.led-mode-btn[data-led-mode="${mode}"]`)?.textContent || '—';
    if (mode && mode !== 'off' && rhythm !== 'legacy') effect = 'Synchro · ' + rhythmLabels[rhythm === 'split' ? state.led[zone + '_rhythm'] || 'kick' : 'kick'];
    card.querySelector('small').textContent = effect;
    card.classList.toggle('is-off', mode === 'off');
    const names = [];
    card.querySelectorAll('.zone-dots i').forEach((dot, i) => {
      const value = state.led[COLOR_FIELDS[key + (i ? '2' : '')]] || COLOR_DEFAULTS[key + (i ? '2' : '')];
      dot.style.background = colorHex(value);
      names.push(COLOR_LABELS[value] || value);
    });
    card.title = `${effect} · ${names.join(' et ')}`;
  });

  // Update sliders from backend state (UNIFIED mapping - one slider per backend param)
  const sliderMap = {
    'speed': state.led[ledZoneTarget==='fans'?'fan_speed':ledZoneTarget==='keyboard'?'keyboard_speed':'case_speed'],
    'bright': state.led.brightness,
    'decay': state.led.case_decay,
  };

  for (const [id, backendVal] of Object.entries(sliderMap)) {
    const slider = document.getElementById(id);
    const valDisplay = slider?.closest('.slider-row')?.querySelector('.slider-val');
    if (slider && backendVal !== undefined) {
      // Skip updating this slider if user is currently dragging it
      if (activeSliders.has(id)) {
        continue;
      }
      // Also skip if this slider has focus
      if (document.activeElement === slider) {
        continue;
      }

      // Convert backend value to slider range (0-100)
      let sliderVal;
      if (id === 'speed') {
        sliderVal = Math.min(100, Math.max(0, (backendVal ?? 1.0) * 10));
      } else {
        sliderVal = Math.min(100, Math.max(0, (backendVal ?? 0.8) * 100));
      }
      slider.value = sliderVal;
      if (valDisplay) valDisplay.textContent = Math.round(sliderVal);
    }
  }

  document.querySelectorAll('[data-custom-zone], [data-hex-zone]').forEach(input => {
    if (document.activeElement === input) return;
    const zone = input.dataset.customZone || input.dataset.hexZone;
    const value = colorHex(state.led[COLOR_FIELDS[zone]] || COLOR_DEFAULTS[zone]);
    input.value = value;
  });
  // Update color swatches
  document.querySelectorAll('.color-swatch').forEach(swatch => {
    const zone = swatch.dataset.zone;
    const color = swatch.dataset.color;

    // Get current color for zone (default to green if not set)
    let currentColor;
    if (zone === 'fans') {
      currentColor = state.led.fan_color || 'green';
    } else if (zone === 'fans2') {
      currentColor = state.led.fan_color2 || 'cyan';
    } else if (zone === 'keyboard') {
      currentColor = state.led.keyboard_color || 'violet';
    } else if (zone === 'case') {
      currentColor = state.led.case_color || 'green';
    } else {
      currentColor = 'green';
    }

    currentColor = state.led[COLOR_FIELDS[zone]] || COLOR_DEFAULTS[zone];
    swatch.setAttribute('aria-pressed', String(color === currentColor));
    // Check if this swatch should be active
    let isActive = (color === currentColor);

    if (isActive) {
      swatch.classList.add('active');
    } else {
      swatch.classList.remove('active');
    }
  });

  // Update 3D case color
  update3DCase();
}

function log(msg) {
  const logDiv = document.getElementById('log');
  const line = document.createElement('div');
  const ts = new Date().toLocaleTimeString('fr-FR');
  line.textContent = `[${ts.slice(0, 8)}] ${msg}`;
  logDiv.appendChild(line);
  logDiv.scrollTop = logDiv.scrollHeight;

  // Keep only last 60 lines
  while (logDiv.children.length > 60) {
    logDiv.removeChild(logDiv.firstChild);
  }
}

