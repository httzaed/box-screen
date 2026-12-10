(function () {
  // ── Le chantier de Phospho (phospho_inventions.py) : son invention en cours, nuit après nuit ──
  // Un panneau en haut à gauche du labo : le plan qui se dessine (un morceau par nuit), les pièces arrivées,
  // l'indice de la dernière nuit. Le nom de l'invention n'arrive jamais avant la fin (le serveur ne le donne pas).
  // En ouvrant le labo, Phospho dit une fois ce qu'il a fait cette nuit (ou annonce l'invention finie).
  const root = document.getElementById('labo');
  if (!root) return;
  const box = document.createElement('div');
  box.className = 'lb-hud lb-inv'; box.id = 'lb-inv'; box.hidden = true;
  box.setAttribute('role', 'status'); box.setAttribute('aria-live', 'polite');
  root.appendChild(box);
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const TRAIT = /^[MmLlHhVvQqAaZzCcSsTt0-9 .,-]*$/;           // seulement des chemins SVG : rien d'autre ne passe

  // Le plan : la grille du papier, puis les traits déjà posés (le dernier en clair : c'est celui de la nuit)
  function plan(traits, neuf) {
    let g = '';
    for (let x = 10; x < 200; x += 10) g += `<line class="g" x1="${x}" y1="0" x2="${x}" y2="120"/>`;
    for (let y = 10; y < 120; y += 10) g += `<line class="g" x1="0" y1="${y}" x2="200" y2="${y}"/>`;
    const tr = (traits || []).filter(t => typeof t === 'string' && TRAIT.test(t))
      .map((t, i, all) => `<path class="tr${neuf && i === all.length - 1 ? ' neuf' : ''}" d="${t}"/>`).join('');
    const vide = tr ? '' : '<text x="100" y="62" text-anchor="middle">plan vierge</text>';
    return `<svg class="lb-inv-plan" viewBox="0 0 200 120" aria-hidden="true">${g}${tr}${vide}</svg>`;
  }

  let dejaRendu = '';
  function rendu(v) {
    const k = JSON.stringify([v && v.chantier, v && v.finies]);
    if (k === dejaRendu) return;                               // rien de neuf : on ne touche pas au panneau
    dejaRendu = k;
    const ch = v && v.chantier, finies = (v && v.finies) || [];
    if (!ch && !finies.length) { box.hidden = true; box.innerHTML = ''; return; }
    let html;
    if (ch) {
      const titre = ch.nuit ? `nuit ${ch.nuit} sur ${ch.nuits}` : 'pas commencé';
      html = `<div class="lb-inv-t">Chantier secret <span>${esc(titre)}</span></div>` + plan(ch.plan, true);
      if (ch.pieces && ch.pieces.length) html += `<ul class="lb-inv-p">${ch.pieces.map(p => `<li>${esc(p)}</li>`).join('')}</ul>`;
      const mot = ch.attente ? 'Il attend sa dernière pièce.' : ch.indice ? `« ${ch.indice} »` : 'Il prépare quelque chose. Reviens demain.';
      html += `<p class="lb-inv-i">${esc(mot)}</p>`;
      if (finies.length) html += `<p class="lb-inv-f">Déjà inventé : ${finies.map(f => esc(f.nom)).join(', ')}</p>`;
    } else {
      const f = finies[finies.length - 1];
      html = `<div class="lb-inv-t">${esc(f.nom)} <span>inventée</span></div>` + plan(f.plan, false)
        + (finies.length > 1 ? `<p class="lb-inv-f">Aussi : ${finies.slice(0, -1).map(x => esc(x.nom)).join(', ')}</p>` : '');
    }
    box.innerHTML = html;
    box.hidden = false;
  }

  // Ce qu'il dit en ouvrant le labo : une seule fois (le serveur le note quand la bulle est passée)
  let ditA = '';
  function dire(v) {
    const d = v && v.dire;
    if (!d || !d.texte || d.cle === ditA) return;
    setTimeout(() => {
      if (root.hidden || !(window.phospho && typeof window.phospho.dire === 'function')) return;
      ditA = d.cle;
      window.phospho.dire(d.texte, d.fini ? 12000 : 9000);
      fetch('/api/phospho/inventions/vu', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ cle: d.cle }) }).catch(() => {});
    }, 1800);                                                   // après l'entrée dans la pièce
  }

  async function charger() {
    let v = null;
    try { const r = await fetch('/api/phospho/inventions', { cache: 'no-store' }); if (r.ok) v = await r.json(); } catch (_) {}
    if (!v) return;
    rendu(v);
    dire(v);
  }
  // Le labo vient de s'ouvrir (piece.js enlève « hidden ») : on relit le chantier
  new MutationObserver(() => { if (!root.hidden) charger(); }).observe(root, { attributes: true, attributeFilter: ['hidden'] });
  window.inventions = { charger, rendu, plan };
})();
