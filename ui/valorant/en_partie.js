  // ── Écran en partie : s'ouvre tout seul pendant un match à manches (Échap pour basculer avec le dashboard) ──
  const igEl = $('valo-ingame');
  let igOpen = false, igHidden = false, igHist = null, igPrev = null;
  const igKeys = {};
  const igChanged = (k, val) => { const j = JSON.stringify(val); if (igKeys[k] === j) return false; igKeys[k] = j; return true; };
  const IG_TARGET = { competitive: 13, unrated: 13, premier: 13, newmap: 13, swiftplay: 5, spikerush: 4, onefa: 5, valaram: 5, '': 13 };
  const igTarget = L => { const q = String(L.queue_id || '').toLowerCase(); return q in IG_TARGET ? IG_TARGET[q] : null; };
  const igBy2 = L => ['competitive', 'premier'].includes(String(L.queue_id || '').toLowerCase());
  const igOk = L => L.state === 'INGAME' && L.score_ally != null && L.score_enemy != null && !!igTarget(L) && (L.players || []).some(p => p.team === 'enemy');
  const other = sd => sd === 'attack' ? 'defense' : sd === 'defense' ? 'attack' : '';
  const sideFr = sd => ({ attack: 'Attaque', defense: 'Défense' })[sd] || '';
  // Manche par manche : on note qui marque à chaque changement de score (depuis l'ouverture de la page)
  function igTrack(L) {
    const key = L.match_id || [L.map, (L.players || []).map(p => p.agent).join(',')].join('|');
    const a = +L.score_ally || 0, b = +L.score_enemy || 0;
    if (!igHist || igHist.key !== key) {
      let h = null; try { h = JSON.parse(localStorage.getItem('valo-ig') || 'null'); } catch (e) {}
      igHist = h && h.key === key ? h : { key, start: Date.now(), a0: a, b0: b, a, b, seq: [], half: null };
    }
    if (a < igHist.a || b < igHist.b) igHist = { key, start: igHist.start, a0: a, b0: b, a, b, seq: [], half: null };
    const da = a - igHist.a, db = b - igHist.b;
    if (da > 0 || db > 0) {
      for (let i = 0; i < da; i++) igHist.seq.push('V');
      for (let i = 0; i < db; i++) igHist.seq.push('D');
      igHist.a = a; igHist.b = b;
    }
    const half = igTarget(L) - 1;
    if (a + b === half && !igHist.half) igHist.half = a + '-' + b;
    // Fausse partie (Ctrl+Alt+G) : durée figée, celle du dernier match
    igHist.fixed = L.fake_game && L.duration_s != null ? +L.duration_s : null;
    try { localStorage.setItem('valo-ig', JSON.stringify(igHist)); } catch (e) {}
    return igHist;
  }
  // Chances de victoire : modèle « économie », réglé sur 185 matchs classés (3 900 manches).
  // Une manche dépend surtout de la précédente : pistol, manche bonus, 3e manche de la mi-temps, manche d'avant.
  // L'écart au score, le côté, la map et la prolongation n'aidaient pas à prévoir (testé sur des matchs mis de côté).
  const IG_W = { bias: -0.059, pistol: 0.111, bonusW: 1.331, bonusL: -1.316, r3WW: -0.147, r3LL: 0.725, prev: 0.333 };
  // i : manche (0 = première) ; prev : manche d'avant gagnée (true / false / null si inconnue) ;
  // f2 : début de la mi-temps en cours ('', 'V', 'VD'…), null si inconnu
  function igRoundP(i, half, prev, f2, W = IG_W) {
    const j = i < half ? i : i < 2 * half ? i - half : -1;
    let z = W.bias;
    if (j === 0) z += W.pistol;
    else if (j === 1) { if (prev === true) z += W.bonusW; else if (prev === false) z += W.bonusL; }
    else {
      if (j === 2 && f2 && f2.length >= 2) { if (f2[0] === 'V' && f2[1] === 'V') z += W.r3WW; else if (f2[0] === 'D' && f2[1] === 'D') z += W.r3LL; }
      if (prev != null) z += prev ? W.prev : -W.prev;
    }
    return 1 / (1 + Math.exp(-z));
  }
  // Réglage calculé sur ton historique par valorant_calibrate.py (valorant_model.json), sinon IG_W
  const igModel = v => { const M = v && v.model; return M && M.next && typeof M.next.bias === 'number' ? M : null; };
  // Côté à la manche i (0 = première) ; en prolongation : côté de départ à la 1re manche, puis alternance
  function igSideAt(start, i, half) {
    if (start !== 'attack' && start !== 'defense') return '';
    if (i < half) return start;
    if (i < 2 * half) return other(start);
    return (i - 2 * half) % 2 === 0 ? start : other(start);
  }
  // Manche en cours : joueurs en vie et spike lus à l'écran (valo_hud). Même calcul que live_features
  // dans valorant_calibrate.py. Renvoie null si le réglage ou la lecture manquent.
  function igLiveP(M, preP, alive, spike, side) {
    if (!M || !M.live || !Array.isArray(alive) || alive.length !== 2 || alive[0] == null || alive[1] == null || !side) return null;
    const a = +alive[0], b = +alive[1], atk = side === 'attack', planted = !!spike, W = M.live;
    if (a === 0 && !(planted && atk)) return 0;
    if (b === 0 && !(planted && !atk)) return 1;
    const q = Math.min(0.999, Math.max(0.001, preP));
    const z = W.bias + W.pre * Math.log(q / (1 - q)) + W.diff * (a - b) + W.ratio * Math.log((a + 0.5) / (b + 0.5))
      + (planted && atk ? W.plantUs : 0) + (planted && !atk ? W.plantThem : 0) + W.def * (side === 'defense' ? 1 : -1);
    return 1 / (1 + Math.exp(-z));
  }
  // Lecture d'écran utilisable : récente, en manche, et même score que le client Riot
  function igScreen(v, a, b) {
    const S = v && v.screen, H = S && S.hud;
    if (!S || !H || !S.active) return null;
    const fresh = S.fresh != null ? S.fresh : Date.now() / 1000 - (+S.updated || 0) < 4;
    if (!fresh || H.shop) return null;
    if (Array.isArray(H.score) && H.score[0] != null && H.score[1] != null && (+H.score[0] !== a || +H.score[1] !== b)) return null;
    if (H.timer == null && !H.spike) return null;
    return H;
  }
  // Début de mi-temps après la manche i (gagnée si w)
  function igNextF2(i, half, f2, w) {
    const h0 = i < half ? 0 : i < 2 * half ? half : -1, c = w ? 'V' : 'D';
    if (h0 < 0) return null;
    if (i === h0) return c;
    if (i === h0 + 1) return f2 ? f2 + c : null;
    return f2;
  }
  function igChanceFn(t, by2, W = IG_W) {
    const half = t - 1, memo = new Map();
    function f(x, y, prev, f2) {
      const i = x + y;
      if (x >= half && y >= half) {                       // prolongation
        if (!by2) { if (x !== y) return x > y ? 1 : 0; }
        else { if (x - y >= 2) return 1; if (y - x >= 2) return 0; }
        if (i >= 2 * half + 24) return 0.5;
      } else {
        if (x >= t) return 1;
        if (y >= t) return 0;
      }
      const k = x + ',' + y + ',' + prev + ',' + f2;
      if (!memo.has(k)) {
        const p = igRoundP(i, half, prev ?? null, f2 ?? null, W);
        memo.set(k, p * f(x + 1, y, true, igNextF2(i, half, f2, true)) + (1 - p) * f(x, y + 1, false, igNextF2(i, half, f2, false)));
      }
      return memo.get(k);
    }
    return f;
  }
  // Ce qu'on sait des manches déjà jouées (seulement celles vues depuis l'ouverture de la page, dans l'ordre)
  function igKnown(h, a, b, half) {
    const k0 = (h.a0 || 0) + (h.b0 || 0), seq = h.seq || [], i = a + b;
    const ok = k0 + seq.length === i;
    const res = r => ok && r >= k0 && r < i ? seq[r - k0] === 'V' : null;
    const prev = i > 0 ? res(i - 1) : null;
    const h0 = i < half ? 0 : i < 2 * half ? half : -1;
    let f2 = null;
    if (h0 >= 0) {
      f2 = '';
      for (let r = h0; r < Math.min(i, h0 + 2); r++) { const w = res(r); if (w == null) { f2 = null; break; } f2 += w ? 'V' : 'D'; }
    }
    return { i, prev, f2 };
  }
  function igLiveLabel(alive, spike, side) {
    const s = alive[0] + ' contre ' + alive[1];
    if (!spike) return s;
    return s + (side === 'attack' ? ', spike posée par vous' : ', spike posée par eux');
  }
  function igNextLabel(i, half, prev, f2) {
    const j = i < half ? i : i < 2 * half ? i - half : -1;
    if (j === 0) return 'Manche pistol';
    if (j === 1) return prev === true ? 'Manche bonus : vous avez gagné le pistol' : prev === false ? 'Ils ont gagné le pistol' : 'Après le pistol (résultat pas vu)';
    if (j === 2 && f2 === 'DD') return '3e manche après 2 perdues : vous pouvez acheter';
    if (j === 2 && f2 === 'VV') return '3e manche après 2 gagnées';
    if (prev === true) return 'Vous avez gagné la manche d’avant';
    if (prev === false) return 'Vous avez perdu la manche d’avant';
    return 'Manche d’avant pas vue (page ouverte en cours de match)';
  }
  function igFlow(h, a, b, half, by2) {
    const box = $('vi-flow'), NS = 'http://www.w3.org/2000/svg';
    const W = box.clientWidth, H = box.clientHeight;
    if (!W || !H) return;
    const s = (tag, attrs, text) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (text != null) e.textContent = text; return e; };
    const known = Array(h.a0 + h.b0).fill('?').concat(h.seq);
    const played = a + b, N = Math.max(2 * half, played + 1);
    const L = 34, R = 10, TP = 22, B = 24, cw = (W - L - R) / N, mid = TP + (H - TP - B) / 2, hh = (H - TP - B) / 2;
    const svg = s('svg', { viewBox: `0 0 ${W} ${H}`, 'aria-hidden': 'true' });
    svg.append(s('line', { class: 'zero', x1: L, x2: W - R, y1: mid, y2: mid }));
    svg.append(s('text', { x: 4, y: TP + 10 }, 'vous'), s('text', { x: 4, y: H - B - 2 }, 'eux'));
    const bw = Math.max(3, cw * 0.62);
    known.forEach((r, i) => {
      const x = L + i * cw + (cw - bw) / 2;
      const rect = r === 'V' ? s('rect', { class: 'rv', x, y: mid - hh * 0.62, width: bw, height: hh * 0.62 - 1 })
        : r === 'D' ? s('rect', { class: 'rd', x, y: mid + 1, width: bw, height: hh * 0.62 })
        : s('rect', { class: 'ru', x, y: mid - 5, width: bw, height: 10 });
      rect.style.setProperty('--i', i); svg.append(rect);
    });
    if (played < N) {
      const x = L + played * cw + (cw - bw) / 2;
      svg.append(s('rect', { class: 'cur', x, y: mid - hh * 0.62, width: bw, height: hh * 1.24 }));
    }
    // Écart au score (ligne dorée), à partir du moment où la page suit le match
    let d = h.a0 - h.b0; const pts = [[h.a0 + h.b0, d]];
    h.seq.forEach((r, i) => { d += r === 'V' ? 1 : -1; pts.push([h.a0 + h.b0 + i + 1, d]); });
    const mx = Math.max(4, ...pts.map(p => Math.abs(p[1])));
    const X = n => L + n * cw, Y = v => mid - v / mx * hh * 0.92;
    if (pts.length > 1) svg.append(s('path', { class: 'ln', pathLength: 1, d: pts.map((p, i) => (i ? 'L' : 'M') + X(p[0]).toFixed(1) + ',' + Y(p[1]).toFixed(1)).join(' ') }));
    const lp = pts[pts.length - 1]; svg.append(s('circle', { class: 'dot', cx: X(lp[0]), cy: Y(lp[1]), r: 5 }));
    // Mi-temps et prolongation
    const xh = L + half * cw;
    svg.append(s('line', { class: 'half', x1: xh, x2: xh, y1: TP - 6, y2: H - B + 4 }), s('text', { class: 'big', x: xh + 6, y: TP - 8 }, 'MI-TEMPS'));
    if (N > 2 * half) { const xo = L + 2 * half * cw; svg.append(s('line', { class: 'half', x1: xo, x2: xo, y1: TP - 6, y2: H - B + 4 }), s('text', { class: 'big', x: W - R, y: TP - 8, 'text-anchor': 'end' }, 'PROLONGATION')); }
    for (let n = 1; n <= N; n++) if (n === 1 || n % 3 === 0 || n === N) svg.append(s('text', { x: L + (n - 0.5) * cw, y: H - 6, 'text-anchor': 'middle' }, String(n)));
    box.replaceChildren(svg);
    txt('vi-flow-src', h.a0 + h.b0 ? 'suivi depuis la manche ' + (h.a0 + h.b0 + 1) + ' (page ouverte en cours de match)' : 'manche par manche · ligne dorée : écart au score');
  }
