  // ── Le carnet des signes (17 décembre) : touche K dans la chambre, ou le bouton K. Les signes que Hedi a vus ──
  // À gauche les signes ; à droite celui qu'on regarde : son rythme, quand il l'a vu et ce qui se passait, et sa proposition.
  // Le serveur juge (skip_langue.py). Un essai par signe, puis il faut le revoir. La page ne connaît jamais la réponse.
  const cn = document.createElement('section');
  cn.className = 'ch-cn'; cn.hidden = true; cn.setAttribute('role', 'dialog'); cn.setAttribute('aria-label', 'Carnet des signes');
  cn.innerHTML = '<header><h3>Les signes</h3><span class="cn-compte"></span><button class="ch-btn cn-x" type="button" title="Fermer · Échap" aria-label="Fermer">×</button></header><div class="cn-corps"><div class="cn-grille"></div><div class="cn-fiche"></div></div>';
  root.append(cn);
  const cnBtn = document.createElement('button');
  cnBtn.className = 'ch-btn'; cnBtn.type = 'button'; cnBtn.title = 'Les signes de Skip et Phospho · Raccourci : K'; cnBtn.setAttribute('aria-label', 'Carnet des signes');
  cnBtn.textContent = 'K'; cnBtn.hidden = true; cnBtn.style.cssText = 'padding:0 14px;font-size:12px;font-weight:700';
  invBtn.before(cnBtn);
  const cnQ = s => cn.querySelector(s);
  let cnData = null, cnSel = null, cnMot = null;                       // cnMot : ce que Phospho vient de répondre { s, verdict, phrase }
  const carnetOuvert = () => !cn.hidden;
  function carnetRecu(d) {
    if (!d || !Array.isArray(d.signes)) return;
    cnData = d; cnBtn.hidden = !d.signes.length;
    if (carnetOuvert()) carnetDessiner();
  }
  async function carnetLire() { try { const r = await fetch('/api/skip/langue', { cache: 'no-store' }); if (r.ok) carnetRecu(await r.json()); } catch (_) {} }
  const cnEl = (tag, classe, texte) => { const e = document.createElement(tag); if (classe) e.className = classe; if (texte) e.textContent = texte; return e; };
  function cnSigne(s, grand) {                                          // un signe dessiné ; percé : son sens dessous
    const e = cnEl('span', grand ? 'cn-signe cn-grand' : 'cn-signe'), t = cnData.traits[s];
    e.innerHTML = t ? signeSvg(t, grand) : '';
    if (cnData.sens[s] && !grand) e.append(cnEl('b', '', cnData.sens[s]));
    return e;
  }
  function cnQuand(t) {
    const d = new Date(t * 1000), j = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(t * 1000).setHours(0, 0, 0, 0)) / 864e5);
    return (j === 0 ? 'aujourd\u2019hui' : j === 1 ? 'hier' : d.toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long' })) + ' à ' + d.getHours() + ' h ' + String(d.getMinutes()).padStart(2, '0');
  }
  function carnetDessiner() {
    const S = cnData.signes, perces = S.filter(x => x.trouve).length, garde = cnQ('input') && document.activeElement === cnQ('input') ? cnQ('input').value : null;
    if (!S.some(x => x.s === cnSel)) cnSel = S.length ? (S.find(x => x.peut) || S[0]).s : null;
    cnQ('.cn-compte').textContent = S.length ? S.length + (S.length > 1 ? ' signes vus · ' : ' signe vu · ') + perces + (perces > 1 ? ' percés' : ' percé') : '';
    const g = cnQ('.cn-grille'); g.textContent = '';
    for (const x of S) {
      const b = cnEl('button', 'cn-case' + (x.s === cnSel ? ' cn-on' : '') + (x.trouve ? ' cn-perce' : ''));
      b.type = 'button'; b.dataset.s = x.s; b.setAttribute('aria-label', x.trouve ? x.sens : 'Signe pas encore percé');
      b.innerHTML = signeSvg(x.trait, x.trouve);
      b.append(cnEl('b', '', x.trouve ? x.sens : x.note ? x.note + ' ?' : ''));
      g.append(b);
    }
    for (const a of cnData.anciens) { const b = cnEl('div', 'cn-case cn-vieux'); b.title = 'Ils ne l\u2019utilisent plus'; b.innerHTML = signeSvg(a.trait); b.append(cnEl('b', '', a.sens)); g.append(b); }
    const f = cnQ('.cn-fiche'); f.textContent = '';
    const x = S.find(v => v.s === cnSel);
    if (!x) { f.append(cnEl('p', 'cn-vide', 'Rien encore. Regarde-les bien.')); return; }
    const haut = cnEl('div', 'cn-haut'), cote = cnEl('div');
    haut.append(cnSigne(x.s, true), cote);
    cote.append(cnEl('strong', '', x.trouve ? x.sens : 'Pas encore percé'));
    const r = cnEl('span', 'cn-rythme'); r.title = 'Le rythme du cœur de Skip'; x.rythme.forEach(l => r.append(cnEl('i', l ? 'cn-long' : ''))); cote.append(r);
    cote.append(cnEl('span', 'cn-fois', 'vu ' + x.vu + ' fois'));
    f.append(haut);
    if (!x.trouve) {
      const form = cnEl('form', 'cn-essai'), i = cnEl('input'), b = cnEl('button', 'ch-btn', 'Proposer');
      i.maxLength = 40; i.autocomplete = 'off'; i.spellcheck = false; i.placeholder = x.peut ? 'Ça veut dire…' : 'Attends de revoir ce signe'; i.disabled = b.disabled = !x.peut;
      i.setAttribute('aria-label', 'Ce que veut dire ce signe');
      b.type = 'submit'; form.append(i, b);
      form.addEventListener('submit', e => { e.preventDefault(); carnetProposer(x.s, i.value); });
      f.append(form);
      if (garde !== null && x.peut) { i.value = garde; setTimeout(() => i.focus(), 0); }
    }
    if (cnMot && cnMot.s === x.s) f.append(cnEl('p', 'cn-mot cn-' + cnMot.verdict, cnMot.phrase));
    const liste = cnEl('div', 'cn-scenes');
    for (const sc of x.scenes) {
      const d = cnEl('div', 'cn-scene');
      d.append(cnEl('time', '', cnQuand(sc.t)));
      for (const l of sc.lignes) { const p = cnEl('p', 'cn-ligne'); p.append(cnEl('em', '', l.qui === 'skip' ? 'Skip' : 'Phospho'), ...l.s.map(s => { const e = cnSigne(s); if (s === x.s) e.classList.add('cn-lui'); return e; })); d.append(p); }
      d.append(cnEl('p', 'cn-faits', sc.faits.join(' · ')));
      liste.append(d);
    }
    f.append(liste);
  }
  async function carnetProposer(s, mot) {
    if (!mot.trim()) return;
    const r = await skipSignePost('deviner', { s, mot });
    if (!r) { cnMot = { s, verdict: 'faux', phrase: 'Le carnet ne répond pas. Réessaie.' }; carnetDessiner(); return; }
    cnMot = r.phrase ? { s, verdict: r.verdict, phrase: r.phrase } : null;
    carnetRecu(r.carnet);
    const P = window.phosphoSignes;
    if (r.phrase && window.phospho && r.verdict !== 'attendre') window.phospho.dire(r.phrase, 5200);
    if (!P) return;
    if (r.verdict === 'juste') { P.grille(); skOeil = 'toi'; skFin = performance.now() + 5000; skCligne = performance.now(); }
    else if (r.verdict === 'faux') P.moque();
  }
  function carnetMontrer(on) {
    if (on && reading) closeReader();
    cn.hidden = !on; cnBtn.classList.toggle('ch-sel', on);
    if (!on) { cnMot = null; if (document.activeElement && cn.contains(document.activeElement)) document.activeElement.blur(); return; }
    skipSignesFin();
    if (cnData) carnetDessiner();
    carnetLire();
  }
  // « Montre-moi le carnet des signes » : ouvre la chambre s'il le faut
  function signes() { if (!open) show(); carnetMontrer(true); }
  cnBtn.addEventListener('click', e => { e.stopPropagation(); carnetMontrer(!carnetOuvert()); });
  cnQ('.cn-x').addEventListener('click', () => carnetMontrer(false));
  cnQ('.cn-grille').addEventListener('click', e => { const b = e.target.closest('button[data-s]'); if (b) { cnSel = +b.dataset.s; carnetDessiner(); } });
  cn.addEventListener('click', e => e.stopPropagation());
  // Dans le champ, les touches écrivent ; Échap en sort, puis ferme (ouverture.js)
  cn.addEventListener('keydown', e => { if (e.target.tagName === 'INPUT' && e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); e.target.blur(); } });
  carnetLire();
