  // ── La télé de Phospho (11 décembre) : un vieux poste sur un petit meuble, entre les deux plantes de droite (choix
  // de Hedi). Dessus, c'est toi, en direct ──
  // La caméra 4K (les yeux de Phospho, phospho_vue.py) réduit l'image en TELE_L x TELE_H cases, un chiffre de 0 (noir) à 9
  // (clair) par case. Chambre ouverte, drawTele() lit GET /api/vue/tele à chaque tour (250 ms, timer d'ouverture.js) et
  // dessine les cases en caractères, couleur du thème, sur un fond qui brille (13 décembre : 96 x 72 cases, zoom sur
  // ton visage côté worker, image plus claire). Pas d'image (regard éteint, partie de
  // Valorant, Hedi parti) : de la neige en caractères. Rien n'est gardé : la page ne garde que la dernière image.
  const TELE_RAMPE = ' .,:;-=+*#', TELE_CASE = 8;
  // Un chiffre → [caractère, nuance de 0 à 3] (quatre nuances, comme un vieil écran vert).
  const teleCase = d => { const n = Math.max(0, Math.min(9, Number(d) || 0)); return [TELE_RAMPE[n], n < 3 ? 0 : n < 6 ? 1 : n < 8 ? 2 : 3]; };
  // La réponse du serveur → la grille à dessiner, ou null (neige) si elle est absente ou abîmée.
  const teleImage = r => r && r.signal === true && Number.isInteger(r.l) && Number.isInteger(r.h) && r.l > 0 && r.h > 0
    && r.l <= 96 && r.h <= 72 && typeof r.g === 'string' && r.g.length === r.l * r.h && /^[0-9]+$/.test(r.g) ? r : null;
  // Petit meuble en bois qui surélève le poste, entre le monstera (50 % + 290 px) et le ficus (100 % - 230 px), contre la baie.
  // Poste à tube : écran 4/3 à gauche, deux boutons à droite, antennes « oreilles de lapin ».
  box('calc(50% + 470px)', 210, 8, 80, -586, 104, 'var(--t4)', 'var(--t3)', 'var(--t3)');               // plateau
  for (const [lx, lz] of [[474, -590], [668, -590], [474, -656], [668, -656]]) box(`calc(50% + ${lx}px)`, 8, 104, 8, lz, 0, 'var(--t2)', 'var(--t2)');
  box('calc(50% + 478px)', 194, 6, 70, -592, 30, 'var(--t3)', 'var(--t2)', 'var(--t2)');                // tablette du bas
  const tv = box('calc(50% + 482px)', 186, 134, 84, -594, 112, 'var(--t3)', 'linear-gradient(var(--t3),var(--t2))', 'var(--t2)');
  tv.classList.add('ch-tele');
  tv.dataset.k = 'tele';
  tv.innerHTML = '<span class="ch-tele-ecran"><canvas width="0" height="0"></canvas><i class="ch-tele-lignes"></i></span>'
    + '<span class="ch-tele-bouton" style="top:26px"></span><span class="ch-tele-bouton" style="top:58px"></span>'
    + '<span class="ch-tele-grille"></span>';
  mk({ left: 'calc(50% + 543px)', bottom: '246px', width: '64px', height: '58px', transform: 'translateZ(-636px)' }, 'ch-flat').innerHTML =
    '<svg viewBox="0 0 64 58" width="100%" height="100%"><path d="M32 56 L6 2 M32 56 L60 8" style="fill:none;stroke:var(--t5);stroke-width:2;stroke-linecap:round"/>'
    + '<circle cx="6" cy="2" r="2.5" style="fill:var(--t7)"/><circle cx="60" cy="8" r="2.5" style="fill:var(--t7)"/>'
    + '<path d="M22 58 Q32 46 42 58 Z" style="fill:var(--t3)"/></svg>';
  const teleCv = tv.querySelector('canvas');
  let teleDerniere = null, teleRecue = 0, teleEnCours = false, teleLigne = '';
  // Fond lumineux : une case = un pixel d'une petite toile, agrandie sans lissage sous les caractères.
  const teleFond = document.createElement('canvas');
  const TELE_ALPHA = d => d <= 0 ? 0 : .38 + .62 * d / 9;      // 10 nuances, les sombres restent visibles
  function teleDessiner(img) {
    const l = img ? img.l : 96, h = img ? img.h : 72;
    if (teleCv.width !== l * TELE_CASE || teleCv.height !== h * TELE_CASE) { teleCv.width = l * TELE_CASE; teleCv.height = h * TELE_CASE; }
    if (teleFond.width !== l || teleFond.height !== h) { teleFond.width = l; teleFond.height = h; }
    const ctx = teleCv.getContext('2d'), sig = getComputedStyle(root).getPropertyValue('--sig').trim() || '#2bff88';
    const chiffres = new Uint8Array(l * h);
    for (let i = 0; i < l * h; i++) chiffres[i] = img ? Math.max(0, Math.min(9, img.g.charCodeAt(i) - 48))
      : (Math.random() < .55 ? 0 : 1 + Math.floor(Math.random() * 9));   // neige
    const fctx = teleFond.getContext('2d'), fond = fctx.createImageData(l, h);
    for (let i = 0; i < l * h; i++) { const v = chiffres[i] * 255 / 9; fond.data[i * 4] = fond.data[i * 4 + 1] = fond.data[i * 4 + 2] = v; fond.data[i * 4 + 3] = 255; }
    fctx.putImageData(fond, 0, 0);
    ctx.globalAlpha = 1; ctx.globalCompositeOperation = 'source-over';
    ctx.fillStyle = '#000'; ctx.fillRect(0, 0, teleCv.width, teleCv.height);
    ctx.imageSmoothingEnabled = false;
    ctx.globalAlpha = .55; ctx.drawImage(teleFond, 0, 0, teleCv.width, teleCv.height);   // le fond en gris
    ctx.globalAlpha = 1; ctx.globalCompositeOperation = 'multiply';                       // teinté du thème
    ctx.fillStyle = sig; ctx.fillRect(0, 0, teleCv.width, teleCv.height);
    ctx.globalCompositeOperation = 'source-over';
    ctx.font = '700 ' + (TELE_CASE + 2) + 'px "JetBrains Mono",monospace'; ctx.textBaseline = 'top'; ctx.fillStyle = sig;
    for (let y = 0; y < h; y++) for (let x = 0; x < l; x++) {
      const d = chiffres[y * l + x];
      if (!d) continue;
      ctx.globalAlpha = TELE_ALPHA(d);
      ctx.fillText(teleCase(d)[0], x * TELE_CASE, y * TELE_CASE);
    }
    ctx.globalAlpha = 1;
  }
  function teleEtat(r) {
    const ligne = teleImage(r) ? 'En direct : toi, vu par les yeux de Phospho'
      : r && r.partie ? 'En pause pendant ta partie'
      : r && r.regard ? 'De la neige : tu n\'es pas devant l\'écran'
      : 'De la neige : appuie sur O pour allumer les yeux de Phospho';
    if (ligne !== teleLigne) { teleLigne = ligne; setObj('tele', true, ligne); tv.title = 'La télé de Phospho. ' + ligne + '.'; }
  }
  // À chaque tour du timer de la chambre : une image (ou de la neige), et l'hologramme suit le thème.
  function drawTele() {
    holoSuitTheme();
    if (!open || document.hidden) return;
    teleDessiner(performance.now() - teleRecue < 1500 ? teleDerniere : null);   // jamais une vieille image à la réouverture
    if (teleEnCours) return;
    teleEnCours = true;
    fetch('/api/vue/tele', { cache: 'no-store' })
      .then(r => r.ok ? r.json() : null, () => null)
      .then(r => { teleDerniere = teleImage(r); teleRecue = performance.now(); teleEtat(r); }, () => { teleDerniere = null; })
      .finally(() => { teleEnCours = false; });
  }

