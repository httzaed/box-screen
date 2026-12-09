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
  const VIE = ['carnet', 'livre', 'affiche', 'fanzine', 'mot', 'lecon'];
  const KIND = { carnet: 'Carnet', livre: 'Livre', affiche: 'Affiche', fanzine: 'Fanzine', mot: 'Post-it', lecon: 'Thérémine' };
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
    else body = k === 'affiche' ? it.texte : it.mot;
    $('ch-read-kind').textContent = KIND[k] + (k === 'fanzine' ? ' n° ' + it.numero : k === 'lecon' ? ' · leçon ' + it.n + ' · le mot de ' + ((vie.theremine && vie.theremine.prof) || 'sa prof') : '');
    $('ch-read-date').textContent = it.jour || '';
    $('ch-read-title').textContent = title;
    $('ch-read-body').textContent = body;
    $('ch-read-foot').textContent = foot;
    reader.classList.toggle('ch-read-poster', k === 'affiche');
    $('ch-read-prev').disabled = reading.i <= 0;
    $('ch-read-next').disabled = reading.i >= list.length - 1;
    $('ch-read-pos').textContent = list.length > 1 ? (reading.i + 1) + ' / ' + list.length : '';
    reader.hidden = false;
    reader.scrollTop = 0;
  }
  function openReader(k) {
    const list = readable(k);
    if (!list.length) return;
    reading = { k, i: list.length - 1 };                              // le plus récent d'abord
    fresh.delete(k); markFresh();
    drawReader();
  }
  function closeReader() { reading = null; reader.hidden = true; }
  function stepReader(d) { if (reading) { reading.i += d; drawReader(); } }
  $('ch-read-prev').addEventListener('click', () => stepReader(-1));
  $('ch-read-next').addEventListener('click', () => stepReader(1));
  $('ch-read-close').addEventListener('click', closeReader);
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
    renderVie(data);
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
    if (VIE.includes(k)) { pick(k, true); openReader(k); return; }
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

