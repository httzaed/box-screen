// Carte graphique (gpu_led.py) : la 4e zone du panneau 03 Éclairage (Boîtier, Ventilateurs, Clavier, GPU).
// Zone GPU choisie : #lighting prend la classe zone-gpu, les réglages des autres zones se cachent (CSS)
// et cette partie (#cg) s'affiche à leur place. La carte joue ses effets toute seule : on choisit l'effet,
// ses couleurs (une case par couleur de l'effet), la vitesse et la lumière (par crans de la carte).
// Envoi : POST /api/gpu, 350 ms après le dernier geste. Relecture toutes les 3 s tant que la carte
// n'est pas prête ou qu'un réglage part, sinon toutes les 30 s.
// window.carteGraphique : lire(), etat(), calcul (nomMode, aide, reglage, ledDe, pas).
(function () {
  'use strict';
  // [nom dans led_colors.py, couleur à l'écran (comme les autres palettes), couleur envoyée aux LED]
  const TEINTES = [
    ['violet', '#b428ff', '#b400ff'], ['cyan', '#00bcd4', '#00ff6e'], ['blue', '#2196f3', '#0050ff'],
    ['green', '#4caf50', '#00ff14'], ['yellow', '#ffeb3b', '#ffc800'], ['orange', '#ff9800', '#ff2800'],
    ['red', '#f44336', '#ff0000'], ['pink', '#e91e63', '#ff1464'], ['white', '#ffffff', '#ffffff']];
  const NOMS_COULEURS = { violet: 'Violet', cyan: 'Cyan', blue: 'Bleu', green: 'Vert', yellow: 'Jaune',
                          orange: 'Orange', red: 'Rouge', pink: 'Rose', white: 'Blanc' };
  // Les effets des cartes MSI (Mystic Light), lus par OpenRGB : nom affiché et ce qu'on voit
  const EFFETS = {
    'off': ['Éteint', 'Les LED sont éteintes.'],
    'direct': ['Fixe', 'Une couleur fixe, sans animation.'],
    'static': ['Fixe', 'Une couleur fixe, sans animation.'],
    'rainbow wave': ['Arc-en-ciel', 'Toutes les couleurs défilent le long de la carte. Ses propres couleurs.'],
    'rainbow': ['Arc-en-ciel', 'Toutes les couleurs défilent le long de la carte. Ses propres couleurs.'],
    'magic': ['Magie', 'Les couleurs changent toutes seules, au hasard. Ses propres couleurs.'],
    'color cycle': ['Cycle', 'Passe d\'une couleur à l\'autre en boucle, en fondu.'],
    'patrolling': ['Patrouille', 'Un point de lumière fait des allers-retours.'],
    'streaming': ['Courant', 'Des couleurs qui coulent en continu. Ses propres couleurs.'],
    'lightning': ['Éclair', 'Des flashs brefs et irréguliers, comme un orage. Ses propres couleurs.'],
    'wave': ['Vague', 'Une vague qui passe sur la carte avec tes couleurs.'],
    'meteor': ['Météore', 'Une traînée de lumière file comme une étoile filante.'],
    'stack': ['Empilement', 'La lumière se remplit petit à petit, puis repart à zéro.'],
    'rhythm': ['Rythme', 'Des pulsations régulières. N\'écoute pas ta musique : c\'est un motif de la carte.'],
    'flowing': ['Flux', 'La couleur s\'écoule doucement le long de la carte.'],
    'whirling': ['Tourbillon', 'La lumière tourne en rond.'],
    'fade in': ['Fondu', 'S\'allume en fondu, puis passe à la couleur suivante.'],
    'fadein': ['Fondu', 'S\'allume en fondu, puis passe à la couleur suivante.'],
    'breathing': ['Respiration', 'S\'allume et s\'éteint doucement, comme une respiration.'],
    'flashing': ['Flash', 'Clignote : un flash, une pause.'],
    'double flashing': ['Double flash', 'Clignote deux fois de suite, puis une pause.'],
    'twisting': ['Torsion', 'Deux lumières qui s\'enroulent.'],
    'laminating': ['Lamelles', 'La lumière avance par bandes.'],
    'marquee': ['Défilé', 'Des points qui défilent, comme une enseigne.'],
    'random': ['Hasard', 'Des couleurs au hasard.'],
    'spectrum cycle': ['Cycle', 'Passe par toutes les couleurs en boucle.']};
  const VITE = 3000, LENT = 30000, ATTENTE = 350, CASES = 3;
  let etat = null, racine = null, envoiT = null, lectureT = null, survol = null;
  const choix = [null, null, null];   // la couleur de chaque case, choisie ici (null : comme la case 1)

  function effet(n) { return EFFETS[String(n || '').toLowerCase()] || null; }
  function nomMode(n) { const e = effet(n); return e ? e[0] : n; }
  function aide(m) {
    const e = effet(m.nom);
    const c = m.couleurs >= 2 ? `${m.couleurs} couleurs.` : m.couleurs === 1 ? '1 couleur.' : '';
    return [e ? e[1] : m.nom, c].filter(Boolean).join(' ');
  }
  function ledDe(c) { const t = TEINTES.find(x => x[0] === c); return t ? t[2] : String(c || '').toLowerCase(); }
  function ecranDe(c) { const t = TEINTES.find(x => x[0] === c || x[2] === String(c || '').toLowerCase()); return t ? t[1] : c; }
  // Pas d'un curseur 0 à 100 pour une carte à n crans (vitesse 0 à 2 : 3 crans, pas de 50)
  function pas(n) { return n > 1 ? 100 / (n - 1) : 1; }

  // Le réglage complet à envoyer. chg : {mode}, {couleur, n} (case n, de 0 à 2), ou {} (curseurs, garder).
  // Une couleur choisie sur un effet sans couleur passe la carte en couleur fixe.
  // Chaque case de l'effet est remplie : une case pas choisie prend la couleur de la case 1.
  function reglage(e, chg, curseurs, cases) {
    if (!e || !e.modes || !e.modes.length) return null;
    const actif = e.actif || {};
    const trouver = n => e.modes.find(m => m.nom.toLowerCase() === String(n || '').toLowerCase()) || null;
    let m = trouver(chg.mode || actif.nom);
    if (chg.couleur && (!m || !m.couleurs)) m = trouver('direct') || trouver('static') || m;
    if (!m) return null;
    const c = cases.slice();
    if (chg.couleur) c[chg.n || 0] = chg.couleur;
    const premiere = c[0] || (actif.couleurs || [])[0] || null;
    const couleurs = [];
    for (let i = 0; i < Math.min(m.couleurs, CASES); i++) couleurs.push(c[i] || premiere);
    return { mode: m.nom, couleurs: premiere ? couleurs : [],
             vitesse: m.vitesse ? Math.round(curseurs.vitesse) : null,
             lumiere: m.lumiere ? Math.round(curseurs.lumiere) : null };
  }

  function el(sel) { return racine.querySelector(sel); }

  function ligneCouleurs(n) {
    const teintes = TEINTES.map(t => `<button type="button" class="cg-teinte" data-teinte="${t[0]}" style="background:${t[1]}" title="${NOMS_COULEURS[t[0]]}" aria-label="${NOMS_COULEURS[t[0]]}"></button>`).join('');
    const comme = n ? `<button type="button" class="cg-comme" data-comme title="Même couleur que la couleur 1">= 1</button>` : '';
    return `<div class="cg-couleurs" data-case="${n}"><span class="cg-etiq">Couleur ${n + 1}</span><div class="cg-teintes" role="group" aria-label="Couleur ${n + 1} de la carte graphique">${comme}${teintes}` +
           `<label class="cg-autre" title="Autre couleur"><input type="color" value="#00ff14" aria-label="Autre couleur ${n + 1}"></label></div></div>`;
  }

  function construire() {
    const lighting = document.getElementById('lighting');
    if (!lighting) return false;
    racine = document.createElement('div');
    racine.id = 'cg';
    racine.className = 'cg cg-off';
    let lignes = '';
    for (let n = 0; n < CASES; n++) lignes += ligneCouleurs(n);
    racine.innerHTML =
      `<p class="hint cg-etat" role="status">Recherche de la carte graphique...</p>` +
      `<div class="cg-reglages"><h3>Effet</h3><div class="cg-modes" role="group" aria-label="Effet de la carte graphique"></div>` +
      `<p class="hint cg-aide" role="status"></p>${lignes}` +
      `<div class="cg-ligne" data-cg="vitesse"><label for="cg-vitesse">Vitesse</label><input type="range" id="cg-vitesse" min="0" max="100" value="50"><span class="cg-val">50</span></div>` +
      `<div class="cg-ligne" data-cg="lumiere"><label for="cg-lumiere">Lumière</label><input type="range" id="cg-lumiere" min="0" max="100" value="100"><span class="cg-val">100</span></div>` +
      `<div class="cg-pied"><button type="button" class="save-btn" id="cg-garder" title="La carte garde ce réglage après un redémarrage, même sans OpenRGB">Garder dans la carte</button><small class="cg-note" role="status"></small></div></div>`;
    const apres = document.getElementById('zone-behavior');
    if (apres && apres.parentNode === lighting) apres.after(racine); else lighting.append(racine);

    el('.cg-modes').addEventListener('click', ev => {
      const b = ev.target.closest('[data-mode]');
      if (b) choisir({ mode: b.dataset.mode });
    });
    el('.cg-modes').addEventListener('mouseover', ev => {
      const b = ev.target.closest('[data-mode]');
      if (b) { survol = b.dataset.mode; montrerAide(); }
    });
    el('.cg-modes').addEventListener('mouseleave', () => { survol = null; montrerAide(); });
    for (const ligne of racine.querySelectorAll('.cg-couleurs')) {
      const n = Number(ligne.dataset.case);
      ligne.addEventListener('click', ev => {
        const b = ev.target.closest('[data-teinte]');
        if (b) choisir({ couleur: b.dataset.teinte, n });
        else if (ev.target.closest('[data-comme]')) { choix[n] = null; choisir({}); }
      });
      ligne.querySelector('input[type=color]').addEventListener('change', ev => choisir({ couleur: ev.target.value, n }));
    }
    for (const cle of ['vitesse', 'lumiere']) {
      const input = el('#cg-' + cle);
      input.addEventListener('input', () => { input.nextElementSibling.textContent = input.value; });
      input.addEventListener('change', () => choisir({}));
    }
    el('#cg-garder').addEventListener('click', () => choisir({}, true));
    // La zone choisie : après le clic du tableau (evenements.js), qui change ledZoneTarget
    document.addEventListener('click', ev => { if (ev.target.closest && ev.target.closest('.zone-btn')) suivreZone(); });
    suivreZone();
    return true;
  }

  function zone() { try { return ledZoneTarget; } catch (e) { return null; } }   // global du tableau (etat.js)
  function suivreZone() {
    const lighting = document.getElementById('lighting');
    if (lighting) lighting.classList.toggle('zone-gpu', zone() === 'gpu');
    if (zone() === 'gpu') plusTard(0);
  }

  function curseurs() { return { vitesse: Number(el('#cg-vitesse').value), lumiere: Number(el('#cg-lumiere').value) }; }

  function choisir(chg, garder) {
    if (chg.couleur) choix[chg.n || 0] = chg.couleur;
    const r = reglage(etat, chg, curseurs(), choix);
    if (!r) return;
    // Montré tout de suite ; envoyé 350 ms après le dernier geste (la carte est lente)
    etat.actif = { nom: r.mode, couleurs: r.couleurs.map(ledDe), vitesse: r.vitesse, lumiere: r.lumiere };
    dessiner();
    clearTimeout(envoiT);
    if (garder) r.garder = true;
    envoiT = setTimeout(() => { envoiT = null; envoyer(r); }, garder ? 0 : ATTENTE);
  }

  function noter(texte, refus) {
    const n = el('.cg-note');
    n.textContent = texte || '';
    n.classList.toggle('cg-refus', !!refus);
  }

  async function envoyer(r) {
    try {
      const rep = await fetch('/api/gpu', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(r) });
      const data = await rep.json();
      if (!rep.ok) { noter(data.erreur || 'Refusé', true); return; }
      etat = data;
      noter(r.garder ? 'Gardé dans la carte' : '');
      dessiner();
    } catch (e) {
      noter('Serveur injoignable', true);
    }
    plusTard(800);
  }

  function plusTard(ms) { clearTimeout(lectureT); lectureT = setTimeout(lire, ms); }

  async function lire() {
    try {
      if (!document.hidden) {
        const rep = await fetch('/api/gpu', { cache: 'no-store' });
        if (rep.ok) {
          const data = await rep.json();
          // Un réglage pas encore parti : garder ce qui est montré
          if (envoiT && etat) data.actif = etat.actif;
          etat = data;
          dessiner();
        }
      }
    } catch (e) { /* serveur en redémarrage : on réessaie */ }
    plusTard(!etat || etat.etat !== 'prete' || etat.occupe ? VITE : LENT);
  }

  function montrerAide() {
    if (!etat) return;
    const nom = survol || (etat.actif && etat.actif.nom);
    const m = (etat.modes || []).find(x => x.nom === nom);
    el('.cg-aide').textContent = m ? nomMode(m.nom) + ' : ' + aide(m) : '';
  }

  // La case GPU du choix des zones : l'effet en cours et ses deux premières couleurs
  function dessinerCase() {
    const btn = document.querySelector('.zone-btn[data-zone="gpu"]');
    if (!btn) return;
    const prete = etat && etat.etat === 'prete';
    const actif = (prete && etat.actif) || {};
    const effetEnCours = prete ? nomMode(actif.nom) || '-' : 'Absente';
    btn.querySelector('small').textContent = effetEnCours;
    btn.classList.toggle('is-off', !prete || String(actif.nom || '').toLowerCase() === 'off');
    const c = actif.couleurs || [];
    btn.querySelectorAll('.zone-dots i').forEach((dot, i) => {
      const v = c[i] || c[0];
      dot.style.background = v ? ecranDe(v) : 'transparent';
    });
    btn.title = prete ? `Carte graphique · ${effetEnCours}` : 'Carte graphique · ' + (etat ? etat.message : '');
  }

  function dessiner() {
    if (!racine || !etat) return;
    dessinerCase();
    const prete = etat.etat === 'prete';
    racine.classList.toggle('cg-off', !prete);
    el('.cg-etat').textContent = prete ? (etat.nom || '') + ' · la carte joue l\'effet toute seule, sans suivre la musique.' : (etat.message || '');
    if (!prete) return;
    const actif = etat.actif || {};
    const boite = el('.cg-modes');
    const cle = etat.modes.map(m => m.nom).join('|');
    if (boite.dataset.cle !== cle) {
      boite.dataset.cle = cle;
      boite.innerHTML = '';
      for (const m of etat.modes) {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'save-btn cg-mode';
        b.dataset.mode = m.nom;
        b.dataset.aide = aide(m);
        b.textContent = nomMode(m.nom);
        b.title = aide(m);
        boite.append(b);
      }
    }
    for (const b of boite.querySelectorAll('[data-mode]')) {
      const on = b.dataset.mode === actif.nom;
      b.classList.toggle('active', on);
      b.setAttribute('aria-pressed', String(on));
    }
    montrerAide();
    const m = etat.modes.find(x => x.nom === actif.nom) || {};
    const couleurs = actif.couleurs || [];
    for (const ligne of racine.querySelectorAll('.cg-couleurs')) {
      const n = Number(ligne.dataset.case);
      ligne.hidden = n >= (m.couleurs || 0);
      const v = ledDe(couleurs[n]);
      const meme = n > 0 && !choix[n];
      for (const b of ligne.querySelectorAll('[data-teinte]')) b.classList.toggle('cg-on', !meme && ledDe(b.dataset.teinte) === v);
      const comme = ligne.querySelector('[data-comme]');
      if (comme) comme.classList.toggle('cg-on', meme);
    }
    for (const k of ['vitesse', 'lumiere']) {
      const ligne = racine.querySelector(`[data-cg="${k}"]`);
      const input = ligne.querySelector('input');
      ligne.classList.toggle('cg-sans', !m[k]);
      input.disabled = !m[k];
      input.step = String(pas(m['crans_' + k] || 0));
      if (actif[k] != null && document.activeElement !== input) {
        input.value = actif[k];
        input.nextElementSibling.textContent = actif[k];
      }
    }
  }

  window.carteGraphique = { lire, etat: () => etat, calcul: { nomMode, aide, reglage, ledDe, pas } };
  if (construire()) lire();
})();
