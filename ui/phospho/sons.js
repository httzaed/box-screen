  // ── Petits bruits (synthétisés, aucun fichier) ── Maj + B : couper ou remettre le son
  let actx = null, master = null, noiseBuf = null, muted = false, lastSfx = 0;
  try { muted = localStorage.getItem('bonhomme-muted') === '1'; } catch (e) {}
  function ac() {
    if (!actx) {
      const C = window.AudioContext || window.webkitAudioContext;
      if (!C) return null;
      actx = new C();
      master = actx.createGain(); master.gain.value = 0.16;
      const comp = actx.createDynamicsCompressor();
      master.connect(comp); comp.connect(actx.destination);
      noiseBuf = actx.createBuffer(1, actx.sampleRate * 0.5, actx.sampleRate);
      const d = noiseBuf.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
    }
    if (actx.state === 'suspended') actx.resume().catch(() => {});
    return actx;
  }
  // Le navigateur n'autorise le son qu'après un clic ou une touche
  ['pointerdown', 'keydown'].forEach(t => window.addEventListener(t, () => { if (!muted) ac(); }, { passive: true }));
  function tone(t0, f0, f1, dur, type, vol) {
    const o = actx.createOscillator(), g = actx.createGain();
    o.type = type || 'square';
    o.frequency.setValueAtTime(f0, t0);
    if (f1 && f1 !== f0) o.frequency.exponentialRampToValueAtTime(f1, t0 + dur);
    g.gain.setValueAtTime(0.0001, t0);
    g.gain.exponentialRampToValueAtTime(vol || 0.4, t0 + 0.008);
    g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    o.connect(g); g.connect(master); o.start(t0); o.stop(t0 + dur + 0.03);
    return o;
  }
  function hiss(t0, dur, vol, freq) {
    const s = actx.createBufferSource(), f = actx.createBiquadFilter(), g = actx.createGain();
    s.buffer = noiseBuf; f.type = 'bandpass'; f.frequency.value = freq || 3000; f.Q.value = 0.8;
    g.gain.setValueAtTime(vol || 0.3, t0); g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    s.connect(f); f.connect(g); g.connect(master); s.start(t0); s.stop(t0 + dur + 0.02);
  }
  const babble = (t, n, lo, hi, step) => { for (let i = 0; i < n; i++) { const f = lo + Math.random() * (hi - lo); tone(t + i * step, f, f * (0.85 + Math.random() * 0.4), step * 0.9, 'square', 0.28); } };
  const SFX = {
    bip:      t => { tone(t, 880, 1180, 0.06, 'square', 0.25); tone(t + 0.08, 1180, 1320, 0.07, 'square', 0.22); },
    coucou:   t => babble(t, 5, 620, 1150, 0.07),
    victoire: t => { [523, 659, 784].forEach((f, i) => tone(t + i * 0.075, f, f, 0.07, 'square', 0.3)); tone(t + 0.225, 1047, 1047, 0.28, 'triangle', 0.4); hiss(t + 0.25, 0.18, 0.06, 7000); },
    grogne:   t => { const o = tone(t, 190, 120, 0.32, 'sawtooth', 0.3); const l = actx.createOscillator(), lg = actx.createGain(); l.frequency.value = 22; lg.gain.value = 18; l.connect(lg); lg.connect(o.frequency); l.start(t); l.stop(t + 0.34); },
    oh:       t => tone(t, 480, 1400, 0.13, 'sine', 0.45),
    ko:       t => { tone(t, 900, 80, 0.6, 'square', 0.3); hiss(t, 0.45, 0.12, 1800); },
    dodo:     t => { tone(t, 520, 330, 0.32, 'triangle', 0.3); tone(t + 0.4, 440, 260, 0.4, 'triangle', 0.22); },
    reveil:   t => { tone(t, 330, 660, 0.12, 'triangle', 0.3); tone(t + 0.13, 495, 990, 0.12, 'triangle', 0.3); },
    hop:      t => tone(t, 300, 980, 0.2, 'triangle', 0.4),
    boop:     t => { tone(t, 230, 110, 0.13, 'sine', 0.55); hiss(t, 0.05, 0.08, 600); },
    capuche:  t => { hiss(t, 0.14, 0.22, 2200); tone(t + 0.02, 520, 880, 0.1, 'sine', 0.18); },
    allume:   t => { hiss(t, 0.12, 0.2, 5000); tone(t + 0.05, 110, 1300, 0.38, 'sine', 0.25); bip(t + 0.45); },
    triste:   t => { tone(t, 392, 370, 0.22, 'triangle', 0.3); tone(t + 0.26, 349, 311, 0.45, 'triangle', 0.28); },
    chaud:    t => { hiss(t, 0.16, 0.14, 1400); hiss(t + 0.3, 0.16, 0.12, 1200); tone(t + 0.6, 420, 300, 0.2, 'sine', 0.2); },
    glitch:   t => { for (let i = 0; i < 4; i++) { hiss(t + i * 0.07, 0.04, 0.25, 2000 + Math.random() * 5000); tone(t + i * 0.07, 200 + Math.random() * 900, 0, 0.03, 'square', 0.15); } },
    baille:   t => { const o = tone(t, 260, 0, 0.75, 'sine', 0.28); o.frequency.linearRampToValueAtTime(470, t + 0.3); o.frequency.linearRampToValueAtTime(220, t + 0.75); },
    etoile:   t => { [1047, 1319, 1568, 2093].forEach((f, i) => tone(t + i * 0.06, f, f, 0.12, 'triangle', 0.22)); hiss(t + 0.2, 0.25, 0.05, 9000); },
    tournis:  t => { const o = tone(t, 700, 250, 0.7, 'sine', 0.25); const l = actx.createOscillator(), lg = actx.createGain(); l.frequency.value = 9; lg.gain.value = 60; l.connect(lg); lg.connect(o.frequency); l.start(t); l.stop(t + 0.72); },
    hein:     t => { tone(t, 380, 420, 0.1, 'sine', 0.3); tone(t + 0.14, 420, 640, 0.14, 'sine', 0.3); },
    ouf:      t => { hiss(t, 0.35, 0.18, 900); tone(t + 0.05, 330, 220, 0.3, 'sine', 0.15); },
    paf:      t => { hiss(t, 0.06, 0.4, 2500); tone(t, 160, 90, 0.12, 'sine', 0.4); tone(t + 0.18, 300, 260, 0.25, 'triangle', 0.18); },
    applaudit: t => { for (let i = 0; i < 9; i++) hiss(t + i * 0.09 + Math.random() * 0.03, 0.05, 0.22, 1500 + Math.random() * 2500); tone(t + 0.85, 784, 1047, 0.2, 'triangle', 0.18); },
    rire:     t => { [620, 560, 500, 440].forEach((f, i) => tone(t + i * 0.12, f, f * 0.9, 0.09, 'square', 0.2)); },
    gene:     t => { tone(t, 300, 360, 0.18, 'sine', 0.22); tone(t + 0.2, 340, 300, 0.2, 'sine', 0.18); },
    cafe:     t => { hiss(t, 0.3, 0.14, 1200); tone(t + 0.35, 520, 780, 0.12, 'sine', 0.2); },
    fete:     t => { SFX.victoire(t); [1319, 1568, 2093].forEach((f, i) => tone(t + 0.45 + i * 0.07, f, f, 0.1, 'square', 0.18)); hiss(t + 0.5, 0.4, 0.06, 8000); },
    eteint:   t => { tone(t, 1100, 90, 0.3, 'sine', 0.3); hiss(t + 0.25, 0.06, 0.12, 4000); },
    atchoum:  t => { hiss(t, 0.16, 0.4, 3200); tone(t, 900, 240, 0.16, 'square', 0.22); hiss(t + 0.05, 0.22, 0.14, 6500); },
    siffle:   t => { [[1175, 1397], [1397, 1175], [1047, 1319], [1319, 1568]].forEach((n, i) => tone(t + i * 0.19, n[0], n[1], 0.16, 'sine', 0.2)); },
    essouffle: t => { [0, 0.42, 0.84].forEach((d, i) => hiss(t + d, 0.2, 0.16 - i * 0.03, 1000)); },
    pleure:   t => { [520, 440, 392].forEach((f, i) => { const o = tone(t + i * 0.24, f, f * 0.82, 0.2, 'triangle', 0.24); const l = actx.createOscillator(), lg = actx.createGain(); l.frequency.value = 14; lg.gain.value = 22; l.connect(lg); lg.connect(o.frequency); l.start(t + i * 0.24); l.stop(t + i * 0.24 + 0.22); }); },
    frime:    t => { tone(t, 392, 392, 0.09, 'triangle', 0.26); tone(t + 0.12, 587, 784, 0.2, 'triangle', 0.26); },
    garde:    t => { tone(t, 330, 330, 0.07, 'square', 0.22); tone(t + 0.09, 440, 440, 0.07, 'square', 0.22); tone(t + 0.18, 660, 660, 0.16, 'square', 0.24); }
  };
  function bip(t) { SFX.bip(t); }
  function sfx(name, force) {
    if ((muted && !force) || root.hidden || document.hidden || !SFX[name]) return;
    const c = ac();
    if (!c || c.state !== 'running') return;
    const n = now(); if (n - lastSfx < 180) return; lastSfx = n;
    try { SFX[name](c.currentTime + 0.01); } catch (e) {}
  }

