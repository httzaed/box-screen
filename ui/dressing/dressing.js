(() => {
  const root = document.getElementById('dressing');
  if (!root) return;
  const $ = id => document.getElementById(id);
  const world = $('dr-world'), warp = $('dr-warp');
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  let open = false, busy = false, anims = [];

  // ── Entrée et sortie : les mêmes que le labo et la chambre (l'écran s'allume en une ligne, la pièce surgit du noir) ──
  const FAR = 'translateZ(-2800px)';
  const GLITCH = [
    { opacity: 0, transform: 'translateY(0)' }, { opacity: .9, transform: 'translateY(-14%)' }, { opacity: .5, transform: 'translateY(9%)' },
    { opacity: .85, transform: 'translateY(-4%)' }, { opacity: .3, transform: 'translateY(17%)' }, { opacity: .7, transform: 'translateY(-11%)' },
    { opacity: .2, transform: 'translateY(6%)' }, { opacity: 0, transform: 'translateY(0)' }];
  const stopAnims = () => { anims.forEach(a => a.cancel()); anims = []; };
  const play = (el, frames, opts) => { const a = el.animate(frames, opts); anims.push(a); return a; };
  const huds = () => root.querySelectorAll('.dr-hud:not(.dr-carnet), .dr-ck, .dr-haut, .dr-aide');
  function show() {
    if (window.generique && window.generique.open) return;   // le générique défile par-dessus : on ne change pas de pièce dessous
    // Une seule pièce à la fois : la chambre et le labo se ferment
    try { if (window.chambre && window.chambre.open) window.chambre.hide(); } catch (_) {}
    try { if (window.labo && window.labo.open) window.labo.hide(); } catch (_) {}
    stopAnims(); busy = false;
    open = true; root.hidden = false;
    document.body.classList.add('dressing-ici');            // Phospho passe au-dessus du dressing tout de suite
    majTout();
    if (window.phospho && window.phospho.rafraichir) window.phospho.rafraichir();
    if (still.matches) { document.body.classList.add('dressing-open'); return; }
    play(root, [
      { transform: 'scale(0, .004)', filter: 'brightness(4)' },
      { transform: 'scale(1, .004)', filter: 'brightness(4)', offset: .4 },
      { transform: 'scale(1, 1)', filter: 'brightness(1.8)', offset: .75 },
      { transform: 'none', filter: 'none' }], { duration: 460, easing: 'cubic-bezier(.3,0,.2,1)' })
      .finished.then(() => { if (open) document.body.classList.add('dressing-open'); }, () => {});
    play(world, [{ transform: FAR }, { transform: FAR, offset: .22 }, { transform: 'translateZ(40px)', offset: .86 }, { transform: 'none' }],
      { duration: 1500, easing: 'cubic-bezier(.22,.9,.3,1)' });
    play(warp, GLITCH, { duration: 900, delay: 260, easing: 'steps(9)' });
    huds().forEach(el => play(el, [{ opacity: 0 }, { opacity: 0, offset: .7 }, { opacity: 1 }], { duration: 1500 }));
  }
  // Fermeture immédiate, sans animation (fin de la sortie, ou passage dans une autre pièce)
  function finish() {
    stopAnims(); busy = false;
    open = false; root.hidden = true; carnet(false);
    document.body.classList.remove('dressing-open'); document.body.classList.remove('dressing-ici');
  }
  function hide() {
    if (!open || busy) return;
    if (still.matches) { finish(); return; }
    stopAnims(); busy = true;
    const opt = { fill: 'forwards' };
    play(world, [{ transform: 'none' }, { transform: 'translateZ(60px)', offset: .15 }, { transform: FAR }], { ...opt, duration: 700, easing: 'cubic-bezier(.55,0,.85,.35)' });
    play(warp, GLITCH, { ...opt, duration: 600, easing: 'steps(7)' });
    huds().forEach(el => play(el, [{ opacity: 1 }, { opacity: 0 }], { ...opt, duration: 250 }));
    setTimeout(() => {
      if (!busy) return;
      document.body.classList.remove('dressing-open');
      play(root, [
        { transform: 'none', filter: 'none' },
        { transform: 'scale(1, .004)', filter: 'brightness(4)', offset: .55 },
        { transform: 'scale(0, .004)', filter: 'brightness(4)' }], { ...opt, duration: 320, easing: 'cubic-bezier(.6,0,.9,.5)' })
        .finished.then(() => { if (busy) finish(); }, () => {});
    }, 520);
  }
  const toggle = () => { open && !busy ? hide() : show(); };
  // L'autre sens : la chambre ou le labo s'ouvrent (touche R, Ctrl+Alt+L) : le dressing se ferme tout de suite
  // (seulement quand leur classe apparaît : à notre ouverture, le labo qui repart garde la sienne un instant)
  let avant = { ch: false, lb: false };
  new MutationObserver(() => {
    const cl = document.body.classList, now = { ch: cl.contains('chambre-open'), lb: cl.contains('labo-ici') };
    if (open && !busy && ((now.ch && !avant.ch) || (now.lb && !avant.lb))) finish();
    avant = now;
  }).observe(document.body, { attributes: true, attributeFilter: ['class'] });

  // ── Les cintres ── 8 le long de chaque mur, de l'entrée vers le fond. Les tenues portées, puis les housses des tenues à venir.
  // z : la profondeur dans la pièce (500 au bord de l'écran, -700 au mur du fond).
  const PAR_MUR = 8, PREMIERE = -20, ECART = 105;
  // Le portant de chaque mur : la barre passe pile dans le crochet des cintres. Un cintre fait 42 % de la hauteur, 280/330 de
  // large ; il est posé à 4vh du mur : son crochet est au milieu, à 4 + 42 × 280/330 / 2 = 21,8vh du mur, à 28,6 % du haut.
  const BIAIS = 55;                                    // degrés : les cintres sont tournés vers l'allée
  const PORTANT = { mur: 21.8, haut: 28.6, avant: PREMIERE + 50, arriere: PREMIERE - (PAR_MUR - 1) * ECART - 50 };
  const place = k => ({ cote: k < PAR_MUR ? 'left' : 'right', z: PREMIERE - (k % PAR_MUR) * ECART });
  const ORIGINE = { base: 'De base', evenement: 'Arrivée avec le temps', couture: 'Cousue par lui, la nuit' };
  const CROCHET = `<svg class="dr-crochet" viewBox="0 0 280 80" preserveAspectRatio="none" aria-hidden="true">
    <path d="M140 4 Q156 4 156 18 Q156 30 140 34 L140 44" style="fill:none;stroke:var(--ml);stroke-width:6;stroke-linecap:round"/>
    <path d="M40 78 L140 44 L240 78 Z" style="fill:none;stroke:var(--mm);stroke-width:9;stroke-linejoin:round"/>
    <path d="M40 78 L140 44 L240 78" style="fill:none;stroke:var(--ml);stroke-width:2.5;stroke-linejoin:round"/></svg>`;
  let vue = null, cintres = [], sel = 0, cleCintres = '';
  const P = () => window.phospho || {};
  const theme = () => getComputedStyle(document.body).getPropertyValue('--grn').trim();
  function poserCintres() {
    if (!vue || !P().apercu) return;
    const ids = vue.garde_robe.map(t => t.id), cle = [ids.join(','), vue.a_venir, theme(), vue.artiste].join('|');
    if (cle === cleCintres) return;
    cleCintres = cle;
    cintres.forEach(c => c.el.remove());
    const garde = cintres.length ? cintres[sel] && cintres[sel].id : vue.tenue.id;
    cintres = [];
    const items = [...vue.garde_robe, ...Array.from({ length: Math.max(0, vue.a_venir) }, () => null)].slice(0, 2 * PAR_MUR);
    items.forEach((t, k) => {
      const { cote, z } = place(k), el = document.createElement('div');
      el.className = 'dr-cin';
      el.style[cote] = '4vh'; el.style.transformOrigin = '50% 0'; el.style.transform = `translateZ(${z}px) rotateY(${cote === 'left' ? BIAIS : -BIAIS}deg)`;
      el.innerHTML = CROCHET + (t ? `<img alt="" src="${P().apercu(t.id, 'cintre')}"><span class="dr-etq">Il la porte</span>` : '<div class="dr-housse">?</div>') + '<div class="dr-halo"></div>';
      el.addEventListener('click', () => { choisir(k); });
      el.addEventListener('dblclick', () => { choisir(k); porter(); });
      world.append(el);
      cintres.push({ el, id: t ? t.id : null, t, cote, z });
    });
    const k = cintres.findIndex(c => c.id === garde);
    sel = k >= 0 ? k : 0;
  }
  function majCintres() {
    cintres.forEach((c, k) => {
      c.el.classList.toggle('dr-sel', k === sel);
      // Le cintre choisi sort du portant, vers l'allée (sinon il peut rester caché derrière ses voisins). Seulement transform.
      // De biais sur le portant (tournés vers l'allée, ils se cachent moins les uns les autres) ; le cintre choisi sort et se tourne vers nous
      c.el.style.transform = (k === sel ? `translateX(${c.cote === 'left' ? '' : '-'}14vh) translateZ(${c.z + 30}px)` : `translateZ(${c.z}px) rotateY(${c.cote === 'left' ? BIAIS : -BIAIS}deg)`);
      c.el.classList.toggle('dr-vide', !!c.id && c.id === vue.tenue.id);   // la tenue portée n'est plus sur son cintre : il l'a sur lui
    });
  }

  // ── Les deux portants : posés une fois ──
  for (const cote of ['left', 'right']) {
    const x = cote === 'left' ? `${PORTANT.mur}vh` : `calc(100% - ${PORTANT.mur}vh)`, L = PORTANT.avant - PORTANT.arriere;
    const barre = document.createElement('div');
    barre.className = 'dr-barre'; barre.style.left = x; barre.style.top = PORTANT.haut + '%'; barre.style.width = L + 'px';
    barre.style.transform = `translateZ(${PORTANT.avant}px) rotateY(90deg)`;
    world.append(barre);
    for (const z of [PORTANT.avant - 6, PORTANT.arriere + 6]) {
      const pied = document.createElement('div');
      pied.className = 'dr-pied'; pied.style.left = x; pied.style.top = PORTANT.haut + '%'; pied.style.transform = `translateZ(${z}px)`;
      world.append(pied);
    }
  }

  // ── Le miroir, la table de couture, le mannequin : posés une fois ──
  const objet = (cls, z, html, centre) => {
    const el = document.createElement('div');
    el.className = 'dr-objet ' + cls;
    el.style.transform = (centre ? 'translateX(-50%) ' : '') + `translateZ(${z}px)`;
    el.innerHTML = html; world.append(el); return el;
  };
  const miroir = objet('dr-miroir', -1240, '<div class="dr-cadre"><img alt=""><div class="dr-reflet"></div></div>', true);
  objet('dr-table', -1120, `<svg viewBox="0 0 130 100" aria-hidden="true">
    <rect x="4" y="40" width="122" height="8" rx="2" style="fill:var(--mm);stroke:var(--ml);stroke-width:1"/>
    <path d="M12 48 L10 100 M118 48 L120 100" style="fill:none;stroke:var(--mm);stroke-width:5"/>
    <path d="M30 40 L30 16 Q30 10 36 10 L84 10 Q92 10 92 18 L92 26 L60 26 L60 40 Z" style="fill:var(--ml);stroke:var(--mm);stroke-width:2"/>
    <rect x="86" y="26" width="5" height="10" style="fill:var(--mm)"/><circle cx="40" cy="18" r="3" style="fill:var(--sig)"/>
    <path d="M24 40 L100 40" style="stroke:var(--md);stroke-width:3"/>
    <rect x="104" y="28" width="9" height="12" rx="2" style="fill:var(--sig)"/><rect x="102" y="27" width="13" height="3" style="fill:var(--ml)"/>
    <g class="dr-carnet-obj" id="dr-carnet-obj"><rect x="6" y="31" width="20" height="9" rx="1" style="fill:var(--md);stroke:var(--sig);stroke-width:1"/><path d="M9 34 L22 34 M9 37 L19 37" style="stroke:var(--sig);stroke-width:.8"/></g>
  </svg>`);
  const mannequin = objet('dr-mannequin', -1120, `<svg viewBox="0 0 100 200" aria-hidden="true">
    <path d="M50 120 L50 190 M30 196 L70 196" style="fill:none;stroke:var(--mm);stroke-width:5;stroke-linecap:round"/>
    <path d="M30 30 Q50 22 70 30 Q78 60 70 80 Q66 96 72 120 L28 120 Q34 96 30 80 Q22 60 30 30 Z" style="fill:var(--ml);stroke:var(--mm);stroke-width:2"/>
    <rect x="44" y="14" width="12" height="12" rx="3" style="fill:var(--mm)"/>
    <g class="dr-drap"><path d="M50 6 Q22 10 18 60 Q14 110 10 150 Q30 158 50 152 Q70 158 90 150 Q86 110 82 60 Q78 10 50 6 Z" style="fill:var(--t8,var(--txt));stroke:var(--l3);stroke-width:1.5" opacity=".92"/>
      <path d="M34 30 Q30 90 26 146 M50 20 Q48 90 50 150 M66 30 Q70 90 74 146" style="fill:none;stroke:var(--l3);stroke-width:1.2" opacity=".6"/></g>
  </svg><span class="dr-etq" id="dr-couture" style="top:auto;bottom:-6%;opacity:1"></span>`);
  $('dr-carnet-obj').addEventListener('click', () => carnet());

  // ── Les panneaux ──
  let mirroirSrc = '';
  function majTout() {
    vue = P().dressing || vue;
    if (!vue) { $('dr-today-nom').textContent = '…'; return; }
    poserCintres(); majCintres(); majFiche();
    const t = vue.tenue;
    $('dr-today-cap').textContent = t.par === 'hedi' ? "Aujourd'hui · choisie par toi" : "Aujourd'hui · choisie par lui";
    $('dr-today-nom').textContent = t.nom;
    $('dr-today-txt').textContent = '« ' + t.raison + ' »';
    $('dr-rendre').disabled = t.par !== 'hedi';
    const b = vue.bas || { id: 'pantalon', nom: 'Le pantalon', par: 'phospho' };
    $('dr-bas-nom').textContent = b.nom;
    $('dr-bas-cap').textContent = b.par === 'hedi' ? 'En bas · choisi par toi :' : 'En bas :';
    $('dr-bas-btn').textContent = 'K · ' + ({ pantalon: 'Kilt vert', 'kilt-vert': 'Kilt rouge', 'kilt-rouge': 'Kilt mixte', 'kilt-mixte': 'Kilt couleur' }[b.id] || 'Pantalon');
    const src = P().apercu ? P().apercu(t.id, null, b.id) : '';
    if (src !== mirroirSrc) { mirroirSrc = src; miroir.querySelector('img').src = src; }
    const c = vue.couture;
    mannequin.classList.toggle('dr-nu', !c || !c.etape);
    $('dr-couture').textContent = !c ? 'Rien sur le métier' : c.etape ? `En cours · nuit ${c.etape} sur ${c.nuits}` : 'Prochain projet : surprise';
    if (!$('dr-carnet').hidden) remplirCarnet();
  }
  function majFiche() {
    const c = cintres[sel];
    if (!c) return;
    const img = $('dr-fiche-img');
    if (!c.t) {
      img.removeAttribute('src');
      $('dr-fiche-cap').textContent = 'Pas encore là';
      $('dr-fiche-nom').textContent = '?';
      $('dr-fiche-txt').textContent = 'Elle arrivera avec le temps. Ou il la coudra, une nuit.';
      $('dr-porter').disabled = true;
      return;
    }
    img.src = P().apercu(c.id);
    $('dr-fiche-cap').textContent = ORIGINE[c.t.origine] + (c.t.depuis ? ' · depuis ' + c.t.depuis : '');
    $('dr-fiche-nom').textContent = c.t.nom;
    $('dr-fiche-txt').textContent = c.t.histoire;
    $('dr-porter').disabled = c.id === vue.tenue.id;
  }
  function choisir(k) {
    if (!cintres.length) return;
    sel = (k + cintres.length) % cintres.length;
    majCintres(); majFiche();
  }
  async function porter() {
    const c = cintres[sel];
    if (!c || !c.id || !P().porter || c.id === vue.tenue.id) return;
    if (await P().porter(c.id)) { try { P().react('fier', 'frime', 2600); } catch (_) {} }
  }
  async function rendre() {
    if (!vue || vue.tenue.par !== 'hedi' || !P().porter) return;
    if (await P().porter(null)) { try { P().react('content', 'hausse_epaules', 2400); } catch (_) {} }
  }
  // K : le bas suivant (pantalon, kilt vert, kilt rouge, kilt vert et rouge, kilt à la couleur du dashboard, puis de nouveau le pantalon). C'est Hedi qui choisit.
  async function changerBas() {
    if (!vue || !P().porterBas) return;
    if (vue.tenue && (vue.tenue.id === 'pyjama' || vue.tenue.id === 'salopette')) { try { P().dire('Pas de kilt avec ça, Hedi. Tu me vois en pyjama-kilt ?', 4000); } catch (_) {} return; }
    const ordre = P().kilts || ['pantalon'], i = ordre.indexOf((vue.bas || {}).id);
    if (await P().porterBas(ordre[(i + 1) % ordre.length])) { try { P().react('fier', 'frime', 2200); } catch (_) {} }
  }
  $('dr-bas-btn').addEventListener('click', e => { changerBas(); e.currentTarget.blur(); });
  $('dr-porter').addEventListener('click', e => { porter(); e.currentTarget.blur(); });
  $('dr-rendre').addEventListener('click', e => { rendre(); e.currentTarget.blur(); });

  // ── Le carnet de couture (touche N) : seulement les projets finis, il ne dit rien de celui en cours ──
  function remplirCarnet() {
    const ol = $('dr-carnet-liste'), rows = (vue && vue.carnet) || [];
    ol.replaceChildren();
    if (!rows.length) {
      const li = document.createElement('li'); li.textContent = 'Le carnet est vide pour l\'instant. Il coud la nuit, quand tu n\'es pas là.'; ol.append(li); return;
    }
    rows.slice().reverse().forEach((r, i, all) => {
      const li = document.createElement('li'), b = document.createElement('b');
      b.textContent = `${r.jour} · ${r.tenue}`; li.append(b, document.createTextNode(r.texte));
      if (i === 0 || all[i - 1].tenue !== r.tenue) li.classList.add('dr-fini');
      ol.append(li);
    });
  }
  function carnet(on) {
    const el = $('dr-carnet'), vis = on === undefined ? el.hidden : on;
    el.hidden = !vis;
    $('dr-carnet-btn').classList.toggle('dr-on', vis);
    if (vis) remplirCarnet();
  }
  $('dr-carnet-btn').addEventListener('click', e => { carnet(); e.currentTarget.blur(); });

  window.addEventListener('phospho:dressing', e => { vue = e.detail; if (open) majTout(); });

  window.dressing = { show, hide, toggle, get open() { return open; }, choisir: k => choisir(k), get selection() { return cintres[sel] ? cintres[sel].id : null; },
    calcul: { place, PAR_MUR, PREMIERE, ECART, PORTANT } };
  // ── Touches ── H : ouvrir ou fermer. Dans le dressing : ← → choisir, Entrée porter, Retour arrière rendre le choix, N carnet,
  // K le bas (pantalon ou kilt), R passer dans la chambre (sa touche arrive juste après), Échap fermer le carnet puis la pièce.
  window.addEventListener('keydown', e => {
    if (e.repeat || e.ctrlKey || e.altKey || e.metaKey) return;
    if (e.target && e.target.closest && e.target.closest('input, select, textarea, [contenteditable]')) return;
    if (window.generique && window.generique.open) return;
    const k = (e.key || '').toLowerCase(), stop = () => { e.preventDefault(); e.stopImmediatePropagation(); };
    if (k === 'h') { stop(); toggle(); return; }
    if (!open || busy) return;
    if (k === 'escape') { stop(); $('dr-carnet').hidden ? hide() : carnet(false); }
    else if (k === 'arrowright' || k === 'arrowdown') { stop(); choisir(sel + 1); }
    else if (k === 'arrowleft' || k === 'arrowup') { stop(); choisir(sel - 1); }
    else if (k === 'enter') { stop(); porter(); }
    else if (k === 'backspace') { stop(); rendre(); }
    else if (k === 'n') { stop(); carnet(); }
    else if (k === 'k') { stop(); changerBas(); }
    else if (k === 'r') finish();
  }, true);
})();
