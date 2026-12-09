  // ── Santé du PC (GET /api/pc, toutes les 1,5 s tant que le dashboard est affiché) ──
  const fmtRate = b => b == null ? '—' : b >= 1048576 ? (b / 1048576).toFixed(1).replace('.', ',') + ' Mo/s' : Math.round(b / 1024) + ' Ko/s';
  const fmtUp = s => { if (!s) return ''; const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60); return (d ? d + ' j ' : '') + h + ' h ' + String(m).padStart(2, '0'); };
  function gauge(id, pct, sub, hot, subHot) {
    const g = $(id); if (!g) return;
    g.querySelector('b').textContent = pct == null ? '—' : Math.round(pct) + '%';
    g.querySelector('em').style.setProperty('--f', pct == null ? 0 : Math.max(0, Math.min(1, pct / 100)));
    const sm = g.querySelector('small'); sm.textContent = sub || ' '; sm.classList.toggle('hot', !!subHot);
    g.classList.toggle('hot', !!hot);
  }
  function drawPc(hist) {
    const svg = $('vd-pc-chart'), NS = 'http://www.w3.org/2000/svg';
    svg.replaceChildren();
    [25, 50, 75].forEach(v => { const l = document.createElementNS(NS, 'line'); l.setAttribute('class', 'grid'); l.setAttribute('x1', 0); l.setAttribute('x2', 300); l.setAttribute('y1', 100 - v); l.setAttribute('y2', 100 - v); svg.append(l); });
    [['gpu', hist.gpu || []], ['cpu', hist.cpu || []]].forEach(([cls, arr]) => {
      const n = arr.length; if (n < 2) return;
      const pts = []; arr.forEach((v, i) => { if (v != null) pts.push((i / (90 - 1) * 300 + (90 - n) / (90 - 1) * 300).toFixed(1) + ',' + (100 - Math.max(0, Math.min(100, v))).toFixed(1)); });
      if (pts.length < 2) return;
      const a = document.createElementNS(NS, 'polygon'); a.setAttribute('class', cls + '-a');
      a.setAttribute('points', pts[0].split(',')[0] + ',100 ' + pts.join(' ') + ' ' + pts[pts.length - 1].split(',')[0] + ',100'); svg.append(a);
      const l = document.createElementNS(NS, 'polyline'); l.setAttribute('class', cls); l.setAttribute('points', pts.join(' ')); svg.append(l);
    });
  }
  function renderPc(d) {
    if (!d || !d.ok) { txt('vd-pc-src', d && d.error ? d.error : 'Mesures indisponibles'); return; }
    const c = d.cpu || {}, g = d.gpu, r = d.ram || {};
    gauge('vd-g-cpu', c.pct, [c.freq_mhz ? (c.freq_mhz / 1000).toFixed(1).replace('.', ',') + ' GHz' : '', c.temp != null ? Math.round(c.temp) + ' °C' : ''].filter(Boolean).join(' · '), c.pct >= 90, c.temp >= 85);
    if (g) gauge('vd-g-gpu', g.util, [g.temp != null ? Math.round(g.temp) + ' °C' : '', g.power_w != null ? Math.round(g.power_w) + ' W' : ''].filter(Boolean).join(' · '), g.util >= 97, g.temp >= 83);
    else gauge('vd-g-gpu', null, d.gpu_source ? 'lecture en cours' : 'nvidia-smi absent');
    gauge('vd-g-ram', r.pct, r.used_gb != null ? String(r.used_gb).replace('.', ',') + ' / ' + Math.round(r.total_gb) + ' Go' : '', r.pct >= 90);
    if (g && g.vram_total_mb) { const p = 100 * g.vram_used_mb / g.vram_total_mb; gauge('vd-g-vram', p, (g.vram_used_mb / 1024).toFixed(1).replace('.', ',') + ' / ' + Math.round(g.vram_total_mb / 1024) + ' Go', p >= 95); }
    else gauge('vd-g-vram', null, '');
    drawPc(d.hist || {});
    const foot = $('vd-pc-foot'); foot.replaceChildren();
    const cell = (label, value) => { const e = el('div'); e.append(label); e.append(el('b', '', value)); foot.append(e); };
    const disk = (d.disks || [])[0];
    cell('Disque ' + (disk ? disk.mount : ''), disk ? disk.pct + '% · ' + disk.used_gb + ' / ' + disk.total_gb + ' Go' : '—');
    cell('Réseau', d.net ? '↓ ' + fmtRate(d.net.down_bps) + ' ↑ ' + fmtRate(d.net.up_bps) : '—');
    const top = (d.procs || [])[0];
    cell('Le plus gourmand', top ? top.name + ' · ' + String(top.cpu).replace('.', ',') + '%' : '—');
    const gm = d.game;
    txt('vd-pc-src', gm ? 'Valorant : CPU ' + String(gm.cpu).replace('.', ',') + '% · ' + (gm.ram_mb / 1024).toFixed(1).replace('.', ',') + ' Go' : (d.uptime_s ? 'Allumé depuis ' + fmtUp(d.uptime_s) : ''));
  }
  let pcBusy = false;
  async function pollPc() {
    if (pcBusy || document.hidden || !body.classList.contains('valo-show')) return;
    pcBusy = true;
    try { const r = await fetch('/api/pc', { cache: 'no-store' }); if (r.ok) { const d = await r.json(); renderPc(d); window.valoWatchPc(d); } } catch (e) {}
    pcBusy = false;
  }
  setInterval(pollPc, 1500);

  $('vd-exit').addEventListener('click', () => setShow(false));
  $('valo-back').addEventListener('click', () => setShow(true));
  // Touche V : passer du dashboard Valorant au dashboard classique et inversement (quand le jeu est ouvert)
  window.addEventListener('keydown', e => {
    if (e.key.toLowerCase() !== 'v' || e.ctrlKey || e.altKey || e.metaKey || e.repeat) return;
    if (e.target.closest('input, select, textarea, [contenteditable]') || document.querySelector('dialog[open]')) return;
    if (!active) return;
    e.preventDefault();
    setShow(!showDash);
  });
  $('vd-refresh').addEventListener('click', async () => {
    try { await fetch('/api/valorant/refresh', { method: 'POST' }); } catch (e) {}
    setTimeout(() => { if (typeof pollValorant === 'function') pollValorant(); }, 4000);
  });
  if (valState) window.valoDashUpdate(valState);
})();
