  // ── Lecture de l'écran (valo_hud) pour l'affichage ──
  // Règles (VALORANT_ECRAN_DESIGN.md) : lecture de plus de 3 s grisée, plus de 10 s cachée ;
  // valeur illisible = « – », jamais 0 ; crédits ennemis = ceux du début de la manche ; jamais de pseudo.
  const IG_SPIKE_S = 45;                                  // durée de la spike posée
  const IG_ECO = [7500, 19500];                           // repères de TEAM_ECO (valorant_source) : éco < 7 500 ≤ force < 19 500 ≤ achat complet
  const igMem = { key: null, spikeAt: {}, minNext: {}, lastP: null, lastPKey: '', lastPRound: null, delta: null, alive: null, chMax: {} };
  // Cases des sorts, de gauche à droite (noms de valo_hud) → touches de Hedi affichées dessous dans le jeu.
  // L'ordre des cases ne change pas. La 2e lettre ne sert que si la lecture des lettres (igLettres) n'a rien donné pour cet agent.
  const IG_KEYS = [['Q', 'C'], ['E', 'Q'], ['C', 'E'], ['X', 'X']];
  // Charges au plus de chaque sort, par agent, rangées par lettre : [C, Q, E] (l'ulti n'en a qu'une).
  // Une case à 2 charges est coupée en deux, à 3 en trois. Si le jeu en montre plus pendant le match, c'est lui qui a raison.
  // Source : bloxodes (wiki Valorant, 24 novembre 2026), touches vérifiées avec valorant-api. Astra (étoiles), Chamber (balles) : pas coupées.
  const IG_CHARGES = {
    phoenix: [1, 1, 2], jett: [2, 1, 1], reyna: [2, 1, 1], raze: [1, 2, 1], yoru: [1, 1, 2], neon: [1, 1, 1],
    iso: [1, 1, 1], waylay: [1, 1, 1], hush: [1, 1, 1],
    sova: [1, 2, 1], breach: [1, 2, 1], skye: [1, 1, 2], kayo: [1, 2, 1], fade: [2, 1, 1], gekko: [1, 1, 1], tejo: [1, 1, 2],
    brimstone: [1, 1, 3], viper: [1, 1, 1], omen: [2, 1, 2], astra: [1, 1, 1], harbor: [1, 1, 1], clove: [1, 1, 2], miks: [2, 1, 2],
    killjoy: [2, 1, 1], cypher: [2, 2, 1], sage: [1, 2, 1], chamber: [1, 1, 1], deadlock: [1, 2, 1], vyse: [2, 1, 1], veto: [2, 1, 1]
  };
  const igSlugAg = agent => String(agent || '').toLowerCase().normalize('NFD').replace(/[^a-z]/g, '');
  const igKit = agent => IG_CHARGES[igSlugAg(agent)] || null;
  // Lettres sous les cases : l'ordre de C, Q, E change selon l'agent. valo_hud les lit à l'écran (`keys`) ;
  // une lecture sûre est gardée par agent (localStorage « valo-touches »), pour les moments où elle rate.
  let igTouches = null;
  function igLettres(agent, keys, spec) {
    const ok = keys && ['Q', 'E', 'C'].every(c => /^[CQE]$/.test(keys[c])) && new Set([keys.Q, keys.E, keys.C]).size === 3;
    if (spec) return ok ? keys : null;                    // un coéquipier : seulement ce qu'on lit maintenant
    const slug = igSlugAg(agent);
    if (igTouches == null) { try { igTouches = JSON.parse(localStorage.getItem('valo-touches') || '{}') || {}; } catch (e) { igTouches = {}; } }
    const k = ok ? { Q: keys.Q, E: keys.E, C: keys.C } : null, txt = k ? slug + JSON.stringify(k) : '';
    // Gardée seulement si deux lectures de suite disent la même chose (une lecture ratée ne remplace rien)
    if (k && slug && txt === igMem.touches && JSON.stringify(igTouches[slug]) !== JSON.stringify(k)) {
      igTouches[slug] = k;
      try { localStorage.setItem('valo-touches', JSON.stringify(igTouches)); } catch (e) {}
    }
    if (k) igMem.touches = txt;
    return slug && igTouches[slug] || k;
  }
  let igView = null;                                      // dernière vue calculée (pour le chrono)
  let igNames = {};                                       // slug → nom d'agent (client Riot), pour les lignes du tableau Tab
  const igAg = p => p && p.agent ? igNames[p.agent] || p.agent : '';
  const igDash = x => x == null || x === '' || (typeof x === 'number' && !isFinite(x)) ? '–' : String(x);
  const credFr = x => x == null || !isFinite(x) ? '–' : Math.round(x).toLocaleString('fr-FR').replace(/[  ]/g, ' ');
  const mmss = t => { t = Math.max(0, Math.floor(t)); return Math.floor(t / 60) + ':' + String(t % 60).padStart(2, '0'); };
  const igBuy = c => c == null ? null : c < IG_ECO[0] ? 'Éco' : c < IG_ECO[1] ? 'Force' : 'Achat complet';
  const igUlt = u => u === 'ready' ? { rd: true, f: 100, t: 'PRÊT', short: 'PRÊT' }
    : Array.isArray(u) && u.length === 2 && u[0] != null && u[1] ? { rd: false, f: Math.round(100 * u[0] / u[1]), t: u[0] + ' / ' + u[1], short: u[0] + '/' + u[1] }
    : { rd: false, f: 0, t: '–', short: '–', na: true };
  function igDia(u, cls) { const d = el('i', 'vi-dia' + (cls ? ' ' + cls : '') + (u.rd ? ' rd' : u.na ? ' na' : '')); d.style.setProperty('--f', u.f + '%'); return d; }
  // Résumé d'une équipe : argent total (null s'il manque un chiffre, mais on garde la somme des chiffres lus)
  function igSum(team) {
    const cr = team.map(p => p && p.credits), known = cr.filter(x => x != null);
    return { credits: known.length === cr.length ? known.reduce((x, y) => x + y, 0) : null,
      known: known.reduce((x, y) => x + y, 0), missing: cr.length - known.length, ults_ready: team.filter(p => p && p.ult === 'ready').length };
  }
  // Argent d'une équipe à afficher : « ≥ » quand un chiffre du tableau est illisible
  const igMoney = m => !m ? '–' : m.credits != null ? credFr(m.credits) : m.missing < 5 ? '≥ ' + credFr(m.known) : '–';
  // Ce que la lecture d'écran permet d'afficher maintenant : mode du bandeau, fraîcheur, tableau Tab
  function igRead(v, a, b) {
    const S = v && v.screen, n = a + b + 1;
    const V = { S, H: null, age: Infinity, mode: 'off', stale: false, why: '', board: null, old: false, n };
    if (!S) { V.why = 'Redémarre le programme pour lire l’écran'; return V; }
    const B = S.scoreboard;
    if (B && Array.isArray(B.allies) && Array.isArray(B.enemies) && B.allies.length === 5 && B.enemies.length === 5) {
      V.board = B; V.old = B.round != null && B.round !== n;
      B.summary = { allies: igSum(B.allies), enemies: igSum(B.enemies) };
    }
    V.age = S.updated ? Math.max(0, Date.now() / 1000 - S.updated) : Infinity;
    if (!S.active || !S.hud || V.age > 10) {
      V.why = S.error ? 'Lecture coupée : ' + S.error : 'Écran pas lu : Valorant pas au premier plan';
      return V;
    }
    const H = S.hud; V.H = H; V.stale = V.age > 3;
    if (Array.isArray(H.score) && H.score[0] != null && H.score[1] != null && (+H.score[0] !== a || +H.score[1] !== b)) { V.H = null; V.why = 'Fin de manche'; return V; }
    if (H.shop) V.mode = 'shop';
    else if (H.spike) V.mode = 'spike';
    else if (H.timer != null || Array.isArray(H.alive)) V.mode = 'round';
    else V.why = 'Lecture en cours';
    return V;
  }
  // Ce que la page retient pendant le match : moment de la pose de spike, minimum à la manche suivante
  function igRemember(V, key) {
    if (igMem.key !== key) Object.assign(igMem, { key, spikeAt: {}, minNext: {}, lastP: null, lastPKey: '', lastPRound: null, delta: null, alive: null, chMax: {} });
    const H = V.H, n = V.n;
    if (!H || V.stale) return;
    if (V.mode === 'spike' && !igMem.spikeAt[n]) igMem.spikeAt[n] = Date.now() - V.age * 1000;
    if (H.shop && H.min_next != null) igMem.minNext[n] = H.min_next;
  }
  // Chrono : celui du HUD pendant la manche, sinon la durée du match
  function igClock() {
    if (!igHist) return;
    const dur = mmss(igHist.fixed != null ? igHist.fixed : (Date.now() - igHist.start) / 1000), V = igView, H = V && V.H && !V.stale ? V.H : null;
    let k = 'Durée', val = dur, sub = '', spk = false;
    if (H && V.mode === 'spike') { k = 'Chrono'; val = '–'; sub = 'spike posée'; spk = true; }
    else if (H && H.timer != null) { k = V.mode === 'shop' ? 'Achat' : 'Chrono'; val = mmss(H.timer); sub = 'match ' + dur; }
    txt('vi-clock-k', k); txt('vi-clock', val); txt('vi-clock-sub', sub);
    $('vi-clock-box').classList.toggle('spk', spk);
  }
  // Bandeau : joueurs en vie (manche), spike posée (rouge), argent des deux équipes (phase d'achat)
  function igBand(V, c) {
    const box = $('vi-alive'), H = V.H, mode = V.mode, B = V.board && !V.old ? V.board : null;
    const alive = H && Array.isArray(H.alive) ? H.alive : [null, null];
    const al = alive[0], en = alive[1];
    const spikeLeft = mode === 'spike' && igMem.spikeAt[V.n] ? Math.max(0, IG_SPIKE_S - (Date.now() - igMem.spikeAt[V.n]) / 1000) : null;
    const key = [mode, V.stale, al, en, c.pct, c.title, c.why, c.delta, spikeLeft == null ? null : Math.ceil(spikeLeft),
      B && B.summary, mode === 'shop' ? c.preWhy : '', V.why];
    if (!igChanged('band', key)) return;
    box.dataset.mode = mode; box.classList.toggle('stale', !!V.stale);
    box.replaceChildren();
    const chance = () => {
      const d = el('div', 'vi-al-ch');
      d.append(T('span', '', c.title), el('b', c.pct != null && c.pct < 50 ? 'lo' : '', c.pct == null ? '–' : c.pct + ' %'));
      if (c.delta) d.append(T('em', c.delta.v > 0 ? 'up' : c.delta.v < 0 ? 'down' : '', (c.delta.v > 0 ? '+' : '') + c.delta.v + ' ' + c.delta.why));
      d.append(T('em', '', c.why));
      return d;
    };
    const bar = pct => { const b2 = el('div', 'vi-al-bar'); const i = el('i'); i.style.width = (pct == null ? 50 : pct) + '%'; b2.append(i); b2.setAttribute('aria-hidden', 'true'); return b2; };
    if (mode === 'shop') {
      const ma = B ? B.summary.allies : null, me2 = B ? B.summary.enemies : null;
      const sa = ma ? ma.credits : null, se = me2 ? me2.credits : null;
      const side = (cls, lbl, m) => {
        const d = el('div', 'side ' + cls); d.append(T('span', '', lbl), el('b', 'vi-al-money ' + cls, igMoney(m)));
        const buy = igBuy(m ? (m.credits != null ? m.credits : m.missing < 5 ? m.known : null) : null); if (buy) d.append(T('span', 'vi-chip ' + cls, buy));
        return d;
      };
      const mid = el('div', 'vi-al-mid');
      mid.append(T('span', '', 'contre'));
      if (B && sa != null && se != null) mid.append(T('em', '', 'écart ' + (sa - se >= 0 ? '+' : '') + credFr(sa - se)), T('em', '', 'achat probable : estimation'));
      else if (B) mid.append(T('em', '', 'un chiffre illisible dans Tab'), T('em', '', 'achat probable : estimation'));
      else mid.append(T('em', 'hint', 'Tiens Tab pour voir l’économie'));
      box.append(side('us', 'Ton équipe · en direct', ma), mid, side('them', 'En face · début de manche', me2), chance());
      const eco = el('div', 'vi-al-eco'); eco.setAttribute('aria-hidden', 'true');
      [ma, me2].forEach(m => { const x = m ? m.known : null, d = el('div'), i = el('i'); i.style.width = (x == null ? 0 : Math.min(100, 100 * x / 45000)) + '%'; d.append(i); eco.append(d); });
      box.append(eco);
      return;
    }
    if (mode === 'spike') {
      const sp = el('div', 'vi-al-spk');
      sp.append(T('span', '', 'Spike posée'), el('b', '', spikeLeft == null ? '–' : mmss(spikeLeft)), T('em', '', 'compté depuis la pose vue à l’écran'));
      box.append(sp);
    }
    const pips = (cls, n, fromEnd) => { const p = el('div', 'vi-pips'); for (let i = 0; i < 5; i++) { const on = n != null && (fromEnd ? i >= 5 - n : i < n); p.append(el('i', on ? 'lit' : '')); } return p; };
    const us = el('div', 'side us'); us.append(T('span', '', 'Ton équipe · en vie'), pips('us', al, true));
    const them = el('div', 'side them'); them.append(T('span', '', 'En face · en vie'), pips('them', en, false));
    const vs = el('div', 'vi-vs'); vs.setAttribute('role', 'img');
    vs.setAttribute('aria-label', al == null || en == null ? 'Joueurs en vie inconnus' : al + ' en vie chez vous contre ' + en);
    const bu = el('b', 'us', igDash(al)), bt = el('b', 'them', igDash(en));
    if (igMem.alive && mode !== 'off') { if (igMem.alive[0] !== al) bu.classList.add('bump'); if (igMem.alive[1] !== en) bt.classList.add('bump'); }
    if (mode !== 'off') igMem.alive = [al, en];
    vs.append(bu, el('i', '', 'v'), bt);
    box.append(us, vs, them, chance(), bar(c.pct));
  }
  // Économie : total des deux équipes (manche) ou crédits joueur par joueur (phase d'achat)
  function igEco(V) {
    const box = $('vi-eco'), B = V.board && !V.old ? V.board : null, H = V.H && !V.stale ? V.H : null;
    const myCr = H && !H.spectating ? H.credits : null, minNext = igMem.minNext[V.n];
    const key = [V.mode, B && B.at, myCr, minNext, V.old, V.board && V.board.round, V.why, igNames];
    if (!igChanged('eco', key)) return;
    box.replaceChildren();
    const meLine = () => {
      if (myCr == null && minNext == null) return null;
      const p = T('p', 'vi-eco-me', 'Toi : ');
      p.append(el('b', '', credFr(myCr)), document.createTextNode(V.mode === 'shop' ? ' à dépenser' : ' maintenant'));
      if (minNext != null) { p.append(document.createTextNode(' · sûr d’avoir '), el('b', '', credFr(minNext)), document.createTextNode(' à la manche suivante')); }
      return p;
    };
    if (!B) {
      const e = el('div', 'vi-empty');
      if (V.mode === 'off' && !V.board) { e.append(el('b', '', 'Lecture de l’écran en pause'), T('span', '', V.why)); box.append(e); return; }
      e.append(el('b', '', V.mode === 'shop' ? 'Tiens Tab pour voir l’économie' : 'Pas encore de tableau Tab cette manche'),
        T('span', '', V.board ? 'Dernier tableau lu : manche ' + V.board.round + '. Une lecture suffit pour toute la manche.' : 'Une lecture suffit pour toute la manche : les crédits ennemis ne bougent pas.'));
      box.append(e); const m = meLine(); if (m) box.append(m);
      return;
    }
    if (V.mode === 'shop') {
      // Joueur par joueur, dans l'ordre du tableau ; trait : 3 900 = fusil + gros bouclier
      const cols = el('div', 'vi-eco-cols');
      const col = (p, cls) => {
        const d = el('div', cls + (p.me ? ' me' : '')), tr = el('div', 'tr'), i = el('i'), s2 = el('s');
        i.style.height = (p.credits == null ? 0 : Math.min(100, 100 * p.credits / 9000)) + '%';
        s2.style.bottom = (100 * 3900 / 9000) + '%';
        tr.append(i, s2); d.append(el('b', '', credFr(p.credits)), tr, T('span', 'vi-lbl', p.me ? 'Toi' : igAg(p).slice(0, 6))); return d;
      };
      B.allies.forEach(p => cols.append(col(p, 'us'))); cols.append(el('span'));
      B.enemies.forEach(p => cols.append(col(p, 'them')));
      cols.setAttribute('role', 'img'); cols.setAttribute('aria-label', 'Crédits de chaque joueur, alliés puis ennemis');
      box.append(cols);
      const m = meLine(); if (m) box.append(m);
      return;
    }
    const ma = B.summary.allies, me2 = B.summary.enemies, sa = ma.credits, se = me2.credits;
    const tot = el('div', 'vi-eco-tot');
    const cell = (cls, lbl, m) => { const d = el('div', cls); d.append(T('span', 'vi-lbl', lbl), el('b', '', igMoney(m))); return d; };
    const gap = el('div'); gap.append(T('span', 'vi-lbl', 'Écart'));
    gap.append(el('b', sa != null && se != null ? (sa >= se ? 'up' : 'down') : '', sa != null && se != null ? (sa - se >= 0 ? '+' : '') + credFr(sa - se) : '–'));
    tot.append(cell('us', 'Ton équipe', ma), gap, cell('them', 'En face', me2));
    const bar = el('div', 'vi-eco-bar'); bar.setAttribute('aria-hidden', 'true');
    [ma, me2].forEach(m => { const x = m.known, d = el('div'), i = el('i'); i.style.width = Math.min(100, 100 * x / 45000) + '%'; d.append(i); bar.append(d); });
    const est = m => m.credits != null ? m.credits : m.missing < 5 ? m.known : null;
    const buy = el('div', 'vi-eco-buy'); const ba = igBuy(est(ma)), be = igBuy(est(me2));
    buy.append(ba ? T('span', 'vi-chip us', ba) : el('span'), T('em', '', 'achat probable : estimation'), be ? T('span', 'vi-chip them', be) : el('span'));
    box.append(tot, bar, buy); const m = meLine(); if (m) box.append(m);
  }
  // Ultimes : prêts de chaque côté et remplissage joueur par joueur (dernier tableau Tab)
  function igUlts(V) {
    const box = $('vi-ult'), B = V.board, H = V.H && !V.stale && !V.H.shop && !V.H.spectating ? V.H : null;
    const myUlt = H && Array.isArray(H.ult) ? H.ult : null;
    if (!igChanged('ult', [B && B.at, V.old, myUlt, V.mode === 'off', V.why, igNames])) return;
    box.replaceChildren();
    if (!B) {
      const e = el('div', 'vi-empty');
      if (V.mode === 'off') e.append(el('b', '', 'Lecture de l’écran en pause'), T('span', '', V.why));
      else e.append(el('b', '', 'Tiens Tab pour voir les ultimes'), T('span', '', 'Le tableau donne les points d’ultime des 10 joueurs.'));
      box.append(e);
      if (myUlt) { const u = igUlt(myUlt); box.append(T('p', 'vi-eco-me', 'Ton ultime : ' + u.t + (u.rd ? '' : ' (HUD)'))); }
      return;
    }
    const rows = [B.allies.map(p => p.me && myUlt ? { ...p, ult: myUlt[0] >= myUlt[1] ? 'ready' : myUlt } : p), B.enemies];
    const ready = rows.map(r => r.filter(p => p.ult === 'ready').length);
    const head = el('div', 'vi-ult-head');
    head.append(el('b', 'us', String(ready[0])), el('i', '', 'v'), el('b', 'them', String(ready[1])), T('span', 'vi-lbl', 'prêts'));
    const wrap = el('div', 'vi-ult-rows');
    rows.forEach((r, ri) => {
      const row = el('div', 'vi-ult-row ' + (ri ? 'them' : 'us'));
      r.forEach(p => { const u = igUlt(p.ult), d = el('div', (u.rd ? 'rd' : '') + (p.me ? ' me' : '')); d.append(T('span', 'ag', p.me ? 'Toi' : igAg(p).slice(0, 6) || '\u00a0'), igDia(u), T('span', '', u.short)); if (igAg(p)) d.title = igAg(p) + ' : ' + u.t; row.append(d); });
      wrap.append(row);
    });
    box.append(head, wrap);
  }
  // Tableau Tab d'une équipe, dans l'ordre affiché par le jeu (il ne dit pas quel agent est sur quelle ligne)
  function igTab(id, team, mine, V, meAgent) {
    // Jamais en transparence : un tableau d'une manche précédente le dit dans l'en-tête
    const box = $(id); box.replaceChildren();
    if (!team) {
      const e = el('div', 'vi-empty'); e.append(T('span', '', V.mode === 'off' ? V.why : mine ? 'Tiens Tab : K/D/A, ultimes et crédits de chaque joueur.' : 'Tiens Tab : K/D/A, ultimes et crédits (début de manche).'));
      box.append(e); return;
    }
    const hd = el('div', 'vi-tr hd'); [V.old && V.board ? 'Tab manche ' + V.board.round : 'Agent', 'K / D / A', 'Ultime', 'Crédits'].forEach((k, i) => { const s2 = T('span', i === 0 && V.old ? 'old' : '', k); if (i === 3) s2.style.textAlign = 'right'; hd.append(s2); });
    box.append(hd);
    team.forEach((p, i) => {
      const r = el('div', 'vi-tr' + (p.me ? ' me' : '')), u = igUlt(p.ult);
      const kda = el('span', 'kda'); kda.append(document.createTextNode(igDash(p.k) + ' '), el('i', '', '/'), document.createTextNode(' ' + igDash(p.d) + ' '), el('i', '', '/'), document.createTextNode(' ' + igDash(p.a)));
      const ul = el('span', 'ul' + (u.rd ? ' rd' : '')); ul.append(igDia(u, 'sm'), document.createTextNode(u.t));
      // Agent de la ligne : reconnu par valo_hud d'après l'icône (sinon, numéro de ligne)
      const name = igAg(p), ag = el('span', 'ag');
      if (name) { const ic = el('span', 'ic'), ico = agentIcon(name); if (ico) ic.append(ico); ag.append(ic, el('b', '', name)); }
      else ag.append(T('em', '', p.me ? 'TOI' : String(i + 1)));
      if (name && p.me) ag.append(T('span', 'tag', 'toi'));
      r.append(ag, kda, ul, el('span', 'cr', credFr(p.credits)));
      if (p.me && meAgent) r.title = 'Ta ligne (' + meAgent + ')';
      box.append(r);
    });
  }
  function igChips(id, list, roleOf, mine) {
    const ol = $(id); ol.replaceChildren();
    list.forEach(t => {
      const li = el('li', t.self ? 'me' : '');
      const ic = el('span', 'ic'); const ico = t.agent ? agentIcon(t.agent) : null; if (ico) ic.append(ico);
      const d = el('div'); d.append(el('b', '', t.agent || '?'), T('span', '', roleOf[t.agent] || (t.level ? 'niv. ' + t.level : '')));
      li.title = [t.agent, roleOf[t.agent], t.level ? 'niveau ' + t.level : '', t.self ? 'toi' : t.party && mine ? 'ton groupe' : ''].filter(Boolean).join(' · ');
      if (t.party && mine && !t.self) li.classList.add('pa');
      li.append(ic, d); ol.append(li);
    });
  }
  // Ton HUD sous ton agent ; quand tu regardes un coéquipier, ce sont SES chiffres
  function igHudBox(V, agent) {
    const box = $('vi-hud'), H = V.H, kit = H && !H.spectating ? igKit(agent) : null;
    const lettres = H ? igLettres(agent, H.keys, !!H.spectating) : null;
    const show = !!H && (V.mode !== 'off');
    const ab = H && H.abilities || null, ch = H && H.charges || null;
    const key = show ? [V.mode, V.stale, H.spectating, H.health, H.shield, H.ammo, H.reserve, H.credits, H.ult, ab, ch, kit, lettres, igMem.minNext[V.n], Math.round(V.age)] : null;
    if (!igChanged('hud', key)) return;
    const wasHidden = box.hidden;
    box.hidden = !show;
    if (!show) { if (!wasHidden) requestAnimationFrame(() => heroFit('vi')); return; }
    box.replaceChildren(); box.classList.toggle('spec', !!H.spectating); box.classList.toggle('stale', !!V.stale);
    const hh = el('div', 'vi-hud-h'), age = V.age < 1 ? 'à l’instant' : 'il y a ' + fmt(V.age, 0) + ' s';
    if (V.mode === 'shop') {
      hh.append(el('b', '', 'Ta ligne'), T('span', '', 'menu d’achat'), T('em', '', age));
      const big = el('div', 'vi-hud-big');
      const c1 = el('div'); c1.append(T('span', 'vi-lbl', 'Tes crédits'), el('b', '', credFr(H.credits)));
      const c2 = el('div'); c2.append(T('span', 'vi-lbl', 'Sûr d’avoir à la suivante'), el('b', '', credFr(H.min_next)));
      big.append(c1, c2); box.append(hh, big);
    } else {
      hh.append(el('b', '', H.spectating ? 'Spectateur' : 'Ton HUD'), T('span', '', H.spectating ? 'ses chiffres, pas les tiens' : 'lu à l’écran'), T('em', '', age));
      const g = el('div', 'vi-hud-g');
      const cell = (k, val, pct, cls) => {
        const d = el('div', cls || ''); d.append(T('span', 'vi-lbl', k));
        if (Array.isArray(val)) { const b2 = el('b', '', val[0]); b2.append(el('small', '', ' / ' + val[1])); d.append(b2); } else d.append(el('b', '', val));
        if (pct !== undefined) { const bar = el('div', 'bar'), i = el('i'); i.style.width = (pct == null ? 0 : Math.max(0, Math.min(100, pct))) + '%'; bar.append(i); d.append(bar); }
        g.append(d);
      };
      cell('Vie', igDash(H.health), H.health);
      cell('Bouclier', igDash(H.shield), H.shield == null ? null : H.shield * 2, 'sh');
      cell('Munitions', H.ammo == null && H.reserve == null ? '–' : [igDash(H.ammo), igDash(H.reserve)]);
      if (!H.spectating) cell('Crédits', credFr(H.credits));
      box.append(hh, g);
      const r = el('div', 'vi-hud-r'), u = el('div'), ult = Array.isArray(H.ult) ? H.ult : null;
      u.append(T('span', 'vi-lbl', (H.spectating ? 'Son ultime ' : 'Ultime ') + (ult ? ult[0] + ' / ' + ult[1] : '–')));
      const dias = el('div', 'vi-hud-ult');
      if (ult && ult[1] > 0 && ult[1] <= 12) for (let i = 0; i < ult[1]; i++) dias.append(igDia({ rd: i < ult[0], f: 0, na: false }));
      u.append(dias); r.append(u);
      const k = el('div'); k.append(T('span', 'vi-lbl', 'Compétences prêtes'));
      const keys = el('div', 'vi-keys');
      IG_KEYS.forEach(([x, defaut]) => {
        const label = x === 'X' ? 'X' : lettres ? lettres[x] : defaut, i = 'CQE'.indexOf(label);
        const lit = ab && ab[x], seen = ch && Number.isFinite(ch[x]) ? ch[x] : null;
        // Nombre de charges du sort : celui de l'agent (IG_CHARGES), ou le plus haut vu pendant ce match s'il est plus grand
        if (!H.spectating && seen != null) igMem.chMax[x] = Math.max(igMem.chMax[x] || 1, seen);
        const total = H.spectating || x === 'X' ? 1 : Math.min(Math.max(kit && lettres && i >= 0 ? kit[i] : 1, ch ? igMem.chMax[x] || 1 : 1), 4);
        // Charges prêtes : lues si le jeu les donne, sinon toute la case allumée ou éteinte
        const n = seen != null ? Math.min(seen, total) : lit ? total : 0;
        const sq = el('i', (ab == null || ab[x] == null ? 'na' : lit ? 'lit' : '') + (total > 1 ? ' split' : ''));
        if (total > 1) {
          const parts = el('span', 'ch');
          for (let i = 0; i < total; i++) parts.append(el('b', i < n ? 'on' : ''));
          sq.append(parts);
          sq.title = n + ' charge' + (n > 1 ? 's' : '') + ' sur ' + total;
        }
        sq.append(el('span', 'k', label));
        keys.append(sq);
      });
      k.append(keys); r.append(k); box.append(r);
    }
    if (wasHidden) requestAnimationFrame(() => heroFit('vi'));
  }
  function fillIngame(v) {
    const L = v.live || {}, s = v.select || { map: L.map || '', agents: [], agents_all: [], role_of: {}, games: 0, overall: {}, sides: {}, form: {} };
    const t = igTarget(L) || 13, half = t - 1, by2 = igBy2(L), a = +L.score_ally || 0, b = +L.score_enemy || 0, n = a + b + 1;
    const h = igTrack(L), roleOf = s.role_of || {}, start = L.side;
    const sideNow = n <= half ? start : n <= 2 * half ? other(start) : '';
    const ot = a >= half && b >= half;
    // En-tête
    txt('vi-map', L.map || s.map || 'En partie');
    txt('vi-kicker', ['En partie', L.mode].filter(Boolean).join(' · '));
    txt('vi-sub', [start ? 'Départ en ' + sideFr(start).toLowerCase() : '', 'premier à ' + t + ' manches'].filter(Boolean).join(' · '));
    const us = $('vi-us'), them = $('vi-them');
    if (igPrev && (igPrev[0] !== a || igPrev[1] !== b)) { const e = a !== igPrev[0] ? us : them; e.classList.remove('bump'); void e.offsetWidth; e.classList.add('bump'); }
    igPrev = [a, b];
    txt('vi-us', String(a)); txt('vi-them', String(b));
    const sc = $('vi-score'); sc.classList.toggle('lead', a > b); sc.classList.toggle('trail', b > a);
    txt('vi-round', String(n)); txt('vi-phase', ot ? 'Prolongation' : n <= half ? '1re mi-temps' : '2e mi-temps');
    // Chances
    const sd = s.sides || {}, enough = (sd.atk_rounds || 0) + (sd.def_rounds || 0) >= 40;
    const M = igModel(v), W = M ? M.next : IG_W;
    const f = igChanceFn(t, by2, W), kn = igKnown(h, a, b, half);
    const fW = f(a + 1, b, true, igNextF2(kn.i, half, kn.f2, true)), fL = f(a, b + 1, false, igNextF2(kn.i, half, kn.f2, false));
    const pPre = igRoundP(kn.i, half, kn.prev, kn.f2, W);
    // Manche en cours : si l'écran est lu, la chance de la manche bouge avec les morts et la spike
    const HUD = igScreen(v, a, b), sideR = igSideAt(start, kn.i, half);
    const pLive = HUD ? igLiveP(M, pPre, HUD.alive, HUD.spike, sideR) : null;
    const pRound = pLive != null ? pLive : pPre;
    const ch = Math.round(100 * (pRound * fW + (1 - pRound) * fL));
    const chW = Math.round(100 * fW), chL = Math.round(100 * fL);
    const pNext = Math.round(100 * pRound);
    const nextWhy = pLive != null ? igLiveLabel(HUD.alive, HUD.spike, sideR) : igNextLabel(kn.i, half, kn.prev, kn.f2);
    const nextTitle = pLive != null ? 'Manche en cours' : 'Prochaine manche';
    // Lecture de l'écran : bandeau des vivants, économie, ultimes, ton HUD
    const V = igRead(v, a, b); igRemember(V, h.key); igView = V;
    igNames = {}; (L.players || []).forEach(p => { if (p.agent) igNames[agentSlug(p.agent)] = p.agent; });
    const pKey = HUD ? JSON.stringify([kn.i, HUD.alive, !!HUD.spike]) : '';
    if (pLive != null && pKey !== igMem.lastPKey) {
      const spikeNow = !!HUD.spike, spikeWas = igMem.lastPKey ? JSON.parse(igMem.lastPKey)[2] : false;
      igMem.delta = igMem.lastP != null && igMem.lastPRound === kn.i && Math.round(100 * (pLive - igMem.lastP))
        ? { v: Math.round(100 * (pLive - igMem.lastP)), why: spikeNow && !spikeWas ? 'à la pose de la spike' : 'à la dernière mort' } : null;
      igMem.lastP = pLive; igMem.lastPKey = pKey; igMem.lastPRound = kn.i;
    }
    if (igMem.lastPRound !== kn.i) igMem.delta = null;
    const spikeTxt = HUD ? (HUD.spike ? (sideR === 'attack' ? 'Spike posée par vous' : sideR === 'defense' ? 'Spike posée par eux' : 'Spike posée') : 'Spike pas posée') : '';
    const bandC = V.mode === 'shop' || V.mode === 'off'
      ? { title: 'Prochaine manche', pct: Math.round(100 * pPre), why: V.mode === 'off' && V.why ? V.why : igNextLabel(kn.i, half, kn.prev, kn.f2), delta: null, preWhy: igNextLabel(kn.i, half, kn.prev, kn.f2) }
      : { title: pLive != null ? 'Chances de la manche' : 'Avant la manche', pct: Math.round(100 * pRound), why: pLive != null ? spikeTxt : 'ne bouge pas encore : réglage « manche en cours » absent', delta: pLive != null ? igMem.delta : null };
    igBand(V, bandC); igEco(V); igUlts(V); igHudBox(V, L.agent); igClock();
    txt('vi-eco-src', V.board && !V.old ? 'Tab lu il y a ' + Math.max(0, Math.round(Date.now() / 1000 - V.board.at)) + ' s · en face : début de manche' : V.mode === 'shop' ? 'tiens Tab' : '');
    txt('vi-ult-src', V.board ? (V.old ? 'Tab de la manche ' + V.board.round : 'dernier Tab') : '');
    // Série de manches, avance et retard max
    let streak = 0, kind = h.seq[h.seq.length - 1] || '';
    for (let i = h.seq.length - 1; i >= 0 && h.seq[i] === kind; i--) streak++;
    let dd = h.a0 - h.b0, best = dd, worst = dd; h.seq.forEach(r => { dd += r === 'V' ? 1 : -1; best = Math.max(best, dd); worst = Math.min(worst, dd); });
    const need = x => ot ? (by2 ? '2 d’écart' : '1') : String(t - x);
    // Bandeau : ce qui compte maintenant
    const vd = [];
    const mpUs = by2 && ot ? a - b === 1 : a === t - 1 && b < t - 1 || (!by2 && ot && a === b), mpThem = by2 && ot ? b - a === 1 : b === t - 1 && a < t - 1 || (!by2 && ot && a === b);
    if (mpUs && mpThem) vd.push(['Manche décisive', 'tout se joue maintenant', 'hl']);
    else if (mpUs) vd.push(['Balle de match', 'pour vous', 'hl']);
    else if (mpThem) vd.push(['Balle de match', 'pour eux', 'bad']);
    if (ot) vd.push(['Prolongation', by2 ? '2 manches d’écart pour gagner' : 'mort subite']);
    if (a + b === half) vd.push(['Mi-temps', 'vous passez en ' + sideFr(other(start)).toLowerCase()]);
    if (streak >= 3) vd.push(['Série', streak + ' manches ' + (kind === 'V' ? 'gagnées' : 'perdues') + ' d’affilée', kind === 'D' ? 'bad' : '']);
    if (worst <= -4 && a - b >= 0) vd.push(['Remontada', 'vous étiez à ' + worst, 'hl']);
    if (a !== b && !mpUs && !mpThem) vd.push([a > b ? 'Vous menez' : 'Ils mènent', 'de ' + plural(Math.abs(a - b), 'manche'), b > a ? 'bad' : '']);
    // Lecture de l'écran : ultimes prêts et argent (dernier tableau Tab de la manche)
    const VB = V.board && !V.old ? V.board.summary : null;
    if (VB && V.mode === 'shop' && VB.allies.credits != null && VB.enemies.credits != null && VB.allies.credits !== VB.enemies.credits) {
      const dm = VB.allies.credits - VB.enemies.credits;
      vd.splice(Math.min(vd.length, 1), 0, ['Argent', credFr(Math.abs(dm)) + (dm > 0 ? ' de plus qu’eux' : ' de moins qu’eux'), dm < 0 ? 'bad' : '']);
    }
    if (VB && (VB.allies.ults_ready || VB.enemies.ults_ready)) vd.push(['Ultimes', VB.allies.ults_ready + ' contre ' + VB.enemies.ults_ready + ' prêts', VB.enemies.ults_ready > VB.allies.ults_ready ? 'bad' : '']);
    if (sideNow && enough && !ot) { const x = sideNow === 'attack' ? sd.atk : sd.def; vd.push(['En ' + sideFr(sideNow).toLowerCase() + ' ici', 'tu gagnes ' + x + ' % des manches', x < 50 ? 'bad' : '']); }
    if (igChanged('verdict', vd)) {
      const v2 = $('vi-verdict'); v2.replaceChildren();
      vd.slice(0, 4).forEach(([k, val, cls], i) => { const c = el('span', cls || ''); c.style.setProperty('--i', i); c.append(T('em', '', k), el('b', '', val)); v2.append(c); });
    }
    // Fil du match
    if (igChanged('flow', [a, b, h.seq, h.a0, h.b0, igEl.clientWidth, igEl.clientHeight])) igFlow(h, a, b, half, by2);
    // Chances : détail
    if (igChanged('chance', [ch, chW, chL, pNext, nextWhy, nextTitle, !!M, a, b])) {
      const c = $('vi-chance'); c.replaceChildren();
      const big = el('div', 'vi-ch-big' + (ch < 50 ? ' lo' : '')); const ring = el('i', 'vs-ring'); ring.style.setProperty('--p', ch);
      const bt = el('div'); bt.append(el('b', '', ch + '%'), T('span', '', ch >= 70 ? 'Très bien parti' : ch >= 55 ? 'Avantage pour vous' : ch > 45 ? 'Match ouvert' : ch > 30 ? 'Avantage pour eux' : 'Mal embarqué, mais rien n’est fini'),
        T('span', '', 'Il vous faut ' + need(a) + ', à eux ' + need(b)));
      big.append(ring, bt);
      const ifs = el('div', 'vi-ch-if');
      [['Si vous gagnez la prochaine', chW], ['Si vous la perdez', chL]].forEach(([k, x], i) => { const d = el('div', x < 50 ? 'lo' : ''); d.style.setProperty('--i', i); d.append(T('span', '', k), el('b', '', x + '%')); ifs.append(d); });
      const nx = el('div', 'vi-ch-next' + (pNext < 50 ? ' lo' : ''));
      nx.append(T('span', '', nextTitle), el('b', '', pNext + '%'), T('em', '', nextWhy));
      const note = T('p', 'vi-ch-note', (M && M.live ? 'Calcul : avant la manche, l’économie (pistol, manche bonus, 3e manche, manche d’avant) ; pendant la manche, les joueurs en vie et la spike lus à l’écran. ' : 'Calcul : chaque manche dépend surtout de la précédente (pistol, manche bonus, 3e manche, manche d’avant). ')
        + (M && M.report ? 'Réglé sur tes ' + M.report.matches + ' matchs classés.' : 'Réglé sur tes matchs classés.'));
      c.append(big, nx, ifs, note);
    }
    // Équipes
    const pl = L.players || [], allies = pl.filter(p => p.team === 'ally'), enemies = pl.filter(p => p.team === 'enemy');
    if (igChanged('teams', [pl, roleOf])) {
      igChips('vi-allies', allies, roleOf, true); igChips('vi-enemies', enemies, roleOf, false);
      const ce = roleCount(enemies, roleOf);
      const pa = allies.filter(p => p.party && !p.self).length;
      txt('vi-us-src', pa ? 'en groupe à ' + (pa + 1) : 'solo');
      const miss = ROLES.filter(r => !ce[r]);
      txt('vi-them-src', miss.length ? 'pas de ' + miss.map(r => r.toLowerCase()).join(', ') : (ce.Duelliste || 0) >= 2 ? plural(ce.Duelliste, 'duelliste') : 'compo complète');
    }
    // Tableau Tab (dans l'ordre du jeu : il ne relie pas les lignes aux agents)
    const TB = V.board;
    if (igChanged('tab', [TB && TB.at, V.old, L.agent, !TB && V.mode === 'off' ? V.why : '', igNames])) {
      igTab('vi-tab-us', TB ? TB.allies : null, true, V, L.agent);
      igTab('vi-tab-them', TB ? TB.enemies : null, false, V, '');
    }
    // Quand chaque ligne du tableau a son agent, la liste des agents au-dessus ne sert plus
    const named = t => !!t && t.length === 5 && t.every(p => p && p.agent);
    $('vi-allies').hidden = !!TB && named(TB.allies); $('vi-enemies').hidden = !!TB && named(TB.enemies);
    // Toi sur cette map
    const fm = s.form || {}, rk = v.rank, me = L.agent || '', here = (s.agents || []).find(x => x.name === me);
    if (igChanged('foot', [s.map, s.games, sd, me, fm, rk && rk.tier_id, rk && rk.rr])) {
      const ft = $('vi-foot'); ft.replaceChildren();
      const cell = (k, val, sub, hot, cls) => { const c = el('div', [hot ? 'hot' : '', cls || ''].join(' ').trim()); c.style.setProperty('--i', ft.children.length); c.append(T('span', '', k), el('b', '', String(val))); if (sub) c.append(T('em', '', sub)); ft.append(c); return c; };
      cell('Attaque ici', sd.atk != null ? sd.atk + '%' : '—', sd.atk_rounds ? sd.atk_rounds + ' manches' : '', sd.atk != null && sd.atk < 50);
      cell('Défense ici', sd.def != null ? sd.def + '%' : '—', sd.def_rounds ? sd.def_rounds + ' manches' : '', sd.def != null && sd.def < 50);
      const td = fm.today || {};
      cell('Aujourd’hui', td.games ? td.wins + ' V · ' + td.losses + ' D' : '0', td.games ? plural(td.games, 'match') : 'premier match', td.games && td.losses > td.wins);
      cell('Série de matchs', fm.streak ? fm.streak + ' ' + fm.streak_kind : '—', fm.streak ? (fm.streak_kind === 'V' ? 'victoires' : 'défaites') + ' d’affilée' : '', fm.streak_kind === 'D' && fm.streak >= 2);
      if (rk && rk.tier_id) { const c = cell('Rang', rk.tier, rk.rr != null ? rk.rr + ' RR' : '', false, 'rk'); c.style.setProperty('--tier', rk.color || tierColor(rk.tier_id)); }
      cell('Map', s.map || L.map || '—', s.map_rank ? (s.map_rank === 1 ? '1re' : s.map_rank + 'e') + ' de tes ' + s.maps_ranked + ' maps' : '');
    }
    heroAgent('vi', me, me ? 'locked' : '', V.H && !V.stale && V.H.spectating ? 'Spectateur' : V.mode === 'shop' ? 'Phase d’achat' : 'En partie', s);
  }
  setInterval(() => { if (igOpen) igClock(); }, 1000);
  function closeIngame() { igOpen = false; igEl.hidden = true; body.classList.remove('vi-on'); }
  function openIngame(v) {
    igOpen = true; agSlug.vi = null; heroKeys.vi = {}; igPrev = null; Object.keys(igKeys).forEach(k => delete igKeys[k]);
    if (recapOpen) closeRecap();
    if (statsOpen) closeStats();
    wipeThen('En partie', (v.live || {}).map || 'Bonne game', () => {
      if (!igOpen) return;
      igEl.hidden = false; body.classList.add('vi-on');
      fillIngame(last || v);
      igEl.classList.remove('vd-enter'); void igEl.offsetWidth; igEl.classList.add('vd-enter');
      setTimeout(() => igEl.classList.remove('vd-enter'), 3000);
      requestAnimationFrame(() => { heroFit('vi'); delete igKeys.flow; fillIngame(last || v); });
    });
  }
  function igUpdate(v) {
    const L = v.live || {};
    if (!(active && igOk(L))) { if (L.state !== 'INGAME') igHidden = false; if (igOpen) closeIngame(); return; }
    if (!showDash || igHidden) { if (igOpen) closeIngame(); return; }
    if (!igOpen) openIngame(v); else if (!igEl.hidden) fillIngame(v);
  }
  $('vi-close').addEventListener('click', () => { igHidden = !igHidden; if (last) igUpdate(last); });
  window.addEventListener('keydown', e => {
    if (e.key !== 'Escape' || e.ctrlKey || e.altKey || e.metaKey || e.repeat) return;
    if (!body.classList.contains('valo-show') || !last || !igOk(last.live || {}) || statsOpen || recapOpen) return;
    e.preventDefault(); igHidden = !igHidden; igUpdate(last);
  });
  if (window.ResizeObserver) new ResizeObserver(() => { if (igOpen && last) { heroFit('vi'); delete igKeys.flow; fillIngame(last); } }).observe(igEl);
  // Lecture de l'écran (valo_hud) : rafraîchie chaque seconde en partie, pour la chance de la manche en cours
  setInterval(async () => {
    if (!igOpen || igEl.hidden || !last || !igOk(last.live || {})) return;
    try {
      const r = await fetch('/api/valorant/screen', { cache: 'no-store' });
      if (!r.ok) return;
      last.screen = await r.json();
      fillIngame(last);
      try { watchScreen(last); } catch (e) {}
    } catch (e) {}
  }, 1000);

