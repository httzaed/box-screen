  // Lore (source : wiki Valorant). Une phrase par sujet, tirées sans remise elles aussi.
  const LORE = [
    'Brimstone, agent 01, s’appelle Liam Byrne. Ancien pompier, puis forces spéciales.',
    'Avant le Protocole, Viper (Sabine Callas) était directrice scientifique chez Kingdom.',
    'Personne ne connaît le vrai nom d’Omen. Lui-même a perdu la mémoire.',
    'Killjoy dirigeait la R&D de Kingdom à 18 ans. C’est elle qui a construit le téléporteur Alpha-Oméga.',
    'Le casier de l’agent 08 est vide : numéro retiré, photo enlevée. Personne ne sait qui c’était.',
    'Phoenix s’appelle Jamie Adeyemi et vient de Peckham, à Londres.',
    'Jett, c’est Han Sunwoo, de Corée du Sud. Elle jure qu’elle n’y est pour rien dans l’incident de Venise.',
    'Raze, c’est Tayane Alves, dite Tatá, de Bahia. Son combat : virer Kingdom de sa ville.',
    'Fade a commencé par faire chanter le Protocole. Ils l’ont recrutée au lieu de l’arrêter.',
    'Chamber, de son vrai nom Vincent Fabron, est français. Il a ramené les plans du téléporteur Alpha-Oméga.',
    'C’est Neon qui fournit l’énergie du téléporteur Alpha-Oméga. Une batterie sur pattes.',
    'Iso était un tueur à gages envoyé pour éliminer Omen. Il a fini par changer de camp.',
    'KAY/O vient d’une autre ligne temporelle. Un robot anti-Radiants qui se bat avec des Radiants.',
    'Gekko a été recruté après avoir volé des radivores dans un labo Kingdom à Los Angeles.',
    'La base du Protocole est cachée sur une île volcanique. Adresse non communiquée.',
    'Le Protocole a pris une base aux Scions d’Hourglass sur l’île Jan Mayen. La même île qu’Abyss.',
    'En entrant au Protocole, chaque agent laisse sa vie d’avant et prend un nom de code.',
    'La radianite de la Terre Alpha brille en vert. Celle de la Terre Oméga brille en orange.',
    'Pearl et Lotus sont sur la Terre Oméga. Là-bas, c’est le Protocole qui attaque.',
    'Le Nexus de la Terre Alpha a été détruit. Personne ne sait comment.',
    'La Terre Oméga manque de radianite. C’est pour ça que la Légion vient la voler sur Alpha.',
    'Dans la cinématique DUELISTS, le sac de Jett Oméga affichait « Earth 67 ». Riot dit que ça n’aurait pas dû rester.',
    'Le REALM n’existe que sur la Terre Alpha. ATLAS, que sur la Terre Oméga.',
    'Sova s’appelait Filin avant le Protocole. C’est lui qui a sorti Deadlock de la Chambre forte, au Svalbard.',
    'Breach est né sans bras. Il était en cavale quand le Protocole l’a recruté.',
    'Reyna, de son vrai nom Zyanya Mondragón, tient un refuge pour enfants.',
    'Omen a fait entrer Clove au Protocole. Clove a ensuite décrypté un journal d’Hourglass.',
    'Veto a protégé Mary Adeyemi en se faisant passer pour son garde du corps. Adeyemi, comme Phoenix.',
    'Breeze est dans le triangle des Bermudes, Haven à Thimphu au Bhoutan, Icebox sur l’île Bennett en Russie.',
  ];
  // Hush, le main : sujet à part, pour qu’il revienne aussi souvent que les autres
  const LORE_HUSH = [
    'Hush vient du Guangdong, sur la côte sud de la Chine. Troisième agente chinoise après Sage et Iso.',
    'Hush porte le numéro 31 mais c’est la 30e agente jouable. La faute au casier 08, toujours vide.',
    'Hush a été dévoilée le 18 octobre 2026 à Shanghai, en ouverture de la finale des Champions.',
    'Hush est la 9e Duelliste du jeu. Ton main a de la concurrence à la maison.',
    'Passif de Hush, Télékinésie : elle ramasse armes et spike de plus loin. Les autres se baissent encore.',
    'Une des répliques de maîtrise de Hush : « I Am Soup ». Cherche pas.',
    'Le Flow de Hush va moins vite que le dash de Jett. Plus classe, par contre.',
  ];
  // Pour ton meilleur agent et ta meilleure map
  const LORE_AGENT = {
    Brimstone: 'Liam Byrne, des États-Unis', Viper: 'Sabine Callas, des États-Unis', Killjoy: 'Klara Böhringer, d’Allemagne',
    Cypher: 'Amir El Amari, du Maroc', Sova: 'Sasha Novikov, de Russie', Sage: 'Wei Ling Ying, de Chine',
    Phoenix: 'Jamie Adeyemi, d’Angleterre', Jett: 'Han Sunwoo, de Corée du Sud', Reyna: 'Zyanya Mondragón, du Mexique',
    Raze: 'Tayane Alves, du Brésil', Breach: 'Erik Torsten, de Suède', Skye: 'Kirra Foster, d’Australie',
    Yoru: 'Kiritani Ryo, du Japon', Astra: 'Efia Danso, du Ghana', Chamber: 'Vincent Fabron, de France',
    Neon: 'Tala Nicole Dimaapi Valdez, des Philippines', Fade: 'Hazal Eyletmez, de Turquie', Harbor: 'Varun Batra, d’Inde',
    Gekko: 'Mateo Armendáriz De la Fuente, des États-Unis', Deadlock: 'Iselin Solem, de Norvège', Iso: 'Li Zhao Yu, de Chine',
    Clove: 'Ollie Baird, d’Écosse', Waylay: 'Ariya Saengkaew, de Thaïlande',
  };
  const LORE_MAP = {
    Bind: ['Rabat, au Maroc', 'Alpha'], Haven: ['Thimphu, au Bhoutan', 'Alpha'], Split: ['Tokyo', 'Alpha'],
    Ascent: ['Venise', 'Alpha'], Icebox: ['l’île Bennett, en Russie', 'Alpha'], Breeze: ['le triangle des Bermudes', 'Alpha'],
    Fracture: ['Santa Fe, au Nouveau-Mexique', 'Alpha'], Pearl: ['Lisbonne', 'Oméga'], Lotus: ['les Ghâts occidentaux, en Inde', 'Oméga'],
    Sunset: ['Los Angeles', 'Alpha'], Abyss: ['l’île Jan Mayen, en Norvège', 'Alpha'], Corrode: ['le Mont-Saint-Michel', 'Oméga'],
  };
  // Tirage sans remise mémorisé dans le navigateur : survit aux rechargements et se partage entre les pages ouvertes.
  function bagNext(name, items) {
    if (!items.length) return null;
    let bag = [];
    try { bag = JSON.parse(localStorage.getItem('valo-bag-' + name) || '[]'); } catch (e) {}
    bag = (Array.isArray(bag) ? bag : []).filter(x => items.includes(x));
    if (!bag.length) {
      bag = items.slice().sort(() => Math.random() - 0.5);
      let prev = null; try { prev = localStorage.getItem('valo-bag-last-' + name); } catch (e) {}
      if (bag.length > 1 && bag[bag.length - 1] === prev) bag.unshift(bag.pop());   // pas deux fois le même à la suite
    }
    const x = bag.pop();
    try { localStorage.setItem('valo-bag-' + name, JSON.stringify(bag)); localStorage.setItem('valo-bag-last-' + name, x); } catch (e) {}
    return x;
  }
  function factLast() { try { return +localStorage.getItem('valo-fact-last') || 0; } catch (e) { return 0; } }

  let lv = { key: '', a: 0, e: 0, seq: [], maxDeficit: 0, maxLead: 0, half: false, mpUs: false, mpThem: false, ot: false, cb: false, blown: false };
  let compoSeen = '';
  let lastPick = '', lastSeenMatch = null, lastQuipFact = Date.now(), lastTier = null, lastElo = null;
  let lastConseil = '';
  function watch(v) {
    const live = v.live || {}, st = live.running ? live.state : null;
    const stats = v.stats ? (compOnly ? v.stats.competitive : v.stats.all) : null;
    // Score en direct : séries, pistolet, mi-temps, balles de match, prolongation, remontada
    const mode = quipMode(live);
    if (st === 'INGAME' && mode !== 'other' && live.score_ally != null && live.score_enemy != null) {
      const key = live.match_id || (live.map || '') + '|' + (live.queue_id || '');
      const a = +live.score_ally, e = +live.score_enemy;
      if (lv.key !== key || a < lv.a || e < lv.e || a + e > lv.a + lv.e + 1) lv = { key, a, e, seq: [], maxDeficit: Math.max(0, e - a), maxLead: Math.max(0, a - e), half: false, mpUs: false, mpThem: false, ot: false, cb: false, blown: false };
      const regular = ['competitive', 'unrated', 'premier'].includes(String(live.queue_id || '').toLowerCase());
      if (a + e > lv.a + lv.e) {
        const wonRound = a > lv.a;
        window.dispatchEvent(new CustomEvent('boxscreen:round', { detail: { won: wonRound, a, e } }));
        lv.seq.push(wonRound); lv.a = a; lv.e = e;
        lv.maxDeficit = Math.max(lv.maxDeficit, e - a);
        lv.maxLead = Math.max(lv.maxLead, a - e);
        const total = a + e;
        let n = 0; for (let i = lv.seq.length - 1; i >= 0 && lv.seq[i] === wonRound; i--) n++;
        if (mode === 'duel') {
          let losses = 0;
          for (let i = lv.seq.length - 2; i >= 0 && !lv.seq[i]; i--) losses++;
          const vars = { a, e, d: lv.maxDeficit, n };
          const event = wonRound && (a === e && lv.maxDeficit >= 2 ? Q.duelLevel
            : losses >= 3 ? Q.duelBreak : n === 3 || n === 5 ? Q.duelRun : null);
          if (event) quip('duel' + key + ':' + total, event, { ...vars, n: event === Q.duelBreak ? losses : n }, 'good', 0, 'Escarmouche', false, 4500);
          if (a >= e) lv.maxDeficit = 0;
        } else {
          if (total === 1 || (regular && total === 13))
            quip('pistol' + key + total, total === 1 ? (wonRound ? Q.pistolWin : Q.pistolLoss) : (wonRound ? Q.pistolWin2 : Q.pistolLoss2),
              {}, wonRound ? 'good' : 'bad', 0, 'Pistolet');
          if (n === 3 || n === 5 || n === 7) quip('streak' + key + total, wonRound ? Q.streakWin : Q.streakLoss, { n }, wonRound ? 'good' : 'bad', 0, 'Série de ' + n);
          if (regular && total === 12 && !lv.half) { lv.half = true; quip('half' + key, a - e >= 3 ? Q.halfGood : e - a >= 3 ? Q.halfBad : Q.half, { a, e }, '', 0, 'Mi-temps'); }
          if (regular && a === 12 && e < 12 && !lv.mpUs) { lv.mpUs = true; quip('mpus' + key, Q.matchPointUs, {}, 'good', 0, 'Balle de match'); }
          if (regular && e === 12 && a < 12 && !lv.mpThem) { lv.mpThem = true; quip('mpthem' + key, Q.matchPointThem, {}, 'bad', 0, 'Balle de match'); }
          if (igBy2(live) && a === 12 && e === 12 && !lv.ot) {
            lv.ot = true;
            quip('ot' + key, wonRound ? Q.forceOT : Q.overtime, {}, wonRound ? 'epic' : '', 0, 'Prolongation');
          }
          if (!lv.cb && lv.maxDeficit >= 4 && a >= e) { lv.cb = true; quip('cb' + key, Q.comeback, { d: lv.maxDeficit }, 'epic', 0, 'Remontada'); }
          if (!lv.blown && lv.maxLead >= 5 && a <= e) { lv.blown = true; quip('bl' + key, Q.blownLead, { d: lv.maxLead, a, e }, 'bad', 0, 'Avance envolée'); }
          // Manche bonus : la 2e de chaque mi-temps, juste après un pistolet gagné
          const L2 = lv.seq.length;
          if ((total === 2 || (regular && total === 14)) && L2 >= 2 && lv.seq[L2 - 2] === true)
            quip('bonus' + key + total, wonRound ? Q.bonusWon : Q.bonusLost, {}, wonRound ? 'good' : 'bad', 0, 'Manche bonus');
        }
      }
    } else lv.key = '';
    // Compo de ton équipe, une fois par partie, dans les 2 premières manches
    if (mode === 'rounds' && st === 'INGAME' && v.select && (+live.score_ally || 0) + (+live.score_enemy || 0) <= 1) {
      const mates = (live.players || []).filter(p => p.team === 'ally' && p.agent), ck = String(live.match_id || live.map || '');
      if (mates.length === 5 && compoSeen !== ck) {
        compoSeen = ck;
        const cnt = roleCount(mates, v.select.role_of || {});
        if (Object.values(cnt).reduce((x, y) => x + y, 0) === 5) {
          if (!cnt['Contrôleur']) quip('cpS' + ck, Q.compoNoSmoke, {}, 'bad', 0, 'Compo');
          else if ((cnt['Duelliste'] || 0) >= 3) quip('cpD' + ck, Q.compoDuelists, { n: cnt['Duelliste'] }, '', 0, 'Compo');
        }
      }
    }
    // Sélection : un conseil tiré des dernières fiches de coaching sur cette map. Une bulle de Phospho, une fois par match.
    if (st === 'PREGAME' && live.map) {
      const ck = (live.match_id || '') + '|' + live.map;
      if (ck !== lastConseil) {
        lastConseil = ck;
        fetch('/api/valorant/conseil?map=' + encodeURIComponent(live.map), { cache: 'no-store' })
          .then(r => r.ok ? r.json() : null)
          .then(d => { if (d && d.text && window.phospho && window.phospho.dire) setTimeout(() => window.phospho.dire(d.text, 12000), 4000); })
          .catch(() => {});
      }
    } else if (st !== 'PREGAME') lastConseil = '';
    // Sélection : agent verrouillé et map, comparés à tes stats
    if (mode === 'rounds' && st === 'PREGAME' && live.agent && live.agent_state === 'locked' && stats && stats.games) {
      const k = live.agent + '|' + (live.map || '');
      if (k !== lastPick) {
        lastPick = k;
        const ag = (stats.mains || []).find(x => x.name === live.agent);
        const best = (stats.best_agents || [])[0];
        if (best && best.name === live.agent) quip('ab' + k, Q.agentBest, { agent: live.agent, wr: best.winrate }, 'good', 60000, 'Sélection');
        else if (ag) quip('am' + k, Q.agentMain, { agent: live.agent, games: ag.games, wr: ag.winrate }, '', 60000, 'Sélection');
        else quip('ar' + k, Q.agentRare, { agent: live.agent }, '', 60000, 'Sélection');
        const cb = [...((stats.combos || {}).best || []), ...((stats.combos || {}).worst || [])].find(x => x.agent === live.agent && x.map === live.map);
        if (cb) quip('cb' + k, cb.winrate >= 55 ? Q.comboGood : Q.comboBad, { agent: live.agent, map: live.map, wr: cb.winrate, games: cb.games }, cb.winrate >= 55 ? 'good' : 'bad', 60000, 'Combo');
        else if (live.map) {
          const good = (stats.best_maps || []).find(x => x.name === live.map), bad = (stats.worst_maps || []).find(x => x.name === live.map);
          if (good) quip('mg' + k, Q.mapGood, { map: live.map, wr: good.winrate, games: good.games }, 'good', 60000, 'La map');
          else if (bad) quip('mb' + k, Q.mapBad, { map: live.map, wr: bad.winrate, games: bad.games }, 'bad', 60000, 'La map');
        }
      }
    } else if (st !== 'PREGAME') lastPick = '';
    // Nouveau match terminé : récap et série de la session
    const rc = v.recap;
    if (rc && rc.match_id) {
      if (lastSeenMatch === null) lastSeenMatch = rc.match_id;
      else if (st === 'MENUS' && rc.match_id !== lastSeenMatch) {
        lastSeenMatch = rc.match_id;
        const me = rc.me || {}, mu = me.multis || {}, id = rc.match_id;
        if (quipMode(rc) === 'duel' && ['win', 'loss'].includes(rc.result) && [rc.rounds_won, rc.rounds_lost, me.kills, me.deaths].every(Number.isInteger)) {
          quip('duelResult' + id, Q.duelResult, { result: rc.result === 'win' ? 'Victoire' : 'Défaite', a: rc.rounds_won, e: rc.rounds_lost,
            map: rc.map || 'la carte', k: me.kills, d: me.deaths }, rc.result === 'win' ? 'good' : '', 0, 'Escarmouche');
        }
        if (quipMode(rc) === 'rounds') {
          const kdv = (me.kills || 0) / Math.max(1, me.deaths || 0);
          const bestN = (me.best_round || {}).n || '?';
          // On rassemble tout, puis seules les 4 plus fortes passent (doré, puis bien ou aïe, puis le reste)
          const post = [], add = (...args) => post.push(args);
          if (mu.ACE) add('ace' + id, Q.ace, { n: bestN }, 'epic', 0, 'ACE');
          const big = (me.clutches || []).filter(c => c.vs >= 3).sort((x, y) => y.vs - x.vs)[0];
          if (big) add('cl' + id, Q.clutchBig, { vs: big.vs, n: big.round }, big.vs >= 4 ? 'epic' : 'good', 0, 'Clutch 1v' + big.vs);
          if (me.mvp_match) add('mvp' + id, Q.mvp, {}, 'epic', 0, 'MVP');
          else if (me.mvp_team) add('tmvp' + id, Q.teamMvp, {}, 'good', 0, 'MVP d’équipe');
          if (!mu.ACE && mu['4K']) add('4k' + id, Q.quad, { n: bestN }, 'good', 0, '4K');
          if (rc.result === 'win' && (rc.rounds_won + rc.rounds_lost) > 24) add('otw' + id, Q.otWin, {}, 'good', 0, 'Prolongation');
          const rounds = rc.rounds || [];
          const thrifty = rounds.filter(r => r.win && r.ceremony === 'Thrifty').length;
          const flaw = rounds.filter(r => r.win && r.ceremony === 'Flawless').length;
          if (thrifty) add('th' + id, Q.thrifty, { what: thrifty > 1 ? thrifty + ' manches gagnées' : 'Une manche gagnée' }, 'good', 0, 'Éco gagnée', true);
          if (flaw >= 3) add('fl' + id, Q.flawless, { n: flaw }, 'good', 0, 'Flawless', true);
          if ((me.fd || 0) >= 5) add('fb' + id, Q.firstBlood, { n: me.fd }, 'good', 0, 'First blood', true);
          const allies = (rc.players || []).filter(p => p.team === 'ally');
          const isLast = allies.length >= 4 && !mu.ACE && !big && kdv < 1 && allies.every(p => p.self || (p.score || 0) > (me.score || 0));
          if (rc.result === 'loss' && rc.rounds_lost - rc.rounds_won >= 7) add('st' + id, Q.stomped, { w: rc.rounds_won, l: rc.rounds_lost }, 'bad', 0, 'Raclée');
          else if (kdv < 0.6 && me.deaths >= 10) add('ro' + id, Q.rough, { kd: fr(kdv.toFixed(2)), k: me.kills, d: me.deaths, a: me.assists }, 'bad', 0);
          else if (isLast) add('bf' + id, Q.bottomFrag, {}, 'bad', 0, 'Bottom frag');
          const ms = (v.matches || []).filter(m => quipMode(m) === 'rounds');
          let n = 0; while (n < ms.length && ms[n].result === (ms[0] || {}).result) n++;
          if (ms[0] && ms[0].result === 'loss' && n >= 3) add('ls' + id, Q.lossStreak, {}, 'bad', 0, n + ' défaites');
          if (ms[0] && ms[0].result === 'win' && n >= 3) add('ws' + id, Q.winStreak, { n }, n >= 5 ? 'epic' : 'good', 0, n + ' victoires');
          // Note de perf sur 1000
          if (me.grade === 'S' && me.perf != null) add('pS' + id, Q.perfS, { p: me.perf }, 'epic', 0, 'Note S');
          else if (me.grade === 'D' && me.perf != null) add('pD' + id, Q.perfD, { p: me.perf }, 'bad', 0, 'Note D');
          const wt = x => ({ epic: 3, good: 2, bad: 2 })[x[3]] || 1;
          post.map((x, i) => [x, wt(x) - (x[6] ? 1.5 : 0) - i * 0.01]).sort((x, y) => y[1] - x[1]).slice(0, 4).forEach(([x]) => quip(...x));
        }
      }
    }
    // Rang : montée, descente, gros gain ou grosse perte de RR
    const rk = v.rank;
    if (rk && rk.tier_id != null) {
      if (lastTier !== null && rk.tier_id > lastTier) quip('rup' + rk.tier_id, Q.rankUp, { tier: rk.tier }, 'epic', 0, 'Rank up');
      else if (lastTier !== null && rk.tier_id < lastTier) quip('rdn' + rk.tier_id, Q.rankDown, { tier: rk.tier }, 'bad', 0, 'Rang');
      lastTier = rk.tier_id;
    }
    if (rk && rk.elo != null) {
      if (lastElo !== null && rk.elo !== lastElo && rk.last_change != null) {
        const lc = +rk.last_change;
        if (lc >= 25) quip('rr' + rk.elo, Q.rrUp, { rr: lc }, 'good', 0, 'RR');
        else if (lc <= -25) quip('rr' + rk.elo, Q.rrDown, { rr: lc }, 'bad', 0, 'RR');
      }
      lastElo = rk.elo;
    }
    // Tard dans la nuit, dans les menus (au plus une fois toutes les 2 heures)
    const hr = new Date().getHours();
    if (st === 'MENUS' && hr >= 2 && hr < 6) {
      const d = new Date();
      quip('late', Q.lateNight, { h: d.getHours() + ' h ' + String(d.getMinutes()).padStart(2, '0') }, '', 7200000, 'Il est tard');
    }
    // Fun fact de temps en temps dans les menus (toutes les 12 minutes, toutes pages confondues).
    // Le sujet est tiré sans remise : tous les sujets passent avant qu'un revienne.
    if (st === 'MENUS' && stats && stats.games && Date.now() - Math.max(lastQuipFact, factLast()) > 720000) {
      lastQuipFact = Date.now();
      try { localStorage.setItem('valo-fact-last', String(lastQuipFact)); } catch (e) {}
      const du = stats.duels || {}, sd = stats.sides || {}, pt = stats.party || {}, cbb = ((stats.combos || {}).best || [])[0];
      const topics = {};
      if (sd.pistol != null) topics.pistol = Q.fact[0];
      if (stats.kast != null) topics.kast = Q.fact[1];
      if (sd.atk != null && sd.def != null) topics.sides = Q.fact[2];
      if ((stats.spike || {}).plants) topics.plants = Q.fact[3];
      if (cbb) topics.combo = Q.fact[4];
      if (pt.solo && pt.group && pt.solo.games && pt.group.games) topics.party = Q.fact[5];
      if (du.multis) topics.multis = Q.fact[6];
      // Lore : deux sujets (général et Hush) pour peser autant que les stats.
      // Tes agents les plus joués (stats.mains) et ta meilleure map (stats.best_maps), et non plus la meilleure combo,
      // rejoignent le tirage général : chaque phrase ne revient qu’une fois par tour complet du lore.
      topics.lore = 'lore'; topics.lorehush = 'lorehush';
      const lorePerso = [];
      (stats.mains || []).forEach((m, i) => {
        if (m && LORE_AGENT[m.name]) lorePerso.push((i ? m.name + ', ton agent n° ' + (i + 1) : 'Ton main, ' + m.name) + ', s’appelle en vrai ' + LORE_AGENT[m.name] + '.');
      });
      const bestMap = (stats.best_maps || [])[0];
      if (bestMap && LORE_MAP[bestMap.name]) lorePerso.push('Ta meilleure map, ' + bestMap.name + ', se trouve à ' + LORE_MAP[bestMap.name][0] + ', sur la Terre ' + LORE_MAP[bestMap.name][1] + '.');
      const id = bagNext('fact', Object.keys(topics));
      let list = topics[id];
      if (list === 'lore') list = [bagNext('lore', LORE.concat(lorePerso))];
      if (list === 'lorehush') list = [bagNext('lorehush', LORE_HUSH)];
      quip('fact' + id + lastQuipFact, list, {
        pistol: sd.pistol, kast: stats.kast, atk: sd.atk, def: sd.def, plants: (stats.spike || {}).plants,
        combo: cbb ? cbb.agent + ' sur ' + cbb.map : '', cwr: cbb ? cbb.winrate : '',
        solo: (pt.solo || {}).winrate, group: (pt.group || {}).winrate, aces: (du.multis || {}).ACE || 0, clutches: du.clutches || 0 },
        '', 0, id.startsWith('lore') ? 'Lore' : 'Fun fact');
    }
  }
