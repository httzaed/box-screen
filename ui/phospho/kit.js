  // ── Phospho autonome : ses visages exportés en images, une fois (phospho_kit/ côté serveur) ──
  // Quand la page dort (jeu en plein écran, onglet caché ou fermé), le serveur l'anime lui-même avec ces images
  // sur le boîtier et sur le bureau. Ré-export seulement si le dessin, la couleur ou la capuche changent.
  (function kit() {
    const pristine = root.querySelector('svg').cloneNode(true);       // debout au repos, avant toute animation
    const KIT_V = 5, OW = 300, OH = 386;
    const FACES = ['neutre', 'concentre', 'stress', 'inquiet', 'chante', 'chante2', 'kiffe', 'content', 'victoire', 'etoiles',
      'triste', 'ko', 'colere', 'surpris', 'pieces', 'supporter', 'fatigue', 'veille', 'ennui', 'boude', 'grimace', 'ouf', 'rougit'];
    FACES.push(...FACES.filter(face => !['ko', 'veille', 'chante2'].includes(face)).map(face => 'muet' + face));
    const OUTFITS = {
      normal: () => {
        const g = document.body.classList.contains('valo') ? '' : getComputedStyle(document.body).getPropertyValue('--grn').trim();
        return { l: '#4fc486', m: '#1d7347', d: '#0a2e1c', s: g || '#2bff88', g: '#03140b' };
      },
      valo: () => ({ l: '#e0525c', m: '#94202b', d: '#3a080e', s: '#ff2b3f', g: '#160407' })
    };
    function svgFor(outfit, face) {
      const mute = face.startsWith('muet');
      const base = mute ? face.slice(4) : face;
      const s = pristine.cloneNode(true), shown = base === 'rougit' ? 'gene' : base === 'chante2' ? 'chante' : base;
      s.querySelectorAll('[data-face]').forEach(g => g.setAttribute('display', g.dataset.face === shown ? 'inline' : 'none'));
      const up = hoodPref[outfit] === 'up' ? 'up' : 'down';
      s.querySelectorAll('[data-hood]').forEach(g => g.setAttribute('display', g.dataset.hood === up ? 'inline' : 'none'));
      const aw = s.querySelector('#bxm-antwrap'); if (aw) aw.setAttribute('transform', up === 'up' ? 'translate(0 -22)' : '');
      const m = s.querySelector('#bxm-sing'); if (m) m.setAttribute('ry', face === 'chante2' ? '15' : '5');
      if (mute) {
        s.querySelectorAll(`[data-face="${shown}"] [data-mouth]`).forEach(node => node.remove());
      }
      ['bxm-glasses', 'bxm-blush', 'bxm-stool', 'bxm-back', 'bxm-tback', 'bxm-wave', 'bxm-steam'].forEach(id => {
        const e = s.querySelector('#' + id); if (e) e.setAttribute('display', 'none');
      });
      if (base === 'rougit') s.querySelector('#bxm-blush').setAttribute('display', 'inline');
      if (shown === 'grimace') {
        s.querySelector('#bxm-arml').setAttribute('transform', 'rotate(148 130 308)');
        s.querySelector('#bxm-armr').setAttribute('transform', 'rotate(-148 270 308)');
        s.querySelector('#bxm-forel').setAttribute('transform', 'rotate(22 130 342)');
        s.querySelector('#bxm-forer').setAttribute('transform', 'rotate(-22 270 342)');
      }
      if (shown === 'boude') {
        s.querySelector('#bxm-arml').setAttribute('transform', 'rotate(-20 130 308)');
        s.querySelector('#bxm-armr').setAttribute('transform', 'rotate(20 270 308)');
        s.querySelector('#bxm-forel').setAttribute('transform', 'rotate(-95 130 342)');
        s.querySelector('#bxm-forer').setAttribute('transform', 'rotate(95 270 342)');
      }
      // La tenue du jour (dressing). Images « valo » (le boîtier, pendant une partie) : la tenue de match, sauf si Hedi a choisi la tenue
      habiller(s, outfit === 'normal' || parHedi() ? dress.id : null, dress.artiste, dress.bas);
      const v = OUTFITS[outfit]();
      const css = `svg{--bx-l:${v.l};--bx-m:${v.m};--bx-d:${v.d};--bx-s:${v.s};--bx-g:${v.g}}` + (face === 'veille' ? '#bxm-screen{opacity:.55}' : '');
      return new XMLSerializer().serializeToString(s).replace('<svg', `<svg width="${OW}" height="${OH}"`).replace('>', `><style>${css}</style>`);
    }
    const version = () => [KIT_V, JSON.stringify(hoodPref), OUTFITS.normal().s, pristine.outerHTML.length, dress.id, dress.bas, dress.artiste, parHedi()].join('|');
    let running = false;
    async function exportKit(force) {
      if (running) return;
      running = true;
      try {
        const ver = version();
        if (!force) {
          const r = await fetch('/api/phospho/kit', { cache: 'no-store' });
          if (r.ok && (await r.json()).version === ver) return;
        }
        const cv = document.createElement('canvas'); cv.width = OW; cv.height = OH;
        const cx = cv.getContext('2d');
        for (const outfit of Object.keys(OUTFITS)) for (const face of FACES) {
          const url = URL.createObjectURL(new Blob([svgFor(outfit, face)], { type: 'image/svg+xml' }));
          try { const img = new Image(); img.src = url; await img.decode(); cx.clearRect(0, 0, OW, OH); cx.drawImage(img, 0, 0, OW, OH); }
          finally { URL.revokeObjectURL(url); }
          const png = await new Promise(res => cv.toBlob(res, 'image/png'));
          const r = await fetch('/api/phospho/kit/' + outfit + '-' + face, { method: 'POST', body: png, headers: { 'Content-Type': 'image/png' } });
          if (!r.ok) throw new Error('kit refusé');
          await new Promise(res => setTimeout(res, 40));            // une image à la fois : la page reste fluide
        }
        // Le dessin entier (tous les visages, un seul montré) pour la page /phospho, net à toutes les tailles
        for (const outfit of Object.keys(OUTFITS)) {
          const r = await fetch('/api/phospho/kit/' + outfit + '.svg', { method: 'POST', body: svgFor(outfit, 'neutre'), headers: { 'Content-Type': 'image/svg+xml' } });
          if (!r.ok) throw new Error('dessin refusé');
        }
        await fetch('/api/phospho/kit/version', { method: 'POST', body: ver, headers: { 'Content-Type': 'text/plain' } });
      } catch (e) { console.warn('[Phospho] export des visages pour le boîtier :', e); }
      finally { running = false; }
    }
    setTimeout(() => exportKit(false), 8000);
    window.addEventListener('phospho:hood', () => setTimeout(() => exportKit(false), 600));
    window.addEventListener('phospho:tenue', () => setTimeout(() => exportKit(false), 1500));   // nouvelle tenue : le boîtier et le bureau la reprennent
    window.phosphoKit = () => exportKit(true);
  })();

  requestAnimationFrame(frame);
})();
