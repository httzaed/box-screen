  // ── Danse : 32 pas choisis selon le tempo et l'énergie, calés sur une grille de tempo qui anticipe le beat ──
  // b = position dans les beats (continue) ; f = position dans le beat (0 pile sur le beat) ; s = balancier 2 beats ; s2 = balancier 4 beats
  const hit = f => Math.exp(-6 * f);                       // coup sec sur le beat, puis relâche
  const smooth = v => v * v * (3 - 2 * v);
  const DANCES = {
    // groove : genoux qui plient sur le beat, bras pliés qui balancent, hanches qui roulent
    groove: (b, f, s, s2) => ({ sq: hit(f), al: 24 + 8 * s2, ar: -24 + 8 * s2, el: 38 + 12 * hit(f), er: 38 + 12 * hit(f), rot: 3 * s, x: 3 * s }),
    // clap : les mains se rejoignent devant lui un beat sur deux
    clap: (b, f, s, s2) => { const c = Math.floor(b) % 2 ? 0 : Math.exp(-2.5 * f); return { sq: 0.6 * hit(f), al: 30 - 40 * c, el: 40 + 35 * c, ar: -(30 - 40 * c), er: 40 + 35 * c, rot: 2 * s2, hd: 2 * s2 }; },
    // bras en l'air : bras qui alternent là-haut, petit saut sur le 4e temps
    bras: (b, f, s, s2) => { const n = Math.floor(b), hop = n % 4 === 3 ? Math.sin(Math.PI * f) : 0; return { al: 116 + 8 * s2, ar: -116 + 8 * s2, el: 15 + 10 * s, er: 15 - 10 * s, y: -16 * hop, sq: n % 4 === 0 ? hit(f) : 0.4 * hit(f), rot: 3 * s2 }; },
    // pas de côté : il glisse d'un côté sur 2 temps et lève le pied qui part
    cote: (b, f, s, s2) => { const side = Math.floor(b / 2) % 2 ? 1 : -1, p = smooth(Math.min(1, b % 2)); return { x: side * (14 * p - 7), hl: 9 * Math.max(0, s), hr: 9 * Math.max(0, -s), al: 24 - 10 * s2, ar: -24 - 10 * s2, el: 45, er: 45, rot: -3 * s, sq: 0.7 * hit(f) }; },
    // disco : main sur la hanche, l'autre pointe le ciel puis le sol, la tête suit
    disco: (b, f, s, s2) => ({ al: 32, el: 105, ar: -100 - 40 * s2, er: 8, rot: -4 * s, x: 5 * s, hd: 3 * s2, sq: 0.6 * hit(f) }),
    // robot : positions bloquées, coudes à angle droit, qui claquent tous les 2 beats
    robot: (b, f) => { const i = ((Math.floor(b / 2) % 4) + 4) % 4, P = [[85, 90, -14, 0, -5], [14, 0, -85, 90, 5], [85, 90, -85, 90, -5], [40, 90, -40, 90, 5]][i]; return { al: P[0], el: P[1], ar: P[2], er: P[3], hd: P[4], sq: 0.35 * hit(f), robot: 1 }; },
    // bounce (rap) : grosse flexion sur chaque beat, bras pliés ouverts qui pompent
    bounce: (b, f, s, s2) => ({ sq: 1.05 * hit(f), al: 40, ar: -40, el: 70 + 16 * hit(f), er: 70 + 16 * hit(f), rot: 2 * s2, x: 2 * s2 }),
    // balancé : morceau lent, il se balance doucement d'un pied sur l'autre
    balance: (b, f, s, s2) => ({ x: 6 * s2, rot: 4 * s2, sq: 0.35 * hit(f), al: 18 + 6 * s2, ar: -18 + 6 * s2, el: 22, er: 22, hd: 2 * s2 }),
    // vague : bras à l'horizontale, une ondulation passe d'une main à l'autre
    vague: (b) => { const ph = Math.PI * b / 2; return { al: 88 + 14 * Math.sin(ph), el: 32 * Math.sin(ph + 0.9), ar: -(88 + 14 * Math.sin(ph - 1.8)), er: -32 * Math.sin(ph - 0.9), rot: 2 * Math.sin(ph - 0.9), sq: 0.25 }; },
    // floss : les deux bras partent du même côté, les hanches de l'autre
    floss: (b, f, s, s2) => ({ al: 20 + 38 * s2, ar: -20 + 38 * s2, el: 10, er: 10, x: -8 * s2, rot: -5 * s2, sq: 0.45 * hit(f) }),
    // tour : 2 temps de groove, puis un tour complet sur lui-même en 2 temps
    tour: (b, f, s, s2) => { const c = ((b % 4) + 4) % 4, spin = c < 2 ? 0 : smooth((c - 2) / 2); return { spin, sq: c < 2 ? hit(f) : 0.3, al: 26 + 20 * Math.sin(Math.PI * spin), ar: -26 - 20 * Math.sin(Math.PI * spin), el: 25, er: 25, rot: c < 2 ? 3 * s : 0 }; },
    // shuffle : un pied part en coup de pied à chaque beat, l'autre reste planté
    shuffle: (b, f, s) => { const n = Math.floor(b), k = Math.sin(Math.PI * Math.min(1, f * 1.6)), L = n % 2 === 0; return { feet: { fl: L ? -11 * k : 0, fr: L ? 0 : 11 * k }, hl: L ? 10 * k : 0, hr: L ? 0 : 10 * k, sq: 0.7 * hit(f), al: 26 + 10 * s, ar: -26 + 10 * s, el: 80, er: 80, rot: 2 * s }; },
    // pogo : il saute sur chaque beat, bras en l'air
    pogo: (b, f, s) => ({ y: -15 * Math.sin(Math.PI * f), sq: 0.8 * hit(f), al: 132 + 10 * s, ar: -132 + 10 * s, el: 20, er: 20, hl: 0, hr: 0 }),
    // twist : hanches qui pivotent d'un côté à l'autre, genoux pliés, bras en opposition
    twist: (b, f, s) => ({ rot: 6 * s, x: -4 * s, sq: 0.6 + 0.3 * hit(f), al: 34 - 16 * s, ar: -34 - 16 * s, el: 80, er: 80 }),
    // marche : il marche sur place, bras qui balancent
    marche: (b, f, s) => ({ hl: 10 * Math.max(0, s), hr: 10 * Math.max(0, -s), al: 14 - 18 * s, ar: -14 - 18 * s, el: 25, er: 25, sq: 0.3 * hit(f), rot: 1.5 * s }),
    // enchaînement : une petite chorégraphie de 8 temps (poings, bras ouverts, croisés, mains aux hanches, en l'air, clap)
    enchaine: (b, f) => { const P = [[20, 60, -150, 0, -3, 0], [150, 0, -20, 60, 3, 0], [95, 0, -95, 0, 0, 0], [-20, 95, 20, 95, 0, 0], [32, 105, -32, 105, 0, -6], [32, 105, -32, 105, 0, 6], [140, 10, -140, 10, 0, 0], [-10, 75, 10, 75, 0, 0]][((Math.floor(b) % 8) + 8) % 8];
      return { al: P[0], el: P[1], ar: P[2], er: P[3], rot: P[4], x: P[5], sq: 0.6 * hit(f) }; },
    // poing : une main à la hanche, l'autre pompe vers le ciel sur le beat
    poing: (b, f, s) => ({ al: 32, el: 105, ar: -140 + 25 * hit(f), er: 40 - 30 * hit(f), sq: 0.7 * hit(f), rot: -2 * s }),
    // ── Lot « états, visages, danses » : 13 nouveaux pas ──
    // headbang : la tête plonge sur chaque beat, un poing levé
    headbang: (b, f, s, s2) => ({ nd: 1.6 * hit(f), sq: 0.5 * hit(f), al: 36, el: 60 + 20 * hit(f), ar: -150 + 12 * s2, er: 14, rot: 2 * s2, hd: 3 * s }),
    // guitare : air guitar, une main sur le manche, l'autre gratte deux fois par beat
    guitare: (b, f, s, s2) => ({ al: 108 + 4 * s2, el: 12, ar: 6, er: 72 + 16 * Math.sin(4 * Math.PI * b), rot: -5 + 2 * s2, x: 3, hd: -4 + 3 * s, sq: 0.5 * hit(f), nd: 0.5 * hit(f) }),
    // dj : une main sur le casque, l'autre scratche devant lui
    dj: (b, f, s, s2) => ({ al: 142, el: -2, ar: 14, er: 80 + 22 * Math.sin(4 * Math.PI * b) * (Math.floor(b) % 4 < 2 ? 1 : 0.25), hd: -7, nd: 0.6 * hit(f), sq: 0.45 * hit(f), x: 2 * s2, rot: 1.5 * s2 }),
    // tecktonik : les bras moulinent autour de la tête, l'un après l'autre
    tecktonik: (b, f, s) => { const p = Math.PI * b; return { al: 104 + 56 * Math.sin(p), el: -40 - 60 * Math.cos(p), ar: -(104 + 56 * Math.sin(p + 1.6)), er: -40 - 60 * Math.cos(p + 1.6), hl: 8 * Math.max(0, s), hr: 8 * Math.max(0, -s), sq: 0.4 * hit(f), rot: 2 * s }; },
    // cancan : mains sur les hanches, une jambe se lance sur le côté à chaque beat
    cancan: (b, f) => { const n = Math.floor(b), k = Math.sin(Math.PI * Math.min(1, f * 1.5)), L = ((n % 2) + 2) % 2 === 0; return { ll: L ? 48 * k : 0, lr: L ? 0 : -48 * k, hl: L ? 6 * k : 0, hr: L ? 0 : 6 * k, y: -5 * k, rot: (L ? 4 : -4) * k, al: 32, el: 105, ar: -32, er: 105, sq: 0.3 * hit(f) }; },
    // égyptien : bras à angle droit, l'un vers le haut, l'autre vers le bas ; ça s'inverse tous les 2 beats
    egyptien: (b, f) => { const A = ((Math.floor(b / 2) % 2) + 2) % 2 === 0; return { al: 90, el: A ? -90 : 90, ar: -90, er: A ? 90 : -90, x: A ? -5 : 5, hd: A ? -4 : 4, sq: 0.4 * hit(f), robot: 1 }; },
    // arroseur : une main derrière la tête, l'autre bras balaie par à-coups
    arroseur: (b, f) => { const q = ((Math.floor(b * 2) % 8) + 8) % 8, p = q < 4 ? q : 7 - q; return { al: 142, el: -2, ar: -55 - 22 * p, er: -5, rot: -3 + 2 * p, hd: -3 + 2 * p, sq: 0.4 * hit(f), robot: 1 }; },
    // vogue : une pose par beat, les mains encadrent l'écran
    vogue: (b, f) => { const P = [[148, -22, -148, -22, 0, 0], [148, -22, -32, 105, 5, 3], [92, -105, -92, -105, 0, 0], [32, 105, -148, -22, -5, -3], [148, -22, -148, -22, 0, 0], [-20, 95, 20, 95, -6, -2], [92, -105, -32, 105, 4, 2], [32, 105, -92, -105, -4, -2]][((Math.floor(b) % 8) + 8) % 8];
      return { al: P[0], el: P[1], ar: P[2], er: P[3], hd: P[4], rot: P[5], sq: 0.5 * hit(f), robot: 1 }; },
    // slow : morceau très lent, bras serrés contre lui, il se berce
    slow: (b, f, s, s2) => ({ al: -24, el: 118, ar: 24, er: 118, x: 7 * s2, rot: 5 * s2, hd: 3 * s2, sq: 0.25 + 0.1 * hit(f), nd: 0.25 }),
    // briquet : un bras levé qui se balance, l'autre main dans la poche
    briquet: (b, f, s, s2) => ({ ar: -165 + 14 * s2, er: -5, al: -6, el: 62, x: 4 * s2, rot: 3 * s2, hd: 3 * s2, sq: 0.2 * hit(f) }),
    // dab : il dabbe sur le 1er temps, puis groove jusqu'au suivant
    dab: (b, f, s) => { const c = ((b % 4) + 4) % 4; return c < 1.5 ? { al: 135, el: -111, ar: -125, er: 0, hd: -10, rot: -5, x: -3, sq: 0.5, nd: 0.4, robot: 1 } : { sq: hit(f), al: 24, ar: -24, el: 45, er: 45, rot: 3 * s }; },
    // épaules : les épaules roulent deux fois par beat, bras relâchés
    epaules: (b, f, s, s2) => ({ rot: 3.5 * Math.sin(2 * Math.PI * b), al: 20, el: 35 + 8 * Math.sin(2 * Math.PI * b), ar: -20, er: 35 - 8 * Math.sin(2 * Math.PI * b), x: 2 * s2, sq: 0.3 + 0.2 * hit(f) }),
    // sautille : petits bonds d'un côté à l'autre
    sautille: (b, f, s, s2) => ({ x: 8 * s2, y: -7 * Math.sin(Math.PI * f), al: 40 + 10 * s, ar: -40 + 10 * s, el: 60, er: 60, rot: 2 * s2, sq: 0.5 * hit(f) }),
    // glissé (façon moonwalk de côté) : le corps glisse, un pied à plat glisse, l'autre reste sur la pointe
    // chouchou : SA danse, qu'on ne voit que sur son morceau préféré (8 temps : mains sur l'écran, petits pas bras ouverts, il pointe le ciel, petit tour sauté)
    chouchou: (b, f, s) => {
      const n = ((Math.floor(b) % 8) + 8) % 8, h = hit(f), up = Math.sin(Math.PI * f);
      if (n < 2) return { al: 138, el: -27, ar: -138, er: -27, hd: 7 * s, rot: 2.5 * s, sq: 0.5 * h };
      if (n < 4) { const L = n === 2; return { al: 95, ar: -95, el: 22, er: 22, rot: 5 * s, x: 4 * s, hl: L ? 9 * up : 0, hr: L ? 0 : 9 * up, sq: 0.4 * h }; }
      if (n < 6) { const R = n === 4; return { al: R ? 32 : 150, el: R ? 105 : 0, ar: R ? -150 : -32, er: R ? 0 : 105, x: R ? 6 : -6, rot: R ? -3 : 3, hd: R ? 4 : -4, sq: 0.6 * h }; }
      const p = smooth(clamp((((b % 8) + 8) % 8 - 6) / 2, 0, 1));
      return { spin: p, al: 40, ar: -40, el: 95, er: 95, sq: 0.3 + 0.3 * h, y: -9 * Math.sin(Math.PI * p) };
    },
    glisse: (b, f) => { const n = Math.floor(b), L = n % 2 === 0; return { x: 12 * Math.sin(Math.PI * b / 4), feet: { slide: L ? 'L' : 'R' }, hl: L ? 0 : 5, hr: L ? 5 : 0, al: 22, ar: -22, el: 62, er: 62, sq: 0.3 * hit(f), rot: 1.5 * Math.sin(Math.PI * b / 4) }; }
  };
  // familles de pas selon le tempo (lent < 92 BPM < moyen < 126 BPM < rapide) et l'énergie du passage
  const POOLS = {
    lent_doux: ['balance', 'vague', 'groove', 'marche', 'slow', 'briquet'],
    lent_fort: ['bounce', 'groove', 'clap', 'vague', 'poing', 'epaules', 'briquet'],
    moyen_doux: ['groove', 'balance', 'clap', 'disco', 'marche', 'epaules', 'egyptien'],
    moyen_fort: ['groove', 'clap', 'disco', 'cote', 'floss', 'bounce', 'bras', 'twist', 'enchaine', 'poing', 'dab', 'vogue', 'arroseur', 'cancan', 'dj', 'guitare'],
    rapide_doux: ['groove', 'robot', 'cote', 'glisse', 'marche', 'sautille', 'egyptien'],
    rapide_fort: ['bras', 'robot', 'shuffle', 'floss', 'tour', 'glisse', 'disco', 'pogo', 'twist', 'tecktonik', 'headbang', 'guitare', 'cancan', 'dj', 'sautille', 'dab'],
    hype: ['bras', 'shuffle', 'tour', 'floss', 'robot', 'pogo', 'headbang', 'tecktonik', 'guitare']
  };
  const NEUTRAL = { al: 14, ar: -14, el: 8, er: 8, hl: 0, hr: 0, ll: 0, lr: 0, hd: 0, nd: 0, y: 0, rot: 0, x: 0, sq: 0, spin: 0 };
  let danceMove = 'groove', prevMove = 'groove', moveSince = -99, lastTour = -99;
  const bpmNow = () => 60000 / beatMs;
  const half = () => beatMs < 430;                         // > 140 BPM : il danse à mi-tempo
  function beatPos() { return gridOn ? anchorB + (now() - anchorT) / beatMs : beatN; }
  function poolName() {
    if (beatPos() < hypeUntilB) return 'hype';
    const bpm = half() ? bpmNow() / 2 : bpmNow(), tempo = bpm < 92 ? 'lent' : bpm < 126 ? 'moyen' : 'rapide';
    if (prevuOn()) return tempo + (prevuFort() ? '_fort' : '_doux');   // morceau analysé : il se lâche sur les refrains
    return tempo + (eSlow < 0.22 ? '_doux' : '_fort');
  }
  let chouRun = 0;
  function pickMove(B) {                                    // pas suivant, jamais le même deux fois de suite, le tour rarement
    if (favOn() && poolName() !== 'hype') {                 // son morceau : sa danse à lui, 2 phrases sur 3
      if (danceMove !== 'chouchou') { prevMove = danceMove; danceMove = 'chouchou'; moveSince = B; chouRun = 1; return; }
      if (chouRun < 2 || B - moveSince < 6) { chouRun++; return; }
      chouRun = 0;
    }
    const pool = POOLS[poolName()].filter(m => m !== danceMove && !(m === 'tour' && B - lastTour < 32));
    // Morceau analysé : la même partie redonne les mêmes pas, écoute après écoute (il connaît le morceau)
    const m = (prevuOn() ? pool[prevuChoix(pool.length)] : pool[Math.floor(Math.random() * pool.length)]) || 'groove';
    prevMove = danceMove; danceMove = m; moveSince = B;
    if (m === 'tour') lastTour = B;
  }
  // Énergie, break et drop : spectre réel (basses = 6 premières bandes) si dispo, sinon volume
  function updateMusic(dt) {
    let full = 0, bass = 0;
    const bands = (typeof audioData !== 'undefined' && audioData && audioData.bands) || null;
    if (bands && bands.length) { for (let i = 0; i < bands.length; i++) full += bands[i] || 0; full /= bands.length; for (let i = 0; i < 6; i++) bass += bands[i] || 0; bass /= 6; full = Math.min(1, full * 1.8); }
    else { full = (typeof state !== 'undefined' && state && state.level) || 0; bass = full; }
    const a = Math.min(1, 0.12 * dt), sl = Math.min(1, 0.004 * dt);
    if (full > 0.5 && quietLvl < 0.05 && !musicOn() && !mediaPlaying() && now() - mediaMovedAt > 3000 && !(inRound && document.body.classList.contains('valo')) && now() - lastStartle > 10000 && !dragging) { lastStartle = now(); react('surpris', 'sursaut', 1200, 3); }
    quietLvl += (full - quietLvl) * Math.min(1, 0.03 * dt);
    eFast += (full - eFast) * a; eSlow += (full - eSlow) * sl;
    bFast += (bass - bFast) * a; bSlow += (bass - bSlow) * sl;
    const music = musicOn(), B = beatPos();
    if (!music) { section = 'normal'; return; }
    if (prevuOn()) {                                     // morceau analysé : les coupures et les drops viennent de l'analyse
      section = prevuCoupure() ? 'break' : 'normal';
      if (dropJump > 0) dropJump = Math.max(0, dropJump - dt * 16.67 / (beatMs * 1.1));
      return;
    }
    // break : l'énergie s'effondre par rapport à la moyenne du morceau
    const settled = now() - musicStart > 8000;           // il faut quelques secondes pour connaître le niveau du morceau
    if (section !== 'break' && settled && eSlow > 0.12 && eFast < eSlow * 0.5 && B - lastDropB > 8) { section = 'break'; breakSince = now(); }
    if (section === 'break') {
      const back = bFast > Math.max(0.2, bSlow * 1.35) || eFast > eSlow * 1.15;
      if (back && now() - breakSince > beatMs * 1.5) drop(B);                 // ça repart : DROP
      else if (back || now() - breakSince > 16 * beatMs) section = 'normal';   // fausse alerte ou break trop long
    } else if (settled && bSlow > 0.05 && bFast > Math.max(0.35, bSlow * 1.9) && B - lastDropB > 16) drop(B);   // grosse montée de basses sans break
    if (dropJump > 0) dropJump = Math.max(0, dropJump - dt * 16.67 / (beatMs * 1.1));
  }
  function drop(B) {
    section = 'normal'; lastDropB = B; hypeUntilB = B + 8; dropJump = 1;
    pickMove(B);
  }
  function danceState() {
    if (section === 'break' && !reduce.matches) return { face: 'surpris', pose: 'attente' };
    if (prevuAttente() || prevuMontee() !== null) return { face: 'determine', pose: 'danse' };   // il sent venir le drop
    const B = beatPos(), lyrics = typeof state !== 'undefined' && state && state.cascade === 'lyrics';
    if (B < hypeUntilB) return { face: B < hypeUntilB - 5 ? 'victoire' : 'kiffe', pose: 'danse' };
    if (lyrics) {
      // il chante quand la voix chante (mots minutés du karaoké), et danse sans chanter pendant les passages instrumentaux
      const kv = typeof window.karaokeVoice === 'function' ? window.karaokeVoice(performance.now()) : null;
      return { face: kv && kv.gap ? 'kiffe' : 'chante', pose: 'danse' };
    }
    if (favOn() || tasteOn()) return { face: 'kiffe', pose: 'danse' };
    if (danceMove === 'headbang' || danceMove === 'guitare') return { face: 'rock', pose: 'danse' };   // ça envoie : visage de rockeur
    const phrase = Math.floor(B / 8);
    if (poolName().startsWith('lent')) return { face: 'kiffe', pose: 'danse' };
    if (eSlow >= 0.22 && phrase % 2 === 1) return { face: 'eq', pose: 'danse' };   // passage instrumental qui tape : l'écran devient un égaliseur
    return { face: eFast > eSlow * 1.2 && eSlow > 0.2 ? 'kiffe' : 'content', pose: 'danse' };
  }
  function dancePose() {
    const raw = beatPos(), b = half() ? raw / 2 : raw;
    const phraseLen = half() ? 16 : 8, phrase = Math.floor(raw / phraseLen);
    if (lastPhrase === -1 && favOn() && danceMove !== 'chouchou') { prevMove = danceMove; danceMove = 'chouchou'; moveSince = raw; chouRun = 1; }   // dès les premières notes
    if (phrase !== lastPhrase) { if (lastPhrase !== -1) pickMove(raw); lastPhrase = phrase; }
    const f = b - Math.floor(b), s = Math.sin(Math.PI * b), s2 = Math.sin(Math.PI * b / 2);
    const cur1 = DANCES[danceMove](b, f, s, s2), old = DANCES[prevMove](b, f, s, s2);
    const mix = smooth(clamp((raw - moveSince) / (half() ? 2 : 1), 0, 1));   // fondu sur 1 beat
    const hype = raw < hypeUntilB;
    const amp = hype ? 1.3 : 0.65 + 0.6 * clamp(eSlow * 2.2, 0, 1), out = {};
    for (const k in NEUTRAL) {
      if (k === 'spin') { out.spin = mix > 0.5 ? (cur1.spin || 0) : (old.spin || 0); continue; }
      const v1 = k in cur1 ? cur1[k] : NEUTRAL[k], v0 = k in old ? old[k] : NEUTRAL[k];
      const a = k === 'sq' || k === 'hl' || k === 'hr' ? 1 : (k === 'al' || k === 'ar' || k === 'el' || k === 'er') ? (hype ? 1 : Math.min(1, 0.85 + 0.3 * eSlow)) : amp;
      out[k] = NEUTRAL[k] + (v0 + (v1 - v0) * mix - NEUTRAL[k]) * a;
    }
    out.hd -= out.rot * 0.4;                                // la tête compense le roulis (effet bobblehead)
    out.robot = cur1.robot && mix > .5;
    out.feet = mix > 0.5 ? cur1.feet : old.feet;
    return rythmeForme(prevuPose(out));
  }
  // Jeu de rythme (ui/rythme/) : il danse plus grand quand Hedi est précis, et trébuche quand Hedi rate
  function rythmeForme(out) {
    const r = window.rythme;
    if (!r || !r.joue) return out;
    const f = clamp(r.forme, 0, 1), k = 0.55 + 0.75 * f;
    for (const c of ['x', 'rot', 'y', 'hd']) out[c] *= k;
    out.sq *= 0.6 + 0.6 * f;
    const age = now() - (r.rateAt || 0);
    if (age >= 0 && age < 450) {                            // faux pas : il part de travers, un bras en l'air
      const m = 1 - age / 450, cote = r.rateCote || 1;
      out.rot += 14 * m * cote; out.x -= 9 * m * cote; out.hd += 10 * m * cote;
      out.al = out.al * (1 - m) + 70 * m; out.ar = out.ar * (1 - m) - 150 * m; out.sq += 0.5 * m;
      out.robot = false;
    }
    return out;
  }

