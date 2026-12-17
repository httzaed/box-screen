  // ── La voix de Skip (17 décembre, skip_voix.py) : une phrase chantée prise dans les morceaux de Hedi ──
  // SSE « skip_dit » { id, duree } : le son vient de GET /skip/voix/<id>.ogg, joué par Web Audio (jamais de balise <audio> :
  // smtc.py la prendrait pour un morceau). Marche aussi chambre fermée. skipParle() donne la force de sa voix (0 à 1) à
  // skipVit (skip.js), null quand il se tait. « skip_tais » : un clic sur Phospho l'a coupé. Le PC seulement, pas l'iPhone.
  const SK_ICI = ['127.0.0.1', 'localhost'].includes(location.hostname);
  let skCtx = null, skAnalyse = null, skOndes = null, skSon = null, skNiveau = 0, skVoixN = 0;
  function skipSeTait() {
    skVoixN++;
    const s = skSon;
    skSon = null; skNiveau = 0;
    if (!s) return;
    try { const t = skCtx.currentTime; s.gain.gain.setValueAtTime(s.gain.gain.value, t); s.gain.gain.linearRampToValueAtTime(0, t + .08); s.src.stop(t + .1); } catch (_) {}
  }
  async function skipDit(d) {
    if (!SK_ICI || !d || !/^[\w-]{11}-\d{1,4}$/.test(d.id)) return;
    skipSeTait();
    const n = skVoixN;
    try {
      skCtx = skCtx || new AudioContext();
      const r = await fetch('/skip/voix/' + d.id + '.ogg');
      if (!r.ok) throw new Error('HTTP ' + r.status);
      const son = await skCtx.decodeAudioData(await r.arrayBuffer());
      if (skCtx.state !== 'running') await skCtx.resume();
      if (n !== skVoixN) return;                                       // coupé, ou une autre phrase entre-temps
      if (!skAnalyse) { skAnalyse = skCtx.createAnalyser(); skAnalyse.fftSize = 1024; skOndes = new Float32Array(1024); skAnalyse.connect(skCtx.destination); }
      const src = skCtx.createBufferSource(), gain = skCtx.createGain(), s = { src, gain };
      src.buffer = son; src.connect(gain); gain.connect(skAnalyse);
      src.onended = () => { if (skSon === s) { skSon = null; skNiveau = 0; } };
      skSon = s; src.start();
    } catch (e) { console.error('[skip] voix :', e); }
  }
  // La force de sa voix maintenant : monte vite, redescend doucement.
  function skipParle() {
    if (!skSon) return null;
    skAnalyse.getFloatTimeDomainData(skOndes);
    let e = 0;
    for (let i = 0; i < skOndes.length; i++) e += skOndes[i] * skOndes[i];
    const v = Math.min(1, Math.sqrt(e / skOndes.length) * 5);
    skNiveau = v > skNiveau ? skNiveau + (v - skNiveau) * .6 : skNiveau + (v - skNiveau) * .18;
    return skNiveau;
  }
  window.addEventListener('boxscreen:skip_dit', e => skipDit(e.detail));
  window.addEventListener('boxscreen:skip_tais', skipSeTait);
