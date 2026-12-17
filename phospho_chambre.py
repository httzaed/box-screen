"""Chambre de Phospho : les objets qu'il a gagnés (disques, trophée, cadre), et ce qui vit dans la pièce
(aquarium des artistes du mois, capsule d'il y a un mois, avis de recherche de la bête noire).
Et les traces de sa vie quand Hedi n'est pas là (clé "vie") : son carnet, le livre de la nuit, ses affiches,
ses fanzines, le mot laissé sur un post-it. Tout ça vient de phospho_vie.py.
Et son petit bazar (clé "bazar") : sa chambre suit l'appart de Hedi, vu par la caméra du salon (menage.py).

Tout vient de fichiers déjà écrits par le reste du projet :
- phospho_gouts.json   : l'artiste du mois (un disque par mois, ils s'accumulent ici)
- valorant_cache.json  : le nombre de clutchs gagnés (le trophée)
- valorant_history.json : l'agent le plus joué du mois (la figurine, en hologramme ASCII)
- phospho_memory.json  : le dernier échange gardé (le cadre)
Seuls les disques ont besoin d'une mémoire à eux : phospho_chambre.json, hors git.
L'aquarium et la capsule viennent de l'historique d'écoute, l'avis de recherche des récaps Valorant.
"""
import json
import os
import re
import threading
import time
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path

_DIR = Path(__file__).parent
FILE = _DIR / "phospho_chambre.json"
GOUTS = _DIR / "phospho_gouts.json"
VALO = _DIR / "valorant_cache.json"
VALO_HIST = _DIR / "valorant_history.json"
MEMORY = _DIR / "phospho_memory.json"
CADRE_MAX = 160          # longueur maximale de la phrase du cadre
VID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")   # identifiant de vidéo YouTube
AQUARIUM_MAX = 8         # poissons dans l'aquarium : les artistes les plus écoutés du mois
CAPSULE_DAYS = 30        # la capsule : ce qui jouait il y a 30 jours
CAPSULE_EXACT = 90 * 60  # « à cette heure » : à 90 min près. Sinon, l'écoute la plus proche ce jour-là.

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


def _quand(v):
    """Heure d'un match de l'historique (texte ISO de HenrikDev, ou nombre) en secondes, ou None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return v / 1000 if v > 1e12 else float(v)
    if isinstance(v, str) and v.strip():
        try:
            d = datetime.fromisoformat(v.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
        return d.timestamp()
    return None


def agent_slug(name):
    """'KAY/O' → 'kay-o' : le nom du fichier agents_ascii/<slug>.txt (comme valorant_source.agent_slug)."""
    s = unicodedata.normalize("NFD", str(name or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def figurine(rows, now):
    """La figurine : l'agent le plus joué depuis le 1er du mois (heure du PC). {"agent", "slug", "parties"} ou None.
    À égalité, celui joué le plus récemment."""
    debut = datetime.fromtimestamp(now).replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()
    compte, dernier = {}, {}
    for r in rows.values() if isinstance(rows, dict) else rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        agent, at = r.get("agent"), _quand(r.get("at"))
        if not isinstance(agent, str) or not agent.strip() or at is None or not debut <= at <= now + 60:
            continue
        agent = agent.strip()
        compte[agent] = compte.get(agent, 0) + 1
        dernier[agent] = max(dernier.get(agent, 0), at)
    if not compte:
        return None
    agent = max(compte, key=lambda a: (compte[a], dernier[a]))
    return {"agent": agent, "slug": agent_slug(agent), "parties": compte[agent]}


def _figurine():
    try:
        data = _load(VALO_HIST)
        return figurine(data.get("rows"), time.time())
    except Exception as exc:
        print(f"[PHOSPHO] figurine illisible ({type(exc).__name__})", flush=True)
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


def aquarium(plays, now):
    """Les artistes les plus écoutés du mois en cours : un poisson chacun, [{"artist", "ecoutes"}]."""
    month = time.strftime("%Y-%m", time.localtime(now))
    count, names = Counter(), {}
    for p in plays:
        t, ak = p.get("t"), p.get("ak")
        if ak and isinstance(t, (int, float)) and time.strftime("%Y-%m", time.localtime(t)) == month:
            count[ak] += 1
            names.setdefault(ak, Counter())[p.get("a") or ak] += 1
    return [{"artist": names[ak].most_common(1)[0][0], "ecoutes": n}
            for ak, n in sorted(count.items(), key=lambda x: (-x[1], x[0]))[:AQUARIUM_MAX]]


def capsule(plays, now):
    """Ce qui jouait il y a 30 jours, au plus près de cette heure : {"artist", "title", "vid", "at", "exact"}.
    vid : une vidéo du même morceau à relancer, ou None si aucune écoute n'en a gardé. None sans écoute ce jour-là."""
    target = now - CAPSULE_DAYS * 86400
    near = [p for p in plays if isinstance(p.get("t"), (int, float)) and abs(p["t"] - target) <= 12 * 3600]
    if not near:
        return None
    best = min(near, key=lambda p: abs(p["t"] - target))
    ok = lambda v: isinstance(v, str) and bool(VID_RE.match(v))
    vid = best.get("vid") if ok(best.get("vid")) else next(
        (p["vid"] for p in reversed(plays) if p.get("tk") == best.get("tk") and ok(p.get("vid"))), None)
    return {"artist": best.get("a"), "title": best.get("ti"), "vid": vid, "at": best["t"],
            "exact": abs(best["t"] - target) <= CAPSULE_EXACT}


def extras(now=None):
    """Aquarium, capsule et avis de recherche. Chaque partie peut manquer sans gêner les autres."""
    now = time.time() if now is None else now
    out = {"aquarium": [], "capsule": None, "avis": None}
    try:
        plays = _plays()
        out["aquarium"] = aquarium(plays, now)
        out["capsule"] = capsule(plays, now)
    except Exception as exc:
        print(f"[PHOSPHO] Aquarium et capsule indisponibles ({type(exc).__name__}).", flush=True)
    try:
        import coach_fiches
        out["avis"] = coach_fiches.bete_noire(now=now)
    except Exception as exc:
        print(f"[PHOSPHO] Avis de recherche indisponible ({type(exc).__name__}).", flush=True)
    return out


def vie():
    """Les traces de la vie de Phospho quand Hedi n'est pas là (phospho_vie.view), ou None si c'est illisible."""
    try:
        import phospho_vie
        return phospho_vie.view()
    except Exception as exc:
        print(f"[PHOSPHO] Vie secrète indisponible ({type(exc).__name__}).", flush=True)
        return None


def snapshot():
    with _lock:
        data = _load(FILE)
        changed = record_disc(data, _load(GOUTS))
        if find_covers(data, _plays) or changed:
            try:
                _save(FILE, data)
            except OSError as exc:
                print(f"[PHOSPHO] Chambre non sauvegardée ({type(exc).__name__}).", flush=True)
        return {**view(data, clutches(_load(VALO)), last_liked(_load(MEMORY))), **extras(), "vie": vie(),
                "blindtest": _carnet(), "disques_or": _disques_or(), "bazar": _bazar(),
                "figurine": _figurine(), "dossiers": _dossiers()}


def _carnet():
    """Le carnet du blind test (le buzzer sur l'étagère) : les 10 dernières parties, ou None."""
    try:
        import blindtest
        c = blindtest.carnet()
        return c if c["parties"] else None
    except Exception as exc:
        print(f"[PHOSPHO] carnet du blind test illisible ({type(exc).__name__})", flush=True)
        return None


def _dossiers():
    """Les dossiers de ses missions (phospho_missions.py), sur la table basse."""
    try:
        import phospho_missions
        return phospho_missions.pour_la_chambre()
    except Exception as exc:
        print(f"[PHOSPHO] dossiers illisibles ({type(exc).__name__})", flush=True)
        return []


def _bazar():
    """Ce qui traîne chez Phospho : le niveau du dernier relevé de l'appart de Hedi (menage.py), de 0 à 3."""
    try:
        import menage
        return {"niveau": menage.niveau_chambre()}
    except Exception as exc:
        print(f"[PHOSPHO] bazar de la chambre illisible ({type(exc).__name__})", flush=True)
        return {"niveau": 0}


def _disques_or():
    """Les numéros 1 du classement du dimanche, du plus récent au plus vieux (le mur de disques d'or)."""
    try:
        import phospho_classement
        return [{**d, "thumbnail": f"https://i.ytimg.com/vi/{d['vid']}/hqdefault.jpg"
                 if isinstance(d.get("vid"), str) and VID_RE.match(d["vid"]) else None}
                for d in phospho_classement.disques_or()]
    except Exception as exc:
        print(f"[PHOSPHO] disques d'or illisibles ({type(exc).__name__})", flush=True)
        return []
