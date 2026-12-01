"""
render_valorant.py : écran Valorant du panel 1920×462.

Deux vues, choisies par valorant_source.panel_mode() :
    live : sélection d'agent ou partie en cours (map, mode, score, rang)
           avec la lecture de l'écran (valo_hud) : argent des deux équipes en phase d'achat,
           joueurs en vie pendant la manche, spike posée en rouge (screen_view)
    menu : jeu ouvert dans les menus (Riot ID, rang + RR, dernier match, série)

API : build_frame(bg=None, width=1920, height=462) -> Image
"""

from __future__ import annotations

import math
import time

from PIL import Image, ImageDraw, ImageFont

RED = (255, 70, 85)
ALLY = (90, 255, 200)
WIN = (90, 255, 160)
TEXT = (236, 232, 225)
DIM = (150, 150, 158)
TRACK = (40, 40, 52)

_fonts: dict = {}
_deco_cache: dict = {}


def _f(size: int):
    if size not in _fonts:
        try:
            from render import _font
            _fonts[size] = _font(size)
        except Exception:
            try:
                _fonts[size] = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", size)
            except OSError:
                _fonts[size] = ImageFont.load_default()
    return _fonts[size]


def _hex(color: str, fallback=(138, 143, 153)) -> tuple:
    try:
        c = color.lstrip("#")
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        return fallback


def _text(od, xy, s, size, fill, anchor="la"):
    if not s:
        return
    try:
        od.text(xy, str(s), font=_f(size), fill=fill, anchor=anchor)
    except (ValueError, TypeError):
        od.text(xy, str(s), font=_f(size), fill=fill)


def _width(od, s, size) -> int:
    bb = od.textbbox((0, 0), str(s), font=_f(size))
    return bb[2] - bb[0]


def _fit(od, s, size, max_w, min_size=24) -> int:
    """Plus grande taille ≤ size qui fait tenir s dans max_w."""
    while size > min_size and _width(od, s, size) > max_w:
        size = int(size * 0.9)
    return size


def _decorations(w: int, h: int) -> Image.Image:
    """Barre rouge à gauche + rayures diagonales discrètes (calque mis en cache)."""
    key = (w, h)
    if key in _deco_cache:
        return _deco_cache[key]
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer, "RGBA")
    for x in range(w - 520, w + h, 34):
        d.line([(x, h), (x + h // 2, 0)], fill=(*RED, 16), width=2)
    for x in range(-h, 360, 34):
        d.line([(x, h), (x + h // 2, 0)], fill=(*RED, 9), width=2)
    d.rectangle([0, 0, 7, h], fill=(*RED, 235))
    _deco_cache[key] = layer
    return layer


def _diamond(od, cx, cy, r, color):
    od.polygon([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], fill=(*color, 255))
    ri = int(r * 0.45)
    od.polygon([(cx, cy - ri), (cx + ri, cy), (cx, cy + ri), (cx - ri, cy)], fill=(12, 12, 18, 200))


def _rr_bar(od, x, y, w, rr, color):
    od.rectangle([x, y, x + w, y + 9], fill=(*TRACK, 255))
    if rr is None:
        return
    frac = max(0.0, min(1.0, float(rr) / 100.0))
    if frac > 0:
        od.rectangle([x, y, x + int(w * frac), y + 9], fill=(*color, 255))


def _change_str(change):
    if change is None:
        return "", DIM
    try:
        c = int(change)
    except (TypeError, ValueError):
        return "", DIM
    if c > 0:
        return f"+{c}", WIN
    if c < 0:
        return f"{c}", RED
    return "±0", DIM


def _rank_block(od, right_x, cy, rank, scale=1.0):
    """Bloc rang aligné à droite sur right_x, centré verticalement sur cy."""
    if not rank:
        _text(od, (right_x, cy), "Rang indisponible", int(30 * scale), (*DIM, 220), "rm")
        return
    color = _hex(rank.get("color") or "")
    tier = rank.get("tier") or "Non classé"
    rr = rank.get("rr")
    r = int(46 * scale)
    tsize = _fit(od, tier, int(54 * scale), int(430 * scale))
    tw = _width(od, tier, tsize)
    bar_w = max(int(300 * scale), tw)
    text_x = right_x - bar_w
    _diamond(od, text_x - r - 28, cy, r, color)
    _text(od, (text_x, cy - 6), tier, tsize, (*color, 255), "ls")
    if rr is not None:
        _rr_bar(od, text_x, cy + 18, bar_w, rr, color)
        rr_txt = f"{rr} RR"
        rr_size = int(30 * scale)
        _text(od, (text_x, cy + 64), rr_txt, rr_size, (*TEXT, 235), "ls")
        ch, ch_color = _change_str(rank.get("last_change"))
        if ch:
            _text(od, (text_x + _width(od, rr_txt, rr_size) + 18, cy + 64), ch, rr_size, (*ch_color, 240), "ls")


def _header(od, label, color=RED):
    _text(od, (40, 46), "VALORANT", 28, (*color, 255), "ls")
    _text(od, (40 + _width(od, "VALORANT", 28) + 18, 46), label, 24, (*DIM, 230), "ls")


# ── Lecture de l'écran (valo_hud) : une seule information à la fois, en très gros ──
# Phase d'achat : l'argent des deux équipes (dernier tableau Tab de la manche).
# Pendant la manche : les joueurs en vie (« 3 v 2 »). Spike posée : tout passe en rouge.
# Sans lecture récente (plus de 4 s), le panel garde le score.
SCREEN_FRESH_S = 4.0
SPIKE_S = 45.0
TEAM_ECO = (7500, 19500)          # repères de valorant_source.TEAM_ECO, en crédits
_spike_seen: dict = {}            # (match, manche) -> moment où la spike a été vue posée
_red_cache: dict = {}


def _team_money(team):
    """(argent total, chiffres illisibles) d'une équipe du tableau Tab."""
    if not isinstance(team, list) or not team:
        return None, 5
    cr = [p.get("credits") if isinstance(p, dict) else None for p in team]
    known = [c for c in cr if c is not None]
    return (sum(known) if known else None), len(cr) - len(known)


def _buy(credits):
    if credits is None:
        return None
    return "ÉCO" if credits < TEAM_ECO[0] else "FORCE" if credits < TEAM_ECO[1] else "ACHAT COMPLET"


def screen_round_hud(snap, now):
    """HUD récent de la manche et temps de spike commun au clavier et au panel."""
    live = snap.get("live") or {}
    scr = snap.get("screen") or {}
    hud = scr.get("hud")
    if live.get("state") != "INGAME" or not scr.get("active") or not isinstance(hud, dict):
        return None
    if now - float(scr.get("updated") or 0) > SCREEN_FRESH_S:
        return None
    a, e = live.get("score_ally"), live.get("score_enemy")
    sc = hud.get("score") or [None, None]
    if a is not None and e is not None and None not in sc and (int(sc[0]), int(sc[1])) != (int(a), int(e)):
        return None                      # fin de manche : le HUD n'a pas encore le nouveau score
    rnd = int(a) + int(e) + 1 if a is not None and e is not None else None
    left = None
    if hud.get("spike") and not hud.get("shop"):
        key = (scr.get("match"), rnd if rnd is not None else tuple(sc))
        if len(_spike_seen) > 40 and key not in _spike_seen:
            _spike_seen.clear()
        planted = _spike_seen.setdefault(key, float(scr.get("updated") or now))
        left = max(0.0, SPIKE_S - (now - planted))
    return hud, rnd, left


def screen_view(snap: dict, now: float | None = None):
    """Vue du panel : achat, joueurs en vie ou spike."""
    state = screen_round_hud(snap, time.time() if now is None else now)
    if state is None:
        return None
    hud, rnd, left = state
    if hud.get("shop"):
        board = snap["screen"].get("scoreboard") or {}
        if not board or board.get("round") != rnd:
            return None
        ally, ally_miss = _team_money(board.get("allies"))
        enemy, enemy_miss = _team_money(board.get("enemies"))
        if ally is None and enemy is None:
            return None
        return "shop", {"ally": ally, "ally_miss": ally_miss, "enemy": enemy, "enemy_miss": enemy_miss, "round": rnd}
    alive = hud.get("alive")
    if not isinstance(alive, (list, tuple)) or len(alive) != 2 or None in alive:
        return None
    if left is not None:
        return "spike", {"alive": list(alive), "left": left, "round": rnd}
    return "round", {"alive": list(alive), "round": rnd}


def _red_layer(w: int, h: int) -> Image.Image:
    """Fond rouge de la spike posée (dégradé des rouges du mode jeu), mis en cache."""
    key = (w, h)
    if key not in _red_cache:
        stops = [(0.0, (94, 11, 18)), (0.45, (150, 0, 24)), (1.0, (208, 2, 27))]
        row = Image.new("RGB", (w, 1))
        px = row.load()
        for x in range(w):
            t = x / max(1, w - 1)
            for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
                if t0 <= t <= t1:
                    f = (t - t0) / (t1 - t0)
                    px[x, 0] = tuple(int(c0[i] + (c1[i] - c0[i]) * f) for i in range(3))
                    break
        _red_cache[key] = row.resize((w, h))
    return _red_cache[key]


def _money(v, miss) -> str:
    if v is None:
        return "–"
    s = f"{v:,}".replace(",", " ")
    return ("≥ " + s) if miss else s


def _pips(od, x, cy, n, color, from_right, k):
    """5 pastilles penchées : pleines pour les joueurs en vie, serrées vers le centre."""
    pw, ph, gap, sk = int(44 * k), int(96 * k), int(16 * k), int(14 * k)
    for i in range(5):
        on = i >= 5 - n if from_right else i < n
        x0 = x + i * (pw + gap)
        poly = [(x0 + sk, cy - ph // 2), (x0 + pw + sk, cy - ph // 2), (x0 + pw - sk, cy + ph // 2), (x0 - sk, cy + ph // 2)]
        if on:
            od.polygon(poly, fill=(*color, 255))
        else:
            od.line(poly + [poly[0]], fill=(*color, 80), width=max(2, int(3 * k)))
    return 5 * pw + 4 * gap


def _draw_screen(od, snap, w, h, mode, d):
    live = snap.get("live") or {}
    k = h / 462
    _header(od, {"shop": "PHASE D’ACHAT", "round": "EN MANCHE", "spike": "SPIKE POSÉE"}[mode], TEXT if mode == "spike" else RED)
    a, e = live.get("score_ally"), live.get("score_enemy")
    top = f"MANCHE {d['round']}  ·  {a} : {e}" if d.get("round") else ""
    _text(od, (w - 48, 46), top, int(26 * k), (*TEXT, 230), "rs")
    cx, cy = w // 2, int(h * 0.54)
    if mode == "shop":
        side_w = int(w * 0.36)
        for val, miss, col, x, anchor, label in ((d["ally"], d["ally_miss"], ALLY, 80, "ls", "TON ÉQUIPE"),
                                                 (d["enemy"], d["enemy_miss"], RED, w - 80, "rs", "EN FACE · DÉBUT DE MANCHE")):
            s = _money(val, miss)
            size = _fit(od, s, int(170 * k), side_w)
            _text(od, (x, cy - int(110 * k)), label, int(24 * k), (*col, 230), anchor)
            _text(od, (x, cy + int(50 * k)), s, size, (*col, 255), anchor)
            buy = _buy(val) if not miss else None
            if buy:
                _text(od, (x, cy + int(118 * k)), buy, int(30 * k), (*col, 220), anchor)
        _text(od, (cx, cy), "contre", int(54 * k), (*DIM, 230), "mm")
        # Barres face à face (échelle : 5 joueurs à 9 000)
        y0, bh, half = h - int(16 * k), int(14 * k), w // 2 - 3
        od.rectangle([0, y0, half, y0 + bh], fill=(*TRACK, 255))
        od.rectangle([w - half, y0, w, y0 + bh], fill=(*TRACK, 255))
        if d["ally"]:
            od.rectangle([half - int(half * min(1.0, d["ally"] / 45000)), y0, half, y0 + bh], fill=(*ALLY, 255))
        if d["enemy"]:
            od.rectangle([w - half, y0, w - half + int(half * min(1.0, d["enemy"] / 45000)), y0 + bh], fill=(*RED, 255))
        return
    al, en = int(d["alive"][0]), int(d["alive"][1])
    spike = mode == "spike"
    enemy_col = TEXT if spike else RED
    big = int(300 * k)
    _text(od, (cx - int(70 * k), cy), str(al), big, (*ALLY, 255), "rm")
    _text(od, (cx, cy + int(20 * k)), "v", int(120 * k), (*((255, 214, 218) if spike else DIM), 230), "mm")
    _text(od, (cx + int(70 * k), cy), str(en), big, (*enemy_col, 255), "lm")
    if spike:
        _text(od, (60, cy - int(90 * k)), "COMPTE À REBOURS", int(30 * k), (*TEXT, 255), "ls")
        left = d["left"]
        _text(od, (60, cy + int(70 * k)), f"{int(left) // 60}:{int(left) % 60:02d}", int(180 * k), (*TEXT, 255), "ls")
        _text(od, (w - 60, cy - int(90 * k)), "SCORE", int(30 * k), (*TEXT, 255), "rs")
        score = f"{a} : {e}"
        # Place libre entre le chiffre ennemi et le bord droit (écran plus étroit quand Phospho a sa colonne)
        room = (w - 60) - (cx + int(70 * k) + _width(od, str(en), big)) - int(40 * k)
        _text(od, (w - 60, cy + int(70 * k)), score, _fit(od, score, int(150 * k), max(200, room), 60), (*TEXT, 255), "rs")
        y0, bh = h - int(16 * k), int(14 * k)
        od.rectangle([0, y0, w, y0 + bh], fill=(8, 8, 14, 130))
        od.rectangle([0, y0, int(w * left / SPIKE_S), y0 + bh], fill=(*TEXT, 255))
        return
    pw = 5 * int(44 * k) + 4 * int(16 * k)
    _pips(od, cx - int(300 * k) - pw, cy, al, ALLY, True, k)
    _pips(od, cx + int(300 * k), cy, en, RED, False, k)
    _text(od, (cx - int(300 * k) - pw // 2, cy + int(92 * k)), "NOUS · EN VIE", int(24 * k), (*ALLY, 220), "mm")
    _text(od, (cx + int(300 * k) + pw // 2, cy + int(92 * k)), "EUX · EN VIE", int(24 * k), (*RED, 220), "mm")


def _draw_live(od, snap, w, h):
    live = snap.get("live") or {}
    state = live.get("state")
    _header(od, "SÉLECTION D’AGENT" if state == "PREGAME" else "EN PARTIE")

    # Gauche : map + mode
    map_txt = live.get("map") or "Map inconnue"
    msize = _fit(od, map_txt, 92, 560)
    _text(od, (40, 200), map_txt, msize, (*TEXT, 255), "ls")
    _text(od, (44, 252), live.get("mode") or "", 34, (*DIM, 240), "ls")
    party = live.get("party_size") or 0
    if party > 1:
        _text(od, (44, 300), f"Groupe de {party}", 26, (*DIM, 200), "ls")

    # Centre : score ou sélection d'agent
    cx, cy = w // 2, h // 2 + 10
    if state == "INGAME" and live.get("score_ally") is not None:
        a, e = live.get("score_ally") or 0, live.get("score_enemy") or 0
        a_col = ALLY if a >= e else tuple(int(c * 0.7) for c in ALLY)
        e_col = RED if e >= a else tuple(int(c * 0.7) for c in RED)
        _text(od, (cx - 70, cy), str(a), 210, (*a_col, 255), "rm")
        _text(od, (cx, cy - 8), ":", 150, (*DIM, 200), "mm")
        _text(od, (cx + 70, cy), str(e), 210, (*e_col, 255), "lm")
        _text(od, (cx - 70, cy + 128), "NOUS", 24, (*ALLY, 200), "rm")
        _text(od, (cx + 70, cy + 128), "EUX", 24, (*RED, 200), "lm")
    elif state == "INGAME":
        _text(od, (cx, cy), "EN JEU", 96, (*TEXT, 240), "mm")
    else:
        pulse = 0.65 + 0.35 * math.sin(time.monotonic() * 3.0)
        _text(od, (cx, cy - 10), "SÉLECTION D’AGENT", 76, (*TEXT, int(255 * pulse)), "mm")
        _text(od, (cx, cy + 64), "choisis ton agent", 30, (*DIM, 220), "mm")

    # Droite : rang
    _rank_block(od, w - 48, h // 2 - 20, snap.get("rank"), scale=0.9)


def _draw_menu(od, snap, w, h):
    _header(od, "MENU")
    acc = snap.get("account") or {}

    # Gauche : Riot ID + niveau
    name = acc.get("name") or "Joueur"
    tag = acc.get("tag") or ""
    nsize = _fit(od, name, 70, 470)
    _text(od, (40, 200), name, nsize, (*TEXT, 255), "ls")
    if tag:
        _text(od, (44 + _width(od, name, nsize) + 6, 200), f"#{tag}", int(nsize * 0.6), (*DIM, 230), "ls")
    level = acc.get("level") or (snap.get("live") or {}).get("level")
    if level:
        _text(od, (44, 250), f"Niveau {level}", 28, (*DIM, 220), "ls")
    rank = snap.get("rank") or {}
    if rank.get("peak_tier"):
        season = f" ({rank['peak_season']})" if rank.get("peak_season") else ""
        _text(od, (44, 296), f"Peak : {rank['peak_tier']}{season}", 26,
              (*_hex(rank.get('peak_color') or ''), 220), "ls")

    # Centre : rang en grand
    if snap.get("rank"):
        _rank_block(od, w // 2 + 260, h // 2 - 10, snap.get("rank"), scale=1.15)
    else:
        _text(od, (w // 2, h // 2), "Rang indisponible", 40, (*DIM, 220), "mm")

    # Droite : dernier match + série
    matches = snap.get("matches") or []
    right = w - 48
    if not matches:
        henrik = snap.get("henrik") or {}
        if not snap.get("configured"):
            msg = "Clé HenrikDev manquante"
        else:
            msg = henrik.get("error") or "Pas encore de match"
        _text(od, (right, h // 2), msg, _fit(od, msg, 28, 520, 18), (*DIM, 220), "rm")
        return
    m = matches[0]
    result = m.get("result")
    word, color = {"win": ("VICTOIRE", WIN), "loss": ("DÉFAITE", RED), "draw": ("ÉGALITÉ", DIM)}.get(result, ("TERMINÉ", DIM))
    _text(od, (right, 140), "DERNIER MATCH", 22, (*DIM, 210), "rs")
    _text(od, (right, 200), word, 54, (*color, 255), "rs")
    score = ""
    if m.get("rounds_won") is not None and m.get("rounds_lost") is not None:
        score = f"{m['rounds_won']}-{m['rounds_lost']} · "
    _text(od, (right, 246), f"{score}{m.get('map') or ''}", 32, (*TEXT, 240), "rs")
    kda = ""
    if m.get("kills") is not None:
        kda = f"{m.get('kills')}/{m.get('deaths')}/{m.get('assists')}"
    hs = f" · HS {m['hs_pct']} %" if m.get("hs_pct") is not None else ""
    _text(od, (right, 288), f"{m.get('agent') or ''} · {kda}{hs}".strip(" ·"), 28, (*DIM, 230), "rs")

    # Série : un carré par match, le plus récent à droite
    sq, gap = 22, 8
    x = right - sq
    for mm in matches[:5]:
        c = {"win": WIN, "loss": RED}.get(mm.get("result"), DIM)
        od.rectangle([x, 318, x + sq, 318 + sq], fill=(*c, 230))
        x -= sq + gap


# Le boîtier demande jusqu'à 30 images / s, mais l'état Valorant change au plus toutes les 2 s.
# On garde donc l'image et on ne la redessine que toutes les 0,5 s (0,1 s pendant la sélection
# d'agent, pour la pulsation du titre). Ne concerne que l'appel du boîtier (snap=None).
FRAME_TTL = 0.5
FRAME_TTL_PULSE = 0.1
_frame_cache: dict = {"at": 0.0, "key": None, "img": None, "pulse": False}
_frame_pulse = {"on": False}        # la dernière image dessinée pulse-t-elle ?


def build_frame(bg=None, width: int = 1920, height: int = 462, snap: dict | None = None,
                mode: str | None = None) -> Image.Image:
    if snap is None:
        c = _frame_cache
        now = time.monotonic()
        key = (width, height, mode)
        ttl = FRAME_TTL_PULSE if c["pulse"] else FRAME_TTL
        if c["img"] is not None and c["key"] == key and now - c["at"] < ttl:
            return c["img"].copy()
        import valorant_source
        img = _build(bg, width, height, valorant_source.panel_snapshot(), mode or valorant_source.panel_mode())
        c.update(at=now, key=key, img=img, pulse=_frame_pulse["on"])
        return img.copy()
    return _build(bg, width, height, snap, mode)


def _build(bg, width, height, snap, mode) -> Image.Image:
    if mode is None:
        st = (snap.get("live") or {}).get("state")
        mode = "live" if st in ("PREGAME", "INGAME") else "menu"

    if bg is not None and bg.size == (width, height):
        img = bg.convert("RGB").copy()
    else:
        img = Image.new("RGB", (width, height), (8, 8, 12))
    deco = _decorations(width, height)
    img.paste(deco, (0, 0), deco)

    view = screen_view(snap) if mode == "live" else None
    if view and view[0] == "spike":
        img.paste(_red_layer(width, height), (0, 0))
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay, "RGBA")
    _frame_pulse["on"] = mode == "live" and (snap.get("live") or {}).get("state") == "PREGAME"
    if view:
        _draw_screen(od, snap, width, height, *view)
    elif mode == "live":
        _draw_live(od, snap, width, height)
    else:
        _draw_menu(od, snap, width, height)
    img.paste(overlay, (0, 0), overlay)
    return img
