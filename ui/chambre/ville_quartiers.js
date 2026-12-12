    // ── Quartiers de l'écran de la ville (touche Y, ui/ville/, PLAN_VILLE.md étapes 2 et suivantes) ──
    // donnees : la partie de GET /api/ville (ville.py) qui sert à ce quartier (le quartier des artistes : ses tours), ou null.
    // villePixels(false, ph, k) ne dessine que la rue du quartier k (plan 3). Chaque quartier tient dans sa largeur (640) et garde
    // ses bords libres : sur l'écran, les quartiers se suivent, une ruelle entre deux. Le tablier du métro, le trottoir et la
    // chaussée vont d'un bord à l'autre et se raccordent. Premières rues, faites avec les immeubles qui existent : les vrais lieux
    // (tours des artistes, gare, arène, maison de Phospho...) arrivent aux étapes suivantes du plan.
    const QUARTIERS_NOMS = ['LABO', 'ARTISTES', 'GARE', 'MAIRIE', 'ARENE', 'BOULEVARD', 'JARDINS', 'CHEZ PHOSPHO'];
    // Immeuble simple : façade (crépi tramé ou briques), arêtes, corniche, étages de fenêtres, quelque chose sur le toit
    // (château d'eau, antenne, climatiseurs, jardin, horloge, drapeau), une enseigne sur la façade, une boutique ou des colonnes en bas.
    const immeuble = (x0, w, top, seed, o = {}) => {
      const r = RNG(seed), x1 = x0 + w, mid = x0 + (w >> 1);
      R(x0, top, w, BASE - top, o.fond ?? 3);
      if (o.brique) brick(x0 + 2, top + 4, w - 6, BASE - top - 4, 2, r, .45);
      else for (let yy = top + 4; yy < BASE; yy += 4) for (let xx = x0 + 2; xx < x1 - 3; xx++) if (bay(xx, yy) < .2) P(xx, yy, 2);
      VL(x0, top, BASE - top, 6); VL(x0 + 1, top, BASE - top, 4); R(x1 - 3, top, 3, BASE - top, 2);
      R(x0 - 1, top - 2, w + 2, 3, 5); HL(x0 - 1, top - 2, w + 2, 7);                     // corniche
      const haut = o.enseigne ? top + 18 : top + 9, bas = o.boutique || o.colonnes ? 256 : 268;
      if (o.enseigne) {                                                                   // grande enseigne sur la façade
        const tw = o.enseigne.length * 6 - 1;
        R(mid - (tw >> 1) - 4, top + 3, tw + 8, 11, 1); HL(mid - (tw >> 1) - 4, top + 3, tw + 8, 6); HL(mid - (tw >> 1) - 4, top + 13, tw + 8, 5);
        T5(mid - (tw >> 1), top + 5, o.enseigne, dark ? SIG : 8); glow(mid - (tw >> 1), top + 5, tw, 7, 10, .9);
      }
      const n = Math.max(1, Math.floor((w - 6) / 15)), pas = (w - 6) / n;
      for (let y = haut; y + 11 < bas; y += o.etage || 17) {
        HL(x0 + 2, y - 4, w - 5, 4);
        for (let i = 0; i < n; i++) win(Math.round(x0 + 3 + i * pas + (pas - 9) / 2), y, 9, 11, r, null, 6, 7, o.pl ?? .45);
      }
      if (o.toit === 'eau') waterTower(mid - 9, top - 2);
      else if (o.toit === 'antenne') { antenna(mid - 6, top - 2, 24); dish(mid + 8, top - 6); }
      else if (o.toit === 'clim') { acUnit(x0 + 5, top - 6); acUnit(x1 - 13, top - 6); }
      else if (o.toit === 'jardin') for (let xx = x0 + 6; xx < x1 - 5; xx += 10) bush(xx, top - 1, r.int(3, 5));
      else if (o.toit === 'horloge') {                                                    // tour de l'horloge
        R(mid - 9, top - 30, 18, 29, 4); VL(mid - 9, top - 30, 29, 6); R(mid + 6, top - 30, 3, 29, 2);
        for (let i = 0; i < 6; i++) HL(mid - 10 + i * 2, top - 31 - i, 20 - i * 4, i % 2 ? 5 : 6);
        ELL(mid, top - 18, 6, 6, 1); ELL(mid, top - 18, 5, 5, dark ? GR2 : GR1);
        VL(mid, top - 22, 4, 2); HL(mid, top - 18, 3, 2); P(mid, top - 18, 1);
        if (dark) glow(mid - 5, top - 23, 11, 11, 9, .8);
      } else if (o.toit === 'drapeau') {
        VL(mid, top - 34, 32, 6); P(mid, top - 35, 7);
        for (let j = 0; j < 9; j++) HL(mid + 1, top - 33 + j, 15 - (j === 0 || j === 8 ? 1 : 0), j < 3 ? SIG : j < 6 ? INK : SAT);
      }
      if (o.colonnes) {                                                                   // perron et colonnes
        R(x0 + 2, 258, w - 5, BASE - 258, 1); HL(x0 + 2, 257, w - 5, 6); HL(x0 + 2, 258, w - 5, 5);
        for (let xx = x0 + 6; xx < x1 - 8; xx += 12) { R(xx, 259, 4, BASE - 262, 5); VL(xx, 259, BASE - 262, 7); HL(xx - 1, 259, 6, 6); HL(xx - 1, BASE - 4, 6, 6); }
        R(mid - 6, 266, 12, BASE - 266, dark ? AMB : 2); D(mid - 6, 266, 12, BASE - 266, GR0, .5, 1, 0); if (dark) glow(mid - 6, 266, 12, BASE - 266, 9, .7);
        for (let k = 0; k < 3; k++) HL(x0 - 2 + k * 2, BASE - 3 + k, w + 4 - k * 4, k % 2 ? 4 : 6);
      } else if (o.boutique) shop(x0 + 2, w - 5, o.boutique, r, o.vitrine || {});
    };
    // Plaque de rue au nom du quartier, sur son poteau (x : son bord gauche)
    const plaque = (x, nom) => {
      const w = nom.length * 4 + 5, py = SW - 50;
      VL(x + 2, py + 9, SW - py - 9, 6); VL(x + 3, py + 9, SW - py - 9, 3); HL(x + 1, SW - 1, 4, 5);
      R(x, py, w, 9, 1); HL(x, py, w, 7); HL(x, py + 8, w, 6); VL(x, py, 9, 7); VL(x + w - 1, py, 9, 6);
      T3(x + 3, py + 2, nom, dark ? SIG : 8); glow(x + 3, py + 2, w - 6, 5, 6, .6);
    };
    // Grue de chantier : mât en treillis (de top jusqu'à pied), flèche, contrepoids, câble et crochet
    const grue = (x, top, bras = 48, pied = BASE, vif = false) => {
      const c1 = vif ? 7 : 5, c2 = vif ? 6 : 4;
      for (let y = top; y < pied; y++) { P(x, y, c1); P(x + 4, y, c2); if ((y - top) % 5 === 0) HL(x, y, 5, c1); }
      for (let y = top; y < pied - 5; y += 5) LN(x, y, x + 4, y + 5, c2);
      HL(x - 18, top - 2, bras + 22, 6); HL(x - 18, top - 1, bras + 22, 4);
      for (let xx = x - 18; xx < x + bras; xx += 4) LN(xx, top - 1, xx + 2, top - 4, 4);
      HL(x - 18, top - 4, bras + 22, 5);
      VL(x + 2, top - 14, 12, 5); LN(x + 2, top - 14, x - 17, top - 4, 4); LN(x + 2, top - 14, x + bras, top - 4, 4);
      R(x - 19, top - 1, 8, 6, 3); HL(x - 19, top - 1, 8, 5);
      R(x + 1, top + 1, 6, 5, 2); P(x + 3, top + 3, dark ? AMB : GR1);
      VL(x + bras - 6, top, 34, 3); R(x + bras - 8, top + 34, 5, 3, 5); P(x + bras - 6, top + 37, 6);
      feu(x + 2, top - 15, 5, .8);
    };
    // Serre : armature, vitres tramées, plantes dedans
    const serre = (x0, w, top) => {
      const r = RNG(x0 + top), x1 = x0 + w;
      for (let j = 0; j < 14; j++) HL(x0 + j, top - 14 + j, w - 2 * j, j ? 2 : 6);          // toit en pente des deux côtés
      for (let j = 0; j < 14; j++) { P(x0 + 13 - j, top - 1 - j, 6); P(x1 - 14 + j, top - 1 - j, 6); }
      R(x0, top, w, BASE - top, 1); D(x0, top, w, BASE - top, 3, .35);
      for (let xx = x0; xx < x1; xx += 9) VL(xx, top - 14 + Math.min(13, Math.abs(xx - x0 - (w >> 1)) >> 2), BASE - top + 14, 5);
      HL(x0, top, w, 6); HL(x0, 262, w, 5);
      for (let xx = x0 + 3; xx < x1 - 3; xx += 6) { const hh = r.int(5, 14); for (let k = 0; k < hh; k++) P(xx + (k % 3) - 1, BASE - 2 - k, k < 2 ? 5 : r() < .3 ? 8 : SAT); }
      if (dark) for (let xx = x0 + 10; xx < x1 - 10; xx += 24) { P(xx, top + 6, AMB); glow(xx - 2, top + 6, 5, 3, 12, .5); }
    };
    // Arène (étape 6 du plan) : pour l'instant le stade, ses arcades et deux pylônes de projecteurs
    // Le stade de l'arène (étape 6), éteint : dans la rue. Ses lumières sont dessinées à part, seules sur le plan
    // (lumieresArene), et la page les allume par-dessus pendant un match. Une grande porte au milieu, sous l'enseigne, et
    // au-dessus le tableau du score (VILLE_ARENE.tableau), écran noir.
    const STADE = [20, 560], MILIEU = (STADE[0] + STADE[1]) >> 1;
    const toitStade = x => Math.round(204 + 34 * Math.pow(2 * (x - STADE[0]) / (STADE[1] - STADE[0]) - 1, 2));
    const arcades = () => { const l = []; for (let x = STADE[0] + 14; x < STADE[1] - 16; x += 15) if (x + 9 < MILIEU - 12 || x > MILIEU + 12) l.push(x); return l; };
    const pylones = [STADE[0] + 26, STADE[1] - 28];
    const stade = () => {
      const [x0, x1] = STADE;
      for (let x = x0; x < x1; x++) {
        const top = toitStade(x);
        VL(x, top, BASE - top, 3); P(x, top, 7); P(x, top + 1, 5); P(x, top + 9, 4); P(x, top + 18, 4);
        if (bay(x, top + 4) < .3) P(x, top + 4, RED); if (bay(x + 2, top + 13) < .25) P(x, top + 13, RED);
      }
      for (const x of arcades()) { R(x, 264, 9, BASE - 264, 1); HL(x, 263, 9, 5); P(x + 4, 262, 6); }
      R(MILIEU - 9, 261, 19, BASE - 261, 1); HL(MILIEU - 10, 260, 21, 6); HL(MILIEU - 10, 259, 21, 5); VL(MILIEU, 261, BASE - 261, 2);   // la grande porte
      for (const px of pylones) {
        VL(px, 128, BASE - 128, 6); VL(px + 1, 130, BASE - 130, 3);
        for (let y = 140; y < BASE - 4; y += 8) { P(px - 1, y, 5); P(px + 2, y, 5); }
        R(px - 9, 118, 20, 10, 2); HL(px - 9, 118, 20, 6);
        for (let i = 0; i < 4; i++) for (let j = 0; j < 2; j++) R(px - 7 + i * 5, 120 + j * 4, 3, 2, 3);   // projecteurs éteints
      }
      const T = VILLE_ARENE.tableau, ty = T.y - DY;                                                 // le tableau du score, éteint
      R(T.x - 2, ty - 2, T.w + 4, T.h + 4, 5); HL(T.x - 2, ty - 2, T.w + 4, 6); R(T.x, ty, T.w, T.h, 1);
      VL(T.x + 8, ty + T.h + 2, 3, 5); VL(T.x + T.w - 9, ty + T.h + 2, 3, 5);
      const tw = 5 * 6 - 1;
      R(MILIEU - (tw >> 1) - 5, 244, tw + 10, 12, 1); HL(MILIEU - (tw >> 1) - 5, 244, tw + 10, RED); HL(MILIEU - (tw >> 1) - 5, 255, tw + 10, 5);
      T5(MILIEU - (tw >> 1), 246, 'ARENE', dark ? RED : 6); glow(MILIEU - (tw >> 1), 246, tw, 7, 10, .9);
    };
    // Un drapeau sur le toit pour chaque montée de rang (ville.py), du plus ancien (à gauche) au plus récent ; sa couleur suit le
    // rang (fer, bronze, argent, or, platine, diamant, ascendant, immortel, radiant).
    const RANGS = [GR0, 5, GR2, AMB, SIG, INK, SIG, RED, INK];
    const drapeaux = liste => {
      const n = Math.min(liste.length, 24);
      if (!n) return;
      const pas = n > 1 ? Math.min(20, 440 / (n - 1)) : 0, x0 = MILIEU - pas * (n - 1) / 2;
      liste.slice(-n).forEach((d, i) => {
        const x = Math.round(x0 + i * pas), top = toitStade(x), c = RANGS[Math.max(0, Math.min(8, Math.floor(((d.tier || 3) - 3) / 3)))];
        VL(x, top - 13, 13, 6);
        for (let j = 0; j < 4; j++) HL(x + 1, top - 13 + j, 6 - (j === 0 || j === 3 ? 1 : 0) - (i % 2 && j === 1 ? 1 : 0), c);   // le drapeau flotte
        if (i === n - 1) glow(x + 1, top - 13, 5, 4, 5, .5);
      });
    };
    // Le boulevard (étape 9) : la rue du mur, avec trois devantures de la vie de Phospho. Le kiosque à musique à la place
    // des étals : le matin qui suit une leçon de thérémine, Phospho y joue (le numéro de la leçon sur l'estrade). L'atelier
    // de couture à la place du fleuriste : en vitrine, la tenue du jour (la page pose son aperçu) ; au fond, un mannequin
    // sous un drap tant qu'il coud. Le cinéma est celui du mur : la page change sa marquise le soir et y fait la queue.
    const PETIT_PHOSPHO = ['.oooooo.', 'oeeeeeeo', 'oe.ee.eo', 'oeeeeeeo', 'oe....eo', '.oooooo.', '...oo...', '.ssssss.', 'ssssssss', 's.ssss.s',
      '..ssss..', '..l..l..', '..l..l..', '.ll..ll.'];
    const petitPhospho = (x, yb, col) => {                              // Phospho en pixels, sa tête-écran au-dessus d'un sweat
      PETIT_PHOSPHO.forEach((row, j) => { for (let i = 0; i < row.length; i++) {
        const c = { o: 5, e: dark ? SIG : 8, s: col, l: 3 }[row[i]];
        if (c != null) P(x + i, yb - PETIT_PHOSPHO.length + j, c);
      } });
      P(x + 2, yb - 12, 1); P(x + 5, yb - 12, 1); HL(x + 3, yb - 10, 2, 1);                 // ses yeux et sa bouche, sur l'écran
      VL(x + 4, yb - PETIT_PHOSPHO.length - 3, 3, 6); P(x + 4, yb - PETIT_PHOSPHO.length - 4, dark ? AMB : 7);   // l'antenne
      if (dark) glow(x + 1, yb - 13, 6, 3, 5, .6);
    };
    const kiosqueMusique = (x, d) => {
      const K = VILLE_BOULEVARD.kiosque, w = K.w, x1 = x + w - 1, sol = BASE, haut = sol - 34;
      R(x, sol - 6, w, 6, 4); HL(x, sol - 6, w, 6); HL(x, sol - 1, w, 2);                      // l'estrade
      for (let i = 0; i < w; i += 3) P(x + i, sol - 4, 5);
      for (const cx of [x + 2, x + 13, x + 24, x1 - 2]) { VL(cx, haut + 6, sol - 6 - haut - 6, 6); VL(cx + 1, haut + 6, sol - 6 - haut - 6, 3); }   // colonnes
      for (let i = 0; i < 6; i++) HL(x + 6 - i, haut + i, w - 12 + 2 * i, i === 5 ? 6 : 4);   // le toit, en pente
      R(x - 2, haut + 6, w + 4, 2, 5); HL(x - 2, haut + 6, w + 4, 6);
      VL(x + (w >> 1), haut - 5, 5, 6); P(x + (w >> 1), haut - 6, dark ? AMB : 7);            // l'épi du toit
      for (let i = 0; i < w; i += 4) { P(x + i, haut + 9, dark ? AMB : 7); if (dark) glow(x + i, haut + 9, 1, 1, 3, .4); }   // guirlande sous le toit
      const t = d && d.lecons ? 'LECON ' + d.lecons : 'KIOSQUE';
      T3(x + ((w - (t.length * 4 - 1)) >> 1), sol - 6 + 1, t, dark ? AMB : 8);
      if (dark) glow(x + 2, sol - 5, w - 4, 4, 4, .4);
      if (d && d.kiosque) {                                                                      // il joue : lui et son thérémine
        const px = x + 10;
        petitPhospho(px, sol - 6, GR0);
        R(px + 12, sol - 13, 6, 7, 5); HL(px + 12, sol - 13, 6, 7); VL(px + 17, sol - 23, 10, 7); for (let i = 0; i < 3; i++) P(px + 11 - i, sol - 11, 6);   // le thérémine, son antenne, sa boucle
        P(px + 9, sol - 9, GR2);                                                                 // sa main près de l'antenne
      }
    };
    const atelierCouture = (x, d) => {
      const w = 32, y = 244, V = VILLE_BOULEVARD.vitrine, vy = V.y - DY;
      R(x, y, w, BASE - y, 3); VL(x, y, BASE - y, 5); VL(x + w - 1, y, BASE - y, 2);
      R(x, y, w, 7, 1); HL(x, y + 7, w, 5);                                                     // l'enseigne
      T3(x + 2, y + 1, 'COUTURE', dark ? AMB : 8); if (dark) glow(x + 2, y + 1, 27, 5, 6, .6);
      R(x + 2, y + 9, w - 4, BASE - y - 10, 5); HL(x + 2, y + 9, w - 4, 4); R(V.x - 2, vy - 2, V.w + 4, V.h + 3, 6);   // la vitrine, éclairée : la tenue (noire) s'y voit
      if (dark) glow(V.x - 2, vy - 2, V.w + 4, V.h + 3, 6, .5);
      VL(V.x + (V.w >> 1), vy + V.h - 2, BASE - vy - V.h + 1, 5); HL(V.x + 2, BASE - 2, V.w - 4, 5);   // le pied du mannequin (la tenue : la page)
      if (d && d.couture) {                                                                      // au fond, le mannequin sous son drap
        const mx = x + w - 11, top = y + 12;
        for (let j = 0; j < BASE - 3 - top; j++) { const ww = j < 3 ? 3 + j : 6 + (j > 10 ? 1 : 0); HL(mx + 4 - (ww >> 1), top + j, ww, j % 4 === 3 ? GR1 : GR2); }
        VL(mx + 4, BASE - 3, 2, 5);
      }
    };
    // Les dessins seuls du boulevard pour la page : 'marquise' (son texte), 'note' (une note de musique qui monte).
    const spriteBoulevard = (partie, texte) => {
      on(3, DY);
      if (partie === 'marquise') {
        const M = VILLE_BOULEVARD.marquise, y = M.y - DY, t = String(texte || '').slice(0, 14);
        R(M.x, y, M.w, M.h, GR1); HL(M.x, y, M.w, GR2);
        T3(M.x + ((M.w - (t.length * 4 - 1)) >> 1), y + 2, t, 1);
      } else if (partie === 'note') {
        on(3, 0);
        SPR(1, 1, ['..AA', '..A.', '..A.', 'AAA.', 'AA..']);
        glow(1, 1, 4, 5, 3, .6);
      }
      applyGlow();
    };
    // Les jardins (étape 10) : ils poussent avec tes jours de musique d'affilée (ville.py : pousse, un cran par jour de musique
    // qui suit un jour de musique ; le compte ne descend jamais). Plein à JARDIN_PLEIN : les arbres à leur taille, le lierre en
    // haut des façades, les fleurs tout le long du trottoir. La série en cours sur un panneau ; l'allée des disques d'or.
    const JARDIN_PLEIN = 90;
    const lierre = (x, w, top, g, seed) => {                             // de la boutique vers le toit, plus haut à mesure qu'ils poussent
      const r = RNG(seed), bas = BASE - 30, haut = Math.round((bas - top - 4) * g);
      if (haut < 3) return;
      for (let vx = x + 3; vx < x + w - 2; vx += 7 + r.int(0, 4)) {
        const h = Math.round(haut * (.6 + .4 * r()));
        for (let j = 0; j < h; j++) {
          const xx = vx + (Math.floor(j / 5) % 2 ? 1 : 0), y = bas - j;
          P(xx, y, 3);
          if (j % 3 === 1) { P(xx - 1, y, r() < .5 ? SAT : 6); if (r() < .5) P(xx + 1, y - 1, SAT); }
        }
      }
    };
    const fleurs = n => {                                                // une fleur par jour de pousse, au pied des façades
      const r = RNG(77), E = VILLE_ESCALATOR, couleurs = [AMB, RED, SIG, 7, AMB];
      for (let i = 0, k = 0; i < Math.min(n, 80) && k < 400; k++) {
        const x = r.int(6, W - 8);
        if ((x > E.x - 4 && x < E.x + E.w + 4) || x > 498 || (x > 262 && x < 396)) continue;   // ni sur l'escalator, ni dans l'allée, ni devant la serre
        VL(x, BASE - 3, 3, SAT); P(x, BASE - 4, couleurs[i % couleurs.length]); if (i % 3 === 0) P(x + 1, BASE - 2, 6);
        i++;
      }
    };
    const panneauSerie = (x, n) => {                                     // la série en cours, sur un panneau de jardin
      const t = (n || 0) + (n === 1 ? ' JOUR' : ' JOURS'), w = t.length * 4 + 5, y = BASE - 22;
      VL(x + (w >> 1), y + 9, BASE - y - 9, 3); VL(x + (w >> 1) + 1, y + 9, BASE - y - 9, 2);
      R(x, y, w, 9, 4); HL(x, y, w, 6); HL(x, y + 8, w, 3);
      T3(x + 3, y + 2, t, dark ? AMB : 8); if (dark) glow(x + 3, y + 2, w - 5, 5, 5, .5);
    };
    const disquesOr = (x0, liste) => {                                   // l'allée des disques d'or : un par numéro 1 du dimanche
      const n = Math.max(1, liste.length), pas = Math.min(11, Math.floor((W - 4 - x0) / n));
      for (let i = 0; i < n; i++) {
        const x = x0 + i * pas, d = liste[i];
        R(x, BASE - 9, 7, 9, 4); HL(x, BASE - 9, 7, 6); HL(x, BASE - 1, 7, 2);                         // le socle
        if (!d) { HL(x + 2, BASE - 11, 3, 5); continue; }                                              // il attend son premier numéro 1
        const cy = BASE - 15;
        for (let yy = -3; yy <= 3; yy++) for (let xx = -3; xx <= 3; xx++) { const q = xx * xx + yy * yy; if (q <= 10) P(x + 3 + xx, cy + yy, q <= 1 ? 1 : q <= 3 ? 5 : AMB); }
        if (dark) glow(x, cy - 3, 7, 7, i === n - 1 ? 9 : 5, i === n - 1 ? .8 : .4);                // le dernier brille plus
      }
    };
    // Le panneau de la mairie (étape 7, en simple) : l'arrêté du jour (ville.py, phospho_ville.toml), sur un panneau d'affichage
    // posé devant elle. 5 lignes de 23 lettres, coupées entre les mots.
    const panneauMairie = (x, d) => {
      const w = 98, h = 46, y = BASE - 8 - h, n = Math.floor((w - 6) / 4), lignes = [];
      for (const mot of String((d && d.texte) || '').split(' ')) {
        const l = lignes.length ? lignes[lignes.length - 1] : null;
        if (l != null && (l + ' ' + mot).length <= n) lignes[lignes.length - 1] = l + ' ' + mot; else lignes.push(mot.slice(0, n));
      }
      for (const lx of [x + 10, x + w - 11]) { VL(lx, y + h, BASE - y - h, 5); VL(lx + 1, y + h, BASE - y - h, 3); }   // ses pieds
      R(x - 1, y - 1, w + 2, h + 2, 5); HL(x - 1, y - 1, w + 2, 6); R(x, y, w, h, 2);
      R(x, y, w, 8, 1); HL(x, y + 8, w, 5);
      const titre = d && d.numero ? 'ARRETE N ' + d.numero : 'ARRETE DU JOUR';
      T3(x + 3, y + 2, titre, dark ? AMB : 8);
      if (dark) glow(x + 3, y + 2, titre.length * 4, 5, 5, .5);
      lignes.slice(0, 5).forEach((l, i) => T3(x + 3, y + 11 + i * 7, l, dark ? INK : 8));
      if (dark) glow(x, y + 10, w, h - 10, 6, .25);
    };
    // La statue de ton agent du mois (ville.py, comme la figurine de la chambre), devant l'arène, son nom sur le socle.
    const STATUE = ['....##....', '...####...', '...####..#', '....##...#', '..######.#', '.########.', '#.######..', '#.######..',
      '#.######..', '..######..', '..######..', '...####...', '...####...', '..##..##..', '..##..##..', '.##....##.', '.##....##.', '.##....##.', '##......##'];
    const statue = (x, s) => {
      const nom = s && s.nom ? s.nom.slice(0, 8) : '?', w = Math.max(18, nom.length * 4 + 5), yb = BASE;
      R(x - (w >> 1), yb - 13, w, 13, 4); HL(x - (w >> 1) - 1, yb - 13, w + 2, 6); HL(x - (w >> 1), yb - 1, w, 5);
      T3(x - ((nom.length * 4 - 1) >> 1), yb - 10, nom, dark ? AMB : 8); glow(x - ((nom.length * 4 - 1) >> 1), yb - 10, nom.length * 4, 5, 5, .5);
      if (!s) return;
      const h = STATUE.length * 2, haut = yb - 13 - h;                                                 // deux fois plus grande que les passants
      const plein = new Set();
      STATUE.forEach((row, j) => { for (let i = 0; i < row.length; i++) if (row[i] === '#') for (let dx = 0; dx < 2; dx++) for (let dy = 0; dy < 2; dy++) plein.add((x - 10 + i * 2 + dx) + ',' + (haut + j * 2 + dy)); });
      for (const k of plein) { const [px, py] = k.split(',').map(Number); for (const [ax, ay] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) if (!plein.has((px + ax) + ',' + (py + ay))) P(px + ax, py + ay, 1); }   // un contour sombre : elle se détache des arcades
      STATUE.forEach((row, j) => { for (let i = 0; i < row.length; i++) if (row[i] === '#') R(x - 10 + i * 2, haut + j * 2, 2, 2, i < 7 ? AMB : 5); });   // en or, l'ombre à droite
      if (dark) glow(x - 10, haut, 20, h, 10, .35);
    };
    // Les lumières de l'arène, seules sur le plan 3 (la page les pose par-dessus la rue) : 'stade' (arcades, grande porte,
    // couronne du toit), 'projecteurs' (têtes et faisceaux), 'score' (l'écran du tableau, avec son texte).
    const lumieresArene = (partie, texte) => {
      on(3, DY);
      if (partie === 'stade') {
        const E = VILLE_ESCALATOR, libre = (x, w) => x + w + 6 <= E.x || x >= E.x + E.w + 6;         // rien par-dessus l'escalator (ni le halo)
        for (const x of arcades()) if (libre(x, 9)) { R(x + 1, 266, 7, BASE - 266, GR0); D(x + 1, 266, 7, BASE - 266, AMB, .3); glow(x + 1, 266, 7, BASE - 266, 6, .4); }
        R(MILIEU - 8, 262, 17, BASE - 262, GR0); D(MILIEU - 8, 262, 17, BASE - 262, AMB, .45); VL(MILIEU, 262, BASE - 262, 5); glow(MILIEU - 8, 262, 17, BASE - 262, 10, .6);
        for (let x = STADE[0] + 3; x < STADE[1] - 3; x += 6) if (libre(x - 4, 9)) { P(x, toitStade(x) - 1, INK); glow(x, toitStade(x) - 1, 1, 1, 4, .5); }
      } else if (partie === 'projecteurs') {
        for (const px of pylones) {
          for (let i = 0; i < 4; i++) for (let j = 0; j < 2; j++) { R(px - 7 + i * 5, 120 + j * 4, 3, 2, INK); glow(px - 7 + i * 5, 120 + j * 4, 3, 2, 8, .6); }
          const bx = px + (MILIEU - px) * .8, by = 214, L = Math.hypot(bx - px, by - 124), sens = Math.sign(MILIEU - px);
          for (let s = 0; s < L; s++) {
            const t = s / L, cx = px + (bx - px) * t, cy = 124 + (by - 124) * t, w = 2 + 12 * t;
            for (let k = -w; k <= w; k++) {
              const x = Math.round(cx + k * .6), y = Math.round(cy - k * .8 * sens);
              if (bay(x, y) < .2 * (1 - .65 * t)) P(x, y, dark ? 8 : 7);
            }
          }
        }
      } else if (partie === 'score') {
        const T = VILLE_ARENE.tableau, ty = T.y - DY, t = String(texte || '');
        R(T.x, ty, T.w, T.h, 2); R(T.x + 1, ty + 1, T.w - 2, T.h - 2, 1);
        const m = t.match(/^(\d+)-(\d+)$/);
        if (m) {
          const ga = m[1].length * 6 - 1, cx = T.x + (T.w >> 1);
          T5(cx - 5 - ga, ty + 4, m[1], dark ? SIG : 8); T5(cx + 6, ty + 4, m[2], dark ? RED : 8); HL(cx - 2, ty + 7, 5, dark ? INK : 7);
          glow(T.x + 4, ty + 4, T.w - 8, 7, 6, .6);
        } else if (t) {
          const tw = t.length * 6 - 1;
          T5(T.x + ((T.w - tw) >> 1), ty + 4, t, dark ? INK : 8); glow(T.x + ((T.w - tw) >> 1), ty + 4, tw, 7, 6, .6);
        }
      }
      applyGlow();
    };
    // Le feu d'artifice d'une victoire : 3 planches (ambre, couleur du thème, rouge), 8 images chacune (l'éclat grandit, retombe,
    // s'éteint). Une seule planche par couleur pour tous les feux, comme les marches des escalators.
    const feuArtifice = () => {
      on(3, 0);
      const F = VILLE_ARENE.feu, rayons = [2, 7, 13, 18, 22, 25, 27, 28];
      [AMB, SIG, RED].forEach((col, c) => {
        const r0 = RNG(41 + c);
        for (let f = 0; f < F.images; f++) {
          const cx = f * F.w + (F.w >> 1), cy = c * F.h + (F.h >> 1) - 2, r = rayons[f], chute = Math.round(f * f * .08);
          if (f === 0) { R(cx - 1, cy - 2, 3, 5, INK); R(cx - 2, cy - 1, 5, 3, INK); glow(cx - 2, cy - 2, 5, 5, 8, 1.2); continue; }
          for (let a = 0; a < 16; a++) {
            if (f === 7 && r0() < .45) continue;                                                       // les dernières étincelles
            const ang = a * Math.PI / 8 + c * .2, co = Math.cos(ang), si = Math.sin(ang), x = Math.round(cx + r * co), y = Math.round(cy + r * si + chute);
            P(x, y, f <= 1 ? INK : f <= 4 ? col : f <= 5 ? 6 : 4);
            if (f >= 2 && f <= 5) for (const k of [3, 6]) P(Math.round(cx + (r - k) * co), Math.round(cy + (r - k) * si + chute * (1 - k / 12)), k === 3 ? (f <= 3 ? col : 6) : 5);
            if (f <= 4) glow(x, y, 1, 1, 4, .55);
            if (f >= 3 && f <= 4 && a % 2) P(Math.round(cx + (r * .55) * co), Math.round(cy + (r * .55) * si), INK);   // un second cercle, plus petit
          }
        }
      });
      applyGlow();
    };
    // La foule qui entre dans l'arène pendant un match : 6 passants (comme ceux de la rue), en marche puis pieds joints.
    const fouleArene = () => {
      on(3, 0);
      const F = VILLE_ARENE.foule, manteaux = [7, SAT, RED, 6, AMB, GR0], tetes = [GR2, GR1, 7, GR2, GR0, GR1], jambes = [3, 4, 2, 5, 3, 4];
      for (let k = 0; k < F.gens; k++) for (let f = 0; f < F.images; f++) {
        const x = k * F.w + 1, yb = (f + 1) * F.h - 1, rows = f ? PS : PW;
        rows.forEach((row, j) => { for (let i = 0; i < 4; i++) { const c = { h: tetes[k], c: manteaux[k], l: jambes[k] }[row[i]]; if (c != null) P(x + i, yb - 10 + j, c); } });
        if (k % 2) HL(x + 1, yb - 10, 2, 3);
        if (k === 2 || k === 5) P(x + 1, yb - 8, RED);                                                // une écharpe aux couleurs de l'arène
      }
    };
    // Maison de Phospho (Chez Phospho, étape 11) : petite maison à toit pointu, fenêtres allumées, sa tête-écran au-dessus de la porte
    const maison = (x0, w, top) => {
      const x1 = x0 + w, mid = x0 + (w >> 1), r = RNG(707);
      R(x0, top, w, BASE - top, 4); VL(x0, top, BASE - top, 6); R(x1 - 3, top, 3, BASE - top, 2);
      for (let yy = top + 3; yy < BASE; yy += 4) for (let xx = x0 + 2; xx < x1 - 3; xx++) if (bay(xx, yy) < .15) P(xx, yy, 3);
      const hr = (w >> 1) + 4;
      for (let j = 0; j < hr - 2; j++) { HL(x0 - 4 + j, top - j, w + 8 - 2 * j, j % 4 === 0 ? 5 : 6); P(x0 - 4 + j, top - j, 7); }
      R(x1 - 20, top - hr + 4, 7, 18, 3); HL(x1 - 21, top - hr + 4, 9, 6);                 // cheminée
      if (dark) smoke(x1 - 17, top - hr + 1, 18, 7, 5);
      win(x0 + 10, top + 10, 12, 14, r, dark, 6, 7); win(x1 - 22, top + 10, 12, 14, r, dark, 6, 7);
      ELL(mid, top - 12, 5, 5, 1); ELL(mid, top - 12, 4, 4, dark ? AMB : 2); if (dark) glow(mid - 4, top - 16, 9, 9, 9, .8);   // œil-de-bœuf
      R(mid - 7, BASE - 26, 14, 26, 5); R(mid - 6, BASE - 25, 12, 25, 2); P(mid + 3, BASE - 13, AMB);    // porte
      R(mid - 6, BASE - 37, 12, 9, 5); R(mid - 5, BASE - 36, 10, 7, 1); P(mid - 3, BASE - 34, SIG); P(mid + 2, BASE - 34, SIG); HL(mid - 2, BASE - 32, 4, SIG);   // sa tête
      glow(mid - 5, BASE - 36, 10, 7, 8, .8);
      R(x0 + 6, BASE - 14, 6, 8, 5); HL(x0 + 6, BASE - 14, 6, 7); VL(x0 + 8, BASE - 6, 6, 5);   // boîte aux lettres
    };
    // Chez Phospho (étape 11) : par ses fenêtres, sa chambre. À gauche, le tableau de gare ; à droite, la cheminée et son
    // feu (la page le fait vaciller par-dessus : villePixels(false, ph, 'chez', { partie: 'feu' })).
    const fenetresPhospho = (x0, w, top, seulFeu) => {
      const a = x0 + 10, b = x0 + w - 22, y = top + 10;
      const feu = () => { R(b + 4, y + 9, 4, 3, AMB); P(b + 5, y + 8, RED); P(b + 6, y + 9, INK); P(b + 4, y + 11, RED); if (dark) glow(b + 1, y + 1, 10, 12, 8, .9); };
      if (seulFeu) { feu(); return; }
      R(a + 1, y + 1, 10, 12, 1); R(a + 2, y + 3, 8, 6, 2); HL(a + 2, y + 3, 8, 4);
      for (let i = 0; i < 4; i++) { P(a + 3 + 2 * i, y + 5, dark ? AMB : 7); P(a + 3 + 2 * i, y + 7, dark ? INK : 7); }   // les palettes du tableau de gare
      HL(a + 1, y + 12, 10, 3);
      R(b + 1, y + 1, 10, 12, 1); R(b + 2, y + 6, 8, 7, 4); HL(b + 1, y + 6, 10, 6); R(b + 4, y + 8, 4, 4, 1);   // la cheminée
      R(b + 4, y + 10, 4, 2, 5); P(b + 5, y + 10, RED);                                                         // les braises (le feu : la page)
      if (dark) glow(b + 1, y + 6, 10, 7, 5, .35);
    };
    // Tour d'un artiste (étape 4, données de ville.py), dans le quartier d'affaires. t : { nom, lumiere (0 à 1), etat : normal,
    // mois (tour toute allumée, antenne), chantier (échafaudage et grue), oublie (éteinte, lierre) }.
    // Sa forme et ses fenêtres sont tirées avec son nom : elles restent les mêmes d'un jour à l'autre. Quatre formes :
    // verre (fenêtres en grille), bandes (vitrages en rubans, un peu plus large), gradins (couronne en retraits), biseau (toit coupé en pente).
    // haut : où est le bandeau du nom (sous la couronne ou le biseau) ; loin : tour de derrière (arêtes plus sombres).
    const FORMES = { verre: { haut: 0, plus: 0 }, bandes: { haut: 0, plus: 10 }, gradins: { haut: 16, plus: 4 }, biseau: { haut: 18, plus: 2 } };
    const formeDe = nom => {
      let seed = 7;
      for (const ch of nom || '') seed = (seed * 31 + ch.charCodeAt(0)) >>> 0;
      return { seed, forme: Object.keys(FORMES)[seed % 4] };
    };
    const tourArtiste = (x0, w, top, t, loin) => {
      const { seed, forme } = formeDe(t.nom), r = RNG(seed), x1 = x0 + w, mid = x0 + (w >> 1);
      const mois = t.etat === 'mois', oublie = t.etat === 'oublie', chantier = t.etat === 'chantier';
      const lits = mois ? (dark ? [8, 8, INK, AMB, 8, 7] : [8, 7, GR1, 8]) : dark ? [7, 7, 7, 8, GR1, AMB, GR0] : [7, 7, 6, GR0, 6];
      const part = mois ? .95 : oublie ? 0 : Math.max(.06, (t.lumiere || 0) * (dark ? .62 : .35));
      const haut = top + FORMES[forme].haut, arete = loin ? 5 : 6;
      // La silhouette : la couronne en gradins ou le toit en biseau, au-dessus du bandeau
      if (forme === 'gradins') {
        R(x0 + 8, top, w - 16, 8, 2); HL(x0 + 8, top, w - 16, arete); R(x0 + 4, top + 8, w - 8, 8, 2); HL(x0 + 4, top + 8, w - 8, arete - 1);
        for (let xx = x0 + 10; xx < x1 - 10; xx += 5) P(xx, top + 3, r() < part ? r.pick(lits) : 1);
        for (let xx = x0 + 6; xx < x1 - 6; xx += 5) P(xx, top + 11, r() < part ? r.pick(lits) : 1);
      } else if (forme === 'biseau') {
        for (let xx = x0; xx < x1; xx++) { const yy = top + Math.round((xx - x0) * FORMES.biseau.haut / w); VL(xx, yy, haut - yy, 2); P(xx, yy, arete); }
        for (let xx = x0 + 3; xx < x1 - 3; xx += 4) { const yy = top + Math.round((xx - x0) * FORMES.biseau.haut / w) + 4; if (yy < haut - 3) R(xx, yy, 2, haut - 2 - yy, r() < part * .7 ? r.pick(lits) : 1); }
      }
      R(x0, haut, w, BASE - haut, 2); VL(x0, haut, BASE - haut, arete); VL(x0 + 1, haut, BASE - haut, loin ? 3 : 4); R(x1 - 3, haut, 3, BASE - haut, 1);
      // Les vitrages
      for (let yy = haut + 14; yy < 266; yy += 5) {
        HL(x0 + 2, yy + 4, w - 5, 3);
        if (forme === 'bandes') {                                                                    // rubans : des pans allumés de 6 à 14 pixels
          for (let xx = x0 + 4; xx < x1 - 4;) {
            const lg = Math.min(x1 - 4 - xx, r.int(6, 14));
            if (r() < part) { const c = r.pick(lits); HL(xx, yy, lg, c); HL(xx, yy + 1, lg, c); if (c === AMB || c === 8 || mois) glow(xx, yy, lg, 2, 5, mois ? .45 : .25); }
            else { HL(xx, yy, lg, 1); HL(xx, yy + 1, lg, 1); }
            xx += lg + 1;
          }
        } else {
          for (let xx = x0 + 4; xx + 4 <= x1 - 4; xx += 6) {
            if (r() < part) { const c = r.pick(lits); R(xx, yy, 4, 3, c); if (c === AMB || c === 8 || mois) glow(xx, yy, 4, 3, 5, mois ? .45 : .3); }
            else R(xx, yy, 4, 3, 1);
          }
        }
      }
      if (forme === 'verre') for (let xx = x0 + 9; xx < x1 - 6; xx += 12) VL(xx, haut + 12, 266 - haut - 12, 3);   // montants du mur-rideau
      R(x0, haut, w, 11, 1); HL(x0, haut, w, oublie ? 4 : arete); HL(x0, haut + 10, w, 5);           // bandeau du nom
      const nom = (t.nom || '').slice(0, Math.floor((w - 3) / 4)), tw = nom.length * 4 - 1, tx = x0 + ((w - tw) >> 1);
      T3(tx, haut + 3, nom, oublie ? 4 : mois ? INK : dark ? SIG : 8);
      if (!oublie) glow(tx, haut + 3, tw, 5, mois ? 12 : 6, mois ? 1.2 : .6);
      if (mois) {                                                                                     // l'artiste du mois : antenne, couronne de lumière, arêtes allumées
        antenna(forme === 'biseau' ? x0 + 4 : mid, top - 1, 26); HL(x0 + 2, haut - 2, w - 4, INK); HL(x0 + 3, haut - 3, w - 6, 8);
        for (let k = 0; k < 4; k++) { P(x0 + 4 + k * ((w - 8) / 3 | 0), haut - 4, AMB); glow(x0 + 4 + k * ((w - 8) / 3 | 0), haut - 4, 1, 1, 7, .9); }
        VL(x0 + 1, haut + 11, BASE - haut - 24, 8); VL(x1 - 2, haut + 11, BASE - haut - 24, 8); glow(x0, haut - 4, w, 6, 18, 1);
      } else if (forme === 'verre' || forme === 'bandes') HL(x0 + 2, top - 1, w - 4, oublie ? 3 : 5);
      R(mid - 5, BASE - 13, 10, 13, 5); R(mid - 4, BASE - 12, 8, 12, oublie ? 1 : dark ? AMB : GR0);      // hall
      if (!oublie && dark) glow(mid - 4, BASE - 12, 8, 12, 8, .6);
      if (oublie) for (let yy = BASE - 1; yy > BASE - 1 - Math.round((BASE - haut) * .7); yy--)       // lierre
        for (let xx = x0; xx < x1; xx++) { const u = (xx - x0) / w, lim = .65 - (BASE - yy) / ((BASE - haut) * 1.4); if (u < lim && bay(xx, yy) < .45) P(xx, yy, bay(xx + 1, yy) < .2 ? 8 : bay(xx, yy) < .25 ? SAT : 5); }
      if (chantier) {                                                                                 // la suite de la tour, en échafaudage
        for (let yy = top - 30; yy < top; yy += 6) { HL(x0 + 1, yy, w - 2, 5); for (let xx = x0 + 1; xx < x1 - 1; xx += 8) LN(xx, yy, xx + 6, yy + 6 < top ? yy + 6 : top, 4); }
        VL(x0 + 1, top - 30, 30, 5); VL(x1 - 2, top - 30, 30, 5);
        grue(mid - 2, top - 58, Math.max(14, Math.min(40, W - 10 - mid)), top - 30, true);   // posée sur l'échafaudage, la flèche reste dans le quartier
      }
    };
    // Le quartier d'affaires : chaque parcelle a sa place sur la largeur (PLACES, de 0 à 1), pas rangée par taille ; les tours
    // se chevauchent. Les plus hautes sont derrière. Un nom ne doit jamais être caché : si une tour de devant arrive à moins de
    // 2 pixels sous le bandeau d'une tour de derrière, celle de derrière monte un peu. Rend les tours dans l'ordre du dessin.
    const PLACES = [.5, .15, .82, .34, .66, .05, .94, .24, .44, .74, .58];
    const placerTours = ts => {
      const items = ts.map(t => {
        // Des tours larges (46 à 70 pixels, plus si le nom est long) : elles se chevauchent
        const { seed, forme } = formeDe(t.nom), w = Math.min(84, Math.max(46 + (seed >>> 3) % 5 * 6, (t.nom || '').length * 4 + 9) + FORMES[forme].plus);
        const h = Math.round(80 + Math.max(0, Math.min(1, t.hauteur || 0)) * 170), c = 16 + (PLACES[t.parcelle % PLACES.length] ?? .5) * 612;
        return { t, forme, w, x: Math.round(Math.max(16, Math.min(628 - w, c - w / 2))), top: BASE - h };
      });
      items.sort((a, b) => a.top - b.top || a.t.parcelle - b.t.parcelle);   // les plus hautes d'abord : derrière
      for (let i = items.length - 2; i >= 0; i--) for (let j = i + 1; j < items.length; j++) {
        const a = items[i], b = items[j];                                   // a derrière, b devant
        const bandeauA = a.top + FORMES[a.forme].haut + 11;
        if (a.x < b.x + b.w && b.x < a.x + a.w && b.top < bandeauA + 2) a.top = Math.max(20, b.top - 2 - 11 - FORMES[a.forme].haut);
      }
      return items;
    };
    // Début et fin de chaque rue : le tablier du métro (et ses lianes), puis le trottoir, les réverbères, les passants,
    // la chaussée et ses reflets, les véhicules, le trottoir d'en face.
    // Le tablier, ses lianes et la station du quartier vont sur le plan 2 (derrière la rame), le reste de la rue sur le plan 3.
    // D(x) : la ligne du tablier à la colonne x du quartier (avant le décalage du plan), il monte et descend (villeTablier).
    const debutRue = (D, DY, seed, nom) => {
      on(2, DY);
      viaducPente(D);
      const rl = RNG(seed);
      for (let k = 0; k < 30; k++) { const vx = rl.int(8, W - 8), len = rl.int(4, 16), d = D(vx); if (rl() < .5) ELL(vx, d - 1, rl.int(1, 2), 1, 5); for (let j = 0; j < len; j++) P(vx + (j % 5 === 4 ? 1 : 0), d + 9 + j, j < 2 ? 8 : j % 3 ? SAT : 5); }
      quai(QUAI, nom, D(QUAI));
      applyGlow();
      on(3, DY);
    };
    // Dans l'écran de la ville, le tablier monte et descend d'un quartier à l'autre (villeTablier, ville_calcul.js) : bien plus haut
    // que sur le mur, au-dessus des immeubles bas, derrière les hauts. La rame est dessinée à plat sur la ligne DECK_ECRAN
    // (VILLE_METRO_ECRAN avant que le dessin soit remonté de 22 lignes) ; la page la pose ensuite sur la pente, voiture par voiture.
    const DECK_ECRAN = VILLE_METRO_ECRAN + 22;
    const tablierDe = (k, DY) => x => Math.round(villeTablier(k * W + x)) - DY;
    // Le tablier en pente : le même que viaduct (ville_metro.js), colonne par colonne. Les piles restent aux mêmes places.
    const viaducPente = D => {
      for (let k = 0; k < 13; k++) {
        const cx = Math.round(42 + k * W / 13), d = D(cx);
        R(cx - 3, d + 9, 6, BASE - d - 9, 4); VL(cx - 3, d + 9, BASE - d - 9, 6); VL(cx + 2, d + 9, BASE - d - 9, 2);
        HL(cx - 5, d + 9, 10, 5); HL(cx - 4, d + 10, 8, 4);
        for (let yy = d + 14; yy < BASE - 2; yy += 5) { P(cx - 1, yy, 3); P(cx, yy, 3); }
        R(cx - 4, BASE - 4, 8, 4, 3); HL(cx - 4, BASE - 4, 8, 5);
        for (let i = 0; i < 9; i++) { VL(cx - 4 - i, D(cx - 4 - i) + 9, 9 - i, 4); VL(cx + 3 + i, D(cx + 3 + i) + 9, 9 - i, 3); }   // consoles
      }
      for (let x = 0; x < W; x++) {                                // poutre, croisillons tous les 8 pixels, garde-corps
        const d = D(x), u = x & 7, c = Math.round((u - 1) * 5 / 6);
        VL(x, d + 1, 8, 3); P(x, d, 6); P(x, d + 1, 5); P(x, d + 8, u ? 5 : 7); P(x, d + 9, 2);
        if (!u) VL(x, d + 2, 6, 5); else { P(x, d + 2 + c, 4); P(x, d + 7 - c, 4); }
        if (u === 4) VL(x, d - 2, 2, 4);
        P(x, d - 3, 5);
      }
    };
    // La station de chaque quartier, sur le tablier, au milieu (QUAI) : un auvent sur deux poteaux, le nom du quartier, une lampe.
    // La rame s'y arrête quand le morceau est en pause.
    const QUAI = 320;
    const quai = (x, nom, DK) => {
      const y = DK - 26, w = 92;
      R(x - (w >> 1), y, w, 3, 5); HL(x - (w >> 1), y, w, 7); HL(x - (w >> 1) + 2, y + 3, w - 4, 3);
      for (const px of [x - (w >> 1) + 4, x + (w >> 1) - 5]) { VL(px, y + 3, DK - y - 3, 5); VL(px + 1, y + 3, DK - y - 3, 3); }
      const tw = nom.length * 4 - 1;
      R(x - (tw >> 1) - 3, y - 9, tw + 6, 9, 1); HL(x - (tw >> 1) - 3, y - 9, tw + 6, 6);
      T3(x - (tw >> 1), y - 7, nom, dark ? SIG : 8); glow(x - (tw >> 1), y - 7, tw, 5, 6, .6);
      if (dark) for (const lx of [x - 24, x + 22]) { P(lx, y + 4, INK); glow(lx, y + 4, 2, 1, 10, .8); }
      HL(x - (w >> 1) + 6, DK - 1, w - 12, 6);                                                      // bord du quai
    };
    // La rame (étape 5) : le morceau en cours, son titre sur le flanc. villePixels(false, ph, 'rame', { texte, eteint }) la dessine
    // seule sur le plan 3, à plat, allumée ou éteinte (eteint : en pause) ; la page la découpe en voitures et les fait rouler sur
    // la pente (seulement par transform). Le titre reste lisible, lumières éteintes.
    const RAME_VOITURES = VILLE_RAME.voitures;
    const rame = (texte, eteint, DK = DECK_ECRAN, x0 = VILLE_RAME.x0) => {   // (DK, x0 : la rame du mur de la chambre, étape 11)
      const y = DK - 15;
      train(DK, x0, RAME_VOITURES, RNG(5), { eteint });
      const max = Math.floor((RAME_VOITURES * 66 - 10) / 4), t = String(texte || '').slice(0, max);
      for (let c = 0; c < RAME_VOITURES; c++) { const cx = x0 + c * 66; R(cx + 1, y + 9, 62, 5, 2); HL(cx + 1, y + 14, 62, 5); }
      T3(x0 + 5, y + 9, t, dark ? SIG : 8); glow(x0 + 5, y + 9, t.length * 4, 5, 6, .55);
      for (let c = 1; c < RAME_VOITURES; c++) { VL(x0 + c * 66 - 2, y + 3, 11, 2); VL(x0 + c * 66 - 1, y + 3, 11, 2); }   // les attelages coupent le texte
    };
    // Les escalators de la station (villeEscalators, ville_calcul.js) : la structure fixe, un module répliqué en zigzag du trottoir
    // au quai. Chaque volée a une bande sombre où la page pose les marches qui bougent (villeMarches) ; le verre laisse voir derrière.
    const escalators = (k, DY) => {
      const E = VILLE_ESCALATOR, { modules, entree } = villeEscalators(k), x0 = entree.x, x1 = entree.x + E.w - 1;
      for (const px of [x0 + 2, x1 - 2]) VL(px, modules[0].y - DY, BASE - (modules[0].y - DY), 4);       // deux montants, du quai au trottoir
      for (const m of modules.slice().reverse()) {                                                 // du bas vers le haut : chaque volée passe devant la main courante de celle du dessous
        const y0 = m.y - DY;
        for (let i = 0; i < E.w; i++) {
          const X = m.sens > 0 ? x0 + i : x1 - i, rampe = i >= E.palier && i < E.palier + E.haut;   // i : colonne du module qui monte vers la droite
          const ys = y0 + (i < E.palier ? E.haut : rampe ? E.haut + E.palier - i : 0);
          if (rampe) { R(X, ys - 4, 1, 5, 2); VL(X, ys + 1, 5, 4); P(X, ys + 6, 5); if (i % 6 === 3) P(X, ys + 3, 3); }   // bande des marches, poutre
          else { P(X, ys, 6); VL(X, ys + 1, 3, 4); P(X, ys + 4, 5); }                                                  // palier
          for (let y = ys - 11; y <= ys - 5; y++) if (bay(X, y) < .22) P(X, y, 3);                                     // le verre
          P(X, ys - 12, dark ? 7 : 6);                                                                                 // la main courante
        }
      }
      const ey = entree.y - DY, eh = entree.h, bas = modules[modules.length - 1], dh = Math.min(eh - 4, 14);
      const px = bas.sens > 0 ? x0 + 5 : x1 - 15;                                                    // la porte, sous le palier du bas
      R(x0, ey, E.w, eh, 3); HL(x0, ey, E.w, 6); HL(x0, ey + 1, E.w, 5); VL(x0, ey, eh, 5); VL(x1, ey, eh, 2);
      if (dh > 3) { R(px, BASE - dh, 11, dh, dark ? AMB : 6); VL(px + 5, BASE - dh, dh, 3); glow(px, BASE - dh, 11, dh, 8, .5); }
      if (eh >= 22) { const mx = bas.sens > 0 ? x1 - 12 : x0 + 5; R(mx, ey + 5, 8, 8, 1); T3(mx + 2, ey + 6, 'M', dark ? SIG : 8); glow(mx + 2, ey + 6, 3, 5, 5, .6); }
    };
    const finRue = o => {
      sidewalk();
      for (const [lx, sd] of o.lampes) lamp(lx, sd);
      for (const x of o.passants) person(x, SW, { umb: rp() < .12 });
      applyGlow();
      road(o.route || {}); reflections();
      devantSepare(() => devant(-1, -1));                                              // les véhicules roulent : la page les pose (villeTrafic)
    };
    // Le premier plan (le trottoir d'en face, ses potelets) : sur l'écran de la ville, il passe devant les véhicules qui roulent.
    // Dessiné dans la rue comme avant, et recopié seul sur le plan 1 (seulement ce que le dessin a changé) : la page le pose
    // par-dessus la circulation.
    const devantSepare = dessin => {
      const avant = I.slice(), D1 = plans[1];
      dessin(); applyGlow();
      for (let i = 0; i < I.length; i++) if (I[i] !== avant[i]) D1[i] = I[i];
    };
    // La planche des véhicules (villeTraficPlanche, ville_calcul.js) : chaque sorte dans sa case, sur un fond uni de la couleur
    // fond. murs.js la dessine deux fois (fonds 1 et 2) : ce qui ne change pas est le véhicule, ce qui suit le fond est la lumière
    // de ses phares sur la chaussée, le reste est vide.
    const vehiculesPlanche = (fond = 1) => {
      on(3, 0); R(0, 0, W, H, fond);
      const T = VILLE_TRAFIC;
      for (const [cle, c] of Object.entries(villeTraficPlanche())) {
        const [nom, v] = cle.split('|'), d = T.types[nom].dessin, sens = T.voies[+v].sens;
        if (d[0] === 'car') car(c.x, c.yb, sens, d[1], d[2], d[3], d[4] || {});
        else if (d[0] === 'bus') bus(c.x, c.yb, sens, d[1]);
        else if (d[0] === 'van') van(c.x, c.yb, sens, d[1]);
        else if (d[0] === 'scooter') scooter(c.x, c.yb, sens);
        else if (d[0] === 'cyclist') cyclist(c.x, c.yb);
      }
      applyGlow();
    };
    const RUES = [
      () => {                                                                             // 0 · le labo
        immeuble(14, 80, 150, 1001, { brique: true, toit: 'eau', boutique: 'ATELIER', vitrine: { items: 'k' } });
        immeuble(104, 66, 190, 1002, { toit: 'clim', boutique: 'PIECES', vitrine: { items: 'k', litc: 8 } });
        immeuble(182, 132, 112, 1003, { fond: 4, enseigne: 'LABO', toit: 'antenne', pl: .8, boutique: 'ENTREE', vitrine: { litc: 8, aw: null, items: 'k' } });
        immeuble(326, 70, 172, 1004, { toit: 'clim', boutique: 'CABLES', vitrine: { items: 'k' } });
        immeuble(408, 104, 140, 1005, { brique: true, toit: 'eau', boutique: 'SOUDURE', vitrine: { litc: AMB, items: 'k' } });
        tree(540, 30, 11, 31); tree(578, 26, 10, 32); tree(612, 30, 12, 33);
        return { lampes: [[60, -1], [176, 1], [320, -1], [470, 1], [596, -1]], passants: [44, 132, 150, 240, 262, 300, 380, 446, 560],
          route: { passage: 230 } };
      },
      d => {                                                                              // 1 · les artistes : une tour par artiste (étape 4)
        const ts = d && d.tours && d.tours.length ? d.tours.slice().sort((a, b) => a.parcelle - b.parcelle) : null;
        if (ts) {
          // Quartier d'affaires : largeur selon le nom (police de 3 x 5) et la forme, hauteur selon les écoutes (de 80 à 250 pixels),
          // place selon la parcelle, les plus hautes derrière (placerTours). Tout tient entre 16 et 628.
          const items = placerTours(ts);
          items.forEach((it, i) => tourArtiste(it.x, it.w, it.top, it.t, i < items.length - 1 && items.slice(i + 1).some(b => it.x < b.x + b.w && b.x < it.x + it.w)));
          return { lampes: [[12, 1], [214, -1], [420, 1], [632, -1]], passants: [30, 70, 150, 172, 214, 300, 330, 404, 480, 520, 590],
            route: { passage: 330 } };
        }
        // Sans les données de ville.py (serveur pas encore lu) : des tours sans nom
        f4(14, 70, 118, ''); f4(92, 92, 64, ''); f4(194, 62, 150, ''); f4(264, 92, 38, ''); f4(366, 70, 168, ''); f4(444, 82, 100, '');
        R(538, 262, 90, BASE - 262, 2); for (let x = 538; x < 628; x += 6) { VL(x, 260, BASE - 260, 5); P(x, 259, 7); }   // palissade du chantier
        T3(560, 270, 'CHANTIER', dark ? AMB : GR0); glow(560, 270, 31, 5, 6, .5);
        grue(566, 118, 50);
        return { lampes: [[86, 1], [258, -1], [438, 1], [600, -1]], passants: [30, 70, 150, 172, 214, 300, 330, 404, 480, 520],
          route: { passage: 330 } };
      },
      () => {                                                                             // 2 · la gare
        immeuble(14, 212, 150, 2001, { fond: 4, enseigne: 'GARE', toit: 'horloge', etage: 20, pl: .7, boutique: 'GRANDES LIGNES', vitrine: { litc: 8, aw: null, items: 'k' } });
        metro(238); kiosk(292); shelter(432);                                             // devant la station : la place reste ouverte
        tree(336, 26, 10, 22); tree(358, 30, 11, 21);                                     // à droite du quai : l'escalator
        immeuble(470, 74, 172, 2002, { brique: true, toit: 'eau', boutique: 'BILLETS', vitrine: { litc: 8 } });
        immeuble(552, 74, 140, 2003, { boutique: 'JOURNAUX', vitrine: { items: 'k' } });
        return { lampes: [[30, 1], [228, -1], [404, 1], [534, -1]], passants: [20, 60, 66, 110, 118, 150, 196, 204, 330, 360, 470, 500, 590],
          route: { passage: 110, mot: 'TAXI', motX: 420 } };
      },
      d => {                                                                              // 3 · la mairie (étape 7 : l'arrêté du jour)
        f1(14, 94);
        immeuble(118, 160, 128, 3001, { fond: 4, enseigne: 'MAIRIE', toit: 'drapeau', etage: 21, pl: .35, colonnes: true });   // le métro monte au-dessus du drapeau
        immeuble(288, 90, 156, 3002, { toit: 'clim', boutique: 'LIBRAIRIE', vitrine: { items: 'k' } });
        immeuble(388, 76, 180, 3003, { brique: true, boutique: 'BOULANGERIE', vitrine: { litc: AMB } });
        immeuble(474, 70, 150, 3004, { toit: 'eau', boutique: 'PRESSE', vitrine: { items: 'k' } });
        tree(574, 32, 12, 41); tree(612, 28, 11, 42);
        panneauMairie(126, d);
        return { lampes: [[112, 1], [284, -1], [468, 1], [596, -1]], passants: [40, 90, 150, 158, 176, 196, 238, 250, 320, 420, 500, 560],
          route: { passage: 180 } };
      },
      d => {                                                                              // 4 · l'arène (étape 6)
        stade();
        drapeaux((d && d.drapeaux) || []);
        statue(234, d && d.statue);
        tree(584, 30, 12, 51); tree(616, 26, 10, 52);
        return { lampes: [[16, 1], [176, -1], [400, 1], [600, -1]], passants: [60, 90, 96, 102, 200, 206, 212, 300, 306, 420, 426, 500],
          route: { passage: 270 } };
      },
      null,                                                                               // 5 · le boulevard : la rue du mur, sans le train
      d => {                                                                              // 6 · les jardins (étape 10)
        const g = Math.min(1, ((d && d.pousse) || 0) / JARDIN_PLEIN), arbre = (x, h, r, s) => tree(x, Math.round(h * (.55 + .45 * g)), Math.round(r * (.6 + .4 * g)), s);
        immeuble(14, 84, 168, 6001, { toit: 'jardin', boutique: 'COOP', vitrine: { items: 'f' } });
        immeuble(108, 96, 150, 6002, { brique: true, toit: 'jardin', boutique: 'CANTINE', vitrine: { litc: AMB } });
        lierre(14, 84, 168, g, 71); lierre(108, 96, 150, g, 72);
        arbre(222, 36, 13, 61); arbre(250, 30, 11, 62);
        serre(268, 124, 236);                                                            // sous la station : la rame descend au ras de la serre
        immeuble(418, 76, 186, 6003, { toit: 'jardin', boutique: 'GRAINES', vitrine: { items: 'f' } });
        lierre(418, 76, 186, g * .7, 73);
        arbre(518, 32, 12, 63); arbre(552, 26, 10, 64); arbre(586, 34, 13, 65); arbre(620, 28, 10, 66);
        fleurs((d && d.pousse) || 0);
        panneauSerie(204, d && d.serie);
        disquesOr(506, (d && d.disques) || []);
        return { lampes: [[102, 1], [306, -1], [500, 1]], passants: [30, 70, 120, 140, 200, 230, 330, 350, 440, 540, 600],
          route: {} };
      },
      () => {                                                                             // 7 · chez Phospho (étape 11)
        immeuble(14, 96, 136, 7001, { toit: 'eau', boutique: 'LAVERIE', vitrine: { litc: 8, items: 'k' } });
        immeuble(120, 74, 168, 7002, { brique: true, boutique: 'BOULANGERIE', vitrine: { litc: AMB } });
        maison(214, 84, 218); fenetresPhospho(214, 84, 218);
        immeuble(318, 90, 150, 7003, { toit: 'antenne', boutique: 'DISQUES', vitrine: { items: 'k' } });
        immeuble(418, 78, 178, 7004, { brique: true, boutique: 'EPICERIE', vitrine: { items: 'f' } });
        immeuble(506, 118, 128, 7005, { toit: 'clim', boutique: 'BAR', vitrine: { litc: 8 } });
        return { lampes: [[206, -1], [306, 1], [500, -1], [620, 1]], passants: [40, 70, 160, 250, 280, 360, 440, 452, 540, 580],
          route: { passage: 240 } };
      },
    ];
    const rueQuartier = (k, DECK, DY, rueDuMur, donnees) => {
      if (k === 'rame') { on(3, DY); rame(donnees && donnees.texte, donnees && donnees.eteint); applyGlow(); return; }
      if (k === 'arene') { lumieresArene(donnees && donnees.partie, donnees && donnees.texte); return; }   // les lumières de l'arène, seules
      if (k === 'feu') { feuArtifice(); return; }
      if (k === 'foule') { fouleArene(); return; }
      if (k === 'chez') { on(3, DY); fenetresPhospho(214, 84, 218, true); applyGlow(); return; }   // le feu de sa cheminée, seul
      if (k === 'boulevard') { spriteBoulevard(donnees && donnees.partie, donnees && donnees.texte); return; }
      if (k === 'vehicules') { vehiculesPlanche(donnees && donnees.fond); return; }                // la planche de la circulation
      if (k === 5) {                                                                     // le boulevard : la rue du mur, ses trois devantures (étape 9)
        rueDuMur(false, 2, tablierDe(5, DY), { sansEtals: true, sansVehicules: true });
        kiosqueMusique(VILLE_BOULEVARD.kiosque.x, donnees); atelierCouture(97, donnees); applyGlow();
        escalators(5, DY); plaque(4, QUARTIERS_NOMS[5]); applyGlow(); return;
      }
      debutRue(tablierDe(k, DY), DY, 900 + k, QUARTIERS_NOMS[k]);
      const o = RUES[k](donnees);
      escalators(k, DY);
      plaque(4, QUARTIERS_NOMS[k]);
      finRue(o);
    };
