(() => {
  const root = document.getElementById('chambre');
  if (!root) return;
  const $ = id => document.getElementById(id);
  const world = $('ch-world'), par = $('ch-par'), linesEl = $('ch-lines'), inv = $('ch-inv'), invBtn = $('ch-inv-btn');
  const MOIS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];
  const SPINES_MAX = 9;                         // tranches visibles sur l'étagère, en plus de la pochette du mois
  const NONE = 'Pas encore gagné';
  let open = false, sel = null, timer = 0, dataTimer = 0, lyrKey = null, artTheme = null;

  // ── Regard : la vue est fixe, droit devant ──
  const stop = () => {};

  // ── Décoration : un intérieur élégant et chaleureux ──
  // Bois à lattes, tissus, plantes, lampes douces. Tout reste dans la couleur du thème (nuances --t1 à --t8).
  // Les meubles sont des boîtes en 3D (face avant, dessus, deux côtés) ; les plantes sont deux plans croisés
  // dessinés en SVG, ce qui leur donne du volume quand on les voit de biais.
  const WOOD = 'repeating-linear-gradient(90deg,var(--t3) 0 16px,var(--t2) 16px 18px,var(--t3) 18px 30px,var(--t4) 30px 31px)';
  const WOODH = 'repeating-linear-gradient(0deg,var(--t3) 0 9px,var(--t2) 9px 10px)';
  const FABRIC = c => `repeating-linear-gradient(0deg,transparent 0 3px,rgba(0,0,0,.12) 3px 4px),${c}`;
  let host = world;                                   // où ranger les éléments : la pièce, ou un groupe qu'on fait pivoter
  const mk = (css, cls) => { const e = document.createElement('div'); e.className = cls || 'ch-bx'; e.setAttribute('aria-hidden', 'true'); Object.assign(e.style, css); host.append(e); return e; };
  function box(left, w, h, d, zf, y, top, front, side) {
    const Y = typeof y === 'number' ? y + 'px' : y, Yh = `calc(${Y} + ${h}px)`;
    side = side || 'var(--t2)';
    mk({ left, bottom: Y, width: d + 'px', height: h + 'px', transformOrigin: 'left center', transform: `translateZ(${zf}px) rotateY(90deg)`, background: side });
    mk({ left: `calc(${left} + ${w - d}px)`, bottom: Y, width: d + 'px', height: h + 'px', transformOrigin: 'right center', transform: `translateZ(${zf}px) rotateY(-90deg)`, background: side });
    mk({ left, bottom: Yh, width: w + 'px', height: d + 'px', transformOrigin: 'center bottom', transform: `translateZ(${zf}px) rotateX(90deg)`, background: top || 'var(--t4)' });
    return mk({ left, bottom: Y, width: w + 'px', height: h + 'px', transform: `translateZ(${zf}px)`, background: front || 'var(--t3)' });
  }
  // Plan vertical libre (face avant d'un objet plat : abat-jour, plante, flamme)
  const flat = (left, y, w, h, z, html, extra) => mk(Object.assign({ left, bottom: typeof y === 'number' ? y + 'px' : y, width: w + 'px', height: h + 'px', transform: `translateZ(${z}px)` }, extra || {}), 'ch-flat').innerHTML = html;
  // Plante : deux plans croisés avec le même dessin
  function plant(left, y, w, h, z, svg) {
    flat(left, y, w, h, z, svg);
    flat(left, y, w, h, z, svg, { transform: `translateZ(${z}px) rotateY(90deg)` });
  }

  // ── Dessins de plantes en SVG (graine fixe : toujours les mêmes feuilles) ──
  let ps = 11;
  const pr = () => { ps = (ps * 16807) % 2147483647; return ps / 2147483647; };
  const F = c => `style="fill:var(${c})"`, S = (c, w) => `style="fill:none;stroke:var(${c});stroke-width:${w};stroke-linecap:round"`;
  const leaf = (x, y, len, wid, ang, c, vein) => {
    const p = `M0 0 C ${wid} ${-len * .25} ${wid * .8} ${-len * .8} 0 ${-len} C ${-wid * .8} ${-len * .8} ${-wid} ${-len * .25} 0 0 Z`;
    let cuts = '';
    if (vein === 'monstera') for (let k = 1; k < 5; k++) { const t = -len * k / 5.2; cuts += `<path d="M0 ${t} L ${wid * .75} ${t - len * .12}" ${S('--t2', 2.2)}/><path d="M0 ${t} L ${-wid * .75} ${t - len * .12}" ${S('--t2', 2.2)}/>`; }
    return `<g transform="translate(${x} ${y}) rotate(${ang})"><path d="${p}" ${F(c)}/><path d="M0 0 L0 ${-len * .95}" ${S('--t3', 1.2)}/>${cuts}</g>`;
  };
  const pot = (cx, top, w, h) => `<path d="M${cx - w / 2} ${top} L${cx + w / 2} ${top} L${cx + w * .38} ${top + h} L${cx - w * .38} ${top + h} Z" ${F('--t3')}/><rect x="${cx - w / 2 - 2}" y="${top - 4}" width="${w + 4}" height="6" ${F('--t4')}/><path d="M${cx - w / 2 + 4} ${top + h * .45} L${cx + w / 2 - 4} ${top + h * .45}" ${S('--t2', 2)}/>`;
  function svgPlant(kind) {
    let g = '';
    if (kind === 'monstera') {
      for (let k = 0; k < 9; k++) {
        const a = -70 + k * 17 + (pr() - .5) * 10, L = 60 + pr() * 40, sx = 100 + Math.sin(a * Math.PI / 180) * L * .9, sy = 190 - Math.cos(a * Math.PI / 180) * L * .9;
        g += `<path d="M100 190 Q ${100 + (sx - 100) * .3} ${170} ${sx} ${sy}" ${S('--t4', 2.5)}/>`;
        g += leaf(sx, sy, 46 + pr() * 22, 30 + pr() * 10, a + (pr() - .5) * 30, k % 3 ? '--t5' : '--t6', 'monstera');
      }
      return `<svg viewBox="0 0 200 250" width="100%" height="100%">${g}${pot(100, 186, 70, 60)}</svg>`;
    }
    if (kind === 'fiddle') {
      g += `<path d="M100 236 C 96 180 106 120 100 30" ${S('--t3', 5)}/>`;
      for (let k = 0; k < 15; k++) { const y = 210 - k * 12, side = k % 2 ? 1 : -1; g += leaf(100 + side * 4, y, 30 + pr() * 12, 18 + pr() * 6, side * (35 + pr() * 30), k % 4 ? '--t5' : '--t6'); }
      return `<svg viewBox="0 0 200 300" width="100%" height="100%">${g}${pot(100, 232, 60, 64)}</svg>`;
    }
    if (kind === 'snake') {
      for (let k = 0; k < 7; k++) { const x = 70 + k * 10 + (pr() - .5) * 6, hh = 70 + pr() * 60, lean = (k - 3) * 4; g += `<path d="M${x - 6} 150 Q ${x + lean} ${150 - hh * .6} ${x + lean * 1.6} ${150 - hh} Q ${x + lean + 2} ${150 - hh * .5} ${x + 6} 150 Z" ${F(k % 2 ? '--t5' : '--t4')}/><path d="M${x} 148 L${x + lean * 1.4} ${150 - hh * .9}" ${S('--t6', 1)}/>`; }
      return `<svg viewBox="0 0 200 210" width="100%" height="100%">${g}${pot(105, 148, 64, 56)}</svg>`;
    }
    if (kind === 'hanging') {
      g += `<path d="M100 0 L70 60 M100 0 L130 60 M100 0 L100 60" ${S('--t4', 1.4)}/><path d="M64 60 L136 60 Q 132 98 100 100 Q 68 98 64 60 Z" ${F('--t3')}/>`;
      for (let k = 0; k < 9; k++) {
        const x0 = 70 + k * 7.5, L = 60 + pr() * 130, sway = (pr() - .5) * 40;
        g += `<path d="M${x0} 64 C ${x0 - 10} ${80} ${x0 + sway} ${64 + L * .6} ${x0 + sway * .7} ${64 + L}" ${S('--t4', 2)}/>`;
        for (let t = 14; t < L; t += 13) { const yy = 64 + t, xx = x0 + sway * .7 * (t / L) ** 1.4; g += leaf(xx, yy, 11, 6, (t / 13) % 2 ? 140 : -140, t % 26 ? '--t5' : '--t6'); }
      }
      for (let k = 0; k < 6; k++) g += leaf(78 + k * 9, 64, 18, 9, -60 + k * 24, '--t5');
      return `<svg viewBox="0 0 200 270" width="100%" height="100%">${g}</svg>`;
    }
    // petite plante ronde
    for (let k = 0; k < 11; k++) g += leaf(50, 62, 22 + pr() * 10, 11, -80 + k * 16, k % 3 ? '--t5' : '--t6');
    return `<svg viewBox="0 0 100 100" width="100%" height="100%">${g}${pot(50, 60, 40, 36)}</svg>`;
  }

  // ── Lit : sommier en bois, matelas, couette pliée, plaid rayé, oreillers, tête de lit à lattes ──
  box('34px', 256, 190, 16, -676, 0, 'var(--t4)', WOOD, 'var(--t2)');
  box('34px', 256, 34, 450, -226, 0, 'var(--t4)', WOOD, WOODH);
  box('40px', 244, 26, 440, -232, 34, 'var(--t5)', 'var(--t4)', 'var(--t4)');
  box('38px', 248, 16, 300, -232, 60, FABRIC('var(--t5)'), FABRIC('var(--t5)'), FABRIC('var(--t4)'));
  box('38px', 248, 8, 46, -520, 76, 'var(--t6)', 'var(--t6)', 'var(--t5)');
  box('36px', 252, 5, 96, -230, 76, 'repeating-linear-gradient(90deg,var(--t3) 0 14px,var(--t6) 14px 18px,var(--t3) 18px 32px)', 'var(--t3)', 'var(--t3)');
  box('52px', 104, 26, 54, -600, 60, 'var(--t7)', 'var(--t6)', 'var(--t5)');
  box('170px', 104, 26, 54, -600, 60, 'var(--t7)', 'var(--t6)', 'var(--t5)');
  box('92px', 70, 22, 40, -560, 60, 'var(--t6)', FABRIC('var(--t4)'), 'var(--t4)');
  // Repères du lit (11 décembre), invisibles : Phospho s'y couche après le générique de bonne nuit (ui/phospho/lit.js).
  // litTete : posé sur l'oreiller de gauche, de la largeur de sa tête (à côté de sa peluche) ;
  // litCouette : le haut du revers de la couette, ce qui est plus bas que lui à l'écran est sous la couette.
  // window.chambre.lit() lit leur place à l'écran (ouverture.js).
  const litRepere = (left, y, w, z) => mk({ left, bottom: y + 'px', width: w + 'px', height: '1px', transform: `translateZ(${z}px)`, visibility: 'hidden' }, 'ch-flat ch-litrep');
  const litTete = litRepere('32px', 86, 138, -627), litCouette = litRepere('38px', 84, 248, -566);
  // ── Table de chevet en bois et lampe à abat-jour ──
  box('310px', 86, 68, 74, -594, 0, 'var(--t4)', `linear-gradient(transparent 0 30px,var(--t2) 30px 32px,transparent 32px),${WOOD}`, WOODH);
  box('338px', 30, 26, 30, -616, 68, 'var(--t4)', 'var(--t3)');
  flat('322px', 94, 66, 42, -604, `<svg viewBox="0 0 66 42" width="100%" height="100%"><path d="M14 0 H52 L64 42 H2 Z" style="fill:var(--t7)"/><path d="M2 40 H64" style="stroke:var(--t8);stroke-width:3"/></svg>`, { filter: 'drop-shadow(0 0 16px rgba(var(--sr),.8))' });
  // ── Buffet bas contre la fenêtre : portes à lattes, platine, vase, plantes ──
  box('calc(50% - 270px)', 540, 84, 74, -626, 0, 'var(--t4)', `linear-gradient(90deg,transparent 0 33%,var(--t1) 33% calc(33% + 3px),transparent calc(33% + 3px) 66%,var(--t1) 66% calc(66% + 3px),transparent calc(66% + 3px)),repeating-linear-gradient(90deg,var(--t3) 0 8px,var(--t2) 8px 10px)`, WOODH);
  box('calc(50% - 250px)', 110, 12, 60, -634, 84, 'var(--t3)', 'var(--t2)');
  mk({ left: 'calc(50% - 236px)', bottom: '96px', width: '56px', height: '56px', borderRadius: '50%', background: 'radial-gradient(circle,var(--t7) 0 4px,transparent 4px),conic-gradient(transparent 0 30deg,rgba(var(--sr),.5) 42deg,transparent 54deg 210deg,rgba(var(--sr),.35) 222deg,transparent 234deg),radial-gradient(circle,var(--t1) 0 9px,var(--t2) 9px 10px,var(--t1) 10px 16px,var(--t2) 16px 17px,var(--t1) 17px)', transformOrigin: 'center bottom', transform: 'translateZ(-640px) rotateX(90deg)' }, 'ch-flat ch-disc');
  box('calc(50% - 168px)', 6, 30, 6, -660, 96, 'var(--t5)', 'var(--t5)');
  flat('calc(50% + 60px)', 84, 70, 92, -650, svgPlant('snake'));
  flat('calc(50% + 160px)', 84, 34, 70, -650, `<svg viewBox="0 0 34 70" width="100%" height="100%"><path d="M10 70 Q0 40 12 26 L14 6 H20 L22 26 Q34 40 24 70 Z" style="fill:var(--t4)"/><path d="M17 8 Q10 -20 2 -30 M17 8 Q24 -16 32 -26" style="fill:none;stroke:var(--t5);stroke-width:2"/></svg>`);
  // ── Aquarium sur le buffet : un poisson par artiste du mois, plus gros quand l'artiste est très écouté ──
  const TANK_W = 176, TANK_H = 104;
  const tank = box('calc(50% - 128px)', TANK_W, TANK_H, 50, -640, 84, 'rgba(var(--sr),.12)', 'rgba(var(--sr),.06)', 'rgba(var(--sr),.05)');
  tank.classList.add('ch-tank', 'ch-ghost'); tank.dataset.k = 'aquarium'; tank.removeAttribute('aria-hidden');
  tank.title = 'Un poisson par artiste du mois.';
  tank.innerHTML = '<div class="ch-water"></div><div class="ch-fishes" id="ch-fishes"></div><div class="ch-sand"></div>';
  // ── Table basse sur le tapis : plateau, pieds, livres, tasse, petite plante ──
  box('calc(50% - 140px)', 280, 10, 140, -300, 34, 'var(--t4)', 'var(--t3)');
  for (const [lx, lz] of [[-132, -308], [124, -308], [-132, -428], [124, -428]]) box(`calc(50% + ${lx}px)`, 8, 34, 8, lz, 0, 'var(--t2)', 'var(--t2)');
  box('calc(50% - 110px)', 70, 8, 50, -330, 44, 'var(--t6)', 'var(--t5)');
  box('calc(50% - 104px)', 60, 8, 44, -334, 52, 'var(--t3)', 'var(--t4)');
  box('calc(50% + 20px)', 16, 18, 16, -350, 44, 'var(--t6)', 'var(--t5)');
  flat('calc(50% + 60px)', 44, 60, 60, -340, svgPlant('small'));
  // ── Bureau gaming : écrans, clavier RGB, souris, casque, tour PC, fauteuil gaming ──
  // Construit face à nous, puis tout le coin pivote d'un quart de tour : bureau de profil, écrans tournés vers la pièce,
  // dos des écrans vers la cheminée, fauteuil devant les écrans.
  const gaming = document.createElement('div');
  gaming.setAttribute('aria-hidden', 'true');
  Object.assign(gaming.style, { position: 'absolute', inset: '0', transformStyle: 'preserve-3d', pointerEvents: 'none', transformOrigin: 'calc(100% - 450px) 100% -250px', transform: 'translateX(110px) rotateY(-90deg)' });
  world.append(gaming);
  host = gaming;
  const D = 'calc(100% - 580px)', at = px => `calc(100% - ${580 - px}px)`;
  // fauteuil gaming devant les écrans (côté pièce une fois le coin tourné), dossier vers la pièce, assise vers le bureau
  mk({ left: at(70), bottom: '0', width: '120px', height: '120px', transformOrigin: 'center bottom', transform: 'translateZ(-40px) rotateX(90deg)', background: 'linear-gradient(var(--t2),var(--t2)) center/120px 10px no-repeat,linear-gradient(var(--t2),var(--t2)) center/10px 120px no-repeat' }, 'ch-flat');
  box(at(126), 8, 46, 8, -96, 0, 'var(--t3)', 'var(--t3)');
  box(at(76), 108, 16, 96, -50, 46, FABRIC('var(--t4)'), 'var(--t3)', 'var(--t2)');
  box(at(80), 100, 170, 20, -36, 56, 'var(--t3)', 'linear-gradient(90deg,var(--t3) 0 26%,var(--t6) 26% 33%,var(--t3) 33% 67%,var(--t6) 67% 74%,var(--t3) 74%),' + FABRIC('var(--t3)'), 'var(--t2)');
  box(at(100), 60, 26, 14, -40, 190, 'var(--t4)', FABRIC('var(--t4)'), 'var(--t3)');
  box(at(66), 12, 8, 60, -60, 92, 'var(--t3)', 'var(--t2)'); box(at(182), 12, 8, 60, -60, 92, 'var(--t3)', 'var(--t2)');
  // bureau : plateau, deux montants, ruban LED dessous (il pulse avec les autres)
  box(D, 260, 8, 92, -148, 74, 'var(--t2)', 'var(--t3)');
  box(D, 10, 74, 92, -148, 0, 'var(--t2)', 'var(--t3)'); box(at(250), 10, 74, 92, -148, 0, 'var(--t2)', 'var(--t3)');
  mk({ left: at(10), bottom: '71px', width: '240px', height: '3px', transform: 'translateZ(-150px)' }, 'ch-led');
  // écran principal : pied, dalle et image de jeu
  box(at(112), 40, 4, 26, -210, 82, 'var(--t3)', 'var(--t3)'); box(at(128), 8, 26, 6, -220, 82, 'var(--t3)', 'var(--t3)');
  const scr = box(at(60), 140, 80, 6, -216, 98, 'var(--t2)', 'var(--t1)', 'var(--t2)');
  scr.style.boxShadow = '0 0 26px rgba(var(--sr),.45)';
  scr.innerHTML = `<svg viewBox="0 0 140 80" width="100%" height="100%" style="display:block"><rect x="3" y="3" width="134" height="74" style="fill:var(--t2)"/><path d="M3 52 L30 40 L52 48 L80 30 L110 44 L137 36 V77 H3 Z" style="fill:var(--t3)"/><path d="M3 62 L40 56 L70 64 L100 54 L137 60 V77 H3 Z" style="fill:var(--t4)"/><path d="M70 34 V40 M70 44 V50 M64 42 H68 M72 42 H76" style="stroke:var(--t8);stroke-width:1.4"/><rect x="8" y="8" width="22" height="16" style="fill:var(--t1);stroke:var(--t5);stroke-width:1"/><rect x="58" y="6" width="24" height="6" style="fill:var(--t1)"/><text x="70" y="11" text-anchor="middle" style="font:bold 5px monospace;fill:var(--t8)">7 · 5</text><rect x="104" y="66" width="30" height="5" style="fill:var(--t1)"/><rect x="104" y="66" width="22" height="5" style="fill:var(--t6)"/></svg>`;
  // écran vertical à gauche
  box(at(18), 46, 84, 6, -226, 90, 'var(--t2)', 'linear-gradient(var(--t2),var(--t1))', 'var(--t2)').style.boxShadow = '0 0 16px rgba(var(--sr),.3)';
  // clavier RGB, tapis et souris
  box(at(70), 96, 4, 28, -156, 82, 'repeating-linear-gradient(90deg,transparent 0 6px,rgba(0,0,0,.35) 6px 7px),linear-gradient(90deg,var(--t5),var(--t7),var(--t8),var(--t7),var(--t5))', 'var(--t2)');
  box(at(178), 56, 1, 40, -152, 82, 'var(--t1)', 'var(--t1)');
  box(at(198), 12, 5, 18, -164, 83, 'linear-gradient(var(--t6),var(--t4))', 'var(--t3)');
  // casque sur son support
  flat(at(214), 82, 40, 56, -220, `<svg viewBox="0 0 40 56" width="100%" height="100%"><rect x="18" y="20" width="4" height="36" style="fill:var(--t3)"/><rect x="10" y="52" width="20" height="4" style="fill:var(--t3)"/><path d="M6 26 Q6 4 20 4 Q34 4 34 26" style="fill:none;stroke:var(--t5);stroke-width:4"/><rect x="2" y="22" width="9" height="15" rx="3" style="fill:var(--t4)"/><rect x="29" y="22" width="9" height="15" rx="3" style="fill:var(--t4)"/><rect x="3" y="24" width="2" height="11" style="fill:var(--t7)"/></svg>`);
  // tour PC à gauche du bureau (derrière lui une fois le coin tourné) : flanc vitré avec trois ventilateurs allumés
  const FAN = y => `radial-gradient(circle at 50% ${y}%,var(--t1) 0 4px,rgba(var(--sr),.75) 5px 13px,transparent 14px)`;
  box('calc(100% - 660px)', 62, 130, 112, -156, 0, 'var(--t2)', `${FAN(20)},${FAN(50)},${FAN(80)},linear-gradient(var(--t1),var(--t2))`, 'repeating-linear-gradient(0deg,var(--t1) 0 2px,var(--t2) 2px 4px)').style.boxShadow = '0 0 22px rgba(var(--sr),.35)';
  host = world;
  // ── Lampe à lave au centre de la table basse : verre conique, cire qui monte et descend ──
  flat('calc(50% - 30px)', 44, 34, 92, -360, `<div class="ch-lava"><i style="--d:9s;--s:14px;--x:6px"></i><i style="--d:13s;--s:10px;--x:14px;animation-delay:-5s"></i><i style="--d:11s;--s:8px;--x:9px;animation-delay:-8s"></i></div><svg viewBox="0 0 34 92" width="100%" height="100%" style="position:absolute;inset:0"><path d="M9 0 H25 L27 10 H7 Z" style="fill:var(--t4)"/><path d="M4 70 H30 L34 92 H0 Z" style="fill:var(--t4)"/><path d="M6 72 H28" style="stroke:var(--t6);stroke-width:1.5"/></svg>`, { filter: 'drop-shadow(0 0 10px rgba(var(--sr),.6))' });
  // ── Suspension en dôme au-dessus du tapis ──
  mk({ left: 'calc(50% - 1px)', top: '0', width: '2px', height: 'calc(40% - 40px)', background: 'var(--t4)', transform: 'translateZ(-330px)' }, 'ch-flat');
  flat('calc(50% - 70px)', 'calc(60% - 6px)', 140, 52, -330, `<svg viewBox="0 0 140 52" width="100%" height="100%"><path d="M0 50 Q 6 4 70 2 Q 134 4 140 50 Z" style="fill:var(--t4)"/><path d="M8 46 Q 16 10 70 8" style="fill:none;stroke:var(--t6);stroke-width:2"/><rect x="0" y="47" width="140" height="5" style="fill:var(--t3)"/></svg>`);
  const bulb = mk({ left: 'calc(50% - 22px)', bottom: 'calc(60% - 14px)', width: '44px', height: '16px', borderRadius: '50%', background: 'var(--t8)', boxShadow: 'var(--ga)', transform: 'translateZ(-330px)' }, 'ch-flat ch-bulb');
  // ── Lampadaire arc derrière le fauteuil ──
  box('calc(100% - 300px)', 52, 8, 52, -400, 0, 'var(--t4)', 'var(--t3)');
  box('calc(100% - 277px)', 6, 250, 6, -423, 8, 'var(--t4)', 'var(--t4)');
  box('calc(100% - 352px)', 80, 5, 5, -423, 258, 'var(--t4)', 'var(--t4)');
  flat('calc(100% - 380px)', 222, 56, 36, -420, `<svg viewBox="0 0 56 36" width="100%" height="100%"><path d="M0 34 Q 4 2 28 2 Q 52 2 56 34 Z" style="fill:var(--t5)"/><rect x="6" y="31" width="44" height="5" style="fill:var(--t8)"/></svg>`, { filter: 'drop-shadow(0 6px 14px rgba(var(--sr),.8))' });
  // ── Plantes ──
  $('ch-mantel-plant').innerHTML = svgPlant('small');
  plant('calc(100% - 230px)', 0, 160, 240, -640, svgPlant('fiddle'));
  plant('calc(50% + 290px)', 0, 170, 210, -600, svgPlant('monstera'));
  flat('200px', 0, 230, 0, -330, svgPlant('hanging'), { bottom: 'auto', top: '0', height: '54%' });

  // ── Détails (7 décembre) : de petits objets en plus, avec les mêmes outils (box, flat, mk) et les mêmes nuances ──
  // Enceintes colonnes de chaque côté du buffet : aigu en haut, grave au milieu, évent en bas.
  // L'anneau du grave (.ch-spk) ne s'allume qu'en musique et bat avec les basses, comme les autres lumières.
  const SPK = `<svg viewBox="0 0 58 150" width="100%" height="100%" style="display:block"><rect x="3" y="3" width="52" height="144" style="fill:none;stroke:var(--t4);stroke-width:1.5"/><circle cx="29" cy="30" r="10" style="fill:var(--t1);stroke:var(--t5);stroke-width:2"/><circle cx="29" cy="30" r="4" style="fill:var(--t6)"/><circle cx="29" cy="88" r="21" style="fill:var(--t1);stroke:var(--t5);stroke-width:2.5"/><circle cx="29" cy="88" r="13" style="fill:none;stroke:var(--t3);stroke-width:2"/><circle cx="29" cy="88" r="6" style="fill:var(--t4)"/><rect x="19" y="126" width="20" height="6" rx="3" style="fill:var(--t1)"/></svg><div class="ch-lt ch-pulse ch-spk" style="left:8px;top:67px;width:42px;height:42px"></div>`;
  for (const left of ['calc(50% - 344px)', 'calc(50% + 286px)']) box(left, 58, 150, 56, -632, 0, 'var(--t3)', 'var(--t2)', 'var(--t1)').innerHTML = SPK;
  // Bac à disques par terre, à gauche de l'enceinte : les tranches vues du dessus, une pochette à moitié sortie.
  flat('calc(50% - 438px)', 16, 58, 58, -634, `<svg viewBox="0 0 58 58" width="100%" height="100%"><rect x="1" y="1" width="56" height="56" style="fill:var(--t5);stroke:var(--t7);stroke-width:1.5"/><circle cx="29" cy="29" r="17" style="fill:var(--t2)"/><circle cx="29" cy="29" r="5" style="fill:var(--t7)"/><rect x="5" y="5" width="20" height="5" style="fill:var(--t1)"/></svg>`, { transformOrigin: 'center bottom', transform: 'translateZ(-634px) rotateX(-7deg)' });
  box('calc(50% - 446px)', 86, 46, 62, -606, 0, 'repeating-linear-gradient(0deg,var(--t6) 0 2px,var(--t2) 2px 5px,var(--t4) 5px 6px,var(--t1) 6px 9px)', `linear-gradient(var(--t1),var(--t1)) center 12px/30px 7px no-repeat,${WOODH}`, WOODH);
  // Banc au pied du lit : assise en tissu sur quatre pieds, un plaid plié et deux livres dessus.
  for (const [lx, lz] of [[48, -154], [270, -154], [48, -206], [270, -206]]) box(lx + 'px', 6, 30, 6, lz, 0, 'var(--t2)', 'var(--t2)');
  box('44px', 236, 9, 64, -150, 30, FABRIC('var(--t4)'), FABRIC('var(--t3)'), 'var(--t3)');
  box('58px', 92, 12, 50, -157, 39, 'repeating-linear-gradient(90deg,var(--t3) 0 14px,var(--t6) 14px 18px,var(--t3) 18px 32px)', FABRIC('var(--t5)'), FABRIC('var(--t4)'));
  box('184px', 64, 6, 44, -160, 39, 'var(--t6)', 'var(--t5)', 'var(--t4)');
  box('190px', 54, 6, 40, -162, 45, 'var(--t3)', 'var(--t4)', 'var(--t2)');
  // Chaussons au bord du lit.
  box('300px', 13, 6, 26, -330, 0, 'var(--t6)', 'var(--t5)', 'var(--t4)');
  box('319px', 13, 6, 26, -336, 0, 'var(--t6)', 'var(--t5)', 'var(--t4)');
  // Pouf en tissu sur le tapis, devant la table basse.
  box('calc(50% + 176px)', 96, 34, 96, -176, 0, `linear-gradient(var(--t3),var(--t3)) center/100% 2px no-repeat,linear-gradient(var(--t3),var(--t3)) center/2px 100% no-repeat,${FABRIC('var(--t5)')}`, FABRIC('var(--t4)'), FABRIC('var(--t3)')).id = 'ch-pouf';
  // Bûches rangées contre le mur, entre la plante et la cheminée : on voit le bout des bûches.
  box('calc(100% - 66px)', 58, 52, 64, -606, 0, WOODH, 'radial-gradient(circle,var(--t6) 0 1.5px,var(--t4) 1.5px 4px,var(--t2) 4px 5.5px,transparent 6px) 0 0/13px 13px,var(--t1)', WOODH);
  // Guirlande lumineuse dans l'angle, au-dessus du lit : treize ampoules sur un fil qui pend.
  let fy = '';
  for (let k = 0; k < 13; k++) { const u = (k + .5) / 13, x = 600 * u * (1 - u) + 300 * u * u, y = 14 * (1 - u) * (1 - u) + 190 * 2 * u * (1 - u) + 40 * u * u; fy += `<g class="ch-fy" transform="translate(${x.toFixed(1)} ${(y + 5).toFixed(1)})" style="animation-delay:-${(k * 0.83 % 3.1).toFixed(2)}s"><circle r="10" style="fill:rgba(var(--sr),.3)"/><circle r="3.6" style="fill:var(--t8)"/></g>`; }
  flat('0px', 300, 300, 120, -692, `<svg viewBox="0 0 300 120" width="100%" height="100%"><path d="M0 14 Q 300 190 300 40" style="fill:none;stroke:var(--t4);stroke-width:1.5"/>${fy}</svg>`);
  // Peluche de Phospho assise sur l'oreiller.
  flat('204px', 86, 40, 50, -636, `<svg viewBox="0 0 40 50" width="100%" height="100%"><path d="M26 6 L30 2" style="stroke:var(--t6);stroke-width:1.5"/><circle cx="30.5" cy="1.8" r="1.8" style="fill:var(--t8)"/><path d="M9 33 L3 41 M31 33 L37 41" style="fill:none;stroke:var(--t5);stroke-width:5;stroke-linecap:round"/><path d="M11 27 H29 L32 45 H8 Z" style="fill:var(--t5)"/><path d="M17 28 L20 33 L23 28" style="fill:none;stroke:var(--t7);stroke-width:1.2"/><rect x="10" y="43" width="8" height="7" rx="2.5" style="fill:var(--t3)"/><rect x="22" y="43" width="8" height="7" rx="2.5" style="fill:var(--t3)"/><rect x="6" y="5" width="28" height="23" rx="4.5" style="fill:var(--t2);stroke:var(--t7);stroke-width:2"/><rect x="10" y="9" width="20" height="15" rx="2" style="fill:var(--t1)"/><circle cx="15.5" cy="15" r="2.1" style="fill:var(--t8)"/><circle cx="24.5" cy="15" r="2.1" style="fill:var(--t8)"/><path d="M16 19.6 Q20 22.4 24 19.6" style="fill:none;stroke:var(--t8);stroke-width:1.3;stroke-linecap:round"/></svg>`);
  // Sur la table basse : la vapeur de la tasse et une manette.
  flat('calc(50% + 20px)', 62, 16, 30, -358, `<div class="ch-steam"><i style="left:2px"></i><i style="left:7px;animation-delay:-1.2s"></i><i style="left:11px;animation-delay:-2.3s"></i></div>`);
  box('calc(50% + 104px)', 32, 6, 18, -310, 44, 'radial-gradient(circle at 24% 50%,var(--t8) 0 2px,transparent 2.6px),radial-gradient(circle at 76% 50%,var(--t8) 0 2px,transparent 2.6px),var(--t4)', 'var(--t3)', 'var(--t3)');
  // Ce qui dépend de la musique : la classe ch-music fait tourner le disque et allume les haut-parleurs.
  function drawDetails() {
    let on = false;
    try { on = state.music_on === true || (state.music_on == null && (Number(state.level) || 0) > .02); } catch (_) {}
    root.classList.toggle('ch-music', on);
  }

  // ── Vie secrète : ce que Phospho laisse dans la pièce quand Hedi n'est pas là (phospho_vie.py) ──
  // Son carnet appuyé contre les oreillers, le livre de la nuit sur un lutrin au bout du buffet, ses fanzines posés
  // contre les livres de la table basse. Les affiches et le post-it sont sur le mur du fond (dans le HTML).
  // Rien n'est visible avant sa première nuit ; un clic ouvre la lecture. Les dossiers de ses missions (phospho_missions.py) aussi.
  const trace = (k, title, css, html) => { const e = mk(css, 'ch-flat ch-trace ch-ghost'); e.dataset.k = k; e.title = title; e.removeAttribute('aria-hidden'); e.innerHTML = html; return e; };
  trace('carnet', 'Le carnet de Phospho.', { left: '136px', bottom: '60px', width: '56px', height: '71px', transformOrigin: 'center bottom', transform: 'translateZ(-588px) rotateX(16deg)' },
    `<svg viewBox="0 0 44 56" width="100%" height="100%"><rect x="2" y="1" width="40" height="54" rx="2" style="fill:var(--t2);stroke:var(--t7);stroke-width:1.5"/><rect x="2" y="1" width="7" height="54" style="fill:var(--t5)"/><rect x="15" y="10" width="20" height="10" style="fill:var(--t7)"/><path d="M31 1 V24 L34 21 L37 24 V1 Z" style="fill:var(--t8)"/><path d="M15 32 H35 M15 38 H30" style="stroke:var(--t5);stroke-width:1.5"/></svg>`);
  trace('livre', 'Le livre que Phospho a lu.', { left: 'calc(50% + 198px)', bottom: '84px', width: '70px', height: '56px', transform: 'translateZ(-648px)' },
    `<svg viewBox="0 0 60 48" width="100%" height="100%"><path d="M22 48 L30 30 L38 48 Z" style="fill:var(--t3)"/><rect x="14" y="44" width="32" height="4" style="fill:var(--t4)"/><path d="M30 8 C22 3 10 3 3 6 V34 C10 31 22 31 30 36 Z" style="fill:var(--t8)"/><path d="M30 8 C38 3 50 3 57 6 V34 C50 31 38 31 30 36 Z" style="fill:var(--t7)"/><path d="M30 8 V36" style="stroke:var(--t3);stroke-width:1.5"/><path d="M8 12 C14 10 20 10 25 12 M8 18 C14 16 20 16 25 18 M8 24 C14 22 20 22 25 24 M35 12 C40 10 46 10 52 12 M35 18 C40 16 46 16 52 18 M35 24 C40 22 46 22 52 24" style="fill:none;stroke:var(--t3);stroke-width:1.2"/></svg>`);
  trace('dossier', 'Les dossiers de ses missions.', { left: 'calc(50% - 63px)', bottom: '44px', width: '48px', height: '41px', transformOrigin: 'center bottom', transform: 'translateZ(-300px) rotateX(14deg)' },
    `<svg viewBox="0 0 58 50" width="100%" height="100%"><path d="M3 8 Q3 5 6 5 H21 L26 10 H52 Q55 10 55 13 V46 H3 Z" style="fill:var(--t5)"/><path d="M8 7 H48 V30 H8 Z" style="fill:var(--t8)"/><path d="M13 12 H42 M13 16 H36" style="stroke:var(--t4);stroke-width:1.5"/><path d="M1 19 H57 L54 47 Q54 49 52 49 H6 Q4 49 4 47 Z" style="fill:var(--t6);stroke:var(--t3);stroke-width:1"/><rect x="17" y="27" width="24" height="11" style="fill:var(--t2)"/><path d="M21 31 H37 M21 34.5 H32" style="stroke:var(--t7);stroke-width:1.5"/></svg>`);
  trace('fanzine', 'Les fanzines de Phospho.', { left: 'calc(50% - 108px)', bottom: '44px', width: '42px', height: '56px', transformOrigin: 'center bottom', transform: 'translateZ(-322px) rotateX(14deg)' },
    `<svg viewBox="0 0 36 48" width="100%" height="100%"><rect x="5" y="3" width="29" height="43" style="fill:var(--t4)"/><rect x="3" y="2" width="29" height="43" style="fill:var(--t5)"/><rect x="1" y="1" width="29" height="43" style="fill:var(--t8);stroke:var(--t3);stroke-width:1"/><rect x="4" y="5" width="23" height="9" style="fill:var(--t2)"/><path d="M4 19 H27 M4 24 H27 M4 29 H20" style="stroke:var(--t3);stroke-width:2"/><path d="M6 40 L10 33 L14 40 L18 33 L22 40" style="fill:none;stroke:var(--t2);stroke-width:1.6"/><circle cx="1.5" cy="12" r="1" style="fill:var(--t3)"/><circle cx="1.5" cy="32" r="1" style="fill:var(--t3)"/></svg>`);

  // ── Thérémine de Phospho, sur le tapis à gauche de la table basse (phospho_theremine.py) ──
  // Une caisse en bois sur quatre pieds, l'antenne droite de la hauteur à droite, la boucle du volume à gauche.
  // Il en joue sans y toucher. La nuit, il prend des leçons en secret ; un clic et il rejoue la dernière.
  const thg = document.createElement('div');
  thg.className = 'ch-thg';
  world.append(thg);
  host = thg;
  const TX = px => `calc(50% - ${500 - px}px)`;
  const THW = 'repeating-linear-gradient(90deg,var(--t5) 0 16px,var(--t4) 16px 18px,var(--t5) 18px 30px,var(--t6) 30px 31px)';
  for (const [lx, lz] of [[8, -306], [136, -306], [8, -346], [136, -346]]) box(TX(lx), 6, 104, 6, lz, 0, 'var(--t4)', 'var(--t4)', 'var(--t3)');
  box(TX(0), 150, 5, 54, -300, 100, 'var(--t4)', 'var(--t3)', 'var(--t3)');
  const thFront = box(TX(0), 150, 32, 54, -300, 105, 'var(--t6)', `linear-gradient(var(--t7) 0 2px,transparent 2px),${THW}`, 'var(--t4)');
  thFront.innerHTML = `<svg viewBox="0 0 150 32" width="100%" height="100%" style="display:block"><circle cx="20" cy="17" r="7" style="fill:var(--t1);stroke:var(--t8);stroke-width:1.6"/><path d="M20 17 L24 11" style="stroke:var(--t8);stroke-width:1.6"/><circle cx="42" cy="17" r="7" style="fill:var(--t1);stroke:var(--t8);stroke-width:1.6"/><path d="M42 17 L37 12" style="stroke:var(--t8);stroke-width:1.6"/><path d="M64 11 H112 M64 17 H112 M64 23 H112" style="stroke:var(--t1);stroke-width:3;stroke-linecap:round"/><circle cx="132" cy="17" r="3.5" style="fill:var(--t8)"/></svg>`;
  thFront.style.boxShadow = '0 0 22px rgba(var(--sr),.35)';
  box(TX(136), 5, 150, 5, -324, 137, 'var(--t8)', 'var(--t8)', 'var(--t7)');
  flat(TX(127), 281, 23, 23, -326, `<svg viewBox="0 0 23 23" width="100%" height="100%"><circle cx="11.5" cy="11.5" r="8" style="fill:var(--t8)"/></svg>`);
  thg.lastElementChild.classList.add('ch-th-tip');
  flat(TX(-62), 112, 68, 22, -326, `<svg viewBox="0 0 68 22" width="100%" height="100%"><path d="M68 4 H16 Q3 4 3 11 Q3 18 16 18 H68" style="fill:none;stroke:var(--t8);stroke-width:4;stroke-linecap:round"/></svg>`);
  const thz = mk({ left: TX(-66), bottom: '0', width: '226px', height: '310px', transform: 'translateZ(-298px)' }, 'ch-flat ch-thz');
  thz.dataset.k = 'theremine'; thz.removeAttribute('aria-hidden');
  thz.title = 'Le thérémine de Phospho. Clique : il te rejoue sa dernière leçon.';
  host = world;
  // Pupitre à côté : la partition de la dernière leçon. Rien avant la première nuit ; un clic ouvre le cahier.
  trace('lecon', 'Le cahier de leçons de thérémine de Phospho.', { left: TX(196), bottom: '0', width: '86px', height: '206px', transform: 'translateZ(-352px)' },
    `<svg viewBox="0 0 74 178" width="100%" height="100%"><path d="M37 66 V 172 M37 150 L 14 177 M37 150 L 60 177 M37 156 V 177" style="fill:none;stroke:var(--t4);stroke-width:3;stroke-linecap:round"/><path d="M4 62 H 70" style="stroke:var(--t5);stroke-width:4;stroke-linecap:round"/><rect x="5" y="4" width="64" height="58" style="fill:var(--t2);stroke:var(--t5);stroke-width:1.5"/><rect x="10" y="8" width="54" height="52" style="fill:var(--t8)"/><path d="M14 18 H 60 M14 22 H 60 M14 26 H 60 M14 30 H 60 M14 34 H 60" style="stroke:var(--t3);stroke-width:1"/><g style="fill:var(--t1)"><ellipse cx="22" cy="30" rx="3" ry="2.2"/><ellipse cx="32" cy="24" rx="3" ry="2.2"/><ellipse cx="42" cy="28" rx="3" ry="2.2"/><ellipse cx="53" cy="20" rx="3" ry="2.2"/></g><path d="M25 30 V 16 M35 24 V 11 M45 28 V 14 M56 20 V 9" style="stroke:var(--t1);stroke-width:1.2"/><text id="ch-th-n" x="37" y="51" text-anchor="middle" style="font:700 9px 'JetBrains Mono',monospace;letter-spacing:.06em;fill:var(--t1)"></text></svg>`);

