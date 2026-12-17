  // ── Paroles : la tête de Phospho devient un grand écran (touche P, piloté par le mode « paroles seules ») ──
  const tv = document.createElement('div');
  tv.id = 'phospho-tv'; tv.setAttribute('role', 'dialog'); tv.setAttribute('aria-label', 'Paroles sur l\u2019écran de Phospho');
  tv.innerHTML = '<div class="tv-glass"><div class="tv-track"></div><div class="tv-lines"><div class="tv-p3"></div><div class="tv-p2"></div><div class="tv-p1"></div><div class="tv-cur" aria-live="polite"></div><div class="tv-n1"></div><div class="tv-n2"></div><div class="tv-n3"></div></div><div class="tv-bar"><i></i></div><div class="tv-flash"></div></div><div class="tv-spk"><i></i><i></i><i></i></div><div class="tv-led"></div><div class="tv-hint">P ou Échap pour refermer</div>';
  document.body.appendChild(tv);
  const tq = s => tv.querySelector(s);
  const lyr = { on: false, data: null, last: null, saved: null, timers: [] };
  const later = (fn, ms) => lyr.timers.push(setTimeout(fn, ms));
  const vb = (x, y) => { const k = W / 420; return [pos.x + (x + 10) * k, pos.y + (y + 30) * k]; };
  function headRect() { const [l, t] = vb(64, 52), [r, b] = vb(336, 274); return { l, t, w: r - l, h: b - t, rad: 38 * W / 420 }; }
  function bigRect() { return { l: 10, t: 10, w: innerWidth - 20, h: innerHeight - 20, rad: 30 }; }
  // le corps descend hors de l'écran pendant que la tête (devenue l'écran) remplit la page
  function bodyAway() { root.style.transform = `translate(${Math.round(pos.x)}px, ${Math.round(innerHeight + 30)}px)`; }
  function setTv(r) { tv.style.left = r.l + 'px'; tv.style.top = r.t + 'px'; tv.style.width = r.w + 'px'; tv.style.height = r.h + 'px'; tv.style.borderRadius = r.rad + 'px'; }
  function centerPhospho() { setSize(250, false); pos.x = (innerWidth - W) / 2; pos.y = innerHeight - H - 6; place(); }
  function lyricsOpen() {
    if (lyr.on) return;
    lyr.timers.forEach(clearTimeout); lyr.timers = [];
    lyr.on = true; lyr.last = null;
    if (!lyr.saved) lyr.saved = { x: pos.x, y: pos.y, w: W };
    root.classList.add('lyr');
    centerPhospho();
    sfx('allume'); quietUntil = now() + 900;
    later(() => {                                   // la tête quitte le dessin et devient l'écran HTML…
      setTv(headRect()); tv.style.transform = ''; tv.classList.add('on'); tv.getBoundingClientRect();
      G.head.style.visibility = 'hidden';
      requestAnimationFrame(() => { setTv(bigRect()); bodyAway(); }); // …qui remplit toute la page, le corps s'en va
      later(() => { tv.classList.add('ready'); renderTv(); }, 600);
    }, reduce.matches ? 0 : 500);
  }
  function lyricsClose() {
    if (!lyr.on && !tv.classList.contains('on')) return;
    lyr.timers.forEach(clearTimeout); lyr.timers = [];
    lyr.on = false;
    tv.classList.remove('ready'); tv.style.transform = '';
    sfx('eteint'); quietUntil = now() + 900;
    centerPhospho();                                  // le corps remonte sous l'écran…
    later(() => {
      setTv(headRect());                              // …puis l'écran rétrécit jusqu'à redevenir sa tête
      later(() => {
        tv.classList.remove('on'); G.head.style.visibility = '';
        const s = lyr.saved; lyr.saved = null;
        if (s) { setSize(s.w, false); pos.x = s.x; pos.y = s.y; place(); }
        later(() => root.classList.remove('lyr'), 520);
      }, reduce.matches ? 0 : 600);
    }, reduce.matches ? 0 : 420);
  }
  function renderTv(d) {
    if (!lyr.on || !tv.classList.contains('ready')) return;
    d = d || lyr.data;
    const active = !!d && d.active !== false && !!(d.artist || d.title);
    const synced = active && !d.loading && (d.total_lines || 0) > 0;
    tq('.tv-track').textContent = active ? [d.artist, d.title].filter(Boolean).join(' · ') : '';
    const status = !active ? 'En attente d\u2019un morceau…' : d.loading ? 'Recherche des paroles…' : !synced ? 'Pas de paroles pour ce morceau' : '';
    const text = status || d.current_line || '♪', n = [...text].length;
    const cur = tq('.tv-cur');
    if (text !== lyr.last) {
      cur.textContent = text;
      cur.className = 'tv-cur ' + (status ? 'status' : text === '♪' ? 'note' : n <= 18 ? 'xs' : n <= 32 ? 's' : n <= 56 ? 'm' : 'l');
      if (lyr.last !== null && !status) { cur.getBoundingClientRect(); cur.classList.add('in'); }
      lyr.last = text;
    }
    const before = synced ? (d.before || [d.previous_line]).slice().reverse() : [];
    const after = synced ? (d.after || [d.next_line]) : [];
    ['1', '2', '3'].forEach((k, i) => { tq('.tv-p' + k).textContent = before[i] || ''; tq('.tv-n' + k).textContent = after[i] || ''; });
    const p = active ? (d.raw_position ?? d.position) : null;
    tq('.tv-bar').style.setProperty('--p', typeof p === 'number' && d.duration > 0 ? Math.max(0, Math.min(100, p / d.duration * 100)).toFixed(2) + '%' : '0%');
  }
  tv.addEventListener('click', () => { if (typeof window.lyricsOnlySet === 'function') window.lyricsOnlySet(false); });
  window.addEventListener('resize', () => { if (lyr.on) { centerPhospho(); if (tv.classList.contains('on')) { setTv(bigRect()); bodyAway(); } } });

  // Petits détails de vie sur l'écran
  function animFace(t, face) {
    const n = now(), still = reduce.matches;
    // clignement toutes les 3 à 6 s (neutre, concentré)
    if (n > nextBlink) { blinkUntil = n + 130; nextBlink = n + 3000 + Math.random() * 3000; if (Math.random() < .2) nextBlink = n + 260; }
    const blink = (face === 'neutre' || face === 'concentre' || face === 'micro' || face === 'lit') && n < blinkUntil ? 0.12 : 1;
    // regard : suit la souris en neutre (ou toi, par la caméra : ui/phospho/regard.js), se promène en ennui
    let tx = 0, ty = 0, vr = null;
    try { if (face === 'neutre' || face === 'micro') vr = vueRegard(); } catch (e) {}
    if (n < glanceUntil) {
      tx = glanceX * 8; ty = glanceY * 5;
    } else if (face === 'neutre' && n < lookUntil) {
      tx = lookDir * 8; ty = -1;
    } else if (vr) {
      tx = vr.tx; ty = vr.ty;
    } else if ((face === 'neutre' || face === 'micro') && mouseX >= 0) {
      const cx = pos.x + W * 210 / 420, cy = pos.y + H * 185 / 540;
      tx = Math.max(-1, Math.min(1, (mouseX - cx) / 160)) * 8;
      ty = Math.max(-1, Math.min(1, (mouseY - cy) / 160)) * 5;
    } else if (face === 'ennui' && !still) {
      tx = Math.sin(t / 1400) * 9;
    } else if (face === 'lit') {
      tx = still ? 0 : -7 + 14 * ((t / 1900) % 1); ty = 6;              // ses yeux suivent les lignes
    }
    lookX += (tx - lookX) * 0.12; lookY += (ty - lookY) * 0.12;
    const eyes = faces[face] && faces[face].querySelector('.bx-eyes');
    if (eyes) eyes.setAttribute('transform', `translate(${lookX.toFixed(2)} ${lookY.toFixed(2)}) translate(0 145) scale(1 ${blink}) translate(0 -145)`);
    try { vueVisage(face); } catch (e) {}                                 // tout le visage glisse vers toi (regard.js)
    if (face === 'etoiles') faces.etoiles.querySelectorAll('.bx-star').forEach((g, i) => { const [cx, cy] = g.dataset.c.split(' '); const k = 1 + 0.14 * Math.sin(t / 130 + i * 1.7); g.setAttribute('transform', `translate(${cx} ${cy}) scale(${k.toFixed(3)}) rotate(${(Math.sin(t / 400 + i) * 12).toFixed(1)}) translate(${-cx} ${-cy})`); });
    if (face === 'fete') faces.fete.querySelectorAll('.bx-confetti rect').forEach((r, i) => { const y = 80 + ((t / (9 + (i % 5)) + i * 29) % 150); r.setAttribute('y', y.toFixed(1)); r.setAttribute('transform', `rotate(${((t / 4 + i * 40) % 360).toFixed(0)} ${r.getAttribute('x')} ${y.toFixed(1)})`); });
    if (face === 'rire' && !speaking) { const k = 1 + 0.12 * Math.abs(Math.sin(t / 95)); faces.rire.querySelector('.bx-laugh').setAttribute('transform', `translate(200 174) scale(1 ${k.toFixed(3)}) translate(-200 -174)`); }
    if (face === 'etourdi') faces.etourdi.querySelectorAll('.bx-spiral').forEach((g, i) => { const [cx, cy] = g.dataset.c.split(' '); g.setAttribute('transform', `rotate(${((t / 4) * (i ? -1 : 1)) % 360} ${cx} ${cy})`); });
    // ── Lot « états, visages, danses » : petits détails animés des nouveaux visages ──
    if (face === 'reflechit') faces.reflechit.querySelectorAll('.bx-dot').forEach((c, i) => c.setAttribute('opacity', still ? '1' : (0.2 + 0.8 * Math.max(0, Math.sin(t / 240 - i * 1.1))).toFixed(2)));
    if (face === 'micro') faces.micro.querySelectorAll('.bx-wave').forEach((p, i) => p.setAttribute('opacity', still ? '.7' : (0.15 + 0.85 * Math.max(0, Math.sin(t / 150 + (i % 2) * 1.5))).toFixed(2)));
    if (face === 'dodo') {
      const r = still ? 9 : 5 + 10 * (0.5 - 0.5 * Math.cos(t / 1100)), bub = faces.dodo.querySelector('.bx-bubble');
      bub.setAttribute('r', r.toFixed(1)); bub.setAttribute('cx', (205 + r).toFixed(1)); bub.setAttribute('cy', (193 - r * 0.35).toFixed(1));
      faces.dodo.querySelectorAll('.bx-zz').forEach((z, i) => { const p = still ? 0.5 : (t / 2800 + i / 3) % 1; z.setAttribute('transform', `translate(${(4 * p).toFixed(1)} ${(-9 * p).toFixed(1)})`); z.setAttribute('opacity', Math.sin(Math.PI * p).toFixed(2)); });
    }
    if (face === 'essouffle') {
      if (!speaking) G.puff.setAttribute('height', (15 + 9 * Math.abs(Math.sin(t / 170))).toFixed(1));
      faces.essouffle.querySelectorAll('.bx-sweat').forEach((d, i) => { const p = still ? 0 : (t / 900 + i * 0.5) % 1; d.setAttribute('transform', `translate(0 ${(16 * p).toFixed(1)})`); d.setAttribute('opacity', (0.9 * (1 - p)).toFixed(2)); });
    }
    if (face === 'atchoum' && !still) faces.atchoum.querySelector('.bx-burst').setAttribute('opacity', (0.4 + 0.6 * Math.abs(Math.sin(t / 40))).toFixed(2));
    if (face === 'sifflote') faces.sifflote.querySelectorAll('.bx-fnote').forEach(g => { const p = still ? 0.4 : (t / 1700 + +g.dataset.o) % 1; g.setAttribute('transform', `translate(${(-16 * p).toFixed(1)} ${(-30 * p).toFixed(1)})`); g.setAttribute('opacity', Math.sin(Math.PI * p).toFixed(2)); });
    if (face === 'miam' && !still) faces.miam.querySelector('.bx-twinkle').setAttribute('opacity', (0.35 + 0.65 * Math.abs(Math.sin(t / 260))).toFixed(2));
    if (face === 'pleure' && !still) faces.pleure.querySelectorAll('.bx-tear').forEach(l => { l.style.strokeDashoffset = (-((t / 24) % 19)).toFixed(1); });
    if (face === 'rage' && !still) faces.rage.querySelector('.bx-vein').setAttribute('transform', `translate(284 104) scale(${(1 + 0.18 * Math.abs(Math.sin(t / 110))).toFixed(3)}) translate(-284 -104)`);
    if (face === 'rock' && !still) { const o = (0.35 + 0.65 * hit(((beatPos() % 1) + 1) % 1)).toFixed(2); faces.rock.querySelectorAll('.bx-bolt').forEach(p => p.setAttribute('opacity', o)); }
    if (face === 'telecharge') {
      const p = still ? 0.6 : (t / 2200) % 1;
      faces.telecharge.querySelector('.bx-dlbar').setAttribute('width', (6 + 106 * p).toFixed(1));
      faces.telecharge.querySelector('.bx-dlarrow').setAttribute('transform', `translate(0 ${still ? 0 : (5 * Math.sin(t / 190)).toFixed(1)})`);
    }
    // égaliseur : 9 barres tirées du spectre (56 bandes regroupées), avec un coup sur le beat
    if (face === 'eq') {
      const bands = (typeof audioData !== 'undefined' && audioData && audioData.bands) || [];
      const bh = hit(((beatPos() % 1) + 1) % 1);
      faces.eq.querySelectorAll('.bx-eqbar').forEach((r, i) => {
        let v = 0; const a = Math.floor(i * 56 / 9), z = Math.floor((i + 1) * 56 / 9);
        for (let j = a; j < z; j++) v = Math.max(v, bands[j] || 0);
        if (!bands.length) v = 0.3 + 0.3 * Math.abs(Math.sin(t / 200 + i));
        const hgt = clamp(10 + v * 110 + bh * 14 * (i < 3 ? 1 : 0.4), 8, 128);
        r.setAttribute('y', (222 - hgt).toFixed(1)); r.setAttribute('height', hgt.toFixed(1));
      });
    }
    // chante : la bouche s'ouvre sur chaque beat, la note flotte
    if (face === 'chante' && !speaking) {
      const kv = typeof window.karaokeVoice === 'function' ? window.karaokeVoice(performance.now()) : null;
      // la bouche suit les mots chantés ; sans mots minutés, elle s'ouvre sur le beat
      const k = kv ? (kv.singing ? 0.15 + 0.85 * kv.open : 0.05) : still ? 0.4 : Math.exp(-(n - lastBeat) / 160);
      G.sing.setAttribute('ry', (5 + 10 * k).toFixed(1));
      G.note.setAttribute('transform', `translate(0 ${(Math.sin(t / 300) * 5).toFixed(1)})`);
    }
    // chaud : il halète, la vapeur monte
    G.steam.setAttribute('display', face === 'chaud' || face === 'rage' ? 'inline' : 'none');
    if (face === 'chaud' || face === 'rage') {
      if (face === 'chaud' && !speaking) G.pant.setAttribute('height', (14 + 6 * Math.abs(Math.sin(t / 180))).toFixed(1));
      G.steam.setAttribute('transform', `translate(0 ${(-((t / 40) % 14)).toFixed(1)})`);
      G.steam.setAttribute('opacity', (0.55 - ((t / 40) % 14) / 30).toFixed(2));
    }
    // hors ligne : l'image saute
    if (face === 'glitch' && !still) {
      if (Math.random() < .08) glitchX = (Math.random() - .5) * 10; else glitchX *= .7;
      faces.glitch.setAttribute('transform', `translate(${glitchX.toFixed(1)} 0)`);
    }
  }
  window.addEventListener('pointermove', e => { mouseX = e.clientX; mouseY = e.clientY; }, { passive: true });
  function glance(el, ms) {
    const r = el.getBoundingClientRect(); if (!r.width && !r.height) return;
    const cx = pos.x + W * 210 / 420, cy = pos.y + H * 185 / 540;
    glanceX = clamp((r.left + r.width / 2 - cx) / 300, -1, 1); glanceY = clamp((r.top + r.height / 2 - cy) / 300, -1, 1);
    glanceHd = glanceX * 6; glanceUntil = now() + (ms || 1600);
  }
  // Bulle de texte au-dessus de sa tête
  const bulle = document.createElement('div'); bulle.id = 'phospho-bulle'; bulle.setAttribute('role', 'status'); bulle.setAttribute('aria-live', 'polite');
  document.body.appendChild(bulle);
  let bulleTimer = null, bulleVoiceId = null, bulleLyricId = null;
  function placeBulle() { const { x, y, w } = ccOn() ? cc.saved : { x: pos.x, y: pos.y, w: W }, bw = bulle.offsetWidth || 120, bh = bulle.offsetHeight || 36; bulle.style.left = clamp(x + w * 0.32, 8, innerWidth - bw - 8) + 'px'; bulle.style.top = clamp(y - bh - 8, 8, innerHeight - bh - 8) + 'px'; }
  function hideBulle() {
    clearTimeout(bulleTimer);
    bulleVoiceId = null;
    bulleLyricId = null;
    bulle.classList.remove('on');
  }
  function say(text, ms, label, voiceId = null, lyricId = null) {
    if (root.hidden || (!lyricId && root.classList.contains('lyr'))
        || (bulleVoiceId && !voiceId) || (bulleLyricId && !lyricId && !voiceId)) return;
    if ((!voiceId && !lyricId) || bulleVoiceId !== voiceId || bulleLyricId !== lyricId) {
      bulle.textContent = text;
      if (label) {
        const header = document.createElement('span');
        header.className = 'bulle-label';
        header.textContent = label;
        bulle.prepend(header);
      }
      placeBulle(); bulle.classList.add('on');
    }
    bulleVoiceId = voiceId;
    bulleLyricId = lyricId;
    clearTimeout(bulleTimer); bulleTimer = setTimeout(hideBulle, ms || 3000);
  }
  window.addEventListener('phospho-saved-lyric', ({detail: lyric}) => {
    if (!lyric || visiting || root.hidden) {
      if (bulleLyricId) hideBulle();
      return;
    }
    say(lyric.text, 500, null, null, lyric.id);
  });
  setInterval(() => { if (bulle.classList.contains('on')) placeBulle(); }, 200);

