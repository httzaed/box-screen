  // ── Ses yeux (10 décembre) : la caméra face à Hedi, seulement avec son accord ──
  // Touche O (ou Ctrl+Alt+O, launcher.py) : allume ou éteint le regard ; pendant une demande de photo, c'est oui.
  // Le serveur décide (phospho_vue.py), le worker filme (vue_worker.py). Ici, la page reçoit :
  //   boxscreen:vue          10 fois par seconde quand Hedi est là : present, x, y (-1 à 1), sourire, baille, yeux, decalage
  //   boxscreen:vue_info     allume, eteint, parti (20 min sans lui : éteint), photo_oui, photo_non, photo_ratee
  //   boxscreen:vue_demande  il demande une photo (bulle 20 s)
  //   boxscreen:vue_accord   il demande à un pote s'il veut être sur la photo
  //   boxscreen:vue_remarque ce qu'il dit après la photo
  // Ce qu'il en fait : ses yeux te suivent (le curseur passe avant s'il vient de bouger), il sait que tu es là
  // (comme si tu bougeais la souris : pas de veille devant toi), il te salue quand tu reviens,
  // il te rend ton sourire, il bâille avec toi. Rien pendant une partie (la caméra est éteinte).
  const vue = { on: false, present: false, x: 0, y: 0, mx: null, my: null, decalage: -0.3, at: 0, vuAt: 0, perduAt: 0,
                mouseAt: 0, sourireDepuis: 0, sourireAt: 0, bailleDepuis: 0, bailleAt: 0, demandeJusqua: 0, fx: 0, fy: 0 };
  const VUE_FRAIS = 1500, VUE_SOURIS = 2500, VUE_RETOUR = 3 * 60000;
  const VUE_SOURIRE = 0.5, VUE_BAILLE = 0.55;
  // Regard marqué (essai du 10 décembre : trop timide). Le centre suit ta place habituelle (moyenne lente),
  // et un petit mouvement de tête suffit : GAIN. Les yeux vont jusqu'à ±VUE_YX / ±VUE_YY, tout le visage glisse
  // en plus de ±VUE_FX / ±VUE_FY sur son écran, et sa tête se tourne vers toi jusqu'à VUE_TETE degrés.
  const VUE_GAIN = 3, VUE_LENT = 0.004, VUE_YX = 12, VUE_YY = 7, VUE_FX = 10, VUE_FY = 6, VUE_TETE = 6;

  // Où tu es pour lui, de -1 à 1 (x : gauche/droite, y : haut/bas), ou null
  function vueCible() {
    const n = now();
    if (!vue.on || !vue.present || n - vue.at > VUE_FRAIS || n - vue.mouseAt < VUE_SOURIS) return null;
    return { nx: clamp((vue.x - vue.mx) * VUE_GAIN + vue.decalage, -1, 1), ny: clamp((vue.y - vue.my) * VUE_GAIN, -1, 1) };
  }
  // Ses yeux (dans animFace, visages neutre et micro), ou null
  function vueRegard() {
    const c = vueCible();
    return c && { tx: c.nx * VUE_YX, ty: c.ny * VUE_YY };
  }
  // Tout son visage glisse vers toi, quel que soit le visage (appelé par animFace à chaque image)
  let vueFaceSet = false;
  function vueVisage(face) {
    const c = dragging || lyr.on || litDort() ? null : vueCible();          // il dort : il ne te suit pas des yeux
    vue.fx += ((c ? c.nx * VUE_FX : 0) - vue.fx) * 0.1;
    vue.fy += ((c ? c.ny * VUE_FY : 0) - vue.fy) * 0.1;
    const actif = Math.abs(vue.fx) > 0.05 || Math.abs(vue.fy) > 0.05;
    if (!faces[face] || face === 'glitch' || (!actif && !vueFaceSet)) return;
    if (actif) faces[face].setAttribute('transform', `translate(${vue.fx.toFixed(2)} ${vue.fy.toFixed(2)})`);
    else faces[face].removeAttribute('transform');
    vueFaceSet = actif;
  }
  // Sa tête se tourne vers toi (degrés, ajoutés par animation.js)
  function vueTete() { return vue.fx / VUE_FX * VUE_TETE; }
  window.addEventListener('pointermove', () => { vue.mouseAt = now(); }, { passive: true });

  function vueLibre() { return !dragging && !lyr.on && !root.hidden && !gameForMood() && !litDort(); }

  window.addEventListener('boxscreen:vue', e => {
    const d = e.detail || {}, n = now();
    vue.on = true; vue.at = n;
    if (typeof d.decalage === 'number') vue.decalage = d.decalage;
    if (!d.present) {
      if (vue.present) vue.perduAt = n;
      vue.present = false; vue.sourireDepuis = vue.bailleDepuis = 0;
      return;
    }
    const absent = vue.present ? 0 : (vue.perduAt ? n - vue.perduAt : 0);
    vue.present = true; vue.x = d.x || 0; vue.y = d.y || 0;
    if (vue.mx === null) { vue.mx = vue.x; vue.my = vue.y; }                  // ta place habituelle, qui suit doucement
    else { vue.mx += (vue.x - vue.mx) * VUE_LENT; vue.my += (vue.y - vue.my) * VUE_LENT; }
    if (n - vue.vuAt > 1000) { vue.vuAt = n; lastActivity = n; }          // il est là : pas de veille
    if (absent >= VUE_RETOUR && vueLibre()) {                               // te revoilà
      if (shownFace === 'dodo' && n - wokeAt > 4000) { wokeAt = n; wakeUp(); }
      else { react('content', 'salut', 2400, 2, false, 'bip'); say('Te revoilà !', 2200); }
    }
    // ton sourire : il te le rend (et ça le met en confiance)
    if ((d.sourire || 0) > VUE_SOURIRE) {
      if (!vue.sourireDepuis) vue.sourireDepuis = n;
      if (n - vue.sourireDepuis > 700 && n - vue.sourireAt > 25000 && vueLibre() && !musicOn()) {
        vue.sourireAt = n;
        react(trust >= 70 ? 'kiffe' : 'content', idlePose(), 1800, 1, true, 'bip');
        trustAdd(0.3);
      }
    } else vue.sourireDepuis = 0;
    // un bâillement : c'est contagieux
    if ((d.baille || 0) > VUE_BAILLE) {
      if (!vue.bailleDepuis) vue.bailleDepuis = n;
      if (n - vue.bailleDepuis > 1200 && n - vue.bailleAt > 60000 && vueLibre() && !musicOn()) {
        vue.bailleAt = n;
        setTimeout(() => { if (vueLibre()) react('fatigue', 'etire', 2600, 1, true, 'baille'); }, 900);
      }
    } else vue.bailleDepuis = 0;
  });

  window.addEventListener('boxscreen:vue_info', e => {
    const d = e.detail || {};
    if (d.quoi === 'allume') {
      vue.on = true; vue.present = false; vue.perduAt = 0;
      react('surpris', 'repos', 900, 5, false, 'oh');
      setTimeout(() => { react('content', 'salut', 2000, 5, false, 'bip'); say(d.partie ? 'Je te regarde après la partie.' : 'Je te vois !', 2400); }, 900);
    } else if (d.quoi === 'eteint' || d.quoi === 'parti') {
      vue.on = false; vue.present = false; vue.demandeJusqua = 0;
      if (d.quoi === 'eteint') { react('clin', idlePose(), 1200, 5, false, 'bip'); say('Je ferme les yeux.', 2000); }
    } else if (d.quoi === 'photo_oui') {
      vue.demandeJusqua = 0;
      react('fier', 'repos', 2600, 5, false, 'bip'); say('Bouge pas… Clic !', 2600);
    } else if (d.quoi === 'photo_non') {
      vue.demandeJusqua = 0;
      react('ouf', idlePose(), 1400, 1, true); say('Pas de photo. Une autre fois.', 2200);
    } else if (d.quoi === 'photo_ratee') {
      react('confus', 'gratte', 2200, 2, true); say(d.personne ? 'T’es parti avant le clic ?' : 'J’ai pas réussi à te voir.', 2600);
    }
  });

  window.addEventListener('boxscreen:vue_demande', e => {
    const d = e.detail || {}, ms = (d.secondes || 20) * 1000;
    vue.demandeJusqua = now() + ms;
    react('ecoute', idlePose(), 2400, 2, false, 'hein');
    say(d.texte || 'Je peux te prendre en photo ? Appuie sur O.', ms);
  });

  window.addEventListener('boxscreen:vue_accord', e => {
    const d = e.detail || {};
    if (!d.texte) return;
    react('ecoute', idlePose(), 2400, 2, false, 'hein');
    say(d.texte, (d.secondes || 12) * 1000);
  });

  window.addEventListener('boxscreen:vue_remarque', e => {
    const d = e.detail || {};
    if (!d.texte) return;
    react('reflechit', idlePose(), 1500, 3, false, null);
    setTimeout(() => { react('content', idlePose(), 3000, 3, false, 'bip'); say(d.texte, 7000); }, 1500);
  });

  // Touche O : le serveur décide (allumer, éteindre, ou oui à la photo) et répond par vue_info
  window.addEventListener('keydown', e => {
    if (e.key.toLowerCase() !== 'o' || e.ctrlKey || e.altKey || e.metaKey || e.repeat) return;
    if (e.target.closest && e.target.closest('input, select, textarea, [contenteditable]')) return;
    fetch('/api/vue/touche', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }).catch(() => {});
  });
