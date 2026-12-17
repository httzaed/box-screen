(function () {
  'use strict';
  // ── Réglages (touche U, 11 décembre) ── ce qui ne se réglait qu'en ouvrant un JSON, rangé en six cartes :
  // voix, réveil, cerveau (Claude), LED, yeux, ménage. Et la couleur du dashboard, en haut, à côté du titre. Le serveur (reglages.py) lit chaque réglage dans son fichier
  // et le change par le module qui le possède : la page ne fait que montrer et envoyer un réglage à la fois.
  // GET /api/reglages toutes les 4 s quand c'est ouvert ; POST /api/reglages {cle, valeur} ; {essai: 'voix'}.
  const $ = id => document.getElementById(id);
  const root = $('reglages'), grille = $('rg-grille'), etatEl = $('rg-etat');
  let open = false, gen = 0, etat = null, lignes = [], sel = 0, timer = null, enCours = 0;
  const attente = {};                          // cle -> minuterie d'un nombre pas encore envoyé
  const local = {};                            // cle -> valeur montrée avant la réponse du serveur

  const el = (tag, cls, texte) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (texte !== undefined) e.textContent = texte;
    return e;
  };
  const virgule = (v, n) => Number(v).toFixed(n).replace('.', ',');
  const reglage = cle => etat && etat.reglages.find(r => r.cle === cle);
  const valeurDe = r => (r.cle in local ? local[r.cle] : r.valeur);

  // ── Ce qu'on montre d'une valeur ──
  function texteDe(r, v) {
    if (v === null || v === undefined) return '?';
    if (r.sorte === 'oui_non') return v ? 'OUI' : 'NON';
    if (r.sorte === 'choix') { const c = (r.choix || []).find(c => c[0] === v); return c ? c[1] : String(v); }
    if (r.sorte === 'texte') return String(v);
    if (r.format === 'pourcent') return Math.round(v * 100) + ' %';
    if (r.format === 'decimal') return virgule(v, 2);
    if (r.format === 'cote') return Math.abs(v) < 1e-9 ? 'en face' : virgule(Math.abs(v), 2) + (v < 0 ? ' à gauche' : ' à droite');
    return (r.entier ? String(Math.round(v)) : virgule(v, 2)) + (r.unite ? ' ' + r.unite : '');
  }

  function dire(texte, err) {
    etatEl.textContent = texte || '';
    etatEl.classList.toggle('err', !!err);
  }

  // La couleur du dashboard (couleurs.py) : le serveur l'écrit sur <body> au chargement ; ici, on la change tout de suite.
  function teindre(id) {
    const d = document.body && document.body.dataset;
    if (!d || !id || (d.couleur || 'vert') === id) return;
    d.couleur = id;
    window.dispatchEvent(new CustomEvent('boxscreen:couleur', { detail: { couleur: id } }));   // les images de Phospho suivent (kit.js)
  }

  // ── Les contrôles ──
  function bouton(texte, quoi, aria) {
    const b = el('button', '', texte);
    b.type = 'button';
    b.tabIndex = -1;
    if (aria) b.setAttribute('aria-label', aria);
    b.addEventListener('click', ev => { ev.stopPropagation(); quoi(); });
    return b;
  }

  function construireLigne(r) {
    const ligne = el('div', 'rg-ligne');
    ligne.dataset.cle = r.cle;
    ligne.tabIndex = -1;
    const nom = el('div', 'rg-nom');
    nom.append(el('b', '', r.nom), el('small', '', r.aide || ''));
    const ctl = el('div', 'rg-ctl');
    if (r.sorte === 'oui_non') {
      const b = bouton('', () => changer(r.cle, 0));
      b.className = 'rg-oui';
      ctl.append(b);
    } else if (r.format === 'palette') {
      // Les couleurs du dashboard : une pastille par palette (.pal-<couleur>, ui/tableau/palettes.css)
      ligne.classList.add('rg-couleurs');
      ctl.classList.add('rg-palettes');
      (r.choix || []).forEach(c => {
        const b = bouton('', () => envoyer(r.cle, c[0]));
        b.className = 'rg-pal pal-' + c[0];
        const tons = el('span', 'rg-tons');
        for (let i = 0; i < 5; i++) tons.append(el('i'));
        b.append(tons, el('b', '', c[1]));
        ctl.append(b);
      });
    } else if (r.sorte === 'choix' && (r.choix || []).length <= 3) {
      const seg = el('div', 'rg-seg');
      (r.choix || []).forEach(c => seg.append(bouton(c[1], () => envoyer(r.cle, c[0]))));
      ctl.append(seg);
    } else if (r.sorte === 'texte') {
      const inp = el('input', 'rg-texte');
      inp.type = 'text'; inp.maxLength = 40; inp.spellcheck = false;
      inp.setAttribute('aria-label', r.nom);
      inp.addEventListener('keydown', ev => {
        if (ev.key === 'Enter') { ev.preventDefault(); inp.blur(); }
        else if (ev.key === 'Escape') { ev.preventDefault(); inp.value = texteDe(r, reglage(r.cle).valeur); inp.blur(); }
      });
      inp.addEventListener('change', () => { if (inp.value.trim() !== reglage(r.cle).valeur) envoyer(r.cle, inp.value); });
      ctl.append(inp);
    } else {
      ctl.append(bouton('‹', () => changer(r.cle, -1), 'moins'), el('span', 'rg-val'),
                 bouton('›', () => changer(r.cle, 1), 'plus'));
    }
    ligne.append(nom, ctl);
    if (r.sorte === 'nombre') {
      const barre = el('i', 'rg-barre');
      barre.append(el('i'));
      barre.addEventListener('click', ev => {
        const b = barre.getBoundingClientRect(), x = Math.max(0, Math.min(1, (ev.clientX - b.left) / (b.width || 1)));
        const cur = reglage(r.cle);
        envoyer(r.cle, cur.mini + Math.round(x * (cur.maxi - cur.mini) / cur.pas) * cur.pas);
      });
      ligne.append(barre);
    }
    ligne.addEventListener('mousedown', () => choisir(lignes.indexOf(ligne)));
    return ligne;
  }

  // Trois colonnes, deux cartes chacune : les hauteurs s'équilibrent (le cerveau, la plus haute, avec le ménage).
  const COLONNES = [['voix', 'led'], ['reveil', 'yeux'], ['cerveau', 'menage']];

  function construire() {
    grille.innerHTML = '';
    lignes = [];
    const haut = $('rg-couleur');                // la couleur du dashboard : dans l'en-tête, sans carte (la page tient toujours en 1080p)
    haut.innerHTML = '';
    const cols = COLONNES.map(() => grille.appendChild(el('div', 'rg-col')));
    const ordre = [...COLONNES.flat(), 'dashboard'];     // au clavier, la couleur vient en dernier : ↑ depuis le premier réglage
    const parties = etat.parties.slice().sort((a, b) => (ordre.indexOf(a.id) + 99) % 99 - (ordre.indexOf(b.id) + 99) % 99);
    for (const p of parties) {
      if (p.id === 'dashboard') {
        etat.reglages.filter(r => r.partie === p.id).forEach(r => { const l = construireLigne(r); haut.append(l); lignes.push(l); });
        continue;
      }
      const carte = el('section', 'rg-carte');
      carte.dataset.partie = p.id;
      const tete = el('div', 'rg-tete');
      tete.append(el('h3', '', p.nom), el('code', '', p.fichier), el('small', '', p.sous_titre));
      carte.append(tete);
      for (const r of etat.reglages.filter(r => r.partie === p.id)) {
        const l = construireLigne(r);
        carte.append(l);
        lignes.push(l);
      }
      if (p.id === 'voix') {
        const b = el('button', 'rg-b rg-essai', 'Écouter sa voix');
        b.type = 'button';
        b.addEventListener('click', essayerVoix);
        carte.append(b);
      }
      const infos = el('ul', 'rg-infos');
      infos.dataset.partie = p.id;
      carte.append(infos);
      const c = COLONNES.findIndex(liste => liste.includes(p.id));
      (cols[c] || cols.reduce((a, b) => (a.childElementCount <= b.childElementCount ? a : b))).append(carte);
    }
    sel = Math.max(0, Math.min(sel, lignes.length - 1));
    montrer();
  }

  // Met les valeurs du serveur dans les contrôles déjà construits (sans tout refaire : le focus reste).
  function montrer() {
    for (const ligne of lignes) {
      const r = reglage(ligne.dataset.cle);
      if (!r) continue;
      const v = valeurDe(r), indispo = !!r.indispo;
      ligne.classList.toggle('indispo', indispo);
      ligne.querySelectorAll('button, input').forEach(b => { b.disabled = indispo; });
      if (indispo) ligne.querySelector('.rg-nom small').textContent = 'Pas disponible en ce moment.';
      else if (!ligne.classList.contains('err')) ligne.querySelector('.rg-nom small').textContent = r.aide || '';
      if (r.sorte === 'oui_non') {
        const b = ligne.querySelector('.rg-oui');
        b.textContent = texteDe(r, v);
        b.setAttribute('aria-pressed', String(v === true));
      } else if (r.sorte === 'texte') {
        const inp = ligne.querySelector('input');
        if (document.activeElement !== inp) inp.value = v === null || v === undefined ? '' : String(v);
      } else if (r.format === 'palette') {
        ligne.querySelectorAll('.rg-pal').forEach((b, i) => b.setAttribute('aria-pressed', String(r.choix[i] && r.choix[i][0] === v)));
        teindre(v);
      } else if (ligne.querySelector('.rg-seg')) {
        ligne.querySelectorAll('.rg-seg button').forEach((b, i) => b.setAttribute('aria-pressed', String(r.choix[i] && r.choix[i][0] === v)));
      } else {
        ligne.querySelector('.rg-val').textContent = texteDe(r, v);
        const barre = ligne.querySelector('.rg-barre i');
        if (barre && typeof v === 'number') barre.style.width = Math.round(100 * (v - r.mini) / (r.maxi - r.mini)) + '%';
      }
      const parent = r.depend && reglage(r.depend);
      ligne.classList.toggle('eteint', !!parent && valeurDe(parent) === false);   // sans effet tant que l'autre est à non
      ligne.classList.toggle('sel', lignes.indexOf(ligne) === sel);
    }
    document.querySelectorAll('#reglages .rg-infos').forEach(ul => {
      const t = ((etat.infos || {})[ul.dataset.partie] || []);
      if (ul.dataset.texte === t.join('\n')) return;
      ul.dataset.texte = t.join('\n');
      ul.innerHTML = '';
      t.forEach(x => ul.append(el('li', '', x)));
      ul.hidden = !t.length;
    });
  }

  function choisir(i) {
    if (!lignes.length) return;
    sel = (i + lignes.length) % lignes.length;
    lignes.forEach((l, k) => l.classList.toggle('sel', k === sel));
    const l = lignes[sel];
    try { l.focus({ preventScroll: true }); } catch (e) {}
    if (l.scrollIntoView) l.scrollIntoView({ block: 'nearest' });
  }

  // ── Changer ── sens : -1 ou 1 (← →), 0 : basculer (Entrée, clic sur OUI/NON)
  function changer(cle, sens) {
    const r = reglage(cle);
    if (!r || r.indispo) return;
    const v = valeurDe(r);
    if (r.sorte === 'oui_non') return envoyer(cle, !v);
    if (r.sorte === 'choix') {
      const ch = r.choix || [], i = ch.findIndex(c => c[0] === v);
      const j = Math.max(0, Math.min(ch.length - 1, (i < 0 ? 0 : i) + (sens || 1)));
      if (ch[j] && ch[j][0] !== v) envoyer(cle, ch[j][0]);
      return;
    }
    if (r.sorte === 'texte') {
      const inp = lignes[sel] && lignes[sel].querySelector('input');
      if (inp) { inp.focus(); inp.select(); }
      return;
    }
    if (!sens) return;
    const n = Math.round(Math.max(r.mini, Math.min(r.maxi, (typeof v === 'number' ? v : r.mini) + sens * r.pas)) * 10000) / 10000;
    if (n === v) return;
    local[cle] = n;                            // montré tout de suite, envoyé quand on arrête d'appuyer
    montrer();
    clearTimeout(attente[cle]);
    attente[cle] = setTimeout(() => { delete attente[cle]; envoyer(cle, n); }, 350);
  }

  async function poster(corps) {
    const res = await fetch('/api/reglages', { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                               body: JSON.stringify(corps) });
    let d = null;
    try { d = await res.json(); } catch (e) {}
    return { ok: res.ok, d };
  }

  async function envoyer(cle, valeur) {
    const r = reglage(cle);
    if (!r) return;
    local[cle] = valeur;
    montrer();
    enCours++;
    try {
      const { ok, d } = await poster({ cle, valeur });
      if (local[cle] === valeur) delete local[cle];
      const ligne = lignes.find(l => l.dataset.cle === cle);
      if (ok && d && d.reglages) {
        etat = d;
        if (ligne) ligne.classList.remove('err');
        dire(r.nom + ' : ' + texteDe(reglage(cle), reglage(cle).valeur) + ', gardé.');
        reaction(cle);
      } else {
        const msg = (d && d.erreur) || 'Refusé par le serveur.';
        dire(r.nom + ' : ' + msg, true);
        if (ligne) {
          ligne.classList.add('err');
          ligne.querySelector('.rg-nom small').textContent = msg;
          setTimeout(() => { ligne.classList.remove('err'); montrer(); }, 4000);
        }
      }
    } catch (e) {
      if (local[cle] === valeur) delete local[cle];
      dire('Le serveur ne répond pas.', true);
    } finally {
      enCours--;
      montrer();
    }
  }

  // Phospho passe devant la page quelques secondes : pour écouter sa voix (voir sa bouche), ou quand il réagit.
  // Le reste du temps il reste derrière : sa bulle cacherait la carte du ménage.
  let devant = null;
  function montrerPhospho(ms) {
    document.body.classList.add('rg-voix');
    clearTimeout(devant);
    devant = setTimeout(() => document.body.classList.remove('rg-voix'), ms);
  }

  // Phospho réagit à quelques réglages qui le touchent.
  function reaction(cle) {
    const p = window.phospho;
    if (!p) return;
    const v = reglage(cle) && reglage(cle).valeur;
    if (['cerveau.claude', 'menage.actif', 'yeux.photos'].includes(cle) && v === false) montrerPhospho(5500);
    try {
      if (cle === 'cerveau.claude' && v === false) p.dire('Ollama seul, alors. Je pense plus lentement, mais chez toi. Ça te va, Hedi ?', 5000);
      else if (cle === 'menage.actif' && v === false) p.dire("Plus de ménage ? Je regarde ailleurs, Hedi, promis. Tu me rappelles ?", 5000);
      else if (cle === 'yeux.photos' && v === false) p.dire('Plus de photos. Je garderai les yeux, juste les yeux. OK, Hedi ?', 5000);
    } catch (e) {}
  }

  async function essayerVoix() {
    try {
      const { ok, d } = await poster({ essai: 'voix' });
      if (ok && d && d.ok) {
        dire('Il parle avec sa voix réglée.');
        montrerPhospho(7000);
        if (window.phospho && d.phrase) { try { window.phospho.dire(d.phrase, 4000); } catch (e) {} }
      }
      else dire((d && d.erreur) || 'Il ne peut pas parler maintenant.', true);
    } catch (e) { dire('Le serveur ne répond pas.', true); }
  }

  async function rafraichir() {
    const g = gen;
    try {
      const res = await fetch('/api/reglages');
      const d = await res.json();
      if (g !== gen || !d || !d.reglages) return null;
      const neuf = !etat || etat.reglages.map(r => r.cle + (r.choix || []).length).join() !== d.reglages.map(r => r.cle + (r.choix || []).length).join();
      if (enCours && !neuf) return d;          // une réponse à un envoi arrive : elle fera foi
      etat = d;
      if (neuf) construire(); else montrer();
      return d;
    } catch (e) {
      if (g === gen) dire('Le serveur ne répond pas.', true);
      return null;
    }
  }

  async function show() {
    if (open) return;
    document.querySelectorAll('dialog[open]').forEach(d => d.close());     // l'aide ou le choix des paroles passeraient devant
    open = true;
    const g = ++gen;
    root.hidden = false;
    document.body.classList.add('rg-ici');
    dire('Je regarde tes réglages…');
    const d = await rafraichir();
    if (g !== gen) return;
    if (d) { dire(''); choisir(sel); }
    timer = setInterval(rafraichir, 4000);
  }

  function hide() {
    if (!open) return;
    for (const cle of Object.keys(attente)) {        // un nombre pas encore envoyé part quand même
      clearTimeout(attente[cle]); delete attente[cle];
      if (cle in local) envoyer(cle, local[cle]);
    }
    open = false;
    gen++;
    clearInterval(timer); timer = null;
    if (document.activeElement && root.contains(document.activeElement)) document.activeElement.blur();
    root.hidden = true;
    document.body.classList.remove('rg-ici', 'rg-voix');
  }

  $('rg-close').addEventListener('click', hide);
  // Un clic sur un bouton ne lui donne pas le focus : Espace et Entrée restent aux touches de la page (pas de double effet).
  root.addEventListener('mousedown', e => { if (e.target.closest && e.target.closest('button')) e.preventDefault(); });
  const roue = $('rg-bouton');                      // la roue dentée, à côté du ? dans l'en-tête
  if (roue) roue.addEventListener('click', () => show());
  window.reglages = { show, hide, toggle: () => (open ? hide() : show()), get open() { return open; },
                      get etat() { return etat; } };

  // ── Touches ── U ouvre partout, par-dessus l'écran du moment (chambre, ville, Wrapped, Valorant...), qu'on retrouve en fermant.
  // Seule exception : une partie du jeu de rythme en train de se jouer. Ouvert : il prend toutes les touches.
  // Placé avant le jeu de rythme : ses touches passent avant celles des autres écrans.
  const occupe = () => !!(window.rythme && window.rythme.joue);
  window.addEventListener('keydown', e => {
    if (e.ctrlKey || e.altKey || e.metaKey) return;
    const k = e.key.toLowerCase();
    if (!open) {
      if (e.target.closest && e.target.closest('input, select, textarea, [contenteditable]')) return;
      if (k !== 'u' || e.repeat || occupe()) return;
      e.preventDefault(); e.stopImmediatePropagation(); show();
      return;
    }
    if (e.target.closest && e.target.closest('#reglages input')) return;   // le champ garde ses touches
    e.stopImmediatePropagation();
    if (k === 'escape' || (k === 'u' && !e.repeat)) { e.preventDefault(); hide(); }
    else if (k === 'arrowdown') { e.preventDefault(); choisir(sel + 1); }
    else if (k === 'arrowup') { e.preventDefault(); choisir(sel - 1); }
    else if (k === 'arrowleft' || k === 'arrowright') {
      e.preventDefault();
      if (lignes[sel]) changer(lignes[sel].dataset.cle, k === 'arrowleft' ? -1 : 1);
    }
    else if (k === 'enter' || k === ' ') {
      e.preventDefault();
      if (lignes[sel]) changer(lignes[sel].dataset.cle, 0);
    }
  }, true);
})();
