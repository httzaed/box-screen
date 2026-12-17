"""Phospho surveille pour toi (17 décembre) : tout en local, sans IA.

  « préviens-moi quand mon rendu est fini »            un fichier vidéo qui grossit dans tes dossiers d'export
  « préviens-moi quand le téléchargement est fini »    les fichiers en cours de Chrome, Edge ou Firefox
  « préviens-moi quand la carte passe sous 60 degrés » carte graphique, processeur ou mémoire (degrés ou %)
  « préviens-moi quand Discord se ferme »              une appli de phospho_ouvrir.toml (aussi « s'ouvre »)
  « tu surveilles quoi ? », « arrête de surveiller »

Comme les rappels : 5 à la fois au plus, perdues si le launcher redémarre, 12 h au plus. Quand ça arrive : bulle,
boîtier et voix. Pendant une partie de Valorant, il attend la fin pour le dire.

Un rendu est fini quand plus aucun fichier ne grossit depuis 20 s et que Windows accepte de rouvrir le fichier
(le logiciel l'a lâché). Un rendu annulé ou planté s'arrête aussi de grossir : Phospho ne fait pas la différence.
Dossiers : phospho_surveille.toml. Rien n'est ouvert en écriture pour de vrai, rien n'est modifié.

Les questions sont dans phospho_reponses.toml (surveiller, surveiller_quoi, surveiller_stop).
Voir ce qu'il trouve en ce moment : python3 phospho_surveille.py
Test : python3 -m unittest test_phospho_surveille
"""
import os
import re
import threading
import time
import tomllib
from pathlib import Path

FILE = Path(__file__).with_name("phospho_surveille.toml")
MAX = 5
PAS = 5                       # s entre deux coups d'œil
DUREE_MAX = 12 * 3600         # au-delà, il arrête de guetter
DEPART_MAX = 10 * 60          # s pour voir démarrer un rendu ou un téléchargement
STABLE = 20                   # s sans grossir : le rendu est fini
TENUE = 3                     # mesures de suite (15 s) : un pic d'une seconde ne compte pas
RECENT = 24 * 3600            # seulement les fichiers créés ou changés depuis un jour
PROFONDEUR = 3
PARTIEL = (".crdownload", ".part", ".partial", ".opdownload")
MESURES = {                   # quoi, unité : (nom dit, partie de pc_health, champ)
    ("carte", "degres"): ("la carte graphique", "gpu", "temp"),
    ("carte", "%"): ("la carte graphique", "gpu", "util"),
    ("processeur", "degres"): ("le processeur", "cpu", "temp"),
    ("processeur", "%"): ("le processeur", "cpu", "pct"),
    ("memoire", "%"): ("la mémoire", "ram", "pct"),
}
AIDE = ("Je sais guetter un rendu, un téléchargement, la température de la carte, ou une appli qui s'ouvre "
        "ou se ferme.")

_lock = threading.RLock()
_gardes = []                  # ce qu'il guette
_pretes = []                  # phrases à dire (gardées pendant une partie)
_fil = {"thread": None}


# ── Comprendre la demande ──

def _words(text):
    import phospho_reponses
    return phospho_reponses.words(text)


def _nombre(w):
    m = re.search(r"\b(\d{1,3})\b", w)
    if m:
        return int(m.group(1))
    import phospho_reponses
    n = 0
    for mot in w.split():
        if mot in ("un", "une"):
            continue
        n += phospho_reponses.NOMBRES.get(mot, 0)
    return n or None


def _appli(w):
    """(nom, programmes) de l'appli citée (le nom le plus long gagne), ou None."""
    import phospho_ouvrir
    trouve = None
    for a in _applis(phospho_ouvrir):
        for nom in a["noms"]:
            if f" {nom} " in f" {w} " and a.get("processus") and (trouve is None or len(nom) > trouve[0]):
                trouve = (len(nom), a["nom"], tuple(p.lower() for p in a["processus"]))
    return trouve[1:] if trouve else None


def _applis(module):
    data = tomllib.loads(Path(module.FILE).read_text(encoding="utf-8"))
    return [a for cle, a in data.items() if isinstance(a, dict) and cle != "youtube"]


def comprendre(text):
    """{"sorte", "nom", ...} ou None si ce n'est rien qu'il sait guetter."""
    w = _words(text)
    if re.search(r"\b(rendus?|exports?|exporte\w*)\b", w):
        return {"sorte": "rendu", "nom": "ton rendu"}
    if re.search(r"\btelecharge\w*\b", w):
        return {"sorte": "telechargement", "nom": "ton téléchargement"}
    quoi = ("carte" if re.search(r"\b(carte|gpu|4090)\b", w) else
            "processeur" if re.search(r"\b(processeur|cpu|proc)\b", w) else
            "memoire" if re.search(r"\b(memoire|ram)\b", w) else None)
    if quoi:
        # « la 4090 » n'est pas une température
        seuil = _nombre(re.sub(r"\b4090\b", " ", w))
        unite = "%" if quoi == "memoire" or "%" in text or re.search(r"\bpour ?cents?\b", w) else "degres"
        bas = re.search(r"\b(sous|dessous|moins|descend\w*|refroidi\w*|baisse\w*)\b", w)
        haut = re.search(r"\b(depasse\w*|dessus|plus de|monte\w*|atteint|arrive)\b", w)
        if not seuil or bool(bas) == bool(haut):
            return None
        return {"sorte": "mesure", "quoi": (quoi, unite), "seuil": seuil, "sens": "bas" if bas else "haut",
                "nom": f"{MESURES[quoi, unite][0]} {'sous' if bas else 'au-dessus de'} {seuil} "
                       + ("%" if unite == "%" else "degrés"), "suite": 0}
    appli = _appli(w)
    if appli:
        ferme = re.search(r"\b(ferm\w*|quitt\w*|eteint|coupe\w*|arrete\w*)\b", w)
        ouvre = re.search(r"\b(ouvr\w*|ouvert\w*|lance\w*|demarr\w*)\b", w)
        if bool(ferme) != bool(ouvre):
            return {"sorte": "appli", "nom": f"{appli[0]} qui {'se ferme' if ferme else 's' + chr(39) + 'ouvre'}",
                    "appli": appli[0], "programmes": appli[1], "attendu": bool(ouvre)}
    return None


# ── Ce qu'il regarde ──

def reglages():
    try:
        return tomllib.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        print(f"[SURVEILLE] phospho_surveille.toml illisible ({type(exc).__name__})", flush=True)
        return {}


def _dossiers(partie):
    return [Path(os.path.expandvars(os.path.expanduser(d))) for d in partie.get("dossiers") or []]


def videos(cfg, now):
    """{chemin: taille} des vidéos récentes. La taille est demandée fichier par fichier : pendant l'écriture,
    la liste d'un dossier Windows garde l'ancienne taille."""
    partie = cfg.get("rendu") or {}
    sauf = {str(s).lower() for s in partie.get("sauf") or []}
    types = tuple(str(t).lower() for t in partie.get("types") or [".mp4", ".mov"])
    out = {}
    pile = [(d, 0) for d in _dossiers(partie)]
    while pile:
        dossier, niveau = pile.pop()
        try:
            with os.scandir(dossier) as liste:
                for e in liste:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            if niveau < PROFONDEUR and e.name.lower() not in sauf:
                                pile.append((e.path, niveau + 1))
                        elif e.name.lower().endswith(types):
                            s = e.stat()
                            if now - max(s.st_mtime, s.st_ctime) < RECENT:
                                out[e.path] = os.stat(e.path).st_size
                    except OSError:
                        continue
        except OSError:
            continue
    return out


def _lache(path):
    """Vrai si le logiciel a lâché le fichier (Windows accepte de le rouvrir). Rien n'est écrit."""
    try:
        with open(path, "r+b"):
            return True
    except FileNotFoundError:
        return True
    except OSError:
        return False


def telechargements(cfg):
    """(fichiers en cours, fichiers finis) des dossiers de téléchargement."""
    en_cours, finis = set(), set()
    for dossier in _dossiers(cfg.get("telechargement") or {}):
        try:
            with os.scandir(dossier) as liste:
                for e in liste:
                    (en_cours if e.name.lower().endswith(PARTIEL) else finis).add(e.path)
        except OSError:
            continue
    return en_cours, finis


def mesure(quoi):
    import pc_health
    _, partie, champ = MESURES[quoi]
    bloc = pc_health.snapshot().get(partie)
    v = bloc.get(champ) if isinstance(bloc, dict) else None
    return v if isinstance(v, (int, float)) else None


def _tourne(programmes):
    """Vrai si l'un de ces programmes est ouvert, None si on ne sait pas."""
    try:
        import psutil
        return any((p.info["name"] or "").lower() in programmes for p in psutil.process_iter(["name"]))
    except Exception:
        return None


def _court(path):
    nom = Path(path).name
    return nom if len(nom) <= 40 else nom[:37] + "..."


def _passe(g, v):
    return v < g["seuil"] if g["sens"] == "bas" else v > g["seuil"]


def _dite(quoi, v):
    return f"{round(v)} " + ("%" if quoi[1] == "%" else "degrés")


def regarder(g, now):
    """Un coup d'œil pour une garde. Renvoie la phrase à dire si c'est fini, sinon None."""
    if now - g["debut"] > DUREE_MAX:
        return f"Hedi, ça fait 12 heures que je guette {g['nom']}. J'arrête là."
    if g["sorte"] == "rendu":
        tailles = videos(g["cfg"], now)
        if g["tailles"] is not None:
            for path, taille in tailles.items():
                if taille > g["tailles"].get(path, -1):
                    g["suivis"][path] = now
        g["tailles"] = tailles
        if not g["suivis"]:
            return (f"Hedi, je n'ai vu aucun rendu démarrer depuis {DEPART_MAX // 60} minutes. J'arrête de guetter."
                    if now - g["debut"] > DEPART_MAX else None)
        if now - max(g["suivis"].values()) < STABLE or not all(_lache(p) for p in g["suivis"]):
            return None
        restent = [p for p in g["suivis"] if tailles.get(p)]
        if not restent:
            return "Hedi, ton rendu s'est arrêté : le fichier n'est plus là."
        if len(restent) > 1:
            return f"Hedi, tes {len(restent)} rendus sont finis !"
        return f"Hedi, ton rendu est fini : {_court(restent[0])}"
    if g["sorte"] == "telechargement":
        en_cours, finis = telechargements(g["cfg"])
        if en_cours:
            g["vu"] = True
            return None
        neufs = finis - g["avant"]
        if neufs:
            # Un seul coup d'œil de plus : un fichier peut apparaître juste avant son fichier en cours
            g["suite"] += 1
            if g["suite"] < 2:
                return None
            return (f"Hedi, tes {len(neufs)} téléchargements sont finis !" if len(neufs) > 1
                    else f"Hedi, ton téléchargement est fini : {_court(next(iter(neufs)))}")
        if g["vu"]:
            g["suite"] += 1
            return "Hedi, ton téléchargement s'est arrêté, sans fichier à l'arrivée." if g["suite"] >= 3 else None
        return (f"Hedi, je n'ai vu aucun téléchargement démarrer depuis {DEPART_MAX // 60} minutes. "
                "J'arrête de guetter." if now - g["debut"] > DEPART_MAX else None)
    if g["sorte"] == "mesure":
        v = mesure(g["quoi"])
        g["suite"] = g["suite"] + 1 if v is not None and _passe(g, v) else 0
        if g["suite"] < TENUE:
            return None
        return f"Hedi, {MESURES[g['quoi']][0]} est à {_dite(g['quoi'], v)}."
    ouvert = _tourne(g["programmes"])
    if ouvert is None or ouvert != g["attendu"]:
        return None
    return f"Hedi, {g['appli']} {'est ouvert' if ouvert else 's' + chr(39) + 'est fermé'}."


# ── Le fil ──

def _en_partie():
    try:
        import phospho_voice
        return phospho_voice._in_game()
    except Exception:
        return False


def _dire(phrase):
    import panel_alerts
    import phospho_memory
    import phospho_voice
    for dire in (lambda: phospho_memory.speak(phrase, label="Surveillance"),
                 lambda: panel_alerts.push(phrase.removeprefix("Hedi, ")[:60], "Surveillance", "epic", 12000),
                 lambda: phospho_voice.announce(phrase, humeur="excite" if phrase.endswith("!") or "fini" in phrase
                                                else "calme")):
        try:
            dire()
        except Exception as exc:
            print(f"[SURVEILLE] {type(exc).__name__}: {exc}", flush=True)


def tour(now=None):
    """Un coup d'œil à tout. Faux quand il n'y a plus rien à guetter ni à dire."""
    now = time.time() if now is None else now
    with _lock:
        gardes = list(_gardes)
    for g in gardes:
        try:
            phrase = regarder(g, now)
        except Exception as exc:
            g["pannes"] = g.get("pannes", 0) + 1
            if g["pannes"] == 1:
                print(f"[SURVEILLE] {g['nom']} : {type(exc).__name__}: {exc}", flush=True)
            phrase = f"Hedi, je n'arrive plus à guetter {g['nom']}." if g["pannes"] >= 12 else None
        with _lock:
            if phrase and g in _gardes:                 # pas si Hedi vient de dire « arrête de surveiller »
                _gardes.remove(g)
                _pretes.append(phrase)
                print(f"[SURVEILLE] {phrase}", flush=True)
    if _pretes and not _en_partie():
        with _lock:
            dire, _pretes[:] = list(_pretes), []
        for phrase in dire:
            _dire(phrase)
    with _lock:
        return bool(_gardes or _pretes)


def _boucle():
    while True:
        try:
            tour()
        except Exception as exc:
            print(f"[SURVEILLE] {type(exc).__name__}: {exc}", flush=True)
        with _lock:
            if not _gardes and not _pretes:
                _fil["thread"] = None
                return
        time.sleep(PAS)


def _lancer_fil():
    with _lock:
        if _fil["thread"] is None:
            _fil["thread"] = threading.Thread(target=_boucle, daemon=True, name="surveille")
            _fil["thread"].start()


# ── À la voix (actions de phospho_reponses.toml) ──

def ajouter(text, now=None):
    """(vrai si c'est lancé, la phrase à dire)."""
    now = time.time() if now is None else now
    g = comprendre(text)
    if g is None:
        return False, AIDE
    g.update(debut=now)
    fin = ""
    if g["sorte"] == "rendu":
        g.update(cfg=reglages(), tailles=None, suivis={})
        if not any(d.is_dir() for d in _dossiers(g["cfg"].get("rendu") or {})):
            return False, "Je ne trouve pas tes dossiers d'export. Regarde dans phospho_surveille.toml."
    elif g["sorte"] == "telechargement":
        cfg = reglages()
        en_cours, finis = telechargements(cfg)
        g.update(cfg=cfg, vu=bool(en_cours), suite=0, avant=finis)
        if not en_cours:
            fin = f" Je n'en vois pas en cours : lance-le, je l'attends {DEPART_MAX // 60} minutes."
    elif g["sorte"] == "mesure":
        v = mesure(g["quoi"])
        if v is None:
            return False, f"Je n'ai pas cette mesure pour {MESURES[g['quoi']][0]}."
        if _passe(g, v):
            return False, f"C'est déjà le cas : {_dite(g['quoi'], v)}."
        fin = f" Là, c'est {_dite(g['quoi'], v)}."
    else:
        ouvert = _tourne(g["programmes"])
        if ouvert is None:
            return False, "Je n'arrive pas à voir tes applis."
        if ouvert == g["attendu"]:
            return False, f"{g['appli']} est déjà {'ouvert' if ouvert else 'fermé'}."
    with _lock:
        deja = next((x for x in _gardes if x["nom"] == g["nom"]), None)
        if deja:
            _gardes.remove(deja)
        if len(_gardes) >= MAX:
            return False, f"Je guette déjà {MAX} choses. Dis « arrête de surveiller » pour repartir de zéro."
        _gardes.append(g)
    _lancer_fil()
    print(f"[SURVEILLE] je guette {g['nom']}", flush=True)
    return True, f"Je guette {g['nom']}.{fin}"


def quoi():
    with _lock:
        noms = [g["nom"] for g in _gardes]
    if not noms:
        return "Rien du tout en ce moment."
    return "Je guette " + (noms[0] if len(noms) == 1 else ", ".join(noms[:-1]) + " et " + noms[-1]) + "."


def arreter():
    with _lock:
        n = len(_gardes)
        _gardes.clear()
        _pretes.clear()
    return "J'arrête de guetter." if n else "Je ne guettais rien."


if __name__ == "__main__":
    cfg, t = reglages(), time.time()
    for d in _dossiers(cfg.get("rendu") or {}):
        print(f"{'ok    ' if d.is_dir() else 'ABSENT'} {d}")
    print(f"{len(videos(cfg, t))} vidéo(s) de moins d'un jour, trouvées en {time.time() - t:.2f} s")
    print(f"{len(telechargements(cfg)[0])} téléchargement(s) en cours")
