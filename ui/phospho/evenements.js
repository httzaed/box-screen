  // ── Évènements du dashboard ──
  window.addEventListener('boxscreen:beat', e => {
    const t = now();
    const gap = t - lastBeat;
    if (gap > 250 && gap < 1200) { beatGaps.push(gap); if (beatGaps.length > 8) beatGaps.shift(); const s = beatGaps.slice().sort((a, b) => a - b); beatMs = s[s.length >> 1]; }
    const wasSilent = t - lastBeat > 2500;
    if (wasSilent) musicStart = t;
    lastBeat = t; lastActivity = t;
    // Tête : balancement lent d'un côté à l'autre, un changement tous les 2 beats
    beatN++;
    if (beatN % 2 === 0) swayTarget = swayTarget > 0 ? -2.5 : 2.5;
    // Morceau analysé (n présent) : l'écart entre les vrais temps suffit ; le BPM en direct peut être doublé ou divisé par deux
    if (!(e && e.detail && typeof e.detail.n === 'number') && typeof state !== 'undefined' && state && state.bpm >= 60 && state.bpm <= 200) beatMs = 60000 / state.bpm;
    // Grille : instant réel du beat (horodatage du serveur ramené à l'horloge de la page), moins l'avance d'affichage.
    // Sans horodatage (ancien serveur) : on estime 50 ms d'acheminement. Au 1er beat on se cale dessus, ensuite on corrige 30 % de l'écart.
    const ts = e && e.detail && typeof e.detail.ts === 'number' && e.detail.ts > 0 ? e.detail.ts * 1000 : null;
    let tt;
    if (ts !== null) {
      const o = t - ts;
      if (offs.length && Math.abs(o - Math.min(...offs)) > 2000) offs.length = 0;   // serveur redémarré : on repart de zéro
      offs.push(o); if (offs.length > 32) offs.shift();
      const base = Math.min(...offs);
      transit += ((o - base) - transit) * 0.1;
      tt = ts + base - lead; timed = true;
    } else { tt = t - 50 - lead; timed = false; }
    const n = e && e.detail && typeof e.detail.n === 'number' ? e.detail.n : null;
    if (n !== null) {                                       // morceau analysé : le n° du vrai temps, les phrases tombent sur les mesures
      if (!gridOn || wasSilent || !prevuGrid) lastPhrase = -1;
      gridOn = true; prevuGrid = true; anchorT = tt; anchorB = n;
      const d = e.detail.drops;
      if (typeof d === 'number') { if (prevuDrops !== null && d > prevuDrops) drop(n); prevuDrops = d; }
    } else {
      prevuGrid = false; prevuDrops = null;
      if (!gridOn || wasSilent) { const prev = gridOn ? Math.ceil(beatPos()) : 0; gridOn = true; anchorT = tt; anchorB = prev; lastPhrase = -1; }
      else { const B = anchorB + (tt - anchorT) / beatMs, err = B - Math.round(B); anchorB = B - err * 0.3; anchorT = tt; }
    }
  });
  const BY_KIND = {
    epic: ['victoire', 'victoire', 4500, 4],
    good: ['content', 'salut', 3000, 2],
    bad:  ['colere', 'repos', 3000, 2],
    pc:   ['surpris', 'repos', 3000, 2],
    '':   ['content', 'repos', 2200, 1]
  };
  // Réaction selon le type précis d'alerte (sinon selon sa couleur)
  const BY_TYPE = {};
  const map = (types, r) => types.split(' ').forEach(t => { BY_TYPE[t] = r; });
  map('ace quad clutchWon clutchBig mvp flawless rankUp otWin comeback turnaround perfS', ['etoiles', 'flex', 4000, 4]);
  map('topFrag bigKills winStreak streakWin pistolWin pistolWin2 bonusWon fastWin firstBlood', ['victoire', 'flex', 3200, 3]);
  map('teamMvp halfGood mapGood comboGood rrUp retake buzzer thrifty saved', ['fier', 'fier', 3200, 3]);
  map('wonWithoutMe bottomFrag spikeSaved', ['gene', 'gene', 2800, 2]);
  map('agentRare comboBad compoDuelists compoNoSmoke', ['rire', 'rire', 2600, 2]);
  map('ramFull', ['confus', 'gratte', 2800, 2]);
  map('cpuMax', ['effort', 'effort', 2800, 2]);
  map('threw blownLead plantLost comboBad antiEcoLost bonusLost', ['triste', 'facepalm', 3400, 3]);
  map('firstDeath deathsHeavy stomped rough bottomFrag', ['etourdi', 'etourdi', 2800, 3]);
  map('lossStreak streakLoss pistolLoss pistolLoss2 halfBad mapBad rankDown rrDown clutchLost fastLoss perfD', ['triste', 'triste', 3200, 3]);
  map('enemyThreat enemyUlts matchPointThem clutchNow', ['inquiet', 'repos', 2800, 2]);
  map('overtime matchPointUs buzzer', ['stress', 'tapote', 3200, 2]);
  map('agentBest agentMain allyCarry ultHoard allyUlts', ['clin', 'salut', 2600, 2]);
  map('lowHp', ['ouf', 'repos', 3000, 3]);
  map('lateNight', ['fatigue', 'etire', 3000, 2]);
  // Lot « états, visages, danses » : ces alertes ont maintenant leur propre réaction
  map('winStreak streakWin', ['frime', 'frime', 3200, 3]);               // série de victoires : lunettes de soleil, bras croisés
  map('matchPointThem', ['prie', 'prie', 3000, 2]);                       // balle de match adverse : il prie
  map('threw blownLead', ['rage', 'rage', 2600, 3]);                      // avance gâchée : il fume
  map('rankDown', ['pleure', 'pleure', 3600, 3]);                         // rang perdu : grosses larmes
  map('halfBad', ['determine', 'garde', 3200, 3]);                        // mauvaise mi-temps : il remet son bandeau
  map('allyCarry', ['content', 'applaudit', 2600, 2]);                    // un coéquipier porte la partie : il applaudit
  // Clutch gagné : pas de retenue, il explose de joie (antenne qui rebondit dans tous les sens)
  function celebrateClutch() {
    if (now() - celebAt < 8000) return;
    celebAt = now(); clutchAt = 0; winStreak++; trustAdd(2);
    react('etoiles', 'fete', 4200, 5, false, 'fete'); antBounceUntil = now() + 4200;
    say(pickOne(['ON l\u2019a fait !!', 'Quel clutch !! On est trop forts', 'On l\u2019a eu !! Je savais qu\u2019on y arriverait']), 3200);
    setTimeout(() => react('victoire', 'flex', 2400, 4), 4200);
  }
  window.addEventListener('boxscreen:quip', e => {
    const d = e.detail || {};
    if (d.type === 'clutchNow') { clutchAt = now(); react('surpris', 'cordons', 500, 3); return; }   // 1 contre X : il serre les cordons et ne bouge plus
    if (d.type === 'clutchWon') { celebrateClutch(); return; }
    if (d.type === 'clutchLost') clutchAt = 0;
    if (clutchAt && now() - clutchAt < 100000 && inRound) return;                                      // pendant le clutch, rien ne le fait bouger
    const r = BY_TYPE[d.type] || BY_KIND[d.kind] || BY_KIND[''];
    if (d.kind === 'epic') alertJump = 1;                                // alerte dorée : il saute
    if (d.kind === 'bad') {                                              // alerte rouge : il s'effondre, puis réagit
      react('ko', 'ko', 1300, Math.max(3, r[3]), false, 'ko');
      setTimeout(() => react(r[0], r[1], r[2], r[3]), 1300);
    } else react(r[0], r[1], r[2], r[3]);
    const box = document.querySelector('#valo-alerts, .valo-alerts'); if (box) glance(box, 1800);
  });
  window.addEventListener('boxscreen:round', e => {
    const won = !!(e.detail && e.detail.won);
    if (e.detail && typeof e.detail.a === 'number' && typeof e.detail.e === 'number') score = { a: e.detail.a, e: e.detail.e };   // le score : mené de 4, il met son bandeau
    if (won && clutchAt && now() - clutchAt < 100000) { lossStreak = 0; celebrateClutch(); return; }
    clutchAt = 0;
    if (won && now() - celebAt < 8000) return;                                          // déjà en train de fêter le clutch
    lossStreak = won ? 0 : lossStreak + 1;
    winStreak = won ? winStreak + 1 : 0;
    // manche gagnée : il est content pour NOUS (et l'antenne rebondit)
    if (won) { antBounceUntil = now() + 1800; if (winStreak >= 3 || Math.random() < 0.25) react('etoiles', 'fete', 2800, 3); else react('victoire', 'victoire', 3200, 3); }
    else if (lossStreak >= 3) react('triste', 'triste', 6000, 3);
    else react('colere', 'repos', 3200, 3);
  });
  window.addEventListener('boxscreen:hud', e => {
    const h = e.detail || {};
    hud = { health: typeof h.health === 'number' ? h.health : null, spike: !!h.spike, shop: !!h.shop };
    const isDead = h.spectating === true && !h.shop;
    if (isDead && !dead) deadSince = now();
    if (isDead && !dead) { react('surpris', 'repos', 500, 3); clutchAt = 0; }   // le choc, puis KO
    dead = isDead;
    inRound = !isDead && !h.shop;
  });
  // Plus de lecture de l'écran depuis 8 s (fin de partie, Valorant fermé) : il se relève
  let hudSeen = 0;
  window.addEventListener('boxscreen:hud', () => { hudSeen = now(); });
  setInterval(() => { if (now() - hudSeen > 8000) { dead = false; inRound = false; } }, 2000);
  // Début de match : l'écran de choix d'agent laisse place à la partie, il se met en garde
  let liveWas = null;
  setInterval(() => {
    const live = (typeof valState !== 'undefined' && valState && valState.live) || {}, st = live.running === false ? null : live.state || null;
    if (liveWas === 'PREGAME' && st === 'INGAME' && !lyr.on) react('determine', 'garde', 2800, 3);
    if (st !== 'INGAME') score = null;
    if (st !== 'PREGAME') agentLocked = false;
    liveWas = st;
  }, 1000);
  const lockEl = document.getElementById('valo-flash');
  if (lockEl) new MutationObserver(() => { if (lockEl.classList.contains('play')) agentLocked = true; }).observe(lockEl, { attributes: true, attributeFilter: ['class'] });
  // Nouveau morceau : il tend l'oreille ; musique coupée en pleine danse : il est déçu
  // Son morceau chouchou : dès les premières notes, l'antenne se redresse (et il sort sa danse à lui)
  let favSeen = '';
  setInterval(() => {
    if (typeof state === 'undefined' || !state) return;
    const tr = state.track || null;
    if (tr && isFav() && favSeen !== tr && !lyr.on) { favSeen = tr; antPerkUntil = now() + 2600; react('ecoute', 'oreille', 1800, 2); trustAdd(1); }
    else if (lastTrack !== null && tr && tr !== lastTrack && !lyr.on && !isFav()) react('ecoute', 'oreille', 2200, 1);
    // Zapping : 3 changements de morceau en 20 s, il ne sait plus où donner de la tête
    if (lastTrack !== null && tr && tr !== lastTrack) {
      skips = skips.filter(x => now() - x < 20000); skips.push(now());
      if (skips.length >= 3 && !lyr.on && !gameForMood()) { skips = []; react('etourdi', 'hausse_epaules', 2400, 2, true, 'tournis'); }
    }
    if (tr && !isFav()) favSeen = '';
    lastTrack = tr;
  }, 1000);
  let skips = [], loopTrack = '', loopArmed = false, loops = 0;
  // En comp, il se croit dans le cinq : un petit mot quand ton agent est verrouillé
  const flashEl = document.getElementById('valo-flash');
  let flashWas = false, lastTeamTalk = 0;
  if (flashEl) new MutationObserver(() => {
    const on = flashEl.classList.contains('play');
    if (flashWas && !on && now() - lastTeamTalk > 15 * 60000) { lastTeamTalk = now(); setTimeout(() => say(pickOne(['On est cinq. Six avec moi.', 'Compo validée. Moi, je fais soutien moral.', 'J\u2019ai mis mon sweat de match.']), 3200), 400); }
    flashWas = on;
  }).observe(flashEl, { attributes: true, attributeFilter: ['class'] });
  // Fin de morceau : dans les 3 dernières secondes, il salue comme un artiste (une fois par morceau)
  setInterval(() => {
    if (typeof state === 'undefined' || !state || lyr.on) return;
    const dur = +state.duration || 0, tr = state.track || '';
    // Le même morceau qui repart du début : au 3e passage d'affilée, il le fait remarquer (si c'est son chouchou, il est ravi)
    if (tr !== loopTrack) { loopTrack = tr; loopArmed = false; loops = 0; }
    if (dur && mediaPos != null && mediaPlaying()) {
      if (dur - mediaPos < 4) loopArmed = true;
      else if (loopArmed && mediaPos < 4) {
        loopArmed = false; loops++;
        if (loops === 2 && !gameForMood()) {
          if (isFav()) { antBounceUntil = now() + 2600; react('etoiles', 'fete', 2600, 2); }
          else { react('ennui', 'tapote', 3000, 2, true, 'baille'); say('Encore celle-là ?', 2600); }
        }
      }
    }
    if (!dur || mediaPos == null || !mediaPlaying() || songBowed === tr) return;
    const left = dur - mediaPos;
    if (left > 0 && left < 3) { songBowed = tr; react('kiffe', 'reverence', 3200, 2); }
  }, 250);
  // Longue session de jeu : après 2 h en mode Valorant, puis toutes les heures, il propose une pause (hors manche)
  new MutationObserver(() => { const v = document.body.classList.contains('valo'); if (v && !valoSince) { valoSince = now(); lastPauseTip = now(); } if (!v) valoSince = 0; })
    .observe(document.body, { attributes: true, attributeFilter: ['class'] });
  setInterval(() => {
    if (!valoSince || inRound || dead || lyr.on) return;
    const first = now() - valoSince >= 2 * 3600e3, again = now() - lastPauseTip >= 3600e3;
    if (first && (lastPauseTip === valoSince || again)) {
      lastPauseTip = now();
      react('clin', 'etire', 4000, 3, false, 'baille');
      say(Math.round((now() - valoSince) / 3600e3) + ' h de jeu. Petite pause ?', 5000);
    }
  }, 15000);
  // Bonjour : au premier lancement de la journée (café le matin, coucou sinon)
  setTimeout(() => {
    let day = ''; try { day = localStorage.getItem('phospho-jour') || ''; } catch (e) {}
    const d = new Date(), today = d.toISOString().slice(0, 10);
    if (day === today) return;
    try { localStorage.setItem('phospho-jour', today); } catch (e) {}
    if (d.getHours() >= 5 && d.getHours() < 12) { react('fatigue', 'cafe', 3800, 3, false, 'cafe'); setTimeout(() => say('Bonjour !', 2600), 1600); }
    else { react('content', 'salut', 2600, 3); say(d.getHours() >= 18 ? 'Bonsoir !' : 'Salut !', 2400); }
  }, 1500);
  // Pause en pleine danse : il est déçu (voir ui/phospho/pause.js)
  // Connexion au serveur perdue : écran qui saute
  const connEl = document.getElementById('conn');
  if (connEl) new MutationObserver(() => { offline = connEl.classList.contains('off'); }).observe(connEl, { attributes: true, attributeFilter: ['class'] });
  // PC qui chauffe (GPU >= 83 °C ou CPU >= 90 °C) : relevé toutes les 10 s
  async function checkHeat() {
    if (document.hidden) return;
    try {
      const r = await fetch('/api/pc', { cache: 'no-store' });
      if (!r.ok) return;
      const d = await r.json();
      if (!d || !d.ok) return;
      const g = d.gpu && d.gpu.temp, c = d.cpu && d.cpu.temp;
      hot = (g != null && g >= 83) || (c != null && c >= 90);
      const cp = d.cpu && d.cpu.pct, rp = d.ram && d.ram.pct;
      cpuHigh = cp != null && cp >= 95 ? cpuHigh + 1 : 0;
      cpuMax = cpuHigh >= 2;                                         // au moins 10 s à fond
      ramFull = rp != null && rp >= 92;
      const wasHot = checkHeat.hot; checkHeat.hot = hot;
      if (wasHot && !hot && !gameForMood() && !musicOn()) setTimeout(wipe, 900);      // refroidi : il essuie la buée
      const dn = d.net && d.net.down_bps;                                // octets par seconde
      dlHigh = dn != null && dn >= 6e6 ? dlHigh + 1 : 0;
      downloading = dlHigh >= 3;                                         // 6 Mo/s ou plus sur 3 relevés de suite
    } catch (e) {}
  }
  setInterval(checkHeat, 10000); setTimeout(checkHeat, 2000);
  // Entrée et sortie du mode Valorant
  new MutationObserver(() => {
    const v = document.body.classList.contains('valo');
    if (v !== root._valo) { root._valo = v; lastActivity = now(); sfx(v ? 'allume' : 'eteint'); quietUntil = now() + 500; react(v ? 'clin' : 'content', v ? 'flex' : 'salut', 2400, 4); }   // entrée en jeu : clin d'œil et muscles, « c'est parti »
  }).observe(document.body, { attributes: true, attributeFilter: ['class'] });
  root._valo = document.body.classList.contains('valo');
  // Splash screens : il passe dessous et fait le surpris le temps qu'ils jouent
  const splashEls = ['valo-wipe', 'valo-flash'].map(id => document.getElementById(id)).filter(Boolean);
  function checkSplash() {
    const on = splashEls.some(s => s.classList.contains('play'));
    if (on === splash) return;
    splash = on; root.classList.toggle('under', on);
    if (on) lastActivity = now();
  }
  splashEls.forEach(s => new MutationObserver(checkSplash).observe(s, { attributes: true, attributeFilter: ['class'] }));
  // Fin de match : l'écran de transition « Fin de match » annonce Victoire / Défaite / Égalité
  const wipeEl = document.getElementById('valo-wipe');
  if (wipeEl) new MutationObserver(() => {
    if (!wipeEl.classList.contains('play')) return;
    const k = (document.getElementById('vw-kicker') || {}).textContent || '', res = (document.getElementById('vw-title') || {}).textContent || '';
    if (!/fin de match/i.test(k)) return;
    // on attend la fin du balayage (il passe dessous) puis il réagit
    setTimeout(() => {
      if (/victoire/i.test(res)) {
        // match gagné : très, très content. C'est NOTRE victoire (et il les compte)
        let n = 0; try { n = (+localStorage.getItem('phospho-victoires') || 0) + 1; localStorage.setItem('phospho-victoires', String(n)); } catch (e) {}
        const msg = n === 1 ? 'Notre 1re victoire ensemble !!' : [5, 10, 25, 50, 75, 100].includes(n) || (n > 100 && n % 50 === 0) ? 'Notre ' + n + 'e victoire !!'
          : pickOne(['ON a gagné !!', 'Victoire !! On est trop forts', 'GG ! On forme une sacrée équipe', 'ON L\u2019A FAIT !!']);
        react('fete', 'fete', 5600, 4); antBounceUntil = now() + 5600; say(msg, 3800); trustAdd(3);
        setTimeout(() => react('etoiles', 'flex', 2600, 4), 5600);
      }
      else if (/défaite|defaite/i.test(res)) {
        matchLosses++;
        // 3e défaite d'affilée : grosses larmes. Dès la 2e, il finit les bras grands ouverts.
        if (matchLosses >= 3) react('pleure', 'pleure', 4500, 4); else react('triste', 'abattu', 4500, 4);
        setTimeout(() => say(pickOne(['On aura la prochaine.', 'On reviendra plus forts.']), 2600), 1800);
        if (matchLosses >= 2) setTimeout(() => react('content', 'calin', 3200, 3, true, null), 4500);
      }
      else react('ouf', 'repos', 3000, 3);
      if (/victoire/i.test(res)) matchLosses = 0;
    }, 1450);
  }).observe(wipeEl, { attributes: true, attributeFilter: ['class'] });

  // Panneaux (récap, stats, Wrapped) : il met ses lunettes et les présente
  const panels = ['valo-recap', 'valo-stats', 'wrapped'].map(id => document.getElementById(id)).filter(Boolean);
  function panelOpen() { return panels.some(p => !p.hidden); }
  let wasPanel = false;
  function checkPanels() {
    const open = panelOpen(), wr = document.getElementById('wrapped');
    root.classList.toggle('over-wrapped', !!(wr && !wr.hidden));            // le Wrapped passe au-dessus de tout : il passe au-dessus du Wrapped
    if (open && !wasPanel) { react('neutre', 'presente', 2600, 2); const p = panels.find(x => !x.hidden); if (p) glance(p, 2600); }
    wasPanel = open;
  }
  panels.forEach(p => new MutationObserver(checkPanels).observe(p, { attributes: true, attributeFilter: ['hidden'] }));

  // Notification du dashboard : il tourne la tête vers elle
  const toastEl = document.getElementById('vd-toast');
  if (toastEl) new MutationObserver(() => { if (toastEl.classList.contains('show')) glance(toastEl, 1800); }).observe(toastEl, { attributes: true, attributeFilter: ['class'] });

  // Timidité : il suit ton curseur des yeux. Si tu reviens doucement vers lui, il détourne le regard une demi-seconde,
  // puis il vérifie si t'es encore là. Plus il a confiance, moins il est timide (et plus tard, c'est lui qui se penche vers toi).
  const idlePose = () => sitNow ? 'assis' : 'repos';
  const shyOk = () => !dragging && !lyr.on && !root.hidden && !musicOn() && !(inRound && document.body.classList.contains('valo'))
    && (!reaction || now() > reaction.until) && (shownFace === 'neutre' || shownFace === 'fatigue');
  let prevD = null, prevAt = 0, wasNear = false, lastShy = 0, nearAcc = 0;
  function shy(dx, blush) {
    const dir = dx >= 0 ? 1 : -1;
    lastShy = now(); shyDir = dir; shyUntil = now() + 550;
    glanceX = -dir; glanceY = 0.35; glanceHd = -dir * 7; glanceUntil = now() + 550;       // il détourne le regard…
    if (blush) blushUntil = now() + 1500;
    setTimeout(() => { glanceX = dir * 0.9; glanceY = -0.1; glanceHd = dir * 2; glanceUntil = now() + 750; }, 560);   // …puis il vérifie si t'es encore là
  }
  window.addEventListener('pointermove', e => {
    if (pos === null) return;
    const t = now(), c = cursorNear(), d = c.d;
    const v = prevD === null || t - prevAt > 250 ? 0 : (prevD - d) / Math.max(1, t - prevAt);   // vitesse d'approche (px/ms)
    prevD = d; prevAt = t;
    const near = d < c.R;
    if (near && !wasNear && v > 0.02 && v < 0.7 && t - lastShy > 7000 && shyOk()) {
      if (trust < 30) shy(c.dx, true);
      else if (trust < 70 && Math.random() < 0.5) shy(c.dx, false);
    }
    wasNear = near;
  }, { passive: true });
  // le temps passé ensemble (curseur près de lui) fait monter la confiance : 1 point toutes les 30 s
  setInterval(() => {
    if (document.hidden || root.hidden || mouseX < 0 || now() - lastActivity > 15000) return;
    const c = cursorNear();
    if (c.d < c.R * 1.6) { nearAcc += 5; if (nearAcc >= 30) { nearAcc = 0; trustAdd(1); } }
  }, 5000);
  // Survol : timide au début (il rougit), content une fois en confiance
  root.addEventListener('pointerenter', () => {
    const busy = () => dragging || root.classList.contains('lyr') || musicOn() || (inRound && document.body.classList.contains('valo')) || litDort();
    if (busy()) return;                                                       // pas pendant la danse ni pendant une manche
    hoverAt = now();
    if (trust < 30) { blushUntil = now() + 1600; react('gene', idlePose(), 1400, 1, true); }
    else react('content', idlePose(), 1200, 1, true);
    clearTimeout(hoverTimer); hoverTimer = setTimeout(() => {
      if (!hoverAt || busy()) return;
      if (trust >= 70) react('kiffe', idlePose(), 2400, 1, true);
      else { blushUntil = now() + 2400; react('gene', sitNow ? 'assis' : 'gene', 2400, 1, true); }
    }, 3000);
  });
  root.addEventListener('pointerleave', () => { hoverAt = 0; clearTimeout(hoverTimer); });
  ['pointermove', 'keydown'].forEach(t => window.addEventListener(t, () => {
    if (shownFace === 'dodo' && now() - wokeAt > 4000 && !lyr.on && !litDort()) { wokeAt = now(); wakeUp(); }   // tu le réveilles en plein gros dodo (au lit, seul un clic le réveille : lit.js)
    lastActivity = now();
  }, { passive: true }));
  // Midi (entre 12 h 15 et 13 h 30, une fois par jour, hors partie) : il regarde l'heure et il a faim
  setInterval(() => {
    const d = new Date(), m = d.getHours() * 60 + d.getMinutes(), today = d.toISOString().slice(0, 10);
    if (m < 735 || m > 810 || gameForMood() || musicOn() || lyr.on || root.hidden || document.hidden || reaction || now() - lastActivity > 60000) return;
    let seen = ''; try { seen = localStorage.getItem('phospho-midi') || ''; } catch (e) {}
    if (seen === today) return;
    try { localStorage.setItem('phospho-midi', today); } catch (e) {}
    glanceX = -0.7; glanceY = 0.9; glanceHd = 0; glanceUntil = now() + 1800;
    chain([['neutre', 'montre', 1800, null], ['miam', seatPose(), 2800, 'bip']], 2);
  }, 60000);
  // Retour sur le dashboard après 10 min ou plus ailleurs (hors Valorant) : il te salue
  let hiddenAt = 0;
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) { hiddenAt = now(); return; }
    const away = hiddenAt ? now() - hiddenAt : 0; hiddenAt = 0;
    if (away > 10 * 60000 && !document.body.classList.contains('valo') && !lyr.on && !root.hidden && !litDort()) setTimeout(() => { react('content', 'salut', 2600, 2); say('Te revoilà !', 2400); }, 700);
  });

  // La visite déplace uniquement sa présence à l'écran. Le miroir continue à dessiner le SVG.
  const visitButton = document.getElementById('phospho-visit');
  const feedback = document.getElementById('phospho-feedback');
  let visiting = false, speechId = null, readingPet = false, switchingPet = false;
  let likeId = null, likingReply = null, shownId = null;
  function locationChanged(on) {
    visiting = !!on;
    root.classList.toggle('on-desktop', visiting);
    bulle.classList.toggle('on-desktop', visiting);
    visitButton.textContent = visiting ? 'Rappeler Phospho du bureau' : 'Envoyer Phospho sur le bureau';
  }
  async function petAction(name, body) {
    const response = await fetch('/api/phospho/' + name, {method:'POST',
      headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Phospho est indisponible.');
    return result;
  }
  visitButton.onclick = async () => {
    visitButton.disabled = switchingPet = true;
    try {
      const result = await petAction('visit', {on:!visiting});
      locationChanged(result.desktop);
      feedback.textContent = visiting ? 'Double-clic sur Phospho pour le faire rentrer.' : '';
    } catch (e) { feedback.textContent = e.message; }
    finally { visitButton.disabled = switchingPet = false; }
  };
  root.title += ' · Maj + clic : visiter le bureau Windows';
  root.addEventListener('pointerdown', e => {
    if (e.shiftKey && e.button === 0 && !root.classList.contains('lyr')) {
      e.preventDefault();
      e.stopImmediatePropagation();
      visitButton.click();
    }
  }, true);
  async function readPet() {
    if (readingPet || switchingPet || document.hidden) return;
    readingPet = true;
    const eventsBefore = voiceEvents;
    try {
      const response = await fetch('/api/phospho/companion', {cache:'no-store'});
      if (!response.ok) return;
      const pet = await response.json();
      if (switchingPet) return;
      // Couleur du dashboard changée ailleurs que dans la page (à la voix, par un ordre) : on la prend tout de suite
      if (pet.couleur && readPet.couleur && pet.couleur !== readPet.couleur && (document.body.dataset.couleur || 'vert') !== pet.couleur) {
        document.body.dataset.couleur = pet.couleur;
        window.dispatchEvent(new CustomEvent('boxscreen:couleur', { detail: { couleur: pet.couleur } }));
      }
      readPet.couleur = pet.couleur;
      if (eventsBefore === voiceEvents) voiceLevels = pet.voice_levels || null;
      const previousMood = dailyMood();
      dailyLevel = Object.hasOwn(moodFaces, pet.humeur?.niveau) ? pet.humeur.niveau : 'normal';
      const wasInGame = moodInGame;
      moodInGame = pet.in_game === true;
      if (wasInGame && !moodInGame) chooseFav();
      applyGouts(pet.gouts);
      if (dailyMood() !== previousMood) {
        const mood = dailyMood();
        const delay = mood === 'rayonnant' ? 12000 : mood === 'ronchon' ? 40000 : 20000;
        nextFidget = now() + delay;
      }
      locationChanged(pet.desktop);
      likeId = visiting ? null : pet.like_id || null;
      if (typeof pet.voice_hidden === 'boolean' && root.hidden !== pet.voice_hidden && !window.phosphoVisibilityPending) {
        root.hidden = pet.voice_hidden;
        try { localStorage.setItem('bonhomme-hidden', root.hidden ? '1' : '0'); } catch {}
      }
      const mic = document.getElementById('voice-indicator');
      mic.hidden = pet.voice_phase !== 'écoute' && pet.voice_phase !== 'réflexion';
      mic.textContent = pet.voice_phase === 'écoute' ? 'Micro actif' : 'Phospho réfléchit';
      // il t'écoute : yeux grands ouverts, main à l'oreille, antenne dressée ; il réfléchit : main au menton
      if (!visiting && !mic.hidden) {
        const listening = pet.voice_phase === 'écoute';
        if (listening && voicePhase !== 'écoute') { antPerkUntil = now() + 1600; vel.hd += 3; }
        react(listening ? 'micro' : 'reflechit', listening ? 'oreille' : 'menton', 1300, 5, true);
      }
      voicePhase = pet.voice_phase || '';
      // Une nuit de Phospho pas encore vue : une petite touche R s'allume à côté de lui
      document.body.classList.toggle('vie-nouveau', pet.vie_nouveau === true);
      // « Phospho, bonne nuit » : il demande à la page de lancer le générique de fin (une seule fois par demande)
      if (pet.show && pet.show.id !== shownId) {
        shownId = pet.show.id;
        if (pet.show.what === 'generique' && window.generique) window.generique.show();
        if (pet.show.what === 'blindtest' && window.blindtest) window.blindtest.show();   // « Phospho, blind test »
        if (pet.show.what === 'classement' && window.classement) window.classement.show(); // « Phospho, le classement », ou oui à sa proposition
        if (pet.show.what === 'labo' && window.labo && !window.labo.open) { if (litDort()) litGarder({ labo: true }); else window.labo.show(); }   // il a travaillé au labo cette nuit (il dort : à son réveil, lit.js)
        if (pet.show.what === 'dossier' && window.chambre) window.chambre.lire('dossier');   // « Phospho, montre-moi le dossier »
        if (pet.show.what === 'signes' && window.chambre) window.chambre.signes();   // « Phospho, montre-moi le carnet des signes »
        if (pet.show.what === 'theremine') thShow(false);        // sa leçon de la nuit : le spectacle du matin
      }
      document.getElementById('phospho-bets').textContent = pet.bets ? 'Paris gagnés · ' + pet.wins + '/' + pet.bets : '';
      if (!visiting && pet.text && pet.voice_ms) {
        say(pet.text, pet.voice_ms, pet.label, pet.id);
      } else if (bulleVoiceId) {
        hideBulle();
      }
      if (pet.text && speechId !== pet.id) {
        speechId = pet.id;
        speechMood = pet.mood || null;
        if (!visiting) {
          if (!pet.voice_ms) {                                                // briefing et propositions restent plus longtemps
            if (litDort()) litGarder({ bulle: { text: pet.text, ms: pet.ms || 6000, label: pet.label } });   // il dort : il te le dira à son réveil (lit.js)
            else say(pet.text, pet.ms || 6000, pet.label);
          }
          const face = {content: 'content', taquin: 'clin', encourage: 'supporter', fatigue: 'fatigue'}[pet.mood];
          if (face && !gameForMood()) {
            react(face, wanted().pose, 1800, 2, true, null);
          }
        }
      }
    } finally { readingPet = false; }
  }
  setInterval(() => readPet().catch(() => {}), 1250);
  readPet().catch(() => {});
  // Apprendre une ligne de paroles à Phospho (dashboard et mur de la chambre). Renvoie true si c'est noté.
  async function teachLine(line) {
    const d = liveLyrics;
    line = String(line || '').trim();
    if (!d || !line || ![d.current_line, ...(d.before || []), ...(d.after || [])].includes(line)) return false;
    try {
      const pet = await petAction('learn', {artist:d.artist, title:d.title, line});
      react('concentre', 'hoche', 1300, 5);          // un petit hochement de tête : « c'est noté »
      speechId = pet.id;
      if (!visiting) say(pet.text, 3000);
      return true;
    } catch (e) { say(e.message, 3000); return false; }
  }
  window.phosphoApprendre = teachLine;
  for (const el of document.querySelectorAll('#lyrics-current .lyrics-context, #lyrics-current-line')) {
    el.title = 'Apprendre cette parole à Phospho';
    el.style.cursor = 'pointer';
    el.tabIndex = 0;
    const teach = () => teachLine(el.textContent);
    el.addEventListener('click', teach);
    el.addEventListener('keydown', e => { if (['Enter',' '].includes(e.key)) { e.preventDefault(); teach(); } });
  }

  // Touche B : cacher ou remontrer
  try { root.hidden = localStorage.getItem('bonhomme-hidden') === '1'; } catch (e) {}
  window.addEventListener('keydown', e => {
    if (e.key.toLowerCase() !== 'b' || e.ctrlKey || e.altKey || e.metaKey || e.repeat) return;
    if (e.target.closest && e.target.closest('input, select, textarea, [contenteditable]')) return;
    if (e.shiftKey) {
      muted = !muted;
      try { localStorage.setItem('bonhomme-muted', muted ? '1' : '0'); } catch (err) {}
      if (!muted) { ac(); setTimeout(() => sfx('bip', true), 60); }
      return;
    }
    root.hidden = !root.hidden;
    try { localStorage.setItem('bonhomme-hidden', root.hidden ? '1' : '0'); } catch (err) {}
  });

