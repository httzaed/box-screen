"""Qui parle à Phospho ? (17 décembre, PLAN_PHOSPHO_MALIN.md étape 10)

voice_worker.py envoie avec chaque phrase la signature de la voix (voix_empreinte.py : 192 nombres, pas du son).
juger() la compare à celle de Hedi et à celles des potes qui ont dit oui :
  « hedi » (SEUIL_HEDI), un pote (SEUIL_POTE), « autre » (sûrement pas Hedi : SEUILS_AUTRE), ou None.
None veut dire « pas sûr » : Phospho fait comme avant. C'est le cas d'environ une phrase courte sur dix.

Ce que ça change :
  - une autre voix : Phospho devient discret (phospho_potes.invite), même caméra éteinte, pendant 3 min ;
  - il sait qui lui parle : ses réponses peuvent dire le prénom (phospho_llm).
Ce n'est pas une serrure : une voix proche, ou enregistrée, peut passer.

Un pote : c'est lui qui le demande, de sa voix : « Phospho, retiens ma voix, c'est Cass ». Il doit déjà être connu
(phospho_potes). Phospho écoute ses phrases suivantes (6 s de voix en tout). Hedi ne peut pas dire oui à sa place.
« Phospho, oublie ma voix » ou « oublie la voix de Cass » : effacée tout de suite ; « oublie Cass » aussi.
Une voix inconnue n'est jamais gardée.

Données (hors git) : voix/hedi.json, voix/potes/<numéro>.json. Bibliothèque standard seulement.
Test : python3 -m unittest test_phospho_qui
"""
import json
import math
import os
import re
import threading
import time
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent / "voix"
HEDI = DOSSIER / "hedi.json"
POTES = DOSSIER / "potes"
TAILLE = 192
SEUIL_HEDI = 0.50             # essais du 17 décembre (63 voix fabriquées, 6 vraies, bruit et écho ajoutés)
SEUIL_POTE = 0.55
SEUIL_AUTRE = 0.30
# Plus la phrase est longue, plus le score est sûr. Réglé le 17 décembre sur 49 phrases de Hedi (0,30 au plus bas, 0,46
# au-delà de 3 s, même en chantant aigu) et 13 voix jouées par un téléphone (0,32 au plus haut) : (s de voix, seuil)
SEUILS_AUTRE = ((3.0, 0.38), (1.5, SEUIL_AUTRE), (1.0, 0.22))
ECART = 0.05                  # un pote doit l'emporter de tant sur Hedi
GARDE = 180                   # s de discrétion après une autre voix
VALABLE = 120                 # s : la phrase en cours
APPRENDRE_S = 6.0             # s de voix à réunir pour un pote
APPRENDRE_N = 3               # phrases au moins
APPRENDRE_MAX = 150           # s
MEME_VOIX = 0.35              # une phrase de l'apprentissage doit ressembler aux précédentes
RETIENS = re.compile(r"\b(?:retiens|apprends|memorise|enregistre|souviens toi de) ma voix\b")
OUBLIE = re.compile(r"\b(?:oublie|efface) (?:ma voix|la voix (?:de |d )(?P<qui>\w+))\b")
PRENOM = re.compile(r"\b(?:c est|je suis|je m appelle|moi c est) (?P<qui>\w+)")
STOP = re.compile(r"^(?:phospho )?(?:non merci|laisse tomber|stop|arrete|annule)$")
_lock = threading.Lock()
_e = {"dernier": None, "autre_vu": None, "apprend": None}


def _plat(texte):
    import phospho_potes
    return " ".join(re.findall(r"[a-z0-9]+", phospho_potes._fold(texte)))


def _normer(v):
    """192 nombres de longueur 1, ou None si ce n'est pas une signature."""
    if not isinstance(v, (list, tuple)) or len(v) != TAILLE:
        return None
    try:
        v = [float(x) for x in v]
    except (TypeError, ValueError):
        return None
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v] if n > 0 and math.isfinite(n) else None


def _lire(chemin):
    try:
        return _normer(json.loads(chemin.read_text(encoding="utf-8"))["v"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _garder(chemin, v, n):
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tmp = chemin.with_name(chemin.name + ".tmp")
    tmp.write_text(json.dumps({"v": [round(x, 5) for x in v], "phrases": n, "le": round(time.time())}), encoding="utf-8")
    os.replace(tmp, chemin)


def hedi():
    return _lire(HEDI)


def garder_hedi(v, n):
    _garder(HEDI, v, n)


def _score(a, b):
    return sum(x * y for x, y in zip(a, b))


def juger(v, duree):
    """{"qui": "hedi", "pote", "autre" ou None, "hedi": score, et pour un pote "n", "prenom", "score"}."""
    v, moi = _normer(v), hedi()
    if v is None or moi is None:
        return {"qui": None, "hedi": None}
    r = {"qui": None, "hedi": round(_score(v, moi), 2)}
    try:
        import phospho_potes
        connus = phospho_potes.charger()["potes"]
    except Exception:
        connus = {}
    notes = [(_score(v, w), n) for n in connus if (w := _lire(POTES / f"{n}.json"))]
    if notes:
        s, n = max(notes)
        if s >= SEUIL_POTE and s >= r["hedi"] + ECART:
            return {**r, "qui": "pote", "n": n, "prenom": connus[n]["prenom"], "score": round(s, 2)}
    if r["hedi"] >= SEUIL_HEDI:
        r["qui"] = "hedi"
    elif r["hedi"] < next((seuil for s, seuil in SEUILS_AUTRE if float(duree or 0) >= s), -2):
        r["qui"] = "autre"
    return r


def phrase(v, duree, now=None):
    """Une phrase arrive : qui parle. Sans signature, on oublie la précédente (elle ne vaut que pour sa phrase)."""
    now = time.time() if now is None else now
    r = juger(v, duree)
    with _lock:
        _e["dernier"] = {**r, "t": now, "v": _normer(v), "duree": float(duree or 0)}
        if r["qui"] in ("pote", "autre"):
            _e["autre_vu"] = now
    return r


def dernier(now=None):
    now = time.time() if now is None else now
    with _lock:
        d = _e["dernier"]
    return d if d and now - d["t"] <= VALABLE else None


def invite(now=None):
    """Une autre voix que celle de Hedi a parlé il y a moins de 3 minutes."""
    now = time.time() if now is None else now
    with _lock:
        return _e["autre_vu"] is not None and 0 <= now - _e["autre_vu"] <= GARDE


def nom(now=None):
    """Qui a dit la phrase en cours : « Hedi », « Cass », « un invité », ou None (pas sûr)."""
    d = dernier(now)
    return {"hedi": "Hedi", "autre": "un invité"}.get(d["qui"], d.get("prenom")) if d else None


def effacer(n):
    try:
        (POTES / f"{n}.json").unlink()
        return True
    except OSError:
        return False


# ── Retenir et oublier la voix d'un pote ──

def _pote(prenom):
    """(numéro, prénom) du pote connu qui porte ce prénom, ou None."""
    import phospho_ordres
    import phospho_potes
    trouve = phospho_ordres._pote(prenom) if prenom else None
    return next(((n, p["prenom"]) for n, p in phospho_potes.charger()["potes"].items() if p["prenom"] == trouve), None)


def _ajouter(d, now):
    """Une phrase de plus pour l'apprentissage en cours. Ce que Phospho répond."""
    with _lock:
        a = _e["apprend"]
        if d["qui"] == "hedi":
            return None                                 # Hedi parle : ce n'est pas la voix à retenir
        if d["v"] is None or (a["vs"] and _score(d["v"], _normer([sum(c) for c in zip(*a["vs"])])) < MEME_VOIX):
            return "Je t'ai mal entendu. Redis-moi une phrase un peu plus longue ?"
        a["vs"].append(d["v"])
        a["s"] += d["duree"]
        fini = a["s"] >= APPRENDRE_S and len(a["vs"]) >= APPRENDRE_N
        if fini:
            _e["apprend"] = None
    if not fini:
        return (f"Enchanté, la voix de {a['prenom']} ! Raconte-moi ta journée en une ou deux phrases ?" if len(a["vs"]) == 1
                else "J'y suis presque. Dis-moi encore une phrase ?")
    _garder(POTES / f"{a['n']}.json", _normer([sum(c) for c in zip(*a["vs"])]), len(a["vs"]))
    print(f"[VOIX] voix retenue : {a['prenom']} ({len(a['vs'])} phrases, {a['s']:.0f} s)", flush=True)
    return f"C'est bon {a['prenom']}, je reconnaîtrai ta voix !"


def entendu(texte, now=None):
    """Une phrase qui parle des voix, ou une phrase d'un apprentissage. Sa réponse, sinon None."""
    now = time.time() if now is None else now
    w, d = _plat(texte), dernier(now)
    with _lock:
        a = _e["apprend"]
        if a and now > a["jusqu"]:
            a = _e["apprend"] = None
    m = OUBLIE.search(w)
    if m:
        if m.group("qui"):
            p = _pote(m.group("qui"))
        else:
            p = (d["n"], d["prenom"]) if d and d["qui"] == "pote" else None
        if not p:
            return "La voix de qui ? Dis « oublie la voix de », et le prénom."
        return f"C'est fait, la voix de {p[1]} est effacée." if effacer(p[0]) else f"Je n'ai pas la voix de {p[1]}."
    if RETIENS.search(w):
        if hedi() is None:
            return "Il faut d'abord que j'apprenne la voix de Hedi : c'est une commande à lancer sur le PC."
        if not d or d["v"] is None:
            return "Je t'ai mal entendu. Redis-le avec ton prénom : « retiens ma voix, c'est », et ton prénom."
        if d["qui"] == "hedi":
            return "Toi je te connais déjà, Hedi. Si c'est pour un pote, il doit me le dire lui-même."
        q = PRENOM.search(w)
        p = _pote(q.group("qui")) if q else None
        if not p and not q:
            import phospho_potes
            noms, inconnus = phospho_potes.presents(now)
            p = _pote(noms[0]) if len(noms) == 1 and not inconnus else None
        if not p:
            return ("On ne se connaît pas encore. Mets-toi devant la caméra et dis « Phospho, je m'appelle », et ton prénom."
                    if q else "Avec plaisir. Redis-le avec ton prénom : « retiens ma voix, c'est », et ton prénom.")
        with _lock:
            _e["apprend"] = {"n": p[0], "prenom": p[1], "vs": [], "s": 0.0, "jusqu": now + APPRENDRE_MAX}
        return _ajouter(d, now)
    if a and d:
        if STOP.match(w):
            with _lock:
                _e["apprend"] = None
            return "D'accord, je ne retiens rien."
        return _ajouter(d, now)
    return None


def remise_a_zero():
    """Pour les tests."""
    with _lock:
        _e.update(dernier=None, autre_vu=None, apprend=None)
