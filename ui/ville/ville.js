(() => {
  const root = document.getElementById('ville');
  if (!root) return;
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  const plans = [...root.querySelectorAll('.vl-pl')];                       // du ciel (0) à la rue (4)
  const toiles = plans.slice(0, 3).map(el => el.querySelector('.vl-art'));  // ciel, nuages, ville du fond : le même dessin partout
  // La rue d'un quartier est en deux couches : le tablier du métro (derrière la rame) et la rue (devant). Trois cases chacune,
  // les mêmes quartiers dans le même ordre : la case k de la rue va avec la case k du tablier.
  const viaduc = plans[3], rue = plans[4], cases = [...rue.querySelectorAll('.vl-art')], tabliers = [...viaduc.querySelectorAll('.vl-art')];
  // Le premier plan (le trottoir d'en face) : trois cases aussi, la case k avec la case k de la rue ; il passe devant la circulation.
  const premier = root.querySelector('.vl-devant'), devants = [...premier.querySelectorAll('.vl-art')], trafic = document.getElementById('vl-trafic');
  const rameCv = document.getElementById('vl-rame');
  const escal = document.getElementById('vl-escal'), slots = [...escal.children];      // les marches des escalators, par case
  const liste = document.getElementById('vl-quartiers');

  // ── Les quartiers : le tour de la ville, de gauche à droite (PLAN_VILLE.md, partie 3). Après Chez Phospho, on revient au labo.
  // Chaque quartier a sa rue (window.chambre.villeRue, ui/chambre/ville_quartiers.js) ; le ciel, les nuages et la ville du fond
  // sont les mêmes partout.
  const QUARTIERS = ['Labo', 'Artistes', 'Gare', 'Mairie', 'Arène', 'Boulevard', 'Jardins', 'Chez Phospho'];
  const N = QUARTIERS.length;
  const COPIES = 4;                 // chaque toile porte 4 dessins bout à bout (de quoi couvrir un écran très large qui défile)
  // Ce que chaque plan parcourt quand on passe d'un quartier au suivant, en largeur de dessin : le ciel ne bouge pas,
  // la rue passe d'un écran entier (un quartier), la ville du fond et les nuages moins vite (parallaxe).
  const VITESSE = [0, .25, .5, 1];

  // Décalage d'un plan, en pixels d'écran, pour une position p (en quartiers, sans borne) : le dessin se répète bord à bord,
  // on reste donc dans la première largeur.
  function decalage(p, vitesse, largeur) {
    const d = Math.round(p * vitesse * largeur) % Math.round(largeur);
    return d < 0 ? d + Math.round(largeur) : d || 0;              // || 0 : jamais -0
  }
  // Le quartier d'une position : le plus proche, sur le tour.
  const mod = k => ((k % N) + N) % N;
  const quartierDe = p => mod(Math.round(p));
  // Le chemin le plus court d'un quartier à un autre, sur le tour (de -3 à +4 pour 8 quartiers).
  function chemin(de, vers) {
    let d = (((vers - de) % N) + N) % N;
    if (d > N / 2) d -= N;
    return d;
  }

  // On arrive chez Phospho la première fois ; ensuite, là où on était.
  let open = false, busy = false, anims = [], pos = N - 1, cible = N - 1, ici = -1, cle = null, ph = null, pal = null, timer = 0, raf = 0, molette = 0;
  const dansCase = new Map();                // case (canvas) -> ce qu'elle montre (quartier et version de ses données)
  // ── Les données des quartiers : GET /api/ville (ville.py), relu à l'ouverture puis toutes les 5 minutes.
  // SECTIONS : la partie de la réponse que lit chaque quartier (null : il n'en lit pas encore).
  const SECTIONS = [null, 'artistes', null, 'mairie', 'arene', 'boulevard', 'jardins', null];
  let etat = null, timerDonnees = 0;
  const donnees = q => (etat && SECTIONS[q] && etat[SECTIONS[q]]) || null;
  const cleCase = q => q + '|' + ((donnees(q) || {}).version || '');
  function charger() {
    fetch('/api/ville', { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).then(e => {
      if (!e || typeof e !== 'object') return;
      const avant = SECTIONS.map((_, q) => cleCase(q)).join();
      etat = e;
      if (open && SECTIONS.map((_, q) => cleCase(q)).join() !== avant) { placer(); prechauffer(); }   // une rue a changé : on la repeint
    }).catch(() => {});
  }

  // ── Les quartiers en bas de l'écran ──
  const items = QUARTIERS.map((nom, k) => {
    const li = document.createElement('li');
    const num = document.createElement('b');
    num.textContent = String(k + 1);
    li.append(num, nom);
    li.addEventListener('click', () => { if (open && !busy) allerA(k); });
    liste.append(li);
    return li;
  });

  // ── Le dessin : le même que le mur de la chambre (window.chambre.villePrete), calculé une fois par moment de la journée.
  // Repeint seulement quand le thème ou le moment change. Rend false si la chambre n'est pas encore prête.
  function dessiner() {
    const ch = window.chambre;
    if (!ch || !ch.villePrete || !ch.villePalette || !ch.villeTaille) return false;
    const p = ch.villePhase(), k = (document.body.classList.contains('valo') ? 'valo' : (document.body.dataset || {}).couleur || 'vert') + '-' + p;
    if (k === cle) return true;
    ph = p; pal = ch.villePalette(getComputedStyle(root));
    peindreMarches();
    const calques = ch.villePrete(ph), W = ch.villeTaille.W, H = ch.villeTaille.H;
    toiles.forEach((cv, n) => {
      if (cv.width !== W * COPIES || cv.height !== H) { cv.width = W * COPIES; cv.height = H; }
      const ctx = cv.getContext('2d'), L = calques[n], img = ctx.createImageData(W, H), d = img.data;
      for (let i = 0; i < W * H; i++) {
        if (!L[i]) continue;
        const c = pal[L[i] - 1];
        d[i * 4] = c[0]; d[i * 4 + 1] = c[1]; d[i * 4 + 2] = c[2]; d[i * 4 + 3] = 255;
      }
      ctx.clearRect(0, 0, cv.width, H);
      ctx.putImageData(img, 0, 0);
      for (let c = 1; c < COPIES; c++) ctx.drawImage(cv, 0, 0, W, H, c * W, 0, W, H);
    });
    cle = k;
    poserTrafic();                             // les véhicules aussi
    dansCase.clear();                          // les rues se repeignent aux nouvelles couleurs
    rameCle = null;                            // la rame aussi
    placer();
    prechauffer();
    return true;
  }
  // Peint des pixels du dessin (numéros de couleur, 0 vide) dans une toile, aux couleurs du thème.
  function peindrePixels(cv, L, W, H) {
    if (cv.width !== W || cv.height !== H) { cv.width = W; cv.height = H; }
    const ctx = cv.getContext('2d'), img = ctx.createImageData(W, H), d = img.data;
    for (let i = 0; i < W * H; i++) {
      if (!L[i]) continue;
      const c = pal[L[i] - 1];
      d[i * 4] = c[0]; d[i * 4 + 1] = c[1]; d[i * 4 + 2] = c[2]; d[i * 4 + 3] = 255;
    }
    ctx.putImageData(img, 0, 0);
  }
  // Peint la rue du quartier q dans une case (et son tablier dans la case d'en face). Calculée une fois par moment (environ 50 ms).
  function peindre(cv, q) {
    const ch = window.chambre, W = ch.villeTaille.W, H = ch.villeTaille.H, r = ch.villeRue(ph, q, donnees(q));
    peindrePixels(cv, r.rue, W, H);
    peindrePixels(tabliers[cases.indexOf(cv)], r.viaduc, W, H);
    peindrePixels(devants[cases.indexOf(cv)], r.devant, W, H);
    dansCase.set(cv, cleCase(q));
  }
  // Les cases montrent le quartier à l'écran et ses deux voisins de droite. Une case qui montre déjà le bon quartier est
  // gardée (on la remet à sa place dans la rangée), les autres sont repeintes.
  function remplir(q0) {
    if (!pal || !ph) return;
    const voulus = [0, 1, 2].map(i => mod(q0 + i)), cles = voulus.map(cleCase), libres = cases.filter(cv => !cles.includes(dansCase.get(cv)));
    const ordre = voulus.map((q, i) => cases.find(cv => dansCase.get(cv) === cles[i]) || (() => { const cv = libres.shift(); peindre(cv, q); return cv; })());
    ordre.forEach((cv, i) => {
      if (rue.children[i] !== cv) rue.insertBefore(cv, rue.children[i] || null);
      const t = tabliers[cases.indexOf(cv)], d = devants[cases.indexOf(cv)];
      if (viaduc.children[i] !== t) viaduc.insertBefore(t, viaduc.children[i] || null);
      if (premier.children[i] !== d) premier.insertBefore(d, premier.children[i] || null);
    });
    voulus.forEach((q, i) => poserCase(slots[i], q));
  }
  // Calcule au calme les rues qui ne le sont pas encore (une par moment libre) : le défilement ne les attend jamais.
  function prechauffer() {
    const ch = window.chambre, p = ph;
    if (!ch || !ch.villeRuePrete || !p) return;
    const reste = Array.from({ length: N }, (_, i) => mod(quartierDe(cible) + i)).filter(q => !ch.villeRuePrete(p, q, donnees(q)));
    if (!reste.length) return;
    (window.requestIdleCallback || (f => setTimeout(f, 200)))(() => { if (open && ph === p) { ch.villeRue(p, reste[0], donnees(reste[0])); prechauffer(); } }, { timeout: 2000 });
  }

  // ── Les escalators des stations : un seul modèle (window.chambre.villeEscalators, ui/chambre/ville_calcul.js), répliqué
  // en zigzag du trottoir au quai. Leur structure est dans la rue ; les marches de chaque volée sont la même planche de 4 images
  // (villeMarches), peinte une fois par thème, qui défile par transform. Toutes les volées suivent la même horloge (celle de la
  // page : startTime 0) : le navigateur les anime seul, rien n'est calculé à chaque image.
  const PERIODE_MARCHE = 800;        // ms : une marche monte de toute sa hauteur (4 images)
  let marches = null, versionMarches = 0;
  function peindreMarches() {
    const ch = window.chambre;
    if (!ch || !ch.villeMarches || !pal) return;
    const M = ch.villeMarches(), cv = document.createElement('canvas');
    peindrePixels(cv, M.px, M.w, M.h * M.images);
    marches = { ...M, url: cv.toDataURL() };
    peindrePlanches();
    versionMarches++;
  }
  // Une case de ce qui bouge dans la rue : les escalators, et pour l'arène ses lumières. Refaite seulement quand son quartier,
  // ses données, le thème ou le moment changent.
  function poserCase(slot, q) {
    const ch = window.chambre;
    if (!marches || !ch || !ch.villeEscalators) return;
    const cle = cleCase(q) + '|' + versionMarches;
    if (slot.dataset.cle === cle) return;
    slot.dataset.cle = cle;
    (slot.anims || []).forEach(a => a.cancel());
    slot.anims = [];
    if (arene && arene.slot === slot) { [...arene.anims, ...arene.fouleAnims, ...arene.feuAnims].forEach(a => a.cancel()); arene = null; }
    if (boulevard && boulevard.slot === slot) { [...boulevard.fileAnims, ...boulevard.noteAnims].forEach(a => a.cancel()); boulevard = null; }
    slot.textContent = '';
    poserEscalators(slot, q);
    if (q === ARENE) poserArene(slot);
    if (q === BOULEVARD) poserBoulevard(slot);
    if (q === CHEZ) poserChez(slot);
  }
  function poserEscalators(slot, q) {
    for (const m of window.chambre.villeEscalators(q).modules) {
      const d = document.createElement('div'), img = document.createElement('img');
      d.className = 'vl-esc' + (m.sens < 0 ? ' vl-gauche' : '');
      d.style.cssText = `left:${m.x + marches.x0}px;top:${m.y + marches.y0}px;width:${marches.w}px;height:${marches.h}px`;
      img.src = marches.url; img.alt = ''; img.width = marches.w; img.height = marches.h * marches.images;
      d.append(img); slot.append(d);
      if (still.matches || !img.animate) continue;
      const a = img.animate([{ transform: 'translateY(0)' }, { transform: `translateY(${-marches.h * marches.images}px)` }],
        { duration: PERIODE_MARCHE, iterations: Infinity, easing: `steps(${marches.images})` });
      a.startTime = 0;                                                  // la même horloge pour toutes les volées
      slot.anims.push(a);
    }
  }

  // ── L'arène (étape 6 du plan) : la statue, les drapeaux et le stade éteint sont dans la rue ; par-dessus, dans sa case, ce qui
  // s'allume et bouge pendant un match : les arcades (par tranches), les projecteurs, le score, la foule qui entre, le feu
  // d'artifice. Tout vient de valState (le dashboard lit /api/valorant toutes les 3 s) : PREGAME ou INGAME, c'est un match.
  // À la fin d'un match, le dernier score dit le résultat ; quand tu arrives à l'arène dans les FIN_VUE qui suivent :
  // victoire, feu d'artifice (FEUX) puis le stade s'éteint ; défaite, les lumières s'éteignent une à une. Avant que tu
  // arrives, le stade reste allumé avec le score final. Seuls transform et opacité bougent ; le score se repeint quand il change.
  const ARENE = 4, FIN_VUE = 15 * 60 * 1000, FEUX = 40000, UNE_A_UNE = 550;
  let arene = null, planches = null;
  let match = { en: false, a: null, b: null, avant: null, fin: null };
  // Les planches de la foule et du feu d'artifice : peintes une fois par thème et moment, comme les marches.
  function peindrePlanches() {
    const ch = window.chambre, A = ch && ch.villeArene;
    if (!A || !ch.villeSprite || !pal) return;
    const url = (s) => { const cv = document.createElement('canvas'); peindrePixels(cv, s.px, s.w, s.h); return cv.toDataURL(); };
    planches = {
      foule: url(ch.villeSprite(ph, 'foule', null, { x: 0, y: 0, w: A.foule.w * A.foule.gens, h: A.foule.h * A.foule.images })),
      feu: url(ch.villeSprite(ph, 'feu', null, { x: 0, y: 0, w: A.feu.w * A.feu.images, h: A.feu.h * A.feu.couleurs })),
    };
  }
  // Une toile peinte d'un morceau de dessin (boite : dans le dessin s, sinon tout), posée à sa place dans la case.
  function couche(parent, s, boite, cls) {
    const b = boite || { x: 0, y: 0, w: s.w, h: s.h }, cv = document.createElement('canvas'), px = new Uint8Array(b.w * b.h);
    for (let y = 0; y < b.h; y++) px.set(s.px.subarray((b.y + y) * s.w + b.x, (b.y + y) * s.w + b.x + b.w), y * b.w);
    peindrePixels(cv, px, b.w, b.h);
    cv.className = cls;
    cv.style.cssText = `left:${s.x + b.x}px;top:${s.y + b.y}px;width:${b.w}px;height:${b.h}px`;
    parent.append(cv);
    return cv;
  }
  function poserArene(slot) {
    const ch = window.chambre, A = ch && ch.villeArene;
    if (!A || !ch.villeSprite || !planches) return;
    const el = document.createElement('div');
    el.className = 'vl-arene';
    slot.append(el);
    const projecteurs = couche(el, ch.villeSprite(ph, 'arene', { partie: 'projecteurs' }), null, 'vl-lum');
    const st = ch.villeSprite(ph, 'arene', { partie: 'stade' }), tw = Math.ceil(st.w / A.tranches), tranches = [];
    for (let i = 0; i * tw < st.w; i++) tranches.push(couche(el, st, { x: i * tw, y: 0, w: Math.min(tw, st.w - i * tw), h: st.h }, 'vl-lum'));
    const score = document.createElement('canvas');
    score.className = 'vl-lum';
    score.style.cssText = `left:${A.tableau.x}px;top:${A.tableau.y}px;width:${A.tableau.w}px;height:${A.tableau.h}px`;
    el.append(score);
    // Le feu d'artifice : 7 éclats au-dessus du stade (loin de la lune), la même planche, chacun à son rythme
    const feux = document.createElement('div');
    feux.className = 'vl-feux';
    const F = A.feu, eclats = [[190, 18, 0, 2300], [275, 52, 1, 2700], [350, 8, 2, 2500], [430, 44, 0, 2900], [505, 16, 1, 2600], [235, 78, 2, 3100], [395, 86, 1, 2800]].map(([x, y, c, d]) => {
      const e = document.createElement('div'), img = document.createElement('img');
      e.className = 'vl-feu'; e.style.cssText = `left:${x}px;top:${y}px;width:${F.w}px;height:${F.h}px`;
      img.src = planches.feu; img.alt = ''; img.width = F.w * F.images; img.height = F.h * F.couleurs; img.style.top = -c * F.h + 'px';
      e.append(img); feux.append(e);
      return { img, d };
    });
    el.append(feux);
    // La foule : 10 passants, 5 de chaque côté, vers la grande porte
    const G = A.foule, gens = Array.from({ length: 10 }, (_, i) => {
      const e = document.createElement('div'), img = document.createElement('img');
      e.className = 'vl-pas'; e.style.cssText = `top:${A.sol - G.h + 1}px;width:${G.w}px;height:${G.h}px`;
      img.src = planches.foule; img.alt = ''; img.width = G.w * G.gens; img.height = G.h * G.images; img.style.left = -(i % G.gens) * G.w + 'px';
      e.append(img); el.append(e);
      return { e, img, gauche: i < 5, i };
    });
    arene = { slot, el, projecteurs, tranches, score, scoreTexte: null, feux, eclats, gens, etat: null, anims: [], fouleAnims: [], feuAnims: [] };
    majArene(false);
  }
  // Où en est le match : lu toutes les 2 s, ville ouverte ou non (lire une variable ne coûte rien).
  function suivreMatch() {
    let v = null;
    try { v = valState; } catch (_) {}
    const live = (v && v.live) || {}, en = live.state === 'INGAME' || live.state === 'PREGAME', now = Date.now();
    if (en) {
      match.avant = live.state;
      if (live.state === 'INGAME' && live.score_ally != null && live.score_enemy != null) { match.a = Number(live.score_ally); match.b = Number(live.score_enemy); }
    } else if (match.en) {                                                // la fin du match : le dernier score dit le résultat
      if (match.a != null && match.b != null) match.fin = { resultat: match.a > match.b ? 'victoire' : match.a < match.b ? 'defaite' : 'nul', t: now, a: match.a, b: match.b, vu: false };
      match.a = match.b = null;
    }
    match.en = en;
    // La page s'est ouverte après le match : le dernier match de l'historique, s'il vient de finir
    const m0 = !en && v && Array.isArray(v.matches) ? v.matches[0] : null;
    if (m0 && m0.duration_s && m0.rounds_won != null && m0.rounds_lost != null) {
      const debut = typeof m0.started_at === 'number' ? (m0.started_at > 1e12 ? m0.started_at : m0.started_at * 1000) : Date.parse(m0.started_at), fin = debut + m0.duration_s * 1000;
      if (fin && now >= fin && now - fin < FIN_VUE && (!match.fin || fin > match.fin.t + 60000))
        match.fin = { resultat: { win: 'victoire', loss: 'defaite' }[m0.result] || 'nul', t: fin, a: m0.rounds_won, b: m0.rounds_lost, vu: false };
    }
    if (open) majArene(true);
  }
  setInterval(suivreMatch, 2000);
  function etatArene(now) {
    if (match.en) return { etat: 'match', texte: match.avant === 'INGAME' && match.a != null ? match.a + '-' + match.b : 'VS' };
    const f = match.fin;
    if (!f || now - f.t >= FIN_VUE) return { etat: 'eteinte', texte: null };
    if (!f.vu && open && quartierDe(pos) === ARENE && !busy) { f.vu = true; f.vuA = now; }    // tu arrives : l'effet joue
    const texte = f.a + '-' + f.b;
    if (!f.vu) return { etat: 'attente', texte };
    if (f.resultat === 'victoire' && now - f.vuA < FEUX) return { etat: 'victoire', texte };
    if (f.resultat === 'defaite' && now - f.vuA < (arene ? arene.tranches.length + 3 : 11) * UNE_A_UNE + 1500) return { etat: 'defaite', texte };
    return { etat: 'eteinte', texte: null };
  }
  const CLIGNE_ALLUME = [0, .6, .1, 1, .5, 1];
  function lumiereArene(els, allume, anime) {
    els.forEach((cv, i) => {
      cv.style.opacity = allume ? '1' : '0';
      if (!anime || still.matches || !cv.animate) return;
      arene.anims.push(allume
        ? cv.animate(CLIGNE_ALLUME.map((o, k) => ({ opacity: o, offset: k / (CLIGNE_ALLUME.length - 1), easing: 'step-end' })), { duration: 500, delay: i * 40 })
        : cv.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 600 }));
    });
  }
  function majArene(anime) {
    if (!arene || !open) return;
    const now = Date.now(), { etat, texte } = etatArene(now), A = window.chambre.villeArene;
    if (texte !== arene.scoreTexte) {                                     // le score : repeint seulement quand il change
      arene.scoreTexte = texte;
      if (texte) { const s = window.chambre.villeSprite(ph, 'arene', { partie: 'score', texte }, A.tableau); peindrePixels(arene.score, s.px, s.w, s.h); }
    }
    if (etat === arene.etat) return;
    const avant = arene.etat;
    arene.etat = etat;
    arene.anims.forEach(a => a.cancel()); arene.anims = [];
    const toutes = [arene.projecteurs, ...arene.tranches, arene.score];
    if (etat === 'defaite') {                                             // une à une, dans le désordre ; le score et les projecteurs en dernier
      const ordre = arene.tranches.slice().sort(() => Math.random() - .5).concat([arene.score, arene.projecteurs]);
      ordre.forEach((cv, i) => {
        cv.style.opacity = '0';
        if (still.matches || !cv.animate) return;
        arene.anims.push(cv.animate([{ opacity: 1 }, { opacity: .15, offset: .3, easing: 'step-end' }, { opacity: .9, offset: .5, easing: 'step-end' }, { opacity: 0 }],
          { duration: 420, delay: 600 + i * UNE_A_UNE, fill: 'backwards' }));
      });
    } else lumiereArene(toutes, etat !== 'eteinte', anime && avant !== null);
    // La foule entre pendant le match
    arene.fouleAnims.forEach(a => a.cancel()); arene.fouleAnims = [];
    if (etat === 'match' && !still.matches) arene.gens.forEach(({ e, img, gauche, i }) => {
      const de = gauche ? -12 : 652, vers = A.entree + (gauche ? -4 : 2), duree = Math.abs(vers - de) / (14 + (i % 5) * 1.6) * 1000;
      const a = e.animate([{ transform: `translateX(${de}px)`, opacity: 0 }, { opacity: 1, offset: .04 }, { opacity: 1, offset: .95 }, { transform: `translateX(${vers}px)`, opacity: 0 }],
        { duration: duree, iterations: Infinity, delay: -duree * ((i * .37) % 1) });
      const b = img.animate([{ transform: 'translateY(0)' }, { transform: `translateY(${-A.foule.h * A.foule.images}px)` }], { duration: 520, iterations: Infinity, easing: `steps(${A.foule.images})` });
      b.startTime = 0;                                                    // tous les pas sur la même horloge
      arene.fouleAnims.push(a, b);
    });
    // Le feu d'artifice d'une victoire
    arene.feuAnims.forEach(a => a.cancel()); arene.feuAnims = [];
    arene.feux.style.opacity = etat === 'victoire' ? '1' : '0';
    if (etat === 'victoire' && !still.matches) arene.eclats.forEach(({ img, d }, i) => {
      const F = A.feu, a = img.animate([{ transform: 'translateX(0)', easing: `steps(${F.images})` }, { transform: `translateX(${-F.w * F.images}px)`, offset: .62 }, { transform: `translateX(${-F.w * F.images}px)` }],
        { duration: d, iterations: Infinity, delay: i * 380 });
      arene.feuAnims.push(a);
    });
  }

  // ── Le boulevard (étape 9 du plan) : le kiosque à musique et l'atelier de couture sont dans la rue (données de ville.py) ;
  // par-dessus, dans sa case : la marquise du cinéma le soir (« TA JOURNEE », puis « COMPLET » quand tu as vu le générique de
  // fin de journée), la file devant le cinéma tant que tu ne l'as pas vu, la tenue du jour de Phospho en vitrine (son
  // aperçu, en petit, window.phospho.apercu), les notes qui montent du kiosque quand il y joue. Lu toutes les 5 s.
  const BOULEVARD = 5, SOIR = [19, 2];
  let boulevard = null;
  const jourCle = () => { const d = new Date(Date.now() - 6 * 3600 * 1000); return d.getFullYear() + '-' + (d.getMonth() + 1) + '-' + d.getDate(); };
  let generiqueVu = null;
  try { generiqueVu = localStorage.getItem('ville-generique'); } catch (_) {}
  window.addEventListener('generique-fin', e => {
    if (!e.detail || !e.detail.fin) return;
    generiqueVu = jourCle();
    try { localStorage.setItem('ville-generique', generiqueVu); } catch (_) {}
    if (open) majBoulevard();
  });
  function etatBoulevard(h) {
    const soir = h >= SOIR[0] || h < SOIR[1], vu = generiqueVu === jourCle();
    return { marquise: soir ? (vu ? 'COMPLET' : 'TA JOURNEE') : null, file: soir && !vu };
  }
  function poserBoulevard(slot) {
    const ch = window.chambre, B = ch && ch.villeBoulevard, A = ch && ch.villeArene;
    if (!B || !A || !planches) return;
    const el = document.createElement('div');
    el.className = 'vl-arene';
    slot.append(el);
    const marquise = document.createElement('canvas');
    marquise.className = 'vl-lum';
    marquise.style.cssText = `left:${B.marquise.x}px;top:${B.marquise.y}px;width:${B.marquise.w}px;height:${B.marquise.h}px`;
    el.append(marquise);
    const vitrine = document.createElement('canvas');
    vitrine.width = B.vitrine.w; vitrine.height = B.vitrine.h;                // l'aperçu réduit à la taille des pixels de la ville
    vitrine.style.cssText = `position:absolute;left:${B.vitrine.x}px;top:${B.vitrine.y}px;width:${B.vitrine.w}px;height:${B.vitrine.h}px;image-rendering:pixelated`;
    el.append(vitrine);
    const G = A.foule, file = Array.from({ length: B.file.n }, (_, i) => {   // la file devant le cinéma : les mêmes passants que l'arène
      const e = document.createElement('div'), img = document.createElement('img');
      e.className = 'vl-pas'; e.style.cssText = `left:${B.file.x + i * B.file.pas}px;top:${A.sol - G.h + 1}px;width:${G.w}px;height:${G.h}px`;
      img.src = planches.foule; img.alt = ''; img.width = G.w * G.gens; img.height = G.h * G.images; img.style.cssText = `left:${-((i + 2) % G.gens) * G.w}px;top:${-G.h}px`;
      e.append(img); el.append(e);
      return e;
    });
    const note = ch.villeSprite(ph, 'boulevard', { partie: 'note' }, { x: 0, y: 0, w: 6, h: 7 });
    const notes = B.notes.map(([x, y]) => couche(el, { ...note, x, y }, null, 'vl-lum vl-note'));
    boulevard = { slot, el, marquise, marquiseTexte: undefined, vitrine, tenue: null, file, notes, fileAnims: [], noteAnims: [], fileOn: null, notesOn: null };
    majBoulevard();
  }
  function majBoulevard() {
    if (!boulevard || !open) return;
    const b = boulevard, ch = window.chambre, B = ch.villeBoulevard, e = etatBoulevard(new Date().getHours());
    if (e.marquise !== b.marquiseTexte) {                                 // la marquise : repeinte seulement quand son texte change
      b.marquiseTexte = e.marquise;
      if (e.marquise) { const s = ch.villeSprite(ph, 'boulevard', { partie: 'marquise', texte: e.marquise }, B.marquise); peindrePixels(b.marquise, s.px, s.w, s.h); }
      b.marquise.style.opacity = e.marquise ? '1' : '0';
    }
    if (e.file !== b.fileOn) {                                            // la file : ils attendent, ils piétinent un peu
      b.fileOn = e.file;
      b.fileAnims.forEach(a => a.cancel()); b.fileAnims = [];
      b.file.forEach((p, i) => {
        p.style.opacity = e.file ? '1' : '0';
        if (!e.file || still.matches) return;
        const a = p.firstChild.animate([{ transform: 'translateY(0)' }, { transform: `translateY(${ch.villeArene.foule.h}px)` }],
          { duration: 2600 + i * 310, iterations: Infinity, easing: 'steps(2)', delay: -i * 700 });
        b.fileAnims.push(a);
      });
    }
    const kiosque = !!((donnees(BOULEVARD) || {}).kiosque);
    if (kiosque !== b.notesOn) {                                          // le kiosque : ses notes montent quand il joue
      b.notesOn = kiosque;
      b.noteAnims.forEach(a => a.cancel()); b.noteAnims = [];
      b.notes.forEach((n, i) => {
        if (!kiosque || still.matches) return;
        b.noteAnims.push(n.animate([{ transform: 'translate(0,0)', opacity: 0 }, { opacity: 1, offset: .15 }, { transform: `translate(${i % 2 ? 4 : -4}px,-26px)`, opacity: 0 }],
          { duration: 2400, iterations: Infinity, delay: i * 800 }));
      });
    }
    const id = window.phospho && window.phospho.tenue;                    // la tenue du jour, en vitrine
    if (id && id !== b.tenue && window.phospho.apercu) {
      b.tenue = id;
      const img = new Image(), cv = b.vitrine;
      img.onload = () => { const c = cv.getContext('2d'); c.clearRect(0, 0, cv.width, cv.height); c.imageSmoothingEnabled = true; c.drawImage(img, 0, 0, cv.width, cv.height); };
      try { img.src = window.phospho.apercu(id, 'cintre'); } catch (_) { b.tenue = null; }
    }
  }
  setInterval(() => { if (open) majBoulevard(); }, 5000);

  // ── Chez Phospho (étape 11 du plan) : par ses fenêtres, sa chambre (dans la rue) ; par-dessus, le feu de sa cheminée
  // qui vacille (seulement l'opacité, sur l'horloge de la page).
  const CHEZ = 7;
  function poserChez(slot) {
    const ch = window.chambre;
    if (!ch || !ch.villeSprite) return;
    const el = document.createElement('div');
    el.className = 'vl-arene';
    slot.append(el);
    const feu = couche(el, ch.villeSprite(ph, 'chez', { partie: 'feu' }), null, 'vl-lum');
    feu.style.opacity = '1';
    if (still.matches || !feu.animate) return;
    const a = feu.animate([{ opacity: .55 }, { opacity: 1, offset: .2 }, { opacity: .7, offset: .45 }, { opacity: .95, offset: .7 }, { opacity: .55 }], { duration: 1700, iterations: Infinity });
    a.startTime = 0;
    slot.anims.push(a);
  }

  // ── La circulation (demande de Hedi, 11 décembre) : les véhicules font le tour de la ville ──
  // Ils ne sont plus dans le dessin des rues : une planche (window.chambre.villeVehicules), peinte une fois par thème et moment,
  // et la liste du tour (villeTrafic : sorte, voie, place à l'heure 0). Sur une voie, tout le monde roule à la même vitesse :
  // personne ne rattrape personne. Chaque véhicule roule par son seul transform, tous sur l'horloge de la page (startTime 0) :
  // le navigateur les anime seul, rien n'est calculé à chaque image.
  // Le plan de la circulation est le tour entier, en pixels du dessin ; l'écran en montre la part qui commence à vueTrafic(pos).
  // Chaque véhicule y est deux fois, à un tour d'écart, et roule sur deux tours (de -marge à 2 tours - marge) : l'écran, au plus
  // un tour plus sa largeur, voit toujours l'un des deux, et le saut au bout des deux tours tombe toujours hors de l'écran.
  let traficAnims = [];
  const vueTrafic = p => ((p * LARGE) % TOUR + TOUR) % TOUR;
  // Où roule un véhicule : { de, a : les deux bouts de son trajet, depart : la part du trajet faite à l'heure 0, u0 : sa place à
  // l'heure 0, duree en ms }. x : sa place sur le tour à l'heure 0, copie : 0 ou 1.
  function trajet(x, copie, sens, vitesse, marge) {
    const L2 = 2 * TOUR, u0 = (((x + copie * TOUR + marge) % L2) + L2) % L2 - marge;
    const de = sens > 0 ? -marge : L2 - marge, a = sens > 0 ? L2 - marge : -marge;
    return { de, a, u0, depart: Math.abs(u0 - de) / L2, duree: L2 / vitesse * 1000 };
  }
  function poserTrafic() {
    const ch = window.chambre;
    traficAnims.forEach(a => a.cancel()); traficAnims = [];
    trafic.textContent = '';
    if (!ch || !ch.villeVehicules || !ch.villeTrafic || !pal) return;
    const V = ch.villeVehicules(ph), T = ch.villeTraficRegles, cv = document.createElement('canvas');
    peindrePixels(cv, V.px, V.w, V.h);
    trafic.style.setProperty('--planche', `url(${cv.toDataURL()})`);
    for (const v of ch.villeTrafic()) {
      const voie = T.voies[v.voie], s = V.sprites[v.type + '|' + v.voie];
      if (!s) continue;
      const top = voie.yb + (T.types[v.type].yb || 0) + T.decalage + s.dy;
      for (const copie of [0, 1]) {
        const el = document.createElement('div'), t = trajet(v.x, copie, voie.sens, voie.vitesse, T.marge);
        el.className = 'vl-auto';
        el.style.cssText = `left:${s.dx}px;top:${top}px;width:${s.w}px;height:${s.h}px;background-position:${-s.x}px ${-s.y}px;transform:translate3d(${t.u0}px,0,0)`;
        trafic.append(el);
        if (still.matches || !el.animate) continue;                    // sans animation : chacun reste à sa place
        const a = el.animate([{ transform: `translate3d(${t.de}px,0,0)` }, { transform: `translate3d(${t.a}px,0,0)` }],
          { duration: t.duree, iterations: Infinity, iterationStart: t.depart });
        a.startTime = 0;                                               // la même horloge pour tous
        traficAnims.push(a);
      }
    }
  }

  // ── Le défilement : seul transform bouge ──
  // Largeur d'un dessin à l'écran : il prend toute la hauteur (640 x 360, soit un écran 16/9 entier).
  const largeur = () => root.clientHeight * (toiles[0].width / COPIES) / toiles[0].height;
  function placer() {
    if (!open) return;
    const l = largeur(), q0 = Math.floor(pos);
    toiles.forEach((cv, n) => { plans[n].style.transform = `translate3d(${-decalage(pos, VITESSE[n], l)}px,0,0)`; });
    remplir(q0);
    rue.style.transform = viaduc.style.transform = premier.style.transform = `translate3d(${-Math.round((pos - q0) * l)}px,0,0)`;
    trafic.style.transform = `translate3d(${-Math.round(vueTrafic(pos) * l / LARGE)}px,0,0) scale(${l / LARGE})`;
    escal.style.transform = `translate3d(${-Math.round((pos - q0) * l)}px,0,0) scale(${l / (toiles[0].width / COPIES)})`;
    placerRame();
    if (window.villeHabitants) window.villeHabitants.placer(pos, l);      // les habitants, au premier plan (habitants.js)
    const q = quartierDe(pos);
    if (q !== ici) {
      ici = q;
      majArene(true);
      items.forEach((li, k) => { li.classList.toggle('vl-ici', k === q); if (k === q) li.setAttribute('aria-current', 'true'); else li.removeAttribute('aria-current'); });
    }
  }
  // Glisse jusqu'à la position c (en quartiers). Un nouvel appel en route repart d'où l'on est : touche tenue = trajet continu.
  function aller(c) {
    cible = c;
    cancelAnimationFrame(raf);
    // Les rues du trajet sont calculées avant de partir : rien ne se fige en route
    const ch = window.chambre;
    if (ch && ch.villeRue && ph) for (let q = Math.floor(Math.min(pos, cible)); q <= Math.ceil(Math.max(pos, cible)) + 2; q++) ch.villeRue(ph, mod(q), donnees(mod(q)));
    const depart = pos, ecart = cible - depart, duree = still.matches ? 0 : Math.min(1400, 520 + 160 * Math.abs(ecart)), t0 = performance.now();
    if (!duree || !ecart) { pos = cible; placer(); return; }
    const pas = now => {
      const u = Math.min(1, (now - t0) / duree), e = u < .5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2;
      pos = depart + ecart * e;
      placer();
      if (u < 1 && open) raf = requestAnimationFrame(pas);
    };
    raf = requestAnimationFrame(pas);
  }
  const voisin = s => aller(Math.round(cible) + s);
  const allerA = k => aller(Math.round(cible) + chemin(quartierDe(cible), k));

  // ── La rame : le morceau en cours (étape 5 du plan) ──
  // Elle fait le tour de la ville pendant le morceau : au début du morceau en gare, à la fin revenue en gare (TOUR : les 8
  // quartiers bout à bout, en pixels du dessin). Rien ne joue : elle dort en gare, lumières éteintes. Elle avance toujours dans
  // le même sens ; quand le morceau change, elle file jusqu'à la gare. Le tablier monte et descend d'un quartier à l'autre
  // (window.chambre.villeTablier) : chaque voiture est posée sur la pente entre ses deux bogies. Seuls les transform et
  // l'opacité bougent ; le dessin (le titre sur le flanc) ne change qu'avec le morceau.
  // Pause (demande de Hedi, 11 décembre) : les fenêtres clignotent puis s'éteignent, la rame ralentit pendant ce temps et
  // s'arrête là où elle est. Au play, les lumières se rallument et elle repart.
  const LARGE = 640, TOUR = N * LARGE, QUAI = 320, GARE = 2 * LARGE + QUAI;
  const FREIN = 1.4;                 // secondes : le clignotement et le freinage
  const ACCEL = 500;                 // pixels du dessin par seconde, gagnés chaque seconde au plus : elle démarre en douceur
  let rameX = GARE, rameCle = null, rameDessin = null, rameT = 0, rameRaf = 0, lu = { pos: 0, t: 0 };
  let rameV = 0, frein = 0, lumiere = null, rameEchelle = 0;
  const voits = [];                  // { el, on, off } : une par voiture
  const texteRame = (artiste, titre) => {
    let t = titre;
    try { t = shortTrack(titre); } catch (_) {}
    return [artiste, t].filter(Boolean).join(' - ').normalize('NFD').replace(/[̀-ͯ]/g, '').toUpperCase()
      .replace(/\$/g, 'S').replace(/[^A-Z0-9 .-]/g, ' ').replace(/\s+/g, ' ').trim();
  };
  // Ce qui joue, lu dans l'état du dashboard (state et liveLyrics, ui/tableau/)
  function lecture() {
    let s = null, l = null;
    try { s = state; } catch (_) {}
    try { l = liveLyrics; } catch (_) {}
    const titre = l && l.active !== false ? (l.title || '') : '';
    const joue = !!titre && !!s && (s.music_on === true || (s.music_on == null && !!s.playing));
    return { texte: titre ? texteRame(l.artist || '', titre) : '', joue, position: Number(s && s.position) || 0, duree: Number(s && s.duration) || 0 };
  }
  const devant = (a, b) => ((b - a) % TOUR + TOUR) % TOUR;            // distance de a à b en avançant
  function cibleRame(m, now) {
    if (!m.texte) return GARE;
    if (m.position !== lu.pos || !m.joue) lu = { pos: m.position, t: now };   // la position ne bouge que quand le serveur l'envoie : on la prolonge, sauf en pause
    const p = lu.pos + (now - lu.t) / 1000;
    if (m.duree > 0) return GARE + Math.min(1, p / m.duree) * TOUR;
    return GARE + (p / 25) * LARGE;                                     // durée inconnue : un quartier toutes les 25 s
  }
  // Les toiles de la rame : une voiture = une tranche du dessin, allumée et éteinte.
  function peindreTranche(cv, px, R, v) {
    if (cv.width !== v.w || cv.height !== R.h) { cv.width = v.w; cv.height = R.h; }
    const ctx = cv.getContext('2d'), img = ctx.createImageData(v.w, R.h), d = img.data;
    for (let y = 0; y < R.h; y++) for (let x = 0; x < v.w; x++) {
      const p = px[y * R.w + v.x + x];
      if (!p) continue;
      const c = pal[p - 1], i = (y * v.w + x) * 4;
      d[i] = c[0]; d[i + 1] = c[1]; d[i + 2] = c[2]; d[i + 3] = 255;
    }
    ctx.putImageData(img, 0, 0);
  }
  function peindreRame(R) {
    while (voits.length < R.voitures.length) {
      const el = document.createElement('div'), off = document.createElement('canvas'), on = document.createElement('canvas');
      el.className = 'vl-voit'; off.className = 'vl-off'; on.className = 'vl-on';
      el.append(off, on); rameCv.append(el);
      voits.push({ el, on, off, anim: null });
    }
    R.voitures.forEach((v, i) => { peindreTranche(voits[i].off, R.eteinte, R, v); peindreTranche(voits[i].on, R.allumee, R, v); });
    rameEchelle = 0;                                                    // tailles à refaire
  }
  // Les lumières : allumées, ou éteintes. anime : en clignotant (pause, play) ; sinon tout de suite (ouverture de l'écran).
  const CLIGNE_OFF = [1, .1, 1, .05, .85, 0, .5, 0, .25, 0, 0], CLIGNE_ON = [0, .7, .1, 1, .4, 1];
  function lumieres(allume, anime) {
    if (lumiere === allume) return;
    lumiere = allume;
    voits.forEach((o, i) => {
      if (o.anim) { o.anim.cancel(); o.anim = null; }
      o.on.style.opacity = allume ? '1' : '0';
      if (!anime || still.matches || !o.on.animate) return;
      const f = allume ? CLIGNE_ON : CLIGNE_OFF;
      o.anim = o.on.animate(f.map((op, k) => ({ opacity: op, offset: k / (f.length - 1), easing: 'step-end' })),
        { duration: allume ? 600 : FREIN * 1000, delay: i * 70 });
      o.anim.onfinish = () => { o.anim = null; };
    });
  }
  function avancerRame(now) {
    const m = lecture(), dt = Math.min(.2, Math.max(0, (now - (rameT || now)) / 1000));
    rameT = now;
    if (m.texte !== rameCle && pal && ph && window.chambre && window.chambre.villeRame) {
      rameCle = m.texte;
      rameDessin = window.chambre.villeRame(ph, m.texte || ' ');
      peindreRame(rameDessin);
      rameCv.hidden = false;
    }
    // Pause : elle freine et s'éteint tout de suite ; rien ne joue : éteinte, elle rentre en gare
    const pause = !!m.texte && !m.joue;
    lumieres(m.joue, lumiere !== null);
    const cible = cibleRame(m, now);
    if (pause) {
      if (!frein) frein = Math.max(1, rameV / FREIN);                   // la vitesse retombe à zéro en FREIN secondes
      rameV = Math.max(0, rameV - frein * dt);
      rameX = (rameX + rameV * dt) % TOUR;
    } else {
      frein = 0;
      const d = devant(rameX, cible);
      // Juste derrière la cible (petit retour dans le morceau, ou elle a freiné un peu plus loin) : elle attend
      const v = d >= TOUR - 300 ? 0 : d < 60 ? d * 3 : Math.min(900, Math.max(40, d * 1.5));   // pixels du dessin par seconde
      rameV = Math.min(v, rameV + ACCEL * dt);
      rameX = (rameX + Math.min(d >= TOUR - 300 ? 0 : d, rameV * dt)) % TOUR;
    }
    placerRame();
  }
  function placerRame() {
    if (!open || !rameDessin || !window.chambre || !window.chambre.villeTablier) return;
    const R = rameDessin, l = largeur(), s = l / LARGE, tablier = window.chambre.villeTablier;
    if (s !== rameEchelle) { R.voitures.forEach((v, i) => { voits[i].el.style.width = v.w * s + 'px'; voits[i].el.style.height = R.h * s + 'px'; }); rameEchelle = s; }
    const g = ((rameX - pos * LARGE) % TOUR + TOUR * 1.5) % TOUR - TOUR / 2 - (R.w >> 1);   // bord gauche de la rame, depuis le bord de l'écran
    const monde = rameX - (R.w >> 1);                                                     // le même, sur le tour
    R.voitures.forEach((v, i) => {
      const el = voits[i].el, x = (g + v.x) * s;
      if (x < -v.w * s || x > root.clientWidth) { el.style.visibility = 'hidden'; return; }
      el.style.visibility = 'visible';
      // Le milieu des deux bogies va sur le tablier ; la voiture penche comme la droite qui passe par ses deux bogies
      const ya = tablier(monde + v.a), yb = tablier(monde + v.b), mi = (v.a + v.b) / 2;
      const ox = (mi - v.x) * s, oy = (R.ref - R.y) * s;
      el.style.transform = `translate3d(${Math.round((g + mi) * s)}px,${Math.round((ya + yb) / 2 * s)}px,0) skewY(${Math.atan((yb - ya) / (v.b - v.a)).toFixed(4)}rad) translate(${-ox}px,${-oy}px)`;
    });
  }
  function boucleRame(now) {
    if (!open) return;
    avancerRame(now);
    rameRaf = requestAnimationFrame(boucleRame);
  }

  // ── Entrée et sortie : l'écran s'allume en une ligne, comme les pièces ──
  const stopAnims = () => { anims.forEach(a => a.cancel()); anims = []; };
  const play = (el, frames, opts) => { const a = el.animate(frames, opts); anims.push(a); return a; };
  function show() {
    if (window.generique && window.generique.open) return;   // le générique défile par-dessus : on ne change pas d'écran dessous
    // Une seule pièce à la fois : la chambre, le labo et le dressing se ferment
    try { if (window.chambre && window.chambre.open) window.chambre.hide(); } catch (_) {}
    try { if (window.labo && window.labo.open) window.labo.hide(); } catch (_) {}
    try { if (window.dressing && window.dressing.open) window.dressing.hide(); } catch (_) {}
    stopAnims(); busy = false;
    open = true; root.hidden = false;
    document.body.classList.add('ville-ici');                // Phospho passe au-dessus de la ville tout de suite
    ici = -1;
    if (window.villeHabitants) window.villeHabitants.ouvrir();
    dessiner(); placer();
    clearInterval(timer);
    timer = setInterval(dessiner, 1000);                     // le moment de la journée ou le thème changent : on repeint
    charger(); clearInterval(timerDonnees); timerDonnees = setInterval(charger, 5 * 60 * 1000);
    cancelAnimationFrame(rameRaf); rameT = 0; rameV = 0; lumiere = null; rameEchelle = 0; rameRaf = requestAnimationFrame(boucleRame);
    if (still.matches) { document.body.classList.add('ville-open'); return; }
    play(root, [
      { transform: 'scale(0, .004)', filter: 'brightness(4)' },
      { transform: 'scale(1, .004)', filter: 'brightness(4)', offset: .4 },
      { transform: 'scale(1, 1)', filter: 'brightness(1.8)', offset: .75 },
      { transform: 'none', filter: 'none' }], { duration: 460, easing: 'cubic-bezier(.3,0,.2,1)' })
      .finished.then(() => { if (open) document.body.classList.add('ville-open'); }, () => {});
  }
  // Fermeture immédiate, sans animation (fin de la sortie, ou passage dans une autre pièce). On garde le quartier pour la prochaine fois.
  function finish() {
    stopAnims(); cancelAnimationFrame(raf); cancelAnimationFrame(rameRaf); clearInterval(timer); clearInterval(timerDonnees);
    busy = false; open = false; root.hidden = true;
    if (window.villeHabitants) window.villeHabitants.fermer();
    pos = cible = Math.round(cible);
    document.body.classList.remove('ville-open'); document.body.classList.remove('ville-ici');
  }
  function hide() {
    if (!open || busy) return;
    if (still.matches) { finish(); return; }
    stopAnims(); busy = true;
    document.body.classList.remove('ville-open');            // le dashboard réapparaît derrière l'écran qui s'éteint
    play(root, [
      { transform: 'none', filter: 'none' },
      { transform: 'scale(1, .004)', filter: 'brightness(4)', offset: .55 },
      { transform: 'scale(0, .004)', filter: 'brightness(4)' }], { fill: 'forwards', duration: 320, easing: 'cubic-bezier(.6,0,.9,.5)' })
      .finished.then(() => { if (busy) finish(); }, () => {});
  }
  const toggle = () => { open && !busy ? hide() : show(); };

  // L'autre sens : la chambre, le labo ou le dressing s'ouvrent par leur touche : la ville se ferme tout de suite
  // (seulement quand leur classe apparaît).
  let avant = {};
  new MutationObserver(() => {
    const cl = document.body.classList, now = { ch: cl.contains('chambre-open'), lb: cl.contains('labo-ici'), dr: cl.contains('dressing-ici') };
    if (open && !busy && ((now.ch && !avant.ch) || (now.lb && !avant.lb) || (now.dr && !avant.dr))) finish();
    avant = now;
  }).observe(document.body, { attributes: true, attributeFilter: ['class'] });
  window.addEventListener('resize', placer);
  // Molette : un quartier par cran, pas plus d'un tous les 350 ms
  root.addEventListener('wheel', e => {
    if (!open || busy) return;
    e.preventDefault();
    const now = performance.now(), d = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY;
    if (!d || now - molette < 350) return;
    molette = now;
    voisin(d > 0 ? 1 : -1);
  }, { passive: false });

  window.ville = { show, hide, toggle, get open() { return open; }, aller: k => allerA(k), get quartier() { return quartierDe(cible); },
    calcul: { QUARTIERS, VITESSE, COPIES, decalage, quartierDe, chemin, TOUR, GARE, QUAI, FREIN, PERIODE_MARCHE, trajet, vueTrafic }, get rame() { return rameX; },
    get vitesse() { return rameV; }, get lumieres() { return lumiere; } };

  // ── Touches ── Y : ouvrir ou fermer. Dans la ville : ← → quartier voisin (touche tenue : on continue), 1 à 8 un quartier,
  // R passer dans la chambre (sa touche arrive juste après), Échap fermer.
  window.addEventListener('keydown', e => {
    if (e.ctrlKey || e.altKey || e.metaKey) return;
    if (e.target && e.target.closest && e.target.closest('input, select, textarea, [contenteditable]')) return;
    if (window.generique && window.generique.open) return;
    const k = (e.key || '').toLowerCase(), stop = () => { e.preventDefault(); e.stopImmediatePropagation(); };
    if (k === 'y') { stop(); if (!e.repeat) toggle(); return; }
    if (!open || busy) return;
    if (k === 'escape') { stop(); if (!e.repeat && !(window.villeHabitants && window.villeHabitants.fermerFiche())) hide(); }      // d'abord la fiche d'un habitant
    else if (k === 'arrowright') { stop(); voisin(1); }
    else if (k === 'arrowleft') { stop(); voisin(-1); }
    else if (/^[1-8]$/.test(k)) { stop(); allerA(Number(k) - 1); }
    else if (k === 'r' && !e.repeat) finish();
  }, true);
})();
