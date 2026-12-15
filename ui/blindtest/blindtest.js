(function () {
  'use strict';
  // ── Blind test (touche Q) ── la page mène la partie, le serveur juge (blindtest.py). Les extraits passent par window.extraits.
  // Avec les potes (salon.py) : P pendant que Phospho prépare les extraits ouvre le salon (QR code, joueurs) ;
  // Entrée lance la partie pour les téléphones. Si des téléphones attendent déjà quand on appuie sur Q, le salon s'ouvre seul.
  const MANCHE_MS = 20000;        // 15 s d'extrait, puis 5 s pour finir sa réponse
  const REVEAL_MS = 4500;         // le morceau dévoilé reste affiché
  const POLL_MS = 300;            // les réponses dites arrivent par /api/blindtest/etat
  const VID = /^[A-Za-z0-9_-]{11}$/;
  const $ = id => document.getElementById(id);
  const root = $('blindtest');
  let open = false, gen = 0, jeu = null, phase = '', salleTimer = null, ipK = 0, nbIps = 1, presents = 0;
  const NOTE = $('bt-note').textContent;

  const post = (action, body) => fetch('/api/blindtest/' + action, { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                                                      body: JSON.stringify(body || {}) })
    .then(r => r.json()).catch(() => ({ ok: false }));
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const dire = (t, ms) => { if (t && window.phospho) { try { window.phospho.dire(t, ms || 5000); } catch (e) {} } };
  const react = (face, pose, ms) => { if (window.phospho) { try { window.phospho.react(face, pose, ms); } catch (e) {} } };
  const pts = n => n + (n > 1 ? ' points' : ' point');

  function vue(id) {
    for (const v of ['bt-wait', 'bt-play', 'bt-reveal', 'bt-end', 'bt-salle']) $(v).hidden = v !== id;
  }

  function etapes() {
    const box = $('bt-steps');
    box.style.setProperty('--n', jeu.manches.length);
    box.innerHTML = jeu.manches.map(() => '<i class="bt-step"></i>').join('');
  }

  function marquer(i, cls) {
    const s = $('bt-steps').children[i];
    if (s) s.className = 'bt-step' + (cls ? ' ' + cls : '');
  }

  function message(texte, bon) {
    const m = $('bt-msg');
    m.textContent = texte || '';
    m.classList.toggle('non', !bon);
  }

  // ── Une réponse jugée (tapée, ou dite et lue dans /etat) ──
  function appliquer(r) {
    if (!jeu || !r || r.seq <= jeu.seq) return;
    jeu.seq = r.seq;
    if (r.i !== jeu.i) return;
    if (r.source === 'pote') {
      if (!r.bon) return;
      message(r.nom + (r.titre && r.artiste ? ' a tout trouvé' : r.titre ? ' a le titre' : ' a l\u2019artiste') + (r.bonus ? ' · bonus' : ''), true);
      dire(r.reaction, 3000);
      react('content', 'applaudit', 1200);
      if (r.termine && jeu.finir) jeu.finir('trouve', r);
      return;
    }
    jeu.score = r.score;
    $('bt-score').textContent = r.score;
    $('bt-t-artiste').classList.toggle('on', !!r.artiste);
    $('bt-t-titre').classList.toggle('on', !!r.titre);
    if (r.bonus) $('bt-t-bonus').classList.add('on');
    if (r.bon) {
      message((r.source === 'voix' ? '« ' + r.texte + ' » · ' : '') + pts(r.points), true);
      dire(r.reaction, 3500);
      react('content', 'applaudit', 1400);
      if (r.termine && jeu.finir) jeu.finir('trouve', r);
    } else if (r.source === 'clavier') {
      message('Non… cherche encore.', false);
      const inp = $('bt-input');
      inp.classList.remove('non'); void inp.offsetWidth; inp.classList.add('non');
    }
  }

  async function manche(i, g) {
    jeu.i = i;
    vue('bt-play');
    $('bt-round').textContent = 'Manche ' + (i + 1) + ' / ' + jeu.manches.length;
    for (const t of ['bt-t-artiste', 'bt-t-titre', 'bt-t-bonus']) $(t).classList.remove('on');
    $('bt-input').value = '';
    message('');
    marquer(i, 'now');
    const ok = await post('manche', { id: jeu.id, i });
    if (g !== gen) return;
    let lecture = null;
    if (ok.ok) {
      try { lecture = await window.extraits.jouer(jeu.manches[i]); } catch (e) { message('Extrait illisible, on passe.', false); }
    }
    if (g !== gen) { if (lecture) lecture.arreter(); return; }
    react('reflechit', 'menton', MANCHE_MS);
    if (!jeu.salon) $('bt-input').focus();
    const t0 = performance.now();
    const fin = await new Promise(res => {
      jeu.finir = (why, data) => { jeu.finir = null; res({ why, data }); };
      if (!ok.ok || !lecture) { jeu.finir('passe'); return; }
      const tick = () => {
        const reste = Math.max(0, MANCHE_MS - (performance.now() - t0));
        $('bt-count').textContent = Math.ceil(reste / 1000);
        $('bt-count').classList.toggle('fin', reste < 5000);
        $('bt-bar').style.transform = 'scaleX(' + (reste / MANCHE_MS).toFixed(3) + ')';
        if (reste <= 0 && jeu.finir) jeu.finir('temps');
      };
      tick();
      jeu.tick = setInterval(tick, 100);
      jeu.poll = setInterval(() => {
        fetch('/api/blindtest/etat?id=' + jeu.id + '&apres=' + jeu.seq, { cache: 'no-store' })
          .then(r => r.json()).then(d => { if (d && d.ok) { d.evenements.forEach(appliquer); if (d.joueurs) potes(d.joueurs); } }).catch(() => {});
      }, POLL_MS);
    });
    arreterManche();
    if (lecture) lecture.arreter();
    if (g !== gen) return;
    const rev = fin.why === 'trouve' ? fin.data : await post('fin', { id: jeu.id, i });
    if (g !== gen) return;
    if (fin.why !== 'trouve') dire(rev.reaction, 4000);
    reveler(rev);
    if (jeu.salon) {
      if (rev.classement) potes(rev.classement);
      marquer(i, (rev.joueurs || []).length ? 'tout' : 'rate');
    } else marquer(i, rev.titre && rev.artiste ? 'tout' : rev.titre || rev.artiste ? 'moitie' : 'rate');
    await wait(REVEAL_MS);
  }

  function arreterManche() {
    if (!jeu) return;
    clearInterval(jeu.tick); clearInterval(jeu.poll);
    jeu.tick = jeu.poll = null;
    jeu.finir = null;
  }

  function reveler(r) {
    const m = (r && r.revele) || {};
    $('bt-r-title').textContent = m.title || '?';
    $('bt-r-artist').textContent = m.artist || '';
    $('bt-r-pts').textContent = r && r.points ? '+' + pts(r.points) : 'Aucun point';
    if (jeu && jeu.salon) {
      const qui = (r && r.joueurs) || [];
      $('bt-r-pts').textContent = qui.length ? qui.map(j => j.nom + ' +' + j.points).join(' · ') : 'Personne n\u2019a trouvé';
    }
    const img = $('bt-cov');
    if (VID.test(m.vid || '')) { img.src = 'https://i.ytimg.com/vi/' + m.vid + '/hqdefault.jpg'; img.hidden = false; }
    else { img.removeAttribute('src'); img.hidden = true; }
    if (r && r.score != null) $('bt-score').textContent = r.score;
    vue('bt-reveal');
  }

  async function terminer(g) {
    const d = await post('terminer', { id: jeu.id });
    try { await window.extraits.reprendreMusique(); } catch (e) {}
    if (g !== gen) return;
    jeu.fini = true;
    vue('bt-end');
    if (d.salon) { finSalon(d); return; }
    $('bt-e-score').innerHTML = (d.score || 0) + '<small> / ' + (d.max || 0) + '</small>';
    $('bt-record').textContent = d.record || 0;
    $('bt-e-sub').innerHTML = d.nouveau_record ? '<b>Nouveau record</b>' + (d.ancien_record ? ' · ancien : ' + d.ancien_record : '')
                                               : 'Record : ' + (d.record || 0);
    const ul = $('bt-e-rates');
    ul.innerHTML = '';
    if (d.rates && d.rates.length) {
      const h = document.createElement('li');
      h.textContent = 'À retrouver la prochaine fois :';
      ul.appendChild(h);
      for (const r of d.rates) {
        const li = document.createElement('li');
        const b = document.createElement('b');
        b.textContent = r.title || '?';
        li.append(b, ' · ' + (r.artist || ''));
        ul.appendChild(li);
      }
    }
    dire(d.reaction, 7000);
    react(d.nouveau_record ? 'etoiles' : 'content', d.nouveau_record ? 'fete' : 'salut', 3000);
    $('bt-again').focus();
  }

  async function show(opts) {
    if (open) return;
    open = true;
    const g = ++gen;
    root.hidden = false;
    document.body.classList.add('bt-ici');
    if (opts && opts.potes) { ouvrirSalle(g); return; }
    await lancer(g, false);
  }

  async function lancer(g, avecPotes) {
    vue('bt-wait');
    $('bt-wait').textContent = 'Phospho prépare les extraits…';
    $('bt-score').textContent = '0';
    $('bt-steps').innerHTML = '';
    $('bt-hint').hidden = true;
    const d = await post('nouvelle', avecPotes ? { salon: true } : undefined);
    if (g !== gen) return;
    if (!d.ok) {
      if (avecPotes) { ouvrirSalle(g, d.message); return; }
      $('bt-wait').textContent = d.message || 'Pas de blind test pour l’instant.';
      dire(d.message, 6000);
      return;
    }
    if (!avecPotes && d.potes > 0) {           // des téléphones attendent : on joue avec eux
      post('abandon', { id: d.id });
      ouvrirSalle(g);
      return;
    }
    jeu = { id: d.id, manches: d.manches, seq: 0, score: 0, i: null, fini: false, salon: !!d.salon };
    root.classList.toggle('bt-salon', jeu.salon);
    $('bt-note').textContent = jeu.salon ? 'Réponses sur vos téléphones · Échap : quitter' : NOTE;
    $('bt-potes').hidden = !jeu.salon;
    if (jeu.salon) potes((d.joueurs || []).map(nom => ({ nom, score: 0 })));
    $('bt-record').textContent = d.record || 0;
    etapes();
    dire(d.annonce, 6000);
    react('content', 'presente', 2500);
    if (!window.extraits) { $('bt-wait').textContent = 'Lecteur d’extraits absent.'; return; }
    phase = 'prepare';
    $('bt-hint').hidden = jeu.salon;
    const premier = window.extraits.charger(d.manches[0]).catch(() => null);
    d.manches.slice(1).forEach(n => window.extraits.charger(n).catch(() => null));
    await Promise.all([premier, window.extraits.pauseMusique(), wait(3000)]);
    if (g !== gen) return;
    phase = 'jeu';
    $('bt-hint').hidden = true;
    for (let i = 0; i < jeu.manches.length; i++) {
      if (g !== gen) return;
      await manche(i, g);
    }
    if (g === gen) await terminer(g);
  }

  // ── Le salon des potes : QR code, joueurs qui arrivent, tableau ──
  function versSalle() {
    if (!jeu) return;
    post('abandon', { id: jeu.id });
    jeu = null;
    ouvrirSalle(++gen);
  }

  function ouvrirSalle(g, msg) {
    phase = 'salle';
    vue('bt-salle');
    root.classList.add('bt-salon');
    $('bt-hint').hidden = true;
    $('bt-potes').hidden = true;
    $('bt-steps').innerHTML = '';
    $('bt-note').textContent = 'Entrée : lancer · Échap : fermer';
    $('bt-salle-msg').textContent = msg || '';
    qr();
    majSalle(g);
    clearInterval(salleTimer);
    salleTimer = setInterval(() => majSalle(g), 1000);
    if (!msg) dire('Scannez le QR code avec vos téléphones, et donnez-moi vos prénoms !', 5000);
    react('content', 'salut', 2000);
    try { $('bt-lancer').focus(); } catch (e) {}
  }

  function qr() { $('bt-qr').src = '/api/salon/qr.svg?ip=' + ipK + '&v=' + Date.now(); }

  function majSalle(g) {
    fetch('/api/salon?ip=' + ipK, { cache: 'no-store' }).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(d => {
      if (g !== gen || phase !== 'salle' || !d) return;
      if ($('bt-salle-msg').textContent.startsWith('Le serveur')) $('bt-salle-msg').textContent = '';
      nbIps = d.adresses || 1;
      $('bt-adr').textContent = String(d.adresse || '').replace(/^https?:\/\//, '');
      const ul = $('bt-joueurs');
      ul.innerHTML = '';
      const js = d.joueurs || [];
      presents = js.filter(j => j.la).length;
      if (!js.length) {
        const li = document.createElement('li');
        li.className = 'vide';
        li.textContent = 'Personne pour l’instant…';
        ul.appendChild(li);
      }
      for (const j of js) {
        const li = document.createElement('li');
        li.className = j.la ? '' : 'parti';
        li.title = j.la ? 'Connecté' : 'Son téléphone ne répond plus';
        const n = document.createElement('span');
        n.textContent = j.nom;
        const x = document.createElement('button');
        x.type = 'button';
        x.textContent = '×';
        x.title = 'Retirer ' + j.nom;
        x.addEventListener('click', () => post('retirer', { id: j.id }).then(() => majSalle(g)), { once: true });
        li.append(n, x);
        ul.appendChild(li);
      }
      const t = d.tableau || [];
      $('bt-tab-bloc').hidden = !t.length;
      $('bt-tab').innerHTML = '';
      for (const l of t.slice(0, 5)) {
        const li = document.createElement('li');
        const b = document.createElement('b');
        b.textContent = l.nom;
        li.append(b, ' ' + pts(l.meilleur) + ' · ' + l.victoires + (l.victoires > 1 ? ' victoires' : ' victoire'));
        $('bt-tab').appendChild(li);
      }
    }).catch(() => {
      if (g !== gen || phase !== 'salle') return;
      $('bt-salle-msg').textContent = 'Le serveur ne connaît pas encore le salon : relance Box Screen (launcher.py).';
    });
  }

  function lancerSalle() {
    if (phase !== 'salle') return;
    if (!presents) { $('bt-salle-msg').textContent = 'Personne n’a encore scanné le QR code.'; return; }
    clearInterval(salleTimer);
    salleTimer = null;
    phase = '';
    lancer(gen, true);
  }

  function potes(lignes) {
    const ol = $('bt-potes');
    ol.innerHTML = '';
    const haut = Math.max(0, ...lignes.map(l => l.score || 0));
    for (const l of lignes) {
      const li = document.createElement('li');
      li.className = l.artiste && l.titre ? 'trouve' : '';
      const n = document.createElement('span');
      n.className = 'n';
      n.textContent = l.nom;
      const ma = document.createElement('span');
      ma.className = 'ma';
      for (const [k, on] of [['A', l.artiste], ['T', l.titre]]) {
        const i = document.createElement('i');
        i.textContent = k;
        if (on) i.className = 'on';
        ma.appendChild(i);
      }
      const b = document.createElement('b');
      b.textContent = l.score || 0;
      li.append(n, ma, b);
      ol.appendChild(li);
    }
    $('bt-score').textContent = haut;
  }

  function finSalon(d) {
    $('bt-potes').hidden = true;
    const g = d.gagnants || [];
    $('bt-e-score').textContent = g.length ? g.join(' et ') : 'Zéro partout';
    $('bt-e-sub').textContent = g.length ? (g.length > 1 ? 'Égalité, ' : 'Gagne avec ') + pts(d.score) + ' sur ' + d.max
                                         : 'Personne n’a marqué';
    const ul = $('bt-e-rates');
    ul.innerHTML = '';
    (d.classement || []).forEach((c, k) => {
      const li = document.createElement('li');
      const b = document.createElement('b');
      b.textContent = (k + 1) + '. ' + c.nom;
      li.append(b, ' · ' + pts(c.score));
      ul.appendChild(li);
    });
    if ((d.tableau || []).length) {
      const h = document.createElement('li');
      h.className = 'bt-qui';
      h.textContent = 'Tableau des potes : ' + d.tableau.slice(0, 3).map(l => l.nom + ' ' + l.meilleur).join(' · ');
      ul.appendChild(h);
    }
    dire(d.reaction, 7000);
    react('etoiles', 'fete', 3000);
    $('bt-again').focus();
  }

  function hide() {
    if (!open) return;
    open = false;
    gen++;
    phase = '';
    clearInterval(salleTimer);
    salleTimer = null;
    root.classList.remove('bt-salon');
    $('bt-potes').hidden = true;
    $('bt-hint').hidden = true;
    $('bt-note').textContent = NOTE;
    if (jeu) {
      arreterManche();
      if (!jeu.fini) post('abandon', { id: jeu.id });
    }
    jeu = null;
    try { window.extraits.reprendreMusique(); } catch (e) {}
    root.hidden = true;
    document.body.classList.remove('bt-ici');
  }

  function rejouer() {
    const avecPotes = !!(jeu && jeu.salon);
    hide();
    show(avecPotes ? { potes: true } : undefined);
  }

  $('bt-form').addEventListener('submit', e => {
    e.preventDefault();
    if (!jeu || jeu.i == null || !jeu.finir) return;
    const texte = $('bt-input').value.trim();
    if (!texte) { jeu.finir('passe'); return; }
    $('bt-input').value = '';
    const i = jeu.i;
    post('reponse', { id: jeu.id, i, texte }).then(r => { if (r && r.ok) appliquer(r); });
  });
  $('bt-close').addEventListener('click', hide);
  $('bt-quit').addEventListener('click', hide);
  $('bt-again').addEventListener('click', rejouer);
  $('bt-lancer').addEventListener('click', lancerSalle);
  $('bt-fermer').addEventListener('click', hide);
  $('bt-adr').addEventListener('click', () => { ipK = (ipK + 1) % Math.max(1, nbIps); qr(); majSalle(gen); });

  window.blindtest = { show, hide, potes: () => show({ potes: true }), get open() { return open; } };

  // ── Touches ── Q ouvre si aucun autre grand écran n'est ouvert. Ouvert : les autres raccourcis attendent,
  // la saisie de la réponse marche normalement.
  const busy = () => ['classement', 'deathmap', 'generique', 'chambre', 'labo', 'dressing'].some(n => window[n] && window[n].open)
    || ['wrapped', 'lyrics-only'].some(id => { const e = document.getElementById(id); return e && !e.hidden; })
    || !!document.querySelector('dialog[open]');
  window.addEventListener('keydown', e => {
    if (e.ctrlKey || e.altKey || e.metaKey) return;
    const k = e.key.toLowerCase();
    if (!open) {
      if (k !== 'q' || e.repeat || busy()) return;
      if (e.target.closest && e.target.closest('input, select, textarea, [contenteditable]')) return;
      e.preventDefault(); e.stopImmediatePropagation(); show();
      return;
    }
    e.stopImmediatePropagation();
    if (k === 'escape') { e.preventDefault(); hide(); }
    else if (k === 'p' && phase === 'prepare' && jeu && !jeu.salon && !e.repeat) { e.preventDefault(); versSalle(); }
    else if (k === 'enter' && phase === 'salle' && !e.repeat) { e.preventDefault(); lancerSalle(); }
    else if (k === 'enter' && jeu && jeu.fini && !e.repeat) { e.preventDefault(); rejouer(); }
  }, true);
})();
