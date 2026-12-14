"""Le classement du dimanche soir : le top 10 de la semaine de Hedi, présenté comme une émission de télé.

PLAN_SANS_TOKENS.md, idée 2. Sans IA : les chiffres viennent de l'historique d'écoute (wrapped.py), les phrases
de phospho_classement.toml, la voix de Piper (phospho_voice.announce).

Quelle semaine :
  - le dimanche à partir de 19 h : la semaine qui se finit (du lundi à ce dimanche) ;
  - sinon : la dernière semaine finie (« Phospho, le classement » marche toute la semaine).
Une émission proposée le dimanche et jamais regardée compte comme manquée : Phospho le fait remarquer, une fois,
au début de l'émission suivante.
Phospho la propose une fois, le dimanche après 19 h, quand Hedi est là et que rien ne joue (phospho_memory).

Pour chaque place, du 10 au 1 : le mouvement (« monte de 4 », « nouvelle entrée », « retour », « numéro 1 pour la
troisième semaine »), 15 s de l'extrait (extraits.py), une phrase de Phospho. Le numéro 1 rejoint la chambre :
un disque d'or par semaine.

Données (hors git) : phospho_classement.json. Test : python3 -m unittest test_phospho_classement
"""
from collections import Counter
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import random
import re
import threading
import time
import tomllib

ROOT = Path(__file__).resolve().parent
FILE = ROOT / "phospho_classement.json"
PHRASES = ROOT / "phospho_classement.toml"

TOP = 10
MIN_MORCEAUX = 3          # moins de morceaux dans la semaine : pas d'émission
HEURE = 19                # le dimanche, à partir de 19 h
GROSSE_MONTEE = 4         # « monte de 4 » ou plus : la phrase de la grosse montée
GARDER = 104              # semaines gardées (deux ans)
VID = re.compile(r"[A-Za-z0-9_-]{11}")

_lock = threading.Lock()
_emission = None          # l'émission en cours : ses phrases, que la page fait dire une par une


# ── Phrases ─────────────────────────────────────────────────────────────────

_phrases = {"mtime": None, "data": {}}


def phrases():
    try:
        mtime = PHRASES.stat().st_mtime_ns
    except OSError:
        return _phrases["data"]
    if mtime != _phrases["mtime"]:
        try:
            _phrases["data"] = tomllib.loads(PHRASES.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError) as exc:
            print(f"[Classement] {PHRASES.name} illisible : {exc}", flush=True)
        _phrases["mtime"] = mtime
    return _phrases["data"]


def dire(cas, rng=random, **valeurs):
    choix = phrases().get(cas) or [""]
    texte = rng.choice(choix if isinstance(choix, list) else [choix])
    try:
        return texte.format(**valeurs)
    except (KeyError, IndexError, ValueError):
        return texte


HUMEURS_VOIX = ("calme", "excite", "agace")
HUMEURS_DEFAUT = {"intro": "excite", "nouvelle": "excite", "grosse_montee": "excite", "numero1": "excite",
                  "numero1_detrone": "excite", "numero1_garde": "excite", "manquee": "agace"}


def humeur(cas):
    """Le ton de la voix pour un cas : la table [humeurs] du .toml, sinon HUMEURS_DEFAUT, sinon calme (None)."""
    table = phrases().get("humeurs")
    choix = table.get(cas) if isinstance(table, dict) and cas in table else HUMEURS_DEFAUT.get(cas)
    return choix if choix in HUMEURS_VOIX else None


def _fois(n):
    return {1: "première", 2: "deuxième", 3: "troisième", 4: "quatrième", 5: "cinquième"}.get(n, f"{n}e")


# ── Données ─────────────────────────────────────────────────────────────────

def lire():
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("semaines", {})
    data.setdefault("or", [])
    return data


def ecrire(data):
    tmp = FILE.with_name(FILE.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, FILE)


# ── La semaine ──────────────────────────────────────────────────────────────

def lundi(now, offset=0):
    """Le lundi de la semaine (offset 0 : celle de now, -1 : la précédente), au format AAAA-MM-JJ."""
    day0 = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return (day0 - timedelta(days=day0.weekday()) + timedelta(weeks=offset)).strftime("%Y-%m-%d")


def offset_a_presenter(now):
    """0 le dimanche à partir de 19 h (la semaine qui se finit), sinon -1 (la dernière semaine finie)."""
    return 0 if now.weekday() == 6 and now.hour >= HEURE else -1


def top(now, offset, rows=None):
    """Le top 10 d'une semaine : [{"rang", "cle", "artist", "title", "plays", "minutes", "vid"}]."""
    import wrapped
    rows = wrapped._prepare(wrapped.load_history()) if rows is None else rows
    start, end, _ = wrapped._period_bounds("week", offset, now)
    t0, t1 = start.timestamp(), end.timestamp()
    noms, titres = {}, {}
    for r in rows:
        noms.setdefault(r["tk"], Counter())[r["a"]] += 1
        titres.setdefault(r["tk"], Counter())[r["ti"]] += 1
    compte, minutes, vids = Counter(), Counter(), {}
    for r in rows:
        if t0 <= r["t"] < t1:
            compte[r["tk"]] += 1
            minutes[r["tk"]] += float(r.get("listened") or 0) / 60
            if VID.fullmatch(str(r.get("vid") or "")):
                vids[r["tk"]] = r["vid"]
    ordre = sorted(compte, key=lambda k: (-compte[k], -minutes[k], k))[:TOP]
    return [{"rang": i + 1, "cle": k, "artist": noms[k].most_common(1)[0][0], "title": titres[k].most_common(1)[0][0],
             "plays": compte[k], "minutes": round(minutes[k]), "vid": vids.get(k)} for i, k in enumerate(ordre)]


def mouvement(cle, rang, avant, historique):
    """Ce qui a changé pour ce morceau depuis la semaine d'avant.
    avant : le top de la semaine d'avant ; historique : les tops plus anciens (listes), du plus récent au plus vieux."""
    prec = next((x["rang"] for x in avant if x["cle"] == cle), None)
    if prec is None:
        deja = any(any(x["cle"] == cle for x in t) for t in historique)
        return {"type": "retour" if deja else "nouvelle"}
    if prec > rang:
        return {"type": "monte", "de": prec - rang}
    if prec < rang:
        return {"type": "descend", "de": rang - prec}
    return {"type": "stable"}


def semaines_au_sommet(cle, tops):
    """Semaines de suite où ce morceau est numéro 1, celle-ci comprise. tops : du plus récent au plus vieux."""
    n = 0
    for t in tops:
        if t and t[0]["cle"] == cle:
            n += 1
        else:
            break
    return n


# ── L'émission ──────────────────────────────────────────────────────────────

def _numero_extrait(cle):
    try:
        import extraits
        return extraits.numero(cle)
    except Exception:
        return None


def _cas(place, mvt, sommet, ancien_n1):
    """Le cas de la phrase d'une place (clé de phospho_classement.toml)."""
    if place["rang"] == 1:
        return "numero1_garde" if sommet >= 2 else "numero1_detrone" if ancien_n1 else "numero1"
    if mvt["type"] == "monte":
        return "grosse_montee" if mvt["de"] >= GROSSE_MONTEE else "monte"
    return {"nouvelle": "nouvelle", "retour": "retour", "stable": "stable", "descend": "descend"}.get(mvt["type"])


def _phrase(place, mvt, sommet, ancien_n1, rng):
    v = {"artiste": place["artist"], "titre": place["title"], "ecoutes": place["plays"], "rang": place["rang"],
         "minutes": place["minutes"], "de": mvt.get("de", 0), "fois": _fois(sommet), "ancien": ancien_n1 or ""}
    return dire(_cas(place, mvt, sommet, ancien_n1), rng, **v)


def emission(now=None, rng=random, rows=None):
    """Prépare l'émission. {"ok", "semaine", "lundi", "intro", "places" (du 10 au 1), "fin"} ou {"ok": False, "message"}."""
    global _emission
    now = now or datetime.now()
    off = offset_a_presenter(now)
    import wrapped
    rows = wrapped._prepare(wrapped.load_history()) if rows is None else rows
    cette = top(now, off, rows)
    if len(cette) < MIN_MORCEAUX:
        return {"ok": False, "message": dire("pas_assez", rng)}
    with _lock:
        data = lire()
        cle_lundi = lundi(now, off)
        avant = top(now, off - 1, rows)
        anciens = [s["top"] for k, s in sorted(data["semaines"].items(), reverse=True)
                   if k < lundi(now, off - 1) and s.get("top")]
        tops = [cette, avant] + anciens
        n1 = cette[0]
        sommet = semaines_au_sommet(n1["cle"], tops)
        ancien_n1 = avant[0]["artist"] if avant and avant[0]["cle"] != n1["cle"] else None
        places, humeurs = [], []
        for p in reversed(cette):
            mvt = mouvement(p["cle"], p["rang"], avant, anciens)
            humeurs.append(humeur(_cas(p, mvt, sommet, ancien_n1)))
            places.append({**{k: p[k] for k in ("rang", "artist", "title", "plays", "minutes", "vid")},
                           "mouvement": mvt, "semaines_n1": sommet if p["rang"] == 1 else 0,
                           "n": _numero_extrait(p["cle"]), "phrase": _phrase(p, mvt, sommet, ancien_n1, rng)})
        semaine = data["semaines"].setdefault(cle_lundi, {})
        semaine["top"] = [{k: p[k] for k in ("rang", "cle", "artist", "title", "plays")} for p in cette]
        prec = data["semaines"].setdefault(lundi(now, off - 1), {})
        if avant and not prec.get("top"):
            prec["top"] = [{k: p[k] for k in ("rang", "cle", "artist", "title", "plays")} for p in avant]
        # Proposée un dimanche, jamais regardée : Phospho le fait remarquer, une fois
        manquees = [k for k, s in data["semaines"].items()
                    if s.get("propose") and not s.get("vu") and not s.get("dit") and k < cle_lundi]
        intro = dire("intro", rng, n=len(cette))
        humeur_intro = humeur("intro")
        if manquees:
            intro = dire("manquee", rng) + " " + intro
            humeur_intro = humeur("manquee")
            for k in manquees:
                data["semaines"][k]["dit"] = True
        _garder(data)
        ecrire(data)
        label = wrapped._period_bounds("week", off, now)[2]
        _emission = {"lundi": cle_lundi, "textes": [intro] + [p["phrase"] for p in places] + [dire("fin", rng)],
                     "humeurs": [humeur_intro] + humeurs + [humeur("fin")],
                     "n1": {k: n1[k] for k in ("artist", "title", "vid")}}
        return {"ok": True, "semaine": label, "lundi": cle_lundi, "intro": intro, "places": places,
                "fin": _emission["textes"][-1]}


def _garder(data):
    for k in sorted(data["semaines"])[:-GARDER]:
        del data["semaines"][k]


def parler(i):
    """Phospho dit la phrase n° i de l'émission en cours (0 : l'intro, puis les places, puis la fin)."""
    with _lock:
        if not _emission or not isinstance(i, int) or not 0 <= i < len(_emission["textes"]):
            return {"ok": False}
        texte = _emission["textes"][i]
        ton = (_emission.get("humeurs") or [None] * (i + 1))[i]
    try:
        import phospho_voice
        dit = phospho_voice.announce(texte, humeur=ton)
    except Exception as exc:
        print(f"[Classement] voix indisponible ({type(exc).__name__})", flush=True)
        dit = False
    return {"ok": True, "voix": bool(dit), "texte": texte}


def vu(now=None):
    """L'émission est allée jusqu'au numéro 1 : la semaine est vue, le numéro 1 rejoint la chambre (disque d'or)."""
    now = time.time() if now is None else now
    with _lock:
        if not _emission:
            return {"ok": False}
        data = lire()
        semaine = data["semaines"].setdefault(_emission["lundi"], {})
        semaine["vu"] = now
        if not any(d.get("semaine") == _emission["lundi"] for d in data["or"]):
            data["or"].append({"semaine": _emission["lundi"], **_emission["n1"]})
        ecrire(data)
        return {"ok": True}


def disques_or(n=8):
    """Les numéros 1, du plus récent au plus vieux, pour la chambre."""
    return list(reversed(lire()["or"][-n:]))


# ── Quand le proposer ───────────────────────────────────────────────────────

def a_proposer(now=None, music_on=None):
    """Vrai le dimanche à partir de 19 h, une fois par semaine, si l'émission n'a pas été vue et que rien ne joue.
    music_on : True / False / None (on ne sait pas : on propose quand même)."""
    now = now or datetime.now()
    if now.weekday() != 6 or now.hour < HEURE or music_on:
        return False
    s = lire()["semaines"].get(lundi(now, 0), {})
    return not s.get("propose") and not s.get("vu")


def propose(now=None):
    """Note que Phospho l'a proposé cette semaine. Renvoie sa phrase."""
    now = now or datetime.now()
    with _lock:
        data = lire()
        data["semaines"].setdefault(lundi(now, 0), {})["propose"] = now.timestamp()
        ecrire(data)
    return dire("propose")

