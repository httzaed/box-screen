"""Skip monte la garde (17 décembre) : il réagit à ce que fait Windows Defender. Sans IA, rien ne sort du PC.

Defender écrit ce qu'il fait dans un journal de Windows. Ce module le lit (wevtutil, sans droits administrateur)
et dit à la page dans quel état est Skip :

  calme     rien à signaler
  analyse   une analyse tourne (1000), jusqu'à sa fin (1001), son arrêt (1002) ou son échec (1005)
  menace    Defender a trouvé quelque chose (1116), jusqu'à ce que ce soit réglé (1117) ou que tu cliques sur Skip
  garde     la protection en direct est coupée (5001), jusqu'à son retour (5000)

Tes téléchargements (même jour) : un fichier qui arrive dans Téléchargements (dossiers de phospho_surveille.toml) est
donné à Defender dès qu'il est entier (MpCmdRun, sans droits administrateur). Skip le regarde ; s'il est louche, Defender
l'écrit dans son journal et c'est la scène « menace ». En partie, les fichiers attendent la fin. « Phospho, vérifie mes
téléchargements » : tout le dossier, et Phospho dit le résultat. Réglage : [reglages] telechargements, dans skip_garde.toml.

Ce module n'efface rien, ne règle rien, ne touche ni à Valorant ni à Vanguard. C'est Defender qui protège et qui décide. Une analyse sans problème ne fait rien dire à Phospho. Pendant une partie, il lit moins souvent et
Phospho attend la fin pour parler. Ce qui s'est passé launcher fermé n'est pas repris (Windows l'a déjà dit).

Page : évènement SSE « skip_garde », GET /api/skip/garde ; ui/chambre/skip_garde.js et ui/phospho/cachette.js.
Phrases : skip_garde.toml.
Voir ce que Defender a écrit : python3 skip_garde.py
La scène pour de faux (launcher ouvert, chambre ouverte) : python3 skip_garde.py --essai   (ou --essai analyse, fichier, menace, garde)
Test : python3 -m unittest test_skip_garde
"""
import json
import os
import random
import re
import subprocess
import sys
import threading
import time
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

FILE = Path(__file__).with_name("skip_garde.toml")
JOURNAL = "Microsoft-Windows-Windows Defender/Operational"
DEBUT, FIN, ARRET, ECHEC_ANALYSE = 1000, 1001, 1002, 1005
TROUVE, AGI, AGI_ECHEC, AGI_GRAVE = 1116, 1117, 1118, 1119
REVENUE, COUPEE = 5000, 5001
UTILES = (DEBUT, FIN, ARRET, ECHEC_ANALYSE, TROUVE, AGI, AGI_ECHEC, AGI_GRAVE, REVENUE, COUPEE)
PAS = 5                    # s entre deux lectures
PAS_JEU = 30               # s, pendant une partie
PAS_ESSAI = 0.5
SCENE = 12                 # s : une menace reste montrée au moins ce temps, même si Defender la règle tout de suite
GRACE = 20                 # s : une coupure plus courte (mise à jour de Defender) ne compte pas
REVERIFIE = 60             # s entre deux vérifications pendant que la protection est coupée
ANALYSE_MAX = 6 * 3600     # s : une analyse sans fin dans le journal est oubliée
MPCMD = r"C:\Program Files\Windows Defender\MpCmdRun.exe"
VUE_MIN = 6                # s : Skip regarde un fichier au moins ce temps (son geste en prend 2), même si Defender va plus vite
FICHIER_MAX = 5 * 60       # s pour l'analyse d'un fichier
DOSSIER_MAX = 30 * 60      # s pour tout le dossier
FORCE = 60                 # s : un fichier que Windows refuse de rouvrir (lecture seule) est analysé quand même
FILE_MAX = 50              # fichiers en attente au plus
ACTIONS = {1: "supprime", 2: "quarantaine", 3: "supprime", 6: "autorise", 10: "bloque"}   # 9 : rien fait
PAS_FAIT = (8, 9)

_lock = threading.RLock()
_diffuser = None
_fil = None
_dernier = None            # dernier numéro de ligne lu dans le journal


def _neuf():
    return {"analyses": {}, "menaces": {}, "coupee": None, "garde": False, "verifiee": 0.0, "n": 0,
            "etat": "calme", "fin": None, "essai": None, "a_dire": [],
            "connus": None, "arrivent": {}, "file": [], "regarde": None, "objet": None, "essai_objet": None}


_e = _neuf()


# ── Le journal de Windows ──

def _commande(args, timeout=15):
    """La sortie brute d'un programme de Windows (aucune fenêtre ne s'ouvre), ou None."""
    try:
        r = subprocess.run(args, capture_output=True, timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def _texte(brut):
    """wevtutil /uni:true écrit en UTF-16 ; sinon UTF-8 ou la page de codes de Windows."""
    if brut[:2] == b"\xff\xfe" or (len(brut) > 3 and brut[1] == 0 and brut[3] == 0):
        return brut.decode("utf-16-le", "replace").lstrip("\ufeff")
    try:
        return brut.decode("utf-8-sig")
    except UnicodeDecodeError:
        return brut.decode("cp1252", "replace")


def decoder(texte):
    """Le XML de wevtutil (des <Event> à la suite) → [{"n", "id", "data"}], du plus ancien au plus récent."""
    out = []
    for bloc in re.findall(r"<Event\b.*?</Event>", texte, re.S):
        bloc = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]|&#x?(?:0*[0-8bBcCeEfF]|1[0-9a-fA-F]);", "", bloc)
        try:
            racine = ET.fromstring(bloc)
        except ET.ParseError:
            continue
        ligne = {"n": 0, "id": 0, "data": {}}
        for el in racine.iter():
            nom = el.tag.rsplit("}", 1)[-1]
            try:
                if nom == "EventRecordID":
                    ligne["n"] = int(el.text)
                elif nom == "EventID":
                    ligne["id"] = int(el.text)
            except (TypeError, ValueError):
                pass
            if nom == "Data" and el.get("Name"):
                ligne["data"][el.get("Name")] = (el.text or "").strip()
        if ligne["n"] and ligne["id"]:
            out.append(ligne)
    return sorted(out, key=lambda x: x["n"])


def lire(apres=None, combien=60):
    """Les lignes du journal après la ligne « apres ». Sans : la toute dernière. None si Windows refuse."""
    args = ["wevtutil", "qe", JOURNAL, "/f:xml", "/uni:true"]
    if apres is None:
        args += ["/c:1", "/rd:true"]
    else:
        ids = " or ".join(f"EventID={i}" for i in UTILES)
        args += [f"/c:{combien}", f"/q:*[System[(EventRecordID>{int(apres)}) and ({ids})]]"]
    brut = _commande(args)
    return None if brut is None else decoder(_texte(brut))


def protegee():
    """La protection en direct marche-t-elle ? True, False, ou None si on ne sait pas."""
    brut = _commande(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                      "(Get-MpComputerStatus).RealTimeProtectionEnabled"], timeout=40)
    mot = _texte(brut).strip().lower() if brut else ""
    return {"true": True, "false": False}.get(mot)


# ── Ce que ça veut dire ──

def fichier(data):
    """Le nom du fichier d'une menace (« file:_C:\\Users\\...\\setup.exe; ... » → « setup.exe »), sans son chemin."""
    for bout in (data.get("Path") or "").split(";"):
        m = re.match(r"\s*(?:containerfile|file):_(.+)", bout)
        if m:
            nom = re.split(r"[\\/]", m.group(1).split("->")[0].strip())[-1]
            if nom:
                return nom if len(nom) <= 40 else nom[:24] + "..." + nom[-12:]
    return "un fichier"


def _entier(v):
    try:
        return int(str(v), 0)
    except ValueError:
        return None


def recevoir(ligne, now):
    """Une ligne du journal change ce que Skip sait."""
    i, d = ligne["id"], ligne["data"]
    with _lock:
        if i == DEBUT:
            _e["analyses"][d.get("Scan ID") or str(ligne["n"])] = now
        elif i in (FIN, ARRET, ECHEC_ANALYSE):
            if _e["analyses"].pop(d.get("Scan ID"), None) is not None and not _e["analyses"]:
                _e["fin"] = "propre" if i == FIN else "arret"
        elif i == TROUVE:
            cle = d.get("Detection ID") or str(ligne["n"])
            if cle not in _e["menaces"]:
                _e["menaces"][cle] = {"t": now, "fichier": fichier(d), "regle": None}
                if len(_e["menaces"]) == 1:              # plusieurs d'un coup : une seule phrase
                    _phrase("menace", fichier=fichier(d))
        elif i in (AGI, AGI_ECHEC, AGI_GRAVE):
            m = _e["menaces"].get(d.get("Detection ID"))
            if m is None:
                return
            action = _entier(d.get("Action ID"))
            if i != AGI or _entier(d.get("Error Code") or 0) or action in PAS_FAIT:
                if not m.get("echec"):
                    m["echec"] = True
                    _phrase("echec")
            else:
                m["regle"] = ACTIONS.get(action, "regle")
        elif i == COUPEE:
            if _e["coupee"] is None:
                _e["coupee"] = now
        elif i == REVENUE:
            _rallumee()


def _rallumee():
    _e["coupee"] = None
    if _e["garde"]:
        _e["garde"], _e["fin"] = False, "regle"
        _phrase("revenue")


def avancer(now, verifier=protegee):
    """Le temps passe : menaces réglées, analyses oubliées, protection toujours coupée ou non."""
    with _lock:
        for cle, t in list(_e["analyses"].items()):
            if now - t > ANALYSE_MAX:
                del _e["analyses"][cle]
        if _e["menaces"] and all(m["regle"] and now - m["t"] >= SCENE for m in _e["menaces"].values()):
            comment = list(_e["menaces"].values())[-1]["regle"]
            _e["menaces"].clear()
            _e["fin"] = "regle"
            _phrase(comment)
        doute = (_e["coupee"] is not None and now - _e["coupee"] >= GRACE
                 and (not _e["garde"] or now - _e["verifiee"] >= REVERIFIE))
    if not doute:
        return
    marche = verifier()                                  # 1 à 2 s : jamais avec le verrou
    with _lock:
        _e["verifiee"] = now
        if _e["coupee"] is None:
            return
        if marche is True:
            _rallumee()
        elif not _e["garde"]:
            _e["garde"] = True
            _phrase("coupee")


def _etat():
    if _e["essai"]:
        return _e["essai"]
    return ("menace" if _e["menaces"] else "garde" if _e["garde"] else "analyse" if _e["analyses"] or _e["regarde"] else "calme")


def etat():
    """Ce que lit la page. « n » monte à chaque changement ; « fin » dit comment ça s'est fini (propre, arret, regle, vu).
    « objet » : ce que Skip regarde (l'extension d'un fichier, « dossier »), jamais un nom de fichier."""
    with _lock:
        return {"etat": _e["etat"], "fin": _e["fin"] if _e["etat"] == "calme" else None, "n": _e["n"],
                "essai": bool(_e["essai"]), "objet": _e["objet"] if _e["etat"] == "analyse" else None}


# Le cadre SKIP de la console du launcher (launcher_console.py). « Calme » au début : la ligne s'efface après une minute.
CONSOLE = {"analyse": "Windows Defender analyse le PC, Skip surveille", "menace": "MENACE trouvée par Windows Defender",
           "garde": "PROTECTION COUPÉE : Windows Defender ne protège plus en direct"}
CONSOLE_FIN = {"propre": "analyse finie, rien trouvé", "arret": "analyse arrêtée avant la fin",
               "regle": "c'est réglé", "vu": "tu as vu l'alerte"}


def _console(message):
    texte = CONSOLE.get(message["etat"]) or "Calme : " + CONSOLE_FIN.get(message["fin"], "rien à signaler")
    objet = message.get("objet")
    if objet:
        texte = "Skip vérifie tes téléchargements" if objet == "dossier" else f"Skip vérifie un fichier téléchargé (.{objet})"
    print(f"[SKIP GARDE] {texte}" + (" (scène d'essai, rien de vrai)" if message["essai"] else ""), flush=True)


def publier():
    """Prévient la page si l'état a changé."""
    with _lock:
        neuf = _etat()
        objet = (_e["essai_objet"] if _e["essai"] else _e["regarde"]) if neuf == "analyse" else None
        if neuf == _e["etat"] and objet == _e["objet"]:
            return False
        _e["objet"] = objet
        _e["etat"] = neuf
        _e["n"] += 1
        if neuf != "calme":
            _e["fin"] = None
        message = etat()
        _console(message)
    if _diffuser:
        try:
            _diffuser("skip_garde", message)
        except Exception as exc:
            print(f"[SKIP] {type(exc).__name__}: {exc}", flush=True)
    return True


# ── Ce que dit Phospho ──

def _phrases():
    try:
        return tomllib.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        print(f"[SKIP] skip_garde.toml illisible ({type(exc).__name__})", flush=True)
        return {}


def _phrase(sorte, **mots):
    _e["a_dire"].append((sorte, mots))


def _en_partie():
    try:
        import phospho_voice
        return phospho_voice._in_game()
    except Exception:
        return False


def _invite():
    try:
        import phospho_potes
        return bool(phospho_potes.invite())
    except Exception:
        return False


def composer(sorte, mots, invite=False):
    """(la bulle, la voix) pour une phrase du .toml, ou None."""
    textes = _phrases()
    choix = textes.get(sorte) or textes.get("regle")
    if not choix:
        return None
    n = random.randrange(len(choix))
    voix = textes.get(sorte + "_voix") or choix
    voix = voix[n % len(voix)]
    bulle = voix if invite else choix[n].replace("{fichier}", mots.get("fichier", "un fichier"))
    return bulle, voix


HUMEURS = {"menace": "excite", "echec": "agace", "coupee": "agace", "essai": "excite"}


def parler():
    """Dit ce qui attend. Pendant une partie, rien ; après, seulement le plus récent."""
    if not _e["a_dire"] or _en_partie():
        return
    with _lock:
        sorte, mots = _e["a_dire"][-1]
        _e["a_dire"].clear()
    texte = composer(sorte, mots, _invite())
    if not texte:
        return
    import phospho_memory
    import phospho_voice
    for dire in (lambda: phospho_memory.speak(texte[0], label="Skip", seconds=9),
                 lambda: phospho_voice.announce(texte[1], humeur=HUMEURS.get(sorte, "calme"))):
        try:
            dire()
        except Exception as exc:
            print(f"[SKIP] {type(exc).__name__}: {exc}", flush=True)


# ── Ton clic sur Skip ──

def vu():
    """Clic sur Skip pendant une alerte : ouvre Sécurité Windows. Une menace est alors vue : il se calme."""
    with _lock:
        if _etat() not in ("menace", "garde"):
            return {"ok": False}
        if _e["essai"]:
            _e["essai"], _e["fin"] = None, "vu"
            publier()
            return {"ok": True, "essai": True}
        if _e["menaces"]:
            _e["menaces"].clear()
            _e["fin"] = "vu"
            publier()
    try:
        os.startfile("windowsdefender://threat/")
    except (AttributeError, OSError) as exc:
        print(f"[SKIP] Sécurité Windows ne s'ouvre pas : {exc}", flush=True)
    return {"ok": True}


# ── La scène pour de faux ──

SCENES = {"tout": (("analyse", 9, None), ("menace", 16, "essai")), "fichier": (("analyse", 8, None),), "analyse": (("analyse", 12, None),),
          "menace": (("menace", 16, "essai"),), "garde": (("garde", 16, "essai_coupee"),)}
_jeton = 0


def essai(scene="tout"):
    """Joue une scène sans toucher à Defender. Un vrai évènement pendant ce temps garde la main après l'essai."""
    global _jeton
    if scene not in SCENES:
        return {"ok": False, "erreur": "scène inconnue"}
    with _lock:
        _jeton += 1
        jeton = _jeton

    def jouer():
        for nom, duree, phrase in SCENES[scene]:
            with _lock:
                if jeton != _jeton:
                    return
                _e["essai"], _e["essai_objet"] = nom, "zip" if scene == "fichier" else None
                if phrase:
                    _phrase(phrase)
                publier()
            parler()
            fin = time.monotonic() + duree
            while time.monotonic() < fin:
                time.sleep(PAS_ESSAI)
                with _lock:
                    if jeton != _jeton or _e["essai"] != nom:   # une autre scène, ou ton clic sur Skip
                        return
        with _lock:
            if jeton != _jeton:
                return
            calme = scene in ("analyse", "fichier")
            _e["essai"], _e["fin"] = None, "propre" if calme else "regle"
            if not calme:
                _phrase("essai_regle")
            publier()
        parler()

    threading.Thread(target=jouer, daemon=True, name="skip-essai").start()
    return {"ok": True, "scene": scene}


# ── Tes téléchargements ──

def _actif():
    return (_phrases().get("reglages") or {}).get("telechargements", True) is not False


def extension(path):
    """« rapport.final.PDF » → « pdf » ; sans extension claire : « fichier »."""
    ext = Path(path).suffix[1:].lower()
    return ext if re.fullmatch(r"[a-z0-9]{1,5}", ext) else "fichier"


def fichiers():
    """{chemin: taille} des fichiers entiers des dossiers de téléchargement, ou None s'ils ne se lisent pas."""
    import phospho_surveille as ps
    out, lu = {}, False
    for dossier in ps._dossiers(ps.reglages().get("telechargement") or {}):
        try:
            with os.scandir(dossier) as liste:
                lu = True
                for e in liste:
                    nom = e.name.lower()
                    if nom.endswith(ps.PARTIEL + (".tmp",)) or nom == "desktop.ini" or nom.startswith("~$"):
                        continue
                    try:
                        if e.is_file(follow_symlinks=False):
                            out[e.path] = os.stat(e.path).st_size
                    except OSError:
                        continue
        except OSError:
            continue
    return out if lu else None


def _lache(path):
    import phospho_surveille
    return phospho_surveille._lache(path)


def guetter(now, lister=fichiers, lache=_lache):
    """Un nouveau fichier va dans la file quand il est entier : même taille deux fois de suite, et lâché par le
    navigateur. Le premier coup d'œil ne compte rien : ce qui est déjà là n'est pas nouveau."""
    vus = lister()
    if vus is None:
        return
    with _lock:
        if _e["connus"] is None or not _actif():
            _e["connus"], _e["arrivent"] = set(vus), {}
            return
        _e["connus"] &= set(vus)                         # effacé puis retéléchargé : il redevient nouveau
        _e["arrivent"] = {p: a for p, a in _e["arrivent"].items() if p in vus}
        for p, taille in vus.items():
            if p in _e["connus"]:
                continue
            a = _e["arrivent"].setdefault(p, {"taille": -1, "t": now})
            if taille and taille == a["taille"] and (lache(p) or now - a["t"] >= FORCE):
                del _e["arrivent"][p]
                _e["connus"].add(p)
                if len(_e["file"]) < FILE_MAX:
                    _e["file"].append(p)
            else:
                a["taille"] = taille


def analyser(path, timeout=FICHIER_MAX):
    """Defender analyse un fichier ou un dossier. True : rien trouvé. False : une menace, ou une analyse ratée (c'est le
    journal de Defender qui dit laquelle). None : pas d'analyse."""
    bas = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        r = subprocess.run([MPCMD, "-Scan", "-ScanType", "3", "-File", str(path)], capture_output=True, timeout=timeout,
                           creationflags=bas)
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"[SKIP] analyse impossible : {type(exc).__name__}", flush=True)
        return None
    return r.returncode == 0


_inspecte = threading.Lock()                             # une analyse à la fois


def _regarder(objet, path, timeout, attendre):
    """Skip regarde « objet » pendant que Defender analyse. Renvoie le résultat d'analyser()."""
    t = time.monotonic()
    with _lock:
        _e["regarde"] = objet
        publier()
    resultat = analyser(path, timeout)
    reste = VUE_MIN - (time.monotonic() - t)
    if reste > 0:
        attendre(reste)
    return resultat


def inspecter(attendre=time.sleep):
    """Vide la file, un fichier après l'autre. Une partie commence : la suite attend."""
    if not _inspecte.acquire(blocking=False):
        return
    try:
        resultat = True
        while not _en_partie():
            with _lock:
                path = _e["file"].pop(0) if _e["file"] else None
            if path is None:
                break
            if os.path.exists(path):
                resultat = _regarder(extension(path), path, FICHIER_MAX, attendre)
                if resultat is not True:
                    attendre(PAS + 1)                    # le temps que le journal dise si c'est une menace
    finally:
        with _lock:
            _e["regarde"] = None
            if not _e["analyses"]:
                _e["fin"] = "propre" if resultat else "arret"
            publier()
        _inspecte.release()


def _lancer_inspection():
    if _e["file"] and not _inspecte.locked() and not _en_partie():
        threading.Thread(target=inspecter, daemon=True, name="skip-inspecte").start()


def verifier(attendre=time.sleep):
    """« Phospho, vérifie mes téléchargements » : (vrai si c'est lancé, la phrase). Le résultat arrive après."""
    import phospho_surveille as ps
    dossiers = [d for d in ps._dossiers(ps.reglages().get("telechargement") or {}) if d.is_dir()]
    if not dossiers:
        return False, "Je ne trouve pas ton dossier de téléchargements, Hedi."
    if not os.path.exists(MPCMD):
        return False, "Je ne trouve pas Windows Defender, Hedi."
    if not _inspecte.acquire(blocking=False):
        return False, "Skip est déjà en train de regarder, Hedi."

    def faire():
        resultats = []
        try:
            for d in dossiers:
                resultats.append(_regarder("dossier", d, DOSSIER_MAX, attendre))
            if not all(resultats):
                attendre(PAS + 1)
        finally:
            with _lock:
                menace = bool(_e["menaces"])
                _e["regarde"], _e["fin"] = None, "propre" if all(resultats) else "arret"
                if not menace:                           # une menace a déjà sa phrase
                    _phrase("verifie" if resultats and all(resultats) else "verifie_rate")
                publier()
            _inspecte.release()
        parler()

    threading.Thread(target=faire, daemon=True, name="skip-verifie").start()
    textes = _phrases().get("verifie_debut") or ["Skip regarde, Hedi."]
    return True, random.choice(textes)


# ── Le fil ──

def tour(now=None, lecteur=lire, verifier=protegee):
    """Une lecture du journal. Faux si Windows ne répond pas."""
    global _dernier
    now = time.time() if now is None else now
    if _dernier is None:
        derniere = lecteur()
        if derniere is None:
            return False
        _dernier = derniere[-1]["n"] if derniere else 0
        if verifier() is False:                          # déjà coupée au lancement
            with _lock:
                _e["coupee"] = now - GRACE
                _e["verifiee"] = 0.0
    else:
        lignes = lecteur(_dernier)
        if lignes is None:
            return False
        for ligne in lignes:
            _dernier = max(_dernier, ligne["n"])
            recevoir(ligne, now)
    avancer(now, verifier)
    publier()
    parler()
    return True


def _boucle():
    time.sleep(20)                                       # le launcher d'abord
    pannes = 0
    while True:
        try:
            ok = tour()
        except Exception as exc:
            ok = False
            print(f"[SKIP] {type(exc).__name__}: {exc}", flush=True)
        try:
            guetter(time.time())
            _lancer_inspection()
        except Exception as exc:
            print(f"[SKIP] téléchargements : {type(exc).__name__}: {exc}", flush=True)
        pannes = 0 if ok else pannes + 1
        if pannes == 3:
            print("[SKIP] le journal de Defender ne se lit pas : Skip ne réagit pas pour l'instant", flush=True)
        time.sleep(300 if pannes >= 3 else PAS_JEU if _en_partie() else PAS)


def demarrer(diffuser):
    """Appelé par control_server.start(). Windows seulement."""
    global _diffuser, _fil
    _diffuser = diffuser
    if _fil is None and os.name == "nt":
        _fil = threading.Thread(target=_boucle, daemon=True, name="skip-garde")
        _fil.start()


NOMS = {DEBUT: "analyse lancée", FIN: "analyse finie", ARRET: "analyse arrêtée", ECHEC_ANALYSE: "analyse ratée",
        TROUVE: "MENACE trouvée", AGI: "menace traitée", AGI_ECHEC: "menace pas traitée", AGI_GRAVE: "menace pas traitée",
        REVENUE: "protection allumée", COUPEE: "protection COUPÉE"}


def main(args):
    if "--essai" in args:
        import urllib.error
        import urllib.request
        suite = args[args.index("--essai") + 1:]
        corps = json.dumps({"scene": suite[0] if suite else "tout"}).encode()
        req = urllib.request.Request("http://127.0.0.1:7420/api/skip/garde/essai", data=corps, method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                reponse = json.loads(r.read())
        except urllib.error.HTTPError as exc:
            print(f"Le launcher refuse ({exc.code}). Relance-le : il a peut-être encore l'ancien code.")
            return 1
        except OSError as exc:
            print(f"Le launcher ne répond pas ({exc}).")
            return 1
        print(f"Scène lancée : {reponse['scene']}. Regarde la chambre (R)." if reponse.get("ok")
              else "Scènes : tout, analyse, fichier, menace, garde.")
        return 0
    marche = protegee()
    print("Protection en direct :", {True: "allumée", False: "COUPÉE", None: "je ne sais pas"}[marche])
    lignes = lire(0, 100000)
    if lignes is None:
        print("Windows ne me laisse pas lire le journal de Defender.")
        return 1
    print(f"{len(lignes)} ligne(s) utiles à Skip dans le journal. Les 15 dernières :")
    for x in lignes[-15:]:
        print(f"  {x['id']}  {NOMS.get(x['id'], '')}" + (f" : {fichier(x['data'])}" if x["id"] == TROUVE else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
