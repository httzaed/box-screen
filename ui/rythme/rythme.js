(function () {
  'use strict';
  // ── Jeu de rythme (touche J) ── le serveur juge (rythme.py), la page montre. W : grosse caisse, D : caisse claire.
  // Le catalogue : le morceau en cours, puis les morceaux analysés rangés par niveau. Partition : notes qui tombent
  // vers la ligne (Guitar Hero). Oreille : les grosses caisses entendues s'allument sur la ligne, rien à l'avance.
  const POLL_MS = 60;            // l'état de la partie, lu toutes les 60 ms
  const VUE_S = 1.6;             // s : une note met 1,6 s à descendre jusqu'à la ligne
  const LIGNE = 0.84;            // la ligne de frappe, en part de la hauteur
  const APERCU_MS = 600;         // ms sur un morceau avant de jouer son extrait
  const AVANCE_IMAGE = 0.03;     // s : l'image met environ 2 images à arriver à l'écran ; les notes sont dessinées d'autant en avance
  const PAS_HORLOGE = 0.0006;    // s par image : l'horloge de la page rattrape celle du serveur sans à-coup (3 % de vitesse au plus)
  const SAUT_HORLOGE = 0.25;     // s : au-delà, c'est un vrai saut (vidéo avancée) : on le prend d'un coup
  const PISTES = ['W', 'D'];
  const PARTIES = { intro: 'Intro', couplet: 'Couplet', refrain: 'Refrain', pont: 'Pont', fin: 'Fin', morceau: 'Morceau' };
  const NIVEAUX = { facile: 'Facile', moyen: 'Moyen', dur: 'Dur' };
  const MOTS = { parfait: 'Parfait', bien: 'Bien', rate: 'Raté', faux: 'Hors temps' };
  const $ = id => document.getElementById(id);
  const root = $('rythme');
  let open = false, gen = 0, cat = null, items = [], sel = 0, vueOuverte = 'ry-menu', jeu = null, raf = 0;
  const apercu = { timer: null, lecture: null, pause: false };
  const phospho = { joue: false, forme: 0.5, rateAt: 0, rateCote: 1 };

  const api = (url, body) => fetch(url, body === undefined ? { cache: 'no-store' }
    : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), keepalive: true })
    .then(r => r.json()).catch(() => ({ ok: false }));
  const dire = (t, ms) => { if (t && window.phospho) { try { window.phospho.dire(t, ms || 5000); } catch (e) {} } };
  const react = (face, pose, ms) => { if (window.phospho) { try { window.phospho.react(face, pose, ms); } catch (e) {} } };
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const pc = x => (x == null ? '-' : String(Math.round(x * 10) / 10).replace('.', ',') + ' %');
  const mediane = a => { if (!a.length) return null; const b = a.slice().sort((x, y) => x - y); return b[b.length >> 1]; };

  function vue(id) {
    for (const v of ['ry-menu', 'ry-jeu', 'ry-fin']) $(v).hidden = v !== id;
    vueOuverte = id;
    $('ry-note').textContent = id === 'ry-menu'
      ? '↑ ↓ choisir · ← → niveau · Entrée jouer · Tab classements · C recalibrer · Échap quitter'
      : id === 'ry-jeu' ? 'W grosse caisse · D caisse claire · Échap arrêter' : 'Entrée catalogue · Échap fermer';
  }

  // ── Le catalogue ──
  function ligne(m, i) {
    const li = document.createElement('li');
    li.dataset.i = i;
    const b = document.createElement('b'), s = document.createElement('span'), n = document.createElement('i');
    b.textContent = m.title || '?';
    s.textContent = m.artist || '';
    n.textContent = m.meilleur == null ? 'jamais joué' : pc(m.meilleur);
    if (m.meilleur != null) n.className = 'ok';
    li.append(b, s, n);
    li.addEventListener('click', () => { choisir(i); jouer(items[i]); });
    li.addEventListener('mouseenter', () => choisir(i));
    return li;
  }

  async function chargerCatalogue(g) {
    $('ry-msg').textContent = 'Phospho sort ses disques…';
    const d = await api('/api/rythme/catalogue');
    if (g !== gen) return;
    cat = d && d.ok ? d : { morceaux: [], en_cours: null };
    items = [];
    const ec = $('ry-encours');
    if (cat.en_cours) {
      items.push({ type: 'en_cours', ...cat.en_cours });
      ec.hidden = false;
      ec.innerHTML = '';
      const b = document.createElement('b'), s = document.createElement('span'), m = document.createElement('em');
      b.textContent = cat.en_cours.title || '?';
      s.textContent = cat.en_cours.artist || '';
      m.textContent = 'En cours · ' + (cat.en_cours.analyse ? 'partition' : 'à l\'oreille');
      ec.append(b, s, m);
      ec.dataset.i = 0;
    } else ec.hidden = true;
    for (const niv of Object.keys(NIVEAUX)) {
      const ol = $('ry-l-' + niv);
      ol.innerHTML = '';
      for (const m of cat.morceaux.filter(x => x.niveau === niv)) {
        items.push({ type: 'morceau', ...m });
        ol.appendChild(ligne(m, items.length - 1));
      }
    }
    const cote = cat.de_cote ? cat.de_cote + ' morceaux mis de côté : leur analyse n\'est pas assez sûre pour une partition.' : '';
    $('ry-msg').textContent = !items.length ? 'Aucun morceau analysé pour l\'instant, et rien ne joue.'
      : cat.calibre ? cote : 'Première partie : Phospho mesure d\'abord ton retard (16 frappes sur W). ' + cote;
    choisir(Math.min(sel, Math.max(0, items.length - 1)), true);
  }

  function choisir(i, sansApercu) {
    if (!items.length) return;
    sel = clamp(i, 0, items.length - 1);
    root.querySelectorAll('.sel').forEach(e => e.classList.remove('sel'));
    const el = items[sel].type === 'en_cours' ? $('ry-encours') : root.querySelector('.ry-col li[data-i="' + sel + '"]');
    if (el) { el.classList.add('sel'); if (el.scrollIntoView) el.scrollIntoView({ block: 'nearest' }); }
    if (!sansApercu) programmerApercu();
  }

  function programmerApercu() {
    clearTimeout(apercu.timer);
    if (apercu.lecture) { apercu.lecture.arreter(); apercu.lecture = null; }
    const it = items[sel], g = gen;
    if (!it || it.type === 'en_cours') { arreterApercu(true); return; }
    if (!it.extrait || !window.extraits) return;
    apercu.timer = setTimeout(async () => {
      if (g !== gen || vueOuverte !== 'ry-menu' || items[sel] !== it) return;
      try {
        if (!apercu.pause) { apercu.pause = true; await window.extraits.pauseMusique(); }
        if (g !== gen || items[sel] !== it || vueOuverte !== 'ry-menu') return;
        apercu.lecture = await window.extraits.jouer(it.extrait, { volume: 0.8 });
      } catch (e) {}
    }, APERCU_MS);
  }

  function arreterApercu(reprendre) {
    clearTimeout(apercu.timer);
    if (apercu.lecture) { try { apercu.lecture.arreter(); } catch (e) {} apercu.lecture = null; }
    if (reprendre && apercu.pause) {
      apercu.pause = false;
      try { window.extraits.reprendreMusique(); } catch (e) {}
    }
  }

  // ← → : premier morceau du niveau voisin
  function groupe(it) { return it.type === 'en_cours' ? 'en_cours' : it.niveau; }
  function sauter(sens) {
    if (!items.length) return;
    const g = groupe(items[sel]);
    let i = sel;
    if (sens > 0) { while (i < items.length && groupe(items[i]) === g) i++; }
    else {
      while (i > 0 && groupe(items[i - 1]) === g) i--;
      if (i > 0) { const h = groupe(items[i - 1]); i--; while (i > 0 && groupe(items[i - 1]) === h) i--; }
    }
    if (i < items.length) choisir(i);
  }

  async function classements() {
    const box = $('ry-classements');
    box.hidden = !box.hidden;
    if (box.hidden) return;
    const d = await api('/api/rythme/classement');
    for (const mode of ['partition', 'oreille']) {
      const ol = $('ry-cl-' + mode);
      ol.innerHTML = '';
      const liste = (d && d[mode]) || [];
      if (!liste.length) { const li = document.createElement('li'); li.textContent = 'Rien encore'; ol.appendChild(li); }
      liste.forEach((r, k) => {
        const li = document.createElement('li'), b = document.createElement('b'), s = document.createElement('span'), n = document.createElement('i');
        b.textContent = (k + 1) + '. ' + (r.title || '?');
        s.textContent = r.artist || '';
        n.textContent = pc(r.meilleur);
        n.className = 'ok';
        li.append(b, s, n);
        ol.appendChild(li);
      });
    }
  }

  // ── Une partie ──
  async function jouer(it, calibrer) {
    if (!it || (jeu && !jeu.fini)) return;
    const g = gen, enCours = it.type === 'en_cours';
    arreterApercu(enCours);
    $('ry-msg').textContent = enCours ? 'On joue sur ce qui passe…' : 'Phospho lance le morceau…';
    const d = await api('/api/rythme/nouvelle', enCours ? { en_cours: true, calibrer: !!calibrer } : { cle: it.cle, calibrer: !!calibrer });
    if (g !== gen) { if (d && d.ok) api('/api/rythme/abandon', { id: d.id }); return; }
    if (!d || !d.ok) { $('ry-msg').textContent = (d && d.message) || 'Impossible de lancer la partie.'; dire(d && d.message, 5000); return; }
    // YouTube était en pause pour les extraits : le nouveau morceau doit jouer
    if (apercu.pause) { apercu.pause = false; setTimeout(() => { try { window.extraits.reprendreMusique(); } catch (e) {} }, 3000); }
    jeu = { id: d.id, mode: d.mode, notes: d.notes || [], etats: (d.notes || []).map(() => null), touchees: {},
            coups: [], seq: 0, etat: 'lancement', depart: null, offS: [], offM: [], s: null, lastS: null,
            calib: 0, moment: null, precision: 0, combo: 0, nb: { parfait: 0, bien: 0, rate: 0, faux: 0 },
            verdicts: { W: null, D: null }, pads: { W: 0, D: 0 }, fini: false, g };
    $('ry-j-titre').textContent = d.title || '?';
    $('ry-j-artiste').textContent = d.artist || '';
    $('ry-j-niveau').textContent = NIVEAUX[d.niveau] || '';
    $('ry-j-mode').textContent = d.mode === 'oreille' ? 'À l\'oreille' : 'Partition';
    for (const k in jeu.nb) $('ry-n-' + k).textContent = '0';
    $('ry-retard').textContent = '-';
    $('ry-prec').textContent = '-';
    $('ry-combo').textContent = '0';
    $('ry-partie').textContent = '';
    $('ry-drop').textContent = '';
    vue('ry-jeu');
    dire(d.annonce, 6000);
    react('content', 'presente', 2000);
    phospho.joue = true;
    phospho.forme = 0.5;
    poll(jeu);
    dessiner();
  }

  async function poll(j) {
    if (jeu !== j || j.fini) return;
    const q = performance.now();
    const d = await api('/api/rythme/jeu?id=' + j.id + '&apres=' + j.seq);
    const r = performance.now();
    if (jeu !== j || j.fini) return;
    if (d && d.ok) {
      const mid = (q + r) / 2000;
      if (d.s != null) { j.offS = j.offS.concat(d.s - mid).slice(-15); }
      else j.offS = [];
      if (d.maintenant != null) j.offM = j.offM.concat(d.maintenant - mid).slice(-15);
      j.etat = d.etat;
      j.mode = d.mode;
      j.depart = d.depart;
      j.moment = d.moment || null;
      j.calib = d.calib;
      j.calibTotal = d.calib_total;
      j.message = d.message;
      for (const e of d.evenements || []) { appliquer(j, e); j.seq = Math.max(j.seq, e.seq); }
      if (d.retard_ms != null) ecrire('ry-retard', d.retard_ms + ' ms');
      j.precision = d.precision;
      j.combo = d.combo;
      ecrire('ry-prec', d.notes ? pc(d.precision) : '-');
      ecrire('ry-combo', String(d.combo || 0));
      phospho.forme = d.notes >= 5 ? clamp(0.65 * d.precision / 100 + 0.35 * Math.min(1, (d.combo || 0) / 20), 0, 1) : 0.5;
      if (d.etat === 'fini') { finir(j, d.bilan); return; }
    }
    setTimeout(() => poll(j), POLL_MS);
  }

  function appliquer(j, e) {
    if (e.type === 'frappe') {
      j.nb[e.res === 'faux' ? 'faux' : e.res]++;
      $('ry-n-' + (e.res === 'faux' ? 'faux' : e.res)).textContent = j.nb[e.res === 'faux' ? 'faux' : e.res];
      j.verdicts[e.piste] = { mot: MOTS[e.res], bon: e.res !== 'faux', at: performance.now() };
      if (e.i != null) {
        if (j.mode === 'oreille') { if (j.coups[e.i]) j.coups[e.i].etat = e.res; }
        else { j.etats[e.i] = e.res; j.touchees[e.i] = performance.now(); }
      }
      if (e.res === 'faux') rate(e.piste);
    } else if (e.type === 'rate') {
      j.nb.rate++;
      $('ry-n-rate').textContent = j.nb.rate;
      if (j.mode === 'oreille') { if (j.coups[e.i]) j.coups[e.i].etat = 'rate'; }
      else j.etats[e.i] = 'rate';
      const p = j.mode === 'oreille' ? 'W' : (j.notes[e.i] || {}).p || 'W';
      j.verdicts[p] = { mot: MOTS.rate, bon: false, at: performance.now() };
      rate(p);
    } else if (e.type === 'coup') {
      j.coups[e.i] = { t: e.t, etat: null, faible: !!e.faible };
    } else if (e.type === 'mode') {
      j.mode = e.mode;
      j.notes = []; j.etats = []; j.coups = [];
      $('ry-j-mode').textContent = 'À l\'oreille';
      $('ry-j-niveau').textContent = '';
      dire(e.message, 6000);
    } else if (e.type === 'calibre' || (e.type === 'calibrage' && e.message)) {
      dire(e.message, 5000);
    }
  }

  function rate(piste) {
    phospho.rateAt = Date.now();
    phospho.rateCote = piste === 'D' ? -1 : 1;
  }

  function finir(j, b) {
    j.fini = true;
    phospho.joue = false;
    cancelAnimationFrame(raf);
    vue('ry-fin');
    if (!b) { $('ry-f-prec').textContent = '-'; $('ry-f-sub').textContent = j.message || 'Partie arrêtée.'; $('ry-f-detail').innerHTML = ''; $('ry-again').focus(); return; }
    $('ry-f-titre').textContent = (b.title || 'Morceau fini') + (b.artist ? ' · ' + b.artist : '');
    $('ry-f-prec').innerHTML = '';
    $('ry-f-prec').append(String(Math.round(b.precision * 10) / 10).replace('.', ','));
    const small = document.createElement('small');
    small.textContent = ' %';
    $('ry-f-prec').appendChild(small);
    const sub = $('ry-f-sub');
    sub.innerHTML = '';
    if (!b.garde) sub.textContent = 'Partie trop courte : pas gardée.';
    else {
      const fort = document.createElement('b');
      fort.textContent = b.record ? 'Nouveau record' : b.premier ? 'Premier score' : 'Record : ' + pc(b.meilleur);
      sub.append(fort, (b.record ? ' · ancien : ' + pc(b.ancien) : '') + (b.rang ? ' · ' + b.rang + (b.rang === 1 ? 'er' : 'e') + ' sur ' + b.sur
        + (b.mode === 'oreille' ? ' à l\'oreille' : '') : ''));
    }
    const ul = $('ry-f-detail');
    ul.innerHTML = '';
    const lignes = [['Parfaits', b.parfaits], ['Biens', b.biens], ['Ratés', b.rates], ['Hors temps', b.faux], ['Meilleur combo', b.combo_max]];
    if (b.appris_ms) lignes.push(['Notes de ce morceau recalées', (b.appris_ms > 0 ? '+' : '') + b.appris_ms + ' ms']);
    for (const [k, v] of lignes) {
      const li = document.createElement('li'), n = document.createElement('b');
      n.textContent = v;
      li.append(k + ' ', n);
      ul.appendChild(li);
    }
    dire(b.reaction, 7000);
    react(b.record ? 'etoiles' : b.precision >= 80 ? 'content' : 'reflechit', b.record ? 'fete' : 'salut', 3000);
    $('ry-again').focus();
  }

  function arreterPartie() {
    if (jeu && !jeu.fini) { api('/api/rythme/abandon', { id: jeu.id }); jeu.fini = true; }
    jeu = null;
    phospho.joue = false;
    cancelAnimationFrame(raf);
  }

  // ── Frappes ──
  function frapper(piste, e) {
    const j = jeu;
    if (!j || j.fini) return;
    j.pads[piste] = performance.now();
    if (j.mode === 'oreille' && piste !== 'W') return;
    api('/api/rythme/frappe', { id: j.id, piste, age: Math.max(0, performance.now() - (e.timeStamp || performance.now())) });
  }

  // ── Dessin de la piste ──
  function couleurs() {
    const cs = getComputedStyle(root);
    return { grn: cs.getPropertyValue('--grn').trim() || '#2bff88', ink: cs.getPropertyValue('--ink').trim() || '#eafff2',
             rate: cs.getPropertyValue('--rate').trim() || '#ff2b3f', line: cs.getPropertyValue('--line').trim() || '#153723',
             dim: cs.getPropertyValue('--dim').trim() || '#83a992', police: cs.fontFamily || 'monospace' };
  }

  // L'horloge de la page : l'écart avec le serveur (médiane des 15 dernières lectures) change par petits sauts.
  // Les notes tremblaient. Une fois par image, l'horloge affichée s'en rapproche d'au plus PAS_HORLOGE.
  function suivre(actuel, cible) {
    if (cible == null) return null;
    if (actuel == null || Math.abs(cible - actuel) > SAUT_HORLOGE) return cible;
    return actuel + clamp(cible - actuel, -PAS_HORLOGE, PAS_HORLOGE);
  }
  function horloges(j) { j.horS = suivre(j.horS, mediane(j.offS)); j.horM = suivre(j.horM, mediane(j.offM)); }
  function sNow(j) { return j.horS == null ? null : j.horS + performance.now() / 1000; }
  function mNow(j) { return j.horM == null ? null : j.horM + performance.now() / 1000; }
  function ecrire(id, texte) { const e = $(id); if (e.textContent !== texte) e.textContent = texte; }

  function rond(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath();
  }

  function dessiner() {
    cancelAnimationFrame(raf);
    const cv = $('ry-canvas'), ctx = cv.getContext && cv.getContext('2d');
    if (!ctx) return;
    const c = couleurs();
    const image = () => {
      const j = jeu;
      if (!j || j.fini || !open) return;
      raf = requestAnimationFrame(image);
      const dpr = window.devicePixelRatio || 1, W = cv.clientWidth, H = cv.clientHeight;
      if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, W, H);
      const oreille = j.mode === 'oreille', yL = H * LIGNE, lw = W / 2, t = performance.now();
      const xP = p => (p === 'W' ? 0 : lw);           // à l'oreille, seul le couloir W sert (D est assombri)
      const largeur = lw;
      // Les couloirs et la ligne de frappe
      ctx.strokeStyle = c.line; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(lw, 0); ctx.lineTo(lw, H); ctx.stroke();
      if (oreille) { ctx.globalAlpha = 0.6; ctx.fillStyle = '#000'; ctx.fillRect(lw, 0, lw, H); ctx.globalAlpha = 1; }
      ctx.strokeStyle = c.grn; ctx.lineWidth = 2; ctx.globalAlpha = 0.8;
      ctx.beginPath(); ctx.moveTo(0, yL); ctx.lineTo(W, yL); ctx.stroke(); ctx.globalAlpha = 1;
      horloges(j);
      const s0 = oreille ? null : (j.etat === 'perdu' ? j.lastS : sNow(j));
      if (s0 != null && j.etat !== 'perdu') j.lastS = s0;
      const s = s0 == null ? null : s0 + AVANCE_IMAGE;
      // Les notes qui tombent (partition)
      if (!oreille && s != null && (j.etat === 'decompte' || j.etat === 'joue' || j.etat === 'perdu')) {
        for (let i = 0; i < j.notes.length; i++) {
          const n = j.notes[i], dt = n.t - s;
          if (dt > VUE_S) break;
          if (dt < -0.4 || (j.depart != null && n.t < j.depart - 0.1)) continue;
          const etat = j.etats[i];
          let a = 1, col = c.grn;
          if (etat === 'parfait' || etat === 'bien') {
            const age = (t - (j.touchees[i] || t)) / 160;
            if (age >= 1) continue;
            a = 1 - age; col = c.ink;
          } else if (etat === 'rate') { col = c.rate; a = 0.5; }
          const y = yL - (dt / VUE_S) * yL, x = xP(n.p) + largeur * 0.14, w = largeur * 0.72, h = n.drop ? 26 : 18;
          ctx.globalAlpha = a; ctx.fillStyle = col;
          if (n.drop) { ctx.shadowColor = col; ctx.shadowBlur = 18; }
          rond(ctx, x, y - h / 2, w, h, 6); ctx.fill();
          ctx.shadowBlur = 0; ctx.globalAlpha = 1;
        }
      }
      // Les grosses caisses entendues (oreille) : un anneau sur la ligne, puis elles descendent sous la ligne
      if (oreille) {
        const m = mNow(j);
        if (m != null) for (const k of j.coups) {
          if (!k) continue;
          const dt = m - k.t;
          if (dt < 0 || dt > 0.7) continue;
          const col = k.etat === 'rate' ? c.rate : k.etat ? c.ink : c.grn;
          ctx.globalAlpha = (k.faible ? 0.3 : 1) * (1 - dt / 0.7); ctx.strokeStyle = col; ctx.lineWidth = 3;
          rond(ctx, xP('W') + largeur * 0.14 - dt * 40, yL - 12 - dt * 30, largeur * 0.72 + dt * 80, 24 + dt * 60, 10); ctx.stroke();
          ctx.globalAlpha = 1;
        }
      }
      // Les touches, en bas : allumées quand Hedi frappe, puis le verdict au-dessus
      for (const p of oreille ? ['W'] : PISTES) {
        const x = xP(p), age = (t - j.pads[p]) / 140, v = j.verdicts[p];
        ctx.fillStyle = c.grn; ctx.globalAlpha = 0.15 + (age < 1 ? 0.6 * (1 - age) : 0);
        rond(ctx, x + largeur * 0.1, yL + 10, largeur * 0.8, Math.min(60, H - yL - 18), 8); ctx.fill();
        ctx.globalAlpha = 1; ctx.fillStyle = c.ink; ctx.font = '700 22px ' + c.police;
        ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
        ctx.fillText(p, x + largeur / 2, yL + 10 + Math.min(60, H - yL - 18) / 2);
        if (v && t - v.at < 600) {
          ctx.globalAlpha = 1 - (t - v.at) / 600; ctx.fillStyle = v.bon ? c.grn : c.rate;
          ctx.font = '800 26px ' + c.police;
          ctx.fillText(v.mot, x + largeur / 2, yL - 40 - (t - v.at) / 30);
          ctx.globalAlpha = 1;
        }
      }
      textes(j, s0);
    };
    raf = requestAnimationFrame(image);
  }

  // Ce qui s'écrit par-dessus la piste : l'étape, le décompte, la partie du morceau, le drop qui arrive
  function textes(j, s) {
    const etat = $('ry-etat'), big = $('ry-big');
    let msg = '', grand = '';
    if (!document.hasFocus()) msg = 'Clique sur le dashboard pour que W et D arrivent ici';
    else if (j.etat === 'lancement') msg = 'Phospho lance le morceau…';
    else if (j.etat === 'calage') msg = 'Phospho cherche où en est le morceau… (rien à faire)';
    else if (j.etat === 'calibrage') msg = (j.mode === 'oreille'
      ? 'Réglage : tape W sur chaque grosse caisse que tu entends'
      : 'Réglage, une seule fois : écoute la musique et tape W sur chaque temps, comme un pied qui bat la mesure')
      + ' · ' + (j.calib || 0) + ' / ' + (j.calibTotal || 16);
    else if (j.etat === 'perdu') msg = 'Calage perdu : je t\'attends…';
    else if (j.etat === 'decompte') {
      const reste = j.mode === 'oreille' ? (j.depart != null && mNow(j) != null ? j.depart - mNow(j) : null) : (s != null ? j.depart - s : null);
      if (reste != null && reste > 0) grand = String(Math.ceil(reste));
    }
    if (!msg && !grand && j.mode !== 'oreille' && s != null && j.etat === 'joue') {
      // Un long passage sans note (intro sans batterie, coupure) : on dit quand ça reprend
      const n = j.notes.find(x => x.t > s - 0.2);
      const touche = j.etats.some(x => x === 'parfait' || x === 'bien' || x === 'rate');
      if (!n) msg = 'Plus de notes jusqu\'à la fin';
      else if (n.t - s > 4) msg = (touche ? 'Prochaine note dans ' : 'Premières notes dans ') + Math.ceil(n.t - s - VUE_S) + ' s';
    }
    if (etat.textContent !== msg) etat.textContent = msg;
    if (big.textContent !== grand) big.textContent = grand;
    const m = j.moment || {};
    const partie = j.mode === 'oreille' ? 'Pas de notes à l\'avance : tape W quand tu entends la grosse caisse' : PARTIES[m.partie] || '';
    if ($('ry-partie').textContent !== partie) $('ry-partie').textContent = partie;
    $('ry-partie').classList.toggle('petit', j.mode === 'oreille');
    let drop = '';
    if (m.coupure) drop = 'Coupure';
    else if (m.montee != null) drop = 'Ça monte…';
    if (m.drop_dans != null && m.drop_dans < 4) drop = 'Drop dans ' + Math.max(1, Math.ceil(m.drop_dans));
    if ($('ry-drop').textContent !== drop) $('ry-drop').textContent = drop;
  }

  // ── Ouvrir, fermer ──
  function show() {
    if (open) return;
    open = true;
    const g = ++gen;
    root.hidden = false;
    document.body.classList.add('ry-ici');
    $('ry-classements').hidden = true;
    vue('ry-menu');
    chargerCatalogue(g);
  }

  function hide() {
    if (!open) return;
    open = false;
    gen++;
    arreterPartie();
    arreterApercu(true);
    root.hidden = true;
    document.body.classList.remove('ry-ici');
  }

  function retourCatalogue() {
    arreterPartie();
    gen++;
    vue('ry-menu');
    chargerCatalogue(gen);
  }

  $('ry-close').addEventListener('click', hide);
  $('ry-quit').addEventListener('click', hide);
  $('ry-again').addEventListener('click', retourCatalogue);
  $('ry-encours').addEventListener('click', () => { choisir(0, true); jouer(items[0]); });

  window.rythme = {
    show, hide,
    get open() { return open; },
    get joue() { return open && phospho.joue; },          // pour la danse de Phospho (ui/phospho/danse.js)
    get forme() { return phospho.forme; },
    get rateAt() { return phospho.rateAt; },
    get rateCote() { return phospho.rateCote; },
  };

  // ── Touches ── J ouvre si aucun autre grand écran n'est ouvert. Ouvert : toutes les touches passent ici d'abord.
  const busy = () => ['blindtest', 'classement', 'zapping', 'deathmap', 'generique', 'chambre', 'labo', 'dressing'].some(n => window[n] && window[n].open)
    || ['wrapped', 'lyrics-only'].some(id => { const e = document.getElementById(id); return e && !e.hidden; })
    || !!document.querySelector('dialog[open]');
  window.addEventListener('keydown', e => {
    if (e.ctrlKey || e.altKey || e.metaKey) return;
    const k = (e.key || '').toLowerCase();
    if (!open) {
      if (k !== 'j' || e.repeat || busy()) return;
      if (e.target && e.target.closest && e.target.closest('input, select, textarea, [contenteditable]')) return;
      e.preventDefault(); e.stopImmediatePropagation(); show();
      return;
    }
    e.stopImmediatePropagation();
    if (vueOuverte === 'ry-jeu') {
      e.preventDefault();
      if (k === 'escape') retourCatalogue();
      else if ((k === 'w' || k === 'd') && !e.repeat) frapper(k.toUpperCase(), e);
      return;
    }
    if (vueOuverte === 'ry-fin') {
      if (k === 'escape') { e.preventDefault(); hide(); }
      else if (k === 'enter' && !e.repeat) { e.preventDefault(); retourCatalogue(); }
      return;
    }
    if (k === 'escape') { e.preventDefault(); hide(); }
    else if (k === 'arrowdown') { e.preventDefault(); choisir(sel + 1); }
    else if (k === 'arrowup') { e.preventDefault(); choisir(sel - 1); }
    else if (k === 'arrowright') { e.preventDefault(); sauter(1); }
    else if (k === 'arrowleft') { e.preventDefault(); sauter(-1); }
    else if (k === 'enter' && !e.repeat) { e.preventDefault(); jouer(items[sel]); }
    else if (k === 'tab') { e.preventDefault(); classements(); }
    else if (k === 'c' && !e.repeat) { e.preventDefault(); jouer(items[sel], true); }
  }, true);
})();
