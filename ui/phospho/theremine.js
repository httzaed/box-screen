  // ── Thérémine ── la nuit, Phospho prend des leçons en secret (phospho_theremine.py). Le matin, il montre.
  // Le son est fabriqué ici : un seul oscillateur qui glisse d'une note à l'autre, comme le vrai instrument.
  // Son niveau (0 débutant, 1 très bon) règle tout : justesse, glissades, tremblement, couacs, vibrato, notes détachées.
  // Déroulé : il annonce (bulle), il joue, il salue et dit sa phrase. Le serveur apprend que c'est joué.
  // Pas de son possible (page jamais cliquée, ou Maj + B) : il le dit et attend, puis joue dès que le son revient.
  const thGauss = () => (Math.random() + Math.random() + Math.random() - 1.5) * 2;      // tirage en cloche, écart-type 1
  const thEvent = on => { try { window.dispatchEvent(new CustomEvent('phospho-theremine', { detail: { on, n: th.show ? th.show.n : 0 } })); } catch (e) {} };
  const thLater = (fn, ms) => { const id = setTimeout(fn, ms); th.timers.push(id); return id; };
  const thReady = () => !muted && actx && actx.state === 'running' && !root.hidden && !visiting && !document.hidden;
  async function thShow(replay) {
    if (th.on || root.hidden || visiting || litDort()) return false;    // il dort : il le montrera à son réveil (lit.js)
    let data = null;
    try { const r = await fetch('/api/phospho/theremine', { cache: 'no-store' }); if (r.ok) data = await r.json(); } catch (e) {}
    const show = data && data.spectacle;
    if (!show) { if (replay && data) say('Je ne sais pas encore en jouer. Tu me laisses une nuit, Hedi ?', 5000); return false; }
    if (!replay && show.vu) return false;
    if (th.on) return false;
    if (!muted) ac();
    // Un clic vient peut-être de rendre le son (clic sur le thérémine dans la chambre) : on lui laisse un instant
    if (!muted && actx && actx.state !== 'running') { try { await Promise.race([actx.resume(), new Promise(r => setTimeout(r, 1200))]); } catch (e) {} }
    if (th.on) return false;
    if (thReady()) { thDisarm(); thAnnounce(show); return true; }
    if (th.armed) { th.armed.show = show; return false; }               // il attend déjà le son : on garde la leçon la plus récente
    // Le navigateur ne laisse pas jouer de son avant un clic ou une touche : il prévient, puis il attend (3 h au plus)
    say(muted ? 'J\'ai un truc à te montrer, Hedi. Mais tu m\'as coupé le son. Maj + B ?' : 'J\'ai appris un truc cette nuit, Hedi. Clique sur moi et je te montre ?', 15000);
    react('content', 'salut', 2600, 2, true, null);
    const armed = th.armed = { show, until: now() + 3 * 3600000, id: 0 };
    armed.id = setInterval(() => {
      if (th.armed !== armed || now() > armed.until) { clearInterval(armed.id); if (th.armed === armed) th.armed = null; return; }
      if (!th.on && thReady() && !dragging && !splash && !lyr.on && !litDort()) { const s = armed.show; thDisarm(); thAnnounce(s); }
    }, 400);
    return false;
  }
  function thDisarm() { if (th.armed) { clearInterval(th.armed.id); th.armed = null; } }
  function thAnnounce(show, tries) {
    if (th.on && th.show !== show) return;
    th.on = true; th.show = show;
    if (voiceLevel() !== null && (tries || 0) < 40) { thLater(() => thAnnounce(show, (tries || 0) + 1), 500); return; }   // il finit sa phrase d'abord
    const talk = clamp(1500 + String(show.annonce || '').length * 45, 2800, 6500);
    hideBulle();
    say(show.annonce || '', talk + 900, 'Thérémine · leçon ' + show.n);
    th.state = { face: 'fier', pose: 'presente' };
    thEvent(true);
    thLater(() => thPlay(show), talk);
  }
  function thPlay(show) {
    const c = muted ? null : ac();
    if (!c || c.state !== 'running' || !Array.isArray(show.notes) || !show.notes.length) { thStop(false); return; }
    const L = clamp(+show.niveau || 0, 0, 1), bad = 1 - L, beat = 60 / clamp(+show.tempo || 100, 30, 300);
    const sd = 5 + 68 * Math.pow(bad, 1.5);                     // écart de justesse, en centièmes de demi-ton
    const tau = clamp(+show.glisse || 0.05, 0.01, 2) * (1 + 1.4 * bad) / 3;   // glissade entre deux notes
    const jit = 0.07 * bad * bad, tremble = 10 * bad * bad, forced = clamp(+show.vibrato || 0, 0, 1), peak = 0.8;
    const osc = c.createOscillator(), lp = c.createBiquadFilter(), vca = c.createGain();
    const vib = c.createOscillator(), vibG = c.createGain(), drift = c.createOscillator(), driftG = c.createGain();
    osc.setPeriodicWave(c.createPeriodicWave(new Float32Array(6), new Float32Array([0, 1, 0.42, 0.2, 0.09, 0.04])));
    lp.type = 'lowpass'; lp.frequency.value = 2600; lp.Q.value = 0.4;
    vca.gain.value = 0;
    vib.frequency.value = 7.4 - 2 * L; vibG.gain.value = tremble;          // un débutant tremble vite, un bon joueur vibre lentement
    drift.frequency.value = 0.9; driftG.gain.value = 34 * Math.pow(bad, 1.5);   // la main qui flotte
    vib.connect(vibG); vibG.connect(osc.detune); drift.connect(driftG); driftG.connect(osc.detune);
    osc.connect(lp); lp.connect(vca); vca.connect(master);
    const t0 = c.currentTime + 0.7, line = [];
    // L'heure de chaque note d'abord (un débutant n'est pas tout à fait en rythme), le son ensuite
    let t = t0, lo = 127, hi = 0, first = true;
    const ev = show.notes.map(([midi, beats], k) => {
      const dur = Math.max(0.05, (+beats || 1) * beat);
      const late = k && midi != null ? clamp(thGauss() * jit, -0.08, 0.08) * Math.min(1, dur / 0.4) : 0;
      const e = { m: midi == null ? null : +midi, t: t + late };
      t += dur; return e;
    });
    ev.forEach((e, k) => { e.end = ev[k + 1] ? ev[k + 1].t : t; e.d = Math.max(0.04, e.end - e.t); });
    ev.forEach((e, k) => {
      const next = ev[k + 1];
      if (e.m == null) {
        vca.gain.setTargetAtTime(0, Math.max(t0, e.t - 0.04), 0.03);
        line.push({ t: e.t, d: e.d, m: null, v: 0 }); return;
      }
      const err = thGauss() * sd, f = 440 * Math.pow(2, (e.m - 69 + err / 100) / 12), vol = 1 - 0.35 * bad * Math.random();
      lo = Math.min(lo, e.m); hi = Math.max(hi, e.m);
      if (first) { osc.frequency.setValueAtTime(f * Math.pow(2, -(1 + 5 * bad) / 12), t0 - 0.3); first = false; }   // il arrive par en dessous
      osc.frequency.setTargetAtTime(f, e.t, tau);
      if (e.d > 0.3 && Math.random() < 0.1 * bad * bad) {         // couac : la main part trop près de l'antenne
        const tq = e.t + e.d * 0.35;
        osc.frequency.setTargetAtTime(f * 1.85, tq, 0.012); osc.frequency.setTargetAtTime(f, tq + 0.07, 0.03 + 0.05 * bad);
      } else if (e.d > 0.35 && Math.abs(err) > 8) {               // il entend que c'est faux et corrige, plus ou moins bien
        const keep = 0.15 + 0.55 * bad;
        osc.frequency.setTargetAtTime(440 * Math.pow(2, (e.m - 69 + err * keep / 100) / 12), e.t + Math.min(e.d * 0.45, 0.25 + 0.5 * bad), 0.06 + 0.2 * bad);
      }
      vca.gain.setTargetAtTime(peak * vol, e.t, 0.03 + 0.03 * bad);
      // entre deux notes : même note = il coupe le son ; note différente = un bon joueur détache, un débutant bave
      if (next && next.m != null) {
        const same = next.m === e.m, dip = same ? 0.04 : e.d <= 0.6 ? 0.85 - 0.55 * L : 0.92 - 0.3 * L;
        vca.gain.setTargetAtTime(peak * vol * dip, Math.max(e.t + e.d * 0.5, e.end - (same ? 0.07 : 0.05)), 0.018);
      }
      const depth = e.d > 0.55 ? (forced ? 16 + 40 * forced : 4 + 22 * L) : 0;
      vibG.gain.setTargetAtTime(tremble, e.t, 0.03);
      if (depth) vibG.gain.setTargetAtTime(tremble + depth, e.t + 0.2 + 0.12 * L, 0.12);
      line.push({ t: e.t, d: e.d, m: e.m, v: vol, vib: depth });
    });
    vca.gain.setTargetAtTime(0, t - 0.06, 0.14);
    const stopAt = t + 0.9;
    [osc, vib, drift].forEach(o => { o.start(t0 - 0.35); o.stop(stopAt); });
    osc.onended = () => { try { vca.disconnect(); } catch (e) {} };
    th.nodes = { c, osc, vca, vib, drift };
    th.line = line; th.i = 0; th.lo = lo; th.hi = Math.max(hi, lo + 7); th.vol = 0;
    th.state = { face: L < 0.3 ? 'stress' : L < 0.6 ? 'applique' : L < 0.8 ? 'concentre' : 'kiffe', pose: 'theremine' };
    if (!show.vu) fetch('/api/phospho/theremine', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ joue: show.n }) }).catch(() => {});
    thLater(() => thBow(show, L), Math.max(0, (t + 0.35 - c.currentTime) * 1000));
  }
  function thBow(show, L) {
    th.nodes = null; th.vol = 0;
    th.state = { face: L < 0.3 ? 'gene' : 'fier', pose: 'reverence' };
    thLater(() => { say(show.apres || '', 7000, 'Thérémine · leçon ' + show.n); th.state = { face: L < 0.3 ? 'gene' : 'content', pose: 'repos' }; }, 1500);
    thLater(() => thStop(false, true), 3200);
  }
  // Fin du spectacle. cut : on l'a attrapé en plein morceau. done : il est allé au bout.
  function thStop(cut, done) {
    th.timers.forEach(clearTimeout); th.timers = [];
    const n = th.nodes; th.nodes = null;
    if (n) {
      try {
        const ct = n.c.currentTime;
        n.vca.gain.cancelScheduledValues(ct); n.vca.gain.setTargetAtTime(0, ct, 0.03);
        n.osc.frequency.cancelScheduledValues(ct);
        if (cut) n.osc.frequency.setTargetAtTime(n.osc.frequency.value * 2.4, ct, 0.02);     // un dernier couac
        [n.osc, n.vib, n.drift].forEach(o => o.stop(ct + 0.3));
      } catch (e) {}
    }
    const was = th.on;
    th.on = false; th.state = null; th.line = []; th.vol = 0;
    if (was) thEvent(false);
    if (was && !done && !cut) hideBulle();
    th.show = null;
  }
  // Ses mains : la droite s'approche de l'antenne quand la note monte, la gauche se lève quand le son est fort
  function thHands(target, t, dt) {
    const c = th.nodes && th.nodes.c, line = th.line;
    let seg = null;
    if (c && line.length) {
      const ct = c.currentTime;
      while (th.i < line.length - 1 && ct >= line[th.i + 1].t) th.i++;
      if (ct >= line[0].t - 0.25 && ct < line[line.length - 1].t + line[line.length - 1].d) seg = line[th.i];
    }
    const k = Math.min(1, 0.22 * dt);
    if (seg && seg.m != null) th.pitch += ((seg.m - th.lo) / (th.hi - th.lo) - th.pitch) * k;
    th.vol += ((seg && seg.m != null ? seg.v : 0) - th.vol) * k;
    th.vib += ((seg && seg.vib ? 1 : 0) - th.vib) * Math.min(1, 0.1 * dt);
    const wob = reduce.matches ? 0 : Math.sin(t / 26) * (1.5 + 5 * th.vib) * th.vol;
    target.ar = 24 - 26 * th.pitch;
    target.er = -108 - 18 * th.pitch + wob;
    target.al = 38 + 8 * th.vol;
    target.el = 24 - 52 * th.vol;
    target.hd = -5 + 4 * th.pitch + (reduce.matches ? 0 : 1.5 * Math.sin(t / 640));
    target.sq = 0.08 + 0.1 * th.vol;
  }
  window.theremine = { show: () => thShow(true), stop: () => thStop(false), get on() { return th.on; } };


  window.phospho = window.bonhomme = { react: (face, pose, ms) => react(face, pose, ms, 5), sfx: n => sfx(n, true), el: root,
    dire: (text, ms) => say(String(text || ''), ms || 6000),           // une bulle, sans voix (conseil d'avant-match, capsule)
    etats: Object.keys(FACE), poses: Object.keys(POSES),
    lyrics: (on, d) => { if (d) lyr.data = d; on ? lyricsOpen() : lyricsClose(); },
    // retard du beat à compenser (ms) : à augmenter s'il danse en retard, à baisser s'il est en avance
    // avance d'affichage en ms (20 par défaut) : à augmenter s'il paraît en retard, à baisser (ou négatif, casque Bluetooth) s'il paraît en avance
    avance: ms => { if (ms == null) return lead; lead = clamp(+ms || 0, -300, 300); try { localStorage.setItem('phospho-avance', String(lead)); } catch (e) {} return lead; },
    pas: () => Object.keys(DANCES), danse: m => { if (DANCES[m]) { prevMove = danceMove; danceMove = m; moveSince = beatPos(); } return danceMove; },
    musique: () => ({ eFast: +eFast.toFixed(3), eSlow: +eSlow.toFixed(3), basses: +bFast.toFixed(3), section, bpm: Math.round(bpmNow()), pas: danceMove, famille: poolName(),
      calage: timed ? 'horodaté par le serveur' : 'estimé', attenteMoyenneMs: Math.round(transit), avanceMs: lead }),
    lyricsData: d => { noteMedia(d); lyr.data = d; renderTv(d); },
    dire: (t, ms) => say(t, ms),
    // petites scènes à rejouer à la main : phospho.scene('eternue'). Sans nom : la liste.
    scene: n => { const S = { tape: whack, essuie: wipe, eternue: sneeze, reveil: wakeUp, squats: () => chain([['effort', 'sport', 4200, null], ['essouffle', 'essouffle', 2600, 'essouffle']], 5), pantin: () => chain([['content', 'pantin', 4200, null], ['essouffle', 'essouffle', 2600, 'essouffle']], 5) }; if (S[n]) S[n](); return Object.keys(S); },
    perso: () => ({ confiance: Math.round(trust), assis: sitNow, clutch: !!clutchAt, victoires: +(localStorage.getItem('phospho-victoires') || 0), etat: lastSig, occupation: occ ? occ.pose : null }),
    lecture: () => ({ infos: mediaKnown(), morceau: mediaActive, enLecture: mediaPlaying(), danse: musicOn() }) };
  if (typeof window.lyricsOnlyRefresh === 'function') window.lyricsOnlyRefresh();
  setFace('neutre'); setHood();

