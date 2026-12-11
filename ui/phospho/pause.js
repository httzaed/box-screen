  // ── Pause en pleine danse : il est déçu ──
  // Seulement une vraie pause : il attend 3 s avant de faire la tête (vérifié 4 fois par seconde).
  // Entre deux morceaux, la lecture s'arrête un instant (le suivant se charge) : ce n'est pas une pause.
  // Rien donc si la lecture repart, si un autre morceau arrive, ou si l'arrêt tombe au début ou à la fin du morceau.
  const PAUSE_ATTENTE = 3000;
  let pauseAt = 0, pauseTrack = null, pauseBord = false;
  function pauseTour() {
    const t = now();
    const playing = mediaKnown() && mediaPosKnown() ? mediaPlaying() : t - lastBeat < 4000;
    const tr = (typeof state !== 'undefined' && state && state.track) || null;
    if (wasPlaying && !playing && t - lastBeat < 4000) {               // la lecture vient de s'arrêter en pleine danse
      const dur = (typeof state !== 'undefined' && state && +state.duration) || 0;
      pauseAt = t; pauseTrack = tr;
      pauseBord = mediaPos != null && (mediaPos < 3 || (dur > 0 && dur - mediaPos < 5));
    }
    if (pauseAt && (playing || tr !== pauseTrack)) pauseAt = 0;      // ça repart, ou c'était un changement de morceau
    if (pauseAt && t - pauseAt >= PAUSE_ATTENTE) {
      pauseAt = 0;
      if (!pauseBord && !lyr.on) react('triste', 'triste', 1800, 1);
    }
    wasPlaying = playing && t - lastBeat < 4000;
  }
  setInterval(pauseTour, 250);
