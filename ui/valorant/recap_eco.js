  // ── Économie du récap ──
  // Découpage du match : 1re mi-temps, 2e mi-temps, prolongation. La frise des manches et la courbe s'en servent toutes les deux.
  const RC_HALF = { 'Compétition': 12, 'Non classé': 12, 'Premier': 12, 'Nouvelle map': 12, 'Swiftplay': 4, 'Réplication': 4, 'All Random': 4, 'Spike Rush': 3, '': 12 };
  function rcSegs(r) {
    const rounds = (r && r.rounds) || [], n = rounds.length, P = (r && r.players) || [];
    const half = RC_HALF[(r && r.mode) || ''] || 0;
    const segs = [];
    if (!half) segs.push({ a: 0, b: n, kind: '' });        // mode sans mi-temps : un seul bloc
    else {
      segs.push({ a: 0, b: Math.min(half, n), kind: 'h1' });
      if (n > half) segs.push({ a: half, b: Math.min(2 * half, n), kind: 'h2' });
      if (n > 2 * half) segs.push({ a: 2 * half, b: n, kind: 'ot' });
      // Côté : l'équipe qui pose le spike attaque. On compte les poses des deux mi-temps.
      let s = 0;
      rounds.forEach((x, i) => { const p = x.plant && P[x.plant.p]; if (p && i < 2 * half) s += (p.team === 'ally') === (i < half) ? 1 : -1; });
      const start = s > 0 ? 'attack' : s < 0 ? 'defense' : '';
      segs[0].side = start; if (segs[1]) segs[1].side = other(start);
    }
    segs.forEach(g => { g.w = 0; g.l = 0; for (let i = g.a; i < g.b; i++) rounds[i].win ? g.w++ : g.l++; });
    return segs;
  }
  const kfr = v => (Math.round(v / 100) / 10).toLocaleString('fr-FR') + 'k';
  let ecoRec = null, ecoGeo = null, ecoHov = null;
  function drawEco(r) { ecoRec = r || null; ecoPaint(); }
  function ecoPaint() {
    const box = $('vr-eco-box'), svg = $('vr-eco'), NS = 'http://www.w3.org/2000/svg';
    const W = box.clientWidth, H = box.clientHeight;
    if (!W || !H) return;                                  // panneau caché : redessiné à l'affichage (ResizeObserver)
    const s = (tag, attrs, text) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (text != null) e.textContent = text; return e; };
    ecoOut(); ecoGeo = null; svg.replaceChildren(); box.classList.remove('can');
    const rounds = (ecoRec && ecoRec.rounds) || [], n = rounds.length;
    const cells = [...document.querySelectorAll('#vr-strip .vr-r')];
    const has = n >= 2 && cells.length === n && rounds.some(x => x.eco_ally || x.eco_enemy);
    $('vr-eco-legend').hidden = !has; $('vr-eco-empty').hidden = has;
    if (!has) return;
    svg.setAttribute('viewBox', '0 0 ' + W + ' ' + H);
    // Chaque point est centré sous sa case de la frise
    const C = cells.map(c => [c.offsetLeft - box.offsetLeft, c.offsetLeft - box.offsetLeft + c.offsetWidth]);
    const X = i => (C[i][0] + C[i][1]) / 2, cw = C[n - 1][1] - C[n - 1][0];
    const x0 = C[0][0], x1 = C[n - 1][1], gx = x1 + 9;
    const A = rounds.map(x => x.eco_ally || 0), E = rounds.map(x => x.eco_enemy || 0);
    const segs = rcSegs(ecoRec);
    // Deux étages : les courbes en haut, l'écart entre les deux équipes en bas (si la place le permet)
    const two = H >= 300, top = 24, dH = two ? Math.round((H - top) * 0.27) : 0, gap = two ? 34 : 0;
    const y0 = top + 12, y1 = H - 3 - dH - gap, d0 = y1 + gap, d1 = H - 3;
    const max = Math.max(24000, Math.max(...A, ...E) * 1.04);
    const Y = v => y1 - v / max * (y1 - y0);
    // Blocs : un fond et un titre par mi-temps
    segs.forEach(g => {
      const l = C[g.a][0], r2 = C[g.b - 1][1], w = r2 - l;
      svg.append(s('rect', { class: 'seg', x: l, y: top, width: w, height: H - top }));
      if (!g.kind) return;
      const sd = sideFr(g.side), base = { h1: '1re mi-temps', h2: '2e mi-temps', ot: 'Prolongation' }[g.kind];
      const names = g.kind === 'ot' ? [base, 'Prol.'] : [sd ? base + ' · ' + sd : base, base, sd, g.kind === 'h1' ? '1re' : '2e'].filter(Boolean);
      const sc = s('text', { class: 'seg-s', x: r2 - 2, y: top - 8, 'text-anchor': 'end' }, g.w + '–' + g.l);
      const t = s('text', { class: 'seg-t', x: l + 2, y: top - 8 });
      svg.append(t, sc);
      const sw = sc.getComputedTextLength();
      if (!names.some(nm => { t.textContent = nm.toUpperCase(); return t.getComputedTextLength() + sw + 14 <= w; })) t.remove();
      if (sw + 4 > w) sc.remove();
    });
    // Repères d'achat (mêmes seuils que l'écran En partie) : éco, force, achat complet
    svg.append(s('line', { class: 'base', x1: x0, x2: x1, y1: y1, y2: y1 }));
    IG_ECO.forEach(v => svg.append(s('line', { class: 'thr', x1: x0, x2: x1, y1: Y(v), y2: Y(v) }), s('text', { class: 'tick', x: gx, y: Y(v) + 3.5 }, kfr(v))));
    [['ÉCO', IG_ECO[0] / 2], ['FORCE', (IG_ECO[0] + IG_ECO[1]) / 2], ['ACHAT', (IG_ECO[1] + max) / 2]].forEach(([nm, v]) => svg.append(s('text', { x: gx, y: Y(v) + 3.5 }, nm)));
    // Courbes : une par bloc, jamais reliées d'une mi-temps à l'autre (l'argent repart de zéro)
    [['enemy', E, 'dot-e'], ['ally', A, 'dot-a']].forEach(([cls, V, dot]) => {
      segs.forEach(g => {
        const pts = []; for (let i = g.a; i < g.b; i++) pts.push(X(i).toFixed(1) + ',' + Y(V[i]).toFixed(1));
        if (pts.length > 1) svg.append(s('polyline', { class: cls, points: pts.join(' ') }));
      });
      V.forEach((v, i) => svg.append(s('circle', { class: dot, cx: X(i), cy: Y(v), r: 3.2 })));
    });
    // Écart : barre vers le haut quand ton équipe est mieux équipée, vers le bas sinon
    let dm = 0, hh = 0, dmax = 0;
    if (two) {
      dm = (d0 + d1) / 2; hh = (d1 - d0) / 2;
      dmax = Math.max(5000, ...A.map((v, i) => Math.abs(v - E[i])));
      svg.append(s('text', { class: 'seg-t', x: x0, y: d0 - 13 }, 'ÉCART D’ÉQUIPEMENT'));
      svg.append(s('line', { class: 'thr', x1: x0, x2: x1, y1: d0, y2: d0 }), s('line', { class: 'thr', x1: x0, x2: x1, y1: d1, y2: d1 }), s('line', { class: 'base', x1: x0, x2: x1, y1: dm, y2: dm }));
      svg.append(s('text', { class: 'tick', x: gx, y: d0 + 3.5 }, kfr(dmax)), s('text', { x: gx, y: dm - hh / 2 + 3.5 }, 'VOUS'), s('text', { x: gx, y: dm + hh / 2 + 3.5 }, 'EUX'));
      const bw = Math.max(4, Math.min(cw * 0.56, 22));
      A.forEach((v, i) => {
        const d = v - E[i]; if (!d) return;
        const h = Math.max(1.5, Math.abs(d) / dmax * (hh - 1));
        svg.append(s('rect', { class: d > 0 ? 'bar-a' : 'bar-e', x: X(i) - bw / 2, y: d > 0 ? dm - h : dm, width: bw, height: h }));
      });
    }
    // Survol : repère vertical et deux points mis en avant
    const cross = s('line', { class: 'cross', y1: top, y2: H }), ha = s('circle', { class: 'hd dot-a', r: 5.5 }), he = s('circle', { class: 'hd dot-e', r: 5.5 });
    svg.append(cross, he, ha);
    ecoGeo = { n, X, x0, x1, cw, A, E, Y, segs, rounds, cells, cross, ha, he, W, H };
    box.classList.toggle('can', rounds.some(x => x.pl || x.kf));
  }
  function ecoAt(e) {
    const g = ecoGeo; if (!g) return null;
    const mx = e.clientX - $('vr-eco-box').getBoundingClientRect().left;
    if (mx < g.x0 - 6 || mx > g.x1 + 6) return null;
    let best = 0; for (let i = 1; i < g.n; i++) if (Math.abs(g.X(i) - mx) < Math.abs(g.X(best) - mx)) best = i;
    return best;
  }
  function ecoOut() {
    const g = ecoGeo; ecoHov = null;
    const tip = $('vr-eco-tip'); if (tip) tip.hidden = true;
    if (!g) return;
    [g.cross, g.ha, g.he].forEach(e => e.classList.remove('on'));
    g.cells.forEach(c => c.classList.remove('hov'));
  }
  function ecoOver(i, e) {
    const g = ecoGeo, box = $('vr-eco-box'), tip = $('vr-eco-tip');
    if (ecoHov !== i) {
      ecoHov = i;
      const x = g.rounds[i], a = g.A[i], b = g.E[i], d = a - b, cx = g.X(i);
      g.cross.setAttribute('x1', cx); g.cross.setAttribute('x2', cx);
      g.ha.setAttribute('cx', cx); g.ha.setAttribute('cy', g.Y(a)); g.he.setAttribute('cx', cx); g.he.setAttribute('cy', g.Y(b));
      [g.cross, g.ha, g.he].forEach(q => q.classList.add('on'));
      g.cells.forEach((c, j) => c.classList.toggle('hov', j === i));
      const sg = g.segs.find(q => i >= q.a && i < q.b) || {};
      const pistol = (sg.kind === 'h1' || sg.kind === 'h2') && i === sg.a;
      const buy = v => pistol ? 'Pistol' : igBuy(v);
      const head = el('div', 'h'); head.append(el('b', '', 'Manche ' + x.n), el('span', '', [x.win ? 'gagnée' : 'perdue', { h1: '1re mi-temps', h2: '2e mi-temps', ot: 'prolongation' }[sg.kind]].filter(Boolean).join(' · ')));
      const row = (cls, label, v) => { const r = el('div', 'r'); r.append(el('i', cls), el('span', '', label), el('b', '', v.toLocaleString('fr-FR')), el('em', '', buy(v))); return r; };
      const foot = el('div', 'f'); foot.append(el('span', '', 'Écart'), el('b', '', d ? Math.abs(d).toLocaleString('fr-FR') + (d > 0 ? ' pour vous' : ' pour eux') : 'égalité'));
      tip.replaceChildren(head, row('a', 'Ton équipe', a), row('e', 'Adversaires', b), foot);
      tip.hidden = false;
    }
    // Bulle à côté du repère, du côté où il y a de la place
    const bx = box.getBoundingClientRect(), tw = tip.offsetWidth, th = tip.offsetHeight, cx = g.X(i);
    const left = cx + 14 + tw <= g.W ? cx + 14 : Math.max(0, cx - 14 - tw);
    const topY = Math.max(0, Math.min(g.H - th, e.clientY - bx.top - th - 12));
    tip.style.transform = 'translate(' + Math.round(left) + 'px,' + Math.round(topY) + 'px)';
  }
  (function () {
    const box = $('vr-eco-box');
    box.addEventListener('mousemove', e => { const i = ecoAt(e); i == null ? ecoOut() : ecoOver(i, e); });
    box.addEventListener('mouseleave', ecoOut);
    box.addEventListener('click', e => { const i = ecoAt(e), x = i != null && ecoGeo.rounds[i]; if (x && (x.pl || x.kf)) showRound(i); });
    if (window.ResizeObserver) new ResizeObserver(() => ecoPaint()).observe(box);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(() => ecoPaint());
  })();
  function replayRecap() {
    recapEl.classList.remove('vd-enter'); void recapEl.offsetWidth; recapEl.classList.add('vd-enter');
    setTimeout(() => recapEl.classList.remove('vd-enter'), 3200);
  }
  // Fin de match : le récap s'ouvre tout seul, directement sur la game qui vient de finir
  function openRecap(r) {
    if (!r) return;
    recapSeen = r.match_id || ''; try { localStorage.setItem('valo-recap-seen', recapSeen); } catch (e) {}
    const res = { win: 'Victoire', loss: 'Défaite', draw: 'Égalité' }[r.result] || 'Récap';
    wipeThen('Fin de match', res, () => {
      recapEl.dataset.view = 'recap'; pickFocus = r.match_id || null;
      fillRecap(r, false); recapEl.hidden = false; recapOpen = true;
      replayRecap();
    });
  }
  function closeRecap() { recapEl.hidden = true; recapOpen = false; }

