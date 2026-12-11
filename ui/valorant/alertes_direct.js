  // ── Alertes en direct, d'après la lecture de l'écran (valo_hud, /api/valorant/screen) ──
  // Une manche se suit lecture après lecture ; elle se conclut quand le score du client Riot change.
  // Une lecture de « joueurs en vie » ne compte que si la précédente disait la même chose (anti-erreur de lecture).
  const fmtCr = c => Number(c).toLocaleString('fr-FR');
  const newRound = (a, b) => ({ a, b, sampleAt: 0, prev: '', last: null, maxAdv: null, maxAt: null, minAdv: null, minAt: null,
    clutch: 0, deadAfterClutch: false, over: false, dead: false, deathAlive: null, hp: null, keptWeapon: false,
    spike: false, timer: null, ultFull: null });
  let sr = { key: '', a: 0, b: 0, r: null, fdStreak: 0, ultStreak: 0, eco: {}, threat: {}, kills: [], kfT: null };
  function clutchCurrent(event) {
    const L = last?.live, r = sr.r;
    return !!(event && r && !r.over && !r.dead && event.match === sr.key && event.round === r.a + r.b + 1
      && L?.state === 'INGAME' && (!L.match_id || L.match_id === event.match)
      && +L.score_ally === r.a && +L.score_enemy === r.b && Date.now() / 1000 - r.sampleAt < 4);
  }
  function screenRoundEnd(r, won, side) {
    kfRoundEnd(r.a + r.b + 1);                                // tes kills de la manche (kill feed)
    if (!r.last) return;                                      // manche pas vue à l'écran
    const id = sr.key + ':' + r.a + '-' + r.b, event = { match: sr.key, round: r.a + r.b + 1 };
    const endQuip = (key, list, vars, kind, cooldown, label, minor) =>
      quip(key, list, vars, kind, cooldown, label, minor, 20000, event);
    if (r.clutch) {
      if (won && !r.deadAfterClutch) endQuip('cw' + id, Q.clutchWon, { vs: r.clutch }, 'epic', 0, 'Clutch 1v' + r.clutch, false);
      else if (won && r.spike) endQuip('cs' + id, Q.spikeSaved, {}, 'good', 0, 'Clutch', false);
      else if (!won && r.clutch <= 2) endQuip('cl' + id, Q.clutchLost, { vs: r.clutch }, 'bad', 0, 'Clutch', true);
    } else if (!won && r.maxAdv >= 3) endQuip('thr' + id, Q.threw, { us: r.maxAt[0], them: r.maxAt[1] }, 'bad', 0, 'Avantage gâché', false);
    else if (won && r.minAdv <= -2 && r.minAt[0] >= 1 && r.minAt[0] <= 3) endQuip('rev' + id, Q.turnaround, { us: r.minAt[0], them: r.minAt[1] }, r.minAdv <= -3 ? 'epic' : 'good', 0, 'Retournement', false);
    else if (won && r.spike && side === 'defense') endQuip('rt' + id, Q.retake, {}, 'good', 0, 'Retake', false);
    else if (!won && r.spike && side === 'attack') endQuip('pl' + id, Q.plantLost, {}, 'bad', 0, 'Post-plant', true);
    else if (won && !r.spike && side === 'defense' && r.timer != null && r.timer <= 5 && r.last[1] > 0)
      endQuip('bz' + id, Q.buzzer, { t: Math.max(1, Math.round(r.timer)) }, 'good', 0, 'Dernière seconde', false);
    if (won && !r.dead && r.hp != null && r.hp > 0 && r.hp <= 20) endQuip('hp' + id, Q.lowHp, { hp: r.hp }, 'good', 0, 'Sur le fil', true);
    // Contre leur éco (vue dans Tab cette manche)
    const eco = sr.eco[r.a + r.b + 1];
    if (!won && eco != null) endQuip('ae' + id, Q.antiEcoLost, { c: fmtCr(eco) }, 'bad', 0, 'Anti-éco', false);
    // Rapidité : dernier chrono lu au-dessus de 70 s (sur 1:40), sans spike posée
    if (!r.spike && r.timer != null && r.timer >= 70 && r.timer <= 100 && r.last[won ? 1 : 0] === 0)
      endQuip('fast' + id, won ? Q.fastWin : Q.fastLoss, {}, won ? 'good' : 'bad', 0, 'Éclair', false);
    // Toi : arme sauvée, ou manche gagnée après ta mort
    if (!won && !r.dead && r.keptWeapon && r.last[0] >= 1 && r.last[1] >= 1) endQuip('sv' + id, Q.saved, {}, '', 300000, 'Save', true);
    if (won && r.dead && !r.clutch) endQuip('wwm' + sr.key, Q.wonWithoutMe, {}, '', 300000, 'Sans toi', true);
    // Premier mort de la manche (4 contre 5 au moment où tu tombes), plusieurs manches de suite
    if (r.deathAlive) sr.fdStreak = r.deathAlive[0] === 4 && r.deathAlive[1] === 5 ? sr.fdStreak + 1 : 0;
    else if (!r.dead) sr.fdStreak = 0;
    if (sr.fdStreak === 3 || sr.fdStreak === 5) endQuip('fd' + id, Q.firstDeath, { n: sr.fdStreak }, 'bad', 0, 'Premier mort', false);
    // Ultime plein au début de la manche, plusieurs manches de suite
    if (r.ultFull === true) sr.ultStreak++; else if (r.ultFull === false) sr.ultStreak = 0;
    if (sr.ultStreak === 3 || sr.ultStreak === 6) endQuip('uh' + id, Q.ultHoard, { n: sr.ultStreak }, '', 0, 'Ton ultime', false);
  }
  function screenRoundTick(r, H) {
    // Le score lu à l'écran a déjà changé : la manche est finie, l'écran de fin ne compte plus
    if (r.over || (Array.isArray(H.score) && H.score[0] != null && H.score[1] != null && +H.score[0] + +H.score[1] > r.a + r.b)) { r.over = true; return; }
    if (r.ultFull === null && H.spectating === false && Array.isArray(H.ult) && H.ult[1]) r.ultFull = H.ult[0] >= H.ult[1];
    if (H.spike) r.spike = true;
    if (H.timer != null && !H.spike) r.timer = +H.timer;
    const al = Array.isArray(H.alive) && H.alive[0] != null && H.alive[1] != null ? [+H.alive[0], +H.alive[1]] : null;
    const playerAlive = H.spectating === false && H.health > 0 && al?.[0] > 0;
    if (!al) { r.prev = ''; return; }
    if (H.spectating === true && al[0] > 0) {
      if (!r.dead) { r.dead = true; r.deathAlive = al; }
      if (r.clutch) r.deadAfterClutch = true;
    }
    const sig = al.join('v'), stable = sig === r.prev;
    r.prev = sig;
    if (!stable) return;
    r.last = al;
    const adv = al[0] - al[1];
    if (al[0] > 0 && al[1] > 0) {
      if (r.maxAdv === null || adv > r.maxAdv) { r.maxAdv = adv; r.maxAt = al; }
      if (r.minAdv === null || adv < r.minAdv) { r.minAdv = adv; r.minAt = al; }
    }
    if (playerAlive) {
      r.hp = +H.health;
      if (al[0] === 1 && al[1] >= 2 && !r.clutch) {
        r.clutch = al[1];
        const event = { match: sr.key, round: r.a + r.b + 1 };
        quip('cn' + sr.key + ':' + r.a + '-' + r.b, Q.clutchNow, { vs: al[1] }, 'epic', 0, 'Clutch en cours', false, 10000, event);
      }
    }
  }
  // Nom d'agent lisible à partir du slug lu dans Tab (« kay-o » → « KAY/O »), d'après les agents de la partie
  const slugAgent = n => String(n || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  function agentName(slug, L) {
    if (!slug) return '';
    const hit = (L.players || []).find(p => p.agent && slugAgent(p.agent) === slug);
    return hit ? hit.agent : slug.charAt(0).toUpperCase() + slug.slice(1);
  }
  // ── Kill feed (valo_killfeed.py) : les éliminations lues à l'écran (« kills » de /api/valorant/screen) ──
  // Chacune n'est lue qu'une fois. Pendant que tu es mort : vengé par un allié, bête noire (le même t'a tué
  // 3 ou 5 fois). À la fin de la manche : ton multi-kill (3K, 4K, ace), puis un seul autre moment, le plus
  // rare d'abord : couteau, à travers un mur, premier sang, trade, ton client (4 ou 6 fois le même), headshots de suite.
  const KF_KNIFE = /m[eê]l[eé]e|couteau|knife|melee/i;
  const kfAgent = (slug, L, fallback) => (slug ? agentName(slug, L) : '') || fallback;
  const kfSec = s => String(Math.round((+s || 0) * 10) / 10).replace('.', ',');
  function watchKills(S, L, key) {
    const K = Array.isArray(S.kills) ? S.kills : [];
    if (sr.kfT === null) { sr.kfT = K.length ? +K[K.length - 1].t : 0; return; }   // page ouverte en pleine partie : pas de rattrapage
    for (const k of K) {
      if (!(+k.t > sr.kfT)) continue;
      sr.kfT = +k.t;
      sr.kills.push(k);
      if (sr.kills.length > 200) sr.kills.shift();
      const ev = { match: key, round: k.manche }, id = key + ':' + k.t;
      if (k.me_venge) quip('kav' + id, Q.kfAvenged, { agent: kfAgent(k.me_venge.agent, L, 'coéquipier'), s: kfSec(k.me_venge.s) },
        'good', 0, 'Vengé', false, 20000, ev);
      if (k.moi === 'victime' && (k.fois === 3 || k.fois === 5))
        quip('kne' + id, Q.kfNemesis, { agent: kfAgent(k.agent_tueur, L, 'joueur'), n: k.fois }, 'bad', 0, 'Bête noire', false, 20000, ev);
    }
  }
  function kfRoundEnd(n) {
    const mine = sr.kills.filter(k => k.manche === n && k.moi === 'tueur');
    if (!mine.length) return;
    const L = (last && last.live) || {}, id = sr.key + ':' + n;
    const q = (key, list, vars, kind, label) => quip(key + id, list, vars, kind, 0, label, false, 20000, { match: sr.key, round: n });
    const serie = Math.max(...mine.map(k => +k.serie || 0));
    if (serie >= 5) q('kace', Q.kfAce, { r: n }, 'epic', 'ACE');
    else if (serie === 4) q('k4', Q.kf4k, { r: n }, 'epic', '4K');
    else if (serie === 3) q('k3', Q.kf3k, { r: n }, 'good', '3K');
    const knife = mine.find(k => KF_KNIFE.test(k.arme || '')), wall = mine.find(k => k.mur), fb = mine.find(k => k.premier);
    const trade = mine.find(k => k.venge), client = mine.find(k => k.fois === 4 || k.fois === 6);
    const hs = mine.find(k => k.hs_serie === 3 || k.hs_serie === 5);
    if (knife) q('kkn', Q.kfKnife, {}, 'epic', 'Couteau');
    else if (wall) q('kwb', Q.kfWallbang, {}, 'good', 'Wallbang');
    else if (fb) q('kfb', Q.kfFirstBlood, { r: n, hs: fb.headshot ? ' en headshot' : '' }, 'good', 'Premier sang');
    else if (trade) q('ktr', Q.kfTrade, { agent: kfAgent(trade.venge.agent, L, 'coéquipier'), s: kfSec(trade.venge.s) }, 'good', 'Trade');
    else if (client) q('kcl', Q.kfClient, { agent: kfAgent(client.agent_victime, L, 'joueur'), n: client.fois }, '', 'Ton client');
    else if (hs) q('khs', Q.kfHsStreak, { n: hs.hs_serie }, 'good', 'Headshots');
  }
  function watchScreen(v) {
    const L = v.live || {}, S = v.screen;
    if (quipMode(L) !== 'rounds' || !igOk(L)) { sr.key = ''; return; }
    const key = String(L.match_id || S?.match || '');
    if (!key) { sr.key = ''; return; }
    const a = +L.score_ally || 0, b = +L.score_enemy || 0, half = (igTarget(L) || 13) - 1, n = a + b + 1;
    if (sr.key !== key) sr = { key, a, b, r: newRound(a, b), fdStreak: 0, ultStreak: 0, eco: {}, threat: {}, kills: [], kfT: null };
    if (S && S.match === key) watchKills(S, L, key);
    if (a !== sr.a || b !== sr.b) {
      // Fin de manche : seulement si une seule manche s'est jouée depuis la dernière lecture
      if (a + b === sr.a + sr.b + 1 && a >= sr.a && b >= sr.b) screenRoundEnd(sr.r, a > sr.a, igSideAt(L.side, sr.a + sr.b, half));
      sr.a = a; sr.b = b; sr.r = newRound(a, b);
    }
    if (!S || !S.active || S.match !== key) return;
    // Fin de manche vue à l'écran (4 à 8 s avant le client Riot) : on arrête de suivre la manche
    const HS = S.hud && S.hud.score;
    const fresh = S.fresh ?? (Date.now() / 1000 - (+S.updated || 0) < 3);
    const finishedOnScreen = Array.isArray(HS) && HS[0] != null && HS[1] != null && +HS[0] + +HS[1] > a + b;
    if (fresh && S.updated >= sr.r.sampleAt && (finishedOnScreen || (S.post_round && S.round === n))) {
      if (!sr.r.over && finishedOnScreen && S.round === n && +HS[0] === a && +HS[1] === b + 1) {
        const H = S.hud;
        sr.r.keptWeapon = !H.shop && H.spectating === false && H.health > 0 && H.ammo != null;
      }
      sr.r.over = true;
    }
    if (S.fresh && S.hud) window.dispatchEvent(new CustomEvent('boxscreen:hud', { detail: S.hud }));
    const H = S.hud, pistol = n === 1 || n === half + 1, ot = n > 2 * half;
    // Menu d'achat : beaucoup d'argent, pense aux autres
    if (S.fresh && H && H.shop && H.credits != null && H.credits >= 8000 && !pistol)
      quip('rich' + key, Q.richDrop, { c: fmtCr(H.credits) }, '', 300000, 'Tes crédits', true, 15000);
    // Tableau Tab de cette manche : argent et ultimes des deux équipes, ta ligne
    const sb = S.scoreboard;
    if (sb && sb.round === n && sb.summary) {
      const E = sb.summary.enemies || {}, A = sb.summary.allies || {};
      if (!pistol && !ot && E.credits != null && E.credits < 7500) {
        sr.eco[n] = E.credits;
        quip('eeco' + key + n, Q.enemyEco, { c: fmtCr(E.credits) }, '', 0, 'Leur éco', false, 25000);
      }
      if (E.ults_ready >= 2) quip('eult' + key, Q.enemyUlts, { n: E.ults_ready }, 'bad', 240000, 'Leurs ultimes', false, 25000);
      if (A.ults_ready >= 3) quip('ault' + key, Q.allyUlts, { n: A.ults_ready }, 'good', 240000, 'Vos ultimes', false, 25000);
    }
    if (sb && Array.isArray(sb.allies)) {
      const me = sb.allies.find(p => p && p.me), r = sb.round || n;
      if (me && me.k != null && me.d != null) {
        if (me.k >= 30) quip('k30' + key, Q.bigKills, { k: me.k, r }, 'epic', 0, 'En feu');
        else if (me.k >= 20) quip('k20' + key, Q.bigKills, { k: me.k, r }, 'good', 0, 'En feu');
        if (me.d - me.k >= 8 && me.d >= 12) quip('dh' + key, Q.deathsHeavy, { k: me.k, d: me.d }, 'bad', 0, 'Le tableau');
        const all = [...sb.allies, ...(sb.enemies || [])];
        if (r >= 10 && me.k >= 10 && all.length === 10 && all.every(p => p && p.k != null) && all.every(p => p === me || p.k < me.k))
          quip('top' + key, Q.topFrag, { k: me.k, r }, 'good', 0, 'Top frag');
        // Le meilleur joueur du serveur, s'il n'est pas toi : menace en face, ou carry chez vous
        if (all.length === 10 && all.every(p => p && p.k != null)) {
          const topP = all.reduce((x, y) => (y.k > x.k ? y : x));
          const ally = sb.allies.includes(topP), name = agentName(topP.agent, L);
          if (topP !== me && name && topP.k >= 15 && topP.k >= me.k + 5 && all.every(p => p === topP || p.k < topP.k)) {
            const tk = (ally ? 'A' : 'E') + topP.agent;
            if (!sr.threat[tk]) {
              sr.threat[tk] = true;
              if (ally) quip('car' + key + tk, Q.allyCarry, { agent: name, k: topP.k }, '', 0, 'Ton équipe');
              else quip('thr' + key + tk, Q.enemyThreat, { agent: name, k: topP.k }, 'bad', 0, 'Menace', false, 60000);
            }
          }
        }
      }
    }
    // Manche en cours (même filtre que la chance « manche en cours » : lecture récente, hors achat, même score)
    if (S.round !== n || S.post_round || S.updated <= sr.r.sampleAt) return;
    const HR = igScreen(v, a, b);
    if (HR) {
      if (S.updated - sr.r.sampleAt > 4) sr.r.prev = '';
      sr.r.sampleAt = S.updated;
      screenRoundTick(sr.r, HR);
    } else sr.r.prev = '';
  }
  // Quand l'écran En partie n'est pas affiché, on lit quand même /api/valorant/screen pour les alertes
  setInterval(async () => {
    if (!quipsOn || !active || !last || !body.classList.contains('valo-show') || !igOk(last.live || {})) return;
    if (igOpen && !igEl.hidden) return;                       // l'écran En partie la lit déjà chaque seconde
    try {
      const r = await fetch('/api/valorant/screen', { cache: 'no-store' });
      if (!r.ok) return;
      last.screen = await r.json();
      watchScreen(last);
    } catch (e) {}
  }, 1000);
  window.valoWatchPc = function (d) {
    if (!d || !d.ok) return;
    const g = d.gpu, c = d.cpu || {}, r = d.ram || {};
    if (g && g.temp >= 83) quip('gpuhot', Q.gpuHot, { t: Math.round(g.temp) }, 'pc', 900000);
    const cpuSamples = d.hist?.cpu?.slice(-3) || [];
    // Le calcul du karaoké aligné (align_worker) tourne quand le PC est libre : s'il prend 10 % ou plus, c'est lui, pas d'alerte
    const ownCpu = (d.procs || []).filter(p => /align_worker/.test(p?.name || '')).reduce((sum, p) => sum + (+p.cpu || 0), 0);
    if (ownCpu < 10 && cpuSamples.length === 3 && cpuSamples.every(pct => Number.isFinite(pct) && pct >= 97))
      quip('cpumax', Q.cpuMax, { p: Math.round(c.pct) }, 'pc', 900000);
    if (r.pct >= 92) quip('ramfull', Q.ramFull, { p: Math.round(r.pct) }, 'pc', 1800000);
  };

  // Lancer une game sort de la chambre de Phospho : au lancement de Valorant, puis à chaque entrée en
  // sélection d'agent ou en partie. Seulement sur le changement d'état : rouvrir la chambre (R) en pleine partie reste possible.
  let chGameSt = null;
  function leaveChambreOnGame(running, v) {
    const s = (v.live || {}).state;
    const st = !running ? 'OFF' : (s === 'PREGAME' || s === 'INGAME' ? 'MATCH' : 'MENUS');
    const prev = chGameSt;
    chGameSt = st;
    if (prev === null || prev === st || st === 'OFF') return;
    if (st === 'MATCH' || prev === 'OFF') { try { if (window.chambre && window.chambre.open) window.chambre.hide(); } catch (e) {} try { if (window.labo && window.labo.open) window.labo.hide(); } catch (e) {} }
  }

  window.valoDashUpdate = function (v) {
    const wasSim = !!(last && last.live && (last.live.simulated || last.live.fake_game));
    last = v;
    const running = FORCE === 'demo' ? true : (FORCE === 'off' ? false : !!(v.live && v.live.running));
    leaveChambreOnGame(running, v);
    if (running) { offCount = 0; if (!active) enter(); }
    // Deux relevés d'affilée (~6 s) avant de revenir au vert, sauf fin de simulation (Ctrl+Alt+V ou G) : tout de suite
    else if (active && (wasSim || ++offCount >= 2)) leave();
    render(v);
    try { selUpdate(v); } catch (e) { console.error(e); }
    try { igUpdate(v); } catch (e) { console.error(e); }
    try { if (!vlEl.hidden) vlPlace(); } catch (e) {}
    try { watch(v); } catch (e) {}
  };

  // Horloge et musique (reprises du reste de la page)
  setInterval(() => {
    if (!body.classList.contains('valo-show')) return;
    txt('vd-clock', new Date().toLocaleTimeString('fr-FR'));
    const t = ($('trackname') || {}).textContent || '';
    const p = ($('play') || {}).textContent || '';
    txt('vd-music', t && !/En attente/i.test(t) ? '♪ ' + shortTrack(t) : '♪ ' + (p || '—'));
    $('vd-music').title = t;
  }, 1000);

