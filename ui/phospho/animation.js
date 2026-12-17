  // ── Boucle d'animation : ressort vers la pose voulue, respiration, coucou ──
  let lastT = performance.now();
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const L1 = 30, L2 = 36;                                 // cuisse, tibia (unités du dessin)
  // Jambe en cinématique inverse : la hanche bouge, la cheville vise le sol, le genou plie vers l'extérieur
  function legIK(side, hx, hipX, hipY, footOff, lift, swing, thigh, shin, shoe) {
    let ax = hx + footOff, ay = 466 - lift;
    if (swing) { const a = swing * Math.PI / 180, dx = ax - hipX, dy = ay - hipY; ax = hipX + dx * Math.cos(a) - dy * Math.sin(a); ay = hipY + dx * Math.sin(a) + dy * Math.cos(a); }
    let dx = ax - hipX, dy = ay - hipY, d = Math.hypot(dx, dy);
    const dmax = L1 + L2 - 0.01;
    if (d > dmax) { ax = hipX + dx / d * dmax; ay = hipY + dy / d * dmax; dx = ax - hipX; dy = ay - hipY; d = dmax; }
    d = Math.max(d, 8);
    const base = Math.atan2(dy, dx), alpha = Math.acos(clamp((L1 * L1 + d * d - L2 * L2) / (2 * L1 * d), -1, 1));
    const ka = base + (side < 0 ? alpha : -alpha);
    const kx = hipX + L1 * Math.cos(ka), ky = hipY + L1 * Math.sin(ka);
    const deg = (x, y) => Math.atan2(-x, y) * 180 / Math.PI;
    thigh.setAttribute('transform', `translate(${(hipX - hx).toFixed(2)} ${(hipY - 400).toFixed(2)}) rotate(${deg(kx - hipX, ky - hipY).toFixed(2)} ${hx} 400)`);
    shin.setAttribute('transform', `translate(${(kx - hx).toFixed(2)} ${(ky - 430).toFixed(2)}) rotate(${deg(ax - kx, ay - ky).toFixed(2)} ${hx} 430)`);
    const tilt = lift > 1 ? -side * Math.min(18, lift * 1.2) : 0;   // pied levé : la pointe s'incline un peu
    shoe.setAttribute('transform', `translate(${(ax - hx).toFixed(2)} ${(ay - 466).toFixed(2)}) rotate(${tilt.toFixed(1)} ${hx} 466)`);
  }
  // Jambe assise, vue de face : la cuisse vient vers nous (très courte à l'écran), le tibia pend et se balance
  function legSit(side, hx, hipX, hipY, s, ph, amp, thigh, shin, shoe) {
    const ts = 1 - 0.72 * s, sw = Math.sin(ph) * amp;
    const kx = hipX + side * 3 * s, ky = hipY + 30 * ts;
    const k = 1 - s * (0.18 + 0.1 * sw);                     // pied qui part vers l'avant : le tibia paraît plus court
    const th = -side * s * (5 + 6 * sw);                      // un peu écartés vers l'extérieur
    const r = th * Math.PI / 180, ax = kx - Math.sin(r) * 36 * k, ay = ky + Math.cos(r) * 36 * k;
    thigh.setAttribute('transform', `translate(${(hipX - hx).toFixed(2)} ${(hipY - 400).toFixed(2)}) translate(${hx} 400) scale(1 ${ts.toFixed(3)}) translate(${-hx} -400)`);
    shin.setAttribute('transform', `translate(${(kx - hx).toFixed(2)} ${(ky - 430).toFixed(2)}) rotate(${th.toFixed(2)} ${hx} 430) translate(${hx} 430) scale(1 ${k.toFixed(3)}) translate(${-hx} -430)`);
    const sc = 1 - 0.1 * s + 0.07 * s * sw;
    shoe.setAttribute('transform', `translate(${(ax - hx).toFixed(2)} ${(ay - 466).toFixed(2)}) rotate(${(-side * 7 * s).toFixed(1)} ${hx} 466) translate(${hx} 466) scale(${sc.toFixed(3)}) translate(${-hx} -466)`);
  }
  let swingPh = 0, leanS = 0, antLen = 1, antKickAt = 0, antPerkUntil = 0, antBounceUntil = 0, shyUntil = 0, shyDir = 1, blushUntil = 0;
  // L'antenne trahit toujours ce qu'il ressent, même quand il essaie d'avoir l'air digne, brave ou indifférent
  //   rest : angle de repos (0 = penchée comme d'habitude, -26 = bien droite, + = qui tombe) ; len : longueur ; trem : tremblement ; hop : rebonds
  function antMood(w) {
    const f = w.face, p = w.pose, n = now();
    if (n < antPerkUntil) return { rest: -26, len: 1.1, glow: 1.25 };                       // dressée : « c'est MON morceau »
    if (n < antBounceUntil) return { rest: -14, len: 1.06, hop: 1.4, glow: 1.15 };           // elle rebondit : il est refait
    if (n < shyUntil) return { rest: shyDir * 24, len: 1 };                                   // il détourne les yeux… l'antenne, elle, se tend vers toi
    if (p === 'cordons') return { rest: -10, len: 1.02, trem: 1 };
    if (f === 'stress') return { rest: -12, len: 1.04, trem: 0.7 };
    if (f === 'inquiet' || f === 'surpris' || f === 'ouf') return { rest: -20, len: 1.06, trem: 0.35 };
    if (f === 'rage') return { rest: -8, len: 1.03, trem: 1.2 };                              // elle vibre de colère
    if (f === 'prie') return { rest: -12, len: 1.04, trem: 0.7 };
    if (f === 'triste' || f === 'ko' || f === 'pleure' || p === 'abattu') return { rest: 72, len: 0.92 };      // elle tombe
    if (f === 'dodo') return { rest: 62, len: 0.93 };
    if (f === 'essouffle') return { rest: 34, len: 0.96 };
    if (f === 'veille' || f === 'fatigue' || f === 'ennui') return { rest: 42, len: 0.96 };
    if (f === 'gene') return { rest: 10 * Math.sin(n / 170), len: 0.98 };                    // elle se tortille
    if (speaking) return { rest: -9, len: 1.03 };
    if (f === 'ecoute' || f === 'confus' || f === 'micro') return { rest: -16, len: 1.04 };
    if (f === 'reflechit') return { rest: 14 * Math.sin(n / 520), len: 1.02 };              // elle cherche
    if (f === 'determine') return { rest: -22, len: 1.06 };
    if (f === 'rock') return { rest: -8, len: 1.05, hop: 1.5 };
    if (p === 'danse' && (favOn() || tasteOn())) return { rest: -24, len: 1.08, hop: 0.7, glow: 1.2 };
    if (f === 'victoire' || f === 'fete' || f === 'etoiles' || f === 'supporter') return { rest: -10, len: 1.05, hop: 1.2 };
    if (f === 'content' || f === 'rire' || f === 'kiffe' || f === 'fier' || f === 'clin' || f === 'frime' || f === 'sifflote' || f === 'miam' || f === 'langue') return { rest: -4, len: 1, hop: 0.45 };
    if (f === 'concentre') return { rest: -4, len: 1 };
    return { rest: 0, len: 1 };
  }
  // ── Timidité et confiance ── la confiance monte doucement : temps passé près de lui, petits clics, victoires, morceaux partagés
  let trust = 10;
  try { const v = localStorage.getItem('phospho-confiance'); if (v !== null && v !== '' && isFinite(+v)) trust = clamp(+v, 0, 100); } catch (e) {}
  function trustAdd(n) { trust = clamp(trust + n, 0, 100); try { localStorage.setItem('phospho-confiance', String(Math.round(trust * 10) / 10)); } catch (e) {} }
  function cursorNear() {
    const cx = pos.x + W * 0.5, cy = pos.y + H * 0.34, dx = mouseX - cx, dy = mouseY - cy;
    return { dx, dy, d: Math.hypot(dx, dy), R: Math.max(110, W * 0.9) };
  }
  // ── Son morceau chouchou ── choisi en secret parmi ceux que tu écoutes souvent (jamais annoncé)
  let gouts = {}, tasteSeen = null, blushSeen = null;
  const isFav = () => !gameForMood() && gouts.affinite === 'chouchou';
  const favOn = () => musicOn() && isFav();
  const tasteOn = () => !gameForMood() && musicOn() && gouts.affinite === 'artiste_du_mois';

  function applyGouts(state) {
    gouts = state || {};
    window.dispatchEvent(new CustomEvent('boxscreen:gouts', { detail: gouts }));   // Skip danse sur certains morceaux (chambre/skip_danse.js)
    const reaction = gouts.reaction;
    if (reaction && reaction.id !== tasteSeen && !gameForMood() && !lyr.on) {
      tasteSeen = reaction.id;
      react('grimace', 'bouche_oreilles', 2000, 3, true, null);
      setTimeout(() => {
        if (gouts.affinite === 'pas_son_truc' && !gameForMood() && !lyr.on) {
          react('ouf', 'hausse_epaules', 800, 3, true, null);
        }
      }, 2000);
    }
    if (gouts.rougit && gouts.rougit !== blushSeen && !gameForMood()) {
      blushSeen = gouts.rougit;
      blushUntil = now() + 1800;
      react('gene', wanted().pose, 1400, 3, true, null);
    }
  }

  async function postGouts(path, body) {
    const response = await fetch('/api/phospho/gouts/' + path, {method: 'POST',
      headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Tirage indisponible.');
    applyGouts(result.gouts);
    return result;
  }

  let importingFav = false;
  async function chooseFav() {
    if (importingFav) return;
    importingFav = true;
    try {
      const favorite = JSON.parse(localStorage.getItem('phospho-chouchou') || 'null');
      if (favorite?.artist && favorite?.title) {
        await postGouts('chouchou', favorite);
        localStorage.removeItem('phospho-chouchou');
      }
    } catch (e) {} finally {
      importingFav = false;
    }
  }
  chooseFav();

  const tasteButton = document.getElementById('phospho-gouts-tirage');
  tasteButton.addEventListener('click', async () => {
    tasteButton.disabled = true;
    const feedback = document.getElementById('phospho-feedback');
    try {
      const result = await postGouts('tirage', {});
      feedback.textContent = result.changed ? 'Nouveau tirage effectué.' : 'Aucun autre choix disponible pour ce mois.';
    } catch (err) {
      feedback.textContent = err.message;
    } finally {
      tasteButton.disabled = false;
    }
  });
  const pickOne = a => a[Math.floor(Math.random() * a.length)];
  // Ressort amorti (mouvements secondaires)
  function spring(pos, vel, target, k, damp, dt) { vel += (target - pos) * k * dt; vel *= Math.pow(damp, dt); return [pos + vel * dt, vel]; }

  let voiceLevels = null, voiceEvents = 0, mouth = 0, speaking = false;
  let mouthFace = null, mouthNodes = [], mouthCenter = 192;

  function animateMouth(face, level, dt) {
    if (mouthFace && (level === null || mouthFace !== face)) {
      for (const node of mouthNodes) {
        node.removeAttribute('visibility');
        if (node.dataset.mouth === 'open') node.removeAttribute('transform');
      }
      mouthFace = null;
      G.talk.setAttribute('display', 'none');
    }
    if (level === null) { mouth = 0; return; }
    if (!mouthFace) {
      mouthFace = face;
      mouthNodes = Array.from(faces[face].querySelectorAll('[data-mouth]'));
      const open = mouthNodes.find(node => node.dataset.mouth === 'open');
      if (open) {
        const bounds = open.getBBox();
        mouthCenter = bounds.y + bounds.height / 2;
      } else {
        for (const node of mouthNodes) node.setAttribute('visibility', 'hidden');
        G.talk.setAttribute('display', 'inline');
      }
    }
    mouth += (level - mouth) * (1 - Math.exp(-dt / (level > mouth ? 0.8 : 2)));
    for (const node of mouthNodes) {
      if (node.dataset.mouth === 'open') {
        node.setAttribute('transform', `translate(0 ${mouthCenter}) scale(1 ${0.25 + 0.75 * mouth}) translate(0 ${-mouthCenter})`);
      }
    }
    G.talk.setAttribute('ry', (3 + 12 * mouth).toFixed(1));
  }
  window.addEventListener('phospho-voice-levels', e => {
    voiceEvents++;
    voiceLevels = e.detail;
  });
  function voiceLevel() {
    if (!voiceLevels) return null;
    const i = Math.max(0, Math.floor((Date.now() - voiceLevels.t0) / voiceLevels.step));
    return i < voiceLevels.levels.length ? Number(voiceLevels.levels[i]) / 9 : null;
  }

  function frame(t) {
    const dt = Math.min(3, (t - lastT) / 16.67); lastT = t;
    updateMusic(dt);
    let w = wanted();
    const level = voiceLevel();
    const playing = inRound || dead || (hud.shop && now() - hudSeen < 8000);
    speaking = level !== null && !playing && !offline && !root.hidden && !lyr.on && w.face !== 'ko' && w.face !== 'glitch';
    if (speaking && (w.face === 'veille' || w.face === 'dodo')) {
      lastActivity = now();
      w = {...w, face: 'neutre'};
    }
    const P = POSES[w.pose] || POSES.repos;
    const sig = w.face + '|' + w.pose;
    if (sig !== lastSig) { soundFor(lastSig, w); lastSig = sig; }
    setFace(w.face); setHood();
    const target = Object.assign({}, POSES.repos, P);
    const dancing = w.pose === 'danse' && !reduce.matches;
    updateDanceMood(dancing && !document.hidden && !root.hidden && !gameForMood(), t);
    // longue danse (1 min 30 ou plus) : quand la musique s'arrête pour de bon, il reprend son souffle
    if (dancing) { if (!danceRunAt || t - danceRunLast > 2500) danceRunAt = t; danceRunLast = t; }
    else if (danceRunAt && t - danceRunLast > 2500) {
      const dur = danceRunLast - danceRunAt; danceRunAt = 0;
      if (dur > 90000 && !musicOn() && !lyr.on && !gameForMood() && !dragging) react('essouffle', 'essouffle', clamp(dur / 30, 3200, 7000), 2, true);
    }
    // après une vanne, il tire la langue
    if (wasSpeaking && !speaking && speechMood === 'taquin' && !gameForMood() && !lyr.on) react('langue', w.pose === 'assis' ? 'assis' : 'repos', 1300, 2, true);
    if (wasSpeaking && !speaking) speechMood = null;
    wasSpeaking = speaking;
    let robot = false; feetCmd = null;
    if (dancing) { const d = dancePose(); robot = d.robot; feetCmd = d.feet || null; delete d.robot; delete d.feet; Object.assign(target, d); }
    if (alertJump > 0) {                                                 // saut d'une alerte dorée (0,65 s)
      target.y = Math.min(target.y, -34 * Math.sin(Math.PI * alertJump)); target.al = 120; target.ar = -120; target.el = 10; target.er = 10;
      alertJump = Math.max(0, alertJump - dt * 16.67 / 650);
    }
    if (dropJump > 0) { target.y = Math.min(target.y, -30 * Math.sin(Math.PI * dropJump)); target.al = 120; target.ar = -120; target.el = 10; target.er = 10; }
    if (w.pose === 'salut') target.er += Math.sin(t / 110) * 26;
    if (w.pose === 'flex') { target.el += Math.sin(t / 150) * 10; target.er += Math.sin(t / 150 + 1.2) * 10; }
    if (w.pose === 'gratte') target.el += Math.sin(t / 70) * 12;
    if (w.pose === 'tapote') target.hr = 6 * Math.max(0, Math.sin(t / 110));
    if (w.pose === 'etourdi') { target.rot = 6 * Math.sin(t / 260); target.hd = -9 * Math.sin(t / 260 + 0.6); }
    if (w.pose === 'encourage') { const s = Math.sin(t / 170); target.al += 22 * s; target.ar += 22 * s; target.y = -6 * Math.abs(Math.sin(t / 340)); }
    if (w.pose === 'compte') target.er += 14 * Math.max(0, Math.sin(t / 120));
    if (w.pose === 'effort') { target.rot = 1.5 * Math.sin(t / 45); target.sq += 0.1 * Math.sin(t / 70); }
    if (w.pose === 'rire') { target.sq += 0.3 * Math.abs(Math.sin(t / 95)); target.rot = 2 * Math.sin(t / 190); }
    if (w.pose === 'fete') { target.y = -16 * Math.abs(Math.sin(t / 200)); target.al += 15 * Math.sin(t / 150); target.ar -= 15 * Math.sin(t / 150); }
    // ── Lot « états, visages, danses » : ce qui bouge dans chaque nouvelle pose ──
    if (w.pose === 'menton') { target.hd += 2 * Math.sin(t / 900); target.er += 6 * Math.pow(Math.max(0, Math.sin(t / 330)), 4); }   // il se tapote le menton
    if (w.pose === 'essouffle') { const br = Math.sin(t / 240); target.sq += 0.14 * br; target.nd += 0.14 * br; }
    if (w.pose === 'sport') target.sq = 0.5 + 0.62 * Math.sin(t / 380);
    if (w.pose === 'pantin') { const o = 0.5 - 0.5 * Math.cos(t / 190); target.al = 20 + 118 * o; target.ar = -20 - 118 * o; target.ll = 7 * o; target.lr = -7 * o; target.y = -11 * Math.abs(Math.sin(t / 190)); }
    if (w.pose === 'essuie') { target.ar += 11 * Math.sin(t / 105); target.er += 20 * Math.cos(t / 105); }
    if (w.pose === 'tape_tele') { const k = Math.pow(Math.max(0, Math.sin(t / 230)), 8); target.ar -= 24 * k; target.er -= 6 * k; target.hd -= 6 * k; }
    if (w.pose === 'console') { target.el += 5 * Math.sin(t / 60); target.er += 5 * Math.sin(t / 47); target.rot = 2 * Math.sin(t / 500); }
    if (w.pose === 'lit') { const pt = (t % 6200) / 6200; if (pt > 0.9) target.er -= 34 * Math.sin(Math.PI * (pt - 0.9) / 0.1); }   // il tourne la page
    if (w.pose === 'yoyo') target.er += 7 * Math.cos(t / 210);
    if (w.pose === 'theremine') thHands(target, t, dt);
    if (w.pose === 'poches') { target.rot = 2.2 * Math.sin(t / 620); target.sq += 0.12 * Math.sin(t / 310); }                 // il se balance sur ses talons
    if (w.pose === 'rage') { target.rot = 1.8 * Math.sin(t / 38); const c = Math.abs(Math.sin(t / 90)); target.el -= 8 * c; target.er -= 8 * c; }
    if (w.pose === 'pleure') { const c = Math.abs(Math.sin(t / 130)); target.sq += 0.12 * c; target.nd = 0.25 * c; }           // sanglots
    if (w.pose === 'applaudit') { const c = Math.abs(Math.sin(t / 85)); target.al += 30 * c; target.ar -= 30 * c; target.el -= 14 * c; target.er -= 14 * c; }
    if (w.pose === 'garde') { target.sq += 0.22 * Math.abs(Math.sin(t / 170)); target.x = 3 * Math.sin(t / 340); const j = 12 * Math.sin(t / 170); target.el += j; target.er -= j; }
    if (w.pose === 'calin') { const c = Math.sin(t / 400); target.al += 6 * c; target.ar -= 6 * c; }
    if (w.pose === 'prie') target.sq += 0.05 * Math.sin(t / 60);
    // il parle : ses mains accompagnent ce qu'il dit, au rythme de sa voix
    if (speaking && (w.pose === 'repos' || w.pose === 'assis') && !reduce.matches) {
      const ph = t / 520, g = clamp(mouth, 0, 1);
      target.ar -= (16 + 30 * g) * (0.5 + 0.5 * Math.sin(ph)); target.er += 38 + 30 * g * Math.sin(ph * 1.7);
      target.al += (8 + 18 * g) * (0.5 + 0.5 * Math.sin(ph + 2.1)); target.el += 28 + 22 * g * Math.sin(ph * 1.3 + 1);
      target.hd += 2.5 * Math.sin(ph * 0.8);
    }
    if (sitNow && SIT_OK.has(w.pose)) target.sit = 1;                     // les petites réactions se font assis
    if (w.pose === 'assis' && w.face === 'veille') { target.hd += 7; target.al = 4; target.ar = -4; }   // il pique du nez sur son boîtier
    if (w.pose === 'assis' && w.face === 'dodo') { target.hd += 11 + 1.5 * Math.sin(t / 1100); target.nd = 0.5 + 0.2 * Math.sin(t / 1100); target.al = 3; target.ar = -3; target.sq += 0.1 * Math.sin(t / 1100); }   // gros dodo : il ronfle
    if (w.pose === 'couche') { const br = Math.sin(t / 1500); target.sq += 0.06 * br; target.hd += 1.2 * br; }   // au lit (lit.js) : il respire doucement
    if (w.pose === 'cordons') { const tug = Math.pow(Math.max(0, Math.sin(t / 700)), 10); target.el += 7 * tug; target.er += 7 * tug; target.sq += 0.06 * tug; }
    if (w.pose === 'hoche' && reaction) { const e = (now() - reaction.at) / 1000; target.nd = e > 0.2 && e < 1 ? Math.sin(Math.PI * (e - 0.2) / 0.8) : 0; target.sq += 0.12 * target.nd; }
    // confiance : une fois en confiance, c'est lui qui se penche vers ton curseur
    let leanT = 0;
    if (mouseX >= 0 && !dragging && !lyr.on && (w.pose === 'repos' || w.pose === 'assis') && (w.face === 'neutre' || w.face === 'fatigue' || w.face === 'content') && now() > shyUntil + 700) {
      const c = cursorNear();
      if (c.d < c.R * 1.6) leanT = Math.sign(c.dx) * (trust >= 70 ? 1 : trust >= 30 ? 0.35 : 0) * (1 - c.d / (c.R * 1.6));
    }
    leanS += (leanT - leanS) * Math.min(1, 0.05 * dt);
    target.rot += leanS * 6 * (1 - 0.6 * (target.sit || 0)); target.hd += leanS * 5;
    if (glanceUntil > now()) target.hd += glanceHd;
    try { target.hd += vueTete(); } catch (e) {}                          // sa tête se tourne vers toi (caméra, regard.js)
    if (w.pose === 'attrape') { target.ll -= dragVx * 0.6; target.lr -= dragVx * 0.6; target.rot += dragVx * 0.25; }
    if (!reduce.matches && (w.pose === 'repos' || w.pose === 'salut' || w.pose === 'assis')) target.sq += Math.sin(t / 420) * 0.12;
    if (now() - lastBeat > 1500 || dragging) swayTarget = 0;
    sway += (swayTarget - sway) * Math.min(1, 0.045 * dt);
    if (!reduce.matches && w.pose !== 'attente' && w.pose !== 'couche') target.hd += sway;   // au lit, sa tête ne suit pas la musique
    for (const k of KEYS) {
      if (k === 'spin') { cur.spin = target.spin || 0; continue; }          // le tour n'est pas amorti (il ne doit jamais tourner à l'envers)
      if (reduce.matches) { cur[k] = target[k]; vel[k] = 0; continue; }
      const arm = k === 'al' || k === 'ar' || k === 'el' || k === 'er';
      const kk = k === 'sq' || k === 'nd' ? 0.5 : robot ? (arm ? 0.3 : 0.45) : dancing ? (arm ? 0.11 : 0.3) : 0.16;
      vel[k] += (target[k] - cur[k]) * kk * dt;
      vel[k] *= Math.pow(0.7, dt);
      cur[k] += vel[k] * dt;
    }
    dragVx *= 0.85;
    const st = clamp(cur.sit, 0, 1);                        // assis sur le boîtier (0 debout → 1 assis)
    const sq = clamp(cur.sq, -0.4, 1.3), drop = sq * 13 * (1 - st) + st * 13;   // flexion : les hanches descendent, les genoux plient
    // tour sur lui-même : largeur écrasée, dos visible quand il est de dos
    const turn = Math.cos(2 * Math.PI * (cur.spin || 0)), sx = Math.abs(turn) < 0.05 ? (turn < 0 ? -0.05 : 0.05) : turn;
    const back = turn < 0;
    if (back !== shownBack) { shownBack = back; G.back.setAttribute('display', back ? 'inline' : 'none'); G.tback.setAttribute('display', back ? 'inline' : 'none'); }
    G.body.setAttribute('transform', `translate(0 ${(Math.min(0, cur.y) - clamp(cur.sit, 0, 1) * 16).toFixed(2)})`);   // assis : posé sur le boîtier, les pieds dans le vide
    G.upper.setAttribute('transform', `translate(${cur.x.toFixed(2)} ${drop.toFixed(2)}) rotate(${cur.rot.toFixed(2)} 200 400) translate(200 0) scale(${sx.toFixed(3)} 1) translate(-200 0)`);
    const legS = `translate(200 0) scale(${sx.toFixed(3)} 1) translate(-200 0)`;
    G.legl.setAttribute('transform', legS); G.legr.setAttribute('transform', legS);
    // pieds : plantés, sauf s'ils sont levés, commandés par le pas, ou si le corps est parti trop loin
    const kf = Math.min(1, 0.25 * dt);
    if (feetCmd && feetCmd.fl != null) { footL += (feetCmd.fl - footL) * Math.min(1, 0.35 * dt); footR += (feetCmd.fr - footR) * Math.min(1, 0.35 * dt); }
    else {
      const slideL = feetCmd && feetCmd.slide === 'L', slideR = feetCmd && feetCmd.slide === 'R';
      const followL = !dancing || slideL || cur.hl > 2 || Math.abs(cur.x - footL) > 16;
      const followR = !dancing || slideR || cur.hr > 2 || Math.abs(cur.x - footR) > 16;
      if (followL) footL += (cur.x - footL) * kf;
      if (followR) footR += (cur.x - footR) * kf;
    }
    const rr = cur.rot * Math.PI / 180, cr = Math.cos(rr), sr = Math.sin(rr);
    if (st > 0.02) {
      // assis : cuisses vues de face (raccourcies), tibias qui pendent et se balancent dans le vide, chacun à son rythme
      const amp = w.face === 'dodo' ? 0.04 : w.face === 'veille' ? 0.15 : w.face === 'kiffe' || w.face === 'content' ? 1.3 : OCC_POSES.has(w.pose) ? 0.7 : 1;
      swingPh += dt * 16.67 / 400 * (w.face === 'veille' || w.face === 'dodo' ? 0.4 : 1);
      legSit(-1, 170, 200 - 30 * cr + cur.x, 400 - 30 * sr + drop, st, swingPh, amp, G.thighl, G.shinl, G.shoel);
      legSit(1, 230, 200 + 30 * cr + cur.x, 400 + 30 * sr + drop, st, swingPh + 2.6, amp, G.thighr, G.shinr, G.shoer);
    } else {
      legIK(-1, 170, 200 - 30 * cr + cur.x, 400 - 30 * sr + drop, footL, Math.max(0, cur.hl), cur.ll, G.thighl, G.shinl, G.shoel);
      legIK(1, 230, 200 + 30 * cr + cur.x, 400 + 30 * sr + drop, footR, Math.max(0, cur.hr), cur.lr, G.thighr, G.shinr, G.shoer);
    }
    const so = clamp((st - 0.04) * 3.5, 0, 1);              // le boîtier apparaît juste avant qu'il s'assoie
    if ((so > 0) !== !!G.stool._on) { G.stool._on = so > 0; G.stool.setAttribute('display', so > 0 ? 'inline' : 'none'); }
    if (so > 0) {
      G.stool.setAttribute('opacity', so.toFixed(2)); G.stool.setAttribute('transform', `translate(0 ${((1 - so) * 16).toFixed(1)})`);
      G.stoolled.setAttribute('opacity', Math.sin(t / 230) * Math.sin(t / 1070) > 0.25 ? '1' : '.25');   // voyant du disque dur
    }
    G.blush.setAttribute('display', now() < blushUntil ? 'inline' : 'none');
    if (!reduce.matches) G.logo.setAttribute('transform', `translate(${((t / 140) % 8).toFixed(2)} 0)`);
    G.folds.setAttribute('transform', `translate(${(-cur.rot * 0.7).toFixed(2)} ${(clamp(cur.sq, -0.4, 1.3) * 2.5).toFixed(2)})`);
    G.head.setAttribute('transform', `translate(0 ${(cur.nd * 9).toFixed(2)}) rotate(${cur.hd.toFixed(2)} 200 276) translate(200 276) scale(1 ${(1 - cur.nd * 0.07).toFixed(3)}) translate(-200 -276)`);
    G.arml.setAttribute('transform', `rotate(${cur.al.toFixed(2)} 130 308)`);
    G.armr.setAttribute('transform', `rotate(${cur.ar.toFixed(2)} 270 308)`);
    G.forel.setAttribute('transform', `rotate(${(-cur.el).toFixed(2)} 130 342)`);   // coude : l'avant-bras plie vers le corps
    G.forer.setAttribute('transform', `rotate(${cur.er.toFixed(2)} 270 342)`);
    // mug : visible pour le café, toujours tenu droit quelle que soit la position du bras
    const mugOn = w.pose === 'cafe';
    if (mugOn !== G.mug._on) { G.mug._on = mugOn; G.mug.setAttribute('display', mugOn ? 'inline' : 'none'); }
    if (mugOn) G.mug.setAttribute('transform', `rotate(${(-(cur.ar + cur.er + cur.hd * 0)).toFixed(2)} 270 388)`);
    // livre, console, yoyo : visibles seulement pendant l'occupation
    const bookOn = w.pose === 'lit', consOn = w.pose === 'console', yoOn = w.pose === 'yoyo';
    if (bookOn !== G.book._on) { G.book._on = bookOn; G.book.setAttribute('display', bookOn ? 'inline' : 'none'); }
    if (consOn !== G.console._on) { G.console._on = consOn; G.console.setAttribute('display', consOn ? 'inline' : 'none'); }
    if (consOn) G.consled.setAttribute('opacity', Math.sin(t / 90) * Math.sin(t / 410) > 0 ? '1' : '.3');
    if (yoOn !== G.yoyo._on) { G.yoyo._on = yoOn; G.yoyo.setAttribute('display', yoOn ? 'inline' : 'none'); }
    if (yoOn) {
      const drop = reduce.matches ? 30 : 4 + 64 * Math.abs(Math.sin(t / 420));         // la ficelle se déroule et remonte
      G.yoyo.setAttribute('transform', `rotate(${(-(cur.ar + cur.er)).toFixed(2)} 270 388)`);
      G.yoline.setAttribute('y2', (412 + drop).toFixed(1)); G.yodisc.setAttribute('transform', `translate(0 ${drop.toFixed(1)})`);
    }
    // thérémine : visible quand il joue ; le bout de l'antenne et le voyant suivent le son
    const thmOn = w.pose === 'theremine';
    if (thmOn !== G.thm._on) { G.thm._on = thmOn; G.thm.setAttribute('display', thmOn ? 'inline' : 'none'); }
    if (thmOn) {
      G.thmtip.setAttribute('r', (6 + 5 * th.vol + (reduce.matches ? 0 : 1.5 * th.vol * Math.sin(t / 30))).toFixed(1));
      G.thmled.setAttribute('opacity', th.vol > 0.05 ? '1' : '.3');
    }
    // reflet sur l'écran qu'il vient d'essuyer
    const gp = glintUntil > now() ? 1 - (glintUntil - now()) / 900 : -1;
    if ((gp >= 0) !== !!G.glint._on) { G.glint._on = gp >= 0; G.glint.setAttribute('display', gp >= 0 ? 'inline' : 'none'); }
    if (gp >= 0) G.glint.setAttribute('transform', `translate(${(70 + 300 * gp).toFixed(1)} 70)`);
    const gl = panelOpen();
    if (gl !== G.glasses._on) { G.glasses._on = gl; G.glasses.setAttribute('display', gl ? 'inline' : 'none'); }
    // mouvements secondaires : l'antenne et les cordons ballottent, la capuche rebondit
    if (!reduce.matches) {
      const hx = cur.x + (cur.rot + cur.hd) * 2.6, hy = Math.min(0, cur.y) + drop, tx = cur.x + cur.rot * 1.4;
      const vx = (hx - sec.px) / dt, vy = (hy - sec.py) / dt, tvx = (tx - sec.tx) / dt;
      const ax = clamp(vx - sec.pvx, -6, 6), ay = clamp(vy - sec.pvy, -6, 6), tax = clamp(tvx - sec.tvx, -6, 6);
      sec.px = hx; sec.py = hy; sec.tx = tx; sec.pvx = vx; sec.pvy = vy; sec.tvx = tvx;
      // antenne baromètre : elle part de l'humeur, puis ballotte avec les mouvements
      const am = antMood(w);
      const moodTilt = {rayonnant: -12, content: -5, maussade: 11, ronchon: 20}[dailyMood()] || 0;
      if (am.hop && now() > antKickAt) { antKickAt = now() + (240 + Math.random() * 260) / am.hop; sec.antV += (Math.random() < 0.5 ? -1 : 1) * 7.5 * Math.min(1.4, am.hop); }
      sec.antV -= ax * 2.2 + vx * 0.25; [sec.antA, sec.antV] = spring(sec.antA, sec.antV, am.rest + moodTilt, 0.09, 0.9, dt); sec.antA = clamp(sec.antA, -45, 80);
      antLen += (am.len - antLen) * Math.min(1, 0.12 * dt);
      sec.strV -= tax * 2.4 + tvx * 0.3; [sec.strA, sec.strV] = spring(sec.strA, sec.strV, 0, 0.07, 0.88, dt); sec.strA = clamp(sec.strA, -28, 28);
      sec.hoodV += ay * 0.9; [sec.hoodY, sec.hoodV] = spring(sec.hoodY, sec.hoodV, 0, 0.18, 0.8, dt); sec.hoodY = clamp(sec.hoodY, -5, 5);
      const trem = am.trem ? am.trem * 3.2 * Math.sin(t / 24) + am.trem * 1.5 * Math.sin(t / 37) : 0;   // il tremble (clutch, stress)
      G.antenna.setAttribute('transform', `rotate(${(sec.antA + trem).toFixed(2)} 296 44) translate(296 44) scale(1 ${antLen.toFixed(3)}) translate(-296 -44)`);
      G.antball.setAttribute('r', (7 * (am.glow || 1)).toFixed(1));
      G.strings.setAttribute('transform', `rotate(${sec.strA.toFixed(2)} 200 317)` + (w.pose === 'cordons' ? ' translate(200 317) scale(1 .8) translate(-200 -317)' : ''));
      G.hoodroll.setAttribute('transform', `translate(0 ${sec.hoodY.toFixed(2)})`);
    }
    G.shadow.setAttribute('rx', (cur.sh * (1 + Math.min(0, cur.y) / 90)).toFixed(1));
    G.shadow.setAttribute('cx', (200 + (footL + footR) / 2 * sx).toFixed(1));
    G.shadow.setAttribute('opacity', cur.so.toFixed(2));
    G.wave.setAttribute('display', w.pose === 'salut' ? 'inline' : 'none');
    animFace(t, w.face);
    animateMouth(w.face, speaking ? level : null, dt);
    requestAnimationFrame(frame);
  }

