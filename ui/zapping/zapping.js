(function () {
  'use strict';
  // ── Zapping (touche Z) ── tes clips NVIDIA (Alt+F10 en partie), reliés au match et à la manche par zapping.py.
  // Les clips passent à la suite, du plus récent au plus ancien. YouTube est mis en pause pendant la lecture.
  // Le serveur lit la vidéo là où NVIDIA l'a rangée : GET /zapping/<n>.mp4 ; la liste : GET /api/zapping.
  const $ = id => document.getElementById(id);
  const root = $('zapping'), video = $('zp-video');
  let open = false, gen = 0, clips = [], idx = -1, timer = null, musiqueCoupee = false;

  const react = (face, pose, ms) => { if (window.phospho) { try { window.phospho.react(face, pose, ms); } catch (e) {} } };
  const bulle = (t, ms) => { if (t && window.phospho) { try { window.phospho.dire(t, ms); } catch (e) {} } };
  const pad = n => String(n).padStart(2, '0');
  const JOURS = ['dimanche', 'lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi'];
  const MOIS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];

  function jour(ts) {
    const d = new Date(ts * 1000), auj = new Date();
    const hier = new Date(auj); hier.setDate(auj.getDate() - 1);
    const meme = (a, b) => a.toDateString() === b.toDateString();
    if (meme(d, auj)) return "Aujourd'hui";
    if (meme(d, hier)) return 'Hier';
    return JOURS[d.getDay()] + ' ' + d.getDate() + ' ' + MOIS[d.getMonth()];
  }
  const heure = ts => { const d = new Date(ts * 1000); return pad(d.getHours()) + 'h' + pad(d.getMinutes()); };
  const fort = c => (c.kills || 0) >= 3 || !!c.clutch;

  function ligneInfo(c) {
    const b = [];
    if (c.map) b.push(c.map);
    if (c.agent) b.push(c.agent);
    if (c.manche) b.push('manche ' + c.manche);
    if (c.arme && c.kills) b.push(c.arme);
    if (c.etat === 'attente') b.push('détails après le match');
    return b.join(' · ');
  }

  function dessinerListe() {
    const ol = $('zp-list');
    ol.innerHTML = '';
    let dernier = '';
    clips.forEach((c, i) => {
      const j = jour(c.fin);
      if (j !== dernier) {
        const h = document.createElement('li');
        h.className = 'zp-jour'; h.textContent = j;
        ol.append(h); dernier = j;
      }
      const li = document.createElement('li'), bt = document.createElement('button');
      bt.type = 'button';
      bt.className = (fort(c) ? 'fort ' : '') + (c.etat === 'attente' ? 'attente ' : '') + (i === idx ? 'now' : '');
      const b = document.createElement('b'), em = document.createElement('em'), s = document.createElement('span');
      b.textContent = c.titre || 'Valorant';
      em.textContent = heure(c.fin);
      s.textContent = ligneInfo(c);
      bt.append(b, em, s);
      bt.addEventListener('click', () => jouer(i));
      li.append(bt);
      ol.append(li);
    });
    const now = ol.querySelector('.now');
    if (now && now.scrollIntoView) now.scrollIntoView({ block: 'nearest' });
  }

  function couperMusique() {
    if (musiqueCoupee) return;
    musiqueCoupee = true;
    try { if (window.extraits) window.extraits.pauseMusique(); } catch (e) {}
  }
  function rendreMusique() {
    if (!musiqueCoupee) return;
    musiqueCoupee = false;
    try { if (window.extraits) window.extraits.reprendreMusique(); } catch (e) {}
  }
  // Une étiquette reconnaissable pour Windows : smtc.py ignore « Box Screen » (pas de paroles, pas d'écoute comptée)
  function etiquette(on) {
    try {
      if (!('mediaSession' in navigator)) return;
      navigator.mediaSession.metadata = on && window.MediaMetadata
        ? new MediaMetadata({ title: 'Zapping', artist: 'Box Screen', album: 'Valorant' }) : null;
    } catch (e) {}
  }

  function jouer(i) {
    if (i < 0 || i >= clips.length) return;
    idx = i;
    const c = clips[i];
    $('zp-wait').hidden = true;
    video.hidden = false;
    $('zp-cap').hidden = false;
    $('zp-t').textContent = c.titre || 'Valorant';
    $('zp-i').textContent = [jour(c.fin) + ' à ' + heure(c.fin), ligneInfo(c)].filter(Boolean).join(' · ');
    etiquette(true);
    couperMusique();
    video.src = '/zapping/' + c.n + '.mp4';
    const p = video.play();
    if (p && p.catch) p.catch(() => {});
    if ((c.kills || 0) >= 5) react('etoiles', 'fete', 4000);
    else if (c.clutch) react('etoiles', 'fete', 3000);
    else if (fort(c)) react('content', 'presente', 2500);
    dessinerListe();
  }

  video.addEventListener('ended', () => {
    if (idx + 1 < clips.length) jouer(idx + 1);
    else { etiquette(false); rendreMusique(); }
  });
  video.addEventListener('error', () => {
    if (!open) return;
    $('zp-i').textContent = 'Vidéo illisible ou déplacée.';
  });

  async function charger(force) {
    let d = null;
    try { d = await fetch('/api/zapping' + (force ? '?force=1' : ''), { cache: 'no-store' }).then(r => r.json()); } catch (e) {}
    return d;
  }

  async function rafraichir(force) {
    const g = gen;
    const d = await charger(force);
    if (g !== gen || !open || !d || !d.ok) return d;
    const courant = idx >= 0 && clips[idx] ? clips[idx].n : null;
    clips = d.clips || [];
    idx = courant == null ? idx : clips.findIndex(c => c.n === courant);
    const aujourd = clips.filter(c => jour(c.fin) === "Aujourd'hui").length;
    $('zp-compte').textContent = clips.length
      ? clips.length + ' clip' + (clips.length > 1 ? 's' : '') + (aujourd ? ' · ' + aujourd + " aujourd'hui" : '')
      : 'Tes actions en vidéo';
    dessinerListe();
    return d;
  }

  async function show() {
    if (open) return;
    open = true;
    const g = ++gen;
    root.hidden = false;
    document.body.classList.add('zp-ici');
    clips = []; idx = -1;
    video.hidden = true; $('zp-cap').hidden = true;
    $('zp-wait').hidden = false;
    $('zp-wait').textContent = 'Phospho rembobine les cassettes…';
    $('zp-list').innerHTML = '';
    const d = await rafraichir(true);
    if (g !== gen) return;
    if (!d || !d.ok) { $('zp-wait').textContent = 'Le serveur ne répond pas.'; return; }
    if (!d.existe) {
      $('zp-wait').textContent = 'Je ne trouve pas le dossier des clips NVIDIA (' + d.dossier + ').';
      return;
    }
    if (!clips.length) {
      $('zp-wait').textContent = 'Pas encore de clip. En partie, appuie sur Alt+F10 juste après une belle action : je retrouve le match et la manche.';
      bulle('Pas encore de clip, Hedi. Tu me fais un ace ce soir ?', 6000);
      return;
    }
    jouer(0);
    timer = setInterval(() => rafraichir(false), 20000);
  }

  function hide() {
    if (!open) return;
    open = false;
    gen++;
    clearInterval(timer); timer = null;
    try { video.pause(); } catch (e) {}
    video.removeAttribute('src');
    try { video.load(); } catch (e) {}
    etiquette(false);
    rendreMusique();
    root.hidden = true;
    document.body.classList.remove('zp-ici');
  }

  $('zp-close').addEventListener('click', hide);
  window.zapping = { show, hide, toggle: () => (open ? hide() : show()), get open() { return open; },
                     get clips() { return clips.slice(); } };

  // ── Touches ── Z ouvre si aucun autre grand écran n'est ouvert. Ouvert : il prend toutes les touches.
  const busy = () => (window.generique && window.generique.open) || (window.chambre && window.chambre.open)
    || (window.labo && window.labo.open) || (window.dressing && window.dressing.open)
    || (window.deathmap && window.deathmap.open) || (window.blindtest && window.blindtest.open)
    || (window.classement && window.classement.open)
    || ['wrapped', 'lyrics-only'].some(id => { const e = document.getElementById(id); return e && !e.hidden; })
    || !!document.querySelector('dialog[open]');
  window.addEventListener('keydown', e => {
    if (e.ctrlKey || e.altKey || e.metaKey) return;
    if (e.target.closest && e.target.closest('input, select, textarea, [contenteditable]')) return;
    const k = e.key.toLowerCase();
    if (!open) {
      if (k !== 'z' || e.repeat || busy()) return;
      e.preventDefault(); e.stopImmediatePropagation(); show();
      return;
    }
    e.stopImmediatePropagation();
    if (k === 'escape' || (k === 'z' && !e.repeat)) { e.preventDefault(); hide(); }
    else if (k === 'arrowdown') { e.preventDefault(); if (idx + 1 < clips.length) jouer(idx + 1); }
    else if (k === 'arrowup') { e.preventDefault(); if (idx > 0) jouer(idx - 1); }
    else if (k === ' ' || k === 'enter') {
      e.preventDefault();
      if (idx < 0 && clips.length) jouer(0);
      else if (video.paused) { couperMusique(); etiquette(true); video.play().catch(() => {}); }
      else video.pause();
    }
    else if (k === 'arrowleft' || k === 'arrowright') {
      e.preventDefault();
      if (!video.hidden && isFinite(video.duration)) {
        video.currentTime = Math.max(0, Math.min(video.duration, video.currentTime + (k === 'arrowleft' ? -5 : 5)));
      }
    }
  }, true);
})();
