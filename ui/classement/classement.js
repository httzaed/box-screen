(function () {
  'use strict';
  // ── Le classement du dimanche soir ── « Phospho, le classement », ou oui à sa proposition du dimanche après 19 h.
  // Le serveur prépare tout (phospho_classement.py) ; ici, la mise en scène : une place à la fois, du 10 au 1,
  // Phospho parle (Piper), 12 s de l'extrait, un flash des LED (or pour le numéro 1).
  const EXTRAIT_MS = 12000;       // un peu moins que l'extrait entier : l'émission avance
  const SANS_EXTRAIT_MS = 2500;
  const VID = /^[A-Za-z0-9_-]{11}$/;
  const $ = id => document.getElementById(id);
  const root = $('classement');
  let open = false, gen = 0, em = null, fini = false, lecture = null;

  const post = (action, body) => fetch('/api/classement/' + action, { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                                                      body: JSON.stringify(body || {}) })
    .then(r => r.json()).catch(() => ({ ok: false }));
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const bulle = (t, ms) => { if (t && window.phospho) { try { window.phospho.dire(t, ms); } catch (e) {} } };
  const react = (face, pose, ms) => { if (window.phospho) { try { window.phospho.react(face, pose, ms); } catch (e) {} } };
  // Le temps de dire une phrase (Piper parle à peu près à 15 caractères par seconde)
  const duree = t => Math.max(2000, Math.min(9000, 900 + String(t || '').length * 65));

  function mouvement(m) {
    if (!m) return ['', false];
    if (m.type === 'nouvelle') return ['Nouvelle entrée', true];
    if (m.type === 'retour') return ['Retour', true];
    if (m.type === 'monte') return ['▲ ' + m.de, true];
    if (m.type === 'descend') return ['▼ ' + m.de, false];
    return ['= Stable', false];
  }

  async function parler(i, texte) {
    const r = await post('dire', { i });
    bulle(texte, duree(texte) + 1500);
    return r;
  }

  function carte(p) {
    const c = $('cl-card');
    $('cl-wait').hidden = true;
    c.hidden = false;
    c.classList.toggle('un', p.rang === 1);
    c.classList.remove('entre'); void c.offsetWidth; c.classList.add('entre');
    $('cl-rank').innerHTML = '<small>N°</small>' + p.rang;
    const [txt, haut] = p.rang === 1 && p.semaines_n1 >= 2 ? ['N°1 · ' + p.semaines_n1 + ' semaines', true] : mouvement(p.mouvement);
    $('cl-mv').textContent = txt;
    $('cl-mv').classList.toggle('bas', !haut);
    $('cl-t').textContent = p.title;
    $('cl-a').textContent = p.artist;
    $('cl-n').textContent = p.plays + ' écoute' + (p.plays > 1 ? 's' : '') + ' · ' + p.minutes + ' min';
    const img = $('cl-cov');
    if (VID.test(p.vid || '')) { img.src = 'https://i.ytimg.com/vi/' + p.vid + '/hqdefault.jpg'; img.hidden = false; }
    else { img.removeAttribute('src'); img.hidden = true; }
    for (const li of $('cl-list').children) li.classList.remove('now');
    const li = document.createElement('li');
    li.className = 'now';
    const b = document.createElement('b'), s = document.createElement('span'), e = document.createElement('em');
    b.textContent = p.rang; s.textContent = p.title + ' · ' + p.artist; e.textContent = mouvement(p.mouvement)[0];
    li.append(b, s, e);
    $('cl-list').prepend(li);                          // le numéro 1 finit en haut de la liste
  }

  async function show() {
    if (open) return;
    open = true; fini = false;
    const g = ++gen;
    root.hidden = false;
    document.body.classList.add('cl-ici');
    $('cl-card').hidden = true;
    $('cl-wait').hidden = false;
    $('cl-wait').textContent = 'Phospho installe le plateau…';
    $('cl-list').innerHTML = '';
    let d = null;
    try { d = await fetch('/api/classement/emission', { cache: 'no-store' }).then(r => r.json()); } catch (e) {}
    if (g !== gen) return;
    if (!d || !d.ok) {
      $('cl-wait').textContent = (d && d.message) || 'Pas de classement pour l’instant.';
      bulle(d && d.message, 6000);
      return;
    }
    em = d;
    $('cl-semaine').textContent = d.semaine;
    const ex = window.extraits;
    if (ex) d.places.forEach(p => { if (p.n) ex.charger(p.n).catch(() => null); });
    if (ex) await ex.pauseMusique();
    if (g !== gen) return;
    react('content', 'presente', 3000);
    $('cl-wait').textContent = d.intro;
    await parler(0, d.intro);
    await wait(duree(d.intro));
    for (let k = 0; k < d.places.length; k++) {
      if (g !== gen) return;
      const p = d.places[k];
      carte(p);
      post('led', { kind: p.rang === 1 ? 'or' : 'place' });
      if (p.rang === 1) react('etoiles', 'fete', 4000);
      await parler(k + 1, p.phrase);
      await wait(duree(p.phrase));
      if (g !== gen) return;
      if (p.n && ex) {
        try {
          lecture = await ex.jouer(p.n);
          await Promise.race([lecture.fin, wait(EXTRAIT_MS)]);
          if (lecture) lecture.arreter();
        } catch (e) { await wait(SANS_EXTRAIT_MS); }
        lecture = null;
      } else {
        await wait(SANS_EXTRAIT_MS);
      }
    }
    if (g !== gen) return;
    await parler(d.places.length + 1, d.fin);
    await post('vu');
    fini = true;
    react('content', 'salut', 3000);
    if (ex) { try { await ex.reprendreMusique(); } catch (e) {} }
  }

  function hide() {
    if (!open) return;
    open = false;
    gen++;
    if (lecture) { try { lecture.arreter(); } catch (e) {} lecture = null; }
    try { window.extraits.reprendreMusique(); } catch (e) {}
    root.hidden = true;
    document.body.classList.remove('cl-ici');
    em = null;
  }

  $('cl-close').addEventListener('click', hide);
  window.classement = { show, hide, get open() { return open; }, get fini() { return fini; } };

  // Ouvert : Échap ferme, les autres raccourcis attendent. Pas de touche pour l'ouvrir (la voix ou sa proposition).
  window.addEventListener('keydown', e => {
    if (!open || e.ctrlKey || e.altKey || e.metaKey) return;
    e.stopImmediatePropagation();
    if (e.key === 'Escape') { e.preventDefault(); hide(); }
  }, true);
})();
