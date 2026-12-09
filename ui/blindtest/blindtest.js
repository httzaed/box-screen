(function () {
  'use strict';
  // ── Blind test (touche Q) ── la page mène la partie, le serveur juge (blindtest.py). Les extraits passent par window.extraits.
  const MANCHE_MS = 20000;        // 15 s d'extrait, puis 5 s pour finir sa réponse
  const REVEAL_MS = 4500;         // le morceau dévoilé reste affiché
  const POLL_MS = 300;            // les réponses dites arrivent par /api/blindtest/etat
  const VID = /^[A-Za-z0-9_-]{11}$/;
  const $ = id => document.getElementById(id);
  const root = $('blindtest');
  let open = false, gen = 0, jeu = null;

  const post = (action, body) => fetch('/api/blindtest/' + action, { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                                                      body: JSON.stringify(body || {}) })
    .then(r => r.json()).catch(() => ({ ok: false }));
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const dire = (t, ms) => { if (t && window.phospho) { try { window.phospho.dire(t, ms || 5000); } catch (e) {} } };
  const react = (face, pose, ms) => { if (window.phospho) { try { window.phospho.react(face, pose, ms); } catch (e) {} } };
  const pts = n => n + (n > 1 ? ' points' : ' point');

  function vue(id) {
    for (const v of ['bt-wait', 'bt-play', 'bt-reveal', 'bt-end']) $(v).hidden = v !== id;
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
    $('bt-input').focus();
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
          .then(r => r.json()).then(d => { if (d && d.ok) d.evenements.forEach(appliquer); }).catch(() => {});
      }, POLL_MS);
    });
    arreterManche();
    if (lecture) lecture.arreter();
    if (g !== gen) return;
    const rev = fin.why === 'trouve' ? fin.data : await post('fin', { id: jeu.id, i });
    if (g !== gen) return;
    if (fin.why !== 'trouve') dire(rev.reaction, 4000);
    reveler(rev);
    marquer(i, rev.titre && rev.artiste ? 'tout' : rev.titre || rev.artiste ? 'moitie' : 'rate');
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

  async function show() {
    if (open) return;
    open = true;
    const g = ++gen;
    root.hidden = false;
    document.body.classList.add('bt-ici');
    vue('bt-wait');
    $('bt-wait').textContent = 'Phospho prépare les extraits…';
    $('bt-score').textContent = '0';
    $('bt-steps').innerHTML = '';
    const d = await post('nouvelle');
    if (g !== gen) return;
    if (!d.ok) {
      $('bt-wait').textContent = d.message || 'Pas de blind test pour l’instant.';
      dire(d.message, 6000);
      return;
    }
    jeu = { id: d.id, manches: d.manches, seq: 0, score: 0, i: null, fini: false };
    $('bt-record').textContent = d.record || 0;
    etapes();
    dire(d.annonce, 6000);
    react('content', 'presente', 2500);
    if (!window.extraits) { $('bt-wait').textContent = 'Lecteur d’extraits absent.'; return; }
    const premier = window.extraits.charger(d.manches[0]).catch(() => null);
    d.manches.slice(1).forEach(n => window.extraits.charger(n).catch(() => null));
    await Promise.all([premier, window.extraits.pauseMusique(), wait(3000)]);
    for (let i = 0; i < jeu.manches.length; i++) {
      if (g !== gen) return;
      await manche(i, g);
    }
    if (g === gen) await terminer(g);
  }

  function hide() {
    if (!open) return;
    open = false;
    gen++;
    if (jeu) {
      arreterManche();
      if (!jeu.fini) post('abandon', { id: jeu.id });
    }
    jeu = null;
    try { window.extraits.reprendreMusique(); } catch (e) {}
    root.hidden = true;
    document.body.classList.remove('bt-ici');
  }

  function rejouer() { hide(); show(); }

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

  window.blindtest = { show, hide, get open() { return open; } };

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
    else if (k === 'enter' && jeu && jeu.fini && !e.repeat) { e.preventDefault(); rejouer(); }
  }, true);
})();
