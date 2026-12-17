// ── 3D Case Component ────────────────────────────────────────────────────────────

const pc3d = document.getElementById('pc3d');
const pc3dwrap = document.getElementById('pc3dwrap');
const casePreview = {x:-14,y:20,zoom:.64,auto:true,interior:true,explode:false,speed:5,drag:false};
function update3DCase() {} // Colors are read from live state by the preview renderer.
(() => {
const CW = 6;
const W = 264, D = 216, H = 462; // px : façade 44 col, profondeur 36 col, hauteur 42 lignes
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const hexA = (h, a) => h + Math.round(clamp(a, 0, 1) * 255).toString(16).padStart(2, '0');
const fillBg = (v, min, max) => { const p = ((v - min) / (max - min)) * 100; return `linear-gradient(90deg,#2bff88 ${p}%,#12301f ${p}%)`; };

// ── grille ASCII ──
function grid(c, r, hpx) { const ch = [], st = []; for (let y = 0; y < r; y++) { ch.push(Array(c).fill(' ')); st.push(Array(c).fill('')); } return { c, r, lh: hpx / r, ch, st }; }
function put(g, x, y, s, st) { const a = [...s]; for (let i = 0; i < a.length; i++) { const X = x + i; if (y < 0 || y >= g.r || X < 0 || X >= g.c || a[i] === '¤') continue; g.ch[y][X] = a[i]; g.st[y][X] = typeof st === 'function' ? st(X, y) : st; } }
const vput = (g, x, y, s, st) => [...s].forEach((c, i) => put(g, x, y + i, c, st));
const mid = (g, y, s, st) => put(g, Math.floor((g.c - [...s].length) / 2), y, s, st);
const ledV = (x, y) => 'L' + (y % 12);
const ledH = (x, y) => 'L' + (x % 12);
function box(g, st, x0 = 0, y0 = 0, w = g.c, h = g.r, k = '┌┐└┘─│') { put(g, x0, y0, k[0] + k[4].repeat(w - 2) + k[1], st); for (let y = y0 + 1; y < y0 + h - 1; y++) { put(g, x0, y, k[5], st); put(g, x0 + w - 1, y, k[5], st); } put(g, x0, y0 + h - 1, k[2] + k[4].repeat(w - 2) + k[3], st); }
const ROUND = '╭╮╰╯─│';

// Ventilateur à anneau ARGB : cercle tracé en caractères selon la tangente, pales tournantes, moyeu.
function ringFan(g, cx, cy, R, i, fr, hubGlow) {
  const lh = g.lh, rx = R / CW + 2, ry = R / lh + 2, rot = fr * 0.32, sec = (2 * Math.PI) / 7;
  for (let y = Math.floor(cy - ry); y <= Math.ceil(cy + ry); y++) for (let x = Math.floor(cx - rx); x <= Math.ceil(cx + rx); x++) {
    if (x < 0 || y < 0 || x >= g.c || y >= g.r) continue;
    const dx = (x + 0.5 - cx) * CW, dy = (y + 0.5 - cy) * lh, d = Math.hypot(dx, dy) / R, a = Math.atan2(dy, dx);
    const co = Math.abs(Math.cos(a)), si = Math.abs(Math.sin(a));
    const half = 0.5 * (co * CW + si * lh) / R;
    const sq = Math.max(Math.abs(dx), Math.abs(dy)) / R;
    if (Math.abs(d - 1) < half) {
      const c = si > 0.9 ? '─' : co > 0.9 ? '│' : (Math.sin(a) * Math.cos(a) > 0 ? '╲' : '╱');
      const seg = Math.floor(((a + Math.PI) / (2 * Math.PI)) * 8) % 8;
      g.ch[y][x] = c; g.st[y][x] = 'r' + i + '_' + seg;
    } else if (d < 1 - half && d > (hubGlow ? 0.42 : 0.26)) {
      const m = (((a - rot) % sec) + sec) % sec;
      if (m < 0.34) { g.ch[y][x] = R < 50 ? (m < 0.17 ? '░' : '·') : (m < 0.17 ? '▒' : '░'); g.st[y][x] = 'b' + i; }
      else if (m < 0.5) { g.ch[y][x] = '·'; g.st[y][x] = 'd' + i; }
    } else if (d <= (hubGlow ? 0.42 : 0.26)) {
      if (hubGlow) { g.ch[y][x] = d > 0.22 ? '█' : d > 0.12 ? '▓' : '◉'; g.st[y][x] = d > 0.12 ? 'h' + i : 'pnl'; }
      else { g.ch[y][x] = d < 0.12 ? '◉' : '▒'; g.st[y][x] = d < 0.12 ? 'wht' : 'pnl'; }
    } else if (sq > 1.1 && sq < 1.1 + 1.2 * lh / R && d > 1.1) { g.ch[y][x] = '·'; g.st[y][x] = 'pnl'; }
  }
}

function buildFaces(fr, interior, scroll) {
  const F = {};
  // Vitre façade : cadre fin blanc, bandeau LED vertical sur l'arête droite, reflets.
  let g = grid(44, 42, H);
  put(g, 0, 0, '┌' + '─'.repeat(41), 'wht'); put(g, 0, 41, '└' + '─'.repeat(41), 'wht');
  for (let y = 1; y < 41; y++) put(g, 0, y, '│', 'wht');
  for (let y = 0; y < 42; y++) { put(g, 42, y, '┃', ledV); put(g, 43, y, '│', 'wht'); }
  put(g, 1, 0, '━'.repeat(40), ledH);
  for (const d of [6, 9, 30]) for (let y = 3; y < 38; y++) { if ((y + d) % 5 === 0) continue; put(g, d + Math.floor((38 - y) / 2.6), y, '╱', 'gl'); }
  if (!interior) { mid(g, 20, 'THERMALRIGHT', 'hi'); }
  F.front = g;

  // Paroi du fond (intérieur) : carte mère au centre, 24 broches + peigne blanc, 3 ventilateurs empilés à droite.
  g = grid(44, 42, H);
  mid(g, 1, '▔ THERMALRIGHT ▔', 'txt');
  box(g, 'pnl', 7, 5, 21, 32);
  for (let y = 6; y < 12; y++) put(g, 8, y, '▓▓▓', 'pnl');
  put(g, 11, 6, '▀▀▀▀▀▀▀▀▀▀', 'pnl');
  for (const x of [22, 24]) { put(g, x, 7, '▄', 'L' + (x % 12)); for (let y = 8; y < 20; y++) put(g, x, y, '▓', 'ram'); }
  vput(g, 23, 9, 'FURY', 'wht'); vput(g, 25, 10, 'DDR4', 'txt');
  put(g, 9, 21, '▪▪▪▪▪▪ M.2', 'dim');
  put(g, 8, 23, '═'.repeat(19), 'dim'); put(g, 8, 31, '═'.repeat(19), 'dim');
  put(g, 18, 33, '■■ PCH', 'dim');
  for (let y = 11; y < 22; y++) put(g, 27, y, '▐', 'wht');
  for (let k = 0; k < 5; k++) for (let y = 29; y < 36; y++) put(g, 14 + k + (y - 29) * 2, y, '╲', 'wht');
  put(g, 27, 36, '╰═══', 'wht');
  for (let y = 5; y < 41; y++) put(g, 28, y, (y % 4 === 0) ? '╞═╡' : '│ │', 'wht');
  for (let y = 7; y < 39; y += 4) put(g, 29, y, '╳', 'txt');
  for (let y = 0; y < 42; y++) put(g, 31, y, '┊', 'pnl');
  [8.5, 18.5, 28.5].forEach((cy, j) => ringFan(g, 37, cy, 46, 2 + j, fr + j * 2, false));
  F.back = g;

  // Paroi droite (intérieur) : tôle lisse.
  g = grid(36, 42, H);
  for (let y = 0; y < 42; y++) { put(g, 0, y, '│', 'pnl'); put(g, 35, y, '│', 'pnl'); }
  for (let y = 4; y < 40; y += 6) for (let x = 5; x < 32; x += 9) put(g, x, y, '·', 'pnl');
  F.rightIn = g;

  // Paroi gauche (arrière) : 2 ventilateurs + grille perforée.
  g = grid(36, 42, H); box(g, 'wht', 0, 0, 36, 42, ROUND);
  [8, 21].forEach((cy, j) => ringFan(g, 18, cy, 64, j, fr + j * 3, false));
  for (let y = 29; y < 40; y++) for (let x = 3; x < 33; x++) put(g, x, y, (x + y) % 2 ? '∙' : ' ', 'mesh');
  F.left = g;

  // Sol intérieur : 3 ventilateurs à moyeu lumineux.
  g = grid(44, 20, D);
  for (let y = 1; y < 19; y += 3) for (let x = 2; x < 42; x += 4) put(g, x, y, '·', 'pnl');
  [8, 22, 36].forEach((cx, j) => ringFan(g, cx, 10, 40, 5 + j, fr + j * 3 + 1, true));
  F.floor = g;

  // Extérieur : dessus, arrière, côté droit, dessous.
  g = grid(44, 20, D); box(g, 'wht', 0, 0, 44, 20, ROUND);
  put(g, 1, 19, '━'.repeat(42), ledH);
  for (let y = 3; y < 17; y++) for (let x = 26; x < 41; x += 2) put(g, x + (y % 2), y, '·', 'mesh');
  put(g, 3, 9, 'THERMALRIGHT', 'hi'); put(g, 3, 11, '(○)  ▪ ▪', 'txt');
  F.top = g;

  g = grid(44, 42, H); box(g, 'wht', 0, 0, 44, 42, ROUND); mid(g, 1, ' THERMALRIGHT ', 'hi');
  ['┌──────────┐','│[USB][USB]│','│[USB][USB]│','│ HDMI  DP │','│ ○ ○ ○    │','│ [ LAN  ] │','└──────────┘'].forEach((l, j) => put(g, 4, 4 + j, l, 'txt'));
  for (let j = 0; j < 7; j++) { put(g, 4, 14 + j, '╞' + '═'.repeat(26) + '╡', 'dim'); }
  put(g, 5, 15, ' GEFORCE RTX · DP DP DP HDMI', 'txt');
  box(g, 'txt', 4, 26, 36, 10);
  put(g, 7, 28, '╭───╮', 'dim'); put(g, 7, 29, '│ ' + '─╲│╱'[((fr % 4) + 4) % 4] + ' │', 'dim'); put(g, 7, 30, '╰───╯', 'dim');
  put(g, 15, 28, 'PSU · 850 W', 'txt'); put(g, 15, 30, '[ I | O ]   ═══', 'dim');
  put(g, 24, 39, '1920 × 462 · 9·16', 'dim');
  F.backOut = g;

  g = grid(36, 42, H); box(g, 'wht', 0, 0, 36, 42, ROUND); mid(g, 1, 'SIDE', 'txt');
  for (let y = 4; y < 36; y++) put(g, 4, y, '┊┊┊┊┊┊ ┊┊┊┊┊┊ ┊┊┊┊┊┊ ┊┊┊┊', 'mesh');
  mid(g, 39, '9·16', 'dim');
  F.rightOut = g;

  g = grid(44, 20, D); box(g, 'wht', 0, 0, 44, 20, ROUND);
  for (const [x, y] of [[2, 1], [38, 1], [2, 17], [38, 17]]) { put(g, x, y, '▄▄▄▄', 'wht'); put(g, x, y + 1, '▀▀▀▀', 'wht'); }
  mid(g, 10, 'intake fans', 'dim');
  F.bottom = g;

  if (interior) {
    g = grid(20, 3, 33); box(g, 'wht', 0, 0, 20, 3, '┏┓┗┛━┃'); put(g, 1, 1, ' GEFORCE RTX ', 'L3'); put(g, 14, 1, '»»»»»', 'dim');
    F.gpuF = g;
    g = grid(20, 6, 64); box(g, 'pnl'); for (let y = 1; y < 5; y++) put(g, 2, y, '░'.repeat(16), 'dim'); mid(g, 2, ' RTX ', 'txt');
    F.gpuT = g;
    g = grid(8, 12, 132); box(g, 'pnl', 0, 0, 8, 12, ROUND); for (let y = 1; y < 11; y++) put(g, 1, y, '≡≡≡≡≡≡', 'dim'); put(g, 2, 5, '◉◉', 'txt');
    F.coolF = g;
    g = grid(8, 5, 56); for (let y = 0; y < 5; y++) put(g, 0, y, '▀'.repeat(8), 'pnl');
    F.coolT = g;
    const ln = (scroll || '');
    g = grid(30, 4, 44); box(g, 'wht', 0, 0, 30, 4, ROUND);
    put(g, 1, 1, ln.slice(0, 28), 'scr');
    let bars = ''; for (let k = 0; k < 28; k++) bars += '▁▂▃▄▅▆▇'[Math.floor((Math.sin(k * 0.7 + fr * 0.5) * 0.5 + 0.5) * 6.9)];
    put(g, 1, 2, bars, 'scr2');
    F.screen = g;
  }
  return F;
}

function palette(t, p) {
  const css = {}, off = p.effect === 'off';
  const eA = ph => p.effect === 'breathe' ? 0.3 + 0.7 * (0.5 + 0.5 * Math.sin(t * 2.2 + ph)) : p.effect === 'beat' ? Math.max(0.25, 1 - ((t * 124 / 60) % 1) * 1.4) : 1;
  const glow = c => `color:${c};text-shadow:0 0 5px ${c},0 0 14px ${c}`;
  for (let i = 0; i < 10; i++) {
    const a = eA(i * 0.4);
    for (let s = 0; s < 8; s++) { const wa = p.effect === 'wave' ? 0.18 + 0.82 * Math.max(0, Math.cos(t * 4 - s * 0.785 - i * 0.6)) ** 2 : a; css[`r${i}_${s}`] = off ? 'color:#46564e' : glow(p.effect === 'rainbow' ? `hsl(${(t * 90 + i * 30 + s * 45) % 360} 100% 64%)` : hexA(p.fanHex, wa)); }
    const hue = `hsl(${(t * 90 + i * 30) % 360} 95% 70%`;
    css['b' + i] = off ? 'color:#2a3a32' : 'color:' + (p.effect === 'rainbow' ? hue + ' / .4)' : hexA(p.fanHex, 0.35 * a));
    css['d' + i] = off ? 'color:#1c2a23' : 'color:' + (p.effect === 'rainbow' ? hue + ' / .18)' : hexA(p.fanHex, 0.16 * a));
    css['h' + i] = off ? 'color:#3a4a42' : glow(p.effect === 'rainbow' ? hue + ')' : hexA(p.fanHex, a));
  }
  for (let k = 0; k < 12; k++) { const la = p.effect === 'wave' ? 0.15 + 0.85 * Math.max(0, Math.cos(t * 3 - k * 0.52)) ** 3 : eA(k * 0.25); css['L' + k] = off ? 'color:#46564e' : glow(p.effect === 'rainbow' ? `hsl(${(t * 90 + k * 30) % 360} 100% 62%)` : hexA(p.caseHex, la)); }
  const tint = off ? '#dfe7e2' : p.fanHex;
  css.wht = `color:#e4ece7;text-shadow:0 0 4px ${hexA(tint, 0.35)}`;
  css.wht2 = `color:${off ? '#8f9a94' : 'color-mix(in oklab, #cfd8d3 70%, ' + tint + ')'}`;
  css.scr = 'color:var(--p-sig,#2bff88);text-shadow:0 0 6px var(--p-sig,#2bff88)'; css.scr2 = 'color:var(--p-aplat,#19c46a);text-shadow:0 0 4px var(--p-sig,#2bff88)'; css.mesh = 'color:#8f9a94'; css.pnl = 'color:var(--p-l3,#3d5148)'; css.dim = 'color:var(--p-ghost,#557564)'; css.txt = 'color:var(--p-dim,#8fb0a0)';
  css.ram = 'color:#1f2a25'; css.hi = 'color:#eef5f1;text-shadow:0 0 6px rgba(238,245,241,.4)'; css.gl = 'color:rgba(220,240,230,.13)';
  return css;
}
// ── Dessin d'une face (17 décembre, Hedi : « Skip a l'air de lagger ») ──
// Avant, chaque face était du texte HTML refait 10 fois par seconde : 8 000 éléments lumineux par seconde, et toute la page ramait
// (15 images par seconde). Maintenant chaque face est une toile, redessinée seulement si elle a changé, trois par image au plus.
const FONTE = "10px Consolas,'Courier New',monospace";
const ateliers = [0, 1, 2].map(() => new OffscreenCanvas(1, 1).getContext('2d'));   // lueurs fortes, lueurs douces, texte net
const styles = new Map(), afaire = new Map();
let theme = '', vars = null, finesse = 1, jeu = 0, jeuVu = '', police = null;
const resoudre = c => c.replace(/var\((--[\w-]+),([^()]+)\)/g, (_, n, d) => (vars && vars.getPropertyValue(n).trim()) || d);
// « color:X;text-shadow:0 0 5px Y,0 0 14px Y » → { c: X, lueur: Y, fort } ; fort : les deux lueurs des LED (5 et 14 px)
function lireStyle(s) {
  let o = styles.get(s);
  if (!o) {
    const m = /^color:([^;]+)(?:;text-shadow:0 0 \d+px (.+))?$/.exec(resoudre(s)) || [0, '#8fb0a0'], fort = !!m[2] && m[2].includes(',0 0 14px ');
    o = { c: m[1], lueur: m[2] ? (fort ? m[2].split(',0 0 14px ')[1] : m[2]) : '', fort };
    if (styles.size > 600) styles.clear();
    styles.set(s, o);
  }
  return o;
}
function peindreFace(cv, g, css, w, h) {
  const l = Math.round(w * finesse), H2 = Math.round(h * finesse), cle = jeu + '|' + finesse + '|' + g.ch.map(r => r.join('')).join('\n') + g.st.map(r => r.join()).join('\n');
  if (cv.cle === cle) return;
  cv.cle = cle;
  if (cv.width !== l || cv.height !== H2) { cv.width = l; cv.height = H2; }
  const cx = cv.getContext('2d'), bouts = [], sert = [false, false];
  for (let y = 0; y < g.r; y++) for (let x = 0; x < g.c;) {
    const s = g.st[y][x]; let n = x, texte = '';
    while (n < g.c && g.st[y][n] === s) texte += g.ch[y][n++];
    if (texte.trim()) { const o = lireStyle(css[s] || 'color:#8fb0a0'); bouts.push([texte, x, y, o]); if (o.lueur) sert[o.fort ? 0 : 1] = true; }
    x = n;
  }
  // Le texte est toujours écrit hors de la page (OffscreenCanvas), jamais sur la toile elle-même : y choisir une police oblige le
  // navigateur à recalculer tout le style de la page. Les lueurs sont à demi-taille : floues, ça ne se voit pas, et c'est 4 fois moins.
  const ecrire = (k, e, quoi) => {
    const c = ateliers[k], L = Math.ceil(w * e), T = Math.ceil(h * e);
    if (c.canvas.width < L || c.canvas.height < T || c.e !== e) {
      c.canvas.width = Math.max(L, c.canvas.width); c.canvas.height = Math.max(T, c.canvas.height); c.e = e;
      c.setTransform(e, 0, 0, e, 0, 0); c.font = FONTE; c.textBaseline = 'alphabetic';
      if (!police) { const m = c.measureText('M'); police = { pas: m.width, base: (m.fontBoundingBoxAscent - m.fontBoundingBoxDescent) / 2 }; }
    }
    c.clearRect(0, 0, w + 2, h + 2);
    let encre = '';
    for (const [texte, x, y, o] of bouts) { const s = quoi(o); if (s) { if (s !== encre) c.fillStyle = encre = s; c.fillText(texte, x * police.pas, (y + .5) * g.lh + police.base); } }
    return [c.canvas, 0, 0, w * e, h * e, 0, 0, l, H2];
  };
  const demi = finesse / 2, lueurs = sert.map((oui, k) => oui && ecrire(k, demi, o => o.lueur && o.fort === !k ? o.lueur : '')), traits = ecrire(2, finesse, o => o.c);
  cx.clearRect(0, 0, l, H2);
  for (const [k, flou] of [[0, 7], [0, 2.5], [1, 2.2]]) if (sert[k]) { cx.filter = `blur(${flou * finesse}px)`; cx.drawImage(...lueurs[k]); }
  cx.filter = 'none';
  cx.drawImage(...traits);
}
// Derrière la chambre, la ville, Valorant... : rien à dessiner
const cache = () => document.hidden || /(^|\s)(chambre-open|labo-open|ville-open|dressing-open|valo-show|ry-ici)(\s|$)/.test(document.body.className);
// Les mesures de sa place : lues quand elle change de taille, pas à chaque image (les lire oblige le navigateur à tout recalculer)
const place = { l: 272, h: 380, haut: 0 };
const mesurer = () => { place.l = pc3dwrap.clientWidth; place.h = pc3dwrap.clientHeight; place.haut = pc3dwrap.offsetTop; };
new ResizeObserver(mesurer).observe(pc3dwrap);

const normals={back:[0,0,1],backOut:[0,0,-1],rightIn:[-1,0,0],rightOut:[1,0,0],top:[0,-1,0],floor:[0,-1,0],bottom:[0,1,0],gpuF:[0,0,1],gpuT:[0,-1,0],coolF:[0,0,1],coolT:[0,-1,0],screen:[0,0,1]};
const nodes={};let stamp=0;
function render(ms){
 requestAnimationFrame(render);
 if(cache())return;
 const q=casePreview, reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
 // Lâché, il reprend tout seul sa vue 3/4 et sa rotation (17 décembre : plus aucun réglage dans le panneau)
 if(q.auto&&!q.drag){if(!reduced)q.y+=.12;q.x+=(-14-q.x)*.04;}
 const neuf=ms-stamp>100;
 const fit=Math.min(1,place.l/272,place.h/380);
 pc3d.style.transform='scale('+q.zoom*fit+') rotateX('+q.x+'deg) rotateY('+q.y+'deg)';
 // Socle lumineux : suit la taille du boîtier (zoom, place dispo) et se pose sous sa base
 {const s=q.zoom*fit,ax=Math.abs(q.x*Math.PI/180),rw=Math.round(Math.hypot(W,D)*s*1.2),ry=Math.round(place.haut+place.h/2+s*(H/2*Math.cos(ax)+D/2*Math.sin(ax))),k=rw+'|'+ry;
  if(pc3dwrap.dataset.ring!==k){pc3dwrap.dataset.ring=k;const st=pc3dwrap.parentElement;st.style.setProperty('--ring-w',rw+'px');st.style.setProperty('--ring-y',ry+'px');}}
 if(neuf){stamp=ms;const cfg=state.led||{};const t=reduced?0:ms/1000;
 const p={caseHex:colorHex(cfg.case_color),fanHex:colorHex(cfg.fan_color),effect:cfg.case_mode||'static'};
 const th=document.body.className.includes('valo')+(document.body.dataset.couleur||'');if(th!==theme||!vars){theme=th;vars=getComputedStyle(document.body);styles.clear();jeuVu='';}
 const css=palette(t,p), vu=Object.values(css).join('|');if(vu!==jeuVu){jeuVu=vu;jeu++;}
 finesse=Math.min(2,Math.max(1,Math.ceil(q.zoom*fit*(window.devicePixelRatio||1)*2.4)/2));
 const G=buildFaces(Math.floor(t*q.speed*2.4),q.interior,state.track||'HEDJI’S DASHBOARD');
 const E=q.explode?90:0,I=E*.45,hw=W/2,hd=D/2,hh=H/2;
 const white='linear-gradient(160deg,rgba(225,235,230,.16),rgba(190,205,198,.07)),#0a100d';
 const inner='radial-gradient(ellipse at 70% 45%,'+hexA(p.fanHex,.16)+',transparent 70%),#0c120f';
 const shadow='inset 0 0 0 1px #e6f0eb40,0 0 22px '+hexA(p.fanHex,.12);
 const faces=[
 ['back',W,H,'translateZ('+(-hd)+'px)',inner,true],
 ['rightIn',D,H,'rotateY(-90deg) translateZ('+(-hw)+'px)',inner,true],
 ['floor',W,D,'translateY('+hh+'px) rotateX(90deg)',inner,true],
 ['backOut',W,H,'rotateY(180deg) translateZ('+(hd+1+E)+'px)',white,true],
 ['rightOut',D,H,'rotateY(90deg) translateZ('+(hw+1+E)+'px)',white,true],
 ['left',D,H,'rotateY(-90deg) translateZ('+(hw+E)+'px)','#0a100d6b',false],
 ['top',W,D,'rotateX(90deg) translateZ('+(hh+E)+'px)',white,true],
 ['bottom',W,D,'rotateX(-90deg) translateZ('+(hh+1+E)+'px)',white,true],
 ['front',W,H,'translateZ('+(hd+E)+'px)',q.interior?'linear-gradient(115deg,#dcf0e60b,transparent 35%,#dcf0e608 55%,transparent 70%)':white,false],
 ['gpuF',120,33,'translate3d(-30px,58px,'+(-hd+64+I)+'px)','#0e1411',true],
 ['gpuT',120,64,'translate3d(-30px,41.5px,'+(-hd+32+I)+'px) rotateX(90deg)','#121a16',true],
 ['coolF',48,132,'translate3d(-21px,-77px,'+(-hd+56+I)+'px)','#0e1411',true],
 ['coolT',48,56,'translate3d(-21px,-143px,'+(-hd+28+I)+'px) rotateX(90deg)','#141c18',true],
 ['screen',180,44,'translate3d(-12px,'+(-hh+34)+'px,'+(hd-34+I)+'px)','#020803',true]];
 const ay=q.y*Math.PI/180,ax=q.x*Math.PI/180;
 for(const [k,w,h,tr,bg,hide] of faces){let el=nodes[k];if(!el){el=document.createElement('div');el.className='case-face';const toile=document.createElement('canvas');toile.style.cssText='display:block;width:100%;height:100%';el.append(toile);pc3d.append(el);nodes[k]=el;}const pose=w+tr+bg+shadow;if(el.pose!==pose){el.pose=pose;Object.assign(el.style,{width:w+'px',height:h+'px',transform:'translate(-50%,-50%) '+tr,background:bg,boxShadow:shadow,backfaceVisibility:hide?'hidden':'visible'});}
 let visible=!!G[k];if(normals[k]){const [nx,ny,nz]=normals[k];const z1=-nx*Math.sin(ay)+nz*Math.cos(ay);visible=visible&&(ny*Math.sin(ax)+z1*Math.cos(ax)>.02)}el.style.visibility=visible?'visible':'hidden';if(visible)afaire.set(k,[el.firstChild,G[k],css,w,h]);else afaire.delete(k);}
 }
 let n=0;for(const [k,a] of afaire){afaire.delete(k);peindreFace(...a);if(++n===3)break;}
}
pc3dwrap.addEventListener('pointerdown',e=>{casePreview.drag=true;casePreview.lx=e.clientX;casePreview.ly=e.clientY;pc3dwrap.setPointerCapture(e.pointerId)});
pc3dwrap.addEventListener('pointermove',e=>{const q=casePreview;if(!q.drag)return;q.y+=(e.clientX-q.lx)*.5;q.x=clamp(q.x-(e.clientY-q.ly)*.4,-75,25);q.lx=e.clientX;q.ly=e.clientY;});
for(const ev of ['pointerup','pointercancel'])pc3dwrap.addEventListener(ev,()=>casePreview.drag=false);
// Molette : zoomer (il garde ce zoom). Double-clic : taille de départ.
pc3dwrap.addEventListener('wheel',e=>{e.preventDefault();casePreview.zoom=clamp(casePreview.zoom*Math.exp(-e.deltaY*.0011),.35,2);},{passive:false});
pc3dwrap.addEventListener('dblclick',()=>{casePreview.zoom=.64;});
requestAnimationFrame(render);
})();

