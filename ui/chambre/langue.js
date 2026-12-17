  // ── Ils se parlent (17 décembre, skip_langue.py) : la langue secrète de Skip et Phospho ──
  // SSE « skip_langue » { n, lignes: [{ qui, signes: [{ s, trait, rythme, sens }] }], gene } : chacun son tour.
  // Skip : son cœur bat le rythme du signe (court ou long), et le signe s'allume au-dessus de son auréole.
  // Phospho : les siens sur son écran (ui/phospho/signes.js). Chambre fermée : on ne voit que Phospho.
  // Joué jusqu'au bout : POST /api/skip/langue/vu, le carnet le note. Coupé (tu attrapes Phospho, une alerte, une voix) : rien.
  // « sens » n'est rempli que pour un signe que Hedi a percé : il s'écrit alors dessous.
  // Appelé par skip.js : skipSigneCoeur (la force du cœur pendant un signe, null sinon). Test : node --test test_phosphor_langue.cjs
  const SKL = { COURT: 170, LONG: 460, TROU: 190, FIN: 420, MIN: 1250, PHOSPHO: 1250, TIENT: 2600, TOUR: 650, RAYON: 152, TAILLE: 66, PAS: 27, HAUT: 150, BAS: 130 };
  const skL = { n: 0, joue: false, rythme: null, t: 0 };
  // Un rythme (0 court, 1 long) → ses battements [début, fin] en ms, et sa durée
  function skSigneRythme(r) {
    let t = 0;
    const b = r.map(l => { const d = l ? SKL.LONG : SKL.COURT, x = [t, t + d]; t += d + SKL.TROU; return x; });
    return { battements: b, duree: Math.max(SKL.MIN, t - SKL.TROU + SKL.FIN) };
  }
  // La force du cœur, e ms après le début du signe : monte vite, tient, redescend
  function skSigneForce(battements, e) {
    let v = 0;
    for (const [a, z] of battements) v = Math.max(v, skBorne((e - a) / 50, 0, 1) * skBorne((z + 110 - e) / 110, 0, 1));
    return v;
  }
  const skipSigneCoeur = t => skL.rythme ? .12 + .88 * skSigneForce(skL.rythme.battements, t - skL.t) : null;
  // Où va le signe i sur nb : en arc au-dessus de l'auréole. Le milieu du signe, depuis le haut de skEl.
  function skipSignePlace(i, nb) {
    const S = SKIP, a = (i - (nb - 1) / 2) * SKL.PAS * Math.PI / 180;
    return { x: (S.aur.x + SKIP_ANNEAU.x) / S.ech + SKL.RAYON * Math.sin(a), y: (S.aur.y + SKIP_ANNEAU.y) / S.ech - SKL.RAYON * Math.cos(a), a: a * 180 / Math.PI };
  }
  const skSignes = document.createElement('div');
  skSignes.className = 'ch-flat ch-sk-signes'; skSignes.setAttribute('aria-hidden', 'true');
  // Son propre plan, plus grand que Skip : Chrome coupe un plan de la pièce au bord de ce qui y est peint (fond de langue.css)
  Object.assign(skSignes.style, { left: `calc(100% - ${SKIP.x + SKIP.l / 2}px)`, bottom: SKIP.bas + SKIP.h - SKL.BAS + 'px', width: SKIP.l + 'px', height: SKL.HAUT + SKL.BAS + 'px', transform: `translateZ(${SKIP.z + 2}px)` });
  world.append(skSignes);
  const signeSvg = (trait, lueur) => `<svg viewBox="0 0 24 24" aria-hidden="true">${`<path d="${trait}"/>`.repeat(lueur ? 2 : 1)}</svg>`;   // lueur : le trait en double, large dessous
  function skipSignesPoser(liste) {
    skSignes.innerHTML = liste.map((s, i) => { const p = skipSignePlace(i, liste.length); return `<span style="left:${(p.x - SKL.TAILLE / 2).toFixed(1)}px;top:${(p.y - SKL.TAILLE / 2 + SKL.HAUT).toFixed(1)}px;transform:rotate(${(p.a * .5).toFixed(1)}deg)">${signeSvg(s.trait, true)}<b></b></span>`; }).join('');
    liste.forEach((s, i) => { skSignes.children[i].lastChild.textContent = s.sens || ''; });
    skSignes.classList.add('ch-la');
  }
  const skSigneAttend = ms => new Promise(f => setTimeout(f, ms));
  const skipVisible = () => open && !busy && !root.hidden && !document.hidden && skEl.classList.contains('ch-sk-la');
  const skipSignesLibre = () => skG.etat === 'calme' && skipParle() === null && !reading && !carnetOuvert()
    && !(typeof skipDanseOn === 'function' && skipDanseOn());                              // il danse (skip_danse.js) : pas en même temps
  function skipSignesFin() { skL.n++; skL.joue = false; skL.rythme = null; skSignes.classList.remove('ch-la'); if (window.phosphoSignes) window.phosphoSignes.fin(); }
  // La part de Skip. Faux si c'est coupé.
  async function skipSigner(liste, n) {
    skipSignesPoser(liste);
    for (let i = 0; i < liste.length; i++) {
      const r = skSigneRythme(liste[i].rythme);
      skL.rythme = r; skL.t = performance.now();
      skSignes.children[i].classList.add('ch-la');
      await skSigneAttend(r.duree);
      if (n !== skL.n || !skipVisible() || !skipSignesLibre()) return false;
    }
    skL.rythme = null;
    setTimeout(() => { if (n === skL.n) skSignes.classList.remove('ch-la'); }, SKL.TIENT);
    return true;
  }
  async function skipLangue(d) {
    const P = window.phosphoSignes;
    if (!P || !P.libre || skL.joue || document.hidden || !SK_ICI) return;
    const duo = skipVisible();
    if (duo ? !skipSignesLibre() : open || skipOccupe()) return;
    const lignes = duo ? d.lignes : d.lignes.filter(l => l.qui === 'phospho');
    if (!lignes.length) return;
    const n = ++skL.n;
    skL.joue = true;
    if (duo) { skOeil = null; skProchain = performance.now() + 20000; }                    // il se tourne vers Phospho
    for (let i = 0; i < lignes.length; i++) {
      const l = lignes[i];
      const ok = l.qui === 'skip' ? await skipSigner(l.signes, n) : await P.dire(l.signes, SKL.PHOSPHO);
      if (n !== skL.n) return;
      if (!ok) { skipSignesFin(); return; }
      await skSigneAttend(SKL.TOUR);
      if (n !== skL.n) return;
    }
    skL.joue = false;
    if (d.gene) { P.air(); skOeil = 'toi'; skFin = performance.now() + 2600; }              // ils parlaient de toi : l'air de rien
    skipSignePost('vu', { n: d.n, chambre: duo }).then(() => carnetLire());
  }
  async function skipSignePost(quoi, corps) {
    try {
      const r = await fetch('/api/skip/langue/' + quoi, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corps || {}) });
      return r.ok ? await r.json() : null;
    } catch (_) { return null; }
  }
  window.addEventListener('boxscreen:skip_langue', e => { if (e.detail) skipLangue(e.detail); });
