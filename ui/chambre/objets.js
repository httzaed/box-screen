  // ── Objets : disques, trophée, cadre ──
  const monthLabel = m => { const [y, mo] = String(m).split('-'); return (MOIS[Number(mo) - 1] || mo) + ' ' + y; };
  // Pochette : miniature YouTube du morceau le plus écouté de l'artiste, réduite à 24 x 24 pixels
  // puis passée en niveaux de gris et teintée à la couleur du thème (filtre et fondu CSS).
  let coverUrl = null;
  function drawCover(url) {
    const cv = $('ch-cover-art'), tint = $('ch-cover-tint');
    if (url === coverUrl) return;
    coverUrl = url || null;
    cv.hidden = tint.hidden = true;
    if (!url) return;
    const img = new Image();
    img.onload = () => {
      if (coverUrl !== url) return;
      const ctx = cv.getContext('2d'), side = Math.min(img.naturalWidth, img.naturalHeight * 0.75);
      ctx.imageSmoothingEnabled = true;
      ctx.clearRect(0, 0, 24, 24);
      ctx.drawImage(img, (img.naturalWidth - side) / 2, (img.naturalHeight - side) / 2, side, side, 0, 0, 24, 24);
      cv.hidden = tint.hidden = false;
    };
    img.src = url;
  }
  function setObj(k, has, rowText, none) {
    for (const el of root.querySelectorAll(`[data-k="${k}"]`)) el.classList.toggle('ch-ghost', !has);
    $('ch-row-' + k).textContent = has ? rowText : (none || NONE);
  }
  // ── Aquarium, avis de recherche, capsule ──
  let fishKey = null, avisKey = null, capsule = null;
  const plural = (n, w) => n + ' ' + w + (n > 1 ? 's' : '');
  const agentSlug = n => String(n || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  function renderLife(data) {
    const fish = (data && data.aquarium) || [], key = fish.map(f => f.artist + ':' + f.ecoutes).join('|');
    if (key !== fishKey) {
      fishKey = key;
      const pool = $('ch-fishes'), max = Math.max(1, ...fish.map(f => f.ecoutes));
      pool.textContent = '';
      fish.forEach((f, i) => {
        const w = Math.round(16 + 30 * Math.sqrt(f.ecoutes / max)), h = Math.round(w * .5);
        const e = document.createElement('span');
        e.className = 'ch-fish';
        e.style.cssText = `width:${w}px;height:${h}px;top:${5 + (i * 29) % Math.max(1, TANK_H - 22 - h)}px;--run:${TANK_W - w - 12}px;`
          + `animation-duration:${13 + (i * 5) % 11}s;animation-delay:-${(i * 3.7).toFixed(1)}s;background:var(--t${5 + i % 4})`;
        pool.append(e);
      });
    }
    setObj('aquarium', fish.length > 0, fish.slice(0, 5).map(f => f.artist + ' ' + f.ecoutes).join(' · '), 'Vide pour l\'instant');
    const av = data && data.avis, face = $('ch-avis-face'), who = av ? av.agent : '';
    if (who !== avisKey) {
      avisKey = who;
      face.textContent = who.slice(0, 1);
      if (who) {                                   // image de l'agent si tu l'as déposée dans agents_icons, sinon son initiale
        const img = new Image();
        img.alt = ''; img.style.cssText = 'width:100%;height:100%;object-fit:cover;filter:grayscale(1) contrast(1.25)';
        img.onload = () => { if (avisKey === who) { face.textContent = ''; face.append(img); } };
        img.src = '/agents/' + agentSlug(who) + '.img';
      }
    }
    $('ch-avis-name').textContent = who;
    $('ch-avis-n').textContent = av ? plural(av.kills, 'kill') + ' sur toi' : '';
    setObj('avis', !!av, av ? av.agent + ' · ' + plural(av.kills, 'kill') + ' sur toi en 7 jours · ' + plural(av.matchs, 'match') : '', 'Personne pour l\'instant');
    capsule = (data && data.capsule) || null;
    setObj('capsule', !!capsule, capsule ? 'Il y a un mois : ' + capsule.title + ' de ' + capsule.artist : '', 'Rien il y a un mois');
  }
  // Clic sur la capsule : Phospho relance le morceau (dans l'onglet YouTube en lecture, sinon un nouvel onglet)
  function openCapsule() {
    if (!capsule) return;
    const tell = t => { try { window.phospho && window.phospho.dire && window.phospho.dire(t, 6000); } catch (_) {} };
    const what = capsule.title + ' de ' + capsule.artist;
    if (!capsule.vid) { tell('Il y a un mois : ' + what + '. Je n\'ai pas gardé la vidéo.'); return; }
    tell('Il y a un mois, tu écoutais ' + what + '. Je le relance.');
    fetch('/api/phospho-dj', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ vid: capsule.vid }) }).catch(() => {});
  }
  // ── Vie secrète : rendu des traces, et lecture au clic ──
  const VIE = ['carnet', 'livre', 'affiche', 'fanzine', 'mot', 'lecon', 'dossier'];
  const KIND = { carnet: 'Carnet', livre: 'Livre', affiche: 'Affiche', fanzine: 'Fanzine', mot: 'Post-it', lecon: 'Thérémine', buzzer: 'Blind test', dossier: 'Dossier' };
  const POSTER_AT = [[50, 46, -2], [0, 12, -6], [100, 0, 5]];       // [gauche, haut, angle] : la plus récente devant, au milieu
  const reader = $('ch-read');
  let vie = null, fresh = new Set(), freshNight = null, reading = null;
  function renderVie(data) {
    vie = (data && data.vie) || null;
    const v = vie || {}, pages = v.journal || [], books = v.livres || [], posters = v.affiches || [], zines = v.fanzines || [];
    const night = v.nuit || null, book = books[books.length - 1], zine = zines[zines.length - 1], poster = posters[posters.length - 1];
    setObj('carnet', pages.length > 0, plural(v.pages || pages.length, 'page'), ' ');
    setObj('livre', !!book, book ? book.titre + ' · ' + book.auteur + (v.livres_lus > 1 ? ' · ' + v.livres_lus + ' livres lus' : '') : '', ' ');
    setObj('affiche', !!poster, poster ? '« ' + poster.texte + ' »' : '', ' ');
    setObj('fanzine', !!zine, zine ? 'N° ' + zine.numero + ' · ' + zine.titre : '', ' ');
    setObj('mot', !!(night && night.mot), night && night.mot ? night.mot : '', ' ');
    // Thérémine : la partition de la dernière leçon sur le pupitre, et le cahier dans l'inventaire
    const thm = v.theremine || null, cahier = (thm && thm.cahier) || [], lesson = cahier[cahier.length - 1];
    setObj('lecon', !!lesson, lesson ? plural(thm.lecons, 'leçon') + ' · ' + lesson.titre : '', ' ');
    $('ch-th-n').textContent = lesson ? 'LEÇON ' + lesson.n : '';
    const wall = $('ch-affiches'), key = posters.map(p => p.id).join('|');
    if (wall.dataset.key !== key) {                                  // jusqu'à 3 affiches, la plus récente par-dessus
      wall.dataset.key = key;
      wall.textContent = '';
      posters.forEach((p, i) => {
        const at = POSTER_AT[posters.length - 1 - i] || POSTER_AT[2];
        const el = document.createElement('span'), b = document.createElement('b');
        el.className = 'ch-poster' + ([...p.texte].length > 24 ? ' ch-long' : '');
        el.style.cssText = `left:${at[0]}px;top:${at[1]}px;transform:rotate(${at[2]}deg)`;
        b.textContent = p.texte;
        el.append(b); wall.append(el);
      });
    }
    // Une nuit pas encore vue : ses traces brillent, et le serveur apprend que la chambre a été ouverte
    if (v.nouveau && night && night.id !== freshNight) {
      freshNight = night.id;
      fresh = new Set(['carnet', 'mot', night.activite]);
      fetch('/api/phospho/vie', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ vu: true }) }).catch(() => {});
    }
    if (thm && thm.nouveau) fresh.add('lecon'); else fresh.delete('lecon');   // la partition brille tant qu'il ne l'a pas jouée
    markFresh();
    if (reading) drawReader();
  }
  function markFresh() { for (const el of root.querySelectorAll('.ch-trace')) el.classList.toggle('ch-new', fresh.has(el.dataset.k) && !el.classList.contains('ch-ghost')); }
  function readable(k) {
    const v = vie || {};
    if (k === 'carnet') return v.journal || [];
    if (k === 'livre') return v.livres || [];
    if (k === 'affiche') return v.affiches || [];
    if (k === 'fanzine') return v.fanzines || [];
    if (k === 'lecon') return (v.theremine && v.theremine.cahier) || [];
    if (k === 'dossier') return dossiers;
    if (k === 'buzzer') return carnet ? carnet.parties.slice().reverse() : [];   // le plus ancien d'abord, comme les autres
    return v.nuit && v.nuit.mot ? [v.nuit] : [];
  }
  function drawReader() {
    const list = readable(reading.k), k = reading.k;
    if (!list.length) { closeReader(); return; }
    reading.i = Math.min(Math.max(reading.i, 0), list.length - 1);
    const it = list[reading.i];
    let title = '', body = '', foot = '';
    if (k === 'carnet') { body = it.texte; foot = [it.resume && 'Pendant ton absence : ' + it.resume, it.envie && 'Envie : ' + it.envie].filter(Boolean).join('\n'); }
    else if (k === 'livre') { title = it.titre; body = it.auteur; foot = it.avis ? 'Mon avis : ' + it.avis : ''; }
    else if (k === 'fanzine') { title = it.titre; body = it.texte; }
    else if (k === 'lecon') { title = it.titre; body = it.prof; foot = reading.i === list.length - 1 ? 'Clique sur le thérémine : il te la rejoue.' : ''; }
    else if (k === 'dossier') {
      title = it.titre;
      body = [it.resume, ...(it.points || []).map(p => '• ' + p.texte + (p.sources && p.sources.length ? ' [' + p.sources.join(', ') + ']' : '')), it.doutes && 'À vérifier : ' + it.doutes].filter(Boolean).join('\n\n');
    }
    else if (k === 'buzzer') {
      title = it.score + ' / ' + it.max + ' points' + (it.score === carnet.record ? ' · record' : '');
      body = plural(it.trouves, 'titre') + ' trouvé' + (it.trouves > 1 ? 's' : '') + ' sur ' + it.manches;
      foot = it.rates && it.rates.length ? 'À retrouver :\n' + it.rates.map(r => r.title + ' · ' + r.artist).join('\n') : 'Rien de raté.';
    }
    else body = k === 'affiche' ? it.texte : it.mot;
    $('ch-read-kind').textContent = KIND[k] + (k === 'buzzer' ? ' · partie ' + (reading.i + 1) : '') + (k === 'fanzine' ? ' n° ' + it.numero : k === 'lecon' ? ' · leçon ' + it.n + ' · le mot de ' + ((vie.theremine && vie.theremine.prof) || 'sa prof') : '');
    $('ch-read-date').textContent = it.jour || (it.date ? new Date(it.date * 1000).toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' }) : '');
    $('ch-read-title').textContent = title;
    $('ch-read-body').textContent = body;
    $('ch-read-foot').textContent = foot;
    if (k === 'dossier') liens($('ch-read-foot'), it.sources || []);
    reader.classList.toggle('ch-read-poster', k === 'affiche');
    $('ch-read-prev').disabled = reading.i <= 0;
    $('ch-read-next').disabled = reading.i >= list.length - 1;
    $('ch-read-pos').textContent = list.length > 1 ? (reading.i + 1) + ' / ' + list.length : '';
    reader.hidden = false;
    reader.scrollTop = 0;
  }
  // Les sources d'un dossier : des liens numérotés, ouverts dans le navigateur (pages web seulement)
  function liens(foot, sources) {
    sources.forEach((s, i) => {
      if (!/^https?:\/\//.test(String(s.url))) return;
      const a = document.createElement('a');
      a.href = s.url; a.target = '_blank'; a.rel = 'noopener noreferrer';
      a.textContent = (i + 1) + '. ' + s.site + (s.titre ? ' · ' + s.titre : '');
      a.style.cssText = 'display:block;padding:3px 0;color:var(--txt);text-decoration:underline;text-underline-offset:3px;overflow-wrap:anywhere';
      foot.append(a);
    });
  }
  // ── Les dossiers de ses missions (phospho_missions.py), sur la table basse. Le dernier brille tant qu'on ne l'a pas ouvert. ──
  let dossiers = [], aLire = null;
  const dossierVu = id => { try { if (id) localStorage.setItem('ch-dossier-vu', id); return localStorage.getItem('ch-dossier-vu'); } catch (_) { return null; } };
  function renderDossiers(data) {
    dossiers = (data && data.dossiers) || [];
    const last = dossiers[dossiers.length - 1];
    setObj('dossier', !!last, last ? plural(dossiers.length, 'dossier') + ' · ' + last.titre : '', ' ');
    if (last && dossierVu() !== last.id) fresh.add('dossier'); else fresh.delete('dossier');
    markFresh();
    if (aLire) { const k = aLire; aLire = null; pick(k, true); openReader(k); }
  }
  // « Montre-moi le dossier » : ouvre la chambre s'il le faut, puis la lecture dès que ses objets sont là
  function lire(k) { if (open) { pick(k, true); openReader(k); } else { aLire = k; show(); } }
  function openReader(k) {
    const list = readable(k);
    if (!list.length) return;
    if (k === 'dossier') dossierVu(list[list.length - 1].id);
    reading = { k, i: list.length - 1 };                              // le plus récent d'abord
    fresh.delete(k); markFresh();
    drawReader();
  }
  function closeReader() { reading = null; reader.hidden = true; }
  function stepReader(d) { if (reading) { reading.i += d; drawReader(); } }
  $('ch-read-prev').addEventListener('click', () => stepReader(-1));
  $('ch-read-next').addEventListener('click', () => stepReader(1));
  $('ch-read-close').addEventListener('click', closeReader);
  // ── Buzzer du blind test (le carnet des 10 dernières parties) et mur de disques d'or (classement du dimanche) ──
  let carnet = null, orKey = null;
  function renderJeux(data) {
    carnet = (data && data.blindtest) || null;
    const nb = carnet ? carnet.parties.length : 0;
    $('ch-buzzer-n').textContent = carnet ? String(carnet.record) : '';
    setObj('buzzer', nb > 0, carnet ? 'Record ' + carnet.record + ' · ' + plural(nb, 'partie') + ' dans le carnet' : '', 'Pas encore joué');
    const golds = (data && data.disques_or) || [], key = golds.map(d => d.semaine).join('|');
    if (key !== orKey) {
      orKey = key;
      const row = $('ch-or-row');
      row.textContent = '';
      for (const d of golds) {
        const el = document.createElement('span'), disc = document.createElement('i'), b = document.createElement('b'), s = document.createElement('small');
        el.className = 'ch-gold ch-in';
        el.title = d.title + ' · ' + d.artist + ' · semaine du ' + String(d.semaine).slice(8) + '/' + String(d.semaine).slice(5, 7);
        b.textContent = d.title;
        s.textContent = String(d.semaine).slice(8) + '/' + String(d.semaine).slice(5, 7);
        el.append(disc, b, s);
        row.append(el);
      }
    }
    setObj('or', golds.length > 0, golds.length ? plural(golds.length, 'disque') + ' · dernier : ' + golds[0].title + ' de ' + golds[0].artist : '', 'Pas encore de numéro 1');
  }
  function render(data) {
    const discs = (data && data.disques) || [], last = discs[discs.length - 1];
    const spines = $('ch-spines'); spines.textContent = '';
    for (const d of discs.slice(0, -1).slice(-SPINES_MAX)) {
      const s = document.createElement('span');
      s.className = 'ch-spine ch-fill'; s.style.position = 'static';
      s.textContent = String(d.month).slice(5); s.title = d.artist + ' · ' + monthLabel(d.month);
      spines.append(s);
    }
    $('ch-cover-month').textContent = last ? monthLabel(last.month) : '';
    drawCover(last && last.thumbnail);
    $('ch-cover-artist').textContent = last ? last.artist : '';
    const plays = last && last.ecoutes ? ' · ' + last.ecoutes + ' écoute' + (last.ecoutes > 1 ? 's' : '') : '';
    setObj('disque', !!last, last ? last.artist + plays + ' · ' + monthLabel(last.month) + (discs.length > 1 ? ' · ' + discs.length + ' disques' : '') : '');
    const n = data && data.trophee ? data.trophee.count : 0;
    $('ch-trophee-n').textContent = n ? '× ' + n : '';
    setObj('trophee', n > 0, n + ' clutch' + (n > 1 ? 's' : '') + ' gagné' + (n > 1 ? 's' : ''));
    const c = data && data.cadre;
    $('ch-cadre-text').textContent = c ? '« ' + c.text + ' »' : '';
    const when = c && c.at ? new Date(c.at * 1000).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short' }) : '';
    setObj('cadre', !!c, c ? '« ' + (c.text.length > 60 ? c.text.slice(0, 59) + '…' : c.text) + ' »' + (when ? ' · ' + when : '') : '');
    renderLife(data);
    renderJeux(data);
    renderVie(data);
    renderDossiers(data);
    renderBazar(data);                                                // ui/chambre/bazar.js : ce qui traîne chez lui
    renderFigurine(data);                                             // ui/chambre/figurine.js : ton agent du mois en hologramme
    pick(sel, true);
  }
  function pick(k, keep) {
    sel = keep ? k : (sel === k ? null : k);
    for (const el of root.querySelectorAll('[data-k]')) el.classList.toggle('ch-sel', el.dataset.k === sel && !el.classList.contains('ch-ghost'));
  }
  root.addEventListener('click', e => {
    if (!e.target.closest || e.target.closest('#ch-read')) return;    // la lecture garde ses clics
    const b = e.target.closest('[data-k]');
    if (!b) { if (reading) closeReader(); return; }                   // un clic à côté referme la lecture
    const k = b.dataset.k;
    if (k === 'theremine') {                                          // Phospho prend son thérémine et rejoue sa dernière leçon
      if (reading) closeReader();
      if (window.theremine && !window.theremine.on) window.theremine.show();
      return;
    }
    if (VIE.includes(k) || k === 'buzzer') { pick(k, true); openReader(k); return; }
    if (reading) closeReader();
    pick(k);
    if (k === 'capsule') openCapsule();
  });
  async function load() {
    try {
      const r = await fetch('/api/phospho/chambre', { cache: 'no-store' });
      if (r.ok && open) render(await r.json());
    } catch (_) {}
  }

