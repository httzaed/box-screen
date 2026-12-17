  // ── Position, glisser-déposer, mémorisée ──
  // Taille : molette au-dessus de lui (60 à 360 px de large), double-clic pour revenir à 120 px
  let W = 120, H = 154;
  let largeurMin = 60, horsCadre = false;                                          // le cache-cache (cachecache.js) : plus petit, ou à moitié hors de l'écran
  function setSize(w, keepFeet) {
    w = Math.round(Math.max(largeurMin, Math.min(360, w)));
    const oldW = W, oldH = H;
    W = w; H = Math.round(w * 540 / 420);
    root.style.width = W + 'px'; root.style.height = H + 'px';
    if (keepFeet && pos) { pos.x += (oldW - W) / 2; pos.y += oldH - H; place(); }
  }
  try { const s = +localStorage.getItem('bonhomme-size'); if (s) setSize(s); } catch (e) {}
  const saveSize = () => { try { localStorage.setItem('bonhomme-size', String(W)); localStorage.setItem('bonhomme-pos', JSON.stringify({ x: Math.round(pos.x), y: Math.round(pos.y) })); } catch (e) {} };
  let pos = null;
  try { pos = JSON.parse(localStorage.getItem('bonhomme-pos') || 'null'); } catch (e) {}
  if (!pos || typeof pos.x !== 'number') pos = { x: innerWidth - W - 28, y: innerHeight - H - 20 };
  function place() {
    if (!horsCadre) {
      pos.x = Math.max(0, Math.min(innerWidth - W, pos.x));
      pos.y = Math.max(0, Math.min(innerHeight - H, pos.y));
    }
    root.style.transform = `translate(${Math.round(pos.x)}px, ${Math.round(pos.y)}px)`;
  }
  place();
  window.addEventListener('resize', place);
  root.addEventListener('wheel', e => {
    e.preventDefault();
    if (root.classList.contains('lyr') || litDort() || cacheOn() || ccOn()) return;          // au lit, ou caché derrière Skip : sa taille vient de là
    setSize(W * (e.deltaY < 0 ? 1.1 : 1 / 1.1), true);
    saveSize();
  }, { passive: false });
  root.addEventListener('dblclick', () => { if (!root.classList.contains('lyr') && !litDort() && !cacheOn() && !ccOn()) { setSize(120, true); saveSize(); } });
  root.addEventListener('contextmenu', e => {
    e.preventDefault();
    if (root.classList.contains('lyr')) return;
    const m = hoodMode();
    hoodPref[m] = hoodPref[m] === 'up' ? 'down' : 'up';
    try { localStorage.setItem('bonhomme-hood', JSON.stringify(hoodPref)); } catch (err) {}
    setHood(); sfx('capuche');
    window.dispatchEvent(new Event('phospho:hood'));                     // le boîtier reprend la capuche choisie
    vel.hd += 4; lastActivity = now();
  });

  // Chatouilles : le curseur qui gigote sur lui (6 allers-retours en une seconde, sans cliquer) le fait rire
  const tk = { x: null, dir: 0, flips: [], last: 0 };
  root.addEventListener('pointermove', e => {
    if (start || dragging || root.classList.contains('lyr') || litDort() || ccOn()) return;
    const n = now();
    if (tk.x === null) { tk.x = e.clientX; return; }
    const dx = e.clientX - tk.x;
    if (Math.abs(dx) < 3) return;
    const d = Math.sign(dx);
    if (tk.dir && d !== tk.dir) tk.flips.push(n);
    tk.dir = d; tk.x = e.clientX;
    tk.flips = tk.flips.filter(x => n - x < 1100);
    if (tk.flips.length >= 6 && n - tk.last > 6000 && !musicOn() && !(inRound && document.body.classList.contains('valo'))) {
      tk.last = n; tk.flips = [];
      chain([['rire', 'rire', 2200, 'rire'], ['langue', seatPose(), 1000, null]], 5);
      trustAdd(0.5);
    }
  });
  root.addEventListener('pointerleave', () => { tk.x = null; tk.dir = 0; tk.flips = []; });
  // Le curseur lui tourne autour : au bout de 2 tours et demi dans le même sens, il a le tournis
  const orb = { a: null, sum: 0, at: 0 };
  window.addEventListener('pointermove', e => {
    if (pos === null || dragging || lyr.on || root.hidden || ccOn()) return;
    const cx = pos.x + W * 0.5, cy = pos.y + H * 0.34, dx = e.clientX - cx, dy = e.clientY - cy, d = Math.hypot(dx, dy), n = now();
    if (d < W * 0.4 || d > Math.max(280, W * 2.4)) { orb.a = null; orb.sum = 0; return; }
    const a = Math.atan2(dy, dx);
    if (orb.a !== null && n - orb.at < 300) {
      let da = a - orb.a; if (da > Math.PI) da -= 2 * Math.PI; if (da < -Math.PI) da += 2 * Math.PI;
      orb.sum = (orb.sum && Math.sign(da) !== Math.sign(orb.sum) ? 0 : orb.sum) + da;
    } else orb.sum = 0;
    orb.a = a; orb.at = n;
    if (Math.abs(orb.sum) > 5 * Math.PI) {
      orb.sum = 0;
      if (!musicOn() && !(inRound && document.body.classList.contains('valo')) && (!reaction || n > reaction.until)) react('etourdi', 'etourdi', 2600, 2, true);
    }
  }, { passive: true });

  let start = null, lastPet = 0;
  root.addEventListener('pointerdown', e => {
    if (e.button !== 0 || root.classList.contains('lyr')) return;
    if (ccOn()) { e.preventDefault(); ccTrouve(); return; }                        // caché (cachecache.js) : tu l'as trouvé
    // Il dort (lit.js) : pas de glisser, un clic le réveille
    if (litDort()) { start = { px: e.clientX, py: e.clientY, x: pos.x, y: pos.y, moved: false, lx: e.clientX, dort: true }; e.preventDefault(); return; }
    start = { px: e.clientX, py: e.clientY, x: pos.x, y: pos.y, moved: false, lx: e.clientX };
    root.setPointerCapture(e.pointerId);
    e.preventDefault();
  });
  root.addEventListener('pointermove', e => {
    if (!start || start.dort) return;
    const dx = e.clientX - start.px, dy = e.clientY - start.py;
    if (!start.moved && Math.hypot(dx, dy) < 4) return;
    if (!start.moved) { start.moved = true; dragging = true; root.classList.add('drag'); }
    dragVx = Math.max(-30, Math.min(30, dragVx * 0.5 + (e.clientX - start.lx) * 0.8));
    shake = shake * 0.97 + Math.abs(e.clientX - start.lx);
    start.lx = e.clientX;
    pos.x = start.x + dx; pos.y = start.y + dy; place();
  });
  // En pleine conversation (il écoute, réfléchit ou parle), ou quand il parle tout seul (briefing, ménage, radio),
  // un clic l'arrête. Le serveur décide : l'état lu par la page a jusqu'à 1,25 s de retard.
  async function couperConversation() {
    let quoi;
    try {
      const r = await fetch('/api/voice/couper', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
      quoi = r.ok && (await r.json()).ok;           // true : une conversation ; 'annonce' : il parlait tout seul
      if (!quoi) return false;
    } catch (err) { return false; }
    voiceLevels = null; voicePhase = '';
    if (bulleVoiceId || quoi === 'annonce') hideBulle();
    document.getElementById('voice-indicator').hidden = true;
    react('content', 'hoche', 1200, 5, true);       // un hochement de tête : « ok, j'arrête »
    return true;
  }
  async function release(e) {
    if (!start) return;
    const moved = start.moved, dort = start.dort; start = null;
    if (dort) { if (e.type === 'pointerup' && !(await couperConversation())) litClic(); return; }   // tu le réveilles (lit.js)
    dragging = false; root.classList.remove('drag');
    try { root.releasePointerCapture(e.pointerId); } catch (err) {}
    if (moved) {
      try { localStorage.setItem('bonhomme-pos', JSON.stringify({ x: Math.round(pos.x), y: Math.round(pos.y) })); } catch (err) {}
      vel.y = 6;                                   // petit rebond à l'atterrissage
      if (shake > 90) react('etourdi', 'etourdi', 2600, 5);                                   // secoué trop fort
      else react('content', 'repos', 1400, 5);
      shake = 0;
    } else {
      if (e.type !== 'pointerup') return;
      if (await couperConversation()) return;
      if (likeId && !likingReply) {
        const id = likingReply = likeId;
        try {
          const result = await petAction('like', {id});
          if (result.ok) {
            react('clin', 'hoche', 1300, 5, true);
            return;
          }
        } catch {}
        finally {
          if (likeId === id) likeId = null;
          likingReply = null;
        }
      }
      const n = now(); clicks = clicks.filter(c => n - c < 1200); clicks.push(n);
      if (clicks.length >= 3) { clicks = []; react('etourdi', 'etourdi', 2600, 5); }         // trop de clics : la tête lui tourne
      else if (trust < 30 && Math.random() < 0.5) { blushUntil = now() + 1800; react('gene', 'gene', 1800, 5); }   // encore timide : il rougit
      else if (Math.random() < 0.3) react('clin', 'salut', 1800, 5);                         // clin d'œil
      else react('content', 'salut', 2600, 5);                                               // coucou
      if (now() - lastPet > 20000) { lastPet = now(); trustAdd(1); postMood('caresse'); }
    }
  }
  root.addEventListener('pointerup', release);
  root.addEventListener('pointercancel', release);

