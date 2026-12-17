  // ── Tenues de Phospho, suite : les motifs dans les defs, la pose des pièces, habiller(), les aperçus, la tenue du jour ──
  // (début dans ui/phospho/tenues.js : le catalogue TENUES, la fourrure, les kilts)
  // Motifs (fourrure panthère, rayures du pyjama, fines rayures du costume) : dans les defs du dessin, préfixe bxm-
  SVGEL.querySelector('defs').insertAdjacentHTML('beforeend',
    // Rosettes de panthère : chacune est un anneau cassé en 3 à 5 morceaux épais aux bouts arrondis, autour d'un cœur à peine teinté ;
    // tailles et angles variés, et des petites taches pleines entre elles. La lueur vient du filtre bxm-glowp.
    (() => {
      const E = .82;                                        // les rosettes sont un peu plus larges que hautes
      const P = (x, y, r, t) => [f1(x + r * Math.cos(t)), f1(y + r * E * Math.sin(t))];
      function rosette(x, y, r, rot, n) {
        let o = `<ellipse cx="${x}" cy="${y}" rx="${f1(r * .7)}" ry="${f1(r * .7 * E)}" style="fill:var(--bx-s)" opacity=".1"/>`;
        for (let i = 0; i < n; i++) {
          const a0 = rot + 2 * Math.PI * i / n + (alea() - .5) * .35, a1 = a0 + 2 * Math.PI / n * (.5 + .22 * alea());
          const t = r * (.3 + .14 * alea()), ri = r - t;
          const [ox0, oy0] = P(x, y, r, a0), [ox1, oy1] = P(x, y, r, a1), [ix1, iy1] = P(x, y, ri, a1), [ix0, iy0] = P(x, y, ri, a0);
          const [c1x, c1y] = P(x, y, r - t / 2, a1 + .32), [c0x, c0y] = P(x, y, r - t / 2, a0 - .32);
          o += `<path d="M${ox0} ${oy0} A ${f1(r)} ${f1(r * E)} 0 0 1 ${ox1} ${oy1} Q ${c1x} ${c1y} ${ix1} ${iy1} A ${f1(ri)} ${f1(ri * E)} 0 0 0 ${ix0} ${iy0} Q ${c0x} ${c0y} ${ox0} ${oy0} Z" style="fill:var(--bx-s)"/>`;
        }
        return o;
      }
      let o = '<pattern id="bxm-pan" width="100" height="92" patternUnits="userSpaceOnUse">';
      for (const [x, y, r, rot, n] of [[23, 20, 12, .4, 4], [72, 19, 10, 1.9, 4], [49, 50, 13.5, 2.8, 5], [16, 68, 9.5, 1.2, 3], [81, 68, 12, .2, 4]]) o += rosette(x, y, r, rot, n);
      o += [[41, 7, 2.2, .3], [93, 41, 1.8, 1], [31, 36, 1.4, 2], [68, 38, 2.4, .7], [35, 76, 1.9, 1.6], [7, 42, 1.6, .2], [60, 85, 2, 1.1], [96, 88, 1.4, 0]].map(([x, y, r, a]) =>
        `<ellipse cx="${x}" cy="${y}" rx="${r}" ry="${f1(r * .75)}" transform="rotate(${Math.round(a * 57)} ${x} ${y})" style="fill:var(--bx-s)" opacity=".85"/>`).join('');
      return o + '</pattern>';
    })() +
    // Le grain du poil : un bruit étiré à la verticale (des mèches), qui déforme un peu les bords (ils deviennent poilus)
    // et dessine des mèches claires et sombres par-dessus la fourrure.
    '<filter id="bxm-poilu" x="-5%" y="-5%" width="110%" height="110%" color-interpolation-filters="sRGB">' +
    '<feTurbulence type="fractalNoise" baseFrequency=".55 .045" numOctaves="3" seed="7" result="n"/>' +
    '<feDisplacementMap in="SourceGraphic" in2="n" scale="7" xChannelSelector="R" yChannelSelector="G" result="d"/>' +
    '<feColorMatrix in="n" type="matrix" values="0 0 0 0 .62  0 0 0 0 .66  0 0 0 0 .72  2.4 0 0 0 -1.25" result="cl"/>' +
    '<feComposite in="cl" in2="d" operator="in" result="cl2"/>' +
    '<feColorMatrix in="n" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  -2.4 0 0 0 1.1" result="so"/>' +
    '<feComposite in="so" in2="d" operator="in" result="so2"/>' +
    '<feComponentTransfer in="cl2" result="cl3"><feFuncA type="linear" slope=".3"/></feComponentTransfer>' +
    '<feComponentTransfer in="so2" result="so3"><feFuncA type="linear" slope=".7"/></feComponentTransfer>' +
    '<feMerge><feMergeNode in="d"/><feMergeNode in="so3"/><feMergeNode in="cl3"/></feMerge></filter>' +
    Object.entries(KILTS).map(([id, c]) => tartan(id, c)).join('') +
    // Le plissé : chaque pli plus sombre d'un côté, plus clair de l'autre (12 unités par pli, comme les traits des plis)
    // Le sergé du tartan (fines diagonales du tissage), l'ombre ronde du kilt (sombre sur les côtés), l'ombre du sweat sur le haut du kilt
    '<pattern id="bxm-serge" width="3" height="3" patternUnits="userSpaceOnUse"><path d="M0 3 L3 0" style="stroke:#fff;stroke-width:.5" opacity=".06"/><path d="M-1 1 L1 -1 M2 4 L4 2" style="stroke:#000;stroke-width:.6" opacity=".25"/></pattern>' +
    '<linearGradient id="bxm-cyl" x1="0" y1="0" x2="1" y2="0"><stop offset="0" style="stop-color:#000;stop-opacity:.65"/><stop offset=".22" style="stop-color:#000;stop-opacity:.1"/><stop offset=".42" style="stop-color:#fff;stop-opacity:.07"/><stop offset=".7" style="stop-color:#000;stop-opacity:.08"/><stop offset="1" style="stop-color:#000;stop-opacity:.7"/></linearGradient>' +
    '<linearGradient id="bxm-ombre-haut" x1="0" y1="0" x2="0" y2="1"><stop offset="0" style="stop-color:#000;stop-opacity:.75"/><stop offset="1" style="stop-color:#000;stop-opacity:0"/></linearGradient>' +
    '<linearGradient id="bxm-argent" x1="0" y1="0" x2="0" y2="1"><stop offset="0" style="stop-color:#f2f4f8"/><stop offset=".45" style="stop-color:#b9bec8"/><stop offset=".55" style="stop-color:#6d7380"/><stop offset="1" style="stop-color:#c9ced8"/></linearGradient>' +
    '<linearGradient id="bxm-cuir" x1="0" y1="0" x2=".6" y2="1"><stop offset="0" style="stop-color:#3a3e48"/><stop offset=".5" style="stop-color:#15171c"/><stop offset="1" style="stop-color:#050506"/></linearGradient>' +
    '<filter id="bxm-glowp" x="-5%" y="-5%" width="110%" height="110%"><feGaussianBlur stdDeviation="1.3" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>' +
    // La fourrure du col, des revers, du bas et des poignets : noire, éclairée d'en haut à gauche ; le lustre du manteau ; la soie noire sous le col
    '<radialGradient id="bxm-fou" cx=".38" cy=".3" r=".85"><stop offset="0" style="stop-color:#5a6170"/><stop offset=".45" style="stop-color:#2a2e37"/><stop offset="1" style="stop-color:#0b0c0f"/></radialGradient>' +
    '<linearGradient id="bxm-lustre" x1="0" y1="0" x2="1" y2=".35"><stop offset="0" style="stop-color:#fff;stop-opacity:.09"/><stop offset=".32" style="stop-color:#fff;stop-opacity:0"/><stop offset=".7" style="stop-color:#000;stop-opacity:.05"/><stop offset="1" style="stop-color:#000;stop-opacity:.5"/></linearGradient>' +
    '<radialGradient id="bxm-plis" cx=".35" cy=".2" r=".9"><stop offset="0" style="stop-color:#6b7280;stop-opacity:.75"/><stop offset=".5" style="stop-color:#2a2e37;stop-opacity:.5"/><stop offset="1" style="stop-color:#0b0c0f;stop-opacity:0"/></radialGradient>' +
    '<linearGradient id="bxm-soie" x1="0" y1="0" x2="1" y2="1"><stop offset="0" style="stop-color:#23262d"/><stop offset="1" style="stop-color:#050506"/></linearGradient>' +
    '<pattern id="bxm-pyj" width="16" height="16" patternUnits="userSpaceOnUse"><rect width="1.6" height="16" style="fill:var(--bx-s)" opacity=".45"/><rect x="6" width="5" height="16" fill="#fff" opacity=".04"/></pattern>' +
    '<pattern id="bxm-fin" width="11" height="11" patternUnits="userSpaceOnUse"><rect width=".9" height="11" style="fill:var(--bx-s)" opacity=".16"/></pattern>');

  // Pose des pièces, une fois
  const piece = (html, id) => `<g data-tenue="${id}" display="none">${html}</g>`;
  const ids = Object.keys(TENUES);
  const tback = G.tback, couches = { dos: '', torse: '', tete: '' };
  for (const id of ids) for (const k of Object.keys(couches)) if (TENUES[id][k]) couches[k] += piece(TENUES[id][k], id);
  G.body.insertAdjacentHTML('afterbegin', couches.dos);
  tback.insertAdjacentHTML('beforebegin', couches.torse);
  G.head.insertAdjacentHTML('beforeend', couches.tete);
  // Manches : une copie du bras et de l'avant-bras de chaque côté, remplie du motif. Poignets : une bande par-dessus le bord-côte.
  for (const id of ids) {
    const t = TENUES[id];
    if (!t.manche && !t.poignet) continue;
    for (const [arm, fore, x] of [[G.arml, G.forel, 113], [G.armr, G.forer, 253]]) {
      if (t.manche) {
        for (const host of [arm, fore]) {
          const src = host.querySelector(':scope > path'), copy = src.cloneNode(false);
          copy.setAttribute('fill', `url(#bxm-${t.manche})`);
          if (t.manche === 'pan') {                                      // fourrure : le fond, les rosettes et le grain du poil, ensemble
            const g = document.createElementNS('http://www.w3.org/2000/svg', 'g'), fond = src.cloneNode(false);
            g.setAttribute('filter', 'url(#bxm-poilu)'); g.dataset.tenue = id; g.setAttribute('display', 'none');
            copy.setAttribute('filter', 'url(#bxm-glowp)');
            g.append(fond, copy); src.after(g);
          } else { copy.dataset.tenue = id; copy.setAttribute('display', 'none'); src.after(copy); }
        }
      }
      if (t.poignet) {
        const thumb = fore.querySelector(':scope > ellipse');
        if (typeof t.poignet === 'function') thumb.insertAdjacentHTML('beforebegin', `<g data-tenue="${id}" display="none">${t.poignet(x)}</g>`);
        else thumb.insertAdjacentHTML('beforebegin', `<rect data-tenue="${id}" display="none" x="${x + 1}" y="${id === 'costume' ? 360 : 359}" width="32" height="${id === 'costume' ? 10 : 18}" rx="${id === 'costume' ? 2 : 8}" fill="${t.poignet}"/>`);
      }
    }
  }
  // Les kilts : premier enfant du haut du corps (ils suivent les hanches : décalage, flexion, rotation, tour sur lui-même),
  // dessinés avant l'ourlet du sweat ; les bas de kilt : à la fin de chaque tibia
  for (const id of Object.keys(KILTS)) {
    G.upper.insertAdjacentHTML('afterbegin', `<g data-bas="${id}" display="none">${kilt(id)}</g>`);
    G.shinl.insertAdjacentHTML('beforeend', `<g data-bas="${id}" display="none">${bas(id, 'l', 148)}</g>`);
    G.shinr.insertAdjacentHTML('beforeend', `<g data-bas="${id}" display="none">${bas(id, 'r', 208)}</g>`);
  }
  const CACHES = { logo: s => s.querySelector('#bxm-logostripes') && s.querySelector('#bxm-logostripes').closest('g[filter]'), cordons: s => s.querySelector('#bxm-strings') };

  // ── La physique du kilt ── (rythme réglé à la demande de Hedi, 9 décembre : un aller-retour de la jupe dure environ 0,7 s, le sporran un peu plus)
  // à chaque image, tant qu'un kilt est porté. Elle lit l'état du corps (cur, footL, footR : poses.js,
  // etat.js) et ne touche qu'aux transformations des trois groupes du kilt (pas de nouveau dessin).
  //   jupe : un pendule amorti. Quand les hanches accélèrent, le bas traîne derrière puis revient en se balançant ;
  //          quand il se penche (cur.rot), le bas reste vers le sol. Elle s'évase quand il écarte ou lève les jambes,
  //          se soulève à l'atterrissage d'un saut, raccourcit quand il est assis (les cuisses viennent vers nous).
  //   sporran : son propre pendule, plus lâche (il est pendu à une chaîne).
  //   de dos (pendant le tour) : le tablier, l'épingle et le sporran disparaissent, il ne reste que les plis.
  const KP = { E: 0, plis: null, pc: [], th: 0, vth: 0, fl: 0, vfl: 0, lv: 0, vlv: 0, sp: 0, vsp: 0, px: null, py: 0, pvx: 0, pvy: 0, last: 0, cle: '', dos: null };
  function kiltPhysique(t) {
    requestAnimationFrame(kiltPhysique);
    const g = SVGEL.querySelector('#bxm-upper > [data-bas][display="inline"]');
    if (!g) { KP.px = null; return; }
    if (g !== KP.g) { KP.g = g; KP.cle = ''; KP.dos = null; KP.plis = [...g.querySelectorAll('.kilt-pli')]; KP.pc = []; }               // autre kilt : tout est à reposer
    const dt = KP.last ? Math.min(3, (t - KP.last) / 16.67) : 1; KP.last = t;
    const cl = (v, a, b) => Math.max(a, Math.min(b, v)), num = v => (typeof v === 'number' && isFinite(v) ? v : 0);
    const st = cl(num(cur.sit), 0, 1), sq = cl(num(cur.sq), -0.4, 1.3), drop = sq * 13 * (1 - st) + st * 13;
    const hx = num(cur.x) + num(cur.rot) * 1.3, hy = Math.min(0, num(cur.y)) + drop;
    if (KP.px === null) { KP.px = hx; KP.py = hy; }
    const vx = (hx - KP.px) / dt, vy = (hy - KP.py) / dt, ax = cl(vx - KP.pvx, -8, 8), ay = cl(vy - KP.pvy, -8, 8);
    KP.px = hx; KP.py = hy; KP.pvx = vx; KP.pvy = vy;
    const calme = reduce.matches;
    // la jupe : traîne derrière le mouvement, reste vers le sol quand le corps penche, suit un peu les jambes qui balancent
    const vise = -num(cur.rot) * 0.85 + (num(cur.ll) + num(cur.lr)) * 0.25;
    KP.vth += (-(ax * 1.3 + vx * 0.28) - (KP.th - vise) * 0.025) * dt; KP.vth *= Math.pow(0.92, dt); KP.th = cl(KP.th + KP.vth * dt, -24, 24);
    // l'évasement : jambes écartées, levées, pieds éloignés ; un coup vers le haut à l'atterrissage (ay > 0) ou au départ du saut
    const ouvre = cl(Math.abs(num(cur.ll) - num(cur.lr)) / 40 + (Math.max(0, num(cur.hl)) + Math.max(0, num(cur.hr))) / 28 + Math.abs(footL - footR) / 45, 0, .7);
    KP.vfl += ((ouvre - KP.fl) * 0.06 + Math.abs(ay) * 0.008) * dt; KP.vfl *= Math.pow(0.86, dt); KP.fl = cl(KP.fl + KP.vfl * dt, 0, .8);
    // la longueur : le saut la soulève (inertie), assis elle raccourcit
    KP.vlv += (-ay * 0.014 - KP.lv * 0.07) * dt; KP.vlv *= Math.pow(0.85, dt); KP.lv = cl(KP.lv + KP.vlv * dt, -.18, .18);
    // le sporran : pendule plus lâche, il garde la verticale quand le corps penche
    KP.vsp += (-(ax * 2.2 + vx * 0.38) - (KP.sp + num(cur.rot)) * 0.02) * dt; KP.vsp *= Math.pow(0.94, dt); KP.sp = cl(KP.sp + KP.vsp * dt, -40, 40);
    if (calme) { KP.th = vise; KP.fl = ouvre; KP.lv = 0; KP.sp = -num(cur.rot); }
    // L'énergie du mouvement (danse, secousses, sauts) : elle fait onduler les plis un par un
    const e = Math.min(1, Math.abs(vx) * 0.35 + Math.abs(KP.vth) * 0.12 + Math.abs(ay) * 0.25 + Math.abs(KP.vfl) * 3);
    KP.E += (e - KP.E) * Math.min(1, (e > KP.E ? 0.12 : 0.025) * dt);
    // Chaque pli pivote autour du haut de son milieu : il s'ouvre en éventail avec l'évasement (plus fort vers l'extérieur),
    // et ondule avec l'énergie (une vague qui court d'un pli à l'autre)
    if (KP.plis && !calme) {
      for (let i = 0; i < KP.plis.length; i++) {
        const el = KP.plis[i], x = +el.dataset.x, c = +el.dataset.c, k = +el.dataset.i;
        const loin = c < 0 ? (5 - k) / 5 : (k + 1) / 5;                  // 1 tout à l'extérieur, 0,2 près du tablier
        const a = -c * (KP.fl * 14 + KP.E * 3) * loin + Math.sin(t / 230 + k * 0.8 + (c > 0 ? 2 : 0)) * 4.5 * KP.E * (.4 + loin) - KP.th * .25 * loin;
        const tr = `rotate(${a.toFixed(1)} ${x} 402)`;
        if (KP.pc[i] !== tr) { KP.pc[i] = tr; el.setAttribute('transform', tr); }
      }
    }
    const sx = 1 + KP.fl * 0.2 + st * 0.1, sy = (1 - KP.fl * 0.1 + KP.lv) * (1 - 0.3 * st);
    const jupe = `translate(200 402) skewX(${(-KP.th).toFixed(2)}) scale(${sx.toFixed(3)} ${sy.toFixed(3)}) translate(-200 -402)`;
    const spo = `translate(${(Math.tan(-KP.th * Math.PI / 180) * 8).toFixed(2)} 0) rotate(${KP.sp.toFixed(2)} 200 413)`;
    const dos = G.tback.getAttribute('display') === 'inline', cle = jupe + spo + dos;
    if (cle === KP.cle) return;
    KP.cle = cle;
    g.querySelector('.kilt-swing').setAttribute('transform', jupe);
    const spoEl = g.querySelector('.kilt-sporran');                  // plus de sporran depuis le 10 décembre : le calcul reste, sans effet
    if (spoEl) spoEl.setAttribute('transform', spo);
    if (dos !== KP.dos) { KP.dos = dos; g.querySelectorAll('.kilt-avant').forEach(e => e.setAttribute('display', dos ? 'none' : 'inline')); }
  }
  requestAnimationFrame(kiltPhysique);

  // Habille un dessin (le vrai, ou une copie pour le boîtier et les aperçus). id null : sweat de base, sans variables.
  const NOIR = { l: '#2a2e37', m: '#15171c', d: '#0b0c0f' }, NOIR_PANT = ['#1a1c22', '#0b0c0f', '#050506'];
  function habiller(svg, id, artiste, basId) {
    const t = (id && TENUES[id]) || {};
    svg.querySelectorAll('[data-bas]').forEach(g => g.setAttribute('display', id && g.dataset.bas === basId ? 'inline' : 'none'));
    svg.querySelectorAll('[data-tenue]').forEach(g => g.setAttribute('display', g.dataset.tenue === id ? 'inline' : 'none'));
    for (const [k, get] of Object.entries(CACHES)) { const e = get(svg); if (e) e.setAttribute('display', (t.cache || []).includes(k) ? 'none' : 'inline'); }
    const st = svg.style, v = t.vars || (id ? NOIR : {}), p = t.pants || (id ? NOIR_PANT : null);
    for (const k of ['l', 'm', 'd']) v[k] ? st.setProperty('--bx-' + k, v[k]) : st.removeProperty('--bx-' + k);
    ['p1', 'p2', 'p3', 'c1', 'c2'].forEach((k, i) => { const c = p && p[[0, 1, 2, 0, 1][i]]; c ? st.setProperty('--bx-' + k, c) : st.removeProperty('--bx-' + k); });
    const txt = svg.querySelector('#bxm-merch');
    if (txt) {
      const a = (artiste || 'ARTISTE').slice(0, 16);
      if (txt.textContent !== a) txt.textContent = a;
      if (a.length > 8) txt.setAttribute('textLength', '104'); else txt.removeAttribute('textLength');
      txt.setAttribute('lengthAdjust', 'spacingAndGlyphs');
    }
    if (!svg.getAttribute('style')) svg.removeAttribute('style');
  }

  // Aperçu d'une tenue, en image (les identifiants du dessin restent à l'intérieur de l'image : aucun conflit avec le vrai Phospho).
  // forme : 'phospho' (lui, debout), 'cintre' (les habits seuls, sans tête ni mains ni chaussures).
  // Ses habits dans la couleur du dashboard, même quand le mode Valorant est affiché (aperçus, images du boîtier).
  function habits() {
    const base = { l: '#4fc486', m: '#1d7347', d: '#0a2e1c', s: '#2bff88', g: '#03140b' };
    const id = (document.body.dataset || {}).couleur || 'vert';
    if (id === 'vert') return base;
    const e = document.createElement('i');
    e.className = 'pal-' + id; e.hidden = true;
    document.body.append(e);
    const cs = getComputedStyle(e), lu = { l: 'ml', m: 'mm', d: 'md', s: 'sig', g: 'mg' };
    for (const k in lu) base[k] = cs.getPropertyValue('--p-' + lu[k]).trim() || base[k];
    e.remove();
    return base;
  }
  const pristineTenue = SVGEL.cloneNode(true);
  const apercus = {};
  function apercu(id, forme, basId) {
    const grn = getComputedStyle(document.body).getPropertyValue('--grn').trim() || '#2bff88';
    const h = habits();
    const cle = [id, forme || 'phospho', grn, h.l, dress.artiste, basId || ''].join('|');
    if (apercus[cle]) return apercus[cle];
    const s = pristineTenue.cloneNode(true);
    s.querySelectorAll('[data-face]').forEach(g => { if (g.dataset.face !== 'neutre') g.remove(); else g.setAttribute('display', 'inline'); });
    s.querySelectorAll('[data-hood]').forEach(g => g.setAttribute('display', g.dataset.hood === 'down' ? 'inline' : 'none'));
    s.querySelector('#bxm-antwrap').removeAttribute('transform');
    ['bxm-glasses', 'bxm-blush', 'bxm-stool', 'bxm-back', 'bxm-tback', 'bxm-wave', 'bxm-steam', 'bxm-mug', 'bxm-yoyo', 'bxm-book', 'bxm-console', 'bxm-thm']
      .forEach(i => { const e = s.querySelector('#' + i); if (e) e.remove(); });
    habiller(s, id, dress.artiste, basId);
    let vb = '-10 -30 420 540';
    if (forme === 'cintre') {
      const tete = TENUES[id] && TENUES[id].tete && !TENUES[id].torse && !TENUES[id].vars;
      if (tete) {                                                       // un chapeau seul : on ne garde que lui
        const keep = [...s.querySelectorAll(`#bxm-head > [data-tenue="${id}"]`)], defs = s.querySelector('defs');
        [...s.children].forEach(c => { if (c !== defs) c.remove(); });
        keep.forEach(k => s.append(k));
        vb = id === 'couronne' ? '86 -14 168 84' : '40 -110 320 200';
      } else {
        const head = s.querySelector('#bxm-head'); if (head) head.remove();
        s.querySelectorAll('#bxm-shoel, #bxm-shoer, #bxm-shadow').forEach(e => e.remove());
        s.querySelectorAll('#bxm-forel > ellipse, #bxm-forel > circle, #bxm-forer > ellipse, #bxm-forer > circle').forEach(e => e.remove());
        [...s.querySelectorAll('ellipse')].filter(e => e.getAttribute('cy') === '490' || e.getAttribute('cy') === '280').forEach(e => e.remove());
        vb = '60 240 280 260';
      }
    }
    s.setAttribute('viewBox', vb);
    const css = `svg{--bx-l:${h.l};--bx-m:${h.m};--bx-d:${h.d};--bx-s:${grn};--bx-g:${h.g}}`;
    const txt = new XMLSerializer().serializeToString(s).replace('>', `><style>${css}</style>`);
    return (apercus[cle] = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(txt));
  }

  // ── La tenue portée ── vient du serveur. En Valorant : rien (tenue rouge de match).
  const dress = { id: 'sweat', bas: 'pantalon', vue: null, artiste: '', montre: null, annonces: new Set() };
  const enValo = () => document.body.classList.contains('valo');
  // En partie : valState vient du script du tableau (GET /api/valorant, quelques secondes entre deux lectures)
  const enMatch = () => { try { const s = ((typeof valState !== 'undefined' && valState) || {}).live || {}; return s.state === 'PREGAME' || s.state === 'INGAME'; } catch (_) { return false; } };
  const parHedi = () => !!(dress.vue && dress.vue.tenue && dress.vue.tenue.par === 'hedi');
  function appliquer() {
    const id = enMatch() && !parHedi() ? null : dress.id, cle = id + '|' + dress.bas;
    if (cle === dress.montre) return;
    dress.montre = cle;
    habiller(SVGEL, id, dress.artiste, dress.bas);
    window.dispatchEvent(new CustomEvent('phospho:tenue', { detail: { id } }));
  }
  new MutationObserver(appliquer).observe(document.body, { attributes: true, attributeFilter: ['class'] });
  setInterval(appliquer, 2000);                                         // début et fin de match
  function recevoir(v) {
    if (!v || !v.tenue || !TENUES[v.tenue.id]) return;
    const avant = dress.id;
    dress.vue = v; dress.id = v.tenue.id; dress.bas = (v.bas && v.bas.id) || 'pantalon';
    if (v.artiste !== dress.artiste) { dress.artiste = v.artiste || ''; dress.montre = undefined; }
    appliquer();
    if (avant !== dress.id && !enMatch() && dress.vue.tenue.par === 'phospho' && !(v.annonce && v.annonce.id === dress.id)) react('fier', 'frime', 2400, 3);
    window.dispatchEvent(new CustomEvent('phospho:dressing', { detail: v }));
    annoncer();
  }
  // Une tenue neuve : il l'annonce au calme (pas en partie, pas pendant le thérémine), une seule fois
  function annoncer() {
    const a = dress.vue && dress.vue.annonce;
    if (!a || dress.annonces.has(a.id) || enMatch() || (window.theremine && window.theremine.on) || document.hidden) return;
    dress.annonces.add(a.id);
    react('kiffe', 'presente', 4000, 4);
    window.phospho.dire(a.texte, 9000);
    envoyer({ dit: a.id });
  }
  async function rafraichir() {
    try { const r = await fetch('/api/phospho/dressing', { cache: 'no-store' }); if (r.ok) recevoir(await r.json()); } catch (_) {}
    return dress.vue;
  }
  async function envoyer(corps) {
    try {
      const r = await fetch('/api/phospho/dressing', { method: 'POST', body: JSON.stringify(corps), headers: { 'Content-Type': 'application/json' } });
      if (r.ok) { recevoir(await r.json()); return true; }
    } catch (_) {}
    return false;
  }
  setTimeout(rafraichir, 1500);
  setInterval(rafraichir, 60000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) annoncer(); });

  // defineProperty, pas Object.assign : Object.assign copierait la valeur des get une fois pour toutes
  Object.defineProperty(window.phospho, 'tenue', { get: () => dress.id });
  Object.defineProperty(window.phospho, 'dressing', { get: () => dress.vue });
  Object.defineProperty(window.phospho, 'bas', { get: () => dress.bas });
  Object.assign(window.phospho, {
    tenues: ids, apercu, rafraichir,
    porter: id => envoyer({ tenue: id == null ? null : id }),            // null : il choisit lui-même
    kilts: ['pantalon', ...Object.keys(KILTS)],
    porterBas: id => envoyer({ bas: id == null ? null : id }),          // le pantalon ou un kilt ; null : il choisit lui-même
    essayerBas: id => { dress.bas = id; dress.montre = undefined; appliquer(); return dress.bas; },
    essayer: id => { if (TENUES[id]) { dress.id = id; dress.montre = undefined; appliquer(); } return dress.id; },   // à la main, sans le serveur
  });
