  // ── Copie sur l'écran du boîtier (phospho_mirror.py) ──
  // ~15 fois par seconde, le dessin tel qu'il est (visage, pose, couleurs) devient une image 300 × 386
  // envoyée au serveur en pixels bruts ; le boîtier la colle toujours en bas à droite. Rien n'a bougé : simple signal « toujours là ».
  // Caché (touche B) ou tête devenue l'écran des paroles (P) : on le retire du boîtier.
  (function mirror() {
    const svg = root.querySelector('svg');
    if (!svg) return;
    const OW = 300, OH = 386, URL_ = '/api/phospho/frame';
    const cv = document.createElement('canvas'); cv.width = OW; cv.height = OH;
    const cx = cv.getContext('2d', { willReadFrequently: true });
    const ser = new XMLSerializer();
    // off : null au chargement, pour prévenir le serveur même si Phospho était déjà caché (sinon il l'animerait tout seul)
    let busy = false, lastSrc = '', lastSent = 0, off = null, pauseUntil = 0, warned = false;
    // La couleur du thème (vert, rouge en Valorant) part avec chaque image : la bulle du bureau la reprend
    const accent = () => getComputedStyle(document.body).getPropertyValue('--grn').trim();
    const post = body => fetch(URL_, { method: 'POST', body, headers: Object.assign({ 'X-Phospho-Accent': accent() },
      body ? { 'Content-Type': 'application/octet-stream' } : {}) });
    // ── Copie pour la page /phospho (phospho_page.py) : la pose exacte, pas une image ──
    // Une fois le dessin entier (la « clé »), puis à chaque image seulement les éléments qui diffèrent de la clé.
    // Le serveur dit si une page /phospho regarde : alors ~30 fois par seconde, à part de l'image du boîtier
    // (qui est plus lente). Sinon un simple signal toutes les 2 s.
    const live = { k: '', base: null, n: -1, watch: false, last: 0, prev: '', busy: false };
    const attrs = el => { let s = ''; for (const a of el.attributes) s += a.name + '\u0001' + a.value + '\u0002'; return s; };
    async function postLive(vars) {
      const t = performance.now();
      if (!live.watch && t - live.last < 2000) return;
      const els = [svg, ...svg.getElementsByTagName('*')];
      let body;
      if (!live.k || els.length !== live.n) {
        live.k = Math.random().toString(36).slice(2, 10); live.n = els.length; live.base = els.map(attrs); live.prev = '';
        body = { k: live.k, svg: ser.serializeToString(svg), vars };
      } else {
        const p = {};
        for (let i = 0; i < els.length; i++) {
          if (attrs(els[i]) === live.base[i]) continue;
          const o = {}; for (const a of els[i].attributes) o[a.name] = a.value; p[i] = o;
        }
        const js = JSON.stringify(p) + vars;
        if (js === live.prev && t - live.last < 1000) return;
        live.prev = js;
        body = { k: live.k, p, vars };
      }
      live.last = t;
      const r = await fetch('/api/phospho/live', { method: 'POST', body: JSON.stringify(body), headers: { 'Content-Type': 'application/json' } });
      if (!r.ok) { live.k = ''; return; }
      const j = await r.json();
      live.watch = !!j.watch;
      if (j.cle) live.k = '';                                         // le serveur a redémarré : on renvoie la clé
    }
    async function tick() {
      if (busy || performance.now() < pauseUntil) return;
      if (document.hidden) return;                                   // page cachée : il n'est plus animé, le boîtier le retire tout seul
      const t = performance.now();
      if (root.hidden || lyr.on || ccOn() || tv.classList.contains('on')) {
        if (off !== true) { off = true; lastSrc = ''; post('off').catch(() => {}); }
        return;
      }
      busy = true;
      try {
        const cs = getComputedStyle(root);
        const vars = ['--bx-l', '--bx-m', '--bx-d', '--bx-s', '--bx-g'].map(v => `${v}:${cs.getPropertyValue(v).trim()}`).join(';');
        const src = ser.serializeToString(svg);
        if (src === lastSrc && !off) {
          if (t - lastSent > 1000) { lastSent = t; await post(''); }
          return;
        }
        const full = src.replace('<svg', `<svg width="${OW}" height="${OH}"`).replace('>', `><style>svg{${vars}}.bx-dim{opacity:.55}</style>`);
        const url = URL.createObjectURL(new Blob([full], { type: 'image/svg+xml' }));
        try {
          const img = new Image(); img.src = url; await img.decode();
          cx.clearRect(0, 0, OW, OH); cx.drawImage(img, 0, 0, OW, OH);
        } finally { URL.revokeObjectURL(url); }
        // Pixels bruts (RGBA 300 × 386) : bien plus rapide qu'un PNG, qui bloquait la page à chaque image
        await post(cx.getImageData(0, 0, OW, OH).data.buffer);
        lastSrc = src; lastSent = t; off = false;
      } catch (e) {
        pauseUntil = performance.now() + 2000;                            // serveur absent ou en redémarrage : on réessaie dans 2 s
        if (!warned) { warned = true; console.warn('[Phospho] copie sur le boîtier en pause :', e); }
      } finally { busy = false; }
    }
    setInterval(tick, 66);
    let liveVars = '', liveVarsAt = 0;
    setInterval(() => {
      if (live.busy || document.hidden || root.hidden || lyr.on || ccOn() || tv.classList.contains('on')) return;
      const t = performance.now();
      if (t - liveVarsAt > 500) {                                        // les couleurs changent rarement
        liveVarsAt = t;
        const cs = getComputedStyle(root);
        liveVars = ['--bx-l', '--bx-m', '--bx-d', '--bx-s', '--bx-g'].map(v => `${v}:${cs.getPropertyValue(v).trim()}`).join(';');
      }
      live.busy = true;
      postLive(liveVars).catch(() => { live.k = ''; }).finally(() => { live.busy = false; });
    }, 33);
  })();

