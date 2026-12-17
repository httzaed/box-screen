"""Extraits de 15 s des morceaux de Hedi, pour le blind test, le classement et la radio (PLAN_SANS_TOKENS.md, idée 0).

Qui fait quoi :
1. Ici (environnement principal) : quels morceaux il faut, le travail donné à l'atelier IA (même bail de 30 s
   que le karaoké), le rangement dans `extraits/` et son index, et les ordres pause / reprise pour YouTube.
2. `align_worker.py` (atelier IA) : télécharge le morceau avec yt-dlp, saute le silence du départ, coupe 15 s
   avec ffmpeg et écrit le fichier à l'endroit donné.

Règles :
- L'extrait est le DÉBUT du morceau (choix de Hedi : il préfère deviner le début), silence du départ sauté.
- Le nom du fichier est un numéro au hasard : il ne donne jamais le titre (le blind test en a besoin).
- Aussi pendant que Hedi utilise le PC (demande de Hedi : il n'a pas à attendre) : c'est court, en priorité
  Windows la plus basse. Jamais en partie.
- Un échec n'est pas retenté avant 7 jours.

Données (hors git) : `extraits/` (les .ogg et `index.json`). Test : python3 -m unittest test_extraits
"""
from collections import Counter
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import secrets
import threading
import time
import uuid

ROOT = Path(__file__).resolve().parent
DIR = ROOT / "extraits"
INDEX = DIR / "index.json"

LONGUEUR = 15.0         # s : durée d'un extrait
TOP_SEMAINE = 10        # le classement du dimanche
TOP_TOUT = 60           # le blind test
TOP_OUBLIES = 20        # les extraits « du passé » du blind test
OUBLI_JOURS = 60        # plus écouté depuis ce nombre de jours = oublié
OUBLI_ECOUTES = 5       # et au moins ce nombre d'écoutes avant
RETRY = 7 * 86400       # un échec attend une semaine
BAIL = 30.0             # s : le travail est rendu si l'atelier ne donne plus de nouvelles
MAX_DURATION = 600      # s : au-delà, ce n'est pas un morceau
CACHE_S = 600.0         # s : la liste des morceaux voulus est recalculée au plus toutes les 10 min
MIN_OCTETS = 2000       # un vrai extrait de 15 s pèse bien plus

VID = re.compile(r"[A-Za-z0-9_-]{11}")
NUM = re.compile(r"[0-9]{6}")

_lock = threading.Lock()
_active = None
_liste = {"at": None, "morceaux": []}
_status = {"etat": "en attente"}


# ── L'index ─────────────────────────────────────────────────────────────────

def lire_index():
    try:
        data = json.loads(INDEX.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("morceaux", {})
    data.setdefault("echecs", {})
    return data


def ecrire_index(data):
    DIR.mkdir(exist_ok=True)
    tmp = INDEX.with_name("index.json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, INDEX)


def nouveau_numero(index, rng=secrets.randbelow):
    """Un numéro à 6 chiffres pas encore pris (ni dans l'index, ni sur le disque)."""
    pris = {m.get("n") for m in index["morceaux"].values()}
    for _ in range(1000):
        n = f"{100000 + rng(900000)}"
        if n not in pris and not (DIR / f"{n}.ogg").exists():
            return n
    raise RuntimeError("Plus de numéro libre")


# ── Les morceaux voulus ─────────────────────────────────────────────────────

def morceaux_voulus(now=None, tous=False):
    """Les morceaux qui doivent avoir un extrait, du plus utile au moins utile :
    top 10 de la semaine, puis les 60 plus écoutés, puis les 20 oubliés.
    tous : puis tout le reste de l'historique, du plus au moins écouté (pour analyse_son, pas pour les extraits).
    Chaque entrée : {"cle", "artist", "title", "vid", "duration", "pour"}. Sans durée connue : pas d'extrait."""
    import wrapped
    now = now or datetime.now()
    rows = wrapped._prepare(wrapped.load_history())
    debut_semaine = wrapped._period_bounds("week", 0, now)[0].timestamp()
    limite_oubli = (now - timedelta(days=OUBLI_JOURS)).timestamp()
    tout, semaine, recent = Counter(), Counter(), set()
    info = {}
    for r in rows:
        cle = r["tk"]
        tout[cle] += 1
        if r["t"] >= debut_semaine:
            semaine[cle] += 1
        if r["t"] >= limite_oubli:
            recent.add(cle)
        d = info.setdefault(cle, {"artist": Counter(), "title": Counter(), "vid": None, "duration": None})
        d["artist"][r["a"]] += 1
        d["title"][r["ti"]] += 1
        if VID.fullmatch(str(r.get("vid") or "")):
            d["vid"] = r["vid"]                      # la dernière version écoutée
        try:
            if float(r.get("duration") or 0) > 0:
                d["duration"] = float(r["duration"])
        except (TypeError, ValueError):
            pass
    oublies = [(c, n) for c, n in tout.most_common() if c not in recent and n >= OUBLI_ECOUTES][:TOP_OUBLIES]
    ordre = ([(c, "semaine") for c, _ in semaine.most_common(TOP_SEMAINE)]
             + [(c, "tout") for c, _ in tout.most_common(TOP_TOUT)]
             + [(c, "oubli") for c, _ in oublies])
    if tous:
        ordre += [(c, "reste") for c, _ in tout.most_common()]
    out, vus = [], set()
    for cle, pour in ordre:
        d = info[cle]
        if cle in vus or not d["duration"] or d["duration"] > MAX_DURATION:
            continue
        vus.add(cle)
        out.append({"cle": cle, "artist": d["artist"].most_common(1)[0][0],
                    "title": d["title"].most_common(1)[0][0], "vid": d["vid"],
                    "duration": d["duration"], "pour": pour})
    return out


def _voulus():
    now = time.monotonic()
    if _liste["at"] is None or now - _liste["at"] > CACHE_S:
        _liste["morceaux"] = morceaux_voulus()
        _liste["at"] = now
    return _liste["morceaux"]


def a_faire(voulus, index, now=None):
    """Les morceaux voulus sans extrait, sans échec de moins de 7 jours."""
    now = time.time() if now is None else now
    out = []
    for m in voulus:
        if m["cle"] in index["morceaux"]:
            continue
        echec = index["echecs"].get(m["cle"])
        if echec and now - float(echec.get("at") or 0) < RETRY:
            continue
        out.append(m)
    return out


# ── Le travail de l'atelier IA (même principe que karaoke_align) ─────────────

def _en_partie():
    import karaoke_align
    return karaoke_align.in_game()


def job():
    """Le prochain extrait à fabriquer, ou None. Appelé par align_worker toutes les 2 s environ."""
    global _active
    with _lock:
        if _en_partie():
            _active = None
            _status.update(etat="pause en partie")
            return None
        if _active and time.monotonic() < _active["until"]:
            return None
        _active = None
        index = lire_index()
        restants = a_faire(_voulus(), index)
        _status["a_faire"] = len(restants)
        if not restants:
            _status.update(etat="tout est prêt")
            return None
        m = restants[0]
        DIR.mkdir(exist_ok=True)
        n = nouveau_numero(index)
        _active = {**m, "id": uuid.uuid4().hex, "kind": "extrait", "n": n,
                   "sortie": str(DIR / f"{n}.ogg"), "longueur": LONGUEUR,
                   "until": time.monotonic() + BAIL}
        _status.update(etat="fabrication")
        # L'atelier reçoit ce qu'il faut pour trouver la vidéo (comme le karaoké), rien de plus.
        travail = {k: _active[k] for k in ("id", "kind", "artist", "title", "duration", "sortie", "longueur")}
        if m["vid"]:
            travail["video_id"] = m["vid"]
        return travail


def heartbeat(token):
    global _active
    with _lock:
        if not _active or _active["id"] != token:
            return False
        if _en_partie():
            _active = None
            _status.update(etat="pause en partie")
            return False
        _active["until"] = time.monotonic() + BAIL
        return True


def fichier_valide(path):
    try:
        with open(path, "rb") as f:
            head = f.read(4)
        return head == b"OggS" and Path(path).stat().st_size >= MIN_OCTETS
    except OSError:
        return False


def finish(body):
    """Résultat de l'atelier : {"id", "debut", "duree"} ou {"id", "error"}."""
    global _active
    with _lock:
        if not _active or _active["id"] != body.get("id"):
            return False
        travail, _active = _active, None
        index = lire_index()
        sortie = Path(travail["sortie"])
        try:
            if body.get("error"):
                raise ValueError(str(body["error"])[:240])
            if not fichier_valide(sortie):
                raise ValueError("Fichier absent ou abîmé")
            index["morceaux"][travail["cle"]] = {
                "n": travail["n"], "fichier": sortie.name,
                "debut": round(float(body.get("debut") or 0.0), 2),
                "duree": round(float(body.get("duree") or travail["longueur"]), 2),
                "date": time.time(), "artist": travail["artist"], "title": travail["title"],
                "vid": travail.get("vid")}
            index["echecs"].pop(travail["cle"], None)
            _status.update(etat="fabrication terminée")
        except (ValueError, TypeError) as exc:
            try:
                sortie.unlink()
            except OSError:
                pass
            index["echecs"][travail["cle"]] = {"at": time.time(), "raison": str(exc)[:240]}
            print(f"[Extraits] Échec {travail['artist']} - {travail['title']} : {exc}", flush=True)
            _status.update(etat="échec : " + str(exc)[:120])
        ecrire_index(index)
        return True


# ── Pour la page et les autres modules ──────────────────────────────────────

def chemin(n):
    """Le fichier de l'extrait n° n (6 chiffres), ou None."""
    if not NUM.fullmatch(str(n or "")):
        return None
    f = DIR / f"{n}.ogg"
    return f if f.is_file() else None


def numero(cle):
    """Le numéro de l'extrait d'un morceau (clé wrapped « artiste|titre »), ou None."""
    m = lire_index()["morceaux"].get(cle)
    return m["n"] if m and chemin(m.get("n")) else None


def status():
    """L'état pour la page, sans aucun titre (le blind test ne doit rien dévoiler)."""
    index = lire_index()
    with _lock:
        return {"prets": sum(1 for m in index["morceaux"].values() if chemin(m.get("n"))),
                "echecs": len(index["echecs"]), "a_faire": _status.get("a_faire"),
                "etat": _status["etat"], "en_cours": bool(_active and time.monotonic() < _active["until"])}


# ── YouTube en pause pendant un extrait ─────────────────────────────────────
# L'extension youtube_sync envoie la position toutes les 0,5 s quand ça joue, un signe de vie toutes les 1,5 s
# sinon. L'ordre part dans la réponse. On ne relance que ce qu'on a mis en pause.

JOUE_S = 2.0            # une position reçue il y a moins de 2 s : YouTube joue
ORDRE_S = 10.0          # un ordre pas pris dans ce délai est oublié

_yt = {"ordre": None, "depuis": 0.0, "a_pause": False, "joue": float("-inf")}


def pause_youtube(now=None):
    """Met YouTube en pause s'il joue. Renvoie True si une pause est demandée."""
    now = time.monotonic() if now is None else now
    with _lock:
        if now - _yt["joue"] > JOUE_S:
            return False
        _yt.update(ordre="pause", depuis=now, a_pause=True)
        return True


def reprise_youtube(now=None):
    """Relance YouTube seulement si c'est nous qui l'avons mis en pause."""
    now = time.monotonic() if now is None else now
    with _lock:
        if not _yt["a_pause"]:
            return False
        _yt.update(ordre="reprise", depuis=now, a_pause=False)
        return True


def ordre_youtube(evenement, now=None):
    """Appelé à chaque message de l'extension ("position" ou "vie"). Renvoie ce qu'il faut ajouter à la réponse."""
    now = time.monotonic() if now is None else now
    with _lock:
        if evenement == "position":
            _yt["joue"] = now
        ordre = _yt["ordre"]
        if ordre and now - _yt["depuis"] > ORDRE_S:
            _yt["ordre"] = ordre = None
        if ordre == "pause":
            if evenement == "position":
                return {"pause": True}
            _yt["ordre"] = None                      # signe de vie : la vidéo est bien en pause
        elif ordre == "reprise":
            _yt["ordre"] = None
            if evenement == "vie":
                return {"reprise": True}
        return {}
