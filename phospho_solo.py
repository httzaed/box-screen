"""
Phospho autonome : il reste vivant sur le boîtier (et sur le bureau) quand la page du dashboard dort.

La page exporte une fois ses visages en images (POST /api/phospho/kit/<tenue>-<visage>, gardées dans
phospho_kit/) : tenue normale et tenue Valorant, debout au repos. Ici on anime ces images sans navigateur :
  - respiration au repos, rebond et balancement sur le beat (bpm_source) ;
  - bouche qui suit les mots chantés (karaoké de lyrics_source) ;
  - saut sur une alerte dorée, effondrement sur une rouge (panel_alerts) ;
  - en partie de Valorant : concentré, stressé si la spike est posée, KO quand tu es mort, pièces à l'achat.

phospho_mirror.current() n'appelle ce module que si la page n'envoie plus d'images et que Phospho
n'a pas été caché (touche B).
"""

import io
import math
import re
import threading
import time
from pathlib import Path

from PIL import Image, ImageDraw

import couleurs
import phospho_gouts
import phospho_humeur

KIT_DIR = Path(__file__).parent / "phospho_kit"
SIZE = (300, 386)                  # même taille que les images envoyées par la page
FOOT = (150, 369)                  # point entre les pieds dans l'image (viewBox -10 -30 420 540 réduit à 300 × 386)
FPS = 20
NAME_RE = re.compile(r"(normal|valo)-[a-z0-9]{2,20}")

_lock = threading.Lock()
_kit: dict = {}                    # nom -> image RGBA (chargée à la demande)
_missing: set = set()
_cache = {"key": None, "img": None, "at": 0.0}
_beat = {"seq": None, "t": -10.0, "side": 1}
_alert = {"start": None, "kind": "", "seen": 0.0}
_dead = {"since": None}
_lyr = {"pos": None, "seen": 0.0}
_dance = {"since": None, "frame_at": None, "next": 0.0}


# ── Kit d'images ────────────────────────────────────────────────────────────

def save(name: str, data: bytes) -> None:
    """Image d'un visage envoyée par la page (PNG)."""
    if not NAME_RE.fullmatch(name or ""):
        raise ValueError("Nom d'image inconnu.")
    im = Image.open(io.BytesIO(data))
    im.load()
    im = im.convert("RGBA")
    if im.size != SIZE:
        im = im.resize(SIZE, Image.LANCZOS)
    KIT_DIR.mkdir(exist_ok=True)
    tmp = KIT_DIR / (name + ".tmp")
    im.save(tmp, "PNG")
    tmp.replace(KIT_DIR / (name + ".png"))
    with _lock:
        _kit[name] = im
        _missing.discard(name)
        _cache["key"] = None


def version() -> str:
    try:
        return (KIT_DIR / "version.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def set_version(v: str) -> None:
    KIT_DIR.mkdir(exist_ok=True)
    (KIT_DIR / "version.txt").write_text(str(v or "")[:300], encoding="utf-8")


def _sprite(outfit: str, face: str):
    name = f"{outfit}-{face}"
    with _lock:
        if name in _kit:
            return _kit[name]
        if name in _missing:
            return None
    try:
        with Image.open(KIT_DIR / (name + ".png")) as f:
            im = f.convert("RGBA")
        if im.size != SIZE:
            im = im.resize(SIZE, Image.LANCZOS)
    except (OSError, ValueError):
        im = None
    with _lock:
        if im is None:
            _missing.add(name)
        else:
            _kit[name] = im
    return im


def ready(outfit: str = "normal") -> bool:
    return _sprite(outfit, "neutre") is not None


# ── Ce qui se passe autour de lui ───────────────────────────────────────────

def _alert_now(now_wall: float):
    """(type d'alerte, secondes depuis son début) pour l'alerte affichée sur le boîtier, sinon None."""
    try:
        import panel_alerts
        a = panel_alerts._tick(now_wall)
    except Exception:
        return None
    if not a:
        return None
    return a.get("kind") or "", now_wall - float(a.get("start") or now_wall)


def _valo_state():
    """Lecture de l'écran Valorant : None hors partie, sinon {'dead', 'shop', 'spike', 'hp'}."""
    try:
        import valorant_source
        snap = valorant_source.screen_snapshot()
    except Exception:
        return None
    hud = snap.get("hud") if snap.get("fresh") else None
    if not hud:
        return None
    return {"dead": hud.get("spectating") is True and not hud.get("shop"), "shop": bool(hud.get("shop")),
            "spike": bool(hud.get("spike")), "hp": hud.get("health")}


def _music(now: float):
    """(musique en cours, temps depuis le dernier beat, n° du beat, BPM)."""
    try:
        import bpm_source
        ts, seq = bpm_source.get_beat_event()
        bpm = bpm_source.get_bpm()
    except Exception:
        return False, 9.0, 0, None
    b = _beat
    if seq != b["seq"]:
        if b["seq"] is not None:
            b["side"] = -b["side"]
        b["seq"], b["t"] = seq, ts or now
    since = now - b["t"]
    return (bpm is not None and since < 2.0), since, seq or 0, bpm


def _spoken(now: float):
    import phospho_voice
    return phospho_voice.mouth_level(now)


def _voice(now: float):
    """Karaoké. Renvoie (voix active, ouverture, entre deux lignes)."""
    try:
        import lyrics_source
        st = lyrics_source.get_state()
    except Exception:
        return None
    if not st or not st.get("playing"):
        return None
    k = st.get("karaoke") or {}
    words = k.get("words") or []
    pos = st.get("position")
    if not words or not isinstance(pos, (int, float)):
        return None
    if pos != _lyr["pos"]:                      # position annoncée : on la prolonge jusqu'à maintenant
        _lyr["pos"], _lyr["seen"] = pos, now
    pos = pos + min(1.5, now - _lyr["seen"])
    first, last_end = words[0][2], words[-1][3]
    if pos < first - 0.6 or pos > last_end + 0.8:
        return False, 0.0, True
    for _cs, _ce, t0, t1 in words:
        if t0 - 0.03 <= pos < t1 + 0.03:
            d = max(t1 - t0, 0.08)
            f = min(1.0, max(0.0, (pos - t0) / d))
            n = max(1, round(d / 0.22))
            return True, abs(math.sin(math.pi * f * n)), False
    return False, 0.0, False


# ── Choix du visage et du mouvement ─────────────────────────────────────────

def _night(now_wall: float) -> bool:
    return time.localtime(now_wall).tm_hour < 6


ALERT_FACE = {"epic": "etoiles", "good": "victoire", "bad": "triste", "pc": "surpris", "": "content"}


def _update_dance_mood(dancing: bool, now: float, now_wall: float) -> None:
    with _lock:
        if not dancing:
            _dance.update(since=None, frame_at=None)
            return
        previous = _dance["frame_at"]
        if previous is None or now - previous > 1:
            _dance["since"] = now
        _dance["frame_at"] = now
        if now < _dance["next"] or now - _dance["since"] < 30:
            return
        _dance["next"] = now + phospho_humeur.DANCE_COOLDOWN
    phospho_humeur.record("danse", now_wall)


def _choose(outfit: str, now: float, now_wall: float):
    """Renvoie (visage, montée en px, rotation en degrés, écrasement -0.2..0.5)."""
    face, lift, rot = "neutre", 0.0, 0.0
    sq = 0.02 * math.sin(now * 2 * math.pi / 3.2)              # respiration
    music, since_beat, seq, bpm = _music(now)
    if music:
        beat = math.exp(-since_beat / 0.13)
        sq = 0.07 * beat
        lift = 5 * beat
        period = 60.0 / bpm if bpm else 0.5
        rot = 3.5 * _beat["side"] * math.sin(math.pi * min(1.0, since_beat / period))
        v = _voice(now)
        if v is None:
            face = "kiffe" if (seq // 8) % 2 == 0 else "content"
        elif v[2]:
            face = "kiffe"
        else:
            face = "chante2" if v[0] and v[1] > 0.45 else "chante"
    elif _night(now_wall):
        face = "fatigue"

    if outfit == "valo":
        vs = _valo_state()
        if vs is None:
            _dead["since"] = None
            if not music:
                face = "concentre"
        else:
            if vs["dead"]:
                _dead["since"] = _dead["since"] or now
                face = "ko" if now - _dead["since"] < 3 else "supporter"
                if face == "ko":
                    sq, rot, lift = 0.35, -3.0, 0.0
            else:
                _dead["since"] = None
                if vs["shop"]:
                    face = "pieces"
                elif vs["spike"]:
                    face = "stress"
                elif isinstance(vs["hp"], (int, float)) and 0 < vs["hp"] < 30:
                    face = "inquiet"
                else:
                    face = "concentre"
            if not music:
                rot = 0.0

    in_game = phospho_humeur.in_game()
    if not in_game:
        taste = phospho_gouts.update(now_wall, refresh=False)
        reaction = taste.get("reaction")
        if taste.get("rougit"):
            face = "rougit"
        elif reaction is not None:
            if reaction["elapsed_ms"] < 2000:
                face, lift, rot = "grimace", 0.0, -3.0
            else:
                face, lift, rot = "ouf", 4.0, 0.0
        elif music and taste.get("affinite") in ("chouchou", "artiste_du_mois") and not face.startswith("chante"):
            face = "kiffe"

    if not music and face in ("neutre", "concentre", "fatigue") and not in_game:
        mood = phospho_humeur.snapshot(now_wall)["niveau"]
        if mood != "normal":
            face = phospho_humeur.FACES[mood]

    a = _alert_now(now_wall)
    if a is not None:
        kind, age = a
        if age < 3.2:
            face = ALERT_FACE.get(kind, "content")
            if kind == "epic" and age < 0.65:                    # saut
                p = age / 0.65
                lift = 18 * math.sin(math.pi * p)
                sq = 0.12 if p < 0.12 else (-0.08 if p < 0.85 else 0.1)
                rot = 0.0
            elif kind == "bad" and age < 1.9:                    # il s'effondre, puis se relève
                face = "ko" if age < 1.3 else "triste"
                down = min(1.0, age / 0.25) if age < 1.4 else max(0.0, 1 - (age - 1.4) / 0.5)
                sq, rot, lift = 0.42 * down, 6.0 * down, 0.0
    dancing = (music and not in_game and face in ("content", "kiffe", "chante", "chante2")
               and not (a and a[1] < 3.2))
    _update_dance_mood(dancing, now, now_wall)
    return face, lift, rot, sq


def _compose(sprite: Image.Image, lift: float, rot: float, sq: float) -> Image.Image:
    """Écrase / étire depuis les pieds, penche autour des pieds, et soulève."""
    w, h = SIZE
    fx, fy = FOOT
    out = sprite
    if abs(sq) > 0.004:
        sy = 1 - sq * 0.55
        sx = 1 + sq * 0.25
        nw, nh = max(1, round(w * sx)), max(1, round(h * sy))
        scaled = sprite.resize((nw, nh), Image.BILINEAR)
        out = Image.new("RGBA", SIZE, (0, 0, 0, 0))
        out.paste(scaled, (round(fx - fx * sx), round(fy - fy * sy)), scaled)
    if abs(rot) > 0.2:
        out = out.rotate(rot, Image.BICUBIC, center=(fx, fy))
    if lift >= 0.5:
        shifted = Image.new("RGBA", SIZE, (0, 0, 0, 0))
        shifted.paste(out, (0, -round(lift)), out)
        out = shifted
    return out


def frame(outfit: str = "normal"):
    """Image de Phospho maintenant (RGBA 300 × 386), ou None si les images ne sont pas encore exportées.

    Même objet tant que rien ne change visiblement : la fenêtre du bureau ne réencode pas d'image pour rien.
    """
    now = time.monotonic()
    with _lock:
        if _cache["img"] is not None and _cache["outfit"] == outfit and now - _cache["at"] < 1 / FPS:
            return _cache["img"]
    if not ready(outfit):
        outfit = "normal"
        if not ready(outfit):
            return None
    speech = _spoken(now)
    face, lift, rot, sq = _choose(outfit, now, time.time())
    if speech is not None and face == "veille":
        face = "neutre"
    base_face = "chante" if face == "chante2" else face
    mouthless = _sprite(outfit, "muet" + base_face) if speech is not None and face != "ko" else None
    mouth = round(2 + 9 * speech) if mouthless is not None else None
    key = (outfit, face, mouth, round(lift), round(rot, 1), round(sq, 2))
    with _lock:
        if key == _cache["key"]:
            _cache["at"] = now
            return _cache["img"]
    if mouthless is not None:
        sprite = mouthless.copy()
        ink = "#ff2b3f" if outfit == "valo" else couleurs.boitier()["sig"]
        ImageDraw.Draw(sprite).ellipse((142, 159 - mouth, 158, 159 + mouth), fill=ink)
    else:
        sprite = _sprite(outfit, face) or _sprite(outfit, "neutre")
    img = _compose(sprite, lift, rot, sq)
    with _lock:
        _cache.update(key=key, img=img, at=now, outfit=outfit)
    return img


_cache["outfit"] = None
