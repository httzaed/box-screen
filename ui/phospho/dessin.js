  const S = 'style="fill:var(--bx-s)"', U = 'url(#bxm-';
  // Jambe articulée : cuisse (hanche y 400 → genou y 430), tibia (genou → cheville y 466), chaussure posée à plat
  const leg = (s, x, pocket, knee, shoe, stripe, sole, hl) => {
    const o = s === 'l' ? x - 4 : x + 32, seam = s === 'l' ? x + 4 : x + 40;   // poche et couture côté extérieur
    return `
    <g id="bxm-shin${s}"><path d="M${x + 1} 431 Q ${x + 1} 422 ${x + 14} 422 L ${x + 30} 422 Q ${x + 43} 422 ${x + 43} 431 L ${x + 41} 466 Q ${x + 41} 470 ${x + 37} 470 L ${x + 7} 470 Q ${x + 3} 470 ${x + 3} 466 Z" fill="${U}pants)"/>
    <path d="M${seam + (s === 'l' ? 1 : -1)} 424 L ${seam + (s === 'l' ? 2 : -2)} 444" style="fill:none;stroke:#000;stroke-width:1.5" opacity=".4"/>
    <rect x="${x + 4}" y="444" width="36" height="12" rx="4" fill="#15171c"/>
    <rect x="${x + 4}" y="444" width="36" height="12" rx="4" fill="${U}rib)"/>
    <rect x="${x + 6}" y="445" width="32" height="1.5" rx=".75" fill="#fff" opacity=".1"/></g>
    <g id="bxm-thigh${s}"><path d="M${x - 1} 401 Q ${x - 1} 392 ${x + 12} 392 L ${x + 32} 392 Q ${x + 45} 392 ${x + 45} 401 L ${x + 44} 429 Q ${x + 44} 440 ${x + 31} 440 L ${x + 13} 440 Q ${x} 440 ${x} 429 Z" fill="${U}pants)"/>
    <path d="M${seam} 395 L ${seam} 438" style="fill:none;stroke:#000;stroke-width:1.5" opacity=".4"/>
    <path d="M${x + 22} 394 L ${x + 22} 400" style="fill:none;stroke:#000;stroke-width:1.2" opacity=".3"/>
    <rect x="${o}" y="410" width="16" height="25" rx="3" fill="${U}cargo)"/>
    <rect x="${o}" y="410" width="16" height="25" rx="3" style="fill:none;stroke:#000;stroke-width:1.2" opacity=".45"/>
    <path d="M${o + 4} 421 L ${o + 4} 432 M${o + 12} 421 L ${o + 12} 432" style="fill:none;stroke:#000;stroke-width:1" opacity=".3"/>
    <path d="M${o - 1} 409 L ${o + 17} 409 L ${o + 17} 416 Q ${o + 8} 420 ${o - 1} 416 Z" fill="#15171c"/>
    <path d="M${o} 410 L ${o + 16} 410" style="fill:none;stroke:#fff;stroke-width:1" opacity=".12"/>
    <rect x="${o + 6.5}" y="414" width="3" height="3" rx="1" ${S} filter="${U}glow)"/></g>
    <g id="bxm-shoe${s}"><rect x="${shoe}" y="452" width="60" height="28" rx="13" fill="${U}dark)"/>
    <ellipse cx="${hl}" cy="458" rx="10" ry="3" fill="#fff" opacity=".1"/>
    <rect x="${stripe}" y="463" width="22" height="4" rx="2" ${S} filter="${U}glow)"/>
    <rect x="${sole}" y="474" width="64" height="12" rx="6" fill="#b9bec8"/>
    <rect x="${sole}" y="482" width="64" height="4" rx="2" fill="#6d7380"/></g>`;
  };
  // Bras articulé : bras (épaule y 308 → coude y 342), avant-bras imbriqué qui pivote au coude
  const arm = (s, x, thumb, cx) => `
    <path d="M${x - 1} 313 Q ${x - 1} 297 ${x + 17} 297 Q ${x + 35} 297 ${x + 35} 313 L ${x + 33} 347 Q ${x + 33} 356 ${x + 17} 356 Q ${x + 1} 356 ${x + 1} 347 Z" fill="${U}limb)"/>
    <path d="M${x + 7} 326 Q ${x + 17} 330 ${x + 27} 326" style="fill:none;stroke:#000;stroke-width:1.4;stroke-linecap:round" opacity=".18"/>
    <g id="bxm-fore${s}"><path d="M${x + 2} 337 Q ${x + 3} 329 ${x + 17} 329 Q ${x + 31} 329 ${x + 32} 337 L ${x + 33.5} 355 Q ${x + 34} 366 ${x + 29} 368 L ${x + 5} 368 Q ${x} 366 ${x + 0.5} 355 Z" fill="${U}limb)"/>
    <path d="M${x} 350 Q ${x + 17} 355 ${x + 34} 350" style="fill:none;stroke:#000;stroke-width:1.8;stroke-linecap:round" opacity=".26"/>
    <path d="M${x + 3} 353 Q ${x + 17} 357 ${x + 31} 353" style="fill:none;stroke:#fff;stroke-width:1.2;stroke-linecap:round" opacity=".12"/>
    <path d="M${x} 358 Q ${x + 17} 363 ${x + 34} 358" style="fill:none;stroke:#000;stroke-width:1.8;stroke-linecap:round" opacity=".3"/>
    <path d="M${x + 3} 336 Q ${x + 17} 330 ${x + 31} 336" style="fill:none;stroke:#000;stroke-width:2.2;stroke-linecap:round" opacity=".3"/>
    <path d="M${x + 6} 344 Q ${x + 17} 340 ${x + 28} 344" style="fill:none;stroke:#000;stroke-width:1.5;stroke-linecap:round" opacity=".18"/>
    <path d="M${x + 6} 333 Q ${x + 17} 329 ${x + 28} 333" style="fill:none;stroke:#fff;stroke-width:1.2;stroke-linecap:round" opacity=".12"/>
    <rect x="${x + 3}" y="364" width="28" height="13" rx="4" style="fill:var(--bx-d)"/>
    <rect x="${x + 3}" y="364" width="28" height="13" rx="4" fill="${U}rib)"/>
    <ellipse cx="${thumb}" cy="384" rx="7" ry="9" fill="${U}dark)"/>
    <circle cx="${cx}" cy="388" r="18" fill="${U}dark)"/>
    <ellipse cx="${cx - 6}" cy="381" rx="6" ry="4" fill="#fff" opacity=".1"/></g>`;
  const TORSO = 'M150 284 L250 284 Q280 286 287 302 Q291 314 290 336 L285 384 Q283 394 273 395 L127 395 Q117 394 115 384 L110 336 Q109 314 113 302 Q120 286 150 284 Z';
  const HEM = 'M127 391 L273 391 Q282 391 282 399 L281 404 Q280 411 271 411 L129 411 Q120 411 119 404 L118 399 Q118 391 127 391 Z';
  const POCKET = 'M160 344 L240 344 Q248 344 251 352 L262 385 Q263 390 257 390 L143 390 Q137 390 138 385 L149 352 Q152 344 160 344 Z';
  const stop = (o, c, op) => `<stop offset="${o}" style="stop-color:${c}${op != null ? ';stop-opacity:' + op : ''}"/>`;
  const side = [82, 78.4, 74.8, 71.2, 67.6].map((x, i) => `<rect x="${x}" y="${40 + i * 2.4}" width="272" height="222" rx="38" fill="${U}side)"/>`).join('');

  root.innerHTML = `<svg viewBox="-10 -30 420 540" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="bxm-suit" x1="0" y1="0" x2="1" y2="1">${stop(0, 'var(--bx-l)')}${stop(.5, 'var(--bx-m)')}${stop(1, 'var(--bx-d)')}</linearGradient>
    <linearGradient id="bxm-limb" x1="0" y1="0" x2="1" y2="0">${stop(0, 'var(--bx-l)')}${stop(.45, 'var(--bx-m)')}${stop(1, 'var(--bx-d)')}</linearGradient>
    <linearGradient id="bxm-pants" x1="0" y1="0" x2="1" y2="0">${stop(0, '#363a45')}${stop(.5, '#1b1d23')}${stop(1, '#0c0d10')}</linearGradient>
    <linearGradient id="bxm-dark" x1="0" y1="0" x2="1" y2="1">${stop(0, '#3a3e48')}${stop(.5, '#1a1c22')}${stop(1, '#0b0c0f')}</linearGradient>
    <linearGradient id="bxm-case" x1="0" y1="0" x2=".35" y2="1">${stop(0, '#3d424e')}${stop(.5, '#20232b')}${stop(1, '#111318')}</linearGradient>
    <linearGradient id="bxm-side" x1="0" y1="0" x2="1" y2="1">${stop(0, '#4a4f5b')}${stop(.5, '#1b1e24')}${stop(1, '#08090b')}</linearGradient>
    <radialGradient id="bxm-glass" cx=".5" cy=".46" r=".75">${stop(0, 'var(--bx-s)', .22)}${stop(.5, 'var(--bx-g)')}${stop(1, '#010203')}</radialGradient>
    <radialGradient id="bxm-vig" cx=".5" cy=".5" r=".7">${stop(.55, '#000', 0)}${stop(1, '#000', .7)}</radialGradient>
    <linearGradient id="bxm-retro" x1="0" y1="0" x2=".3" y2="1">${stop(0, '#7a7466')}${stop(.5, '#4a463d')}${stop(1, '#2a2823')}</linearGradient>
    <radialGradient id="bxm-ground" cx=".5" cy=".5" r=".5">${stop(0, '#000', .75)}${stop(1, '#000', 0)}</radialGradient>
    <clipPath id="bxm-torso"><path d="${TORSO}"/></clipPath>
    <clipPath id="bxm-logo"><path d="M148 318 L170 318 L170 333.4 L163.4 340 L148 340 Z"/></clipPath>
    <linearGradient id="bxm-cargo" x1="0" y1="0" x2="1" y2="1">${stop(0, '#40444f')}${stop(1, '#23262d')}</linearGradient>
    <radialGradient id="bxm-lining" cx=".5" cy=".55" r=".6">${stop(.6, '#0b0c0f')}${stop(1, '#000')}</radialGradient>
    <radialGradient id="bxm-hoodsh" cx=".5" cy=".42" r=".62">${stop(.55, '#000', 0)}${stop(1, '#000', .42)}</radialGradient>
    <clipPath id="bxm-glasscl"><rect x="92" y="78" width="216" height="154" rx="22"/></clipPath>
    <filter id="bxm-glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="3.5" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
    <filter id="bxm-soft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="10"/></filter>
    <filter id="bxm-blur" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="3"/></filter>
    <pattern id="bxm-scan" width="4" height="4" patternUnits="userSpaceOnUse"><rect width="4" height="1.5" fill="#000" opacity=".38"/></pattern>
    <pattern id="bxm-rib" width="5" height="5" patternUnits="userSpaceOnUse"><rect width="1.5" height="5" fill="#000" opacity=".4"/></pattern>
  </defs>
  <ellipse id="bxm-shadow" cx="200" cy="494" rx="128" ry="17" fill="${U}ground)"/>
  <ellipse cx="200" cy="490" rx="80" ry="9" ${S} opacity=".16" filter="${U}soft)"/>
  <!-- son boîtier rétro : il s'assoit dessus quand le bureau est calme -->
  <g id="bxm-stool" display="none">
    <ellipse cx="200" cy="492" rx="106" ry="9" fill="#000" opacity=".55" filter="${U}blur)"/>
    <rect x="108" y="400" width="184" height="92" rx="7" fill="${U}retro)"/>
    <rect x="108" y="400" width="184" height="5" rx="2.5" fill="#fff" opacity=".13"/>
    <rect x="111.5" y="403.5" width="177" height="85" rx="5" style="fill:none;stroke:#000;stroke-width:2" opacity=".3"/>
    <g fill="#000" opacity=".42">${[0, 1, 2, 3, 4].map(i => `<rect x="116" y="${412 + i * 7}" width="22" height="3" rx="1.5"/><rect x="262" y="${412 + i * 7}" width="22" height="3" rx="1.5"/>`).join('')}</g>
    <rect x="114" y="461" width="172" height="25" rx="3" fill="#000" opacity=".2"/>
    <rect x="120" y="465" width="34" height="16" rx="2.5" fill="#060708"/>
    <text x="137" y="478" text-anchor="middle" style="font:700 13px monospace;fill:var(--bx-s)" filter="${U}glow)">66</text>
    <rect x="162" y="469" width="80" height="8" rx="2" fill="#0c0c0b"/>
    <rect x="196" y="471.5" width="12" height="3" rx="1.5" fill="#3a3832"/>
    <circle id="bxm-stoolled" cx="256" cy="473" r="3" ${S} filter="${U}glow)"/>
    <rect x="265" y="468.5" width="16" height="9" rx="2.5" fill="#2b2925"/>
    <rect x="265" y="468.5" width="16" height="2" rx="1" fill="#fff" opacity=".12"/>
    <rect x="124" y="489" width="20" height="5" rx="1.5" fill="#1a1916"/><rect x="256" y="489" width="20" height="5" rx="1.5" fill="#1a1916"/>
  </g>
  <g id="bxm-body">
    <g id="bxm-legl">${leg('l', 148, 148, 152, 138, 146, 136, 156)}</g>
    <g id="bxm-legr">${leg('r', 208, 245, 212, 202, 232, 200, 220)}</g>
    <path d="${HEM}" style="fill:var(--bx-d)"/>
    <path d="${HEM}" fill="${U}rib)"/>
    <path d="M128 392.5 L272 392.5" style="fill:none;stroke:#fff;stroke-width:1.2" opacity=".08"/>
    <path d="${TORSO}" fill="${U}suit)"/>
    <g clip-path="${U}torso)">
      <ellipse cx="200" cy="300" rx="70" ry="18" ${S} opacity=".18" filter="${U}soft)"/>
      <ellipse cx="160" cy="314" rx="24" ry="9" fill="#fff" opacity=".09" transform="rotate(-18 160 314)" filter="${U}blur)"/>
      <g id="bxm-folds" style="fill:none;stroke-linecap:round">
        <path d="M150 326 Q 168 333 184 330 M250 326 Q 232 333 216 330" style="stroke:#000;stroke-width:2" opacity=".1"/>
        <path d="M112 334 Q 124 348 120 366 M288 334 Q 276 348 280 366" style="stroke:#000;stroke-width:2.5" opacity=".2"/>
        <path d="M118 372 Q 126 380 124 392 M282 372 Q 274 380 276 392" style="stroke:#000;stroke-width:2" opacity=".18"/>
        <path d="M134 380 q 3 8 1 15 M266 380 q -3 8 -1 15" style="stroke:#000;stroke-width:2" opacity=".18"/>
        <path d="M124 374 q 5 9 2 18 M276 374 q -5 9 -2 18" style="stroke:#fff;stroke-width:1.5" opacity=".07"/>
        <path d="M112 350 Q 114 330 124 316 M288 350 Q 286 330 276 316" style="stroke:#fff;stroke-width:2" opacity=".07"/>
      </g>
      <path d="M276 314 Q 292 352 278 396" style="fill:none;stroke:#8fa3c7;stroke-width:3;stroke-linecap:round" opacity=".35" filter="${U}blur)"/>
    </g>
    <path d="${POCKET}" fill="${U}suit)"/>
    <path d="${POCKET}" fill="#000" opacity=".14"/>
    <path d="M160 344.6 L240 344.6" style="fill:none;stroke:var(--bx-l);stroke-width:1.2" opacity=".4"/>
    <path d="M151 350 Q 143 366 142 386 L 152 386 Q 153 367 159 352 Z M249 350 Q 257 366 258 386 L 248 386 Q 247 367 241 352 Z" fill="#000" opacity=".38"/>
    <path d="M159 352 Q 153 367 152 386 M241 352 Q 247 367 248 386" style="fill:none;stroke:var(--bx-l);stroke-width:1.4;stroke-linecap:round" opacity=".35"/>
    <path d="M170 362 Q 200 368 230 362" style="fill:none;stroke:#000;stroke-width:1.8;stroke-linecap:round" opacity=".1"/>
    <g filter="${U}glow)"><g clip-path="${U}logo)"><g id="bxm-logostripes" style="stroke:var(--bx-s);stroke-width:3.6">${[-4, -3, -2, -1, 0, 1, 2, 3].map(k => `<line x1="${146 + k * 8}" y1="344" x2="${172 + k * 8}" y2="316"/>`).join('')}</g></g></g>
    <g data-hood="down" id="bxm-hoodroll">
      <path d="M152 296 Q 150 276 172 270 Q 200 264 228 270 Q 250 276 248 296 Z" fill="${U}suit)"/>
      <path d="M146 293 Q 200 279 254 293 Q 232 306 211 322 Q 200 329 189 322 Q 168 306 146 293 Z" fill="${U}lining)"/>
      <path d="M146 293 Q 200 280 254 293" style="fill:none;stroke:var(--bx-m);stroke-width:8;stroke-linecap:round"/>
      <rect x="186" y="262" width="28" height="26" rx="6" fill="${U}dark)"/>
      <path d="M254 293 Q 236 306 197 327" style="fill:none;stroke:var(--bx-d);stroke-width:9;stroke-linecap:round"/>
      <path d="M254 293 Q 236 306 197 327" style="fill:none;stroke:var(--bx-m);stroke-width:6.5;stroke-linecap:round"/>
      <path d="M146 293 Q 164 306 203 327" style="fill:none;stroke:var(--bx-d);stroke-width:9.5;stroke-linecap:round"/>
      <path d="M146 293 Q 164 306 203 327" style="fill:none;stroke:var(--bx-m);stroke-width:7;stroke-linecap:round"/>
      <path d="M148 291 Q 166 303 203 323" style="fill:none;stroke:var(--bx-l);stroke-width:1.6;stroke-linecap:round" opacity=".45"/>
      <circle cx="188" cy="317" r="3.6" fill="#0b0c0f" style="stroke:#c9ced8;stroke-width:1.6"/>
      <circle cx="212" cy="317" r="3.6" fill="#0b0c0f" style="stroke:#c9ced8;stroke-width:1.6"/>
    </g>
    <g id="bxm-strings"><path d="M188 317 Q 182 336 185 356 M212 317 Q 218 332 215 350" style="fill:none;stroke:#d6dae2;stroke-width:3;stroke-linecap:round"/>
    <rect x="182.5" y="356" width="5" height="11" rx="2" ${S} filter="${U}glow)"/>
    <rect x="212.5" y="350" width="5" height="11" rx="2" ${S} filter="${U}glow)"/>
    <rect x="182" y="353.5" width="6" height="3.5" rx="1" fill="#c9ced8"/><rect x="212" y="347.5" width="6" height="3.5" rx="1" fill="#c9ced8"/></g>
    <!-- vue de dos du sweat (pendant le tour sur lui-même) -->
    <g id="bxm-tback" display="none">
      <path d="${TORSO}" fill="${U}suit)"/>
      <path d="M200 296 L200 386" style="fill:none;stroke:var(--bx-d);stroke-width:2" opacity=".6"/>
      <path d="${HEM}" style="fill:var(--bx-d)"/><path d="${HEM}" fill="${U}rib)"/>
      <g data-hood="down"><path d="M146 292 Q 200 278 254 292 Q 250 344 200 356 Q 150 344 146 292 Z" fill="${U}suit)" style="stroke:var(--bx-d);stroke-width:2"/><path d="M160 300 Q 200 292 240 300" style="fill:none;stroke:#000;stroke-width:2" opacity=".3"/></g>
    </g>
    <ellipse cx="200" cy="280" rx="54" ry="8" fill="#000" opacity=".5" filter="${U}blur)"/>
    <g id="bxm-head">
      <g data-hood="up">
        <path d="M70 290 Q 200 326 330 290" style="fill:none;stroke:#000;stroke-width:16" opacity=".35" filter="${U}blur)"/>
        <path d="M200 0 Q 268 0 326 18 Q 384 40 392 112 Q 398 192 380 244 Q 358 294 292 304 Q 244 310 200 308 Q 156 310 108 304 Q 42 294 20 244 Q 2 192 8 112 Q 16 40 74 18 Q 132 0 200 0 Z" fill="${U}suit)"/>
        <path d="M200 1 Q 202 14 200 26" style="fill:none;stroke:var(--bx-d);stroke-width:2.5;stroke-linecap:round" opacity=".8"/>
        <path d="M84 24 Q 140 4 196 3" style="fill:none;stroke:var(--bx-l);stroke-width:3;stroke-linecap:round" opacity=".35"/>
        <path d="M22 120 Q 16 186 30 238 M46 262 Q 72 290 122 300" style="fill:none;stroke:#000;stroke-width:2.5;stroke-linecap:round" opacity=".22"/>
        <path d="M380 116 Q 386 186 370 238 M354 262 Q 328 290 278 300" style="fill:none;stroke:#000;stroke-width:2.5;stroke-linecap:round" opacity=".3"/>
        <path d="M200 0 Q 268 0 326 18 Q 384 40 392 112 Q 398 192 380 244 Q 358 294 292 304 Q 244 310 200 308 Q 156 310 108 304 Q 42 294 20 244 Q 2 192 8 112 Q 16 40 74 18 Q 132 0 200 0 Z" fill="${U}hoodsh)"/>
        <path d="M200 32 Q 300 32 344 54 Q 366 72 366 150 Q 366 214 344 252 Q 306 292 200 294 Q 94 292 56 252 Q 34 214 34 150 Q 34 72 56 54 Q 100 32 200 32 Z" fill="${U}lining)"/>
      </g>
      <!-- antenne : elle sort aussi par un petit œillet quand la capuche est relevée -->
      <g id="bxm-antwrap">
        <g id="bxm-antenna"><line x1="296" y1="44" x2="312" y2="10" style="stroke:#2a2e37;stroke-width:4;stroke-linecap:round"/>
        <circle id="bxm-antball" cx="313" cy="6" r="7" ${S} filter="${U}glow)"/>
        <circle cx="311" cy="4" r="2" fill="#fff" opacity=".7"/></g>
        <g data-hood="down"><ellipse cx="296" cy="44" rx="11" ry="4" fill="#23262e"/></g>
        <g data-hood="up"><ellipse cx="296" cy="45" rx="10" ry="4" fill="#0b0c0f"/><ellipse cx="296" cy="45" rx="10" ry="4" style="fill:none;stroke:var(--bx-l);stroke-width:1.8;stroke-opacity:.55"/></g>
      </g>
      <g id="bxm-steam" display="none" style="fill:none;stroke:#aab3c2;stroke-width:4;stroke-linecap:round" opacity=".55"><path d="M150 30 q -7 -8 0 -15 q 7 -7 0 -15"/><path d="M200 26 q -7 -8 0 -15 q 7 -7 0 -15"/><path d="M250 30 q -7 -8 0 -15 q 7 -7 0 -15"/></g>
      ${side}
      <ellipse cx="346" cy="150" rx="4" ry="16" fill="#0c0d10"/>
      <rect x="64" y="52" width="272" height="222" rx="38" fill="${U}case)"/>
      <rect x="65.5" y="53.5" width="269" height="219" rx="36.5" style="fill:none;stroke:#fff;stroke-width:1.5;stroke-opacity:.09"/>
      <line x1="104" y1="56" x2="296" y2="56" style="stroke:#fff;stroke-width:2;stroke-linecap:round" opacity=".12"/>
      <rect x="84" y="70" width="232" height="170" rx="27" fill="#050608"/>
      <rect x="92" y="78" width="216" height="154" rx="22" fill="${U}glass)"/>
      <g clip-path="${U}glasscl)">
        <g id="bxm-screen">
          <ellipse cx="200" cy="155" rx="80" ry="52" ${S} opacity=".14" filter="${U}soft)"/>
          <g filter="${U}glow)" ${S}>${Object.entries(FACE).map(([k, v]) => `<g data-face="${k}" display="none">${v}</g>`).join('')}</g>
          <ellipse id="bxm-talk" cx="200" cy="192" rx="11" ry="3" display="none" ${S} filter="${U}glow)"/>
          <g id="bxm-blush" display="none" filter="${U}glow)" style="fill:none;stroke:var(--bx-s);stroke-width:3.5;stroke-linecap:round" opacity=".7"><path d="M122 190 l 7 -10 M134 190 l 7 -10 M146 190 l 7 -10 M248 190 l 7 -10 M260 190 l 7 -10 M272 190 l 7 -10"/></g>
        </g>
        <g id="bxm-glasses" display="none" style="fill:none;stroke:#d6dae2;stroke-width:5" opacity=".95">
          <rect x="132" y="116" width="58" height="50" rx="16"/><rect x="210" y="116" width="58" height="50" rx="16"/>
          <path d="M190 134 Q 200 126 210 134" style="stroke-width:4"/><path d="M132 130 L 104 120 M268 130 L 296 120" style="stroke-width:4"/>
          <path d="M142 124 l 12 0 M220 124 l 12 0" style="stroke:#fff;stroke-width:3" opacity=".6"/>
        </g>
        <g id="bxm-glint" display="none" fill="#fff"><path d="M0 0 L 30 0 L -30 170 L -60 170 Z" opacity=".2"/><path d="M44 0 L 54 0 L -6 170 L -16 170 Z" opacity=".14"/></g>
        <rect x="92" y="78" width="216" height="154" fill="${U}scan)"/>
        <rect x="92" y="78" width="216" height="154" fill="${U}vig)"/>
        <path d="M104 84 Q 150 80 214 82 Q 150 100 118 160 Q 100 130 104 84 Z" fill="#fff" opacity=".07"/>
      </g>
      <rect x="100" y="249" width="30" height="3.5" rx="1.75" fill="#07080a"/>
      <rect x="100" y="256" width="30" height="3.5" rx="1.75" fill="#07080a"/>
      <rect x="100" y="263" width="30" height="3.5" rx="1.75" fill="#07080a"/>
      <circle cx="298" cy="257" r="4" ${S} filter="${U}glow)"/>
      <g id="bxm-back" display="none">
        <rect x="64" y="52" width="272" height="222" rx="38" fill="${U}case)"/>
        <g data-hood="down" style="fill:#07080a">${[0, 1, 2, 3, 4].map(i => `<rect x="126" y="${100 + i * 22}" width="148" height="7" rx="3.5"/>`).join('')}<rect x="168" y="222" width="64" height="20" rx="4" fill="#2a2e37"/></g>
        <g data-hood="up"><path d="M200 0 Q 268 0 326 18 Q 384 40 392 112 Q 398 192 380 244 Q 358 294 292 304 Q 244 310 200 308 Q 156 310 108 304 Q 42 294 20 244 Q 2 192 8 112 Q 16 40 74 18 Q 132 0 200 0 Z" fill="${U}suit)"/><path d="M200 10 L200 300" style="fill:none;stroke:var(--bx-d);stroke-width:2.5" opacity=".6"/></g>
      </g>
      <g data-hood="up">
        <path d="M200 32 Q 300 32 344 54 Q 366 72 366 150 Q 366 214 344 252 Q 306 292 200 294 Q 94 292 56 252 Q 34 214 34 150 Q 34 72 56 54 Q 100 32 200 32 Z" style="fill:none;stroke:var(--bx-d);stroke-width:18"/>
        <path d="M200 32 Q 300 32 344 54 Q 366 72 366 150 Q 366 214 344 252 Q 306 292 200 294 Q 94 292 56 252 Q 34 214 34 150 Q 34 72 56 54 Q 100 32 200 32 Z" style="fill:none;stroke:var(--bx-m);stroke-width:13"/>
        <path d="M48 238 Q 62 268 100 282 Q 150 296 200 296 Q 250 296 300 282 Q 338 268 352 238" style="fill:none;stroke:var(--bx-d);stroke-width:24;stroke-linecap:round"/>
        <path d="M48 238 Q 62 268 100 282 Q 150 296 200 296 Q 250 296 300 282 Q 338 268 352 238" style="fill:none;stroke:var(--bx-m);stroke-width:19;stroke-linecap:round"/>
        <g style="fill:none;stroke:#000;stroke-width:2;stroke-linecap:round" opacity=".32"><path d="M174 289 q -10 -4 -22 -3"/><path d="M160 291 q -14 -9 -30 -9"/><path d="M226 289 q 10 -4 22 -3"/><path d="M240 291 q 14 -9 30 -9"/><path d="M96 276 q -8 -6 -12 -16"/><path d="M304 276 q 8 -6 12 -16"/></g>
        <g style="fill:none;stroke:var(--bx-l);stroke-width:1.5;stroke-linecap:round" opacity=".35"><path d="M168 285 q -10 -3 -20 -2"/><path d="M232 285 q 10 -3 20 -2"/></g>
        <path d="M200 32 Q 300 32 344 54 Q 366 72 366 150 Q 366 214 344 252 Q 306 292 200 294 Q 94 292 56 252 Q 34 214 34 150 Q 34 72 56 54 Q 100 32 200 32 Z" transform="translate(0 -3.5)" style="fill:none;stroke:var(--bx-l);stroke-width:2.5;stroke-opacity:.4"/>
        <path d="M200 32 Q 300 32 344 54 Q 366 72 366 150 Q 366 214 344 252 Q 306 292 200 294 Q 94 292 56 252 Q 34 214 34 150 Q 34 72 56 54 Q 100 32 200 32 Z" transform="translate(200 162) scale(.955 .94) translate(-200 -162)" style="fill:none;stroke:#000;stroke-width:3;stroke-opacity:.5"/>
        <g style="fill:none;stroke:#d6dae2;stroke-width:3;stroke-linecap:round"><path d="M184 294 Q 182 306 188 317"/><path d="M216 294 Q 218 306 212 317"/></g>
        <circle cx="184" cy="293" r="4.5" fill="#0b0c0f" style="stroke:var(--bx-l);stroke-width:1.5;stroke-opacity:.6"/>
        <circle cx="216" cy="293" r="4.5" fill="#0b0c0f" style="stroke:var(--bx-l);stroke-width:1.5;stroke-opacity:.6"/>
        <ellipse cx="200" cy="270" rx="90" ry="6" ${S} opacity=".18" filter="${U}blur)"/>
      </g>
    </g>
    <g id="bxm-arml">${arm('l', 113, 145, 130)}</g>
    <g id="bxm-armr">${arm('r', 253, 255, 270)}</g>

    <g id="bxm-wave" display="none" style="fill:none;stroke:#8a93a3;stroke-width:3;stroke-linecap:round" opacity=".7"><path d="M366 232 q 8 8 6 20"/><path d="M378 224 q 10 12 6 30"/></g>
  </g>
</svg>`;

  const $ = id => document.getElementById(id);
  const G = { body: $('bxm-body'), legl: $('bxm-legl'), legr: $('bxm-legr'), head: $('bxm-head'), arml: $('bxm-arml'),
    armr: $('bxm-armr'), shadow: $('bxm-shadow'), screen: $('bxm-screen'), wave: $('bxm-wave'), steam: $('bxm-steam'), sing: $('bxm-sing'), talk: $('bxm-talk'), note: $('bxm-note'), pant: $('bxm-pant'),
    forel: $('bxm-forel'), forer: $('bxm-forer'), thighl: $('bxm-thighl'), thighr: $('bxm-thighr'), shinl: $('bxm-shinl'), shinr: $('bxm-shinr'),
    glasses: $('bxm-glasses'), shoel: $('bxm-shoel'), shoer: $('bxm-shoer'), antenna: $('bxm-antenna'), antwrap: $('bxm-antwrap'), antball: $('bxm-antball'), blush: $('bxm-blush'), stool: $('bxm-stool'), stoolled: $('bxm-stoolled'), strings: $('bxm-strings'), hoodroll: $('bxm-hoodroll'), back: $('bxm-back'), tback: $('bxm-tback') };
  // Mug de café dans la main droite (affiché seulement pour le café)
  G.forer.insertAdjacentHTML('beforeend', '<g id="bxm-mug" display="none"><rect x="252" y="362" width="30" height="34" rx="6" fill="#e8ebf0"/><rect x="252" y="362" width="30" height="7" rx="3" fill="#6b4a2e"/><path d="M282 370 q 12 0 12 10 q 0 10 -12 10" style="fill:none;stroke:#e8ebf0;stroke-width:5"/><path d="M260 352 q -4 -6 0 -12 M270 350 q -4 -6 0 -12" style="fill:none;stroke:#aab3c2;stroke-width:3;stroke-linecap:round" opacity=".7"/></g>');
  G.mug = document.getElementById('bxm-mug');
  // Yoyo dans la main droite, toujours à la verticale (comme le mug)
  G.forer.insertAdjacentHTML('beforeend', '<g id="bxm-yoyo" display="none"><line id="bxm-yoline" x1="270" y1="402" x2="270" y2="440" style="stroke:#d6dae2;stroke-width:1.8"/><g id="bxm-yodisc"><circle cx="270" cy="412" r="11" fill="url(#bxm-dark)"/><circle cx="270" cy="412" r="11" style="fill:none;stroke:var(--bx-s);stroke-width:2.5" filter="url(#bxm-glow)"/><circle cx="270" cy="412" r="3.5" style="fill:var(--bx-s)"/></g></g>');
  G.yoyo = document.getElementById('bxm-yoyo'); G.yoline = document.getElementById('bxm-yoline'); G.yodisc = document.getElementById('bxm-yodisc');
  // Livre et console : tenus devant lui, les mains dépassent sur les côtés
  G.armr.insertAdjacentHTML('afterend',
    '<g id="bxm-book" display="none"><rect x="160" y="300" width="80" height="50" rx="3" fill="#c9ced8"/><rect x="157" y="296" width="42" height="52" rx="3" fill="#15171c"/><rect x="201" y="296" width="42" height="52" rx="3" fill="#15171c"/><rect x="157" y="296" width="86" height="52" rx="3" style="fill:none;stroke:#fff;stroke-width:1.2" opacity=".14"/><path d="M200 296 V 348" style="fill:none;stroke:#000;stroke-width:2.5" opacity=".7"/><circle cx="222" cy="318" r="5.5" style="fill:var(--bx-s)" filter="url(#bxm-glow)"/><path d="M166 310 H 190 M166 318 H 183" style="fill:none;stroke:#c9ced8;stroke-width:2.5;stroke-linecap:round" opacity=".6"/></g>' +
    '<g id="bxm-console" display="none"><ellipse cx="200" cy="322" rx="50" ry="18" style="fill:var(--bx-s)" opacity=".2" filter="url(#bxm-soft)"/><rect x="178" y="322" width="14" height="8" rx="3" fill="#2a2e37"/><rect x="208" y="322" width="14" height="8" rx="3" fill="#2a2e37"/><rect x="166" y="326" width="68" height="33" rx="11" fill="url(#bxm-dark)"/><rect x="166" y="326" width="68" height="33" rx="11" style="fill:none;stroke:#fff;stroke-width:1.2" opacity=".16"/><path d="M190 350 H 210" style="fill:none;stroke:#000;stroke-width:2;stroke-linecap:round" opacity=".5"/><circle id="bxm-consled" cx="200" cy="337" r="2.6" style="fill:var(--bx-s)" filter="url(#bxm-glow)"/></g>');
  G.book = document.getElementById('bxm-book'); G.console = document.getElementById('bxm-console'); G.consled = document.getElementById('bxm-consled');
  // Thérémine : posé devant lui sur son pied, seulement quand il joue. À sa gauche la boucle du volume,
  // à sa droite l'antenne de la hauteur. Il n'y touche jamais : il approche les mains.
  G.body.insertAdjacentHTML('afterend',
    '<g id="bxm-thm" display="none">' +
    '<ellipse cx="200" cy="492" rx="124" ry="9" fill="#000" opacity=".4" filter="url(#bxm-blur)"/>' +
    '<path d="M126 434 L108 488 M278 434 L296 488 M202 434 V 486" style="fill:none;stroke:#2a2e37;stroke-width:7;stroke-linecap:round"/>' +
    '<path d="M110 424 H 58 Q 38 424 38 411 Q 38 398 58 398 H 110" style="fill:none;stroke:#c9ced8;stroke-width:6;stroke-linecap:round"/>' +
    '<line x1="326" y1="408" x2="326" y2="292" style="stroke:#c9ced8;stroke-width:6;stroke-linecap:round"/>' +
    '<circle id="bxm-thmtip" cx="326" cy="288" r="8" style="fill:var(--bx-s)" filter="url(#bxm-glow)"/>' +
    '<rect x="100" y="394" width="204" height="44" rx="8" fill="url(#bxm-case)"/>' +
    '<rect x="101.5" y="395.5" width="201" height="41" rx="6.5" style="fill:none;stroke:#fff;stroke-width:1.5" opacity=".12"/>' +
    '<rect x="100" y="394" width="204" height="6" rx="3" fill="#fff" opacity=".1"/>' +
    '<rect x="296" y="402" width="42" height="12" rx="5" fill="url(#bxm-dark)"/>' +
    '<circle cx="130" cy="418" r="9" fill="#0b0c0f" style="stroke:#c9ced8;stroke-width:2.5"/><path d="M130 418 L 135 411" style="stroke:#c9ced8;stroke-width:2.5;stroke-linecap:round"/>' +
    '<circle cx="158" cy="418" r="9" fill="#0b0c0f" style="stroke:#c9ced8;stroke-width:2.5"/><path d="M158 418 L 152 412" style="stroke:#c9ced8;stroke-width:2.5;stroke-linecap:round"/>' +
    '<g fill="#07080a"><rect x="186" y="408" width="62" height="4" rx="2"/><rect x="186" y="416" width="62" height="4" rx="2"/><rect x="186" y="424" width="62" height="4" rx="2"/></g>' +
    '<circle id="bxm-thmled" cx="276" cy="420" r="5" style="fill:var(--bx-s)" filter="url(#bxm-glow)"/>' +
    '</g>');
  G.thm = document.getElementById('bxm-thm'); G.thmtip = document.getElementById('bxm-thmtip'); G.thmled = document.getElementById('bxm-thmled');
  G.glint = document.getElementById('bxm-glint'); G.puff = document.getElementById('bxm-puff');
  G.logo = document.getElementById('bxm-logostripes'); G.folds = document.getElementById('bxm-folds');
  // Haut du corps (torse, tête, bras) dans son propre groupe : il pivote aux hanches pendant que les pieds restent au sol
  G.upper = document.createElementNS('http://www.w3.org/2000/svg', 'g'); G.upper.id = 'bxm-upper';
  [...G.body.childNodes].forEach(n => { if (n !== G.legl && n !== G.legr) G.upper.appendChild(n); });
  G.body.appendChild(G.upper);
  const faces = {}; root.querySelectorAll('[data-face]').forEach(g => { faces[g.dataset.face] = g; });
  const hoods = root.querySelectorAll('[data-hood]');
  const reduce = window.matchMedia ? matchMedia('(prefers-reduced-motion: reduce)') : { matches: false };

