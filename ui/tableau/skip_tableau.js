/* Skip sur le dashboard, panneau 05 (17 décembre, demande de Hedi) : la colonne du boîtier coupée en deux.
   Les mêmes images que dans la chambre (GET /skip/corps.webp, tete.webp) et les mêmes calculs, pris dans
   window.chambre.skip (skipCalcul, ui/chambre/skip.js) : changer son éclairage là-bas le change ici aussi.
   Cinq toiles l'une sur l'autre : auréole, métal, halo, lumières, yeux. Ensuite seules l'opacité et un petit
   transform (il respire) bougent, sauf la tête quand il la tourne et l'auréole quand le morceau avance.
   Il suit Phospho des yeux sur le dashboard, te regarde si tu passes la souris sur lui, son cœur bat avec les basses,
   son auréole fait un tour par morceau, coup de noir avant un drop. Clic : morceau suivant.
   Windows Defender (SSE « skip_garde ») : son état est écrit en bas, couleur d'alerte en cas de menace, et un clic
   ouvre alors Sécurité Windows. Arrêté quand le dashboard n'est pas à l'écran.
   Test : node --test test_phosphor_skip_tableau.cjs */
(function () {
  const panneau = document.getElementById('skip-panneau');
  if (!panneau) return;
  const corps = panneau.querySelector('.sk-corps'), souffle = panneau.querySelector('.sk-souffle'), prise = panneau.querySelector('.sk-prise'), mot = panneau.querySelector('.sk-etat span');
  const [cAur, cMetal, cHalo, cLum, cYeux] = souffle.querySelectorAll('canvas');
  const fixe = matchMedia('(prefers-reduced-motion: reduce)');
  const MOTS = { calme: 'Calme', analyse: 'Inspecte', menace: 'Menace', garde: 'Protection coupée' };
  // De face, sa tête n'est pas tournée à 0° : les images sont prises depuis l'œil de la chambre, à sa gauche. FACE, BAISSE : te regarder.
  const FACE = -30, BAISSE = .04, LOIN = 600, FEU = .1;
  const borne = (v, a, b) => Math.max(a, Math.min(b, v));
  // ── Calculs (testés) ──
  // Un point de l'écran → où tourner la tête [colonne, rang]. dx, dy : depuis sa tête, en points de l'écran (dy vers le bas).
  function vise(S, dx, dy) {
    const tour = FACE + Math.atan2(dx, LOIN) * 180 / Math.PI, baisse = BAISSE + Math.atan2(dy, Math.hypot(dx, LOIN));
    return [borne((tour - S.y0) / S.pasY, 0, S.cols - 1), borne((baisse - S.p0) / S.pasP, 0, S.rangs - 1)];
  }
  // Son arc de lumière : les points de l'anneau, de « de » à « a » (0 à 1), un peu au-delà de l'anneau (pour découper)
  function arc(S, de, a, marge) {
    const A = { x: 128.2, y: 124.9, rx: 88.02, ry: 78.2 }, o = [], n = Math.max(2, Math.ceil((a - de) * 72));
    for (let i = 0; i <= n; i++) { const t = (de + (a - de) * i / n) * 2 * Math.PI; o.push([A.x + A.rx * Math.sin(t) * marge, A.y - A.ry * Math.cos(t) * marge]); }
    return { x: A.x, y: A.y, points: o };
  }
  const part = (pos, duree) => duree > 0 ? borne(pos / duree, 0, 1) : 0;
  window.skipTableau = { calcul: { vise, arc, part } };

  let K = null, S = null, pl = null, T = [0, 1, 0], metal = null, lum = null, aur = null, charge = false, essaiA = 0;
  let cle = '', ici = [12, 1], pasA = 0, cran = -1, raf = 0, avant = 0, env = 0, repos = 1, son = 0, phase = 0, vu = '';
  let oeil = false, toiFin = 0, prochain = 0, cligne = 0, clicA = 0, lu = { pos: -1, t: 0 }, struct = { d: null, t: 0 }, eteint = false;
  let garde = { etat: 'calme', n: -1 };

  // ── Images ──
  async function planche(nom) {
    const r = await fetch('/skip/' + nom + '.webp');
    if (!r.ok) throw new Error('skip ' + nom + ' : ' + r.status);
    const im = await createImageBitmap(await r.blob()), cv = document.createElement('canvas');
    cv.width = im.width; cv.height = im.height;
    const cx = cv.getContext('2d', { willReadFrequently: true });
    cx.drawImage(im, 0, 0); im.close();
    const d = cx.getImageData(0, 0, cv.width, cv.height).data, g = new Uint8Array(cv.width * cv.height);
    for (let i = 0; i < g.length; i++) g[i] = d[i * 4 + 1];
    return { l: cv.width, g };
  }
  const bout = (p, x, y, l, h) => { const o = new Uint8Array(l * h); for (let j = 0; j < h; j++) o.set(p.g.subarray((y + j) * p.l + x, (y + j) * p.l + x + l), j * l); return o; };
  const toile = (b, f) => { const cv = document.createElement('canvas'); cv.width = b.l; cv.height = b.h; const cx = cv.getContext('2d'), im = cx.createImageData(b.l, b.h); f(im.data); cx.putImageData(im, 0, 0); return cv; };
  async function charger() {
    K = window.chambre && window.chambre.skip;
    if (!K || !K.SKIP || charge) return;
    charge = true;
    try {
      const [c, t] = await Promise.all([planche('corps'), planche('tete')]), P = K.SKIP, o = { corps: {}, aur: {}, tetes: [], yeux: [] };
      P.couches.forEach((k, n) => { o.corps[k] = bout(c, 0, n * P.corps.h, P.corps.l, P.corps.h); o.aur[k] = bout(c, P.corps.l, n * P.corps.h, P.aur.l, P.aur.h); });
      for (let j = 0; j < P.rangs; j++) for (let i = 0; i < P.cols; i++) {
        const une = n => bout(t, i * P.tete.l, (n * P.rangs + j) * P.tete.h, P.tete.l, P.tete.h), e = {};
        P.couches.forEach((k, n) => { e[k] = une(n); });
        o.tetes.push(e); o.yeux.push(une(P.couches.length));
      }
      S = P; pl = o; cle = '';
      for (const cv of [cAur, cMetal, cHalo, cLum, cYeux]) { cv.width = P.corps.l; cv.height = P.corps.y + P.corps.h; }
    } catch (_) { essaiA = performance.now() + 30000; }              // serveur pas prêt : on réessaie plus tard
    charge = false;
  }
  function tete() {
    const n = ici[1] * S.cols + ici[0], B = S.tete, c = pl.tetes[n];
    const refaire = (cv, fond, dessus) => {
      const cx = cv.getContext('2d');
      cx.clearRect(B.x, B.y, B.l, B.h); cx.save(); cx.beginPath(); cx.rect(B.x, B.y, B.l, B.h); cx.clip();
      cx.drawImage(fond, S.corps.x, S.corps.y); cx.drawImage(dessus, B.x, B.y); cx.restore();
    };
    refaire(cMetal, metal, toile(B, d => K.peindre(c, T, FEU, d, B)));
    refaire(cLum, lum, toile(B, d => K.lumiere(c.lum, T, d)));
    const y = toile(B, d => K.lumiere(pl.yeux[n], T, d)), cx = cYeux.getContext('2d');
    cx.clearRect(0, 0, cYeux.width, cYeux.height);
    cx.filter = 'blur(6px)'; cx.drawImage(y, B.x, B.y); cx.drawImage(y, B.x, B.y); cx.filter = 'none'; cx.drawImage(y, B.x, B.y);
  }
  function colorier() {
    T = K.teinte(getComputedStyle(document.body).getPropertyValue(alerte() ? '--amb' : '--grn'));
    metal = toile(S.corps, d => K.peindre(pl.corps, T, FEU, d, S.corps)); lum = toile(S.corps, d => K.lumiere(pl.corps.lum, T, d));
    aur = [toile(S.aur, d => K.peindre(pl.aur, T, 1.2, d)), toile(S.aur, d => K.lumiere(pl.aur.lum, T, d))];
    for (const [cv, fond] of [[cMetal, metal], [cLum, lum]]) { const cx = cv.getContext('2d'); cx.clearRect(0, 0, cv.width, cv.height); cx.drawImage(fond, S.corps.x, S.corps.y); }
    const hx = cHalo.getContext('2d');
    hx.clearRect(0, 0, cHalo.width, cHalo.height); hx.globalCompositeOperation = 'lighter';
    for (const [flou, force] of [[6, .7], [24, 1]]) { hx.filter = `blur(${flou}px)`; hx.globalAlpha = force; hx.drawImage(lum, S.corps.x, S.corps.y); }
    hx.filter = 'none'; hx.globalAlpha = 1; hx.globalCompositeOperation = 'source-over';
    tete(); cran = -1;
    corps.classList.add('sk-la');
  }
  function aureole(p) {
    const cx = cAur.getContext('2d'), B = S.aur;
    cx.clearRect(0, 0, cAur.width, cAur.height);
    cx.save(); cx.translate(B.x, B.y);
    cx.drawImage(aur[0], 0, 0); cx.globalAlpha = .13; cx.drawImage(aur[1], 0, 0); cx.globalAlpha = 1;
    if (p > 0) {
      const a = arc(S, 0, p, 1.4);
      cx.save(); cx.beginPath(); cx.moveTo(a.x, a.y); a.points.forEach(q => cx.lineTo(q[0], q[1])); cx.closePath(); cx.clip();
      cx.drawImage(aur[1], 0, 0); cx.restore();
      if (p < 1) {
        const [x, y] = arc(S, 0, p, 1).points.pop(), g = cx.createRadialGradient(x, y, 0, x, y, 9), c = T.map(v => Math.round(255 * v ** (1 / 2.2))).join(',');
        g.addColorStop(0, '#fff'); g.addColorStop(.28, `rgba(${c},.95)`); g.addColorStop(1, `rgba(${c},0)`);
        cx.fillStyle = g; cx.fillRect(x - 9, y - 9, 18, 18);
      }
    }
    cx.restore();
  }

  // ── Ce qui se passe ──
  const alerte = () => garde.etat === 'menace' || garde.etat === 'garde';
  function lecture(now) {
    let s = null; try { s = state; } catch (_) {}
    const joue = !!s && !!s.track && (s.music_on === true || (s.music_on == null && !!s.playing)), pos = Number(s && s.position) || 0;
    if (pos !== lu.pos || !joue) lu = { pos, t: now };               // la position n'arrive que par moments : on la prolonge, sauf en pause
    return { joue, part: s && s.track ? part(pos + (now - lu.t) / 1000, Number(s.duration) || 0) : 0 };
  }
  // Le dashboard est-il devant ? Pas derrière la chambre, la ville, Valorant...
  function visible() {
    if (document.hidden) return false;
    const r = panneau.getBoundingClientRect();
    if (!r.width || r.bottom < 0 || r.top > innerHeight) return false;
    return !/(^|\s)(chambre-open|labo-open|ville-open|dressing-open|valo-show|ry-ici)(\s|$)/.test(document.body.className);
  }
  function cible(now) {
    const toi = vise(S, 0, 0);
    if (alerte() || oeil || now < toiFin) return toi;
    if (garde.etat === 'analyse' && !fixe.matches) return [(S.cols - 1) * (.5 - .5 * Math.cos(now / 6800 * 2 * Math.PI)), 1.2];
    if (now > prochain) { if (prochain) toiFin = now + 2200 + Math.random() * 2600; prochain = now + 15000 + Math.random() * 30000; }
    const p = document.getElementById('bonhomme'), r = p && !p.hidden && p.getBoundingClientRect();
    if (!r || !r.width) return toi;
    const c = corps.getBoundingClientRect();
    return vise(S, (r.left + r.right - c.left - c.right) / 2, r.top + r.height * .35 - (c.top + c.height * .17));
  }
  function image(now) {
    raf = requestAnimationFrame(image);
    const dt = avant ? Math.min(.2, (now - avant) / 1000) : 0, calme = fixe.matches;
    avant = now;
    let niveau = 0; try { niveau = borne(Number(state.level_peak ?? state.level) || 0, 0, 1); } catch (_) {}
    env += (niveau - env) * (1 - Math.exp(-dt / (niveau > env ? .008 : .075)));
    if (niveau > .03) son = now;
    const silence = calme || now - son > 1000;
    repos += ((silence ? 1 : 0) - repos) * (1 - Math.exp(-dt / (silence ? .6 : .05)));
    const noir = !calme && garde.etat === 'calme' && K.coupure(struct.d, (now - struct.t) / 1000);
    if (noir !== eteint) { eteint = noir; corps.classList.toggle('sk-eteint', noir); }
    if (!noir && now - pasA > 48) {
      pasA = now;
      const la = cible(now), neuf = calme ? la.map(Math.round) : K.pas(ici, la);
      if (neuf[0] !== ici[0] || neuf[1] !== ici[1]) { ici = neuf; tete(); }
    }
    phase = (phase + dt * (garde.etat === 'menace' ? 112 : 58) / 60) % 1;
    const bat = .7 + .3 * K.bat(phase), coeur = noir ? 0 : calme ? .8 : alerte() ? .5 + .5 * K.bat(phase) : repos * bat + (1 - repos) * (.5 + .5 * env);
    if (now > cligne + 130) { cligne = 0; if (!calme && !noir && !alerte() && Math.random() < dt / 5) cligne = now; }
    const cleVu = coeur.toFixed(2) + (cligne ? 'f' : 'o');
    if (cleVu !== vu) { vu = cleVu; cLum.style.opacity = coeur.toFixed(2); cHalo.style.opacity = (coeur * .5).toFixed(2); cYeux.style.opacity = cligne ? 0 : 1; }
    if (!calme && !noir) souffle.style.transform = `scale(1,${(1 + .0035 * Math.sin(now / 1000 * 1.5)).toFixed(4)})`;   // il respire, les pieds posés
  }
  // Quatre fois par seconde : images, couleur, auréole ; et l'animation seulement quand on le voit
  function tour() {
    const now = performance.now(), ici_ = visible();
    if (!ici_) { if (raf) { cancelAnimationFrame(raf); raf = 0; avant = 0; } return; }
    if (!pl) { if (now > essaiA) charger(); return; }
    const c = (document.body.classList.contains('valo') ? 'valo' : document.body.dataset.couleur || 'vert') + (alerte() ? ' alerte' : '');
    if (c !== cle) { cle = c; colorier(); }
    const p = alerte() ? 1 : lecture(now).part, n = Math.round(p * 360);
    if (n !== cran) { cran = n; aureole(p); }
    if (!raf) raf = requestAnimationFrame(image);
  }
  function surGarde(d) {
    if (!d || !MOTS[d.etat] || (d.n === garde.n && d.etat === garde.etat)) return;
    if (d.etat === 'calme' && garde.etat !== 'calme') toiFin = performance.now() + 2600;
    garde = { etat: d.etat, n: d.n };
    mot.textContent = MOTS[d.etat];
    panneau.classList.toggle('sk-alerte', alerte());
    prise.setAttribute('aria-label', alerte() ? 'Skip : ouvrir Sécurité Windows' : 'Skip : passer au morceau suivant');
    prise.title = alerte() ? 'Ouvrir Sécurité Windows' : 'Clic : morceau suivant';
  }
  const envoyer = url => fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' }).catch(() => {});
  prise.addEventListener('click', () => {
    const now = performance.now();
    toiFin = now + 2400; cligne = now;
    if (now - clicA < 900) return;
    if (alerte()) { clicA = now; envoyer('/api/skip/garde/vu'); }
    else if (lecture(now).joue) { clicA = now; envoyer('/api/skip/suivant'); }
  });
  prise.addEventListener('pointerenter', () => { oeil = true; });
  prise.addEventListener('pointerleave', () => { oeil = false; });
  window.addEventListener('boxscreen:structure', e => { const d = e.detail; struct = { d: d && d.ok ? d : null, t: performance.now() }; });
  window.addEventListener('boxscreen:skip_dit', () => { toiFin = performance.now() + 6000; });
  window.addEventListener('boxscreen:skip_garde', e => surGarde(e.detail));
  async function lireGarde() {
    if (document.hidden) return;
    try { const r = await fetch('/api/skip/garde', { cache: 'no-store' }); if (r.ok) surGarde(await r.json()); } catch (_) {}
  }
  lireGarde(); setInterval(lireGarde, 20000);
  setInterval(tour, 250);
})();
