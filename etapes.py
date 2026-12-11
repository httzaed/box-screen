"""Les étapes de ton écoute (11 décembre) : la 100e écoute d'un morceau, 30 jours de musique d'affilée...

Quand : au moment où une écoute commence à compter (30 s du même morceau, wrapped.Tracker.on_compte), on
recompte ton historique avec le même nettoyage que le Wrapped (wrapped._prepare), cette écoute comprise.
Si elle tombe pile sur un palier, c'est une étape :
  morceau   la 50e écoute du même morceau, la 100e, puis toutes les 100
  artiste   la 100e et la 250e écoute du même artiste, puis toutes les 500
  total     toutes les 1000 écoutes, tous morceaux confondus
  jours     7, 14 et 30 jours de musique d'affilée, puis tous les 50 jusqu'à 300, 365, puis tous les 100.
            Une journée commence à 6 h, comme celle de Phospho : une écoute à 2 h compte pour la veille.
Paliers choisis le 11 décembre d'après six semaines d'historique : deux ou trois étapes par semaine.
Ce qui n'est pas de la musique pour le Wrapped (débats, chaînes d'info) ne compte pas.

Où :
  - en grand sur l'écran du boîtier (panel_alerts.push, carte dorée « epic ») ;
  - sur le dashboard : évènement SSE « etape » (ui/etapes/), avec une phrase de Phospho (phospho_etapes.toml) ;
  - les LED en or (led_fans.effet("or")), si les LED tournent.
Jamais en partie de Valorant : l'étape attend la fin du match (gardée dans etapes.json, même si le launcher
redémarre). Une étape n'est montrée qu'une fois (etapes.json, hors git : « vues », et les 100 dernières).

Essais : python3 etapes.py (où tu en es, et les prochaines étapes), python3 etapes.py --essai (une étape
pour de faux tout de suite, launcher ouvert : POST /api/etapes/essai). Test : python3 -m unittest test_etapes
"""
import json
import os
import random
import sys
import threading
import time
import tomllib
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FICHIER = ROOT / "etapes.json"
PHRASES = ROOT / "phospho_etapes.toml"
DEBUT_JOUR = 6                  # la journée commence à 6 h (comme celle de Phospho)
GARDER = 100                    # étapes montrées gardées dans etapes.json
VIE_MS = 9000                   # durée de la carte sur le boîtier
TOUR = 10                       # s entre deux regards (une étape qui attend la fin d'un match)
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre"]

_lock = threading.Lock()
_diffuser = None
_demarre = False
_essais = [0]                   # chaque essai prend le morceau suivant de ton top 5 (le boîtier ignore un texte répété)


# ── Les paliers ─────────────────────────────────────────────────────────────

def palier(sorte, n):
    """Vrai si n est une étape pour cette sorte (morceau, artiste, total, jours)."""
    if not isinstance(n, int) or n <= 0:
        return False
    if sorte == "morceau":
        return n == 50 or n % 100 == 0
    if sorte == "artiste":
        return n in (100, 250) or n % 500 == 0
    if sorte == "total":
        return n % 1000 == 0
    if sorte == "jours":
        return n in (7, 14, 30) or (n <= 300 and n % 50 == 0) or n == 365 or (n > 365 and n % 100 == 0)
    return False


def prochain(sorte, n):
    """Le premier palier après n."""
    m = max(0, int(n)) + 1
    while not palier(sorte, m):
        m += 1
    return m


def jour(t):
    """La journée d'une écoute (elle commence à 6 h)."""
    return (datetime.fromtimestamp(t) - timedelta(hours=DEBUT_JOUR)).date()


def serie(jours, fin):
    """Jours d'affilée avec de la musique, en finissant le jour fin."""
    n, j = 0, fin
    while j in jours:
        n += 1
        j -= timedelta(days=1)
    return n


def _g(texte):
    """« texte » avec des espaces insécables : le guillemet ne part jamais seul à la ligne."""
    return f"«\u00a0{texte}\u00a0»"


def boitier(texte):
    """Le texte pour l'écran du boîtier : panel_alerts coupe sur toutes les espaces (même insécables),
    donc les guillemets sont collés au titre."""
    return texte.replace("«\u00a0", "«").replace("\u00a0»", "»")


def _date(t):
    d = datetime.fromtimestamp(t)
    return f"{'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]}"


# ── Trouver les étapes d'une écoute ─────────────────────────────────────────

def trouver(rows, rec):
    """Les étapes que l'écoute rec franchit. rows : les écoutes nettoyées (wrapped._prepare), rec comprise.
    Renvoie une liste de dicts {cle, sorte, n, texte, sous_titre, valeurs}. Vide si rec n'est pas de la musique."""
    moi = next((x for x in reversed(rows) if x.get("t") == rec["t"] and x.get("title") == rec["title"]
                and x.get("artist") == rec["artist"]), None)
    if moi is None:
        return []
    avant = [x for x in rows if x["t"] <= rec["t"]]
    titre, artiste = moi["ti"], moi["a"]
    morceaux = [x for x in avant if x["tk"] == moi["tk"]]
    de_lartiste = [x for x in avant if x["ak"] == moi["ak"]]
    out = []
    n = len(morceaux)
    if palier("morceau", n):
        out.append({"cle": f"morceau|{moi['tk']}|{n}", "sorte": "morceau", "n": n,
                    "texte": f"{n}e écoute de {_g(titre)}",
                    "sous_titre": f"{artiste} · première écoute le {_date(morceaux[0]['t'])}",
                    "valeurs": {"n": n, "titre": titre, "artiste": artiste}})
    n = len(de_lartiste)
    if palier("artiste", n):
        differents = len({x["tk"] for x in de_lartiste})
        out.append({"cle": f"artiste|{moi['ak']}|{n}", "sorte": "artiste", "n": n,
                    "texte": f"{artiste} : {n} écoutes",
                    "sous_titre": f"{differents} morceau{'x' if differents > 1 else ''} différent"
                                  f"{'s' if differents > 1 else ''} · "
                                  f"première écoute le {_date(de_lartiste[0]['t'])}",
                    "valeurs": {"n": n, "artiste": artiste, "titre": titre, "morceaux": differents}})
    n = len(avant)
    if palier("total", n):
        out.append({"cle": f"total|{n}", "sorte": "total", "n": n, "texte": f"{n} morceaux écoutés",
                    "sous_titre": f"depuis le {_date(avant[0]['t'])} · le {n}e : {_g(titre)}, {artiste}",
                    "valeurs": {"n": n, "titre": titre, "artiste": artiste}})
    j = jour(rec["t"])
    if not any(jour(x["t"]) == j for x in avant if x is not moi):        # la première écoute de la journée
        n = serie({jour(x["t"]) for x in avant}, j)
        if palier("jours", n):
            debut = j - timedelta(days=n - 1)
            out.append({"cle": f"jours|{j.isoformat()}|{n}", "sorte": "jours", "n": n,
                        "texte": f"{n} jours de musique d'affilée",
                        "sous_titre": f"depuis le {'1er' if debut.day == 1 else debut.day} {MOIS[debut.month - 1]}"
                                      f" · aujourd'hui : {_g(titre)}",
                        "valeurs": {"n": n, "titre": titre, "artiste": artiste}})
    return out


# ── Les phrases de Phospho ──────────────────────────────────────────────────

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
            print(f"[WARN] Étapes : {PHRASES.name} illisible : {exc}", flush=True)
        _phrases["mtime"] = mtime
    return _phrases["data"]


def dire(sorte, rng=random, **valeurs):
    choix = phrases().get(sorte) or [""]
    texte = rng.choice(choix if isinstance(choix, list) else [choix])
    try:
        return texte.format(**valeurs)
    except (KeyError, IndexError, ValueError):
        return texte


# ── Données ─────────────────────────────────────────────────────────────────

def lire():
    try:
        data = json.loads(FICHIER.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    for cle, vide in (("vues", {}), ("attente", []), ("dernieres", [])):
        if not isinstance(data.get(cle), type(vide)):
            data[cle] = vide
    return data


def ecrire(data):
    tmp = FICHIER.with_name(FICHIER.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, FICHIER)


# ── En direct ───────────────────────────────────────────────────────────────

def _en_partie():
    try:
        import valorant_source
        with valorant_source._lock:
            return valorant_source._state["live"].get("state") in ("PREGAME", "INGAME")
    except Exception:
        return False


def ecoute_qui_compte(cur, debut, now=None, rng=random):
    """Appelé par wrapped.Tracker quand une écoute commence à compter. cur : le morceau (artist, title,
    duration, lyrics...), debut : l'heure de début de l'écoute. Renvoie les nouvelles étapes."""
    import wrapped
    now = time.time() if now is None else now
    rec = {"t": round(debut), "artist": cur.get("artist") or "", "title": cur.get("title") or "",
           "duration": cur.get("duration"), "listened": wrapped.MIN_LISTEN, "lyrics": cur.get("lyrics"),
           "src": cur.get("src"), "app": cur.get("app"), "vid": cur.get("vid")}
    if not rec["title"]:
        return []
    trouvees = trouver(wrapped._prepare(wrapped.load_history() + [rec]), rec)
    with _lock:
        data = lire()
        neuves = [e for e in trouvees if e["cle"] not in data["vues"]]
        for e in neuves:
            data["vues"][e["cle"]] = round(now)
            e["t"] = round(now)
            e["phrase"] = dire(e["sorte"], rng, **e["valeurs"])
            data["attente"].append(e)
        if neuves:
            ecrire(data)
    if neuves:
        livrer(now)
    return neuves


def livrer(now=None):
    """Montre les étapes qui attendent (pas en partie). Renvoie celles montrées."""
    if _en_partie():
        return []
    with _lock:
        data = lire()
        a = data["attente"]
        if not a:
            return []
        data["attente"] = []
        data["dernieres"] = (data["dernieres"] + a)[-GARDER:]
        ecrire(data)
    for e in a:
        montrer(e)
    return a


def public(e):
    """Ce que la page reçoit."""
    return {k: e.get(k) for k in ("cle", "sorte", "n", "texte", "sous_titre", "phrase", "essai")}


def montrer(e):
    """Boîtier, dashboard, LED."""
    print(f"[ETAPE] {e['texte']}", flush=True)
    try:
        import panel_alerts
        panel_alerts.push(boitier(e["texte"]), "Étape" if not e.get("essai") else "Étape · essai", "epic", VIE_MS,
                          key=None if e.get("essai") else "etape:" + e["cle"], cooldown_ms=3600 * 1000)
    except Exception as exc:
        print(f"[ETAPE] boîtier : {exc}", flush=True)
    if _diffuser:
        try:
            _diffuser("etape", public(e))
        except Exception as exc:
            print(f"[ETAPE] dashboard : {exc}", flush=True)
    led = sys.modules.get("led_fans")                  # seulement si les LED tournent déjà dans ce programme
    if led is not None:
        try:
            led.effet("or")
        except Exception:
            pass


def essai(rng=random):
    """Une étape pour de faux, tout de suite (même en partie) : un de tes 5 morceaux les plus écoutés, avec son
    vrai compte. Chaque essai prend le suivant : panel_alerts ignore le même texte pendant 60 s."""
    import wrapped
    rows = wrapped._prepare(wrapped.load_history())
    if rows:
        compte = {}
        for x in rows:
            compte.setdefault(x["tk"], []).append(x)
        top = sorted(compte.values(), key=len, reverse=True)[:5]
        morceaux = top[_essais[0] % len(top)]
        _essais[0] += 1
        x, n = morceaux[-1], len(morceaux)
        e = {"cle": "essai", "sorte": "morceau", "n": n, "texte": f"{n}e écoute de {_g(x['ti'])}",
             "sous_titre": f"{x['a']} · première écoute le {_date(morceaux[0]['t'])}",
             "valeurs": {"n": n, "titre": x["ti"], "artiste": x["a"]}}
    else:
        e = {"cle": "essai", "sorte": "jours", "n": 7, "texte": "7 jours de musique d'affilée",
             "sous_titre": "pour de faux", "valeurs": {"n": 7, "titre": "", "artiste": ""}}
    e["essai"] = True
    e["phrase"] = dire(e["sorte"], rng, **e["valeurs"])
    montrer(e)
    return public(e)


def _boucle():
    while True:
        time.sleep(TOUR)
        try:
            livrer()
        except Exception as exc:                       # jamais d'arrêt de la boucle
            print(f"[ETAPE] {type(exc).__name__} : {exc}", flush=True)


def demarrer(diffuser):
    """Branche les étapes sur le suivi des écoutes (wrapped) et le SSE du dashboard. Appelé par control_server."""
    global _diffuser, _demarre
    _diffuser = diffuser
    import wrapped
    wrapped.tracker.on_compte = ecoute_qui_compte
    if not _demarre:
        _demarre = True
        threading.Thread(target=_boucle, name="etapes", daemon=True).start()


# ── Essais à la main ────────────────────────────────────────────────────────

def ou_tu_en_es(now=None):
    """Lignes pour le terminal : où tu en es, et la prochaine étape de chaque sorte."""
    import wrapped
    now = time.time() if now is None else now
    rows = wrapped._prepare(wrapped.load_history())
    if not rows:
        return ["Pas encore d'écoute."]
    par_morceau, par_artiste = {}, {}
    for x in rows:
        par_morceau.setdefault(x["tk"], []).append(x)
        par_artiste.setdefault(x["ak"], []).append(x)
    lignes = [f"{len(rows)} écoutes en tout : la prochaine étape à {prochain('total', len(rows))}."]
    jours = {jour(x["t"]) for x in rows}
    j = jour(now)
    n = serie(jours, j) or serie(jours, j - timedelta(days=1))
    lignes.append(f"{n} jours de musique d'affilée : la prochaine étape à {prochain('jours', n)}.")
    lignes.append("Morceaux les plus près d'une étape :")
    pres = sorted(par_morceau.values(), key=lambda l: prochain("morceau", len(l)) - len(l))[:5]
    for l in pres:
        lignes.append(f"  « {l[-1]['ti']} » ({l[-1]['a']}) : {len(l)}, étape à {prochain('morceau', len(l))}")
    lignes.append("Artistes les plus près d'une étape :")
    pres = sorted(par_artiste.values(), key=lambda l: prochain("artiste", len(l)) - len(l))[:5]
    for l in pres:
        lignes.append(f"  {l[-1]['a']} : {len(l)}, étape à {prochain('artiste', len(l))}")
    return lignes


def main():
    if "--essai" in sys.argv:
        import urllib.request
        req = urllib.request.Request("http://127.0.0.1:7420/api/etapes/essai", data=b"{}", method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                print("Étape d'essai envoyée :", json.loads(r.read()).get("texte"))
        except OSError as exc:
            print(f"Le launcher ne répond pas ({exc}).")
            return 1
        return 0
    print("\n".join(ou_tu_en_es()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
