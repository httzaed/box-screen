(function () {
  'use strict';
  // ── Les étapes de ton écoute (etapes.py) ── la 100e écoute d'un morceau, 30 jours de musique d'affilée...
  // Le serveur envoie l'évènement SSE « etape » (relayé en boxscreen:etape par tableau/sse.js) au moment où
  // la carte dorée passe sur le boîtier. Ici : la même carte en haut du dashboard, au-dessus de tout, 9 s
  // (un clic la ferme), Phospho fait la fête et dit sa phrase. Plusieurs à la fois : l'une après l'autre.
  // Elle ne prend aucune touche. window.etapes.montrer(d) pour essayer à la main.
  const root = document.getElementById('etapes');
  const VIE = 9000;
  const file = [], vues = new Set();
  let carte = null, occupe = false, minuterie = null;

  const el = (tag, cls, texte) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (texte !== undefined) e.textContent = texte;
    return e;
  };

  function montrer(d) {
    if (!d || !d.texte) return false;
    if (d.cle && !d.essai) {                          // le SSE qui se reconnecte ne la remontre pas
      if (vues.has(d.cle)) return false;
      vues.add(d.cle);
    }
    file.push(d);
    if (!occupe) suivante();
    return true;
  }

  function suivante() {
    const d = file.shift();
    if (!d) { occupe = false; carte = null; return; }
    occupe = true;
    carte = el('div', 'et-carte' + (d.essai ? ' essai' : ''));
    carte.setAttribute('role', 'status');
    carte.style.setProperty('--vie', VIE / 1000 + 's');
    carte.append(el('div', 'et-flash'));
    const eclats = el('div', 'et-eclats');
    for (let i = 0; i < 12; i++) {
      const e = el('i');
      e.style.setProperty('--x', (6 + i * 8) + '%');
      e.style.setProperty('--y', (55 + (i * 37) % 40) + '%');
      e.style.setProperty('--r', ((i % 2 ? 1 : -1) * (8 + (i * 13) % 30)) + 'deg');
      e.style.setProperty('--d', (0.05 * (i % 6)) + 's');
      eclats.append(e);
    }
    carte.append(eclats, el('small', 'et-label', d.essai ? 'Étape · essai' : 'Étape'), el('p', 'et-texte', d.texte));
    if (d.sous_titre) carte.append(el('p', 'et-sous', d.sous_titre));
    carte.append(el('i', 'et-vie'));
    const c = carte;
    c.addEventListener('click', () => fermer(c));
    root.append(c);
    minuterie = setTimeout(() => fermer(c), VIE);
    const p = window.phospho;
    if (p) {
      try { p.react('etoiles', 'fete', 4000); } catch (e) {}
      if (d.phrase) setTimeout(() => { try { p.dire(d.phrase, 6500); } catch (e) {} }, 600);
    }
  }

  function fermer(c) {
    if (c !== carte || c.classList.contains('out')) return;
    clearTimeout(minuterie);
    c.classList.add('out');
    setTimeout(() => { c.remove(); suivante(); }, 450);
  }

  window.addEventListener('boxscreen:etape', e => montrer(e.detail));
  window.etapes = { montrer, get ouverte() { return !!carte; }, get file() { return file.slice(); } };
})();
