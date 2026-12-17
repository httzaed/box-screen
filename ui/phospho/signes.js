  // ── Les signes (17 décembre) ── Skip et Phospho se parlent dans leur langue à eux (skip_langue.py, chambre/langue.js).
  // Ici, la part de Phospho : chaque signe s'allume sur son écran, à la place de son visage, et reste un moment au-dessus de
  // sa tête. Ce que les signes veulent dire n'est jamais dans la page : c'est à Hedi de le trouver.
  // Test : node --test test_phosphor_langue.cjs
  const signesEl = document.createElement('div');
  signesEl.id = 'phospho-signes'; signesEl.setAttribute('aria-hidden', 'true');
  document.body.appendChild(signesEl);
  const signeFace = faces.signe && faces.signe.querySelector('path');
  const sgn = { n: 0, on: false };
  // Il peut parler par signes : visible, réveillé, pas tenu, pas en partie, sans bulle ni voix, pas au thérémine ni caché
  const signesLibre = () => !!signeFace && !root.hidden && !document.hidden && !visiting && !lit.dort && !lyr.on && !dragging && !splash && !th.on && !cache.on && !ccOn()
    && !gameForMood() && !voicePhase.replace('repos', '') && !bulle.classList.contains('on') && voiceLevel() === null;
  function signesPlace() {
    const l = signesEl.offsetWidth, h = signesEl.offsetHeight;
    signesEl.style.left = clamp(pos.x + W * 200 / 420 - l / 2, 8, Math.max(8, innerWidth - l - 8)) + 'px';
    signesEl.style.top = clamp(pos.y + W * 30 / 420 - h, 8, innerHeight - h - 8) + 'px';
  }
  function signesFin() {
    sgn.n++; sgn.on = false;
    signesEl.classList.remove('on');
    if (reaction && reaction.face === 'signe') reaction = null;
  }
  // liste : [{ trait, sens }]. Un signe toutes les « pas » ms. Rend une promesse : vrai s'il a pu aller au bout.
  async function signesDire(liste, pas) {
    if (!signesLibre()) return false;
    signesFin();
    const n = sgn.n;
    sgn.on = true;
    signesEl.innerHTML = liste.map(s => `<span><svg viewBox="0 0 24 24"><path d="${s.trait}"/><path d="${s.trait}"/></svg><b></b></span>`).join('');
    liste.forEach((s, i) => { signesEl.children[i].lastChild.textContent = s.sens || ''; });
    signesEl.classList.add('on'); signesPlace();
    for (let i = 0; i < liste.length; i++) {
      signeFace.setAttribute('d', liste[i].trait);
      react('signe', 'repos', pas + 200, 2, true, null);
      signesEl.children[i].classList.add('on');
      await new Promise(f => setTimeout(f, pas));
      if (n !== sgn.n) return false;
      if (dragging || root.hidden || voiceLevel() !== null || bulle.classList.contains('on')) { signesFin(); return false; }
    }
    reaction = null;
    setTimeout(() => { if (n === sgn.n) signesFin(); }, 2400);      // ils restent lisibles un peu, puis s'effacent
    return true;
  }
  setInterval(() => { if (sgn.on) signesPlace(); }, 60);
  // Il s'est fait prendre : il regarde ailleurs en sifflotant. Grillé pour de bon (un signe percé) : il sursaute.
  window.phosphoSignes = { dire: signesDire, fin: signesFin, get libre() { return signesLibre(); },
    air: () => react('sifflote', 'poches', 2800, 2, true, null), grille: () => { react('surpris', 'sursaut', 700, 5); setTimeout(() => react('gene', 'gene', 2600, 5), 720); },
    moque: () => react('rire', 'rire', 2200, 5) };
