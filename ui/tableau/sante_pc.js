// ── 04 Santé du PC (panneau de contrôle) : /api/pc toutes les 2 s, seulement quand ce panneau est affiché ──
const pcRate = b => b == null ? '—' : b >= 1048576 ? (b / 1048576).toFixed(1).replace('.', ',') + ' Mo/s' : Math.round(b / 1024) + ' Ko/s';
const pcUp = s => { if (!s) return ''; const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60); return (d ? d + ' j ' : '') + h + ' h ' + String(m).padStart(2, '0'); };
const pcNum = (x, dec) => x == null ? '—' : (+x).toFixed(dec).replace('.', ',');
function pcGauge(id, pct, sub, hot, subHot) {
  const g = document.getElementById(id); if (!g) return;
  g.querySelector('b').textContent = pct == null ? '—' : Math.round(pct) + '%';
  g.querySelector('em').style.setProperty('--f', pct == null ? 0 : Math.max(0, Math.min(1, pct / 100)));
  const sm = g.querySelector('small'); sm.textContent = sub || ' '; sm.classList.toggle('hot', !!subHot);
  g.classList.toggle('hot', !!hot);
}
function pcChart(hist) {
  const svg = document.getElementById('pc-chart'), NS = 'http://www.w3.org/2000/svg';
  svg.replaceChildren();
  [25, 50, 75].forEach(v => { const l = document.createElementNS(NS, 'line'); l.setAttribute('class', 'grid'); l.setAttribute('x1', 0); l.setAttribute('x2', 300); l.setAttribute('y1', 100 - v); l.setAttribute('y2', 100 - v); svg.append(l); });
  [['ram', hist.ram || [], false], ['gpu', hist.gpu || [], false], ['cpu', hist.cpu || [], true]].forEach(([cls, arr, area]) => {
    const n = arr.length; if (n < 2) return;
    const pts = []; arr.forEach((v, i) => { if (v != null) pts.push(((90 - n + i) / 89 * 300).toFixed(1) + ',' + (100 - Math.max(0, Math.min(100, v))).toFixed(1)); });
    if (pts.length < 2) return;
    if (area) { const a = document.createElementNS(NS, 'polygon'); a.setAttribute('class', cls + '-a'); a.setAttribute('points', pts[0].split(',')[0] + ',100 ' + pts.join(' ') + ' ' + pts[pts.length - 1].split(',')[0] + ',100'); svg.append(a); }
    const l = document.createElementNS(NS, 'polyline'); l.setAttribute('class', cls); l.setAttribute('points', pts.join(' ')); svg.append(l);
  });
}
function renderPcPanel(d) {
  const st = document.getElementById('pc-status');
  if (!d || !d.ok) { st.textContent = d && d.error ? d.error : 'Mesures indisponibles'; return; }
  const c = d.cpu || {}, g = d.gpu, r = d.ram || {};
  st.textContent = [g && g.name ? g.name.replace(/^NVIDIA\s+(GeForce\s+)?/i, '') : '', d.uptime_s ? 'allumé depuis ' + pcUp(d.uptime_s) : ''].filter(Boolean).join(' · ');
  pcGauge('pc-g-cpu', c.pct, [c.freq_mhz ? pcNum(c.freq_mhz / 1000, 1) + ' GHz' : '', c.temp != null ? Math.round(c.temp) + ' °C' : ''].filter(Boolean).join(' · '), c.pct >= 90, c.temp >= 85);
  if (g) pcGauge('pc-g-gpu', g.util, [g.temp != null ? Math.round(g.temp) + ' °C' : '', g.power_w != null ? Math.round(g.power_w) + ' W' : ''].filter(Boolean).join(' · '), g.util >= 97, g.temp >= 83);
  else pcGauge('pc-g-gpu', null, d.gpu_source ? 'lecture en cours' : 'nvidia-smi absent');
  pcGauge('pc-g-ram', r.pct, r.used_gb != null ? pcNum(r.used_gb, 1) + ' / ' + Math.round(r.total_gb) + ' Go' : '', r.pct >= 90);
  if (g && g.vram_total_mb) { const p = 100 * g.vram_used_mb / g.vram_total_mb; pcGauge('pc-g-vram', p, pcNum(g.vram_used_mb / 1024, 1) + ' / ' + Math.round(g.vram_total_mb / 1024) + ' Go', p >= 95); }
  else pcGauge('pc-g-vram', null, '');
  pcChart(d.hist || {});
  // Un bâton par cœur
  const cores = c.cores || [], box = document.getElementById('pc-cores');
  if (box.children.length !== cores.length) { box.replaceChildren(); cores.forEach(() => { const i = document.createElement('i'); i.append(document.createElement('em')); box.append(i); }); }
  cores.forEach((v, k) => { const i = box.children[k]; i.firstChild.style.setProperty('--f', Math.max(0, Math.min(1, (v || 0) / 100))); i.classList.toggle('hot', v >= 90); i.title = 'Cœur ' + (k + 1) + ' · ' + Math.round(v || 0) + '%'; });
  document.getElementById('pc-cores-l').textContent = cores.length ? cores.length + ' cœurs' : 'Cœurs';
  // Disques
  const dk = document.getElementById('pc-disks'); dk.replaceChildren();
  (d.disks || []).slice(0, 4).forEach(x => {
    const row = document.createElement('div'); row.className = 'pc-disk' + (x.pct >= 90 ? ' hot' : '');
    row.title = x.mount + ' · ' + x.used_gb + ' Go utilisés sur ' + x.total_gb + ' Go';
    const bar = document.createElement('i'), em = document.createElement('em'); em.style.setProperty('--f', Math.max(0, Math.min(1, x.pct / 100))); bar.append(em);
    const v = document.createElement('b'); v.textContent = x.pct + '% · ' + (x.total_gb - x.used_gb) + ' Go libres';
    row.append(x.mount, bar, v); dk.append(row);
  });
  // Réseau, lecture / écriture disque, processus le plus gourmand, Valorant ou ventilateur GPU
  const kv = document.getElementById('pc-kv'); kv.replaceChildren();
  const cell = (k, v, t) => { const e = document.createElement('div'); const dt = document.createElement('dt'); dt.textContent = k; const dd = document.createElement('dd'); dd.textContent = v; if (t) e.title = t; e.append(dt, dd); kv.append(e); };
  cell('Réseau', d.net ? '↓ ' + pcRate(d.net.down_bps) + '  ↑ ' + pcRate(d.net.up_bps) : '—');
  cell('Disques', d.disk_io ? 'lu ' + pcRate(d.disk_io.read_bps) + ' · écrit ' + pcRate(d.disk_io.write_bps) : '—');
  const top = (d.procs || [])[0];
  cell('Le plus gourmand', top ? top.name + ' · ' + pcNum(top.cpu, 1) + '% · ' + pcNum(top.ram_mb / 1024, 1) + ' Go' : '—',
    (d.procs || []).slice(0, 5).map(p => p.name + ' ' + pcNum(p.cpu, 1) + '% · ' + pcNum(p.ram_mb / 1024, 1) + ' Go').join('\n'));
  if (d.game) cell('Valorant', 'CPU ' + pcNum(d.game.cpu, 1) + '% · ' + pcNum(d.game.ram_mb / 1024, 1) + ' Go');
  else if (g) cell('GPU', [g.fan_pct != null ? 'ventilo ' + g.fan_pct + '%' : '', g.clock_mhz ? g.clock_mhz + ' MHz' : ''].filter(Boolean).join(' · ') || '—');
}
let pcPanelBusy = false;
async function pollPcPanel() {
  if (pcPanelBusy || document.hidden || document.body.classList.contains('valo-show')) return;
  pcPanelBusy = true;
  try { const r = await fetch('/api/pc', { cache: 'no-store' }); if (r.ok) renderPcPanel(await r.json()); } catch (e) { /* serveur pas encore prêt */ }
  pcPanelBusy = false;
}
pollPcPanel();
setInterval(pollPcPanel, 2000);
