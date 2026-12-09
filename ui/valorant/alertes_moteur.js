  // ── Alertes « commentaire » : petites cartes qui apparaissent et disparaissent seules (touche M pour couper) ──
  let quipsOn = true;
  try { quipsOn = localStorage.getItem('valo-quips') !== '0'; } catch (e) {}
  const alertsBox = $('valo-alerts');
  const quipQueue = [], quipSeen = {}, quipShown = {}, quipTypeLast = {};
  let quipLast = 0;
  let visibleClutch = null;
  const pick = a => a[Math.floor(Math.random() * a.length)];
  const fill = (t, vars) => t.replace(/\{(\w+)\}/g, (_, k) => vars && vars[k] != null ? vars[k] : '');
  const QUIP_LABELS = { good: ['Bien joué', 'Propre', 'Respect'], bad: ['Aïe', 'Ouch', 'Oups'], pc: ['Le PC'], epic: ['Énorme'], '': ['Commentaire'] };

  // ── Le moteur : quelle alerte montrer, et quand ──
  // QUOI : chaque alerte reçoit un score. Base selon le type (doré 90, bien ou aïe 60, PC 50, neutre 40,
  //   mineure -25, en direct +10), moins l'attente (1 point par seconde pour une alerte en direct,
  //   0,15 sinon), moins la lassitude (8 points par alerte du même type déjà montrée, 30 au plus).
  //   Quand une place se libère, la meilleure passe. Même type : 90 s d'écart au moins (sauf doré).
  // QUAND : pendant une manche, tant que tu es en vie et en pleine action, seules les alertes urgentes
  //   (clutch en cours) passent. Le reste attend un moment calme : phase d'achat (35 s après chaque
  //   changement de score), menu d'achat ouvert, mort (tu regardes un coéquipier), ou hors partie.
  //   3 alertes au plus par phase d'achat (sauf doré), 5 s d'écart quand plusieurs attendent, 7 s sinon.
  // PÉREMPTION : en direct, le délai donné ; à la sélection d'agent, jusqu'à la fin de la sélection ;
  //   en partie 90 s ; dans les menus 4 min. File de 8 au plus : la moins bonne laisse sa place.
  // PHRASES : tirées sans remise dans chaque liste, donc pas de répétition avant d'avoir tout vu.
  const QUIP_BASE = { epic: 90, good: 60, bad: 60, pc: 50, '': 40 };
  const QUIP_URGENT = new Set(['clutchNow']);
  function quipMode(L) {
    if (/skirmish|escarmouche/i.test([L.queue_id, L.mode, L.map].join(' '))) return 'duel';
    const mode = String(L.queue_id || L.mode || '').toLowerCase();
    return ['competitive', 'compétition', 'premier', 'unrated', 'non classé', 'swiftplay', 'spikerush', 'spike rush', 'onefa'].includes(mode) ? 'rounds' : 'other';
  }
  function quipContext() {
    const L = last?.live || {};
    return JSON.stringify([L.state, L.match_id || L.map, L.queue_id, L.score_ally, L.score_enemy]);
  }
  let quipNames = null;
  const quipBags = new Map(), quipPrevText = new Map();
  function quipText(list, type) {
    if (list.length === 1) return list[0];
    let bag = quipBags.get(type);
    if (!bag || !bag.length || bag.src !== list) {
      bag = list.slice().sort(() => Math.random() - 0.5); bag.src = list;
      if (bag[bag.length - 1] === quipPrevText.get(type)) bag.unshift(bag.pop());   // pas deux fois la même à la suite
      quipBags.set(type, bag);
    }
    const t = bag.pop(); quipPrevText.set(type, t); return t;
  }
  function quipScore(q, now) {
    const age = (now - q.born) / 1000;
    return q.base - age * (q.live ? 1 : 0.15) - Math.min(30, 8 * (quipShown[q.type] || 0));
  }
  // ttlMs : alerte liée à un moment précis (manche en cours), jetée si elle n'a pas été montrée à temps
  function quip(key, list, vars, kind, cooldownMs, label, minor, ttlMs, roundEvent) {
    if (!quipsOn || !list || !list.length) return;
    const now = Date.now();
    if (quipSeen[key] && now - quipSeen[key] < (cooldownMs || 600000)) return;
    kind = kind || '';
    if (!quipNames) quipNames = new Map(Object.entries(Q).map(([k, v]) => [v, k]));
    const type = quipNames.get(list) || String(key).replace(/[^a-z].*$/i, '') || 'autre';
    const st = ((last && last.live) || {}).state || '';
    const item = { key, type, kind, label: label || pick(QUIP_LABELS[kind] || QUIP_LABELS['']), born: now, live: !!ttlMs, cooldown: cooldownMs || 600000,
      urgent: QUIP_URGENT.has(type), ctx: quipContext(), roundEvent,
      exp: now + (ttlMs || (st === 'PREGAME' ? 120000 : st === 'INGAME' ? 90000 : 240000)),
      base: (QUIP_BASE[kind] ?? 40) - (minor ? 25 : 0) + (ttlMs ? 10 : 0) };
    if (quipQueue.length >= 8) {
      let low = 0;
      quipQueue.forEach((q, i) => { if (quipScore(q, now) < quipScore(quipQueue[low], now)) low = i; });
      if (quipScore(quipQueue[low], now) >= quipScore(item, now)) return;
      quipQueue.splice(low, 1);
    }
    quipSeen[key] = now;
    item.text = fill(quipText(list, type), vars);
    quipQueue.push(item);
  }
  // Phase de jeu, pour décider si c'est le moment de montrer une alerte
  let quipClock = { key: '', sum: -1, from: 0, shown: 0 };
  function quipPhase() {
    const L = (last && last.live) || {};
    if (L.state !== 'INGAME') return 'calm';
    const key = String(L.match_id || L.map || ''), sum = (+L.score_ally || 0) + (+L.score_enemy || 0);
    if (key !== quipClock.key || sum !== quipClock.sum) {
      const observed = key === quipClock.key && sum === quipClock.sum + 1;
      quipClock = { key, sum, from: observed ? Date.now() : 0, shown: 0 };
    }
    if (quipMode(L) === 'duel') return Date.now() - quipClock.from < 4500 ? 'buy' : 'busy';
    if (quipMode(L) !== 'rounds' || !igOk(L)) return 'busy';
    const S = last.screen, H = S && S.fresh && S.hud;
    if (H?.shop) return 'buy';
    if (H?.spectating === true) return 'calm';
    if (igScreen(last, L.score_ally, L.score_enemy)) return 'busy';
    return Date.now() - quipClock.from < 35000 ? 'buy' : 'busy';
  }
  function showQuip(q) {
    const life = q.type.startsWith('duel') ? 3000 : 6000 + Math.min(4000, q.text.length * 30);
    const a = el('div', 'va ' + q.kind); a.style.setProperty('--life', life + 'ms');
    a.append(el('small', '', q.label), el('p', '', q.text), el('i'));
    alertsBox.append(a);
    if (q.urgent) visibleClutch = { card: a, event: q.roundEvent };
    while (alertsBox.children.length > 2) alertsBox.firstChild.remove();
    window.dispatchEvent(new CustomEvent('boxscreen:quip', { detail: { kind: q.kind, type: q.type, label: q.label, life } }));
    // La même alerte, en grand sur l'écran du boîtier
    fetch('/api/valorant/alert', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: q.text, label: q.label, kind: q.kind, life_ms: life, round_event: q.roundEvent,
        key: String(q.key), cooldown_ms: q.cooldown }) }).catch(() => {});   // la clé : le boîtier ne montre qu'une fois un événement vu par plusieurs pages
    setTimeout(() => {
      if (visibleClutch?.card === a) visibleClutch = null;
      a.classList.add('out'); setTimeout(() => a.remove(), 500);
    }, life);
  }
  function quipNext(now) {
    const ctx = quipContext();
    for (let i = quipQueue.length - 1; i >= 0; i--) {
      const q = quipQueue[i];
      if (now > q.exp || q.ctx !== ctx || (q.urgent && !clutchCurrent(q.roundEvent))) quipQueue.splice(i, 1);
    }
    if (!quipQueue.length) return null;
    const phase = quipPhase(), since = now - quipLast;
    const urgent = quipQueue.filter(q => q.urgent);
    if (urgent.length && since >= 2000) return urgent.sort((x, y) => quipScore(y, now) - quipScore(x, now))[0];
    if (phase === 'busy' || since < (phase === 'buy' && quipQueue.length >= 2 ? 5000 : 7000)) return null;
    let best = null, bestS = -Infinity;
    for (const q of quipQueue) {
      if (last?.live?.state === 'INGAME' && quipMode(last.live) === 'duel' && !q.type.startsWith('duel')) continue;
      if (phase === 'buy' && quipClock.shown >= 3 && q.kind !== 'epic') continue;
      if (q.kind !== 'epic' && quipTypeLast[q.type] && now - quipTypeLast[q.type] < 90000) continue;
      const sc = quipScore(q, now);
      if (sc > bestS) { bestS = sc; best = q; }
    }
    return best;
  }
  setInterval(() => {
    quipPhase();                                          // l'horloge des phases tourne même sans alerte en attente
    if (visibleClutch && !clutchCurrent(visibleClutch.event)) {
      visibleClutch.card.remove();
      visibleClutch = null;
    }
    if (!quipQueue.length || !body.classList.contains('valo-show')) return;
    const now = Date.now(), q = quipNext(now);
    if (!q) return;
    quipQueue.splice(quipQueue.indexOf(q), 1);
    quipLast = now; quipTypeLast[q.type] = now; quipShown[q.type] = (quipShown[q.type] || 0) + 1;
    if (quipPhase() === 'buy') quipClock.shown++;
    showQuip(q);
  }, 500);
  window.addEventListener('keydown', e => {
    if (e.key.toLowerCase() !== 'm' || e.ctrlKey || e.altKey || e.metaKey || e.repeat) return;
    if (e.target.closest('input, select, textarea, [contenteditable]')) return;
    if (!body.classList.contains('valo-show')) return;
    e.preventDefault();
    quipsOn = !quipsOn; try { localStorage.setItem('valo-quips', quipsOn ? '1' : '0'); } catch (err) {}
    if (!quipsOn) { quipQueue.length = 0; visibleClutch = null; alertsBox.replaceChildren(); }
    toast(quipsOn ? 'Commentaires activés' : 'Commentaires coupés', quipsOn);
  });

