  // ── Pixel art du mur du fond : la ville de villePixels, peinte sur 4 toiles qui défilent ──
  function phase() {
    const h = new Date().getHours();
    return h >= 21 || h < 6 ? 'nuit' : h >= 18 || h < 8 ? 'couchant' : 'jour';
  }
  // Les 17 couleurs, prises dans le thème de la pièce : 8 tons du fond jusqu'au trait fort, puis le vert clair de Phospho,
  // le signal, le blanc, l'ambre et le rouge d'alerte du système, le vert moyen de Phospho et les trois gris du texte.
  function villePalette(css) {
    const hex = (v, d) => { const h = (css.getPropertyValue(v) || '').trim(); return [1, 3, 5].map(i => parseInt((/^#[0-9a-f]{6}$/i.test(h) ? h : d).slice(i, i + 2), 16)); };
    const valo = document.body.classList.contains('valo'), bg = hex('--void', valo ? '#08080e' : '#010302'), l3 = hex('--l3', valo ? '#99414a' : '#2b6b47');
    return [0, .077, .163, .375, .433, .529, .683, 1].map(u => bg.map((v, i) => Math.round(v + (l3[i] - v) * u))).concat([
      hex('--ml', valo ? '#e0525c' : '#4fc486'), hex('--sig', valo ? '#ff2b3f' : '#2bff88'), hex('--ink', valo ? '#faf2f3' : '#eafff2'), hex('--amb', '#ffc24d'), [255, 70, 85],
      hex('--mm', valo ? '#94202b' : '#1d7347'), hex('--faint', valo ? '#94767a' : '#6f917e'), hex('--dim', valo ? '#a98387' : '#8fb39f'), hex('--ghost', valo ? '#6e5256' : '#4d6e5c')]);
  }
  // Le calcul prend environ un dixième de seconde : il est gardé, et fait une première fois au calme après le chargement
  // de la page (voir à la fin du bloc), pour que l'ouverture de la chambre ne se fige pas.
  let villeMemo = null;
  function villePrete(valo, ph) {
    const key = (valo ? 'valo-' : 'vert-') + ph;
    if (!villeMemo || villeMemo.key !== key) villeMemo = { key, plans: villePixels(valo, ph) };
    return villeMemo.plans;
  }
  function drawArt() {
    const valo = document.body.classList.contains('valo'), ph = phase(), key = (valo ? 'valo-' : 'vert-') + ph;
    if (artTheme === key) return;
    artTheme = key;
    const W = VILLE_W, H = VILLE_H, layers = villePrete(valo, ph), pal = villePalette(getComputedStyle(root));
    par.querySelectorAll('canvas').forEach((cv, n) => {
      const ctx = cv.getContext('2d'), L = layers[n], img = ctx.createImageData(W, H), d = img.data;
      for (let i = 0; i < W * H; i++) { if (!L[i]) continue; const c = pal[L[i] - 1]; d[i * 4] = c[0]; d[i * 4 + 1] = c[1]; d[i * 4 + 2] = c[2]; d[i * 4 + 3] = 255; }
      ctx.clearRect(0, 0, cv.width, H);
      ctx.putImageData(img, 0, 0);
      if (n) ctx.drawImage(cv, 0, 0, W, H, W, 0, W, H);            // les plans qui défilent sont dessinés deux fois, bout à bout
    });
  }

  // ── Parallaxe à la souris : chaque plan se décale un peu, le plus proche le plus fort ──
  root.addEventListener('pointermove', e => {
    root.style.setProperty('--px', ((innerWidth / 2 - e.clientX) / innerWidth * 2).toFixed(3));
    root.style.setProperty('--py', ((innerHeight / 2 - e.clientY) / innerHeight * 2).toFixed(3));
  });

  // ── Paroles sur le mur gauche : lues dans l'état que la page reçoit déjà ──
  function drawLyrics() {
    let d = null;
    try { d = liveLyrics; } catch (_) {}
    const playing = d && d.active !== false && (d.artist || d.title);
    const cur = playing && !d.loading ? (d.current_line || '') : '';
    let rows;
    if (!playing) rows = [['', ''], ['', ''], ['', ''], ['Rien ne joue', 'ch-near'], ['', ''], ['', ''], ['', '']];
    else {
      const b = (d.before || []).slice(-3), a = (d.after || []).slice(0, 3);
      while (b.length < 3) b.unshift('');
      while (a.length < 3) a.push('');
      rows = [[b[0], ''], [b[1], ''], [b[2], 'ch-near'], [cur || '♪', 'ch-now'], [a[0], 'ch-near'], [a[1], ''], [a[2], '']];
    }
    const key = JSON.stringify(rows);
    if (key === lyrKey) return;
    const step = lyrKey !== null && playing && cur;
    lyrKey = key;
    linesEl.textContent = '';
    const groups = [rows.slice(0, 3), rows.slice(3, 4), rows.slice(4)];
    for (const group of groups) {
      const box = document.createElement('div');
      for (const [text, cls] of group) {
        const el = document.createElement('div');
        el.className = 'ch-ly' + (cls ? ' ' + cls : '') + (cls === 'ch-now' && [...(text || '')].length > 56 ? ' ch-long' : '');
        el.textContent = text || '';
        if (playing && text && text !== '♪') {             // une vraie ligne : clic = l'apprendre à Phospho
          el.dataset.ly = '1'; el.tabIndex = 0; el.title = 'Apprendre cette parole à Phospho';
        }
        box.append(el);
      }
      linesEl.append(box);
    }
    linesEl.classList.remove('ch-step');
    if (step) { void linesEl.offsetWidth; linesEl.classList.add('ch-step'); }
  }

  // Clic (ou Entrée) sur une ligne du mur : Phospho l'apprend, comme sur le dashboard
  async function learnLy(el) {
    if (!window.phosphoApprendre) return;
    if (!(await window.phosphoApprendre(el.textContent))) return;
    el.classList.remove('ch-learn'); void el.offsetWidth; el.classList.add('ch-learn');
  }
  linesEl.addEventListener('click', e => {
    const el = e.target.closest && e.target.closest('.ch-ly[data-ly]');
    if (el) learnLy(el);
  });
  linesEl.addEventListener('keydown', e => {
    const el = e.target.closest && e.target.closest('.ch-ly[data-ly]');
    if (el && ['Enter', ' '].includes(e.key)) { e.preventDefault(); learnLy(el); }
  });

  // ── Clic droit sur le mur des paroles : le réglage du décalage, à côté du curseur ──
  // Mêmes réglages que « Décalage » du dashboard (setLyricsOffset), mémorisés pour ce morceau.
  const off = document.createElement('div');
  off.className = 'ch-off'; off.hidden = true;
  off.setAttribute('role', 'group'); off.setAttribute('aria-label', 'Décalage des paroles');
  off.innerHTML = '<div class="ch-off-h"><span>Décalage des paroles</span><span class="ch-off-src"></span></div>'
    + '<div class="ch-off-v">0,0 s</div>'
    + '<input type="range" class="off-sl" min="-60" max="60" step="0.1" value="0" aria-label="Décalage des paroles">'
    + '<div class="ch-off-row"><button type="button" class="ch-btn" data-st="-0.5">− 0,5</button><button type="button" class="ch-btn" data-st="-0.1">− 0,1</button>'
    + '<button type="button" class="ch-btn" data-st="0.1">+ 0,1</button><button type="button" class="ch-btn" data-st="0.5">+ 0,5</button></div>'
    + '<div class="ch-off-row"><button type="button" class="ch-btn" data-act="zero">Remettre à 0</button><button type="button" class="ch-btn" data-act="auto">Auto</button></div>'
    + '<div class="ch-off-n">Plus : les paroles arrivent plus tard. Moins : plus tôt. Molette pour ajuster. Échap pour fermer.</div>';
  root.append(off);
  const offVal = off.querySelector('.ch-off-v'), offSrc = off.querySelector('.ch-off-src'), offSl = off.querySelector('.off-sl');
  let offTimer = 0, offDrag = false, offSent = 0;
  function offNow() {
    const c = document.getElementById('lyrics-offset');
    if (c) return Number(c.value) || 0;
    try { return Number(liveLyrics && liveLyrics.offset) || 0; } catch (_) { return 0; }
  }
  function offPaint() {
    if (offDrag) return;                                 // pendant le glissé, le curseur commande
    offSl.value = offNow();
    offVal.textContent = typeof fmtOffset === 'function' ? fmtOffset(offNow()) : offNow().toFixed(1) + ' s';
    let d = null; try { d = liveLyrics; } catch (_) {}
    const manual = d && d.offset_source === 'manual';
    offSrc.textContent = !d || d.active === false ? '' : manual ? 'à la main' : d.offset_source === 'aligned' ? 'aligné' : 'auto';
    off.querySelector('[data-act="auto"]').classList.toggle('ch-sel', !!d && !manual);
  }
  function offSet(v) { if (typeof setLyricsOffset === 'function') setLyricsOffset(v); offPaint(); }
  function openOff(x, y) {
    off.hidden = false;
    const w = off.offsetWidth, h = off.offsetHeight;
    off.style.left = Math.max(8, Math.min(x + 6, innerWidth - w - 8)) + 'px';
    off.style.top = Math.max(8, Math.min(y + 6, innerHeight - h - 8)) + 'px';
    offPaint();
    clearInterval(offTimer); offTimer = setInterval(offPaint, 400);   // suit le serveur (calibreur, changement de morceau)
    off.querySelector('[data-st="0.1"]').focus({ preventScroll: true });
  }
  function closeOff() { if (off.hidden) return; off.hidden = true; clearInterval(offTimer); }
  root.querySelector('.ch-lyr').addEventListener('contextmenu', e => {
    e.preventDefault(); e.stopPropagation();
    openOff(e.clientX, e.clientY);
  });
  off.addEventListener('contextmenu', e => e.preventDefault());
  off.addEventListener('click', e => {
    e.stopPropagation();                                 // le panneau garde ses clics (pas de sélection d'objet)
    const b = e.target.closest && e.target.closest('button');
    if (!b) return;
    if (b.dataset.st) offSet(Math.round((offNow() + Number(b.dataset.st)) * 10) / 10);
    else if (b.dataset.act === 'zero') offSet(0);
    else if (b.dataset.act === 'auto') { fetch('/api/lyrics-offset/auto', { method: 'POST' }).catch(() => {}); offSrc.textContent = 'auto…'; }
  });
  // Curseur : la valeur s'affiche tout de suite, l'envoi au serveur est limité à un toutes les 150 ms
  offSl.addEventListener('input', () => {
    offDrag = true;
    const v = Number(offSl.value);
    offVal.textContent = typeof fmtOffset === 'function' ? fmtOffset(v) : v.toFixed(1) + ' s';
    if (performance.now() - offSent > 150) { offSent = performance.now(); if (typeof setLyricsOffset === 'function') setLyricsOffset(v); }
  });
  offSl.addEventListener('change', () => { offDrag = false; offSet(Number(offSl.value)); });
  off.addEventListener('wheel', e => {
    e.preventDefault();
    offSet(Math.round((offNow() + (e.deltaY < 0 ? 0.1 : -0.1)) * 10) / 10);
  }, { passive: false });
  root.addEventListener('pointerdown', e => { if (!off.hidden && !off.contains(e.target)) closeOff(); }, true);

