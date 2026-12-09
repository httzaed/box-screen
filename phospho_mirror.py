"""
Phospho sur l'écran du boîtier : copie en direct du bonhomme du dashboard.

La page (ui/phospho/copies.js) dessine Phospho dans une image ~15 fois par seconde et l'envoie
à POST /api/phospho/frame. Ici on garde la dernière image reçue ; render.py la colle,
toujours au même endroit, en bas à droite de l'écran (paroles, visu, ASCII).

Si Phospho est caché (touche B) ou que sa tête devient l'écran des paroles (P), la page envoie « off » :
il disparaît du boîtier (et le reste après un redémarrage).
Si la page dort (fermée, cachée, jeu en plein écran), plus rien n'arrive : au bout de MAX_AGE secondes,
phospho_solo prend le relais et l'anime tout seul avec ses visages exportés.
"""

import io
import re
import threading
import time

from PIL import Image

SIZE = (300, 386)          # taille envoyée par la page (même proportion que le dessin 420 × 540)
MARGIN_RIGHT = 20
MARGIN_BOTTOM = 4
RESERVE = SIZE[0] + MARGIN_RIGHT + 20   # largeur laissée libre à droite pour les paroles
MAX_AGE = 3.0                           # secondes sans image avant de le retirer

_lock = threading.Lock()
_img = None
_seen = 0.0
_accent = "#2bff88"                     # --grn du dashboard : vert, rouge pendant Valorant
_valo_seen = -99.0                      # dernier collage sur l'écran Valorant (tenue rouge en autonome)


def _off_flag():
    import phospho_solo
    return phospho_solo.KIT_DIR / "hidden"


def _set_off(on: bool) -> None:
    """Caché avec la touche B : gardé sur le disque, pour qu'il ne réapparaisse pas tout seul."""
    global _off
    if on == _off:
        return
    _off = on
    try:
        f = _off_flag()
        if on:
            f.parent.mkdir(exist_ok=True)
            f.touch()
        else:
            f.unlink(missing_ok=True)
    except OSError:
        pass


try:
    _off = _off_flag().exists()
except Exception:
    _off = False


def accent() -> str:
    """Couleur du thème envoyée par la page avec chaque image (bord de la bulle sur le bureau)."""
    return _accent


def receive(data: bytes, color: str = None) -> bool:
    """Image PNG / WebP de Phospho. Corps vide = « rien n'a bougé » (garde la dernière). b"off" = le retirer."""
    global _img, _seen, _accent
    now = time.monotonic()
    if color and re.fullmatch(r"#[0-9a-fA-F]{6}", color.strip()):
        _accent = color.strip().lower()
    if not data:
        with _lock:
            if _img is not None:
                _seen = now
        return True
    if data.strip() == b"off":
        with _lock:
            _img = None
        _set_off(True)
        return True
    if len(data) == SIZE[0] * SIZE[1] * 4:          # pixels bruts RGBA envoyés par la page
        im = Image.frombytes("RGBA", SIZE, data)
    else:                                           # image PNG / WebP
        im = Image.open(io.BytesIO(data))
        im.load()
        im = im.convert("RGBA")
    if im.size != SIZE:
        im = im.resize(SIZE, Image.LANCZOS)
    with _lock:
        _img = im
        _seen = now
    _set_off(False)
    return True


def current():
    """Image de Phospho : celle de la page si elle est récente, sinon Phospho autonome (None s'il est caché)."""
    with _lock:
        if _img is not None and time.monotonic() - _seen <= MAX_AGE:
            return _img
    if _off:
        return None
    try:
        import phospho_solo
        return phospho_solo.frame("valo" if time.monotonic() - _valo_seen < 1.5 else "normal")
    except Exception as e:
        if time.monotonic() - getattr(current, "_err", -99) > 60:
            current._err = time.monotonic()
            print(f"[PHOSPHO] autonome en erreur : {e}")
        return None


def from_page() -> bool:
    """Vrai si l'image vient de la page (donc pas de Phospho autonome)."""
    with _lock:
        return _img is not None and time.monotonic() - _seen <= MAX_AGE


def active() -> bool:
    return current() is not None


# Pendant Valorant : Phospho un peu plus petit, dans une colonne à droite que l'écran Valorant laisse libre
VALO_SIZE = (230, 296)
VALO_RESERVE = VALO_SIZE[0] + 30

_scaled = {"src": None, "size": None, "img": None}


def _sized(im, size):
    if size == SIZE:
        return im
    c = _scaled
    if c["src"] is not im or c["size"] != size:
        c.update(src=im, size=size, img=im.resize(size, Image.LANCZOS))
    return c["img"]


def paste(frame: Image.Image, size=SIZE, margin_right=MARGIN_RIGHT) -> Image.Image:
    """Renvoie une copie de l'image avec Phospho collé en bas à droite (ou l'image telle quelle)."""
    global _valo_seen
    if size == VALO_SIZE:
        _valo_seen = time.monotonic()
    im = current()
    if im is None or frame is None:
        return frame
    im = _sized(im, size)
    out = frame.copy()
    x = out.width - size[0] - margin_right
    y = out.height - size[1] - MARGIN_BOTTOM
    out.paste(im, (x, y), im)
    return out
