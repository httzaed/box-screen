const screenCanvas = document.getElementById('screen');
const miniCanvas = document.getElementById('mini');
const sctx = screenCanvas ? screenCanvas.getContext('2d') : null;
const mctx = miniCanvas ? miniCanvas.getContext('2d') : null;

// ── Downsampling du spectre (MAX par bloc pour garder les peaks) ────────────────────────
function downsample(src, n) {
  if (!src || src.length === 0 || n <= 0) return new Array(n).fill(0);
  const blockSize = Math.ceil(src.length / n);
  const out = new Array(n);
  for (let i = 0; i < n; i++) {
    let max = 0;
    const end = Math.min((i + 1) * blockSize, src.length);
    for (let j = i * blockSize; j < end; j++) {
      if (src[j] > max) max = src[j];
    }
    out[i] = max;
  }
  return out;
}

let audioData = {
  bands: new Array(56).fill(0),
  wave: new Array(180).fill(0)
};

// Cibles pour interpolation (SSE écrit ici, rAF interpole vers audioData)
let targetBands = new Array(56).fill(0);
let targetWave = new Array(180).fill(0);

// Gradients précalculés (évite les allocations à chaque frame)
let spectrumGradientCache = null;
let ambienceBgGradientCache = null;
let ambienceBgGradientBeatCache = null;
let ambienceCoreGradientCache = null;
let ambienceCoreGradientBeatCache = null;
const CORE_GRADIENT_RADIUS = 60;  // rayon de reference des gradients du core (mis a l'echelle au rendu)
let cachedCanvasHeight = 0;
let cachedCanvasMaxDim = 0;

function setupCanvas(canvas) {
  if (!canvas) return;
  const rect = canvas.getBoundingClientRect();
  // Guard: si le canvas a une largeur nulle (onglet caché), on skip et réessayera au prochain resize
  if (!rect.width) return;
  const dpr = window.devicePixelRatio || 1;
  canvas.width = rect.width * dpr;
  canvas.height = rect.height * dpr;
  const ctx = canvas.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

  // Invalider les gradients cache lors du resize
  const h = rect.height;
  const maxDim = Math.max(rect.width, rect.height);
  if (h !== cachedCanvasHeight || maxDim !== cachedCanvasMaxDim) {
    spectrumGradientCache = null;
    ambienceBgGradientCache = null;
    ambienceBgGradientBeatCache = null;
    ambienceCoreGradientCache = null;
    ambienceCoreGradientBeatCache = null;
    cachedCanvasHeight = h;
    cachedCanvasMaxDim = maxDim;
  }
}

function initCanvases() {
  setupCanvas(screenCanvas);
  setupCanvas(miniCanvas);
}

// ── La couleur de l'aperçu ── la même que la visu de l'écran du boîtier (couleurs.py, render_audio_viz.py) : celle du
// dashboard, même pendant le mode Valorant. Vert : les couleurs d'origine, écrites ici. Sinon, la palette (.pal-<couleur>).
const ECRAN_VERT = { sig: '#2bff88', bas: '#0f7a45', nuit: '#010402', fond: '#04190e', coup: '#12510e', encre: '#eafff3',
                     paroles: '#aaffc5', bande: '#9affc1', gris: '#7c9e88', noir: '#010a05', noirVhs: '#010804', second: '#19c46a' };
const ECRAN_TONS = { sig: 'sig', bas: 'actif', nuit: 'ecran', fond: 'pan2', coup: 'l2', encre: 'ink',
                     paroles: 'ctl', bande: 'ctl', gris: 'dim', noir: 'ecran', noirVhs: 'ecran', second: 'aplat' };
let ecranTeinte = 'vert', EC = ECRAN_VERT;
const rgbDe = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)).join(',');
function teinterEcran() {
  const id = (document.body.dataset || {}).couleur || 'vert';
  if (id === ecranTeinte) return;
  ecranTeinte = id; EC = ECRAN_VERT;
  if (id !== 'vert') {
    const e = document.createElement('i');
    e.className = 'pal-' + id; e.hidden = true;
    document.body.append(e);
    const cs = getComputedStyle(e);
    EC = {};
    for (const k in ECRAN_TONS) {
      const v = cs.getPropertyValue('--p-' + ECRAN_TONS[k]).trim();
      EC[k] = /^#[0-9a-f]{6}$/i.test(v) ? v : ECRAN_VERT[k];
    }
    e.remove();
  }
  spectrumGradientCache = ambienceBgGradientCache = ambienceBgGradientBeatCache = ambienceCoreGradientCache = ambienceCoreGradientBeatCache = null;
}

function drawSpectrum(ctx, w, h) {
  const N = audioData.bands.length;
  const bw = w / N;
  const G = EC.sig;

  // Créer ou réutiliser le gradient vertical pleine hauteur
  if (!spectrumGradientCache) {
    spectrumGradientCache = ctx.createLinearGradient(0, h, 0, 0);
    spectrumGradientCache.addColorStop(0, EC.bas);
    spectrumGradientCache.addColorStop(1, G);
  }

  for (let i = 0; i < N; i++) {
    const bh = audioData.bands[i] * h * 0.82;
    ctx.fillStyle = spectrumGradientCache;
    ctx.fillRect(i * bw + bw * 0.15, h - bh, bw * 0.7, bh);
  }
}

function drawWaveform(ctx, w, h) {
  const G = EC.sig;
  ctx.lineWidth = 2;
  ctx.strokeStyle = G;
  ctx.shadowColor = G;
  ctx.shadowBlur = 10;

  ctx.beginPath();
  for (let i = 0; i < audioData.wave.length; i++) {
    const x = i / (audioData.wave.length - 1) * w;
    const y = h / 2 + audioData.wave[i] * h * 0.4;
    i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
  }
  ctx.stroke();
  ctx.globalAlpha = 0.35;
  ctx.beginPath();
  for (let i = 0; i < audioData.wave.length; i++) {
    const x = i / (audioData.wave.length - 1) * w;
    const y = h / 2 - audioData.wave[i] * h * 0.4;
    i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
  }
  ctx.stroke();
  ctx.globalAlpha = 1;
  ctx.shadowBlur = 0;
}

function drawAmbience(ctx, w, h) {
  const G = EC.sig;
  const cx = w / 2, cy = h / 2;

  // Beat impulsion decroissante (1→0 sur 150ms)
  const now = performance.now();
  const beat = Math.exp(-(now - lastBeatTime) / 90) * (now - lastBeatTime < 400 ? 1 : 0);

  // Créer ou réutiliser les gradients de fond (2 versions: beat/no-beat)
  const maxDim = Math.max(w, h);
  if (!ambienceBgGradientCache || !ambienceBgGradientBeatCache || maxDim !== cachedCanvasMaxDim) {
    // Version sans beat
    ambienceBgGradientCache = ctx.createRadialGradient(cx, cy, 0, cx, cy, maxDim * 0.72);
    ambienceBgGradientCache.addColorStop(0, EC.fond);
    ambienceBgGradientCache.addColorStop(1, EC.nuit);
    // Version avec beat
    ambienceBgGradientBeatCache = ctx.createRadialGradient(cx, cy, 0, cx, cy, maxDim * 0.72);
    ambienceBgGradientBeatCache.addColorStop(0, EC.coup);
    ambienceBgGradientBeatCache.addColorStop(1, EC.nuit);
    cachedCanvasMaxDim = maxDim;
  }

  ctx.fillStyle = ambienceBgGradientCache;
  ctx.fillRect(0, 0, w, h);
  if (beat > 0.01) {
    ctx.globalAlpha = beat;
    ctx.fillStyle = ambienceBgGradientBeatCache;
    ctx.fillRect(0, 0, w, h);
    ctx.globalAlpha = 1;
  }

  // Grid lines
  ctx.save();
  ctx.globalAlpha = 0.08;
  ctx.strokeStyle = G;
  ctx.lineWidth = 1;
  const gs = 34;
  const gx = (Date.now() / 1000 * 9) % gs;
  ctx.beginPath();
  for (let x = -gx; x < w; x += gs) { ctx.moveTo(x, 0); ctx.lineTo(x, h); }
  for (let y = 0; y < h; y += gs) { ctx.moveTo(0, y); ctx.lineTo(w, y); }
  ctx.stroke();
  ctx.restore();

  // Ambience flower - 4 rotating layers
  ctx.save();
  ctx.translate(cx, cy);
  const energy = Math.min(1, (state.level || 0) * 1.4);
  const baseR = Math.min(w, h) * (0.19 + 0.05 * energy + 0.03 * beat);
  const layers = 4;
  const STEPS = 170;
  const t = Date.now() / 1000;

  // Niveaux par plage de frequences (moyenne de fenetre = stable, boost = expressif)
  const bandAvg = (a, b) => {
    let s = 0;
    for (let i = a; i < b; i++) s += audioData.bands[i] || 0;
    return s / (b - a);
  };
  const b1 = Math.min(1.2, bandAvg(0, 8)   * 1.9);  // basses (kick)
  const b2 = Math.min(1.2, bandAvg(10, 20) * 1.9);  // mid-basses
  const b3 = Math.min(1.2, bandAvg(24, 38) * 2.2);  // mids (voix, snare)
  const b4 = Math.min(1.2, bandAvg(42, 56) * 2.6);  // highs (hi-hats, cymbales)

  for (let L = layers - 1; L >= 0; L--) {
    const lf = 1 - L * 0.17;
    const rot = t * (0.18 + L * 0.07) * (L % 2 ? -1 : 1);
    ctx.save();
    ctx.rotate(rot);
    ctx.scale(lf, lf);
    ctx.beginPath();

    for (let i = 0; i <= STEPS; i++) {
      const ang = i / STEPS * Math.PI * 2;
      const r = baseR * (
        1 + 0.60 * b1 * Math.sin(ang * 3 + t * 1.3) +
        0.45 * b2 * Math.sin(ang * 5 - t * 0.9) +
        0.38 * b3 * Math.sin(ang * 8 + t * 0.5) +
        0.30 * b4 * Math.sin(ang * 13 - t * 0.7) +
        0.06 * Math.sin(ang + t)
      );
      const rc = Math.min(r, Math.min(w, h) * 0.48);
      const x = Math.cos(ang) * rc;
      const y = Math.sin(ang) * rc;
      i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
    }

    ctx.closePath();
    const fade = 1 - L / layers;

    if (L === 0) {
      ctx.fillStyle = 'rgba(' + rgbDe(EC.sig) + ',' + (0.05 + beat * 0.10) + ')';
      ctx.fill();
    }

    ctx.strokeStyle = 'rgba(' + rgbDe(EC.sig) + ',' + Math.min(1, 0.18 + 0.62 * fade + 0.25 * energy) + ')';
    ctx.lineWidth = 2.4 - L * 0.35;
    ctx.shadowColor = G;
    ctx.shadowBlur = 4 + 16 * fade;
    ctx.stroke();
    ctx.restore();
  }

  // Pulsing core - utiliser le gradient cache ou le créer une seule fois
  // Core qui pulse avec les basses + le beat
  const cr = baseR * (0.40 + 0.28 * b1 + 0.30 * beat);
  if (!ambienceCoreGradientCache || !ambienceCoreGradientBeatCache) {
    ambienceCoreGradientCache = ctx.createRadialGradient(0, 0, 0, 0, 0, CORE_GRADIENT_RADIUS);
    ambienceCoreGradientCache.addColorStop(0, `rgba(${rgbDe(EC.encre)},0.85)`);
    ambienceCoreGradientCache.addColorStop(0.4, `rgba(${rgbDe(EC.sig)},.4)`);
    ambienceCoreGradientCache.addColorStop(1, `rgba(${rgbDe(EC.sig)},0)`);
    ambienceCoreGradientBeatCache = ctx.createRadialGradient(0, 0, 0, 0, 0, CORE_GRADIENT_RADIUS);
    ambienceCoreGradientBeatCache.addColorStop(0, EC.encre);
    ambienceCoreGradientBeatCache.addColorStop(0.4, `rgba(${rgbDe(EC.sig)},.5)`);
    ambienceCoreGradientBeatCache.addColorStop(1, `rgba(${rgbDe(EC.sig)},0)`);
  }

  ctx.shadowBlur = 0;
  const coreScale = cr / CORE_GRADIENT_RADIUS;
  ctx.save();
  ctx.scale(coreScale, coreScale);
  ctx.fillStyle = ambienceCoreGradientCache;
  ctx.beginPath();
  ctx.arc(0, 0, CORE_GRADIENT_RADIUS, 0, Math.PI * 2);
  ctx.fill();
  if (beat > 0.01) {
    ctx.globalAlpha = beat;
    ctx.fillStyle = ambienceCoreGradientBeatCache;
    ctx.beginPath();
    ctx.arc(0, 0, CORE_GRADIENT_RADIUS, 0, Math.PI * 2);
    ctx.fill();
    ctx.globalAlpha = 1;
  }
  ctx.restore();

  ctx.restore();
}

function drawMiniSpectrum(ctx, w, h) {
  ctx.fillStyle = EC.nuit;
  ctx.fillRect(0, 0, w, h);

  // audioData.bands est deja downsamplee (56 bandes) → prendre 1 sur 2 → 28 → utiliser 24
  const n = 24;
  const bw = w / n;
  for (let i = 0; i < n; i++) {
    // Prendre 1 sur 2 dans les bands deja downsamplees pour couvrir tout le spectre
    const bh = (audioData.bands[Math.floor(i * 56 / n)] || 0) * h * 0.92;
    ctx.fillStyle = EC.sig;
    ctx.globalAlpha = 0.85;
    ctx.fillRect(i * bw + 1, h - bh, bw - 2, bh);
  }
  ctx.globalAlpha = 1;
}


let liveLyrics = null;
let lastLyricsEvent = 0;
let lyricsRequestPending = false;
const fmtOffset = value => Number(value).toFixed(1).replace('.', ',').replace(/^-/, '−') + ' s';
let offsetHoldUntil = 0;   // laisse au serveur le temps d'appliquer un décalage avant de relire le sien
function sendLyricsOffset(value) {
  offsetHoldUntil = Date.now() + 800;
  fetch(`/api/lyrics-offset/${value}`, {method: 'POST'}).catch(e => log('lyrics offset error: ' + e));
}
function setLyricsOffset(value) {
  const control = document.getElementById('lyrics-offset');
  value = Math.min(60, Math.max(-60, Math.round(value * 10) / 10));
  control.value = value;
  control.closest('.slider-row').querySelector('.slider-val').textContent = fmtOffset(value);
  sendLyricsOffset(value);
}
document.querySelectorAll('[data-offset-step]').forEach(btn => btn.addEventListener('click', () => {
  setLyricsOffset(Number(document.getElementById('lyrics-offset').value) + Number(btn.dataset.offsetStep));
}));
document.getElementById('lyrics-offset-reset').addEventListener('click', () => setLyricsOffset(0));
function renderLiveLyrics(data) {
  const trackChanged = !liveLyrics || liveLyrics.artist !== data.artist || liveLyrics.title !== data.title;
  liveLyrics = data;
  const offsetControl=document.getElementById('lyrics-offset');
  if (trackChanged || (data.offset !== undefined && Date.now() > offsetHoldUntil && document.activeElement!==offsetControl && !activeSliders.has('lyrics-offset'))) {
    if (trackChanged) { activeSliders.delete('lyrics-offset'); offsetControl.blur(); offsetHoldUntil = 0; }
    const offset = Number(data.offset ?? 0);
    offsetControl.value=offset;
    offsetControl.closest('.slider-row').querySelector('.slider-val').textContent=fmtOffset(offset);
  }
  const active = data.active !== false && !!(data.artist || data.title);
  const message = !active ? 'En attente d’un morceau…' : data.loading ? 'Recherche des paroles…' : !data.total_lines ? 'Aucune parole disponible pour ce morceau.' : !data.synced ? 'Paroles disponibles · sans synchronisation' : data.clock_source === 'estimated' ? 'Horloge estimée · synchronisation à vérifier' : 'Paroles calées sur le lecteur · en direct';
  state.current_line = active && !data.loading ? (data.current_line || '') : '';
  document.getElementById('lyrics-current-line').textContent = state.current_line || (active && !data.loading && data.total_lines ? '♪' : message);
  // Sept lignes : trois avant, la ligne en cours, trois après (du plus proche au plus lointain).
  // Un serveur plus ancien n'en fournit qu'une de chaque côté.
  const shown = active && !data.loading;
  const before = (data.before || [data.previous_line]).slice().reverse(), after = data.after || [data.next_line];
  ['', '-2', '-3'].forEach((suffix, i) => {
    document.getElementById('lyrics-previous-line' + suffix).textContent = shown ? (before[i] || '') : '';
    document.getElementById('lyrics-next-line' + suffix).textContent = shown ? (after[i] || '') : '';
  });
  const played = data.raw_position ?? data.position;   // position du lecteur, sans le décalage des paroles
  if (active && typeof played === 'number') state.position = played;
  if (data.duration !== undefined) state.duration = data.duration;
  updateProgress();
  document.getElementById('lyrics-live-status').textContent = message;
  document.getElementById('lyrics-source-name').textContent = data.source || 'auto';
  document.getElementById('lyrics-align-state').textContent = data.align_state ? ' · ' + data.align_state : '';
  currentLyricsInfo = {artist:data.artist || '',title:data.title || '',source:data.source || 'auto'};
  if (typeof window.valoLyricsUpdate === 'function') window.valoLyricsUpdate(data);
  if (typeof window.lyricsOnlyUpdate === 'function') window.lyricsOnlyUpdate(data);
}
async function pollLiveLyrics() {
  if (lyricsRequestPending || Date.now()-lastLyricsEvent < 1500) return;
  lyricsRequestPending = true;
  try {
    const response = await fetch('/api/lyrics/state',{cache:'no-store'});
    if (!response.ok) throw new Error('lyrics unavailable');
    const data = await response.json();
    // Support the previous HTTP shape during a rolling server restart.
    if (data.current_line === undefined && data.lines) {
      const text = line => Array.isArray(line) ? (line[1] || '') : typeof line === 'string' ? line : line?.text || '';
      const idx = data.current_idx ?? -1;
      data.current_line = text(data.lines[idx]);
      data.previous_line = text(data.lines[idx-1]);
      data.next_line = text(data.lines[idx+1]);
    }
    if (Date.now()-lastLyricsEvent >= 1500) renderLiveLyrics(data);
  } catch (_) {
    liveLyrics = null; state.current_line = '';
    document.getElementById('lyrics-current-line').textContent='Connexion aux paroles interrompue';
    document.querySelectorAll('#lyrics-current .lyrics-context').forEach(line => line.textContent='');
    document.getElementById('lyrics-live-status').textContent='Reconnexion automatique…';
  } finally { lyricsRequestPending = false; }
}
function drawLiveLyrics(ctx,w,h) {
  const data=liveLyrics;
  ctx.fillStyle=EC.noir;ctx.fillRect(0,0,w,h);
  ctx.save();ctx.textAlign='center';ctx.textBaseline='middle';ctx.shadowBlur=0;
  const size=Math.max(15,Math.min(32,w/34));
  ctx.font=size+'px Consolas, monospace';
  const text=state.current_line || (!data ? 'Connexion aux paroles…' : data.active===false ? 'En attente d’un morceau…' : data.loading ? 'Recherche des paroles…' : !data.total_lines ? 'Aucune parole disponible' : '♪');
  // Wrap by measured width, including words longer than a line, without truncating lyrics.
  const rows=[];let row='';for(const ch of text){if(row && ctx.measureText(row+ch).width>w*.86){rows.push(row);row='';}row+=ch;}if(row)rows.push(row);
  const lh=size*1.4,total=rows.length*lh;
  ctx.fillStyle=EC.gris;ctx.font=Math.max(12,size*.55)+'px Consolas, monospace';
  if(data?.previous_line)ctx.fillText(data.previous_line,w/2,h/2-total/2-lh*.8,w*.85);
  ctx.fillStyle=EC.paroles;ctx.font='bold '+size+'px Consolas, monospace';
  rows.forEach((line,i)=>ctx.fillText(line,w/2,h/2-total/2+lh*(i+.5),w*.9));
  ctx.font=Math.max(12,size*.55)+'px Consolas, monospace';ctx.fillStyle=EC.gris;
  if(data?.next_line)ctx.fillText(data.next_line,w/2,h/2+total/2+lh*.8,w*.85);
  ctx.restore();
}

const vhsAsciiLines = ["         *%@@@@@@@@@@@@@@@@@@-       #@@@@@@@@@@@@@@@@@@@@@@@+         :@@@@@@@@@@@@@@@@@@@#+        @@@@@@@@@@          :[@@@@@@@@@@@@@@@@@@[","     =%@@@@@@@@@@@@@@@@@@@@@@-        %@@@@@@@@@@@@@@@@@@@@@@+          <@@@@@@@@@@@@@@@@@@@@@@%:    @@@@@@@@@[       [@@@@@@@@@@@@@@@@@@@@@@[","   +@@@@@@@@@@@@@@@@@@@@@@@@@-        +@@@@@@@@@@@@@@@@@@@@@@*           @@@@@@@@@@@@@@@@@@@@@@@@%   %@@@@@@@@      #@@@@@@@@@@@@@@@@@@@@@@@@[","  )@@@@@@@@@@@@@@@@@@@@@@@@@@-         %@@@@@@@@@@@@@@@@@@@@@>           >@@@@@@@@@@@@@@@@@@@@@@@@%  }@@@@@@@}     @@@@@@@@@@@@@@@@@@@@@@@@@@[","  @@@@@@@@@@@@@@@@@@@@@@@@@@@-         <@@@@@@@@@@@@@@@@@@@@@)            @@@@@@@@@@@@@@@@@@@@@@@@@= )@@@@@@@+    #@@@@@@@@@@@@@@@@@@@@@@@@@@["," +@@@@@@@@@#]+:   =>}#@@@@@@@-         +@@@@@@@@@@@@@@%#}<<}@[            %@@@@@@@@@@@@@@@@@#}<>}@@  *@@@@@@@     %@@@@@@@@%}>=   -*]#%@@@@@@["," +@@@@%>                 +#@@-         :@@@@@@@@@@#+        *#            *@@@@@@@@@@@@@)        >}  -@@@@@@]     %@@@@[                  ]@@[","  @@%                       --         :@@@@@@@#           :@@             @@@@@@@@@@)           @    @@@@@@-     #@@)                       >","  [@                                   =@@@@@#            }@@@             %@@@@@@@)           ]@*    @@@@@@       @)","   %]              ---                 <@@@%            [@@@@@*            #@@@@@@           =@@%     %@@@@@       <%              :--","    %@@@@@@@@@@@@@@@@@@@@@@            #@@[           >@@@@@@@[            [@@@@}           %@@@      >@@@@#        -@@@@@@@@@@@@@@@@@@@@@@}","     :@@@@@@@@@@@@@@@@@@@@@@@          @@%           %@@@@@@@@%            [@@@%          =@@@@}       @@@@<          }@@@@@@@@@@@@@@@@@@@@@@<","        }@@@@@@@@@@@@@@@@@@@@@        #@#          >@@@@@@@@@@@            }@@@          [@@@@@        @@@@*            <@@@@@@@@@@@@@@@@@@@@@}","           )@@@@@@@@@@@@@@@@@@%       @@*         [@@@@@@@@@@@@%           #@@@         #@@@@@@:       %@@@+               +#@@@@@@@@@@@@@@@@@@","               :)%@@@@@@@@@@@@@      @@@         [@@@@@@@@@@@@@@           @@@]        <@@@@@@@#       [@@@>                    *#@@@@@@@@@@@@@#","                       >%@@@@@@-    +@@@        -@@@@@@@@@@@@@@@<          @@@)        @@@@@@@@@%       @@@]                           -[@@@@@@@"," @@%*                        #@-    @@@@        @@@@@@@@@@@@@@@@@         <@@@#       <@@@@@@@@@@@@#    %@@@     =@%[                        +@@"," @@@@@@@@@@]-                >@    #@@@@*       @@@@@@@@@@@@@@@@@]        %@@@@       ]@@@@@@@@@@@@@@@@@@@@@     =@@@@@@@@@#*                 @#"," @@@@@@@@@@@@@@@@@@@@@@@@@@@@@%   [@@@@@}       @@@@@@@@@@@@@@@@@@=       @@@@@=      )@@@@@@@@@@@@@@@@@@@@@:    =@@@@@@@@@@@@@@@@@@@@@@@@@@@@@"," @@@@@@@@@@@@@@@@@@@@@@@@@@@@%    @@@@@@@*      @@@@@@@@@@@@@@@@@@%      +@@@@@@      =@@@@@@@@@@@@@@@@@@@@@[    =@@@@@@@@@@@@@@@@@@@@@@@@@@@@<"," @@@@@@@@@@@@@@@@@@@@@@@@@@@%    @@@@@@@@@      =@@@@@@@@@@@@@@@@@@%     @@@@@@@}      %@@@@@@@@@@@@@@@@@@@@@    =@@@@@@@@@@@@@@@@@@@@@@@@@@@+"," @@@@@@@@@@@@@@@@@@@@@@@@@@:    #@@@@@@@@@@      }@@@@@@@@@@@@@@@@@@[   +@@@@@@@@[      @@@@@@@@@@@@@@@@@@@@@}   =@@@@@@@@@@@@@@@@@@@@@@@@@#"," @@@@@@@@@@@@@@@@@@@@@@@}      )@@@@@@@@@@@#      %@@@@@@@@@@@@@@@@@@)  @@@@@@@@@@>     :@@@@@@@@@@@@@@@@@@@@@=  =@@@@@@@@@@@@@@@@@@@@@@@:"," }##%%%@@@@@@@@@@@%#)          }}}}}}}}}}}}}[      }}}}}}}}}}}}}}}}}}}]<}}}}}}}}}}}*     :}}}}}}}}}}}}}}}}}}}}}  -##%%%%@@@@@@@@@@%#}-","  %@@@@@@@@@@@@@* [@@@@@@@@@@@@%    #@@@@@@@@@@@@   }@%          =%   #@@@@@@@@@@@@   +@  %@@@@@@@@@@@@@) :@   +@@@@@@@@@@@@)   @@=          @=","        *@        }%           ]}  []           [@  }@:@<        =%  <@           +}  +@        -@        :@   @            @   @ #%         @=","        *@        [%           ]}  []           ]@  }@  }%       =%  <@               +@        -@        :@   @            @   @  -@>       @-","        *@        [%           ]}  []           ]@  }@    @[     =%  *@               +@        -@        :@   @            @   @    }%      @=","        *@        }@%%%%%%%%%%%@=  [@%%%%%%%%%%%@@  }@     #@    =%    >)))))))))]@[  +@        -@        :@   @            @   @      @]    @=","        *@        [%      :@>      []           ]@  }@       %}  =%               *@  +@        -@        :@   @            @   @       [@   @-","        *@        [%        [%     []           ]@  }@        )@ =%   :           *@  +@        -@        :@   @            @   @         @} @=","        *@        }%          @]   []           ]@  }@          %@%   @%##########@>  +@        -@        :@   [@##########@%   @          ]@@="];
function drawAsciiVhs(ctx,w,h) {
 ctx.save();ctx.fillStyle=EC.noirVhs;ctx.fillRect(0,0,w,h);
 const t=performance.now()/1000, cols=Math.max(...vhsAsciiLines.map(l=>l.length));
 ctx.font='10px Consolas, monospace';
 const cell=ctx.measureText('M').width/10;
 const size=Math.min(w*.92/(cols*cell),h*.82/(vhsAsciiLines.length*1.12)),lh=size*1.12;
 const x=(w-cols*cell*size)/2,y=(h-vhsAsciiLines.length*lh)/2;
 ctx.font=size+'px Consolas, monospace';ctx.textAlign='left';ctx.textBaseline='top';ctx.shadowColor=EC.sig;ctx.shadowBlur=5;
 vhsAsciiLines.forEach((line,i)=>{const band=Math.abs(i/vhsAsciiLines.length-(t*.18)%1)<.045;ctx.fillStyle=band?EC.bande:EC.sig;ctx.globalAlpha=.78+Math.sin(t*9+i*.3)*.08;ctx.fillText(line,x+(band?Math.sin(t*32+i)*size*.4:Math.sin(t*2+i*.2)*.4),y+i*lh);});
 ctx.shadowBlur=0;ctx.globalAlpha=.16;ctx.fillStyle='#000';for(let row=0;row<h;row+=3)ctx.fillRect(0,row,w,1);ctx.restore();
}

function drawAudioViz() {
  if (!sctx || !mctx) return;
  teinterEcran();

  // Interpolation donnees audio -> affichage, a CHAQUE frame et pour TOUS les modes
  // Asymetrique : attaque rapide (transitoires nettes), retombee douce
  for (let i = 0; i < audioData.bands.length; i++) {
    const tgt = targetBands[i] || 0;
    const k = tgt > audioData.bands[i] ? 0.65 : 0.28;
    audioData.bands[i] += (tgt - audioData.bands[i]) * k;
  }
  if (audioData.wave.length !== targetWave.length) {
    audioData.wave = targetWave.slice();
  } else {
    for (let i = 0; i < audioData.wave.length; i++) {
      audioData.wave[i] += (targetWave[i] - audioData.wave[i]) * 0.55;
    }
  }
  // VU meters a 60 fps (lisses, attaque rapide / retombee douce)
  // Sans niveaux stéréo (serveur pas encore redémarré), les deux barres suivent le niveau mono.
  [state.level_l, state.level_r].forEach((value, i) => {
    const target = Math.min(1, Math.max(0, value ?? state.level ?? 0));
    displayLevels[i] += (target - displayLevels[i]) * (target > displayLevels[i] ? 0.55 : 0.18);
    const bar = i ? vuREl : vuLEl;
    if (bar) bar.style.transform = `scaleX(${displayLevels[i].toFixed(3)})`;
  });

  const sw = screenCanvas.clientWidth;
  const sh = screenCanvas.clientHeight;

  // Check if current mode is an audio visualization mode
  // Audio viz is active when mode is 'audio' OR hud is 'audio_viz'
  const isAudioMode = state.mode === 'audio' || state.hud === 'audio_viz';

  if (state.cascade === 'valorant') {
    drawValorantPreview(sctx, sw, sh);
  } else if (state.cascade === 'lyrics') {
    drawLiveLyrics(sctx, sw, sh);
  } else if (state.cascade === 'idle' || (!isAudioMode && state.mode === 'ascii_vhs')) {
    drawAsciiVhs(sctx, sw, sh);
  } else if (!isAudioMode) {
    // Draw placeholder for non-audio modes
    sctx.fillStyle = EC.nuit;
    sctx.fillRect(0, 0, sw, sh);

    // Draw mode name centered (terminal style)
    sctx.fillStyle = EC.sig;
    sctx.font = '14px Consolas, monospace';
    sctx.textAlign = 'center';
    sctx.textBaseline = 'middle';
    sctx.shadowColor = EC.sig;
    sctx.shadowBlur = 8;

    const displayMode = state.mode || state.hud || 'unknown';
    sctx.fillText(`[${displayMode.toUpperCase()}]`, sw / 2, sh / 2);
    sctx.shadowBlur = 0;
  } else {
    // Audio visualization - use viz_mode
    // Preview piloté par la cascade ; ambience = visuel dashboard de l'état « viz »
    const cascade = state.cascade || 'audio';
    if (cascade === 'audio') {
      drawAmbience(sctx, sw, sh);
    } else if (cascade === 'lyrics') {
      sctx.fillStyle = EC.nuit;
      sctx.fillRect(0, 0, sw, sh);
      sctx.fillStyle = EC.sig;
      sctx.font = '14px Consolas, monospace';
      sctx.textAlign = 'center';
      sctx.textBaseline = 'middle';
      sctx.shadowColor = EC.sig;
      sctx.shadowBlur = 8;
      sctx.fillText('♪ lyrics', sw / 2, sh / 2 - 18);
      sctx.font = '14px Consolas, monospace';
      sctx.fillStyle = EC.second;
      sctx.fillText((state.current_line || '…').slice(0, 60), sw / 2, sh / 2 + 14);
      sctx.shadowBlur = 0;
      sctx.textAlign = 'left';
    } else {
      drawAsciiVhs(sctx, sw, sh);
    }
  }

  const mw = miniCanvas.clientWidth;
  const mh = miniCanvas.clientHeight;
  drawMiniSpectrum(mctx, mw, mh);

  requestAnimationFrame(drawAudioViz);
}

// Initialize canvases and start audio visualization after DOM is ready
// Use readyState check to handle cases where script is evaluated after DOMContentLoaded
if (document.readyState !== 'loading') {
  // DOM already ready - initialize immediately
  initCanvases();
  drawAudioViz();
} else {
  // Wait for DOMContentLoaded
  window.addEventListener('DOMContentLoaded', () => {
    initCanvases();
    drawAudioViz();
  });
}
window.addEventListener('resize', initCanvases);

