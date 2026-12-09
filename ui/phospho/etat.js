  // ── État : ce qu'il fait en fond, et les réactions passagères par-dessus ──
  let reaction = null;          // { face, pose, until, prio }
  // Thérémine : le spectacle en cours (voir « Thérémine » plus bas). state passe avant toutes ses autres réactions.
  const th = { on: false, state: null, show: null, line: [], i: 0, lo: 60, hi: 72, pitch: .5, vol: 0, vib: 0, nodes: null, timers: [], armed: null };
  let splash = false;           // un splash screen (Valorant détecté, agent verrouillé…) passe par-dessus lui
  let dead = false, lastBeat = 0, lastActivity = Date.now(), dragging = false, dragVx = 0;
  let shownFace = '', shownHood = '', lastSig = '', quietUntil = 0, lastBip = 0;
  let beatN = 0, swayTarget = 0, sway = 0;
  let offline = false, hot = false, inRound = false, lossStreak = 0, hud = {};
  // Lecture / pause : on suit la position de lecture donnée par Windows (envoyée avec les paroles ~20 fois par seconde).
  // Elle avance pendant la lecture et se fige en pause. Le serveur, lui, dit « playing » dès que les paroles sont chargées.
  let mediaSeenAt = 0, mediaActive = false, mediaActiveAt = 0, mediaPos = null, mediaMovedAt = 0, mediaPosAt = 0;
  function noteMedia(d) {
    if (!d) return;
    mediaSeenAt = now();
    mediaActive = d.active !== false && !!(d.artist || d.title);
    if (mediaActive) mediaActiveAt = now();
    const p = d.raw_position ?? d.position;
    if (typeof p === 'number' && isFinite(p)) {
      mediaPosAt = now();
      if (mediaPos !== null && Math.abs(p - mediaPos) > 0.015) mediaMovedAt = now();
      mediaPos = p;
    }
  }
  const mediaKnown = () => now() - mediaSeenAt < 5000;                 // les infos de lecture arrivent bien
  const mediaHere = () => now() - mediaActiveAt < 1200;                 // un morceau est ouvert (un paquet vide isolé ne compte pas)
  const mediaPlaying = () => mediaHere() && now() - mediaMovedAt < 700;  // et sa position a bougé il y a moins de 0,7 s
  // Morceau sans paroles : le serveur n'envoie pas de position. Dans ce cas, impossible de voir la pause : on se fie aux beats.
  const mediaPosKnown = () => now() - mediaPosAt < 2500;
  // Musique = un morceau est vraiment en lecture ET des beats arrivent (en pause, les sons du jeu ou d'une vidéo ne comptent pas).
  // Aucun morceau signalé à Windows : il danse quand même après 15 s de beats continus (appli qui ne prévient pas Windows), sauf en mode Valorant.
  // Sans infos de lecture du tout (flux coupé), on se contente des beats comme avant.
  function musicOn() {
    const beats = now() - lastBeat < 3000;
    if (!mediaKnown()) return now() - lastBeat < 4000;
    if (mediaHere()) return mediaPosKnown() ? mediaPlaying() && beats : beats;
    return beats && now() - Math.max(musicStart, mediaActiveAt) > 15000 && !document.body.classList.contains('valo');
  }
  let deadSince = 0, cpuMax = false, ramFull = false, cpuHigh = 0, glanceUntil = 0, glanceX = 0, glanceY = 0, glanceHd = 0, hoverAt = 0, hoverTimer = null;
  let songBowed = '', valoSince = 0, lastPauseTip = 0, quietLvl = 0, lastStartle = 0;
  let nextFidget = Date.now() + 25000, lookUntil = 0, lookDir = 1, clicks = [], shake = 0, lastTrack = null, wasPlaying = false;
  const night = () => { const d = new Date(), m = d.getHours() * 60 + d.getMinutes(); return m >= 30 && m < 6 * 60; };   // entre 0 h 30 et 6 h
  let beatGaps = [], beatMs = 500;
  // grille de tempo : position du beat (continue) = anchorB + (temps - anchorT) / beatMs ; anchorT = instant réel du beat (réception - latence)
  // calage : chaque beat porte l'heure de détection du serveur ; on mesure en continu le décalage d'horloge + acheminement
  // (le plus petit écart observé = acheminement sans attente), puis on affiche le coup un peu en avance (temps d'affichage)
  let anchorT = 0, anchorB = 0, gridOn = false, lastPhrase = -1, lead = 20, timed = false, transit = 0;
  const offs = [];
  try { const s = localStorage.getItem('phospho-avance'), l = +s; if (s !== null && s !== '' && l >= -300 && l <= 300) lead = l; } catch (e) {}
  // structure du morceau : énergie rapide / lente (tout le spectre et basses), break et drop
  let musicStart = 0, eFast = 0, eSlow = 0, bFast = 0, bSlow = 0, section = 'normal', breakSince = 0, hypeUntilB = -1, lastDropB = -99, dropJump = 0, alertJump = 0;
  // mouvements secondaires (ressorts)
  const sec = { antA: 0, antV: 0, strA: 0, strV: 0, hoodY: 0, hoodV: 0, px: 0, pvx: 0, py: 0, pvy: 0, tx: 0, tvx: 0 };
  let shownBack = false;
  let footL = 0, footR = 0;      // décalage horizontal de chaque pied au sol (unités du dessin)
  let feetCmd = null;            // consigne de pieds donnée par un pas (shuffle, glissé)
  let blinkUntil = 0, nextBlink = Date.now() + 3000, mouseX = -1, mouseY = -1, lookX = 0, lookY = 0, glitchX = 0;
  const now = () => Date.now();

  // Ordre de priorité des états de fond : mort > hors ligne > PC qui chauffe > manche en cours > paroles > musique > veille > ennui > neutre
  // Calme : aucun évènement depuis 45 s (pas de musique, pas de manche, pas d'alerte) → il s'assoit sur son boîtier
  // et balance les pieds. Il reste assis même si tu bouges la souris : tu fais ta vie, il fait la sienne.
  let lastEvent = Date.now(), sitNow = false, clutchAt = 0, celebAt = 0, winStreak = 0;
  const SIT_OK = new Set(['repos', 'assis', 'salut', 'gene', 'etire', 'oreille', 'gratte', 'rire', 'presente', 'tapote', 'fier', 'cafe',
    'menton', 'montre', 'lit', 'console', 'yoyo', 'poches', 'essuie', 'tape_tele', 'applaudit', 'inspire', 'eternue', 'calin', 'frime', 'prie']);
  let dailyLevel = 'normal', moodInGame = false;
  const moodFaces = {rayonnant: 'kiffe', content: 'content', normal: 'neutre', maussade: 'ennui', ronchon: 'boude'};
  const gameForMood = () => moodInGame || inRound || dead || (hud.shop && now() - hudSeen < 8000)
    || ['PREGAME', 'INGAME'].includes(valState?.live?.state);
  const dailyMood = () => gameForMood() ? 'normal' : dailyLevel;
  function postMood(event) {
    fetch('/api/phospho/humeur', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({event})}).catch(() => {});
  }
  let danceSince = null, danceFrameAt = null, danceMoodNext = 0;
  function updateDanceMood(dancing, t) {
    if (!dancing) {
      danceSince = danceFrameAt = null;
      return;
    }
    if (danceFrameAt === null || t - danceFrameAt > 1000) danceSince = t;
    danceFrameAt = t;
    if (t >= danceMoodNext && t - danceSince >= 30000) {
      danceMoodNext = t + 15 * 60 * 1000;
      postMood('danse');
    }
  }

