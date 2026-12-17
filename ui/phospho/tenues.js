  // ── Tenues de Phospho (dressing, touche H) ──
  // La garde-robe et le choix du jour viennent du serveur (phospho_dressing.py, GET /api/phospho/dressing, toutes les 60 s).
  // Une tenue = des couleurs (variables posées sur le <svg>, elles passent devant celles de #bonhomme) et des pièces dessinées
  // une seule fois, cachées par défaut (<g data-tenue="id" display="none">). Porter une tenue = changer ces display et ces variables.
  // Places des pièces dans le dessin :
  //   dos   : premier enfant de #bxm-body (derrière les jambes) : la cape ;
  //   torse : juste avant #bxm-tback, dans le haut du corps : il pivote avec lui, et la vue de dos le recouvre pendant le tour ;
  //   tete  : dernier enfant de #bxm-head ;
  //   manches et poignets : copies du bras et de l'avant-bras, glissées juste au-dessus des originaux (ils suivent les gestes).
  // En partie de Valorant (sélection d'agent et match : valState.live.state PREGAME ou INGAME) : sa tenue rouge de match,
  // sauf si c'est Hedi qui a choisi sa tenue : il la garde même en match. Dans le thème Valorant hors match, il garde sa tenue ;
  // toutes ses tenues sont noires (sweat et pantalon noirs sous celles qui n'ont pas de couleurs à elles).
  // La copie vers le boîtier et la page /phospho reprend tout (le style du <svg> et les display partent avec le dessin).
  // Les identifiants doivent rester ceux de phospho_dressing.py (test_phospho_dressing le vérifie).
  const SVGEL = root.querySelector('svg');
  const COL = 'M144 300 Q142 272 172 267 Q200 261 228 267 Q258 272 256 300 Z';           // cache le col et la capuche baissée
  const COU = '<rect x="186" y="262" width="28" height="30" rx="6" fill="url(#bxm-dark)"/>';   // le cou, redessiné par-dessus le col
  // ── La fourrure panthère ── manteau de fausse fourrure noire, mi-cuisse, grand col châle, revers et poignets en fourrure.
  // Rosettes de la couleur du thème (vert, rouge en Valorant), qui luisent un peu. Bords moelleux : de petites bosses arrondies
  // (pas de pointes), et quelques brins de poils au bout des bosses. Tirage fixe : le même dessin à chaque chargement.
  const alea = (n => () => (n = (n * 16807) % 2147483647) / 2147483647)(11);
  const f1 = v => (Math.round(v * 10) / 10).toString();
  // Bord moelleux le long d'une ligne brisée. sens -1 : les bosses vont vers l'extérieur d'un tracé qui tourne dans le sens des aiguilles d'une montre.
  // brins (tableau) : y ajoute un petit poil au bout de certaines bosses.
  function moelleux(pts, pas, amp, sens, brins) {
    let d = '';
    for (let i = 0; i < pts.length - 1; i++) {
      const [x1, y1] = pts[i], [x2, y2] = pts[i + 1], L = Math.hypot(x2 - x1, y2 - y1), n = Math.max(1, Math.round(L / pas));
      const tx = (x2 - x1) / L, ty = (y2 - y1) / L, nx = -ty * sens, ny = tx * sens, seg = L / n;
      for (let k = 0; k < n; k++) {
        const ax = x1 + (x2 - x1) * k / n, ay = y1 + (y2 - y1) * k / n, bx = x1 + (x2 - x1) * (k + 1) / n, by = y1 + (y2 - y1) * (k + 1) / n;
        const a = amp * (.65 + .7 * alea()), mx = (ax + bx) / 2, my = (ay + by) / 2, lean = (alea() - .5) * seg * .5;   // lean : la bosse penche un peu, le long du bord
        d += ` Q ${f1(mx + nx * 2 * a + tx * lean)} ${f1(my + ny * 2 * a + ty * lean)} ${f1(bx)} ${f1(by)}`;
        if (brins && alea() < .55) {
          const l = a * (.25 + .45 * alea()), sx = mx - nx * a * .6, sy = my - ny * a * .6, ex = mx + nx * (a + l) + tx * lean * .6, ey = my + ny * (a + l) + ty * lean * .6;
          brins.push(`M${f1(sx)} ${f1(sy)} Q ${f1(mx + nx * a + tx * lean)} ${f1(my + ny * a + ty * lean)} ${f1(ex)} ${f1(ey)}`);
        }
      }
    }
    return d;
  }
  // Un rond moelleux fermé (les poignets)
  function rond(cx, cy, rx, ry, n, amp, brins) {
    const pts = Array.from({ length: n + 1 }, (_, k) => [cx + rx * Math.cos(2 * Math.PI * k / n), cy + ry * Math.sin(2 * Math.PI * k / n)]);
    return `M${f1(pts[0][0])} ${f1(pts[0][1])}` + moelleux(pts, 1e9, amp, -1, brins) + ' Z';
  }
  const poil = (list, couleur, op, w) => `<path d="${list.join('')}" style="fill:none;stroke:${couleur};stroke-width:${w};stroke-linecap:round" opacity="${op}"/>`;
  const PAN = ['#2a2e37', '#15171c', '#07080a'];
  const FOURRURE = (() => {
    const brinsCol = [], brinsBas = [];
    // Le manteau : un peu évasé, il descend à mi-cuisse ; le bas est caché par la bande de fourrure
    const manteau = 'M150 283 L250 283 Q281 285 288 302 Q292 314 292 336 L300 420 L100 420 L108 336 Q108 314 112 302 Q119 285 150 283 Z';
    // La bande de fourrure du bas
    const bas = 'M99 404' + moelleux([[99, 404], [301, 404]], 9, 2.6, -1) + ' L303 421' + moelleux([[303, 421], [97, 421]], 7.5, 3.6, -1, brinsBas) + ' Z';
    // Le col châle : il fait le tour du cou et descend en deux revers jusqu'à la taille
    const exterieur = [[196, 376], [178, 352], [156, 324], [140, 300], [143, 282], [168, 268], [200, 264], [232, 268], [257, 282], [260, 300], [244, 324], [222, 352], [204, 376]];
    const col = `M196 376${moelleux(exterieur, 8, 4.4, -1, brinsCol)} Q 213 332 224 292 Q 200 281 176 292 Q 187 332 196 376 Z`;
    // Le volume du col : la même forme, un peu plus petite et plus claire, posée dessus (la fourrure gonfle vers l'avant)
    const dessus = `M197 366${moelleux([[197, 366], [182, 346], [162, 322], [150, 302], [153, 288], [172, 277], [200, 274], [228, 277], [247, 288], [250, 302], [238, 322], [218, 346], [203, 366]], 7, 3, -1)} Q 212 330 222 294 Q 200 286 178 294 Q 188 330 197 366 Z`;
    const v = 'M176 292 Q187 332 196 376 L204 376 Q213 332 224 292 Q200 281 176 292 Z';
    return `<path d="${COL}" style="fill:#0b0c0f"/><g filter="url(#bxm-poilu)">
        <path d="${manteau}" fill="url(#bxm-suit)"/>
        <path d="${manteau}" fill="url(#bxm-pan)" filter="url(#bxm-glowp)"/>
        <path d="${manteau}" fill="url(#bxm-lustre)"/>
        <path d="M200 376 L200 406" style="fill:none;stroke:#000;stroke-width:3" opacity=".5"/>
        <path d="M203 378 L203 406" style="fill:none;stroke:#5a6170;stroke-width:1" opacity=".35"/>
        <path d="${bas}" fill="url(#bxm-fou)"/><path d="${bas}" fill="url(#bxm-plis)" transform="translate(0 1)"/><path d="M104 407 Q200 401 296 407" style="fill:none;stroke:#8a93a3;stroke-width:2;stroke-linecap:round" opacity=".3" filter="url(#bxm-blur)"/>
        ${poil(brinsBas, '#6b7280', .3, 1)}
        </g><path d="${v}" fill="url(#bxm-soie)"/>${COU}
        <path d="${col}" fill="#000" opacity=".55" transform="translate(0 7)" filter="url(#bxm-blur)"/><g filter="url(#bxm-poilu)">
        <path d="${col}" fill="url(#bxm-fou)"/>
        <path d="${dessus}" fill="url(#bxm-plis)" opacity=".9"/>
        <path d="M158 326 Q147 302 164 284 M242 326 Q253 302 236 284" style="fill:none;stroke:#000;stroke-width:4;stroke-linecap:round" opacity=".35" filter="url(#bxm-blur)"/>
        <path d="M150 316 Q142 298 150 286 Q170 272 200 270" style="fill:none;stroke:#8a93a3;stroke-width:2;stroke-linecap:round" opacity=".28"/>
        <path d="M176 292 Q187 332 196 376 M224 292 Q213 332 204 376" style="fill:none;stroke:#000;stroke-width:2.5" opacity=".6"/>
        ${poil(brinsCol, '#6b7280', .35, 1.1)}</g>`;
  })();
  // Poignet de fourrure, autour du bas de chaque manche
  const POIGNET_PAN = x => {
    const b = [];
    const d = rond(x + 17, 368, 22, 10.5, 13, 2.8, b);
    return `<path d="${d}" fill="#000" opacity=".5" transform="translate(0 4)" filter="url(#bxm-blur)"/><g filter="url(#bxm-poilu)"><path d="${d}" fill="url(#bxm-fou)"/>
      <path d="M${x} 364 Q${x + 17} 358 ${x + 34} 364" style="fill:none;stroke:#8a93a3;stroke-width:1.6;stroke-linecap:round" opacity=".3"/><path d="${rond(x + 16, 366, 15, 6.5, 11, 2)}" fill="url(#bxm-plis)" opacity=".85"/>${poil(b, '#6b7280', .3, .9)}</g>`;
  };
  // L'écharpe : autour du cou, puis un pan qui descend (long : jusqu'au sol, et elle traîne)
  const echarpe = long => `<path d="M150 288 Q200 312 250 288" style="fill:none;stroke:#15171c;stroke-width:20;stroke-linecap:round"/>
      <path d="M150 288 Q200 312 250 288" style="fill:none;stroke:var(--bx-s);stroke-width:20;stroke-dasharray:5 15" opacity=".75"/>
      <path d="${long ? 'M226 300 Q240 350 232 400 Q224 446 244 474 Q266 492 336 490' : 'M226 300 Q238 336 232 372'}" style="fill:none;stroke:#15171c;stroke-width:17;stroke-linecap:round"/>
      <path d="${long ? 'M226 300 Q240 350 232 400 Q224 446 244 474 Q266 492 336 490' : 'M226 300 Q238 336 232 372'}" style="fill:none;stroke:var(--bx-s);stroke-width:17;stroke-dasharray:5 15" opacity=".75"/>
      <circle cx="226" cy="300" r="11" style="fill:#0b0c0f;stroke:var(--bx-s);stroke-width:2.5"/>
      <path d="${long ? 'M338 482 l 10 -4 M340 490 l 12 0 M338 498 l 10 4' : 'M226 378 l -3 10 M233 380 l 0 11 M240 377 l 3 10'}" style="fill:none;stroke:var(--bx-s);stroke-width:3;stroke-linecap:round"/>`;

  // Toute la garde-robe est noire (demande de Hedi, 9 décembre), avec des touches de la couleur du thème (--bx-s : vert, rouge en Valorant).
  // Les noirs : ceux du dessin (#2a2e37, #15171c, #0b0c0f...). Une tenue sans couleurs à elle prend NOIR (sweat et pantalon).
  const LUEUR = 'style="fill:var(--bx-s)" filter="url(#bxm-glow)"';
  const TRAIT = (w, o) => `style="fill:none;stroke:var(--bx-s);stroke-width:${w};stroke-linecap:round;stroke-linejoin:round" opacity="${o}"`;
  const TENUES = {
    sweat: {
      torse: `<path d="M146 293 Q200 280 254 293" ${TRAIT(2.2, .85)} filter="url(#bxm-glow)"/>
        <path d="M160 344.6 L240 344.6" ${TRAIT(1.6, .7)}/><path d="M128 393 L272 393" ${TRAIT(1.6, .55)}/>` },
    noir: {
      vars: { l: '#23262d', m: '#111318', d: '#050506' }, pants: ['#15171c', '#0b0c0f', '#050506'], cache: ['logo', 'cordons'] },
    pyjama: {
      manche: 'pyj',
      torse: `<path d="${COL}" fill="url(#bxm-suit)"/><path d="${TORSO}" fill="url(#bxm-suit)"/><path d="${TORSO}" fill="url(#bxm-pyj)"/>
        <path d="${HEM}" fill="url(#bxm-suit)"/>${COU}
        <path d="M160 284 Q178 284 200 300 L186 318 Q170 300 156 298 Z M240 284 Q222 284 200 300 L214 318 Q230 300 244 298 Z" style="fill:var(--bx-m);stroke:var(--bx-s);stroke-width:1.5;stroke-opacity:.7"/>
        <path d="M200 300 L200 395" style="fill:none;stroke:#000;stroke-width:2"/>
        ${[318, 342, 366].map(y => `<circle cx="206" cy="${y}" r="3.6" ${LUEUR}/>`).join('')}
        <rect x="148" y="326" width="30" height="24" rx="3" style="fill:var(--bx-m);stroke:var(--bx-s);stroke-width:1.2;stroke-opacity:.6"/>`,
      tete: `<g transform="rotate(-8 200 60)"><path d="M78 62 Q96 -18 196 -8 Q246 -4 236 30 Q232 54 320 60 Z" style="fill:#15171c"/>
        <path d="M78 62 Q96 -18 196 -8 Q246 -4 236 30 Q232 54 320 60 Z" fill="url(#bxm-pyj)"/>
        <path d="M200 -6 Q260 -20 286 34" style="fill:none;stroke:#15171c;stroke-width:20;stroke-linecap:round"/>
        <circle cx="290" cy="44" r="14" ${LUEUR}/><rect x="70" y="50" width="256" height="20" rx="10" style="fill:#23262d"/><path d="M78 60 L318 60" ${TRAIT(1.5, .6)}/></g>` },
    panthere: {
      vars: { l: PAN[0], m: PAN[1], d: PAN[2] }, pants: ['#1a1c22', '#0b0c0f', '#050506'], manche: 'pan', poignet: POIGNET_PAN,
      torse: FOURRURE,
      cache: ['logo'] },
    costume: {
      vars: { l: '#2a2e37', m: '#15171c', d: '#0b0c0f' }, pants: ['#2a2e37', '#15171c', '#0b0c0f'], manche: 'fin', poignet: '#050506',
      torse: `<path d="${COL}" fill="url(#bxm-suit)"/><path d="${TORSO}" fill="url(#bxm-suit)"/><path d="${TORSO}" fill="url(#bxm-fin)"/>
        <path d="${HEM}" fill="url(#bxm-suit)"/>
        <path d="M166 284 L200 346 L234 284 Z" style="fill:#1a1c22"/>
        <path d="M178 284 L200 324 L222 284 Z" style="fill:#050506"/>${COU}
        <path d="M194 286 L206 286 L208 296 L204 322 L200 328 L196 322 L192 296 Z" ${LUEUR}/><rect x="193" y="284" width="14" height="8" rx="3" style="fill:var(--bx-s)"/>
        <circle cx="200" cy="334" r="2.2" ${LUEUR}/><circle cx="200" cy="341" r="2.2" ${LUEUR}/>
        <path d="M166 284 L200 346 M234 284 L200 346" style="fill:none;stroke:#3a3e48;stroke-width:3" opacity=".8"/>
        <path d="M166 284 L156 306 L176 312 Z M234 284 L244 306 L224 312 Z" style="fill:#111318;stroke:#3a3e48;stroke-width:1.5"/>
        <circle cx="200" cy="360" r="4" fill="#050506" style="stroke:var(--bx-s);stroke-width:1.3"/><circle cx="200" cy="378" r="4" fill="#050506" style="stroke:var(--bx-s);stroke-width:1.3"/>
        <path d="M148 326 L176 326" style="fill:none;stroke:#000;stroke-width:2" opacity=".6"/><path d="M152 326 L158 316 L164 326 L170 318 L174 326 Z" ${LUEUR}/>
        <path d="M232 372 L258 372" style="fill:none;stroke:#000;stroke-width:2" opacity=".55"/>`,
      cache: ['logo'] },
    salopette: {
      pants: ['#1a1c22', '#0b0c0f', '#050506'],
      torse: `<path d="M158 288 L176 330 M242 288 L224 330" style="fill:none;stroke:#1a1c22;stroke-width:13;stroke-linecap:round"/>
        <path d="M158 288 L176 330 M242 288 L224 330" ${TRAIT(1.2, .5)} stroke-dasharray="3 3"/>
        <path d="M168 322 L232 322 Q237 322 237 327 L242 395 L158 395 L163 327 Q163 322 168 322 Z" fill="url(#bxm-pants)"/>
        <path d="${HEM}" fill="url(#bxm-pants)"/>
        <path d="M170 328 L230 328 L234 390 L166 390 Z" ${TRAIT(1.2, .45)} stroke-dasharray="3 3"/>
        <circle cx="174" cy="331" r="4.5" ${LUEUR}/><circle cx="226" cy="331" r="4.5" ${LUEUR}/>
        <rect x="186" y="324" width="7" height="20" rx="2" ${LUEUR}/><rect x="188.5" y="314" width="2" height="11" fill="#6d7380"/>
        <rect x="180" y="340" width="40" height="28" rx="3" fill="#000" opacity=".35"/><path d="M180 340 L220 340" ${TRAIT(1.2, .5)}/>`,
      cache: ['logo'] },
    noel: {
      torse: `<path d="${COL}" fill="url(#bxm-suit)"/><path d="${TORSO}" fill="url(#bxm-suit)"/><path d="${HEM}" fill="url(#bxm-suit)"/>${COU}
        <path d="M160 286 Q200 304 240 286" style="fill:none;stroke:#050506;stroke-width:9;stroke-linecap:round"/>
        <g clip-path="url(#bxm-torso)">
          <path d="${Array.from({ length: 19 }, (_, i) => `${i ? 'L' : 'M'}${110 + i * 10} ${i % 2 ? 318 : 326}`).join(' ')}" ${TRAIT(3.5, .95)}/>
          <rect x="108" y="331" width="184" height="6" style="fill:var(--bx-s)" opacity=".35"/>
          <path d="${Array.from({ length: 19 }, (_, i) => `${i ? 'L' : 'M'}${110 + i * 10} ${i % 2 ? 350 : 342}`).join(' ')}" ${TRAIT(3.5, .95)}/>
          <path d="M200 356 L215 386 L185 386 Z" style="fill:none;stroke:var(--bx-s);stroke-width:2.5;stroke-linejoin:round" filter="url(#bxm-glow)"/><circle cx="200" cy="354" r="4" ${LUEUR}/>
          ${[[140, 368], [260, 366], [156, 384], [246, 384], [128, 352], [274, 352]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="2.2" style="fill:var(--bx-s)" opacity=".7"/>`).join('')}
        </g>` },
    merch: {
      cache: ['logo'],
      torse: `<text id="bxm-merch" x="200" y="334" text-anchor="middle" style="font:700 17px 'Oxanium',monospace;fill:var(--bx-s);letter-spacing:.04em" filter="url(#bxm-glow)">ARTISTE</text>
        <text x="200" y="306" text-anchor="middle" style="font:700 9px 'JetBrains Mono',monospace;fill:var(--bx-s);letter-spacing:.3em" opacity=".55">MON ARTISTE DU MOIS</text>` },
    maillot: {
      cache: ['logo'],
      torse: `<path d="${COL}" fill="url(#bxm-suit)"/><path d="${TORSO}" fill="url(#bxm-suit)"/><path d="${HEM}" fill="url(#bxm-suit)"/>${COU}
        <path d="M170 284 L200 314 L230 284" ${TRAIT(5, 1)}/>
        <g clip-path="url(#bxm-torso)" style="fill:var(--bx-s)"><rect x="112" y="296" width="8" height="100"/><rect x="280" y="296" width="8" height="100"/></g>
        <path d="M128 392 L272 392" ${TRAIT(3, .9)}/>
        <text x="200" y="342" text-anchor="middle" style="font:800 19px 'Oxanium',monospace;fill:var(--bx-s);letter-spacing:.12em" filter="url(#bxm-glow)">HEDI</text>
        <text x="200" y="386" text-anchor="middle" style="font:800 38px 'Oxanium',monospace;fill:none;stroke:var(--bx-s);stroke-width:2" filter="url(#bxm-glow)">1</text>` },
    couronne: {
      tete: `<g transform="rotate(-7 170 52)"><path d="M108 52 L102 14 L128 32 L150 2 L170 30 L190 2 L212 32 L238 14 L232 52 Z" style="fill:#15171c;stroke:#3a3e48;stroke-width:2.5;stroke-linejoin:round"/>
        <rect x="106" y="40" width="128" height="12" rx="3" style="fill:#0b0c0f;stroke:#3a3e48;stroke-width:2"/>
        <path d="M108 52 L102 14 L128 32 L150 2 L170 30 L190 2 L212 32 L238 14 L232 52" ${TRAIT(1.3, .55)}/>
        <path d="M112 18 L124 30 M146 10 L154 22" style="fill:none;stroke:#fff;stroke-width:2.5;stroke-linecap:round" opacity=".18"/>
        <g ${LUEUR}><circle cx="150" cy="6" r="5"/><circle cx="190" cy="6" r="5"/><circle cx="170" cy="46" r="4"/><circle cx="134" cy="46" r="3"/><circle cx="206" cy="46" r="3"/></g></g>` },
    echarpe: { torse: echarpe(true) },
    bonnet: {
      tete: `<g transform="rotate(-14 200 30)"><path d="M64 66 Q62 -56 200 -56 Q338 -56 336 66 Z" style="fill:#15171c"/><path d="M64 66 Q62 -56 200 -56 Q338 -56 336 66 Z" fill="url(#bxm-rib)"/>
        <path d="M112 -28 Q200 -60 290 -28" style="fill:none;stroke:#3a3e48;stroke-width:3" opacity=".6"/>
        <rect x="56" y="38" width="288" height="34" rx="14" style="fill:#0b0c0f"/><rect x="56" y="38" width="288" height="34" rx="14" fill="url(#bxm-rib)"/>
        <path d="M70 55 L330 55" ${TRAIT(2, .7)}/>
        <circle cx="200" cy="-66" r="24" style="fill:#23262d"/><circle cx="200" cy="-66" r="24" style="fill:none;stroke:var(--bx-s);stroke-width:2.5" opacity=".8"/></g>` },
    noeud: {
      torse: `<g ${LUEUR}><path d="M200 296 L174 282 Q168 296 174 310 Z"/><path d="M200 296 L226 282 Q232 296 226 310 Z"/><rect x="193" y="289" width="14" height="14" rx="4"/></g>
        <path d="M180 290 L190 296 M220 290 L210 296" style="fill:none;stroke:#000;stroke-width:1.5" opacity=".3"/>` },
    blouse: {
      cache: ['logo'],
      torse: `<path d="${COL}" fill="url(#bxm-suit)"/>
        <path d="M150 284 L250 284 Q280 286 287 302 Q291 314 290 336 L294 438 Q294 446 286 446 L114 446 Q106 446 106 438 L110 336 Q109 314 113 302 Q120 286 150 284 Z" fill="url(#bxm-suit)" style="stroke:#3a3e48;stroke-width:1.5"/>
        <path d="M168 284 L200 330 L232 284 Z" style="fill:#050506"/>${COU}
        <path d="M168 284 L200 330 L232 284 M168 284 L156 310 L184 318 M232 284 L244 310 L216 318" style="fill:none;stroke:#3a3e48;stroke-width:2;stroke-linejoin:round"/>
        <path d="M200 330 L200 446" style="fill:none;stroke:#3a3e48;stroke-width:2"/>
        ${[352, 382, 412].map(y => `<circle cx="206" cy="${y}" r="3.2" ${LUEUR}/>`).join('')}
        <rect x="150" y="304" width="7" height="22" rx="2" ${LUEUR}/><rect x="159" y="308" width="6" height="18" rx="2" style="fill:#6d7380"/><rect x="167" y="302" width="7" height="24" rx="2" ${LUEUR}/>
        <rect x="146" y="318" width="32" height="24" rx="2" style="fill:#15171c;stroke:#3a3e48;stroke-width:1.5"/>
        <rect x="216" y="318" width="44" height="14" rx="2" style="fill:#0b0c0f;stroke:var(--bx-s);stroke-width:1"/><text x="238" y="328" text-anchor="middle" style="font:700 7.5px 'JetBrains Mono',monospace;fill:var(--bx-s);letter-spacing:.06em">PHOSPHO</text>
        <rect x="124" y="404" width="40" height="28" rx="3" style="fill:none;stroke:#3a3e48;stroke-width:1.5"/><rect x="236" y="404" width="40" height="28" rx="3" style="fill:none;stroke:#3a3e48;stroke-width:1.5"/>` },
    cape: {
      dos: `<path d="M138 290 Q200 302 262 290 L338 474 Q200 506 62 474 Z" style="fill:var(--bx-s)" opacity=".45"/>
        <path d="M142 290 Q200 300 258 290 L330 470 Q200 498 70 470 Z" fill="#0b0c0f"/>
        <path d="M150 300 Q160 400 120 470 M250 300 Q240 400 280 470" style="fill:none;stroke:#000;stroke-width:3" opacity=".4"/>`,
      torse: `<path d="M126 296 Q146 282 172 288 L170 302 Q146 300 124 310 Z M274 296 Q254 282 228 288 L230 302 Q254 300 276 310 Z" fill="#0b0c0f"/>
        <path d="M168 296 Q200 310 232 296" style="fill:none;stroke:#6d7380;stroke-width:2.5"/>
        <g ${LUEUR}><circle cx="168" cy="296" r="7"/><circle cx="232" cy="296" r="7"/></g>` },
    echarpe2: { torse: echarpe(false) },
  };
  // ── Fin des tenues

  // ── Le bas : le pantalon ou un kilt ── (phospho_dressing.py : BAS, bas_du_jour). Quatre kilts, même coupe, tartan noir à lignes
  // vertes, rouges, ou vertes et rouges (couleurs fixes : elles ne suivent pas le thème), ou de la
  // couleur du dashboard (kilt-couleur, demande de Hedi, 17 décembre : elle suit les réglages, et le rouge de Valorant). Coupe : plissé sur les côtés et derrière,
  // tablier plat devant avec sa frange, épingle à kilt, sangle et boucle sur le côté (pas de sporran : retiré à la demande de Hedi).
  // Dessous : des bas de kilt noirs montant au genou, revers et jarretières à rubans (les « flashes ») de la couleur du kilt.
  // Le kilt est posé dans le corps, entre les jambes et le haut : le bas du sweat passe par-dessus sa ceinture.
  const KILTS = { 'kilt-vert': ['#2bff88', '#2bff88'], 'kilt-rouge': ['#ff2b3f', '#ff2b3f'], 'kilt-mixte': ['#2bff88', '#ff2b3f'],
                  'kilt-couleur': ['var(--bx-s)', 'var(--bx-s)'] };
  // Le tartan : un vrai motif tissé. Fond noir ; deux larges bandes gris anthracite qui se croisent (là où elles se croisent,
  // le carreau est plus clair) ; une bande sombre étroite ; deux fines lignes jumelles de la première couleur et une ligne
  // de la seconde. Par-dessus, le sergé (fines diagonales du tissage, motif bxm-serge).
  const tartan = (id, [c1, c2]) => `<pattern id="bxm-tt-${id}" width="48" height="48" patternUnits="userSpaceOnUse" patternTransform="translate(104 402) scale(.8)">
      <rect width="48" height="48" fill="#07080a"/>
      <rect y="0" width="48" height="18" fill="#3a3e48" opacity=".42"/><rect x="0" width="18" height="48" fill="#3a3e48" opacity=".42"/>
      <rect y="6" width="48" height="6" fill="#000" opacity=".55"/><rect x="6" width="6" height="48" fill="#000" opacity=".55"/>
      <rect y="30" width="48" height="4" fill="#23262d" opacity=".8"/><rect x="30" width="4" height="48" fill="#23262d" opacity=".8"/>
      <rect y="25" width="48" height="1.2" style="fill:${c1}" opacity=".9"/><rect x="25" width="1.2" height="48" style="fill:${c1}" opacity=".9"/>
      <rect y="14.6" width="48" height=".8" style="fill:${c2}" opacity=".8"/><rect x="14.6" width=".8" height="48" style="fill:${c2}" opacity=".8"/>
    </pattern>`;
  // La forme, vue de face : un cylindre évasé. Le haut est caché sous l'ourlet du sweat ; le bas s'arrondit vers nous
  // (plus bas au milieu qu'aux côtés), ce qui donne le volume.
  const KXL = [120, 104], KXR = [280, 296], KYT = 402;           // bords gauche et droit, en haut et en bas ; haut du kilt
  const kyb = x => 443 + 9 * (1 - Math.pow((x - 200) / 96, 2));  // le bas, arrondi : 443 aux côtés, 452 au milieu
  const kxAt = (bord, t) => bord[0] + (bord[1] - bord[0]) * t;   // t : 0 en haut, 1 en bas
  function kilt(id) {
    const [c1, c2] = KILTS[id];
    // Les plis : visibles sur les côtés, de part et d'autre du tablier. Chaque pli : une face éclairée, une face dans l'ombre,
    // et un bas en dents de scie (le bord du pli dépasse un peu).
    const plis = (x0t, x1t, x0b, x1b, n, sens) => {
      let o = '';
      for (let i = 0; i < n; i++) {
        const a = i / n, b = (i + 1) / n, m = (i + .62) / n;
        const xt = [x0t + (x1t - x0t) * a, x0t + (x1t - x0t) * m, x0t + (x1t - x0t) * b];
        const xb = [x0b + (x1b - x0b) * a, x0b + (x1b - x0b) * m, x0b + (x1b - x0b) * b];
        const yb = xb.map(kyb);
        // chaque pli dans son groupe : la physique le fait pivoter autour du milieu de son haut (data-x), vers l'extérieur (data-c).
        // Les deux faces portent le tartan : le tissu bouge avec le pli. Puis la lumière et l'ombre par-dessus.
        const face = `M${f1(xt[0])} ${KYT} L${f1(xt[1])} ${KYT} L${f1(xb[1])} ${f1(yb[1] + 2.6)} L${f1(xb[0])} ${f1(yb[0])} Z`;
        const creux = `M${f1(xt[1])} ${KYT} L${f1(xt[2])} ${KYT} L${f1(xb[2])} ${f1(yb[2])} L${f1(xb[1])} ${f1(yb[1] + 2.6)} Z`;
        o += `<g class="kilt-pli" data-x="${f1(xt[1])}" data-c="${sens}" data-i="${i}">`;
        o += `<path d="${face}" fill="url(#bxm-tt-${id})"/><path d="${creux}" fill="url(#bxm-tt-${id})"/>`;
        o += `<path d="${face}" fill="#fff" opacity=".1"/><path d="${creux}" fill="#000" opacity=".62"/>`;
        o += `<path d="M${f1(xt[sens > 0 ? 2 : 0])} ${KYT} L${f1(xb[sens > 0 ? 2 : 0])} ${f1(yb[sens > 0 ? 2 : 0])}" style="stroke:#000;stroke-width:1.1" opacity=".7"/>`;
        o += '</g>';
      }
      return o;
    };
    const bas = (x0, x1, n) => Array.from({ length: n + 1 }, (_, k) => { const x = x0 + (x1 - x0) * k / n; return `${k ? 'L' : 'M'}${f1(x)} ${f1(kyb(x))}`; }).join(' ');
    const jupe = `M${KXL[0]} ${KYT} L${KXR[0]} ${KYT} L${KXR[1]} ${f1(kyb(KXR[1]))} ${bas(KXR[1], KXL[1], 24).replace(/^M/, 'L')} Z`;
    // Le tablier plat : du bord à franges (côté gauche pour nous, x 148 en haut, 140 en bas) jusqu'au côté droit
    const FT = 150, FB = 141, DT = 256, DB = 268;
    const tablier = `M${FT} ${KYT} L${DT} ${KYT} L${DB} ${f1(kyb(DB))} ${bas(DB, FB, 16).replace(/^M/, 'L')} Z`;
    const frange = Array.from({ length: 30 }, (_, k) => {
      const t = (k + .5) / 30, x = FT + (FB - FT) * t, y = KYT + (kyb(FB) - KYT) * t, l = 2.2 + (k * 7 % 5) * .45;
      const c = k % 6 === 3 ? c1 : ['#3a3e48', '#23262d', '#5a6170'][k % 3];
      return `<path d="M${f1(x)} ${f1(y)} q-${f1(l * .7)} ${f1(.3 + (k % 3) * .3)} -${f1(l)} ${f1(.8 + (k % 2) * .6)}" style="fill:none;stroke:${c};stroke-width:.7;stroke-linecap:round" opacity="${k % 6 === 3 ? .7 : .95}"/>`;
    }).join('');
    // L'épingle à kilt : une petite épée d'argent, pommeau avec une pierre qui luit, posée en biais sur le tablier
    const epingle = `<g transform="rotate(-62 162 432)"><path d="M150 432 L174 432" style="stroke:#c9ced8;stroke-width:1.8;stroke-linecap:round"/>
      <path d="M174 432 l4 -1.2 l0 2.4 Z" fill="#c9ced8"/><path d="M152 428.5 L152 435.5" style="stroke:#c9ced8;stroke-width:2;stroke-linecap:round"/>
      <circle cx="148.2" cy="432" r="2.3" fill="#c9ced8"/><circle cx="148.2" cy="432" r="1.3" style="fill:${c2}" filter="url(#bxm-glow)"/></g>`;
    // Deux groupes, que la physique fait bouger (tenues_pose.js : kiltPhysique) :
    //   .kilt-swing   toute la jupe, accrochée à la taille (200, 402) : elle traîne derrière les hanches, s'évase, se soulève ;
    //   .kilt-avant   ce qui n'existe que devant (tablier, frange, épingle) : caché quand il est de dos.
    // Pas de sporran : retiré à la demande de Hedi (10 décembre).
    return `<g class="kilt-swing">
      <path d="${jupe}" fill="#000" opacity=".55" transform="translate(0 4)" filter="url(#bxm-blur)"/>
      <path d="${jupe}" fill="url(#bxm-tt-${id})" filter="url(#bxm-glowp)"/>
      <path d="${jupe}" fill="url(#bxm-serge)"/>
      <g class="kilt-plis">${plis(KXL[0], FT, KXL[1], FB, 5, -1)}${plis(DT, KXR[0], DB, KXR[1], 5, 1)}</g>
      <g class="kilt-avant">
        <path d="${tablier}" fill="#000" opacity=".6" transform="translate(-3 0)" filter="url(#bxm-blur)"/>
        <path d="${tablier}" fill="url(#bxm-tt-${id})" filter="url(#bxm-glowp)"/><path d="${tablier}" fill="url(#bxm-serge)"/>
        ${frange}
      </g>
      <path d="${jupe}" fill="url(#bxm-cyl)"/>
      <path d="M${KXL[0]} ${KYT} L${KXR[0]} ${KYT} L${KXR[0]} ${KYT + 12} L${KXL[0]} ${KYT + 12} Z" fill="url(#bxm-ombre-haut)"/>
      <path d="${bas(KXL[1], KXR[1], 24)}" style="fill:none;stroke:#000;stroke-width:1.6" opacity=".7"/>
      <g class="kilt-avant">
        <path d="${bas(FB + 2, DB - 2, 16)}" style="fill:none;stroke:#5a6170;stroke-width:.8" opacity=".35" transform="translate(0 -1.4)"/>
        ${epingle}
      </g>
    </g>`;
  }
  // Les bas de kilt, posés sur chaque tibia : tricot noir côtelé, revers sous le genou avec une ligne de couleur, deux rubans sur le côté
  function bas(id, s, x) {
    const [c1, c2] = KILTS[id], o = s === 'l' ? x + 2 : x + 36;
    return `<rect x="${x + 2}" y="424" width="40" height="44" rx="6" fill="#15171c"/><rect x="${x + 2}" y="424" width="40" height="44" rx="6" fill="url(#bxm-rib)" opacity=".7"/>
      <rect x="${x + 1}" y="443" width="42" height="10" rx="4" fill="#1a1c22"/><rect x="${x + 1}" y="443" width="42" height="10" rx="4" fill="url(#bxm-rib)"/>
      <path d="M${x + 3} 449.5 L${x + 41} 449.5" style="stroke:${c1};stroke-width:1.4" opacity=".9" filter="url(#bxm-glow)"/>
      <path d="M${o} 448 l-1.5 10 l2 -2 l2 2 l-0.5 -10 Z M${o + 4} 448 l0.5 9 l1.8 -1.8 l1.8 1.8 l-1 -9 Z" style="fill:${c2}" opacity=".95"/>`;
  }

