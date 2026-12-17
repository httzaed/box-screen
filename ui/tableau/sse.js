// \u2500\u2500 Real-time State Updates (SSE) \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
// Payload \u00e0 plat c\u00f4t\u00e9 serveur : les champs se lisent directement (data.spectrum, data.seq, ...)
let eventSource = null;

function connectSSE() {
  if (eventSource) {
    try { eventSource.close(); } catch (err) {}
  }

  eventSource = new EventSource('/api/events');

  eventSource.addEventListener('connected', (e) => {
    log('[sse] real-time connection established');
    // Le launcher a redémarré avec une page changée (ui/) : la fenêtre restée ouverte se recharge toute seule.
    // La première connexion donne la version de cette page ; une autre version plus tard : on recharge.
    try {
      const v = JSON.parse(e.data).page;
      if (v && !window.__versionPage) window.__versionPage = v;
      else if (v && v !== window.__versionPage) location.reload();
    } catch (err) {}
  });

  // Ctrl+Alt+V (simulation Valorant dans les menus) : relit l'état tout de suite, sans attendre les 3 s
  eventSource.addEventListener('valorant_changed', () => {
    if (typeof pollValorant === 'function') pollValorant();
  });

  // Ctrl+Alt+L (raccourci global du launcher) : ouvre ou ferme le labo
  eventSource.addEventListener('labo_toggle', () => {
    try { if (window.labo) window.labo.toggle(); } catch (err) {}
  });

  eventSource.addEventListener('audio_spectrum', (e) => {
    try {
      const data = JSON.parse(e.data);
      if (data.error) return;
      if (Array.isArray(data.spectrum) && data.spectrum.length > 0) {
        // 128 bandes log-spac\u00e9es backend \u2192 56 barres \u00e9cran (downsample, pas de troncature)
        targetBands = downsample(data.spectrum, 56);
        sseAudioActive = true;
        sseAudioTimestamp = Date.now();
      }
      if (Array.isArray(data.waveform) && data.waveform.length > 0) {
        targetWave = data.waveform;
        if (audioData.wave.length !== targetWave.length) {
          audioData.wave = targetWave.slice();
        }
      }
      state.bpm = data.bpm || 0;
      state.level = data.level || 0;
      state.level_peak = data.level_peak ?? data.level ?? 0;
      state.level_l = data.level_l;
      state.level_r = data.level_r;
      if (data.beat_seq !== undefined) state.beat_seq = data.beat_seq;
      updateAudioMeters();
    } catch (err) {
      console.error('[sse] audio_spectrum error:', err);
    }
  });

  eventSource.addEventListener('beat_event', (e) => {
    try {
      const data = JSON.parse(e.data);
      if (state.beat_seq !== data.seq) state.beat_seq = data.seq;
      lastBeatTime = performance.now();
      // n et drops : seulement quand le morceau est analysé et calé (rythme_prevu.py) ; n % 4 == 0 en début de mesure
      window.dispatchEvent(new CustomEvent('boxscreen:beat', { detail: { ts: data.timestamp, seq: data.seq, n: data.n, drops: data.drops } }));
      const dot = document.getElementById('beatdot');
      if (dot) {
        dot.style.transform = 'scale(1.8)';
        dot.style.boxShadow = '0 0 18px var(--m)';
        setTimeout(() => {
          dot.style.transform = 'scale(1)';
          dot.style.removeProperty('box-shadow');
        }, 120);
      }
    } catch (err) {
      console.error('[sse] beat_event error:', err);
    }
  });

  // Morceau analysé et calé : partie, montée, coupure, prochain drop (rythme_prevu.py), 4 fois par seconde
  eventSource.addEventListener('structure', (e) => {
    try { window.dispatchEvent(new CustomEvent('boxscreen:structure', { detail: JSON.parse(e.data) })); }
    catch (err) {}
  });

  eventSource.addEventListener('led_colors', (e) => {
    try {
      const data = JSON.parse(e.data);
      if (data.hex) {
        if (!state.led) state.led = {};
        state.led.current_color = data.hex;
        update3DCase();
      }
    } catch (err) {
      console.error('[sse] led_colors error:', err);
    }
  });

  // Les yeux de Phospho (phospho_vue.py) : regard en direct, accord, demande de photo, remarque.
  // etape : une étape de ton écoute (etapes.py), montrée par ui/etapes/. skip_dit, skip_tais : la voix de Skip (ui/chambre/skip_voix.js). skip_garde : Skip et Windows Defender. cache_cache : le cache-cache (ui/phospho/cachecache.js). skip_langue : Skip et Phospho se parlent par signes (ui/chambre/langue.js).
  ['vue', 'vue_info', 'vue_demande', 'vue_accord', 'vue_remarque', 'cache_cache', 'skip_langue', 'etape', 'skip_dit', 'skip_tais', 'skip_garde'].forEach(type => {
    eventSource.addEventListener(type, e => {
      try { window.dispatchEvent(new CustomEvent('boxscreen:' + type, { detail: JSON.parse(e.data) })); }
      catch (err) {}
    });
  });

  eventSource.addEventListener('phospho_voice', e => {
    try { window.dispatchEvent(new CustomEvent('phospho-voice-levels', {detail: JSON.parse(e.data)})); }
    catch (err) {}
  });

  eventSource.addEventListener('lyrics_position', e => {
    try {
      const data = JSON.parse(e.data);
      lastLyricsEvent = Date.now();
      window.dispatchEvent(new CustomEvent('phospho-saved-lyric', {detail: data.saved_lyric}));
      renderLiveLyrics(data);
    }
    catch(err) { console.error('[sse] lyrics_position:',err); }
  });

  eventSource.addEventListener('auto_mode_scores', (e) => {
    try {
      const data = JSON.parse(e.data);
      state.auto = data;
      const autoIndicator = document.getElementById('auto-indicator');
      if (autoIndicator && data.current_mode) {
        autoIndicator.textContent = `AUTO: ${data.current_mode}`;
        autoIndicator.className = data.override_active ? 'warning' : 'active';
      }
    } catch (err) {
      console.error('[sse] auto_mode_scores error:', err);
    }
  });

  eventSource.onerror = () => {
    log('[sse] connection lost \u2014 retry in 3s');
    sseAudioActive = false;
    try { eventSource.close(); } catch (err) {}
    setTimeout(connectSSE, 3000);
  };
}

