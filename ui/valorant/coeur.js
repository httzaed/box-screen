/* Mode Valorant : quand le jeu est lancé, l'interface passe en rouge
   (palette « Rouges vifs et profonds ») et un dashboard plein écran se dessine.
   Données : /api/valorant, lues par pollValorant() qui appelle valoDashUpdate().
   Test sans le jeu : ajouter ?valo=demo à l'adresse. Désactiver : ?valo=off. */
(function () {
  const $ = id => document.getElementById(id);
  const body = document.body, dash = $('valo-dash'), wipe = $('valo-wipe');
  const FORCE = new URLSearchParams(location.search).get('valo');
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)');
  let active = false, showDash = true, offCount = 0, last = null, prev = {}, enterTimer = 0;
  let compOnly = false;        // option « compétition uniquement » (touche C), retenue dans ce navigateur
  let seasonOnly = false;      // écran Stats : saison en cours (touche A) ou tout l'historique
  try { seasonOnly = localStorage.getItem('valo-season-only') === '1'; } catch (e) {}
  try { compOnly = localStorage.getItem('valo-comp-only') === '1'; } catch (e) {}
  try { showDash = sessionStorage.getItem('valo-ctrl') !== '1'; } catch (e) {}

  const FAM = [['Fer', '#7a7f84'], ['Bronze', '#b0763d'], ['Argent', '#c9d3d6'], ['Or', '#e9c349'], ['Platine', '#3fb6c1'],
               ['Diamant', '#c78cf0'], ['Ascendant', '#3ecf7a'], ['Immortel', '#e0455f']];
  const tierName = t => t === 27 ? 'Radiant' : (t >= 3 && t <= 26 ? FAM[Math.floor((t - 3) / 3)][0] + ' ' + ((t - 3) % 3 + 1) : 'Non classé');
  const tierColor = t => t === 27 ? '#fff1a6' : (t >= 3 && t <= 26 ? FAM[Math.floor((t - 3) / 3)][1] : '#8a8f99');
  // Manches à gagner selon le mode (custom = compétition, voir parse_presence). Modes aux kills (deathmatch, TDM…) : pas de pastilles.
  const ROUNDS_TO_WIN = { competitive: 13, unrated: 13, premier: 13, newmap: 13, swiftplay: 5, spikerush: 4, onefa: 5, valaram: 5 };
  const roundsToWin = q => { q = String(q || '').toLowerCase(); return q.startsWith('skirmish') ? 10 : ROUNDS_TO_WIN[q] || null; };
  const pretty = s => String(s || '').replace(/_/g, ' ');
  // Mode court pour les cartes (« competitive » → « Compét. ») ; « Gauntlet » + « Gauntlet: Glitched » → seulement le mode
  // (le mode arrive en anglais ou déjà en français selon la source ; la carte fait ~117 px de large)
  const MODE_COURT = { competitive: 'Compét.', compétition: 'Compét.', unrated: 'Non cl.', nonclassée: 'Non cl.', nonclassé: 'Non cl.',
    swiftplay: 'Swift', spikerush: 'Spike', premier: 'Premier', deathmatch: 'DM', hurm: 'TDM', teamdeathmatch: 'TDM', ggteam: 'Escalade',
    escalade: 'Escalade', onefa: 'Réplic.', réplication: 'Réplic.', snowball: 'Boule', newmap: 'Nouv. map' };
  const whereShort = (map, mode) => {
    const raw = pretty(mode), m = MODE_COURT[raw.toLowerCase().replace(/[\s_-]/g, '')] || raw.split(':')[0].trim();
    return map && m && m.toLowerCase().startsWith(String(map).toLowerCase()) ? m : [map, m].filter(Boolean).join(' · ');
  };
  const pad2 = n => String(n).padStart(2, '0');
  const fmt = (n, d) => n == null || !isFinite(n) ? '—' : n.toFixed(d).replace('.', ',');
  const agentSlug = n => String(n || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  const noIcon = {};           // slug → horodatage du dernier échec (on réessaie au bout d'une minute)
  function agentIcon(name) {
    const slug = agentSlug(name);
    if (!slug || (noIcon[slug] && Date.now() - noIcon[slug] < 60000)) return null;
    const img = document.createElement('img');
    img.className = 'vd-ico'; img.alt = ''; img.decoding = 'async'; img.setAttribute('aria-hidden', 'true');
    img.onerror = () => { noIcon[slug] = Date.now(); img.remove(); };
    img.src = '/agents/' + slug + '.img';
    return img;
  }
  function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function txt(id, t) { const e = $(id); if (e && e.textContent !== t) e.textContent = t; }

  // ── Compteurs animés ──
  function countTo(e, to, dec, suffix) {
    if (to == null || !isFinite(to)) { e.textContent = '—'; e.dataset.v = ''; return; }
    const from = e.dataset.v === '' || e.dataset.v == null ? 0 : +e.dataset.v;
    e.dataset.v = to;
    const show = x => { e.textContent = x.toFixed(dec).replace('.', ',') + (suffix || ''); };
    if (reduce.matches || from === to) { show(to); return; }
    const t0 = performance.now(), dur = 900;
    (function step(t) {
      const k = Math.min(1, (t - t0) / dur), ease = 1 - Math.pow(1 - k, 3);
      show(from + (to - from) * ease);
      if (k < 1) requestAnimationFrame(step);
    })(t0);
  }
  function resetCounters() { dash.querySelectorAll('[data-v]').forEach(e => { e.dataset.v = ''; }); }

  // ── Entrée / sortie ──
  function replayEnter() {
    dash.classList.remove('vd-enter'); void dash.offsetWidth; dash.classList.add('vd-enter');
    resetCounters(); prev = {};
    ['vd-form', 'vd-cards'].forEach(id => { $(id).dataset.key = ''; $(id).replaceChildren(); });
    if (last) render(last);
    clearTimeout(enterTimer); enterTimer = setTimeout(() => dash.classList.remove('vd-enter'), 2400);
  }
  function wipeThen(kicker, title, fn) {
    if (reduce.matches) { fn(); return; }
    txt('vw-kicker', kicker); txt('vw-title', title);
    wipe.classList.remove('play'); void wipe.offsetWidth; wipe.classList.add('play');
    setTimeout(fn, 560);
    setTimeout(() => wipe.classList.remove('play'), 1400);
  }
  function applyShow() {
    body.classList.toggle('valo-show', active && showDash);
    $('valo-back').hidden = !(active && !showDash);
  }
  function enter() {
    active = true;
    wipeThen('Valorant détecté', 'Mode jeu', () => { body.classList.add('valo'); applyShow(); if (showDash) replayEnter(); });
  }
  function leave() {
    active = false;
    wipeThen('Jeu fermé', 'Retour', () => {
      body.classList.remove('valo', 'valo-show'); $('valo-back').hidden = true; closeRecap(); closeStats();
      showDash = true; try { sessionStorage.removeItem('valo-ctrl'); } catch (e) {}
    });
  }
  function setShow(on) {
    showDash = on; try { sessionStorage.setItem('valo-ctrl', on ? '0' : '1'); } catch (e) {}
    if (!active) return;
    wipeThen(on ? 'Valorant' : 'Panneau', on ? 'Dashboard' : 'Contrôles', () => { applyShow(); if (on) replayEnter(); });
  }

  // ── Construction fixe (segments RR, échelle des rangs) ──
  const seg = $('vd-seg');
  for (let i = 0; i < 20; i++) { const s = el('i'); s.style.setProperty('--i', i); seg.append(s); }
  const ladder = $('vd-ladder'), cells = {}, labels = {};
  for (let t = 3; t <= 27; t++) { const c = el('i'); c.style.setProperty('--c', tierColor(t)); c.title = tierName(t); cells[t] = c; ladder.append(c); }
  FAM.forEach((f, i) => { const s = el('span', '', f[0].slice(0, 3)); s.style.gridColumn = (i * 3 + 1) + ' / span 3'; s.title = f[0]; labels[i] = s; ladder.append(s); });
  const rad = el('span', '', 'R'); rad.title = 'Radiant'; rad.style.gridColumn = '25'; labels[8] = rad; ladder.append(rad);
  const scan = $('vd-scanbars');
  for (let i = 0; i < 12; i++) { const s = el('i'); s.style.setProperty('--i', i); scan.append(s); }

