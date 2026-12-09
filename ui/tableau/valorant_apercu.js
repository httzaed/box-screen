// ── Valorant (client local + HenrikDev) ──────────────────────────────────────
let valState = null;
function valEl(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}
const VAL_RESULTS = { win: ['V', 'win', 'Victoire'], loss: ['D', 'loss', 'Défaite'], draw: ['N', 'draw', 'Égalité'] };
function renderValorant(v) {
  document.querySelectorAll('[data-val-panel]').forEach(b => {
    const on = b.dataset.valPanel === v.panel;
    b.classList.toggle('active', on);
    b.setAttribute('aria-pressed', String(on));
  });

  if (typeof window.valoDashUpdate === 'function') window.valoDashUpdate(v);
}
async function pollValorant() {
  try {
    const r = await fetch('/api/valorant');
    if (!r.ok) return;
    valState = await r.json();
    renderValorant(valState);
  } catch (e) { /* serveur pas encore redémarré */ }
}
function drawValorantPreview(ctx, w, h) {
  const v = valState || {};
  const live = v.live || {};
  const rank = v.rank;
  const acc = v.account || {};
  const disp = "Oxanium, 'JetBrains Mono', Consolas, sans-serif";
  ctx.shadowBlur = 0;
  ctx.fillStyle = '#08080c';
  ctx.fillRect(0, 0, w, h);
  ctx.fillStyle = '#ff4655';
  ctx.fillRect(0, 0, Math.max(2, w * 0.004), h);
  ctx.textBaseline = 'alphabetic';
  ctx.textAlign = 'left';
  ctx.font = `700 ${Math.round(h * 0.09)}px ${disp}`;
  ctx.fillText('VALORANT', w * 0.02, h * 0.9);
  const inMatch = live.state === 'INGAME' || live.state === 'PREGAME';
  ctx.fillStyle = '#ece8e1';
  ctx.font = `700 ${Math.round(h * 0.2)}px ${disp}`;
  ctx.fillText(inMatch ? (live.map || '') : (acc.name || ''), w * 0.02, h * 0.48);
  ctx.fillStyle = '#96969e';
  ctx.font = `${Math.round(h * 0.08)}px ${disp}`;
  ctx.fillText(inMatch ? (live.mode || '') : (acc.tag ? '#' + acc.tag : ''), w * 0.022, h * 0.64);
  if (live.state === 'INGAME' && live.score_ally != null) {
    ctx.font = `700 ${Math.round(h * 0.45)}px ${disp}`;
    ctx.textAlign = 'right'; ctx.fillStyle = '#5affc8';
    ctx.fillText(String(live.score_ally), w / 2 - w * 0.03, h * 0.68);
    ctx.textAlign = 'center'; ctx.fillStyle = '#96969e';
    ctx.fillText(':', w / 2, h * 0.64);
    ctx.textAlign = 'left'; ctx.fillStyle = '#ff4655';
    ctx.fillText(String(live.score_enemy), w / 2 + w * 0.03, h * 0.68);
  } else if (live.state === 'PREGAME') {
    ctx.textAlign = 'center'; ctx.fillStyle = '#ece8e1';
    ctx.font = `700 ${Math.round(h * 0.15)}px ${disp}`;
    ctx.fillText('SÉLECTION D’AGENT', w / 2, h * 0.56);
  } else if ((v.matches || []).length) {
    const m = v.matches[0];
    const res = { win: ['VICTOIRE', '#5aff9f'], loss: ['DÉFAITE', '#ff4655'], draw: ['ÉGALITÉ', '#96969e'] }[m.result] || ['', '#96969e'];
    ctx.textAlign = 'center'; ctx.fillStyle = res[1];
    ctx.font = `700 ${Math.round(h * 0.15)}px ${disp}`;
    ctx.fillText(res[0], w / 2, h * 0.5);
    ctx.fillStyle = '#96969e';
    ctx.font = `${Math.round(h * 0.08)}px ${disp}`;
    ctx.fillText([m.rounds_won != null ? m.rounds_won + '-' + m.rounds_lost : '', m.map].filter(Boolean).join(' · '), w / 2, h * 0.66);
  }
  if (rank) {
    ctx.textAlign = 'right';
    ctx.fillStyle = rank.color || '#8a8f99';
    ctx.font = `700 ${Math.round(h * 0.13)}px ${disp}`;
    ctx.fillText(rank.tier, w * 0.975, h * 0.46);
    if (rank.rr != null) {
      ctx.fillStyle = '#96969e';
      ctx.font = `${Math.round(h * 0.08)}px ${disp}`;
      ctx.fillText(rank.rr + ' RR', w * 0.975, h * 0.62);
    }
  }
  ctx.textAlign = 'left';
}
document.querySelectorAll('[data-val-panel]').forEach(b => b.addEventListener('click', async () => {
  await post('/api/valorant/panel/' + b.dataset.valPanel);
  pollValorant();
}));
pollValorant();
setInterval(pollValorant, 3000);

