  // ── Ses occupations ── assis depuis un moment et rien ne se passe : il s'occupe tout seul.
  // Il lit, il joue à sa console, il fait du yoyo ou il sifflote. Le moindre évènement le fait lever le nez.
  const OCCUP = [
    { face: 'lit', pose: 'lit', ms: [22000, 40000] },
    { face: 'applique', pose: 'console', ms: [20000, 38000] },
    { face: 'content', pose: 'yoyo', ms: [12000, 20000] },
    { face: 'sifflote', pose: 'poches', ms: [9000, 15000] }
  ];
  const OCC_POSES = new Set(OCCUP.map(o => o.pose));
  let occ = null, occUntil = 0, nextOcc = 0, lastOcc = -1;
  function occupation() {
    const n = now();
    if (occ && n < occUntil) return occ;
    if (occ) { occ = null; nextOcc = n + 25000 + Math.random() * 50000; }   // une pause entre deux occupations
    if (!nextOcc) nextOcc = n + 20000 + Math.random() * 25000;              // d'abord, il s'assoit tranquille
    if (n < nextOcc) return null;
    let i; do { i = Math.floor(Math.random() * OCCUP.length); } while (i === lastOcc);
    lastOcc = i;
    occ = { face: OCCUP[i].face, pose: OCCUP[i].pose };
    occUntil = n + OCCUP[i].ms[0] + Math.random() * (OCCUP[i].ms[1] - OCCUP[i].ms[0]);
    return occ;
  }
  // Suite de réactions enchaînées : [visage, pose, durée, bruit, action]. Abandonnée si autre chose de plus important arrive.
  function chain(steps, prio, quiet) {
    let at = 0;
    steps.forEach((s, i) => {
      const go = () => {
        if (i && (!reaction || reaction.chain !== steps)) return;
        react(s[0], s[1], s[2], prio, quiet !== false, s[3] === undefined ? null : s[3]);
        if (reaction && reaction.face === s[0] && reaction.pose === s[1]) { reaction.chain = steps; if (s[4]) s[4](); }
      };
      if (i) setTimeout(go, at - 30); else go();
      at += s[2];
    });
  }
  let glintUntil = 0, wokeAt = 0, score = null, matchLosses = 0, downloading = false, dlHigh = 0, voicePhase = '', speechMood = null, wasSpeaking = false;
  let danceRunAt = 0, danceRunLast = 0, agentLocked = false;
  const seatPose = () => sitNow ? 'assis' : 'repos';
  // l'image saute : il tape sur le côté de sa télé, et ça repart
  const whack = () => chain([['glitch', seatPose(), 700, 'glitch'], ['glitch', 'tape_tele', 1500, 'boop'], ['content', seatPose(), 1100, 'bip']], 0.5);
  // il essuie son écran avec sa manche, puis un reflet passe dessus
  const wipe = () => chain([['clin', 'essuie', 2000, null], ['content', seatPose(), 1300, 'bip', () => { glintUntil = now() + 900; }]], 0.5);
  // il éternue (et une fois sur trois, il essuie les postillons)
  const sneeze = () => {
    chain([['fatigue', 'inspire', 750, null], ['atchoum', 'eternue', 420, 'atchoum'], ['gene', seatPose(), 1200, null, () => { blushUntil = now() + 1200; }]], 0.5);
    if (Math.random() < 0.34) setTimeout(() => { if (!reaction && !dragging && !musicOn() && !gameForMood()) wipe(); }, 2700);
  };
  // gros dodo interrompu : il sursaute, puis s'étire en bâillant
  const wakeUp = () => chain([['surpris', 'sursaut', 550, 'oh'], ['fatigue', 'etire', 2400, 'baille']], 2);

  function baseState() {
    const r = baseState0();
    const calm = r.pose === 'repos' && (r.face === 'neutre' || r.face === 'fatigue' || r.face === 'ennui' || r.face === 'veille' || r.face === 'dodo');
    if (!calm) { lastEvent = now(); sitNow = false; occ = null; nextOcc = 0; return r; }
    const mood = dailyMood();
    const sluggish = mood === 'maussade' || mood === 'ronchon';
    sitNow = now() - lastEvent > (sluggish ? 25000 : 45000);
    if (!sitNow) { occ = null; nextOcc = 0; }
    if (r.face === 'dodo') return {face: 'dodo', pose: 'assis'};                       // gros dodo : toujours assis, il pique du nez
    if (r.face === 'veille' || r.face === 'fatigue') return {face: r.face, pose: sitNow ? 'assis' : 'repos'};
    if (sitNow && r.face === 'neutre' && !sluggish && !speaking) { const o = occupation(); if (o) return o; }   // il s'occupe
    const face = mood === 'normal' && !sitNow ? r.face : moodFaces[mood];
    return {face, pose: face === 'boude' ? 'tapote' : sitNow ? 'assis' : 'repos'};
  }
  function baseState0() {
    const valo = document.body.classList.contains('valo'), idle = now() - lastActivity;
    if (dead) return now() - deadSince > 3000 ? { face: 'supporter', pose: 'encourage' } : { face: 'ko', pose: 'ko' };   // mort : KO, puis il encourage ton coéquipier
    if (offline) return { face: 'glitch', pose: 'repos' };
    if (hot) return { face: 'chaud', pose: 'repos' };
    if (valo && !inRound && valState?.live?.running !== false && valState?.live?.state === 'PREGAME')
      return agentLocked ? { face: 'content', pose: 'fier' } : { face: 'reflechit', pose: 'menton' };   // choix de l'agent : il réfléchit avec toi ; agent verrouillé : il est prêt
    if (valo && hud.shop && !dead && now() - hudSeen < 8000) return { face: 'pieces', pose: 'compte' };   // phase d'achat : il compte ses pièces
    if (valo && inRound) {
      if (clutchAt && now() - clutchAt < 100000) return { face: 'concentre', pose: 'cordons' };   // 1 contre X : immobile, cordons serrés
      if (hud.spike) return { face: 'stress', pose: 'repos' };                     // spike posé : il serre les dents
      if (hud.health != null && hud.health > 0 && hud.health < 30) return { face: 'inquiet', pose: 'repos' };   // presque plus de vie
      if (score && score.e - score.a >= 4) return { face: 'determine', pose: 'repos' };   // menés de 4 manches ou plus : il a mis son bandeau
      return { face: 'concentre', pose: 'repos' };
    }
    if (musicOn()) return danceState();
    if (cpuMax) return { face: 'effort', pose: 'effort' };                            // CPU à fond
    if (ramFull) return { face: 'confus', pose: 'gratte' };                           // RAM pleine
    if (downloading && !valo) return { face: 'telecharge', pose: 'repos' };           // gros téléchargement : son écran affiche la progression
    if (panelOpen()) return { face: 'neutre', pose: 'repos' };                        // il lit le panneau avec ses lunettes
    if (!valo && idle > 15 * 60000) return { face: 'dodo', pose: 'repos' };           // un quart d'heure sans personne : gros dodo
    if (!valo && idle > 5 * 60000) return { face: 'veille', pose: 'repos' };
    if (!valo && idle > 2 * 60000) return { face: 'ennui', pose: 'repos' };
    return { face: night() ? 'fatigue' : 'neutre', pose: 'repos' };
  }
  // Petites animations d'attente quand il ne se passe rien (toutes les 20 à 45 s)
  const FIDGETS = [
    () => react(night() ? 'fatigue' : 'kiffe', 'etire', 2600, 0.5, true, night() ? 'baille' : null),
    () => react('neutre', 'tapote', 3200, 0.5, true),
    () => { lookUntil = now() + 1500; lookDir = Math.random() < .5 ? -1 : 1; setTimeout(() => { lookDir = -lookDir; lookUntil = now() + 1300; }, 1400); },
    () => react('ecoute', 'gratte', 2400, 0.5, true),
    () => react('clin', 'repos', 1100, 0.5, true, 'bip'),
    () => whack(),
    () => wipe(),
    () => sneeze(),
    () => { glanceX = -0.7; glanceY = 0.9; glanceHd = 0; glanceUntil = now() + 2000; react('neutre', 'montre', 2200, 0.5, true, null); },
    () => react('sifflote', 'poches', 3400, 0.5, true, 'siffle'),
    () => { if (night()) react('ecoute', 'gratte', 2400, 0.5, true); else chain([Math.random() < 0.5 ? ['effort', 'sport', 4200, null] : ['content', 'pantin', 4200, null], ['essouffle', 'essouffle', 2600, 'essouffle']], 0.5); }   // il se lève faire un peu de sport : squats ou pantin
  ];
  function fidget(base) {
    if (now() < nextFidget || reaction || dragging || splash || lyr.on) return;
    const mood = dailyMood();
    const range = mood === 'rayonnant' ? [12000, 25000] : mood === 'ronchon' ? [40000, 70000] : [20000, 45000];
    nextFidget = now() + range[0] + Math.random() * (range[1] - range[0]);
    const calm = ['neutre', 'fatigue', ...Object.values(moodFaces)].includes(base.face);
    if (!calm || !['repos', 'assis', 'tapote'].includes(base.pose)) return;
    // les 5 d'origine reviennent 7 fois sur 10 ; les nouvelles (plus voyantes) se partagent le reste
    FIDGETS[Math.random() < 0.7 ? Math.floor(Math.random() * 5) : 5 + Math.floor(Math.random() * (FIDGETS.length - 5))]();
  }
  function wanted() {
    if (dragging || splash || lyr.on) { lastEvent = now(); sitNow = false; }
    if (th.on && (dragging || splash || lyr.on || root.hidden)) thStop(dragging);   // on l'attrape en plein morceau : il lâche tout
    if (dragging) return { face: 'surpris', pose: 'attrape' };
    if (th.state && !splash) { lastEvent = lastActivity = now(); sitNow = false; return th.state; }
    try { const l = litEtat(); if (l) { lastEvent = now(); sitNow = l.pose === 'assis'; return l; } } catch (e) {}   // il dort, ou va au lit (lit.js)
    try { const c = cacheEtat(); if (c) { lastEvent = lastActivity = now(); sitNow = false; return c; } } catch (e) {}   // caché derrière Skip (cachette.js)
    try { const c = ccEtat(); if (c) { lastEvent = now(); sitNow = false; return c; } } catch (e) {}   // cache-cache (cachecache.js)
    if (splash) return { face: 'surpris', pose: 'repos' };
    if (reaction && reaction.pose === 'essouffle' && reaction.prio === 2 && musicOn()) reaction = null;   // la musique repart : il repart
    if (reaction && now() < reaction.until) return reaction;
    reaction = null;
    const base = baseState();
    fidget(base);
    return reaction && now() < reaction.until ? reaction : base;
  }
  // prio : 1 petit, 2 normal, 3 manche, 4 énorme, 5 interaction directe
  function react(face, pose, ms, prio, quiet, sound) {
    prio = prio || 2;
    if (reaction && now() < reaction.until && reaction.prio > prio) return;
    reaction = { face: face || 'content', pose: pose || 'repos', until: now() + (ms || 2500), prio, sound, at: now() };
    if (!quiet) lastActivity = now();
    if (!quiet && prio >= 2 && prio < 5) { lastEvent = now(); sitNow = false; }   // un évènement du dashboard le relève ; tes clics non
  }

  function setFace(face) {
    if (face === shownFace) return;
    shownFace = face;
    for (const k in faces) faces[k].setAttribute('display', k === face ? 'inline' : 'none');
    G.screen.classList.remove('bx-flick'); G.screen.getBoundingClientRect();
    if (!reduce.matches) G.screen.classList.add('bx-flick');
    G.screen.classList.toggle('bx-dim', face === 'veille' || face === 'dodo');
  }
  // Capuche : relevée en mode Valorant, baissée sinon. Clic droit pour changer ; le choix est gardé par mode.
  const hoodPref = { normal: 'down', valo: 'up' };
  try { Object.assign(hoodPref, JSON.parse(localStorage.getItem('bonhomme-hood') || '{}')); } catch (e) {}
  const hoodMode = () => document.body.classList.contains('valo') ? 'valo' : 'normal';
  function setHood() {
    const up = hoodPref[hoodMode()] === 'up' ? 'up' : 'down';
    if (up === shownHood) return;
    shownHood = up;
    hoods.forEach(g => g.setAttribute('display', g.dataset.hood === up ? 'inline' : 'none'));
    G.antwrap.setAttribute('transform', up === 'up' ? 'translate(0 -22)' : '');
  }

  // Un bruit à chaque changement d'humeur ou de pose (pas sur les beats, pour ne pas gêner la musique)
  function soundFor(prev, w) {
    if (!prev || now() < quietUntil || voiceLevel() !== null) return;
    const [pf, pp] = prev.split('|');
    if (pp === 'danse' && (w.pose === 'danse' || w.pose === 'attente')) return;
    if (w.pose === 'compte' || w.pose === 'encourage' || w.pose === 'effort' || w.pose === 'cordons' || w.pose === 'hoche' || pp === 'ko') return;
    if (w.pose === 'theremine' || (th.on && w.pose !== 'reverence')) return;             // au thérémine : seul l'instrument s'entend
    if (w.pose === 'menton' || w.pose === 'lit' || w.pose === 'console' || w.pose === 'yoyo' || (OCC_POSES.has(pp) && w.pose === 'assis')) return;   // ses occupations : en silence
    if (w.pose === 'assis' && pp !== 'assis' && w.face !== 'veille') { sfx('boop'); return; }   // pendant la manche ou le PC à fond : silence
    if (reaction && reaction.sound !== undefined && w === reaction) { if (reaction.sound) sfx(reaction.sound); return; }
    if (pp === 'attente' && w.pose === 'danse') return;
    let s = null;
    if (w.pose === 'attrape') s = 'hop';
    else if (pp === 'attrape') s = 'boop';
    else if (w.pose === 'salut') s = 'coucou';
    else if (w.pose === 'facepalm') s = 'paf';
    else if (w.pose === 'reverence') s = 'applaudit';
    else if (w.pose === 'fete') s = 'fete';
    else if (w.pose === 'sursaut') s = 'oh';
    else if (w.pose === 'cafe') s = 'cafe';
    else if (w.pose === 'flex') s = w.face === 'etoiles' ? 'etoile' : 'victoire';
    else if (w.pose === 'applaudit') s = 'applaudit';
    else if (w.pose === 'essouffle') s = 'essouffle';
    else if (w.pose === 'frime') s = 'frime';
    else if (w.pose === 'garde') s = 'garde';
    else s = ({ victoire: 'victoire', colere: 'grogne', surpris: 'oh', ko: 'ko', veille: 'dodo', content: 'bip', triste: 'triste', chaud: 'chaud', glitch: 'glitch', ennui: 'baille', etoiles: 'etoile', etourdi: 'tournis', ecoute: 'hein', ouf: 'ouf', clin: 'bip', rire: 'rire', gene: 'gene', confus: 'hein', fier: 'bip', dodo: 'dodo', micro: 'hein', pleure: 'pleure', rage: 'grogne', sifflote: 'siffle', miam: 'bip', langue: 'bip' })[w.face] || (pf === 'veille' || pf === 'dodo' ? 'reveil' : null);
    if (s === 'bip') { if (now() - lastBip < 15000) return; lastBip = now(); }
    if (s) sfx(s);
  }

