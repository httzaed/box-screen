"""Le cache-cache de Phospho et Skip (17 décembre, choisi par Hedi).

Une ou deux fois par semaine, quand Hedi s'éloigne un instant du PC, Phospho se cache. Skip le cherche. Hedi peut tomber
sur lui : il le balance à Skip, ou il le couvre. Sans IA.

À NE JAMAIS DIRE À HEDI : les cachettes. Elles sont dans cache_cache_secret.toml. Il veut les trouver lui-même (« me donne
surtout pas les cachettes, c'est ça qui est drôle ») : ne pas les citer dans une réponse, un commit ou une doc.

1. `tour()` (un fil, toutes les 5 s) lance une partie quand `prochaine` est passée et que c'est le bon moment
   (`bon_moment()`) : absent depuis ABSENT s, pas de jeu, rien à dire, Skip au calme.
2. La page (ui/phospho/cachecache.js, SSE « cache_cache ») le cache, et répond « pris ». Pas de réponse : partie annulée.
3. La page dit comment ça finit (`finir()`) : balance, couvre, gagne (personne ne l'a trouvé), rendu (« j'abandonne »),
   ou stop (il avait autre chose à faire : ça ne compte pas). Elle reçoit la phrase de Phospho.
4. Il se souvient : `choisir()` évite les dernières cachettes, et les prend plus dures si Hedi l'a balancé.
5. À la voix (phospho_reponses.toml) : « on joue à cache-cache », « t'es où ? », « j'abandonne ».

Données : cache_cache.json (hors git). Où en est Hedi, sans rien révéler : python3 cache_cache.py ; une partie tout de
suite (launcher ouvert) : python3 cache_cache.py --essai. Test : python3 -m unittest test_cache_cache
"""
import json
from pathlib import Path
import random
import sys
import threading
import time
import tomllib

ROOT = Path(__file__).resolve().parent
SECRET = ROOT / "cache_cache_secret.toml"
FILE = ROOT / "cache_cache.json"

JOUR = 86400
ENTRE = (3 * JOUR, 6 * JOUR)      # s entre deux parties : une ou deux par semaine
PREMIERE = (2 * 3600, 30 * 3600)  # s après l'installation
ABSENT = (90, 20 * 60)            # s sans clavier ni souris : il vient de s'éloigner
HEURES = (10, 24)                 # pas la nuit
REESSAI = 1800                    # s : la page n'a pas pu le cacher
REPONSE = 12                      # s laissées à la page pour répondre « pris »
VIEILLE = 3 * 3600                # s : une partie oubliée (page fermée) est effacée
COMPTE = 7                        # s : « on joue à cache-cache », le temps de fermer les yeux
OUBLI = 4                         # les dernières cachettes ne reviennent pas tout de suite
FINS = ("balance", "couvre", "gagne", "rendu")
PAS = 5

_lock = threading.RLock()
_diffuser = None
_pages = None
_fil = None
_secret = {"mtime": None, "data": {"cachettes": {}, "phrases": {}}}
_partie = None                    # {"n", "id", "t", "pris", "demande"}
_n = int(time.time()) % 1000000   # les numéros ne se répètent pas après un redémarrage du launcher


def secret():
    """Les cachettes et les phrases, relues si le fichier change."""
    try:
        mtime = SECRET.stat().st_mtime_ns
        if mtime != _secret["mtime"]:
            brut = tomllib.loads(SECRET.read_text(encoding="utf-8"))
            _secret["data"] = {"cachettes": {c["id"]: c for c in brut["cachette"]}, "phrases": brut["phrases"]}
            _secret["mtime"] = mtime
    except (OSError, KeyError, tomllib.TOMLDecodeError) as exc:
        print(f"[SKIP] cache-cache : fichier illisible ({type(exc).__name__})", flush=True)
    return _secret["data"]


def lire(now=None):
    now = time.time() if now is None else now
    vide = {"version": 1, "prochaine": now + random.uniform(*PREMIERE), "dernieres": [], "parties": []}
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("parties"), list):
            raise ValueError
        return {**vide, **data}
    except FileNotFoundError:
        ecrire(vide)
    except (OSError, ValueError):
        pass
    return vide


def ecrire(data):
    try:
        tmp = FILE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(FILE)
    except OSError as exc:
        print(f"[SKIP] cache-cache pas enregistré ({type(exc).__name__})", flush=True)


# ── Choisir ──

def mefiance(parties):
    """De 0 (Hedi le couvre) à 1 (Hedi le balance), d'après ses 4 derniers choix. 0,4 au départ."""
    choix = [p["fin"] for p in parties if p["fin"] in ("balance", "couvre")][-4:]
    return sum(c == "balance" for c in choix) / len(choix) if choix else .4


def choisir(data, rng=random):
    """Une cachette, pas une des dernières. Plus il se méfie, plus il prend les dures (niveau 3)."""
    toutes = secret()["cachettes"]
    libres = [c for c in toutes.values() if c["id"] not in data["dernieres"][-OUBLI:]] or list(toutes.values())
    if not libres:
        return None
    m = mefiance(data["parties"])
    # la première fois, pas une dure : Hedi doit comprendre à quoi ils jouent
    poids = [c.get("poids", 1) * (([1.2, 1, .0] if not data["parties"] else [1.3 - m, 1, .4 + 1.4 * m])[c["niveau"] - 1]) for c in libres]
    return rng.choices(libres, poids)[0] if sum(poids) else rng.choice(libres)


def bon_moment(la, now):
    """Vrai si Hedi vient de s'éloigner et que rien d'autre ne se passe. la : skip_langue.lire_situation()."""
    return (HEURES[0] <= time.localtime(now).tm_hour < HEURES[1] and la["idle"] is not None
            and ABSENT[0] <= la["idle"] <= ABSENT[1] and not la["partie"] and not la["valo"] and la["garde"] in (None, "calme"))


# ── Une partie ──

def _pour_la_page(p):
    c = secret()["cachettes"].get(p["id"])
    if not c:
        return None
    return {"n": p["n"], "t": p["t"], **{k: v for k, v in c.items() if k not in ("id", "niveau", "poids")},
            "chut": random.choice(secret()["phrases"]["chut"])}


def lancer(now=None, demande=False, rng=random):
    """Commence une partie. demande : Hedi l'a voulue, elle ne repousse pas la prochaine surprise."""
    global _partie, _n
    now = time.time() if now is None else now
    with _lock:
        if _partie or not _diffuser:
            return False
        c = choisir(lire(now), rng)
        if not c:
            return False
        _n += 1
        _partie = {"n": _n, "id": c["id"], "t": now, "pris": False, "demande": demande}
        message = _pour_la_page(_partie)
    _diffuser("cache_cache", message)
    return True


def etat():
    """Pour la page qui se recharge en pleine partie."""
    with _lock:
        return {"partie": _pour_la_page(_partie) if _partie and _partie["pris"] else None}


def en_cours():
    """Il est caché : la vitre du prompteur et la page du téléphone sont vides."""
    return bool(_partie and _partie["pris"])


def finir(n, fin, now=None, rng=random):
    """La fin d'une partie, dite par la page. Renvoie ce que Phospho en dit."""
    global _partie
    now = time.time() if now is None else now
    with _lock:
        if not _partie or _partie["n"] != n:
            return {"ok": False}
        p, _partie = _partie, None
        data = lire(now)
        if fin not in FINS:                       # coupée : elle ne compte pas, il retentera demain
            if not p["demande"]:
                data["prochaine"] = now + JOUR
                ecrire(data)
            return {"ok": True}
        avant = [x["fin"] for x in data["parties"] if x["fin"] in ("balance", "couvre")]
        data["parties"] = (data["parties"] + [{"t": p["t"], "duree": round(now - p["t"]), "fin": fin}])[-200:]
        data["dernieres"] = (data["dernieres"] + [p["id"]])[-12:]
        if not p["demande"]:
            data["prochaine"] = now + rng.uniform(*ENTRE)
        ecrire(data)
    phrases = secret()["phrases"]
    suite = f"{fin}_encore" if avant and avant[-1] == fin and f"{fin}_encore" in phrases else fin
    return {"ok": True, "phrase": rng.choice(phrases[suite])}


def recevoir(action, corps, now=None):
    """Ce que la page envoie (POST /api/cache/<action>)."""
    global _partie
    corps = corps if isinstance(corps, dict) else {}
    if action == "pris":
        with _lock:
            if not _partie or _partie["n"] != corps.get("n"):
                return {"ok": False}
            _partie["pris"] = True
        return {"ok": True}
    if action == "fin":
        return finir(corps.get("n"), corps.get("fin"), now)
    if action == "essai":
        return {"ok": lancer(now, True)}
    return {"ok": False}


# ── À la voix (phospho_reponses.toml) : (vrai, phrase) ──

def _dire(sorte):
    return random.choice(secret()["phrases"][sorte])


def demander():
    """« Phospho, on joue à cache-cache » : il laisse le temps de fermer les yeux."""
    with _lock:
        if _partie:
            return True, _dire("ou")
    if not _diffuser or (_pages and not _pages()):
        return False, "Ouvre le dashboard d'abord. Sinon je me cache où ?"
    t = threading.Timer(COMPTE, lancer, kwargs={"demande": True})
    t.daemon = True
    t.start()
    return True, _dire("demande")


def ou_es_tu():
    """« T'es où ? »"""
    return True, _dire("ou" if en_cours() else "ici")


def abandonner():
    """« J'abandonne » : la page le fait sortir."""
    with _lock:
        if not en_cours():
            return False, "Abandonner quoi ? On joue même pas."
        n = _partie["n"]
    _diffuser("cache_cache", {"n": n, "sors": True})
    return True, _dire("sors")


# ── En fond ──

def tour(now=None, lire_s=None, calme=None, rng=random):
    """Un passage. Renvoie ce qui s'est passé, ou None."""
    global _partie
    now = time.time() if now is None else now
    with _lock:
        if _partie:
            if not _partie["pris"] and now - _partie["t"] > REPONSE:
                demande, _partie = _partie["demande"], None
                if not demande:
                    data = lire(now)
                    data["prochaine"] = now + REESSAI
                    ecrire(data)
                return "annulee"
            if now - _partie["t"] > VIEILLE:
                _partie = None
                return "oubliee"
            return None
        if now < lire(now)["prochaine"] or (_pages and not _pages()):
            return None
    import skip_langue
    if not bon_moment((lire_s or skip_langue.lire_situation)(now), now) or not (calme or skip_langue._calme)():
        return None
    return "lancee" if lancer(now, False, rng) else None


def _boucle():
    time.sleep(40)                                       # le launcher d'abord
    while True:
        try:
            tour()
        except Exception as exc:
            print(f"[SKIP] cache-cache : {type(exc).__name__}: {exc}", flush=True)
            time.sleep(60)
        time.sleep(PAS)


def demarrer(diffuser, pages=None):
    """Appelé par control_server.start(). pages() : vrai si un dashboard est ouvert."""
    global _diffuser, _pages, _fil
    _diffuser, _pages = diffuser, pages
    if _fil is None:
        _fil = threading.Thread(target=_boucle, daemon=True, name="cache-cache")
        _fil.start()


def main(args):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--essai" in args:
        import urllib.request
        req = urllib.request.Request("http://127.0.0.1:7420/api/cache/essai", data=b"{}",
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            ok = json.loads(urllib.request.urlopen(req, timeout=10).read()).get("ok")
        except (OSError, ValueError) as exc:
            print(f"Le launcher ne répond pas ({exc}).")
            return 1
        print("Il est parti se cacher." if ok else "Il est déjà caché.")
        return 0
    fins = [p["fin"] for p in lire()["parties"]]
    print(f"{len(fins)} parties : balancé {fins.count('balance')} fois, couvert {fins.count('couvre')} fois, "
          f"jamais trouvé {fins.count('gagne') + fins.count('rendu')} fois.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
