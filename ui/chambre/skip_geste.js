  // ── Le geste de Skip (17 décembre, demande de Hedi) : il balaie sa main devant lui, et le fichier apparaît dans son sillage ──
  // Une planche de 26 images du bras (skip/geste.webp, calculée en 3D depuis le même œil que le reste : skip/source/geste_rendu.py),
  // en couches comme le corps : 0 bras au repos, 7 la main levée au milieu, 16 la main au bout du balayage, 19 la main tendue, paume
  // vers le haut, puis 20 à 25 le bras qui redescend. Pendant le geste, ce coin du corps est effacé de ses toiles et dessiné sur
  // trois toiles à part ; bras au repos, le corps reprend sa place. Sans la planche (pas encore là), l'hologramme vient sans le geste.
  // skipGeste(quoi) : « leve », « encore » (un autre fichier : il rebalaie), « baisse ». Appelé par skip_fichier.js.
  const SKB = { x: -80, y: 239, l: 352, h: 277, n: 26, LEVE: 620, BALAIE: 1050, TEND: 330, RETOUR: 420, BAISSE: 820, PAS: 40 };
  SKB.REVELE = SKB.LEVE + SKB.BALAIE + SKB.TEND;
  const skDoux = p => p < 0 ? 0 : p > 1 ? 1 : p * p * (3 - 2 * p);
  // Quelle image, e ms après le début, et où en est le balayage (0 à 1 ; -1 avant).
  function skGesteOu(quoi, e) {
    const S = SKB, pleine = e => e < S.LEVE ? [7 * skDoux(e / S.LEVE), -1]
      : e < S.LEVE + S.BALAIE ? [7 + 9 * skDoux((e - S.LEVE) / S.BALAIE), skDoux((e - S.LEVE) / S.BALAIE)]
        : [16 + 3 * skDoux((e - S.LEVE - S.BALAIE) / S.TEND), 1];
    if (quoi === 'leve') { const [i, p] = pleine(e); return { image: Math.round(i), balaie: p, fini: e >= S.REVELE }; }
    if (quoi === 'encore') {                                            // la main revient vers le milieu, puis repart
      if (e < S.RETOUR) return { image: Math.round(19 - 11 * skDoux(e / S.RETOUR)), balaie: -1, fini: false };
      const p = skDoux((e - S.RETOUR) / S.BALAIE), [i] = p < 1 ? [8 + 8 * p] : pleine(S.LEVE + S.BALAIE + e - S.RETOUR - S.BALAIE);
      return { image: Math.round(i), balaie: p, fini: e >= S.RETOUR + S.BALAIE + S.TEND };
    }
    if (quoi === 'baisse') { const i = Math.round(19 + 7 * skDoux(e / S.BAISSE)); return { image: i >= S.n ? 0 : i, balaie: 1, fini: e >= S.BAISSE }; }
    return { image: 0, balaie: 1, fini: true };
  }
  const skB = { pl: null, charge: 0, quoi: '', t: 0, vue: 0, cle: '', pasA: 0 };
  // Un plan à part, juste devant Skip et plus large vers la ville : Chrome coupe ce qui dépasse d'un plan de la pièce.
  const SKB_MARGE = 130, SKB_Z = 2, skPlan = document.createElement('div');
  skPlan.className = 'ch-flat ch-sk-plan'; skPlan.setAttribute('aria-hidden', 'true');
  Object.assign(skPlan.style, { left: `calc(100% - ${SKIP.x + SKIP.l / 2 + SKB_MARGE}px)`, bottom: SKIP.bas + 'px', width: SKB_MARGE + 300 + 'px', height: SKIP.h + 'px', transform: `translateZ(${SKIP.z + SKB_Z}px)` });
  world.append(skPlan);
  const skBToiles = ['', 'ch-sk-feu', 'ch-sk-lum'].map(c => {
    const cv = document.createElement('canvas');
    cv.className = ('ch-sk-bras ' + c).trim(); cv.width = cv.height = 1;
    Object.assign(cv.style, { left: SKB_MARGE + SKB.x / SKIP.ech + 'px', top: SKB.y / SKIP.ech + 'px', width: SKB.l / SKIP.ech + 'px', height: SKB.h / SKIP.ech + 'px' });
    skPlan.appendChild(cv);
    return cv;
  });
  async function skipChargerGeste() {
    if (skB.pl || skB.charge) return;
    skB.charge = 1;
    try { const p = await skipLirePlanche('geste'); if (p.l === SKB.l * SKB.n && p.h === SKB.h * 5) { skB.pl = p; skBToiles.forEach(cv => { cv.width = SKB.l; cv.height = SKB.h; }); } } catch (_) { setTimeout(() => { skB.charge = 0; }, 60000); }
  }
  // Dessine l'image i du bras (0 : le corps normal)
  function skipBras(i) {
    const S = SKB, avant = skB.vue;
    if (i === avant && skB.cle === skCle) return;
    skB.vue = i; skB.cle = skCle;
    if (avant && i === 0 || !avant && i) [skBas, skFeu, skLum].forEach((cv, k) => {
      const cx = cv.getContext('2d'), l = S.l + S.x;
      cx.clearRect(0, S.y, l, S.h);
      if (i) return;
      cx.save(); cx.beginPath(); cx.rect(0, S.y, l, S.h); cx.clip(); cx.drawImage(skCorps[k], SKIP.corps.x, SKIP.corps.y); cx.restore();
    });
    if (!i) { skBToiles.forEach(cv => cv.getContext('2d').clearRect(0, 0, S.l, S.h)); return; }
    const c = {};
    SKIP.couches.forEach((k, n) => { c[k] = skipBout(skB.pl, i * S.l, n * S.h, S.l, S.h); });
    [d => skipPeindre(c, skT, SK_FEU[0], d, S), d => skipPeindre(c, skT, SK_FEU[1], d, S), d => skipLumiere(c.lum, skT, d)].forEach((f, k) => {
      const cx = skBToiles[k].getContext('2d'), im = cx.createImageData(S.l, S.h);
      f(im.data); cx.putImageData(im, 0, 0);
    });
  }
  function skipGeste(quoi) {
    if (!skB.pl || still.matches) { skB.quoi = ''; return false; }
    skB.quoi = quoi; skB.t = performance.now();
    return true;
  }
  // À chaque image (skipVit) : le bras suit son geste. Le thème change bras levé : le corps vient d'être repeint, on l'efface encore.
  function skipGesteTour(t) {
    if (!skB.pl || !skCorps) return;
    if (skB.vue && skB.cle !== skCle) { const i = skB.vue; skB.vue = 0; skipBras(i); }
    if (!skB.quoi || t - skB.pasA < SKB.PAS) return;
    skB.pasA = t;
    const g = skGesteOu(skB.quoi, Math.max(0, t - skB.t));
    skipBras(g.image);
    if (g.fini) skB.quoi = '';
  }
