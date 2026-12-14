"""Phospho te reconnaît (11 décembre) : la reconnaissance du visage de Hedi, pour les yeux de Phospho.

Avant, Phospho voyait « un visage » et pensait que c'était toujours toi. Maintenant :
  1. jusqu'à 3 visages sont suivis à la fois (vue_worker.py, MediaPipe) ;
  2. chacun est comparé à ton visage enregistré (modèle SFace d'OpenCV) : « hedi » ou « inconnu » ;
  3. seul ton visage compte pour Phospho (présence, regard, photo). Les autres sont seulement comptés.

Comment : MediaPipe donne déjà les yeux, le nez et les coins de la bouche. SFace s'en sert pour redresser
le visage (112 x 112 pixels), puis en tire une empreinte : 128 nombres. On compare cette empreinte à celles
de ton visage (vue/mon_visage.npy, hors git). Score de 0 à 1 : « hedi » à partir du seuil (0.6, réglage
« seuil » de phospho_vue.json). Aucune image n'est gardée, ni de toi ni des autres. Un inconnu ne laisse rien.

Sans modèle, sans visage enregistré ou si SFace plante : comme avant, le plus grand visage est pris pour Hedi.

Installer le modèle (39 Mo) : py -3.12 ia_setup.py vue
Enregistrer ton visage (regard de Phospho éteint, touche O : la caméra ne sert qu'à un programme à la fois) :
  .phospho-ia/Scripts/python.exe vue_visage.py           10 images de plus (garde celles d'avant)
  .phospho-ia/Scripts/python.exe vue_visage.py --reset   repart de zéro
  .phospho-ia/Scripts/python.exe vue_visage.py --test    seulement l'essai en direct (cadre vert : toi)
  ... --camera 4K                                         un bout du nom de la caméra
Le launcher peut rester ouvert : l'atelier relit le fichier du visage tout seul.

Les potes de Hedi (14 décembre, phospho_potes.py) : un visage qui n'est pas Hedi est comparé aux potes que
Phospho a retenus, avec leur accord (vue/potes/<numéro>.npy, 128 nombres par image, aucune photo, hors git).
Un pote reconnu garde le nom « inconnu » pour tout le reste (il compte dans « autres ») et porte son numéro
(Piste.pote). Retenir un pote : la consigne « retenir » du serveur, quand un seul visage inconnu est là
(Retenue : 10 empreintes en quelques secondes). Oublier un pote : le serveur efface son fichier.
Test : python3 -m unittest test_vue_visage
"""
import argparse
import hashlib
import math
import os
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODELE = ROOT / ".phospho-ia" / "models" / "face_recognition_sface_2021dec.onnx"
MODELE_TAILLE = 38_696_353
MODELE_SHA256 = "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79"
MODELE_ADRESSES = (   # le modèle officiel d'OpenCV (dépôt opencv_zoo), les mêmes adresses que ton test du 11 décembre
    "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
    "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_recognition_sface/"
    "face_recognition_sface_2021dec.onnx",
)
FICHIER = ROOT / "vue" / "mon_visage.npy"     # tes empreintes : 128 nombres par image, aucune photo

GL, GH = 960, 540          # image lue quand la reconnaissance marche (en 480 x 270, ton visage est trop petit)
RATIO = GH / GL
SEUIL = 0.6                # score à partir duquel c'est toi (réglage « seuil » de phospho_vue.json)
NB_VISAGES = 3             # visages suivis à la fois
TAILLE_MIN = 0.05          # visage plus étroit (part de la largeur de l'image) : trop loin, on ne le juge pas
ECART_ATTENTE = 0.3        # s entre deux essais sur un visage pas encore reconnu
ECART_RECO = 1.5           # s entre deux vérifications d'un visage déjà jugé
ESSAIS = 3                 # essais ratés de suite avant de dire « inconnu »
BAS = 3                    # scores bas de suite avant qu'un visage reconnu redevienne inconnu (tête tournée)
OUBLI = 1.0                # s sans revoir un visage : il est oublié
RECOS_PAR_IMAGE = 2        # reconnaissances au plus par image (environ 10 ms chacune)
PANNE = 10                 # erreurs de SFace de suite : on revient à l'ancien comportement
RELIRE = 5                 # s entre deux coups d'œil au fichier du visage
DOSSIER_POTES = ROOT / "vue" / "potes"         # les potes retenus avec leur accord : <numéro>.npy
SEUIL_POTE = 0.6           # score à partir duquel un visage est ce pote
RETENUE_S = 15             # s pour réunir les empreintes d'un nouveau pote
RETENUE_ECART = 0.25       # s entre deux empreintes du même pote (des têtes un peu différentes)
IMAGES = 10                # images prises à chaque enregistrement
MAX_EMPREINTES = 60        # on garde les plus récentes

# Repères de MediaPipe (Face Landmarker, 478 points)
IRIS = (468, 473)                         # centre de chaque iris
COINS_YEUX = ((33, 133), (362, 263))      # si les iris manquent : le milieu des coins de chaque œil
NEZ = 1                                   # bout du nez
BOUCHE = (61, 291)                        # coins de la bouche


# ── Visages et alignement (sans numpy : testables seuls) ─────────────────────

def visage(points, mesure):
    """Un visage vu par MediaPipe : ses repères (x, y entre 0 et 1), sa mesure (vue_worker.mesure),
    son centre et sa largeur (part de la largeur de l'image)."""
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return {"points": points, "mesure": mesure, "cx": sum(xs) / len(xs), "cy": sum(ys) / len(ys),
            "taille": max(xs) - min(xs)}


def ligne(points, largeur, hauteur):
    """Les 15 nombres qu'attend SFace pour redresser un visage (comme une ligne du détecteur YuNet) :
    cadre, œil, œil, nez, coin de la bouche, coin de la bouche, score. En pixels de l'image.
    Les yeux et les coins de la bouche vont de gauche à droite dans l'image : l'ordre compte
    (inversés, le score d'une même personne tombe à 0,1). None si les repères manquent."""
    if len(points) <= max(BOUCHE):
        return None

    def p(i):
        return (points[i][0] * largeur, points[i][1] * hauteur)

    if len(points) > max(IRIS):
        yeux = [p(i) for i in IRIS]
    else:
        yeux = [((p(a)[0] + p(b)[0]) / 2, (p(a)[1] + p(b)[1]) / 2) for a, b in COINS_YEUX]
    yeux.sort()
    bouche = sorted(p(i) for i in BOUCHE)
    xs = [q[0] * largeur for q in points]
    ys = [q[1] * hauteur for q in points]
    x0, y0 = min(xs), min(ys)
    return [x0, y0, max(xs) - x0, max(ys) - y0, *yeux[0], *yeux[1], *p(NEZ), *bouche[0], *bouche[1], 1.0]


# ── Suivi des visages d'une image à l'autre ──────────────────────────────────

class Piste:
    """Un visage suivi d'une image à l'autre : sa place, et qui c'est (nom None : pas encore su)."""

    def __init__(self, v, t):
        self.cx, self.cy, self.taille, self.vu = v["cx"], v["cy"], v["taille"], t
        self.nom, self.score, self.reco_at, self.essais, self.bas = None, None, None, 0, 0
        self.pote = None           # le numéro du pote reconnu (phospho_potes), seulement pour un inconnu
        self.v = v                 # le visage de la dernière image (ses points, pour une empreinte)

    def a_verifier(self, t):
        if self.reco_at is None:
            return True
        return t - self.reco_at >= (ECART_ATTENTE if self.nom is None else ECART_RECO)

    def noter(self, score, seuil, t):
        """Le résultat d'une reconnaissance (score None : elle a raté, on ne sait rien de plus)."""
        self.reco_at = t
        if score is None:
            return
        self.score = score
        if score >= seuil:
            self.nom, self.essais, self.bas = "hedi", 0, 0
        elif self.nom == "hedi":
            self.bas += 1
            if self.bas >= BAS:
                self.nom, self.bas = "inconnu", 0
        else:
            self.essais += 1
            if self.essais >= ESSAIS:
                self.nom = "inconnu"


class Pistes:
    """Relie les visages d'une image à ceux de l'image d'avant (le plus proche, s'il n'a pas trop bougé)."""

    def __init__(self):
        self.liste = []

    def suivre(self, visages, t):
        """Renvoie [(piste, visage)], une piste par visage de l'image (nouvelle si le visage vient d'arriver)."""
        couples = []
        for i, p in enumerate(self.liste):
            for j, v in enumerate(visages):
                d = math.hypot(p.cx - v["cx"], (p.cy - v["cy"]) * RATIO)
                if d <= 0.6 * max(p.taille, v["taille"]) + 0.02:
                    couples.append((d, i, j))
        couples.sort()
        prises, pistes = set(), [None] * len(visages)
        for _, i, j in couples:
            if i in prises or pistes[j] is not None:
                continue
            prises.add(i)
            p = self.liste[i]
            v = visages[j]
            p.cx, p.cy, p.taille, p.vu = v["cx"], v["cy"], v["taille"], t
            p.v = v
            pistes[j] = p
        for j, v in enumerate(visages):
            if pistes[j] is None:
                pistes[j] = Piste(v, t)
                self.liste.append(pistes[j])
        self.liste = [p for p in self.liste if t - p.vu <= OUBLI]
        return list(zip(pistes, visages))


def juger(pistes, visages, t, reconnaitre, seuil=SEUIL, identifier=None):
    """Suit les visages et en reconnaît au plus RECOS_PAR_IMAGE (d'abord ceux qu'on ne connaît pas encore).
    reconnaitre(visage) → score (0 à 1) ou None. identifier(visage) → numéro du pote ou None, appelé juste
    après reconnaitre pour un visage qui n'est pas Hedi (il reprend l'empreinte qu'on vient de calculer).
    Renvoie [(piste, visage)]."""
    paires = pistes.suivre(visages, t)
    a_faire = sorted((pv for pv in paires if pv[0].a_verifier(t)),
                     key=lambda pv: (pv[0].nom is not None, pv[0].reco_at or 0.0))
    n = 0
    for p, v in a_faire:
        if n >= RECOS_PAR_IMAGE:
            break
        if v["taille"] < TAILLE_MIN:
            p.reco_at = t                          # trop loin : on ne le juge pas
            continue
        try:
            score = reconnaitre(v)
        except Exception:
            score = None
        p.noter(score, seuil, t)
        if identifier is not None and score is not None and p.nom != "hedi":
            try:
                p.pote = identifier(v)
            except Exception:
                p.pote = None
        elif p.nom == "hedi":
            p.pote = None
        n += 1
    return paires


def potes_vus(pistes):
    """Les numéros des potes devant la caméra en ce moment (pistes suivies), triés."""
    return sorted({p.pote for p in pistes.liste if p.pote and p.nom == "inconnu"})


def inconnus(pistes, t):
    """Les pistes des visages inconnus qui ne sont pas des potes, vus à l'instant et assez près."""
    return [p for p in pistes.liste if p.nom == "inconnu" and not p.pote and t - p.vu <= 0.3
            and p.taille >= TAILLE_MIN]


def choisir(pistes, visages, t, reconnaitre=None, seuil=SEUIL, identifier=None):
    """Le visage de Hedi parmi ceux de l'image (ou None), et combien d'autres visages il y a.
    Sans reconnaissance (reconnaitre None) : comme avant, le plus grand visage est Hedi."""
    if reconnaitre is None:
        pistes.suivre(visages, t)
        if not visages:
            return None, 0
        grand = max(visages, key=lambda v: v["taille"])
        return grand, sum(1 for v in visages if v is not grand and v["taille"] >= TAILLE_MIN)
    paires = juger(pistes, visages, t, reconnaitre, seuil, identifier)
    hedis = [(p, v) for p, v in paires if p.nom == "hedi"]
    hedi = max(hedis, key=lambda pv: pv[0].score or 0.0)[1] if hedis else None
    autres = sum(1 for p, _ in paires if p.nom == "inconnu") + max(0, len(hedis) - 1)
    return hedi, autres


# ── Empreintes (numpy) ───────────────────────────────────────────────────────

def normer(v):
    """Une empreinte ramenée à une longueur de 1 (128 nombres)."""
    import numpy as np
    v = np.asarray(v, np.float32).reshape(-1)
    return v / (float(np.linalg.norm(v)) + 1e-9)


def charger(fichier=FICHIER):
    """Les empreintes enregistrées (tableau N x 128, chacune de longueur 1), ou None."""
    import numpy as np
    try:
        e = np.load(fichier, allow_pickle=False)
    except Exception:
        return None
    if e.ndim != 2 or e.shape[1] != 128 or not len(e) or not np.isfinite(e).all():
        return None
    return (e / (np.linalg.norm(e, axis=1, keepdims=True) + 1e-9)).astype(np.float32)


def ajouter(nouvelles, fichier=FICHIER, reset=False):
    """Ajoute des empreintes à celles déjà là (ou repart de zéro). Garde les MAX_EMPREINTES plus récentes.
    Écrit dans un fichier à côté puis le met à la place (jamais de fichier à moitié écrit). Renvoie le total."""
    import numpy as np
    fichier = Path(fichier)
    nouvelles = np.stack([normer(v) for v in nouvelles])
    avant = None if reset else charger(fichier)
    tout = nouvelles if avant is None else np.concatenate([avant, nouvelles])
    tout = tout[-MAX_EMPREINTES:].astype(np.float32)
    fichier.parent.mkdir(parents=True, exist_ok=True)
    tmp = fichier.with_name(fichier.stem + ".tmp.npy")
    np.save(tmp, tout)
    os.replace(tmp, fichier)
    return len(tout)


def meilleur(empreintes, v):
    """Le score d'une empreinte : sa ressemblance avec la plus proche des tiennes (0 à 1)."""
    import numpy as np
    return float(np.max(empreintes @ np.asarray(v, np.float32)))


class Potes:
    """Les empreintes des potes retenus (vue/potes/<numéro>.npy), relues quand le dossier change."""

    def __init__(self, dossier=DOSSIER_POTES):
        self.dossier = Path(dossier)
        self.vu_at, self.signature, self.liste = None, None, {}

    def relire(self, t=None):
        t = time.monotonic() if t is None else t
        if self.vu_at is not None and t - self.vu_at < RELIRE:
            return
        self.vu_at = t
        try:
            fichiers = sorted((f.stem, f.stat().st_mtime) for f in self.dossier.glob("*.npy")
                              if f.stem.isdigit())
        except OSError:
            fichiers = []
        if fichiers == self.signature:
            return
        self.signature = fichiers
        self.liste = {}
        for nom, _ in fichiers:
            e = charger(self.dossier / f"{nom}.npy")
            if e is not None:
                self.liste[nom] = e

    def qui(self, empreinte, seuil=SEUIL_POTE):
        """Le numéro du pote le plus ressemblant (au-dessus du seuil), ou None."""
        if empreinte is None or not self.liste:
            return None
        scores = [(meilleur(e, empreinte), nom) for nom, e in self.liste.items()]
        score, nom = max(scores)
        return nom if score >= seuil else None


class Retenue:
    """Retenir un nouveau pote (consigne « retenir » du serveur) : 10 empreintes du seul visage inconnu,
    espacées, en RETENUE_S au plus. fini() : (empreintes, None) ou (None, raison)."""

    def __init__(self, numero, t):
        self.numero, self.debut, self.dernier, self.empreintes, self.raison = str(numero), t, None, [], None

    def voir(self, pistes, t, empreinte_de):
        """Une image : s'il y a un seul inconnu, prend son empreinte (empreinte_de(piste) → 128 nombres)."""
        if len(self.empreintes) >= IMAGES:
            return
        seuls = inconnus(pistes, t)
        if len(seuls) != 1:
            if len(seuls) > 1:
                self.raison = "plusieurs visages inconnus"
            return
        if self.dernier is not None and t - self.dernier < RETENUE_ECART:
            return
        e = empreinte_de(seuls[0])
        if e is not None:
            self.empreintes.append(e)
            self.dernier = t

    def fini(self, t):
        if len(self.empreintes) >= IMAGES:
            return self.empreintes, None
        if t - self.debut >= RETENUE_S:
            return None, (self.raison or "pas assez bien vu") + f" ({len(self.empreintes)} images)"
        return None, None


class Reconnaissance:
    """Le modèle SFace et ton visage enregistré. pret() dit si on peut reconnaître ; raison dit pourquoi
    (une phrase pour la console). Le fichier du visage est relu s'il change (enregistré launcher ouvert)."""

    def __init__(self, modele=MODELE, fichier=FICHIER):
        self.modele, self.fichier = Path(modele), Path(fichier)
        self.sf = None
        self.empreintes = None
        self.mtime = None
        self.vu_at = None
        self.erreurs = 0
        self.panne = ""
        self.raison = "éteinte : pas encore regardé"
        self.derniere = None       # l'empreinte du dernier visage jugé (pour les potes, sans la recalculer)

    def pret(self, t=None):
        t = time.monotonic() if t is None else t
        if self.erreurs >= PANNE:
            self.raison = f"éteinte : SFace plante ({self.panne}) · relance le launcher"[:200]
            return False
        if self.vu_at is not None and t - self.vu_at < RELIRE:
            return self.sf is not None and self.empreintes is not None
        self.vu_at = t
        if self.sf is None:
            if not self.modele.is_file():
                self.raison = "éteinte : modèle absent · py -3.12 ia_setup.py vue"
                return False
            try:
                import cv2
                self.sf = cv2.FaceRecognizerSF.create(str(self.modele), "")
            except Exception as e:
                self.raison = f"éteinte : OpenCV ne charge pas le modèle ({type(e).__name__})"
                return False
        try:
            mtime = self.fichier.stat().st_mtime
        except OSError:
            self.empreintes, self.mtime = None, None
            self.raison = "éteinte : ton visage n'est pas enregistré · .phospho-ia/Scripts/python.exe vue_visage.py"
            return False
        if mtime != self.mtime:
            self.mtime = mtime
            self.empreintes = charger(self.fichier)
        if self.empreintes is None:
            self.raison = "éteinte : fichier du visage illisible · .phospho-ia/Scripts/python.exe vue_visage.py --reset"
            return False
        n = len(self.empreintes)
        self.raison = f"prête ({n} image{'s' if n > 1 else ''} de ton visage)"
        return True

    def empreinte(self, image, points):
        """image : tableau RGB (hauteur, largeur, 3). L'empreinte du visage, ou None."""
        import numpy as np
        h, w = image.shape[:2]
        rang = ligne(points, w, h)
        if rang is None:
            return None
        if not image.flags.writeable:              # image lue d'un tampon : certaines versions d'OpenCV la refusent
            image = image.copy()
        crop = self.sf.alignCrop(image, np.array([rang], np.float32))
        return normer(self.sf.feature(np.ascontiguousarray(crop[:, :, ::-1])))   # SFace attend du BGR

    def score(self, image, points):
        """Ta ressemblance avec ce visage (0 à 1), ou None. Compte les erreurs de suite (PANNE)."""
        try:
            e = self.empreinte(image, points)
        except Exception as exc:
            self.erreurs += 1
            self.panne = f"{type(exc).__name__} : {exc}"[:120]
            return None
        self.erreurs = 0
        self.derniere = e
        if e is None or self.empreintes is None:
            return None
        return meilleur(self.empreintes, e)


def _sha256(chemin):
    calcul = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            calcul.update(bloc)
    return calcul.hexdigest()


def telecharger_modele(dire=print):
    """Télécharge SFace (39 Mo) dans .phospho-ia/models, vérifié (taille et SHA-256). Appelé par ia_setup.py vue."""
    if MODELE.is_file() and MODELE.stat().st_size == MODELE_TAILLE:
        return MODELE
    MODELE.parent.mkdir(parents=True, exist_ok=True)
    tmp = MODELE.with_name(MODELE.name + ".part")
    for adresse in MODELE_ADRESSES:
        dire(f"Modèle de reconnaissance (39 Mo) depuis {adresse.split('/')[2]}…")
        try:
            urllib.request.urlretrieve(adresse, tmp)
        except OSError as e:
            dire(f"  raté ({e})")
            continue
        if tmp.stat().st_size == MODELE_TAILLE and _sha256(tmp) == MODELE_SHA256:
            os.replace(tmp, MODELE)
            dire("  téléchargé et vérifié.")
            return MODELE
        dire("  fichier abîmé, j'essaie l'autre adresse.")
    tmp.unlink(missing_ok=True)
    raise RuntimeError("modèle de reconnaissance pas téléchargé : vérifie la connexion, puis relance "
                       "py -3.12 ia_setup.py vue")


# ── Enregistrer ton visage, et l'essai en direct (une fenêtre) ───────────────

# Couleurs d'OpenCV (bleu, vert, rouge). Pas d'accents sur l'image : la police d'OpenCV ne les a pas.
VERT, ROUGE, JAUNE, BLANC, GRIS = (80, 200, 80), (60, 60, 230), (0, 210, 255), (255, 255, 255), (35, 35, 35)
FENETRE = "Phospho te reconnait"
CAMERA_PRISE = ("La caméra ne donne rien. Si le regard de Phospho est allumé, appuie sur O pour l'éteindre "
                "(la caméra ne sert qu'à un programme à la fois), puis relance.")


def _seuil():
    try:
        import phospho_vue
        return float(phospho_vue.reglages()["seuil"])
    except Exception:
        return SEUIL


def _lire(flux, np):
    """Une image RGB ; None après 5 s sans rien (caméra prise par le regard de Phospho ?)."""
    fin = time.monotonic() + 5
    while time.monotonic() < fin:
        octets = flux.image()
        if octets is not None:
            return np.frombuffer(octets, np.uint8).reshape(flux.h, flux.l, 3)
        time.sleep(0.5)
    return None


def _cadre(cv2, img, v, couleur, texte=None):
    """Le cadre d'un visage sur l'image affichée (en miroir, plus naturel)."""
    h, w = img.shape[:2]
    xs = [p[0] for p in v["points"]]
    ys = [p[1] for p in v["points"]]
    x0, x1 = int((1 - max(xs)) * w), int((1 - min(xs)) * w)
    y0, y1 = int(min(ys) * h), int(max(ys) * h)
    cv2.rectangle(img, (x0, y0), (x1, y1), couleur, 2)
    if texte:
        (lt, ht), _ = cv2.getTextSize(texte, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)
        bas = max(y0, ht + 12)
        cv2.rectangle(img, (x0, bas - ht - 12), (x0 + lt + 10, bas), couleur, -1)
        cv2.putText(img, texte, (x0 + 5, bas - 7), cv2.FONT_HERSHEY_SIMPLEX, 0.7, BLANC, 2, cv2.LINE_AA)


def _montrer(cv2, img, texte):
    """Affiche l'image avec un bandeau en bas. Renvoie True s'il faut quitter (Q, Échap, fenêtre fermée)."""
    h, w = img.shape[:2]
    cv2.rectangle(img, (0, h - 34), (w, h), GRIS, -1)
    cv2.putText(img, texte, (10, h - 11), cv2.FONT_HERSHEY_SIMPLEX, 0.6, BLANC, 1, cv2.LINE_AA)
    cv2.imshow(FENETRE, img)
    touche = cv2.waitKey(1) & 0xFF
    return touche in (27, ord("q"), ord("Q")) or cv2.getWindowProperty(FENETRE, cv2.WND_PROP_VISIBLE) < 1


def _enregistrer(cv2, np, flux, analyser, reco, reset, n=IMAGES):
    print(f"\nEnregistrement : {n} images de ton visage.")
    print("Mets-toi à ta place habituelle, seul devant la caméra, et bouge un peu la tête.")
    empreintes, vu_depuis, derniere = [], None, 0.0
    while len(empreintes) < n:
        image = _lire(flux, np)
        if image is None:
            print(CAMERA_PRISE)
            return None
        t = time.monotonic()
        visages = [v for v in analyser(image) if v["taille"] >= TAILLE_MIN]
        aff = cv2.flip(cv2.cvtColor(image, cv2.COLOR_RGB2BGR), 1)
        if len(visages) == 1:
            v = visages[0]
            vu_depuis = vu_depuis or t
            if t - vu_depuis > 1.0 and t - derniere > 0.5 and v["mesure"]["yeux"] > 0.5:
                e = reco.empreinte(image, v["points"])
                if e is not None:
                    empreintes.append(e)
                    derniere = t
            _cadre(cv2, aff, v, JAUNE)
            texte = f"Enregistrement : {len(empreintes)}/{n}   (bouge un peu la tete)"
        else:
            vu_depuis = None
            for v in visages:
                _cadre(cv2, aff, v, ROUGE)
            texte = "Plusieurs visages : reste seul devant la camera" if visages else \
                "Je ne te vois pas : mets-toi face a la camera"
        if _montrer(cv2, aff, texte):
            print("Arrêté : rien n'a été enregistré.")
            return None
    total = ajouter(empreintes, reco.fichier, reset)
    print(f"Visage enregistré : {n} images de plus, {total} en tout (vue/mon_visage.npy).")
    return total


def _tester(cv2, np, flux, analyser, reco, seuil):
    print(f"\nEssai en direct (seuil {seuil:g}) : cadre vert = toi, rouge = inconnu, gris = trop loin.")
    print("Clique sur la fenêtre, puis Q ou Échap pour quitter.")
    images = toi = 0
    scores = []
    while True:
        image = _lire(flux, np)
        if image is None:
            print(CAMERA_PRISE)
            break
        visages = analyser(image)
        aff = cv2.flip(cv2.cvtColor(image, cv2.COLOR_RGB2BGR), 1)
        for v in visages:
            if v["taille"] < TAILLE_MIN:
                _cadre(cv2, aff, v, GRIS, "trop loin")
                continue
            s = reco.score(image, v["points"])
            if s is None:
                _cadre(cv2, aff, v, JAUNE, "?")
                continue
            _cadre(cv2, aff, v, VERT if s >= seuil else ROUGE, f"{'Hedi' if s >= seuil else 'Inconnu'}  {s:.2f}")
            if len(visages) == 1:
                images += 1
                toi += s >= seuil
                scores.append(s)
        texte = f"Reconnu sur {100 * toi / images:.0f} % des images" if images else "Aucun visage pour l'instant"
        if _montrer(cv2, aff, texte + "   |   Q : quitter"):
            break
    if images:
        pct = 100 * toi / images
        print(f"\nReconnu sur {pct:.0f} % des images ({toi} sur {images}).")
        print(f"Score moyen {np.mean(scores):.2f}, le plus bas {min(scores):.2f} (toi à partir de {seuil:g}).")
        if pct < 90:
            print("Pas assez sûr avec cette lumière : relance sans --test pour ajouter des images, ici et maintenant.")


def main(argv=None):
    for sortie in (sys.stdout, sys.stderr):
        try:
            sortie.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
        except Exception:
            pass
    parseur = argparse.ArgumentParser(description="Enregistrer ton visage pour Phospho, puis l'essai en direct.")
    parseur.add_argument("--reset", action="store_true", help="oublier les images d'avant")
    parseur.add_argument("--test", action="store_true", help="seulement l'essai en direct")
    parseur.add_argument("--camera", default=None, help="un bout du nom de la caméra (défaut : celui de phospho_vue.json)")
    args = parseur.parse_args(argv)
    sys.path.insert(0, str(ROOT))
    import vue_worker as w
    try:
        import cv2
        import numpy as np
    except ImportError:
        print("Lance ce script avec le Python de l'atelier : .phospho-ia/Scripts/python.exe vue_visage.py")
        return 1
    reco = Reconnaissance()
    reco.pret()
    if reco.sf is None:
        print("Reconnaissance " + reco.raison)
        return 1
    if args.test and reco.empreintes is None:
        print("Ton visage n'est pas encore enregistré : lance d'abord sans --test.")
        return 1
    nom = args.camera
    if not nom:
        try:
            import phospho_vue
            nom = str(phospho_vue.reglages()["camera"])
        except Exception:
            nom = "4K"
    camera = w.trouver_camera(nom)
    if not camera:
        print(f"Caméra « {nom} » introuvable (python3 list_cameras.py donne les noms).")
        return 1
    if not w.MODELE_VISAGE.is_file():
        print("Modèle du visage de MediaPipe absent : py -3.12 ia_setup.py vue")
        return 1
    print("Chargement de MediaPipe…")
    analyser = w.detecteur()
    flux = w.Flux(camera, GL, GH)
    try:
        cv2.namedWindow(FENETRE, cv2.WINDOW_AUTOSIZE)
    except cv2.error:
        print("OpenCV ne peut pas ouvrir de fenêtre dans l'atelier.")
        return 1
    try:
        if not args.test:
            if _enregistrer(cv2, np, flux, analyser, reco, args.reset) is None:
                return 1
            reco.vu_at = None
            reco.pret()
            print("Ajoute aussi des images le soir, sous tes lampes : la même commande, sans --reset.")
        _tester(cv2, np, flux, analyser, reco, _seuil())
    finally:
        flux.fermer()
        cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())
