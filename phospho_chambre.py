"""Chambre de Phospho : les objets qu'il a gagnés (disques, trophée, cadre).

Tout vient de fichiers déjà écrits par le reste du projet :
- phospho_gouts.json   : l'artiste du mois (un disque par mois, ils s'accumulent ici)
- valorant_cache.json  : le nombre de clutchs gagnés (le trophée)
- phospho_memory.json  : le dernier échange gardé (le cadre)
Seuls les disques ont besoin d'une mémoire à eux : phospho_chambre.json, hors git.
"""
import json
import os
import re
import threading
import time
from pathlib import Path

_DIR = Path(__file__).parent
FILE = _DIR / "phospho_chambre.json"
GOUTS = _DIR / "phospho_gouts.json"
VALO = _DIR / "valorant_cache.json"
MEMORY = _DIR / "phospho_memory.json"
CADRE_MAX = 160          # longueur maximale de la phrase du cadre
VID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")   # identifiant de vidéo YouTube

_lock = threading.Lock()


def _load(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save(path, data):
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def record_disc(data, gouts):
    """Range le disque du mois lu dans les goûts. Renvoie True si la chambre a changé."""
    month = gouts.get("month")
    artist = gouts.get("artiste_du_mois")
    if not isinstance(month, str) or len(month) != 7 or not isinstance(artist, dict):
        return False
    name = artist.get("artist")
    if not isinstance(name, str) or not name.strip():
        return False
    plays = artist.get("ecoutes")
    disc = {"artist": name.strip(), "ecoutes": plays if isinstance(plays, int) and not isinstance(plays, bool) else 0}
    if isinstance(artist.get("ak"), str) and artist["ak"]:
        disc["ak"] = artist["ak"]
    if not isinstance(data.get("disques"), dict):
        data["disques"] = {}
    old = data["disques"].get(month)
    if isinstance(old, dict) and old.get("ak") == disc.get("ak") and old.get("vid"):
        disc["vid"] = old["vid"]                     # même artiste : on garde la pochette déjà trouvée
    if old == disc:
        return False
    data["disques"][month] = disc
    return True


def cover_vid(plays, ak, month):
    """Vidéo la plus écoutée de l'artiste pendant le mois : sa miniature sert de pochette."""
    count = {}
    for p in plays:
        vid, t = p.get("vid"), p.get("t")
        if p.get("ak") != ak or not isinstance(vid, str) or not VID_RE.match(vid) or not isinstance(t, (int, float)):
            continue
        if time.strftime("%Y-%m", time.localtime(t)) == month:
            count[vid] = count.get(vid, 0) + 1
    return max(count, key=lambda v: (count[v], v)) if count else None


def find_covers(data, load_plays):
    """Complète la pochette des disques qui n'en ont pas encore. Renvoie True si la chambre a changé."""
    discs = data.get("disques")
    todo = [(m, d) for m, d in (discs.items() if isinstance(discs, dict) else ())
            if isinstance(d, dict) and d.get("ak") and not d.get("vid") and not d.get("no_vid")]
    if not todo:
        return False
    try:
        plays = load_plays()
    except Exception as exc:                          # l'historique peut manquer ou être en cours d'écriture
        print(f"[PHOSPHO] Pochettes de la chambre indisponibles ({type(exc).__name__}).", flush=True)
        return False
    for month, disc in todo:
        vid = cover_vid(plays, disc["ak"], month)
        if vid:
            disc["vid"] = vid
        else:
            disc["no_vid"] = True
    return True


def _plays():
    import wrapped
    return wrapped._prepare(wrapped.load_history())


def clutches(cache):
    """Nombre de clutchs gagnés, toutes parties confondues, ou None si inconnu."""
    try:
        count = cache["stats"]["all"]["duels"]["clutches"]
    except (KeyError, TypeError):
        return None
    return count if isinstance(count, int) and not isinstance(count, bool) and count >= 0 else None


def last_liked(memory):
    """Dernier échange gardé (clic sur Phospho après une réponse), ou None."""
    liked = memory.get("liked_exchanges")
    for exchange in reversed(liked if isinstance(liked, list) else []):
        if isinstance(exchange, dict) and isinstance(exchange.get("answer"), str) and exchange["answer"].strip():
            text = " ".join(exchange["answer"].split())
            if len(text) > CADRE_MAX:
                text = text[:CADRE_MAX - 1].rstrip() + "…"
            at = exchange.get("at")
            return {"text": text, "at": at if isinstance(at, (int, float)) and not isinstance(at, bool) else None}
    return None


def view(data, clutch_count, liked):
    discs = data.get("disques")
    rows = [{"month": month, "artist": disc.get("artist"), "ecoutes": disc.get("ecoutes", 0),
             "thumbnail": f"https://i.ytimg.com/vi/{disc['vid']}/hqdefault.jpg"
             if isinstance(disc.get("vid"), str) and VID_RE.match(disc["vid"]) else None}
            for month, disc in sorted((discs if isinstance(discs, dict) else {}).items())
            if isinstance(disc, dict) and disc.get("artist")]
    return {"disques": rows,
            "trophee": {"count": clutch_count} if clutch_count else None,
            "cadre": liked}


def snapshot():
    with _lock:
        data = _load(FILE)
        changed = record_disc(data, _load(GOUTS))
        if find_covers(data, _plays) or changed:
            try:
                _save(FILE, data)
            except OSError as exc:
                print(f"[PHOSPHO] Chambre non sauvegardée ({type(exc).__name__}).", flush=True)
        return view(data, clutches(_load(VALO)), last_liked(_load(MEMORY)))
