"""
gpu_led.py : les LED de la carte graphique (MSI RTX 4090 Suprim) par OpenRGB.

La carte n'a pas de mode « direct » rapide comme le boîtier : chaque changement
passe par le bus de la carte, lentement. Donc ici on choisit un mode, une couleur,
une vitesse, une luminosité, et la carte joue l'effet toute seule.

Exemples (Git Bash, dans ~/box-screen) :
  python3 gpu_led.py                         où en est la carte, ses modes
  python3 gpu_led.py couleur red             une couleur fixe (nom de led_colors ou #RRGGBB)
  python3 gpu_led.py couleur "#00ff14"
  python3 gpu_led.py mode Breathing red --vitesse 40 --lumiere 80
  python3 gpu_led.py mode "Rainbow Wave" --vitesse 70   (un bout du nom suffit : rainbow)
  python3 gpu_led.py eteint
  python3 gpu_led.py test                    8 étapes de 8 s : ce qui doit se voir, à comparer à l'oeil
  ajouter --garder : la carte garde le réglage après un redémarrage, même sans OpenRGB

Avant : fermer MSI Center (Mystic Light), sinon les deux se battent pour la carte.

Sur le dashboard : panneau 03 Éclairage, partie « Carte graphique » (ui/carte_graphique/),
routes GET et POST /api/gpu (etat(), regler()). Test : python3 -m unittest test_gpu_led
"""
import sys
import time
import argparse
import threading
import json
from pathlib import Path

from led_colors import COLORS, is_led_color, resolve_color

JOURNAL = Path(__file__).parent / "gpu_led_log.jsonl"   # tout ce qui part vers la carte, et ce qu'elle répond
JOURNAL_MAX = 5_000_000  # au-delà : .1, .2... (on garde tout)
ATTENTE_CARTE = 20      # s : OpenRGB trouve la carte graphique un peu après le reste
MOTS_CARTE = ("4090", "SUPRIM", "GEFORCE", "RTX")


# ── Calculs (sans matériel, testés par test_gpu_led.py) ──

def est_carte(device):
    """Vrai si l'appareil OpenRGB est la carte graphique."""
    try:
        from openrgb.utils import DeviceType
        if device.type == DeviceType.GPU:
            return True
    except Exception:
        pass
    nom = (getattr(device, "name", "") or "").upper()
    return any(mot in nom for mot in MOTS_CARTE)


def trouver_carte(devices):
    """La carte graphique parmi les appareils, ou None."""
    return next((d for d in devices if est_carte(d)), None)


def trouver_mode(device, nom):
    """Le mode qui porte ce nom (sans casse), ou None."""
    nom = nom.lower()
    return next((m for m in device.modes if m.name.lower() == nom), None)


def mode_proche(device, nom):
    """Pour le script : le nom exact, sinon le seul mode qui commence par ce bout, sinon qui le contient."""
    exact = trouver_mode(device, nom)
    if exact is not None:
        return exact
    bout = nom.lower()
    for garde in (lambda m: m.name.lower().startswith(bout), lambda m: bout in m.name.lower()):
        trouves = [m for m in device.modes if garde(m)]
        if len(trouves) == 1:
            return trouves[0]
    return None


def mode_fixe(device):
    """Le mode couleur fixe de la carte : Direct, sinon Static."""
    for nom in ("direct", "static", "statique"):
        mode = trouver_mode(device, nom)
        if mode is not None:
            return mode
    return None


def echelle(pour_cent, mini, maxi):
    """0 à 100 vers les bornes de la carte (certaines cartes ont mini > maxi)."""
    if mini is None or maxi is None:
        return None
    p = max(0, min(100, pour_cent)) / 100
    return round(mini + (maxi - mini) * p)


def lire_couleur(texte):
    """Nom de led_colors ou #RRGGBB vers (r, g, b). Lève ValueError sinon."""
    if not is_led_color(texte):
        noms = ", ".join(sorted(COLORS))
        raise ValueError(f"couleur inconnue : {texte} (noms possibles : {noms}, ou #RRGGBB)")
    return resolve_color(texte)


def couleurs_du_mode(mode, couleurs):
    """Toutes les couleurs d'un mode à couleurs propres, jusqu'à colors_max.

    Il faut remplir chaque case : sur la 4090 Suprim Liquid X, Breathing a deux couleurs
    (rouge et vert au départ). Avec une seule envoyée, la deuxième restait verte et la carte
    mélangeait rouge et vert : du jaune (13 décembre). Une case vide prend la première couleur.
    """
    maxi = mode.colors_max or len(couleurs)
    liste = list(couleurs[:maxi])
    while liste and len(liste) < maxi:
        liste.append(liste[0])
    return liste


def sorte_couleur(mode):
    """'led' (couleur par LED), 'mode' (couleurs du mode) ou 'aucune'."""
    nom = getattr(mode.color_mode, "name", str(mode.color_mode)).upper()
    if "PER_LED" in nom:
        return "led"
    if "MODE_SPECIFIC" in nom:
        return "mode"
    return "aucune"


# ── OpenRGB ──

def _serveur():
    """Vérifie qu'OpenRGB écoute, le lance sinon (comme led_wave.py)."""
    import subprocess
    import led_wave
    if led_wave._is_openrgb_running():
        return True
    exe = led_wave._find_openrgb()
    if exe is None:
        print("[GPU] OpenRGB introuvable")
        return False
    print("[GPU] Démarrage d'OpenRGB...")
    subprocess.Popen([exe, "--server", "--noautoconnect"],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(20):
        time.sleep(0.5)
        if led_wave._is_openrgb_running():
            return True
    print("[GPU] OpenRGB ne répond pas")
    return False


def connecter(lancer=True, attente=ATTENTE_CARTE, bavard=True):
    """(client, carte). (None, None) : OpenRGB absent. (client, None) : carte pas trouvée.

    lancer : démarrer OpenRGB s'il ne tourne pas (le script seul). Le dashboard ne le
    lance jamais : c'est led_wave.py qui s'en charge, pour ne pas en avoir deux.
    """
    if lancer:
        if not _serveur():
            return None, None
    else:
        import led_wave
        if not led_wave._is_openrgb_running():
            return None, None
    from openrgb import OpenRGBClient
    fin = time.monotonic() + attente
    client = None
    while True:
        try:
            if client is None:
                client = OpenRGBClient(name="Box Screen GPU")
            else:
                client.update()
            carte = trouver_carte(client.devices)
            if carte is not None:
                return client, carte
        except Exception as e:
            if bavard:
                print(f"[GPU] connexion : {type(e).__name__}: {e}")
            client = None
        if time.monotonic() >= fin:
            if bavard:
                vus = ", ".join(d.name for d in client.devices) if client else "aucun"
                print(f"[GPU] Carte graphique pas trouvée (vus : {vus})")
                print("[GPU] Fermer MSI Center, mettre OpenRGB à jour (0.9 ou plus), puis réessayer")
            return client, None
        time.sleep(1)


# ── Journal (gpu_led_log.jsonl, une ligne par évènement) ──

def _tourner():
    """Passe le journal en .1, .2... quand il dépasse JOURNAL_MAX (rien n'est effacé)."""
    try:
        if JOURNAL.stat().st_size < JOURNAL_MAX:
            return
    except OSError:
        return
    n = 1
    while JOURNAL.with_name(f"{JOURNAL.name}.{n}").exists():
        n += 1
    for i in range(n, 1, -1):
        JOURNAL.with_name(f"{JOURNAL.name}.{i - 1}").rename(JOURNAL.with_name(f"{JOURNAL.name}.{i}"))
    JOURNAL.rename(JOURNAL.with_name(f"{JOURNAL.name}.1"))


def journal(evenement, **donnees):
    """Une ligne dans gpu_led_log.jsonl, et une ligne courte dans la console."""
    ligne = {"t": time.strftime("%Y-%m-%d %H:%M:%S"), "quoi": evenement, **donnees}
    try:
        _tourner()
        with open(JOURNAL, "a", encoding="utf-8") as f:
            f.write(json.dumps(ligne, ensure_ascii=False, default=str) + "\n")
    except OSError as e:
        print(f"[GPU] journal : {e}")
    court = " ".join(f"{k}={v}" for k, v in donnees.items() if k in ("mode", "couleurs", "actif", "erreur"))
    print(f"[GPU] {evenement} {court}")


def vu_mode(m):
    """Un mode tel qu'OpenRGB le décrit (pour le journal)."""
    return {"nom": m.name, "id": getattr(m, "id", None), "sorte": sorte_couleur(m),
            "couleurs": [hexa(c) for c in (m.colors or [])], "couleurs_min": m.colors_min,
            "couleurs_max": m.colors_max, "vitesse": m.speed, "vitesse_bornes": [m.speed_min, m.speed_max],
            "lumiere": m.brightness, "lumiere_bornes": [m.brightness_min, m.brightness_max],
            "direction": getattr(m, "direction", None)}


def vu_carte(carte):
    """Ce que la carte dit avoir en ce moment : mode actif, couleurs du mode, couleurs des LED."""
    modes = getattr(carte, "modes", None) or []
    i = getattr(carte, "active_mode", -1)
    actif = modes[i] if isinstance(i, int) and 0 <= i < len(modes) else None
    leds = [hexa(c) for c in (getattr(carte, "colors", None) or [])]
    return {"actif": vu_mode(actif) if actif else None,
            "leds": sorted(set(leds)), "nb_leds": len(leds),
            "zones": [z.name for z in getattr(carte, "zones", [])]}


def appliquer(carte, mode, couleurs=(), vitesse=None, lumiere=None, garder=False, origine="script"):
    """Pose le mode sur la carte avec ses réglages. Tout est noté dans le journal."""
    from openrgb.utils import RGBColor
    rgb = [RGBColor(*c) for c in couleurs]
    demande = {"mode": mode.name, "couleurs": [hexa(c) for c in couleurs], "vitesse": vitesse,
               "lumiere": lumiere, "garder": garder, "origine": origine}
    if vitesse is not None and mode.speed is not None:
        mode.speed = echelle(vitesse, mode.speed_min, mode.speed_max)
    if lumiere is not None and mode.brightness is not None:
        mode.brightness = echelle(lumiere, mode.brightness_min, mode.brightness_max)
    sorte = sorte_couleur(mode)
    if rgb and sorte == "mode":
        mode.colors = couleurs_du_mode(mode, rgb)
    journal("envoi", **demande, envoye=vu_mode(mode), avant=vu_carte(carte))
    carte.set_mode(mode, save=garder)
    if rgb and sorte == "led":
        carte.set_color(rgb[0])
        if garder:
            carte.save_mode()
    if rgb and sorte == "aucune":
        print(f"[GPU] Le mode {mode.name} ne prend pas de couleur : couleur ignorée")
    # Ce que la carte répond, tout de suite puis un peu après (certaines cartes changent après coup)
    try:
        carte.update()
        journal("apres", mode=mode.name, **vu_carte(carte))
        time.sleep(0.5)
        carte.update()
        journal("apres_05s", mode=mode.name, **vu_carte(carte))
    except Exception as e:
        journal("apres", mode=mode.name, erreur=f"{type(e).__name__}: {e}")


def montrer(carte):
    """Affiche l'état de la carte et ce que chaque mode accepte."""
    actif = carte.modes[carte.active_mode].name if carte.modes else "?"
    print(f"[GPU] {carte.name}")
    print(f"[GPU] {len(carte.leds)} LED, zones : {', '.join(z.name for z in carte.zones)}")
    print(f"[GPU] Mode actif : {actif}")
    print("[GPU] Modes :")
    for m in carte.modes:
        bouts = []
        sorte = sorte_couleur(m)
        if sorte == "led":
            bouts.append("couleur")
        elif sorte == "mode":
            bouts.append(f"{m.colors_max or '?'} couleur(s)")
        if m.speed is not None:
            bouts.append("vitesse")
        if m.brightness is not None:
            bouts.append("lumière")
        print(f"[GPU]   {m.name:<18} {', '.join(bouts)}")


# ── Pour le dashboard (routes /api/gpu de control_server.py) ──
#
# Un fil à part tient la connexion : la page ne bloque jamais sur la carte.
# Il cherche la carte (toutes les 30 s si elle manque), relit son état toutes les
# 30 s (MSI Center a pu la changer) et pose les réglages envoyés par la page.

REPOS = 30              # s entre deux relectures de la carte
_verrou = threading.Lock()
_reveil = threading.Event()
_fil = None
_commande = None        # le dernier réglage demandé par la page (les plus vieux sont sautés)
_etat = {"etat": "recherche", "message": "Recherche de la carte graphique...", "nom": None,
         "modes": [], "actif": None, "occupe": False}


def pour_cent(valeur, mini, maxi):
    """L'inverse d'echelle : une valeur de la carte vers 0 à 100."""
    if valeur is None or mini is None or maxi is None or mini == maxi:
        return None
    return max(0, min(100, round((valeur - mini) / (maxi - mini) * 100)))


def crans(mini, maxi):
    """Combien de réglages différents la carte connaît (vitesse 0 à 2 : 3 crans)."""
    if mini is None or maxi is None:
        return 0
    return abs(maxi - mini) + 1


def hexa(c):
    """RGBColor ou (r, g, b) vers #rrggbb."""
    r, g, b = (c.red, c.green, c.blue) if hasattr(c, "red") else c
    return f"#{r:02x}{g:02x}{b:02x}"


def decrire(carte):
    """Ce que la page doit savoir de la carte : ses modes, et le réglage en cours."""
    modes = []
    for m in carte.modes:
        sorte = sorte_couleur(m)
        n = 1 if sorte == "led" else (m.colors_max or 1) if sorte == "mode" else 0
        modes.append({"nom": m.name, "couleurs": n,
                      "vitesse": m.speed is not None, "lumiere": m.brightness is not None,
                      "crans_vitesse": crans(m.speed_min, m.speed_max),
                      "crans_lumiere": crans(m.brightness_min, m.brightness_max)})
    actif = None
    if carte.modes and 0 <= carte.active_mode < len(carte.modes):
        m = carte.modes[carte.active_mode]
        sorte = sorte_couleur(m)
        if sorte == "mode":
            couleurs = [hexa(c) for c in (m.colors or [])]
        elif sorte == "led":
            couleurs = [hexa(c) for c in (getattr(carte, "colors", None) or [])[:1]]
        else:
            couleurs = []
        actif = {"nom": m.name, "couleurs": couleurs,
                 "vitesse": pour_cent(m.speed, m.speed_min, m.speed_max),
                 "lumiere": pour_cent(m.brightness, m.brightness_min, m.brightness_max)}
    return {"nom": carte.name, "modes": modes, "actif": actif}


def lire_commande(corps, modes):
    """Vérifie ce qu'envoie la page. Lève ValueError si quelque chose ne va pas."""
    if not isinstance(corps, dict):
        raise ValueError("réglage illisible")
    nom = corps.get("mode")
    if not isinstance(nom, str) or nom.lower() not in {m["nom"].lower() for m in modes}:
        raise ValueError("mode inconnu")
    couleurs = corps.get("couleurs") or []
    if not isinstance(couleurs, list) or len(couleurs) > 8:
        raise ValueError("couleurs illisibles")
    commande = {"mode": nom, "couleurs": [lire_couleur(c) for c in couleurs],
                "garder": corps.get("garder") is True}
    for cle in ("vitesse", "lumiere"):
        v = corps.get(cle)
        if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 100):
            raise ValueError(f"{cle} : de 0 à 100")
        commande[cle] = None if v is None else int(v)
    return commande


def _poser(**champs):
    with _verrou:
        _etat.update(champs)


def _boucle():
    global _commande
    client = carte = None
    while True:
        try:
            if carte is None:
                client, carte = connecter(lancer=False, attente=0, bavard=False)
                if client is None:
                    _poser(etat="openrgb", message="OpenRGB ne tourne pas (il démarre avec les LED)",
                           nom=None, modes=[], actif=None)
                elif carte is None:
                    try:
                        client.disconnect()
                    except Exception:
                        pass
                    client = None
                    _poser(etat="absente", nom=None, modes=[], actif=None,
                           message="Carte pas vue par OpenRGB : fermer MSI Center, mettre OpenRGB à jour")
                else:
                    print(f"[GPU] Carte graphique : {carte.name}")
                    journal("connexion", nom=carte.name, modes=[vu_mode(m) for m in carte.modes], **vu_carte(carte))
                    _poser(etat="prete", message="", **decrire(carte))
                if carte is None:
                    _reveil.wait(5 if client is None and _etat["etat"] == "openrgb" else REPOS)
                    _reveil.clear()
                    continue
            with _verrou:
                commande, _commande = _commande, None
            if commande is not None:
                _poser(occupe=True)
                mode = trouver_mode(carte, commande["mode"])
                if mode is not None:
                    appliquer(carte, mode, commande["couleurs"], commande["vitesse"],
                              commande["lumiere"], commande["garder"], origine="dashboard")
                else:
                    journal("refus", mode=commande["mode"], erreur="mode disparu de la carte")
            else:
                avant = decrire(carte)["actif"]
                carte.update()
                maintenant = decrire(carte)["actif"]
                if maintenant != avant:
                    # Personne ici n'a rien envoyé : MSI Center, OpenRGB ou la carte elle-même
                    journal("change_seul", avant=avant, actif=maintenant)
            _poser(occupe=False, **decrire(carte))
            with _verrou:
                attend = _commande is None
            if attend:
                _reveil.wait(REPOS)
                _reveil.clear()
        except Exception as e:
            journal("connexion_perdue", erreur=f"{type(e).__name__}: {e}")
            try:
                client.disconnect()
            except Exception:
                pass
            client = carte = None
            _poser(etat="recherche", message="Connexion perdue, nouvel essai...", occupe=False)
            time.sleep(5)


def _demarrer():
    global _fil
    with _verrou:
        if _fil is None:
            _fil = threading.Thread(target=_boucle, name="gpu_led", daemon=True)
            _fil.start()


def etat():
    """L'état pour la page (GET /api/gpu). Démarre le fil au premier appel."""
    _demarrer()
    with _verrou:
        copie = dict(_etat)
        copie["occupe"] = copie["occupe"] or _commande is not None
        return copie


def regler(corps):
    """Un réglage envoyé par la page (POST /api/gpu). Lève ValueError s'il est refusé."""
    global _commande
    _demarrer()
    with _verrou:
        if _etat["etat"] != "prete":
            raise ValueError(_etat["message"] or "carte pas prête")
        modes = list(_etat["modes"])
    try:
        commande = lire_commande(corps, modes)
    except ValueError as e:
        journal("page_refus", recu=corps, erreur=str(e))
        raise
    journal("page", recu=corps)
    with _verrou:
        _commande = commande
    _reveil.set()
    return etat()


# Le test à l'oeil : chaque étape dit ce qui DEVRAIT se voir, Hedi note ce qu'il voit
ETAPES_TEST = [
    ("Direct", (255, 0, 0), "ROUGE fixe"),
    ("Direct", (0, 255, 0), "VERT fixe"),
    ("Direct", (0, 0, 255), "BLEU fixe"),
    ("Direct", (255, 255, 255), "BLANC fixe"),
    ("Breathing", (255, 0, 0), "ROUGE qui respire"),
    ("Breathing", (0, 0, 255), "BLEU qui respire"),
    ("Flashing", (0, 255, 0), "VERT qui clignote"),
    ("Meteor", (0, 0, 255), "BLEU, effet météore"),
]


def tester(carte, pause=8):
    """Pose chaque étape, attend, et note tout. Hedi compare avec ce qu'il voit."""
    print("[GPU] Test : regarde la carte et note ce que tu vois à chaque numéro.")
    journal("test_debut", nom=carte.name)
    for n, (nom, couleur, attendu) in enumerate(ETAPES_TEST, 1):
        mode = trouver_mode(carte, nom)
        if mode is None:
            print(f"[GPU] {n}. (pas de mode {nom} sur cette carte, sauté)")
            continue
        print(f"\n[GPU] ===== {n}. Doit montrer : {attendu} =====")
        journal("test_etape", n=n, mode=nom, attendu=attendu)
        debut = time.monotonic()
        appliquer(carte, mode, [couleur], vitesse=50, lumiere=100, origine=f"test {n}")
        duree = round(time.monotonic() - debut, 1)
        if duree > 3:
            print(f"[GPU] (la carte a mis {duree} s à répondre)")
        time.sleep(pause)
    journal("test_fin")
    print("\n[GPU] Fin du test. Dis à Claude ce que tu as vu à chaque numéro.")


def main(argv=None):
    p = argparse.ArgumentParser(description="LED de la carte graphique par OpenRGB")
    p.add_argument("action", nargs="?", default="etat", choices=["etat", "couleur", "mode", "eteint", "test"])
    p.add_argument("valeurs", nargs="*", help="couleur, ou nom du mode puis couleurs")
    p.add_argument("--vitesse", type=int, help="0 à 100")
    p.add_argument("--lumiere", type=int, help="0 à 100")
    p.add_argument("--garder", action="store_true", help="garder le réglage dans la carte")
    a = p.parse_args(argv)

    try:
        if a.action == "couleur":
            if not a.valeurs:
                p.error("donne une couleur : python3 gpu_led.py couleur red")
            couleurs = [lire_couleur(v) for v in a.valeurs]
        elif a.action == "mode":
            if not a.valeurs:
                p.error("donne un mode : python3 gpu_led.py mode Breathing red")
            couleurs = [lire_couleur(v) for v in a.valeurs[1:]]
        else:
            couleurs = []
    except ValueError as e:
        print(f"[GPU] {e}")
        return 1

    client, carte = connecter()
    if carte is None:
        return 1
    try:
        if a.action == "etat":
            montrer(carte)
            return 0
        if a.action == "test":
            tester(carte)
            return 0
        if a.action == "eteint":
            mode = trouver_mode(carte, "off")
            if mode is None:
                mode, couleurs = mode_fixe(carte), [(0, 0, 0)]
        elif a.action == "couleur":
            mode = mode_fixe(carte)
        else:
            mode = mode_proche(carte, a.valeurs[0])
            if mode is None:
                print(f"[GPU] Mode inconnu : {a.valeurs[0]}. Modes : {', '.join(m.name for m in carte.modes)}")
                return 1
        if mode is None:
            print("[GPU] Pas de mode couleur fixe sur cette carte")
            return 1
        appliquer(carte, mode, couleurs, a.vitesse, a.lumiere, a.garder)
        print(f"[GPU] {mode.name} posé" + (" et gardé dans la carte" if a.garder else ""))
        return 0
    finally:
        try:
            client.disconnect()
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
