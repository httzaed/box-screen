  // ── Bazar (10 décembre) : sa chambre suit l'appart de Hedi, vu par la caméra du salon (menage.py) ──
  // Léger, à la demande de Hedi : 1 objet au niveau 1, 3 au niveau 2, 5 au niveau 3, jamais plus.
  // Chaque niveau est un groupe (.ch-bzg) qu'on montre ou qu'on cache : quand Hedi range, Phospho range aussi.
  // Mêmes outils et mêmes nuances que les détails du 7 décembre (box, flat, --t1 à --t8).
  const bazarGroupes = [1, 2, 3].map(n => {
    const g = document.createElement('div');
    g.className = 'ch-bzg ch-baz-off';
    g.dataset.n = n;
    world.append(g);
    return g;
  });
  const objet = (n, dessin) => { host = bazarGroupes[n - 1]; dessin(); host = world; };
  const CANETTE = 'linear-gradient(var(--t8) 0 2px,var(--t6) 2px 5px,var(--t7) 5px 12px,var(--t6) 12px 16px,var(--t8) 16px)';
  // Niveau 1 : un sweat roulé en boule sur le banc au pied du lit, une manche qui pend devant, sur le côté.
  objet(1, () => {
    flat('126px', 39, 64, 24, -151, `<svg viewBox="0 0 64 24" width="100%" height="100%"><path d="M2 23 Q1 15 9 13 Q14 7 24 9 Q30 4 38 8 Q48 6 56 12 Q63 15 62 23 Z" style="fill:var(--t5)"/><path d="M14 13 Q18 6 26 9" style="fill:none;stroke:var(--t7);stroke-width:2"/><path d="M24 9 Q28 15 25 21 M38 8 Q35 14 40 19 M48 9 Q51 15 49 21" style="fill:none;stroke:var(--t3);stroke-width:1.5"/></svg>`);
    flat('184px', 17, 16, 22, -149, `<svg viewBox="0 0 16 22" width="100%" height="100%"><path d="M1 0 H10 Q13 10 15 20 H7 Q5 10 1 0 Z" style="fill:var(--t5)"/><path d="M7 18 H15" style="stroke:var(--t7);stroke-width:2"/></svg>`);
  });
  // Niveau 2 : deux canettes sur la table basse (une debout, une couchée), une chaussette sur le tapis.
  objet(2, () => {
    box('calc(50% - 134px)', 10, 18, 10, -304, 44, 'radial-gradient(circle,var(--t8) 0 2px,var(--t4) 2.5px 3.5px,var(--t6) 4px)', CANETTE, 'var(--t5)');
    box('calc(50% - 104px)', 18, 10, 10, -304, 44, CANETTE.replace('linear-gradient(', 'linear-gradient(90deg,'), CANETTE.replace('linear-gradient(', 'linear-gradient(90deg,'), 'radial-gradient(circle,var(--t8) 0 2px,var(--t5) 2.5px)');
  });
  objet(2, () => flat('calc(50% + 126px)', 0, 34, 14, -168, `<svg viewBox="0 0 34 14" width="100%" height="100%"><path d="M2 13 Q1 7 6 6 H20 Q22 2 27 1 L32 3 Q33 8 29 12 Q27 13 24 13 Z" style="fill:var(--t7)"/><path d="M6 9 H20 M22 5 L28 8" style="fill:none;stroke:var(--t5);stroke-width:1.5"/><path d="M27 1 L32 3" style="stroke:var(--t8);stroke-width:2"/></svg>`));
  // Niveau 3 : un carton de pizza par terre à côté du lit, un sac plastique devant le buffet.
  objet(3, () => box('300px', 62, 6, 62, -232, 0, 'radial-gradient(circle at 70% 35%,var(--t4) 0 5px,transparent 6px),linear-gradient(var(--t5),var(--t5)) 50% 50%/70% 2px no-repeat,linear-gradient(var(--t5),var(--t5)) 50% 50%/2px 70% no-repeat,var(--t6)', 'linear-gradient(var(--t5) 0 2px,var(--t6) 2px)', 'var(--t5)'));
  objet(3, () => flat('calc(50% - 246px)', 0, 46, 54, -592, `<svg viewBox="0 0 46 54" width="100%" height="100%"><path d="M10 10 Q8 2 14 2 Q19 2 18 10 M28 10 Q27 2 33 2 Q38 3 36 11" style="fill:none;stroke:var(--t7);stroke-width:2"/><path d="M5 10 H41 Q45 30 41 52 Q30 54 23 50 Q14 54 4 51 Q1 30 5 10 Z" style="fill:rgba(var(--sr),.22);stroke:var(--t7);stroke-width:1.5"/><path d="M12 18 Q16 30 13 44 M30 16 Q26 30 31 46 M20 22 Q24 28 21 36" style="fill:none;stroke:var(--t6);stroke-width:1"/></svg>`));
  // Le niveau vient de GET /api/phospho/chambre (clé « bazar », 0 à 3) : objets.js appelle renderBazar à chaque chargement.
  const bazarNiveau = data => Math.max(0, Math.min(3, Math.floor(Number(data && data.bazar && data.bazar.niveau)) || 0));
  function renderBazar(data) {
    const n = bazarNiveau(data);
    for (const g of bazarGroupes) g.classList.toggle('ch-baz-off', Number(g.dataset.n) > n);
  }
