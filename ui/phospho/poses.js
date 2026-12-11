  // ── Poses (angles en degrés, décalages en unités du dessin) ──
  const POSES = {
    repos:    { al: 14,  ar: -14,  el: 8,  er: 8,  ll: 0,  lr: 0,   hl: 0, hr: 0, hd: 0,   y: 0,   rot: 0, sh: 128, so: 1, x: 0, sq: 0, spin: 0, sit: 0, nd: 0 },
    assis:    { al: 6,   ar: -6,   el: 2,  er: 2,  hd: 2, sit: 1, sh: 150, so: .8 },  // assis sur son boîtier rétro, mains posées dessus
    cordons:  { al: -20, ar: 21,   el: 85, er: 87, hd: 2, sq: 0.25 },                 // 1 contre X : il serre les cordons de sa capuche
    hoche:    { al: 14,  ar: -14,  el: 8,  er: 8,  hd: 0, sq: 0.1 },                  // petit hochement de tête : « c'est noté »
    danse:    { al: 14,  ar: -14,  el: 8,  er: 8,  ll: 0,  lr: 0,   hd: 0,   y: 0,   rot: 0, sh: 128, so: 1, x: 0 },
    salut:    { al: 14,  ar: -128, el: 8,  er: 30, ll: 0,  lr: 0,   hd: 4,   y: 0,   rot: 0, sh: 128, so: 1 },
    victoire: { al: 118, ar: -118, el: 6,  er: 6,  ll: 6,  lr: -6,  hd: 0,   y: -16, rot: 0, sh: 104, so: .7 },
    ko:       { al: 5,   ar: -5,   el: 22, er: 22, ll: 0,  lr: 0,   hd: -12, y: 0,   rot: 0, sh: 128, so: 1, sq: 0.55 },
    attrape:  { al: 100, ar: -100, el: 25, er: 25, ll: -8, lr: -14, hd: 6,   y: -26, rot: 5, sh: 84,  so: .45 },
    triste:   { al: 6,   ar: -6,   el: 12, er: 12, ll: 0,  lr: 0,   hd: 7,   y: 0,   rot: 0, sh: 128, so: 1, sq: 0.35 },
    flex:     { al: 92,  ar: -92,  el: -105, er: -105, hd: 0, sq: 0.3 },              // il montre ses muscles
    oreille:  { al: 14,  ar: -142, el: 8,  er: -2,  hd: 9 },                           // main à l'oreille : il écoute
    facepalm: { al: 8,   ar: -199, el: 12, er: -11, hd: -8, sq: 0.35 },                // main sur l'écran
    gratte:   { al: 120, ar: -14,  el: -46, er: 8,  hd: -5 },                           // il se gratte la tête
    etire:    { al: 165, ar: -165, el: 0,  er: 0,  hd: 0,  sq: -0.4 },                 // il s'étire
    tapote:   { al: -20, ar: 20,   el: 95, er: 95, hd: 3 },                             // bras croisés, il tape du pied
    etourdi:  { al: 34,  ar: -34,  el: 10, er: 10, sq: 0.2 },                          // il vacille
    encourage: { al: 130, ar: -130, el: 20, er: 20, sq: 0.2 },                         // il encourage ton coéquipier
    compte:   { al: -15, ar: 15,   el: 85, er: 85, hd: 4, sq: 0.15 },                  // phase d'achat : il compte ses pièces
    reverence: { al: 62, ar: 10,   el: 10, er: 105, hd: -6, sq: 1.1 },                 // salut d'artiste en fin de morceau
    effort:   { al: -10, ar: 10,   el: 80, er: 80, sq: 0.6 },                           // le CPU est à fond : il pousse
    presente: { al: 14,  ar: -100, el: 8,  er: -15, hd: 4 },                            // il présente le panneau
    cafe:     { al: 14,  ar: -199, el: 8,  er: -11, hd: 3 },                            // mug de café à la main
    fier:     { al: 32,  ar: -32,  el: 105, er: 105, hd: -3, sq: -0.15 },              // mains sur les hanches
    gene:     { al: -15, ar: 15,   el: 70, er: 70, hd: 6, sq: 0.2 },                    // mains jointes, tête baissée
    rire:     { al: 20,  ar: -20,  el: 90, er: 90, sq: 0.3 },                           // il se tient le ventre
    fete:     { al: 140, ar: -140, el: 15, er: 15 },                                     // fin de match gagnée : il saute
    bouche_oreilles: { al: 148, ar: -148, el: -22, er: -22, hd: 5, sq: 0.22 },
    hausse_epaules:  { al: 31, ar: -31, el: 64, er: 64, hd: -6, y: -7, sq: -0.15 },
    abattu:   { al: 4,   ar: -4,   el: 5,  er: 5,  hd: 10, sq: 0.7 },                  // fin de match perdue
    sursaut:  { al: 60,  ar: -60,  el: -40, er: -40, y: -12 },                          // bruit soudain
    // ── Lot « états, visages, danses » ──
    menton:   { al: -20, ar: 10,   el: 95, er: 131, hd: 6, sq: 0.1 },                   // il réfléchit, main au menton
    calin:    { al: 72,  ar: -72,  el: -12, er: -12, hd: 4, sq: 0.1 },                  // bras grands ouverts
    prie:     { al: -22, ar: 22,   el: 105, er: 105, hd: 8, sq: 0.3 },                  // mains jointes, tête baissée
    essouffle: { al: 16, ar: -16,  el: -8, er: -8, hd: 9, sq: 0.9, nd: 0.4 },           // mains sur les cuisses, il reprend son souffle
    sport:    { al: 88,  ar: -88,  el: 0,  er: 0 },                                      // série de squats, bras tendus
    pantin:   { al: 20,  ar: -20,  el: 4,  er: 4 },                                      // pantin (jumping jacks)
    essuie:   { al: 14,  ar: -197, el: 8,  er: -8, hd: -4 },                             // il essuie son écran avec sa manche
    tape_tele: { al: 14, ar: -106, el: 8,  er: -14, hd: -3 },                            // l'image saute : il tape sur le côté de sa télé
    montre:   { al: 30,  ar: -14,  el: 120, er: 8, hd: 8, nd: 0.25 },                    // il regarde l'heure à son poignet
    lit:      { al: 10,  ar: -10,  el: 95, er: 95, hd: 3, nd: 0.3 },                     // il lit
    console:  { al: 4,   ar: -4,   el: 88, er: 88, hd: 2, nd: 0.35 },                    // il joue à sa console
    yoyo:     { al: 14,  ar: -30,  el: 8,  er: -40, hd: -4 },                            // yoyo
    poches:   { al: -6,  ar: 6,    el: 62, er: 62, hd: -3 },                             // mains dans la poche du sweat
    frime:    { al: -20, ar: 20,   el: 95, er: 95, rot: -4, x: -3, hd: -6, sq: -0.1 },  // bras croisés, penché en arrière
    rage:     { al: 28,  ar: -28,  el: -25, er: -25, sq: 0.25 },                         // poings serrés, il tremble
    pleure:   { al: 199, ar: -199, el: -11, er: -11, hd: 6, sq: 0.4 },                  // les deux mains sur l'écran
    inspire:  { al: 30,  ar: -30,  el: -20, er: -20, hd: -10, sq: -0.3 },               // « aaah… »
    eternue:  { al: 24,  ar: -24,  el: 40, er: 40, hd: 12, sq: 0.7, nd: 0.6 },          // « …tchoum »
    applaudit: { al: -10, ar: 10,  el: 80, er: 80, sq: 0.15 },                           // il applaudit
    garde:    { al: -4,  ar: 4,    el: 128, er: 128, sq: 0.45 },                         // garde de boxeur, il sautille
    theremine: { al: 42, ar: 14,   el: 0,  er: -118, hd: -3, sq: 0.08 },                 // au thérémine : une main près de l'antenne, l'autre au-dessus de la boucle
    couche:   { al: 6,   ar: -6,   el: 14, er: 14, hd: 12, rot: 3, so: 0, sq: 0.05 },   // au lit (lit.js) : la tête penchée sur l'oreiller, le reste sous la couette
    // break avant un drop : il se ramasse, bras prêts, il ne bouge plus
    attente:  { al: 34,  ar: -34,  el: 70, er: 70, ll: 0,  lr: 0,   hd: 0,   y: 0,   rot: 0, sh: 128, so: 1, sq: 0.85 }
  };
  const KEYS = Object.keys(POSES.repos);
  const cur = {}, vel = {};
  KEYS.forEach(k => { cur[k] = POSES.repos[k]; vel[k] = 0; });

