  // ── Morceau analysé (rythme_prevu.py) : la structure vient de l'analyse, pas de l'écoute en direct ──
  // prevu : dernier message « structure » du serveur (4 fois par seconde) ; s = heure du morceau à l'envoi.
  // prevuGrid : les temps reçus portent leur n° (posé par l'évènement boxscreen:beat) ; prevuDrops : drops déjà passés.
  // Rien n'est calé (pas d'analyse, autre version, pause) : prevuOn() est faux et la danse fait comme avant.
  let prevu = null, prevuAt = 0, prevuGrid = false, prevuDrops = null;
  window.addEventListener('boxscreen:structure', e => {
    const d = e && e.detail;
    prevu = d && d.ok ? d : null;
    prevuAt = now();
    if (!prevu) { prevuGrid = false; prevuDrops = null; }
  });
  function prevuOn() { return !!prevu && prevuGrid && now() - prevuAt < 1500; }
  function prevuS() { return prevu.s + (now() - prevuAt) / 1000; }           // heure du morceau, maintenant
  function prevuDans(a, b) { const s = prevuS(); return s >= a && s < b; }
  function prevuCoupure() { return prevuOn() && !!prevu.coupure && prevuDans(prevu.coupure[0], prevu.coupure[1]); }
  // Montée avant un drop : de 0 (début) à 1 (le drop), ou null
  function prevuMontee() {
    if (!prevuOn() || !prevu.montee) return null;
    const [a, b] = prevu.montee, s = prevuS();
    return s >= a && s < b ? clamp((s - a) / Math.max(0.01, b - a), 0, 1) : null;
  }
  // Le dernier temps avant le drop : il ne bouge plus, il attend
  function prevuAttente() {
    if (!prevuOn() || prevu.drop_dans === null || prevu.drop_dans === undefined) return false;
    const reste = prevu.drop_dans - (now() - prevuAt) / 1000;
    return reste > 0 && reste <= beatMs / 1000;
  }
  // Il se lâche sur les refrains et les ponts ; couplets, intro et fin plus calmes. Morceau d'un seul bloc : selon l'énergie.
  function prevuFort() {
    const p = prevu.partie;
    return p === 'refrain' || p === 'pont' || (p === 'morceau' && eSlow >= 0.22);
  }
  // Toujours le même pas pour le même morceau, la même partie et la même phrase de 8 temps
  function prevuChoix(n) {
    const k = Math.floor(Math.max(0, prevuS() - (prevu.debut_partie || 0)) / (8 * beatMs / 1000));
    const txt = (prevu.cle || '') + '|' + (prevu.lettre || '') + '|' + k;
    let h = 5381;
    for (let i = 0; i < txt.length; i++) h = ((h * 33) ^ txt.charCodeAt(i)) >>> 0;
    return n ? h % n : 0;
  }
  // Montée : il se baisse de plus en plus, bras qui descendent ; dernier temps : accroupi, immobile ; le saut vient avec drop()
  function prevuPose(out) {
    if (prevuAttente()) return Object.assign({}, NEUTRAL, { sq: 1.25, al: 6, ar: -6, el: 70, er: 70, nd: 0.5, robot: false, feet: null });
    const p = prevuMontee();
    if (p === null) return out;
    const k = smooth(p);
    out.sq = Math.max(out.sq, 0.3 + 0.9 * k);
    out.x *= 1 - 0.7 * k; out.rot *= 1 - 0.7 * k; out.hd *= 1 - 0.5 * k;
    out.al = out.al * (1 - k) + 8 * k; out.ar = out.ar * (1 - k) - 8 * k;
    out.el = out.el * (1 - k) + 60 * k; out.er = out.er * (1 - k) + 60 * k;
    return out;
  }
