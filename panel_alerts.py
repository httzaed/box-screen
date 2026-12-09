"""Alertes « commentaire » en grand sur l'écran du boîtier (1920 × 462).

Le dashboard envoie chaque alerte en POST /api/valorant/alert ; ce module la dessine par-dessus
toutes les frames envoyées au boîtier, quel que soit le mode (paroles, image, audio…),
le temps de l'alerte (carte qui entre par la gauche), puis la retire. Rien ne change quand il n'y a pas d'alerte.

    push(text, label, kind, life_ms)   affiche la carte sélectionnée par le dashboard
    wrap(send_frame)                    enveloppe panel._send_frame pour dessiner l'alerte active
"""

from __future__ import annotations

import datetime as _dt
import io
import json
import math
import os
import threading
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 462
ROTATE = 180                     # panel._image_to_jpeg tourne déjà chaque image de 180° (écran monté à l'envers)
SLIDE = 0.35                     # secondes d'entrée et de sortie

_lock = threading.Lock()
_current: dict | None = None
_pending: list[dict] = []
_last_seen: dict[str, float] = {}
# Même événement envoyé par plusieurs pages du dashboard (pistolet de la manche 13 de ce match, CPU au max…) :
# le premier passe, les autres sont ignorés pendant la pause propre à cet événement
_keys: dict[str, tuple[float, float]] = {}
KEY_MIN_SECONDS, KEY_MAX_SECONDS = 60, 3600
QUEUE_MAX = 5
DUPLICATE_SECONDS = 60
# Fun facts et lore : un seul toutes les 10 minutes, même si plusieurs pages du dashboard en envoient
FACT_LABELS = {"Fun fact", "Lore"}
FACT_GAP_SECONDS = 600
_last_fact: float | None = None
_fonts: dict = {}

COLORS = {"good": (240, 237, 232), "bad": (255, 77, 94), "pc": (255, 179, 71), "epic": (255, 200, 60), "": (208, 2, 27)}
FLASH = 0.28                     # durée du flash de couleur à l'entrée (secondes)
SHAKE = 0.5                      # durée du tremblement des alertes « bad » et « epic »
BG = (12, 6, 9)

# Journal de toutes les alertes affichées (une ligne JSON par alerte), tourné au-delà de 5 Mo
LOG_PATH = Path(__file__).resolve().parent / "alerts_log.jsonl"
LOG_MAX = 5 * 1024 * 1024


def _font(size: int, bold: bool = True):
    key = (size, bold)
    if key not in _fonts:
        for path in (("C:/Windows/Fonts/bahnschrift.ttf", "C:/Windows/Fonts/arialbd.ttf", "DejaVuSans-Bold.ttf")
                     if bold else ("C:/Windows/Fonts/bahnschrift.ttf", "C:/Windows/Fonts/arial.ttf", "DejaVuSans.ttf")):
            try:
                f = ImageFont.truetype(path, size)
                if "bahnschrift" in path:
                    try:
                        f.set_variation_by_name("Bold" if bold else "SemiBold")
                    except Exception:
                        pass
                _fonts[key] = f
                break
            except Exception:
                continue
        else:
            _fonts[key] = ImageFont.load_default()
    return _fonts[key]


def push(text: str, label: str = "Commentaire", kind: str = "", life_ms: int = 6000,
         *, round_event: dict | None = None, key: str | None = None, cooldown_ms: int | None = None) -> None:
    text = " ".join(str(text or "").split())
    if not text:
        return
    life = max(3.0, min(12.0, (life_ms or 6000) / 1000))
    with _lock:
        now = time.monotonic()
        for expired in [key for key, seen in _last_seen.items() if now - seen >= DUPLICATE_SECONDS]:
            del _last_seen[expired]
        duplicate = text in _last_seen
        if duplicate:
            _last_seen[text] = now
            return
        key = str(key or "")[:120]
        for old in [k for k, (seen, gap) in _keys.items() if now - seen >= gap]:
            del _keys[old]
        if key and key in _keys:
            return
        global _last_fact
        if label in FACT_LABELS:
            if _last_fact is not None and now - _last_fact < FACT_GAP_SECONDS:
                return
            _last_fact = now

        context = {}
        try:
            import valorant_source
            context = valorant_source.alert_context()
        except Exception:
            pass
        if round_event:
            rnd = round_event.get("round")
            if not context.get("match") or round_event.get("match") != context["match"] or type(rnd) is not int or rnd < 1:
                return
            context = {**context, "round": rnd, "round_source": "alert"}
        _last_seen[text] = now
        if key:
            try:
                gap = float(cooldown_ms) / 1000 if cooldown_ms else 600.0
            except (TypeError, ValueError):
                gap = 600.0
            _keys[key] = (now, max(KEY_MIN_SECONDS, min(KEY_MAX_SECONDS, gap)))
        _pending.append({"text": text[:180], "label": str(label or "Commentaire")[:30],
                         "kind": kind if kind in COLORS else "", "life": life, "context": context})
        if len(_pending) > QUEUE_MAX:
            _pending.pop(0)


def _log(a: dict) -> None:
    """Ajoute l'alerte à alerts_log.jsonl, avec le match et la manche Valorant en cours s'il y en a un."""
    if a["context"].get("custom"):
        return                                   # partie personnalisée : elle ne compte nulle part
    line = {"t": _dt.datetime.fromtimestamp(a["start"]).isoformat(timespec="milliseconds"),
            "label": a["label"], "kind": a["kind"], "text": a["text"], "life_s": a["life"]}
    line.update(a["context"])
    try:
        if LOG_PATH.exists() and LOG_PATH.stat().st_size > LOG_MAX:
            os.replace(LOG_PATH, LOG_PATH.with_suffix(".jsonl.1"))
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False, default=str) + "\n")
    except Exception as e:
        print(f"[ALERTES] Journal non écrit : {e}")


def _expired_clutch(alert: dict, now: float) -> bool:
    if alert["label"] != "Clutch en cours":
        return False
    from valorant_source import clutch_is_current
    return not clutch_is_current(alert["context"], now)


def _tick(now: float) -> dict | None:
    """Alerte à dessiner maintenant (avec sa progression), en avançant la file si besoin."""
    global _current
    with _lock:
        if _current and (now >= _current["start"] + _current["life"] or _expired_clutch(_current, now)):
            _current = None
        _pending[:] = [alert for alert in _pending if not _expired_clutch(alert, now)]
        if _current is None and _pending:
            index = next((i for i, a in enumerate(_pending)
                          if a["kind"] in ("epic", "bad") and a["context"].get("round") is not None), 0)
            _current = _pending.pop(index)
            _current["start"] = now
            _log(_current)
        return dict(_current) if _current else None


def active() -> bool:
    return _tick(time.time()) is not None


def _wrap_text(draw, text: str, font, max_w: int, max_lines: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if draw.textlength(test, font=font) <= max_w or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        while lines[-1] and draw.textlength(lines[-1] + "…", font=font) > max_w:
            lines[-1] = lines[-1][:-1]
        lines[-1] = lines[-1].rstrip() + "…"
    return lines


def overlay(img: Image.Image, now: float | None = None) -> Image.Image:
    """Dessine l'alerte active sur une frame 1920 × 462 (renvoie une copie)."""
    now = time.time() if now is None else now
    a = _tick(now)
    if a is None:
        return img
    t = now - a["start"]
    life = a["life"]
    if t > life:
        return img
    # Entrée et sortie : glisse depuis la droite (courbe douce)
    if t < SLIDE:
        k = 1 - (1 - t / SLIDE) ** 3
    elif t > life - SLIDE:
        k = max(0.0, (life - t) / SLIDE) ** 2
    else:
        k = 1.0
    base = img.convert("RGB")
    if base.size != (W, H):
        base = base.resize((W, H))
    out = base.copy()
    col = COLORS.get(a["kind"], COLORS[""])
    card_w = 1320
    x1 = int(card_w * k)             # bord droit de la carte : elle entre par la gauche
    if x1 <= 0:
        return base
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    skew = 70
    # Carte : grand aplat sombre en biais, liseré de couleur, bande d'accent à droite
    d.polygon([(0, 0), (x1, 0), (x1 - skew, H), (0, H)], fill=BG + (238,))
    d.polygon([(x1 - 22, 0), (x1, 0), (x1 - skew, H), (x1 - skew - 22, H)], fill=col + (255,))
    d.line([(0, 3), (x1 - 22, 3)], fill=col + (255,), width=6)
    if a["kind"] == "epic":
        d.line([(0, 16), (x1 - 26, 16)], fill=col + (160,), width=3)
        # Éclats qui défilent derrière le texte
        for i in range(14):
            sx = int((i * 137 + t * 900) % max(1, x1 - skew - 40))
            sy = 60 + (i * 53) % (H - 120)
            d.line([(sx, sy), (sx + 46, sy - 46)], fill=col + (70,), width=4)
    # Barre de vie en bas
    left = max(0.0, 1 - t / life)
    d.rectangle([0, H - 10, max(0, int((x1 - skew - 22) * left)), H], fill=col + (255,))
    # Texte (il glisse avec la carte)
    tx = x1 - card_w + 60
    max_w = card_w - skew - 130
    label_f = _font(34, bold=False)
    d.text((tx, 40), a["label"].upper(), font=label_f, fill=col + (255,))
    # La plus grande taille où toute la phrase tient, sans couper
    for size, max_lines in ((84, 2), (72, 3), (60, 4), (50, 5)):
        f = _font(size)
        full = _wrap_text(d, a["text"], f, max_w, 99)
        line_h = int(size * 1.12)
        if len(full) <= max_lines:
            lines = full
            break
    else:
        lines = _wrap_text(d, a["text"], f, max_w, max_lines)
    y = 100 + max(0, (H - 140 - len(lines) * line_h) // 2)
    for ln in lines:
        d.text((tx, y), ln, font=f, fill=(240, 237, 232, 255))
        y += line_h
    # Flash de couleur sur tout l'écran à l'entrée (plus fort pour les gros moments)
    if t < FLASH:
        alpha = int((1 - t / FLASH) * (150 if a["kind"] == "epic" else 85))
        out.paste(Image.new("RGB", (W, H), col), (0, 0), Image.new("L", (W, H), alpha))
    # Tremblement juste après l'entrée pour « Aïe » et les gros moments
    dx = 0
    if a["kind"] in ("bad", "epic") and SLIDE <= t < SLIDE + SHAKE:
        p = (t - SLIDE) / SHAKE
        dx = int(math.sin(p * math.pi * 7) * 16 * (1 - p))
    out.paste(layer, (dx, 0), layer)
    return out


def wrap(send_frame):
    """Enveloppe panel._send_frame(ep_out, ep_in, jpeg) : ajoute l'alerte active, sinon ne touche à rien."""
    if getattr(send_frame, "_with_alerts", False):
        return send_frame

    def _send(ep_out, ep_in, jpeg_data: bytes):
        if active():
            try:
                # La frame reçue est déjà tournée pour l'écran : on la remet à l'endroit, on dessine, on la retourne
                img = Image.open(io.BytesIO(jpeg_data)).convert("RGB")
                if ROTATE:
                    img = img.rotate(ROTATE)
                out = overlay(img)
                if ROTATE:
                    out = out.rotate(ROTATE)
                buf = io.BytesIO()
                out.save(buf, format="JPEG", quality=85)
                jpeg_data = buf.getvalue()
            except Exception as e:
                print(f"[ALERTES] Dessin impossible : {e}")
        return send_frame(ep_out, ep_in, jpeg_data)

    _send._with_alerts = True
    return _send
