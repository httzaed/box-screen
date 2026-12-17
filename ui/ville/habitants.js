// ── Les habitants dans la ville (15 décembre) ── ceux qui sont sortis des tubes du labo (GET /api/habitants, habitants.py) marchent
// sur le trottoir du premier plan, à la taille de Phospho, avec leur silhouette (window.labo.sortie.bonhomme, ui/labo/). Clic : leur fiche.
// Où ils sont ne dépend que de l'heure (lieuDe : il dort, il est ailleurs, ou chez lui) et ce qu'ils font que de l'horloge
// (etatHabitant : un tour de CYCLE secondes, deux endroits à eux puis le point de rencontre du quartier, où ils discutent).
// Une seule toile, redessinée 12 fois par seconde et pendant le défilement, seulement ville ouverte. ville.js l'appelle (placer).
(() => {
  const cv = document.getElementById('vl-gens'), fiche = document.getElementById('vl-fiche'), root = document.getElementById('ville');
  if (!cv || !fiche || !root) return;
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  const LARGE = 640, NB = 8, TOUR = NB * LARGE, SOL = 335, HAUT = 100;     // SOL : la ligne de leurs pieds, HAUT : la hauteur de la toile (pixels du dessin)
  const CYCLE = 75, ETAPES = [0, 26, 50], PAS = 24, FOULEE = 15.8;         // secondes ; PAS : pixels par seconde ; FOULEE : un pas, en pixels
  // Leurs deux endroits, dans leur quartier (pixels, de 0 à 640), et le point de rencontre de chaque quartier
  const ENDROITS = { nour: [325, 455], josette: [140, 90], simone: [540, 235], rosa: [130, 470], bilal: [570, 505], edmond: [315, 225], malik: [385, 235], ines: [565, 300],
    awa: [160, 400], sacha: [500, 80], mimi: [395, 330], tarek: [345, 150] };
  const RENCONTRE = [300, 390, 330, 270, 300, 250, 330, 240], AILLEURS = [[170, 450], [90, 520], [440, 120], [560, 110]];
  const entre = (h, a, b) => (a <= b ? h >= a && h < b : h >= a || h < b);
  // Son quartier à l'heure h (0 à 24), ou null s'il dort
  function lieuDe(f, h) {
    if (f.dort && entre(h, f.dort[0], f.dort[1])) return null;
    const a = (f.ailleurs || []).find(x => entre(h, x.de, x.a));
    return a ? a.quartier : f.quartier;
  }
  // Ce qu'il fait à l'instant T (secondes) dans le quartier q. avec : les id de ceux qui sont là aussi, dans l'ordre. Rend { x, pose }.
  function etatHabitant(f, T, q, avec) {
    const t = ((T % CYCLE) + CYCLE) % CYCLE, e = t >= ETAPES[2] ? 2 : t >= ETAPES[1] ? 1 : 0, rang = Math.max(0, avec.indexOf(f.id)), n = avec.length;
    const chezLui = q === f.quartier && ENDROITS[f.id], [a, b] = chezLui || AILLEURS[rang % AILLEURS.length];
    const ronde = RENCONTRE[q] + (n > 1 ? (rang - (n - 1) / 2) * 46 : 0), lieux = [a, b, ronde], de = lieux[(e + 2) % 3], vers = lieux[e];
    const dt = t - ETAPES[e], d = dt * PAS, long = Math.abs(vers - de), base = { hab: f.id, chat: true, allure: 0 };
    if (d < long) {
      const s = Math.sign(vers - de), p = d / FOULEE * Math.PI;
      return { x: de + s * d, pose: { ...base, vue: 'cote', sens: s, pas: p, allure: p, bob: Math.abs(Math.cos(p)) * 1.4 } };
    }
    const r = dt - long / PAS, cligne = (T + rang * 1.3) % 4.1 < .15, yeux = cligne ? 'ferme' : 'ouvert', bouche = f.id === 'edmond' ? 'trait' : 'sourire';
    if (e === 2 && n > 1) {                                                // ils discutent : chacun son tour, tournés les uns vers les autres
      const parle = Math.floor(t / 2.4) % n === rang, milieu = rang === (n - 1) / 2;
      if (q === 6 && avec.includes('edmond') && (f.id === 'nour' || f.id === 'josette')) return { x: vers, pose: { ...base, vue: 'dos' } };
      const geste = parle ? Math.sin(r * 5) * 3 : 0;
      return { x: vers, parle, pose: milieu ? { ...base, yeux, bouche: parle ? 'rire' : bouche, mains: [[4, 40], [28, parle ? 30 + geste : 40]] }
        : { ...base, vue: 'cote', sens: rang < (n - 1) / 2 ? 1 : -1, main: parle ? [21, 33 + geste] : [15, 40] } };
    }
    if (e === 1 && r < 6) return { x: vers, pose: { ...base, vue: 'dos' } };                                        // il regarde la vitrine
    if (e === 0 && r > 1.5 && r < 8) return { x: vers, pose: { ...base, yeux, bouche, mains: [[4, 40], [30, 25 + Math.sin(r * 6) * 4]] } };      // il travaille
    return { x: vers, pose: { ...base, yeux, bouche, regard: [Math.round(Math.sin(T * .7 + rang) * 2), 0] } };
  }

  // ── À l'écran ──
  let gens = [], ouvert = false, timer = 0, pos = 0, l = 0, pal = null, palCle = '', choisi = null, visibles = [], lu = 0;
  const lieux = new Map(), retards = new Map(), tampon = document.createElement('canvas');
  const heure = () => { const d = new Date(); return d.getHours() + d.getMinutes() / 60; };
  const ecart = x => ((x - pos * LARGE) % TOUR + TOUR * 1.5) % TOUR - TOUR / 2;      // place depuis le bord gauche de l'écran, par le plus court
  function lire() {
    lu = Date.now();
    fetch('/api/habitants', { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).then(d => { if (d && Array.isArray(d.fondateurs)) { gens = d.fondateurs.filter(f => f.ne); dessiner(); } }).catch(() => {});
  }
  function couleurs() {
    const cle = document.body.classList.contains('valo') ? 'valo' : (document.body.dataset || {}).couleur || 'vert', C = window.labo && window.labo.cabine;
    if (cle === palCle && pal) return pal;
    if (!C || !C.teintes) return null;
    const css = getComputedStyle(root), hex = v => { const h = css.getPropertyValue(v).trim(); return [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)); };
    palCle = cle;
    return (pal = C.teintes(hex('--void'), hex('--sig'), hex('--ink'), false));
  }
  function dessiner() {
    if (!ouvert || !l) return;
    const S = window.labo && window.labo.sortie, P = couleurs(), vue = Math.ceil(root.clientWidth / (l / LARGE)) + 2, ctx = cv.getContext('2d');
    if (!S || !P) return;
    if (cv.width !== vue || cv.height !== HAUT) { cv.width = vue; cv.height = HAUT; } else ctx.clearRect(0, 0, vue, HAUT);
    const s = l / LARGE, monde = pos * LARGE, base = Math.floor(monde), h = heure(), T = Date.now() / 1000;
    cv.style.transform = `translate3d(${-Math.round((monde - base) * s)}px,${Math.round((SOL - HAUT + 1) * s)}px,0) scale(${s})`;
    // Il change de quartier à l'heure dite, mais jamais sous nos yeux : seulement quand on ne voit ni d'où il part, ni où il arrive
    for (const f of gens) {
      const voulu = lieuDe(f, h), avant = lieux.get(f.id);
      if (avant === undefined) { lieux.set(f.id, voulu); continue; }
      if (voulu === avant) continue;
      const vu = q => q != null && (d => d > -LARGE && d < vue)(ecart(q * LARGE));
      if (!vu(avant) && !vu(voulu)) { lieux.set(f.id, voulu); retards.delete(f.id); }
    }
    visibles = [];
    const ici = gens.filter(f => lieux.get(f.id) != null);
    for (const f of ici) {
      const q = lieux.get(f.id), g0 = ecart(q * LARGE);
      if (g0 < -LARGE - 40 || g0 > vue + 40) { if (f !== choisi) retards.delete(f.id); continue; }
      const avec = ici.filter(o => lieux.get(o.id) === q).map(o => o.id), fige = f === choisi;
      const Tf = fige ? f.fige : (still.matches ? ETAPES[2] - 1 : T) - (retards.get(f.id) || 0), e = etatHabitant(f, Tf, q, avec);
      if (fige) { const d = T - f.figeA; e.parle = false; e.pose = { hab: f.id, chat: true, yeux: d % 4 < .15 ? 'ferme' : f.id === 'edmond' ? 'ouvert' : 'content', bouche: f.id === 'edmond' ? 'trait' : 'rire', mains: f.id === 'edmond' || d > 2.2 ? [[4, 40], [26, 40]] : [[4, 40], [33 + Math.sin(d * 12) * 4, 16]] }; }
      visibles.push({ f, x: Math.round(g0 + (monde - base) + e.x), e });
    }
    for (const v of visibles) {
      if (v.x < -60 || v.x > vue + 60) continue;
      const g = S.cerner(S.bonhomme(v.e.pose)), W = S.BW, H = S.BH, x0 = v.x - (v.e.pose.vue === 'cote' && v.e.pose.sens < 0 ? W - 28 : 28);
      if (tampon.width !== W || tampon.height !== H) { tampon.width = W; tampon.height = H; }
      const c2 = tampon.getContext('2d'), img = c2.createImageData(W, H), d = img.data;
      for (let i = 0; i < g.length; i++) { const c = P[g[i]]; if (c) { d[i * 4] = c[0]; d[i * 4 + 1] = c[1]; d[i * 4 + 2] = c[2]; d[i * 4 + 3] = 255; } }
      c2.putImageData(img, 0, 0);
      ctx.fillStyle = 'rgba(0,0,0,.45)'; ctx.fillRect(v.x - 13, HAUT - 2, 26, 2);      // son ombre
      ctx.drawImage(tampon, x0, HAUT - H - 1);
      if (v.e.parle) {                                                     // la bulle de celui qui parle : trois points, au-dessus de la tête
        const tete = Math.floor(g.findIndex(c => c) / W), by = Math.max(0, HAUT - H - 1 + tete - 13), n = 1 + Math.floor(T * 3) % 3, rgb = c => `rgb(${c})`;
        ctx.fillStyle = rgb(P[12]); ctx.fillRect(v.x - 9, by, 18, 9); ctx.fillRect(v.x - 2, by + 9, 3, 2);
        ctx.fillStyle = rgb(P[1]); for (let k = 0; k < n; k++) ctx.fillRect(v.x - 6 + k * 5, by + 4, 2, 2);
      }
    }
    const v = choisi && visibles.find(o => o.f === choisi);
    if (choisi && (!v || v.x < 0 || v.x > vue)) fermerFiche();             // on a changé de quartier : la fiche se ferme
    else if (v) {
      const lf = fiche.offsetWidth || 300, hf = fiche.offsetHeight || 150, x = Math.min(root.clientWidth - lf - 12, Math.max(12, v.x * s - lf / 2));
      fiche.style.transform = `translate3d(${Math.round(x)}px,${Math.round((SOL - 76) * s - hf - 10)}px,0)`;
    }
  }
  const MOIS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];
  function depuis(ne) { const d = new Date(ne * 1000); return `En ville depuis le ${d.getDate() === 1 ? '1er' : d.getDate()} ${MOIS[d.getMonth()]}, ${d.getHours()} h ${String(d.getMinutes()).padStart(2, '0')}`; }
  function ouvrirFiche(f) {
    fermerFiche();
    const T = Date.now() / 1000;
    f.fige = T - (retards.get(f.id) || 0); f.figeA = T; choisi = f;
    [f.nom, f.metier, 'Veut ' + f.veut + '.', f.habitude || '', depuis(f.ne)].forEach((t, i) => { fiche.children[i].textContent = t; });
    fiche.hidden = false;
    dessiner();
  }
  function fermerFiche() {
    if (!choisi) return false;
    retards.set(choisi.id, Date.now() / 1000 - choisi.fige);               // il repart d'où il s'était arrêté
    choisi = null; fiche.hidden = true;
    return true;
  }
  // Qui est sous la souris (le plus proche du curseur)
  function sous(e) {
    const s = l / LARGE, base = Math.floor(pos * LARGE), x = e.clientX / s + (pos * LARGE - base), y = e.clientY / s;
    if (y > SOL + 2 || y < SOL - 66) return null;
    const v = visibles.filter(o => Math.abs(o.x - x) < 19).sort((a, b) => Math.abs(a.x - x) - Math.abs(b.x - x))[0];
    return v ? v.f : null;
  }
  root.addEventListener('click', e => {
    if (!ouvert || (e.target.closest && e.target.closest('.vl-bas'))) return;
    const f = sous(e);
    if (f && f !== choisi) ouvrirFiche(f); else fermerFiche();
  });
  root.addEventListener('mousemove', e => { if (ouvert) root.style.cursor = sous(e) ? 'pointer' : ''; });

  window.villeHabitants = {
    ouvrir() { ouvert = true; lieux.clear(); retards.clear(); lire(); clearInterval(timer); timer = setInterval(() => { if (Date.now() - lu > 300000) lire(); dessiner(); }, still.matches ? 1000 : 83); },
    fermer() { ouvert = false; clearInterval(timer); fermerFiche(); root.style.cursor = ''; },
    placer(p, large) { pos = p; l = large; dessiner(); },
    fermerFiche, get fiche() { return choisi ? choisi.id : null; }, get visibles() { return visibles.map(v => ({ id: v.f.id, x: v.x })); },
    calcul: { lieuDe, etatHabitant, CYCLE, ETAPES, ENDROITS, RENCONTRE },
  };
})();
