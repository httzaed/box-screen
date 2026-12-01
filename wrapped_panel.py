"""Wrapped de la semaine sur l'écran du boîtier.

Le dimanche à partir de 19 h, une seule fois par semaine, l'écran fait défiler
ta semaine en musique pendant 30 s (5 écrans de 6 s), puis reprend son cours.
Pas pendant une partie de Valorant : il attend la fin.
On peut aussi le lancer à la main : bouton « Sur le boîtier » du Wrapped (W),
ou POST /api/wrapped/panel.
"""
import json
import threading
import time
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
STATE_FILE = ROOT / "wrapped_panel_state.json"
SLIDE_S = 6.0
FADE_S = 0.5
SUNDAY_HOUR = 19

_lock = threading.Lock()
_show = {"data": None, "start": None}
_next_check = 0.0


def _week_id(now=None):
    y, w, _ = (now or datetime.now()).isocalendar()
    return f"{y}-W{w:02d}"


def _already_shown():
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8")).get("last") == _week_id()
    except (FileNotFoundError, ValueError):
        return False


def _mark_shown():
    try:
        STATE_FILE.write_text(json.dumps({"last": _week_id()}), encoding="utf-8")
    except OSError:
        pass


def start(manual=True):
    """Prépare les données (en arrière-plan) puis lance le défilé. Renvoie False si rien à montrer."""
    def _prepare():
        try:
            import wrapped
            data = wrapped.stats("week", 0)
        except Exception as e:
            print(f"[WRAPPED] écran du boîtier : {e}")
            return
        if data.get("empty"):
            print("[WRAPPED] rien d'écouté cette semaine : pas de défilé")
            return
        with _lock:
            _show.update(data=data, start=time.monotonic())
        _mark_shown()
        print(f"[WRAPPED] défilé sur le boîtier ({'à la demande' if manual else 'dimanche soir'})")
    threading.Thread(target=_prepare, daemon=True, name="wrapped-panel").start()
    return True


def _in_valorant_match():
    try:
        import valorant_source
        return valorant_source.panel_mode() == "live"
    except Exception:
        return False


def _maybe_auto():
    global _next_check
    now = time.monotonic()
    if now < _next_check:
        return
    _next_check = now + 30.0
    d = datetime.now()
    if d.weekday() == 6 and d.hour >= SUNDAY_HOUR and not _already_shown() and not _in_valorant_match():
        start(manual=False)


def frame_if_active(width, height):
    """Image du défilé si il est en cours, sinon None (et vérifie s'il faut le lancer)."""
    with _lock:
        data, t0 = _show["data"], _show["start"]
    if data is None:
        _maybe_auto()
        return None
    slides = _slides(data)
    t = time.monotonic() - t0
    if t >= SLIDE_S * len(slides):
        with _lock:
            _show.update(data=None, start=None)
        return None
    i = int(t // SLIDE_S)
    local = t - i * SLIDE_S
    img = slides[i](data, width, height, local)
    if local < FADE_S:                                   # fondu depuis le noir
        img = Image.blend(Image.new("RGB", img.size, (0, 0, 0)), img, local / FADE_S)
    elif local > SLIDE_S - FADE_S:
        img = Image.blend(Image.new("RGB", img.size, (0, 0, 0)), img, max(0.0, (SLIDE_S - local) / FADE_S))
    return img


# ── Dessin ───────────────────────────────────────────────────────────────────

def _theme():
    import render
    return render._font, render.COLOR_TEXT[:3], render.COLOR_ACCENT[:3]


def _base(width, height):
    return Image.new("RGB", (width, height), (8, 8, 12))


def _ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def _center(draw, y, text, font, fill, width):
    tw = draw.textlength(text, font=font)
    draw.text(((width - tw) / 2, y), text, font=font, fill=fill)


def _fit(draw, text, font, max_w):
    while draw.textlength(text, font=font) > max_w and len(text) > 4:
        text = text[:-2].rstrip() + "…"
    return text


def _hours(minutes):
    return f"{minutes / 60:.1f}".replace(".", ",") + " h" if minutes >= 90 else f"{round(minutes)} min"


def _slide_intro(d, w, h, t):
    font, txt, acc = _theme()
    img = _base(w, h)
    dr = ImageDraw.Draw(img, "RGBA")
    _center(dr, 70, "TA SEMAINE EN MUSIQUE", font(40), acc, w)
    tot = d["totals"]
    big = _hours(tot["minutes"] * _ease(t / 1.5))       # le compteur monte
    _center(dr, 140, big, font(150), txt, w)
    _center(dr, 340, f"{tot['plays']} écoutes · {tot['tracks']} morceaux · {tot['artists']} artistes",
            font(34), txt + (180,), w)
    _center(dr, 395, d["period"]["label"], font(24), (120, 120, 130), w)
    return img


def _slide_list(title, rows, d, w, h, t):
    font, txt, acc = _theme()
    img = _base(w, h)
    dr = ImageDraw.Draw(img, "RGBA")
    dr.text((80, 40), title, font=font(40), fill=acc)
    f_main, f_sub = font(40), font(26)
    for i, (main, sub) in enumerate(rows[:5]):
        appear = _ease((t - 0.3 - i * 0.25) / 0.5)      # les lignes arrivent une par une
        if appear <= 0:
            continue
        y = 110 + i * 68
        x = 80 + int((1 - appear) * 60)
        col = tuple(int(c * appear) for c in txt)
        dr.text((x, y), f"{i + 1}", font=f_main, fill=tuple(int(c * appear) for c in acc))
        main = _fit(dr, main, f_main, w * 0.55)
        dr.text((x + 70, y), main, font=f_main, fill=col)
        mw = dr.textlength(main, font=f_main)
        dr.text((x + 90 + mw, y + 12), _fit(dr, sub, f_sub, w - (x + 110 + mw) - 60), font=f_sub,
                fill=tuple(int(c * 0.6 * appear) for c in txt))
    return img


def _slide_tracks(d, w, h, t):
    rows = [(x["title"], f"{x['artist']} · {x['plays']} écoutes") for x in d["top_tracks"]]
    return _slide_list("TOP MORCEAUX", rows, d, w, h, t)


def _slide_artists(d, w, h, t):
    rows = [(x["artist"], f"{_hours(x['minutes'])} · surtout « {x['top_track']} »") for x in d["top_artists"]]
    return _slide_list("TOP ARTISTES", rows, d, w, h, t)


def _slide_moments(d, w, h, t):
    font, txt, acc = _theme()
    img = _base(w, h)
    dr = ImageDraw.Draw(img, "RGBA")
    prof = d.get("profile") or {}
    _center(dr, 60, "TON PROFIL", font(32), acc, w)
    _center(dr, 105, (prof.get("label") or "").upper(), font(110), txt, w)
    _center(dr, 250, prof.get("detail") or "", font(30), txt + (200,), w)
    rep = d.get("on_repeat")
    if rep and t > 1.2:
        line = f"En boucle : « {rep['title']} » de {rep['artist']}, {rep['plays']} fois le {rep['weekday']}"
        _center(dr, 340, _fit(dr, line, font(30), w - 160), font(30), acc, w)
    return img


def _slide_days(d, w, h, t):
    font, txt, acc = _theme()
    img = _base(w, h)
    dr = ImageDraw.Draw(img, "RGBA")
    dr.text((80, 40), "TA SEMAINE, JOUR PAR JOUR", font=font(40), fill=acc)
    days = d.get("timeline") or []
    if not days:
        return img
    top = max(1.0, max(b["minutes"] for b in days))
    n = len(days)
    gap, x0, base_y, max_h = 30, 120, 400, 250
    bw = (w - 2 * x0 - gap * (n - 1)) / n
    grow = _ease((t - 0.3) / 1.2)
    peak = d.get("peak") or {}
    for i, b in enumerate(days):
        x = x0 + i * (bw + gap)
        bh = max_h * b["minutes"] / top * grow
        col = acc if b["date"] == peak.get("date") else tuple(int(c * 0.55) for c in txt)
        dr.rectangle([x, base_y - bh, x + bw, base_y], fill=col)
        _center_in(dr, x, bw, base_y + 10, b["label"], font(24), txt)
        if grow > 0.9 and b["minutes"]:
            _center_in(dr, x, bw, base_y - bh - 34, _hours(b["minutes"]), font(24), txt)
    return img


def _center_in(dr, x, bw, y, text, font, fill):
    tw = dr.textlength(text, font=font)
    dr.text((x + (bw - tw) / 2, y), text, font=font, fill=fill)


def _slides(d):
    out = [_slide_intro]
    if d.get("top_tracks"):
        out.append(_slide_tracks)
    if d.get("top_artists"):
        out.append(_slide_artists)
    if d.get("profile"):
        out.append(_slide_moments)
    if d.get("timeline"):
        out.append(_slide_days)
    return out
