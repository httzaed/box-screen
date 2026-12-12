  // ── Ville en pixels : fonctions de calcul ──
  // La ville du mur du fond, dessinée à partir de la base de Hedi (ville_pixel_art.py, 8 décembre) : mêmes outils
  // (tramage 4 x 4, halos, deux polices en pixels, petits dessins lettre par lettre) et même niveau de détail.
  // 640 x 360 pixels par plan, 17 couleurs du système Phosphor : 11 tons du fond jusqu'au blanc (0 à 10),
  // puis ambre, rouge, vert moyen et trois gris.
  // 4 plans : 0 le ciel (fixe), 1 ce qui dérive, 2 la ville du fond, 3 la rue et ses immeubles.
  // Chaque plan se répète bord à bord : tout ce qui dépasse à droite revient à gauche.
  // Rend la couleur de chaque pixel de chaque plan : 0 pour un pixel vide, sinon le numéro de la couleur plus 1.
  // Sans page ni toile : la fonction se teste seule (test_phosphor_ville.cjs).
  // quartier (0 à 7) : pour l'écran de la ville (ui/ville/), seulement le plan de la rue de ce quartier (ville_quartiers.js) ;
  // les plans 0 à 2 restent vides ; donnees : ce que ville.py donne à ce quartier (GET /api/ville). Sans quartier : la ville du mur.
  const VILLE_W = 640, VILLE_H = 360;
  const VILLE_ETAGERE = 222;                  // ligne de l'étagère des objets, en pixels du dessin
  const VILLE_METRO = 192;                    // ligne du tablier du métro aérien (vert) et de la voie rapide (rouge)
  const VILLE_METRO_ECRAN = 82;               // écran de la ville (touche Y) : la ligne où la rame est dessinée, avant d'être posée sur le tablier
  // Le tablier dans l'écran de la ville monte et descend d'un quartier à l'autre (demande de Hedi, 11 décembre) : haut là où il
  // faut passer au-dessus (les tours des artistes, le drapeau de la mairie), bas là où la ville s'ouvre (la place de la gare,
  // l'arène, la serre des jardins). VILLE_TABLIER : sa ligne à la station de chaque quartier, dans l'ordre du tour (labo, artistes,
  // gare, mairie, arène, boulevard, jardins, chez Phospho). Il est plat autour de chaque station (VILLE_PALIER, en pixels du
  // quartier : la rame arrêtée y tient à plat), et entre deux stations il monte ou descend en douceur (pente de 21° au plus).
  const VILLE_TABLIER = [84, 58, 150, 60, 160, 100, 176, 118];
  const VILLE_PALIER = [200, 440];
  // La ligne du tablier (après le décalage du dessin) à la colonne x du tour (les 8 quartiers bout à bout, 5120 pixels ; x peut
  // sortir du tour, il y revient). Rend un nombre à virgule : le dessin l'arrondit, la page pose la rame dessus.
  function villeTablier(x) {
    const L = VILLE_W, n = VILLE_TABLIER.length, T = L * n, [p0, p1] = VILLE_PALIER, montee = L - (p1 - p0);
    x = ((x % T) + T) % T;
    const k = Math.floor(x / L), u = x - k * L;
    if (u >= p0 && u <= p1) return VILLE_TABLIER[k];
    const de = u > p1 ? k : (k + n - 1) % n, t = u > p1 ? (u - p1) / montee : (u + L - p1) / montee;
    const a = VILLE_TABLIER[de], b = VILLE_TABLIER[(de + 1) % n];
    return a + (b - a) * (1 - Math.cos(Math.PI * t)) / 2;
  }
  // La rame de l'écran de la ville : 3 voitures de 66 pixels à partir de la colonne 40 du dessin, roues à 12 et 52 pixels du
  // début de chaque voiture (ville_quartiers.js la dessine, murs.js la découpe en voitures, ui/ville/ville.js les pose sur la pente).
  const VILLE_RAME = { x0: 40, pas: 66, voitures: 3, roues: [12, 52] };
  // Les escalators des stations (demande de Hedi, 11 décembre) : un seul modèle, un module de 56 x 40 pixels (une volée de
  // 10 marches entre deux paliers, à 45°), répliqué en zigzag du trottoir jusqu'au quai, juste à droite de chaque station ; en
  // bas, l'entrée (sa hauteur rattrape le reste). Le dessin fixe (rampes, verre, poutres) est dans la rue (ville_quartiers.js) ;
  // les marches qui bougent sont une seule planche de 4 images (villeMarches), la même pour tous les modules, que la page fait
  // défiler par transform, tous sur la même horloge (ui/ville/ville.js). Lignes après le décalage du dessin ; sol : le pied
  // des immeubles.
  // gauche : les quartiers où il est à gauche du quai (le boulevard : à droite, il cacherait le cinéma).
  const VILLE_ESCALATOR = { x: 368, w: 56, haut: 40, palier: 8, marche: 4, sol: 268, entreeMin: 10, gauche: [5] };
  // L'arène (étape 6) : ce que la page pose par-dessus la rue pendant un match (ville_quartiers.js dessine, ui/ville/ville.js
  // allume). Lignes après le décalage du dessin. tableau : l'écran du score, sur la façade ; entree : la grande porte, où entre
  // la foule ; sol : la ligne des pieds sur le trottoir ; tranches : les arcades s'éteignent par tranches, une à une ;
  // feu : une planche de 8 images de 64 x 64 par couleur (3 couleurs, l'une sous l'autre) ; foule : 6 passants côte à côte,
  // 2 images chacun (la marche, l'une sous l'autre).
  const VILLE_ARENE = { tableau: { x: 262, y: 202, w: 56, h: 16 }, entree: 290, sol: 274, tranches: 8,
    feu: { w: 64, h: 64, images: 8, couleurs: 3 }, foule: { w: 6, h: 12, images: 2, gens: 6 } };
  // Les modules du quartier k, du haut vers le bas : [{ x, y : coin en haut à gauche, sens : 1 monte vers la droite, -1 vers la
  // gauche }] ; le plus haut monte vers le quai et arrive à son bout. entree : { x, y, h }, la boîte du bas.
  function villeEscalators(k) {
    const E = VILLE_ESCALATOR, q = ((k % VILLE_TABLIER.length) + VILLE_TABLIER.length) % VILLE_TABLIER.length, dk = VILLE_TABLIER[q];
    const gauche = E.gauche.includes(q), x = gauche ? 320 - 46 - E.w : E.x, haut = gauche ? 1 : -1;   // à gauche : il finit au début du quai (274)
    const n = Math.max(1, Math.floor((E.sol - dk - E.entreeMin) / E.haut)), modules = [];
    for (let i = 0; i < n; i++) modules.push({ x, y: dk + i * E.haut, sens: i % 2 ? -haut : haut });
    return { modules, entree: { x, y: dk + n * E.haut, h: E.sol - dk - n * E.haut } };
  }
  // Le boulevard (étape 9) : marquise : le texte de la marquise du cinéma (la page le repeint le soir) ; file : où attendent les
  // gens devant le cinéma ; vitrine : la tenue du jour dans la vitrine de l'atelier de couture (la page y pose l'aperçu de la
  // tenue, en petit) ; kiosque : le kiosque à musique, à la place des étals du marché ; notes : d'où montent ses notes.
  const VILLE_BOULEVARD = { marquise: { x: 356, y: 234, w: 56, h: 8 }, file: { x: 338, n: 6, pas: 8 }, vitrine: { x: 103, y: 248, w: 12, h: 18 },
    kiosque: { x: 176, w: 38 }, notes: [[190, 210], [197, 214], [184, 216]] };
  // La circulation de l'écran de la ville (demande de Hedi, 11 décembre) : les véhicules roulent et font le tour des 8 quartiers.
  // Ils ne sont plus dans le dessin des rues : chaque sorte est dessinée une fois sur une planche (ville_quartiers.js, découpée
  // par murs.js), et la page les fait rouler (ui/ville/ville.js), tous sur la même horloge. Deux voies : celle du haut va vers
  // la gauche, celle du bas vers la droite, chacune à sa vitesse (pixels du dessin par seconde) : sur une voie, tout le monde
  // roule à la même vitesse, personne ne rattrape personne. yb : la ligne des roues avant le décalage du dessin (decalage).
  // types : comment ville_quartiers.js dessine chaque sorte (car, bus, van, scooter, cyclist), long : sa longueur, voies : où
  // il peut rouler (le cycliste ne sait aller que vers la droite), poids : sa part dans la circulation. ecart : l'écart le plus
  // petit entre deux véhicules d'une voie (les phares de celui de derrière tiennent dedans). marge : de quoi sortir de l'écran
  // avant de revenir de l'autre côté du tour (la page).
  const VILLE_TRAFIC = {
    voies: [{ yb: 313, sens: -1, vitesse: 34 }, { yb: 333, sens: 1, vitesse: 42 }], parVoie: 16, ecart: 80, marge: 200, decalage: -22,
    types: {
      voiture: { long: 26, poids: 4, dessin: ['car', 6, 7, 5] }, grise: { long: 26, poids: 3, dessin: ['car', 5, 6, 3] },
      sombre: { long: 26, poids: 2, dessin: ['car', 4, 5, 3] }, taxi: { long: 26, poids: 3, dessin: ['car', 7, 16, 6, { taxi: true }] },
      bus38: { long: 64, poids: 1, dessin: ['bus', '38'], yb: 1 }, bus72: { long: 64, poids: 1, dessin: ['bus', '72'], yb: 1 },
      labo: { long: 34, poids: 1, dessin: ['van', 'LABO'] }, bio: { long: 34, poids: 1, dessin: ['van', 'BIO'] }, pain: { long: 34, poids: 1, dessin: ['van', 'PAIN'] },
      scooter: { long: 9, poids: 2, dessin: ['scooter'] }, velo: { long: 15, poids: 2, dessin: ['cyclist'], voies: [1] } } };
  // La planche : une case par sorte et par voie (cle « sorte|voie »), rangées en lignes : { x, yb : où le véhicule est dessiné,
  // boite : { x, y, w, h } la case, de quoi tenir ses phares, son toit, ses traînées sur la chaussée }.
  function villeTraficPlanche() {
    const T = VILLE_TRAFIC, cases = {}, LIGNE = 40, AVANT = 50, ARRIERE = 4;
    let cx = 2, yb = 30;
    for (const [nom, t] of Object.entries(T.types)) for (let v = 0; v < T.voies.length; v++) {
      if (t.voies && !t.voies.includes(v)) continue;
      const w = t.long + AVANT + ARRIERE;
      if (cx + w > VILLE_W - 2) { cx = 2; yb += LIGNE; }
      const x = T.voies[v].sens < 0 ? cx + AVANT : cx + ARRIERE;
      cases[nom + '|' + v] = { x, yb, boite: { x: cx, y: yb - 25, w, h: 37 } };
      cx += w + 4;
    }
    return cases;
  }
  // Les véhicules du tour : [{ voie, type, x : son bout gauche à l'heure 0, en pixels du tour }]. Toujours les mêmes (graine fixe).
  // Sur chaque voie, parVoie véhicules ; la place qui reste après les écarts les plus petits est partagée au hasard.
  function villeTrafic() {
    const T = VILLE_TRAFIC, TOUR = VILLE_W * VILLE_TABLIER.length, out = [];
    let a = 4242;
    const rnd = () => { a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
    T.voies.forEach((voie, v) => {
      const sortes = Object.entries(T.types).filter(([, t]) => !t.voies || t.voies.includes(v)), total = sortes.reduce((s, [, t]) => s + t.poids, 0);
      const pris = [];
      for (let i = 0; i < T.parVoie; i++) {
        let r = rnd() * total, nom = sortes[0][0];
        for (const [n, t] of sortes) { r -= t.poids; if (r < 0) { nom = n; break; } }
        if (pris.length && T.types[pris[pris.length - 1]].long > 40 && T.types[nom].long > 40) nom = 'voiture';   // jamais deux bus de suite
        pris.push(nom);
      }
      const poids = pris.map(() => .2 + rnd()), somme = poids.reduce((s, p) => s + p, 0);
      const libre = TOUR - pris.reduce((s, n) => s + T.types[n].long, 0) - T.parVoie * T.ecart;
      let x = Math.floor(rnd() * VILLE_W);
      pris.forEach((nom, i) => { out.push({ voie: v, type: nom, x: Math.round(x) % TOUR }); x += T.types[nom].long + T.ecart + libre * poids[i] / somme; });
    });
    return out;
  }
  // La planche des marches : 4 images de 40 x 44 l'une sous l'autre (la volée d'un module qui monte vers la droite, décalée d'un
  // pixel en diagonale à chaque image : 4 images = une marche). px : la couleur de chaque pixel plus 1 (0 vide), comme les plans.
  // x0, y0 : sa place dans le module. Marche : nez ambre (la bande de sécurité), dessus clair, contremarche, dessous sombre.
  function villeMarches() {
    const E = VILLE_ESCALATOR, w = E.haut, h = E.haut + 4, n = E.marche, px = new Uint8Array(w * h * n);
    for (let f = 0; f < n; f++) for (let x = 0; x < w; x++) {
      const u = (((x - f) % n) + n) % n, ys = E.haut - x;              // ys : la ligne des marches dans la planche (le module commence 3 lignes plus haut)
      for (let r = 0; r <= n; r++) {
        const y = ys - n + r + 3;
        if (y < 0 || y >= h || r < u) continue;                          // au-dessus de la marche : vide (on voit la rampe derrière)
        const c = r === u ? (u === 0 ? 11 : 6) : u === 0 ? 5 : 3;
        px[(f * h + y) * w + x] = c + 1;
      }
    }
    return { px, w, h, images: n, x0: E.palier, y0: -3 };
  }
  const VILLE_SOLEIL = 523;                   // colonne du soleil du soir : à droite des objets de l'étagère
  function villePixels(valo, ph, quartier, donnees) {
    const W = VILLE_W, H = VILLE_H, nuit = ph === 'nuit', soir = ph === 'couchant', dark = nuit || soir;
    const SIG = 9, INK = 10, AMB = 11, RED = 12, SAT = 13, GR1 = 14, GR2 = 15, GR0 = 16, RMAX = 10;
    const plans = [0, 1, 2, 3].map(() => new Uint8Array(W * H)), lum = new Float32Array(W * H);
    let I = plans[0], oy = 0;
    const on = (n, dy) => { I = plans[n]; oy = dy || 0; };      // choisit le plan, et un décalage vers le haut ou le bas
    // Tirage à graine fixe : la ville est la même à chaque ouverture.
    const RNG = s => {
      let a = s >>> 0;
      const f = () => { a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
      f.int = (lo, hi) => lo + Math.floor(f() * (hi - lo + 1));
      f.pick = l => l[Math.floor(f() * l.length)];
      f.uni = (lo, hi) => lo + f() * (hi - lo);
      return f;
    };
    const B4 = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];
    const bay = (x, y) => (B4[((y & 3) << 2) | (x & 3)] + .5) / 16;
    const wx = x => ((x % W) + W) % W;
    const at = (x, y) => { y = Math.trunc(y) + oy; return y >= 0 && y < H ? y * W + wx(Math.trunc(x)) : -1; };
    const P = (x, y, c) => { const i = at(x, y); if (i >= 0) I[i] = c + 1; };
    const G = (x, y) => { const i = at(x, y); return i < 0 ? -1 : I[i] - 1; };
    const R = (x, y, w, h, c) => {
      x = Math.trunc(x); y = Math.trunc(y) + oy; w = Math.trunc(w); h = Math.trunc(h);
      for (let j = Math.max(0, y); j < Math.min(H, y + h); j++) for (let i = 0; i < w; i++) I[j * W + wx(x + i)] = c + 1;
    };
    const HL = (x, y, w, c) => R(x, y, w, 1, c), VL = (x, y, h, c) => R(x, y, 1, h, c);
    // Tramé : la couleur c sur une part t des pixels du rectangle
    const D = (x, y, w, h, c, t, ox = 0, oyy = 0) => {
      for (let yy = Math.trunc(y); yy < Math.trunc(y + h); yy++) for (let xx = Math.trunc(x); xx < Math.trunc(x + w); xx++) if (bay(xx + ox, yy + oyy) < t) P(xx, yy, c);
    };
    // Éclaircit un pixel de n tons, sans dépasser cap. Sur un pixel vide (fumée, faisceau devant le ciel) : un ton moyen.
    const lift = (x, y, n = 1, cap = RMAX) => {
      const i = at(x, y); if (i < 0) return;
      const v = I[i];
      if (!v) { I[i] = Math.min(cap, 3 + n) + 1; return; }
      if (v - 1 <= RMAX && v - 1 < cap) I[i] = Math.min(cap, v - 1 + n) + 1;
    };
    const LN = (x0, y0, x1, y1, c) => {
      x0 = Math.round(x0); y0 = Math.round(y0); x1 = Math.round(x1); y1 = Math.round(y1);
      const dx = Math.abs(x1 - x0), dy = -Math.abs(y1 - y0), sx = x0 < x1 ? 1 : -1, sy = y0 < y1 ? 1 : -1;
      for (let e = dx + dy; ;) {
        P(x0, y0, c);
        if (x0 === x1 && y0 === y1) break;
        const e2 = 2 * e;
        if (e2 >= dy) { e += dy; x0 += sx; }
        if (e2 <= dx) { e += dx; y0 += sy; }
      }
    };
    const ELL = (cx, cy, rx, ry, c, t) => {
      for (let yy = Math.trunc(cy - ry - 1); yy < Math.trunc(cy + ry + 2); yy++) for (let xx = Math.trunc(cx - rx - 1); xx < Math.trunc(cx + rx + 2); xx++)
        if (((xx - cx) / Math.max(rx, .01)) ** 2 + ((yy - cy) / Math.max(ry, .01)) ** 2 <= 1 && (t == null || bay(xx, yy) < t)) P(xx, yy, c);
    };
    // Halo : la lumière s'ajoute dans lum, puis applyGlow éclaircit les pixels touchés. Rien en plein jour.
    const glow = (x, y, w, h, r, a) => {
      if (!dark) return;
      const x0 = Math.trunc(x - r), x1 = Math.trunc(x + w + r), y0 = Math.max(-oy, Math.trunc(y - r)), y1 = Math.min(H - oy, Math.trunc(y + h + r));
      for (let ys = y0; ys < y1; ys++) for (let xs = x0; xs < x1; xs++) {
        const dx = Math.max(x - xs, xs - (x + w - 1), 0), dy = Math.max(y - ys, ys - (y + h - 1), 0), k = 1 - Math.hypot(dx, dy) / r;
        if (k > 0) lum[(ys + oy) * W + wx(xs)] += a * k * k;
      }
    };
    const applyGlow = (cap = 7) => {
      for (let y = 0, i = 0; y < H; y++) for (let x = 0; x < W; x++, i++) {
        const v = lum[i];
        if (v <= .02) continue;
        lum[i] = 0;
        const c = I[i] - 1;
        if (c >= cap) continue;
        let n = Math.floor(v);
        if (bay(x, y) < v - n) n++;
        n = Math.min(n, 2);
        if (n) I[i] = (c < 0 ? 3 + n : Math.min(cap, c + n)) + 1;   // sur un pixel vide : un point de halo devant le ciel
      }
      lum.fill(0);
    };

    // Feu rouge de signalisation et son halo. En rouge, deux sur trois restent un simple point : sinon il y en a trop autour des objets de l'étagère.
    let nfeu = 0;
    const feu = (x, y, r = 6, a = .9) => { if (valo && nfeu++ % 3) { P(x, y, 7); return; } P(x, y, RED); glow(x, y, 1, 1, r, a); };

    // Deux polices en pixels : 5 x 7 et 3 x 5
    const F5 = { A: '01110 10001 10001 11111 10001 10001 10001', B: '11110 10001 10001 11110 10001 10001 11110', C: '01110 10001 10000 10000 10000 10001 01110',
      D: '11110 10001 10001 10001 10001 10001 11110', E: '11111 10000 10000 11110 10000 10000 11111', F: '11111 10000 10000 11110 10000 10000 10000',
      G: '01110 10001 10000 10111 10001 10001 01111', H: '10001 10001 10001 11111 10001 10001 10001', I: '11111 00100 00100 00100 00100 00100 11111',
      J: '00111 00010 00010 00010 00010 10010 01100', K: '10001 10010 10100 11000 10100 10010 10001', L: '10000 10000 10000 10000 10000 10000 11111',
      M: '10001 11011 10101 10101 10001 10001 10001', N: '10001 11001 10101 10011 10001 10001 10001', O: '01110 10001 10001 10001 10001 10001 01110',
      P: '11110 10001 10001 11110 10000 10000 10000', Q: '01110 10001 10001 10001 10101 10010 01101', R: '11110 10001 10001 11110 10100 10010 10001',
      S: '01111 10000 10000 01110 00001 00001 11110', T: '11111 00100 00100 00100 00100 00100 00100', U: '10001 10001 10001 10001 10001 10001 01110',
      V: '10001 10001 10001 10001 10001 01010 00100', W: '10001 10001 10001 10101 10101 11011 10001', X: '10001 10001 01010 00100 01010 10001 10001',
      Y: '10001 10001 01010 00100 00100 00100 00100', Z: '11111 00001 00010 00100 01000 10000 11111',
      0: '01110 10001 10011 10101 11001 10001 01110', 1: '00100 01100 00100 00100 00100 00100 01110', 2: '01110 10001 00001 00010 00100 01000 11111',
      3: '11110 00001 00001 01110 00001 00001 11110', 4: '00010 00110 01010 10010 11111 00010 00010', 5: '11111 10000 11110 00001 00001 10001 01110',
      6: '00110 01000 10000 11110 10001 10001 01110', 7: '11111 00001 00010 00100 01000 01000 01000', 8: '01110 10001 10001 01110 10001 10001 01110',
      9: '01110 10001 10001 01111 00001 00010 01100', ' ': '00000 00000 00000 00000 00000 00000 00000' };
    const F3 = { A: '010 101 111 101 101', B: '110 101 110 101 110', C: '011 100 100 100 011', D: '110 101 101 101 110', E: '111 100 110 100 111',
      F: '111 100 110 100 100', G: '011 100 101 101 011', H: '101 101 111 101 101', I: '111 010 010 010 111', J: '001 001 001 101 010',
      K: '101 101 110 101 101', L: '100 100 100 100 111', M: '101 111 111 101 101', N: '110 101 101 101 101', O: '111 101 101 101 111',
      P: '110 101 110 100 100', Q: '111 101 101 111 001', R: '110 101 110 101 101', S: '011 100 010 001 110', T: '111 010 010 010 010',
      U: '101 101 101 101 111', V: '101 101 101 101 010', W: '101 101 111 111 101', X: '101 101 010 101 101', Y: '101 101 010 010 010',
      Z: '111 001 010 100 111', 0: '111 101 101 101 111', 1: '010 110 010 010 111', 2: '110 001 010 100 111', 3: '110 001 010 001 110',
      4: '101 101 111 001 001', 5: '111 100 110 001 110', 6: '011 100 111 101 111', 7: '111 001 010 010 010', 8: '111 101 111 101 111',
      9: '111 101 111 001 110', ' ': '000 000 000 000 000', '.': '000 000 000 000 010', '-': '000 000 111 000 000',
      "'": '010 010 000 000 000', ',': '000 000 000 010 100', ':': '000 010 000 010 000', '!': '010 010 010 000 010', '?': '110 001 010 000 010' };   // (le panneau de la mairie)
    const glyph = (F, ch, x, y, c) => (F[ch] || F[' ']).split(' ').forEach((row, j) => { for (let i = 0; i < row.length; i++) if (row[i] === '1') P(x + i, y + j, c); });
    const T5 = (x, y, s, c, sp = 1) => { for (let k = 0; k < s.length; k++) glyph(F5, s[k], x + k * (5 + sp), y, c); };
    const T3 = (x, y, s, c) => { for (let k = 0; k < s.length; k++) glyph(F3, s[k], x + k * 4, y, c); };
    const VT5 = (x, y, s, c, sp = 1) => { for (let k = 0; k < s.length; k++) glyph(F5, s[k], x, y + k * (7 + sp), c); };
    // Petit dessin, une lettre par pixel : chiffres 0 à 9 pour les tons, I blanc, A ambre, R rouge, S vert moyen, g G z gris
    const CH = { 0: 0, 1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6, 7: 7, 8: 8, 9: 9, I: 10, A: AMB, R: RED, S: SAT, g: GR1, G: GR2, z: GR0 };
    const SPR = (x, y, rows, flip) => rows.forEach((row, j) => { for (let i = 0; i < row.length; i++) { const ch = row[flip ? row.length - 1 - i : i]; if (ch in CH) P(x + i, y + j, CH[ch]); } });

    const BASE = 290, SW = 296;                 // pied des immeubles et ligne où marchent les passants (avant le décalage du plan)
    const PL = nuit ? 1 : soir ? .85 : .3;      // part des fenêtres allumées selon l'heure
    const FEN = [AMB, AMB, 7, 7, 8, GR1, GR1, SAT, GR0];  // couleurs d'une fenêtre allumée : peu de tons très clairs, la ville doit rester plus sombre que la pièce

