"""Le ménage : Phospho regarde l'appart avec la caméra du salon, toutes les 3 heures, et le dit à sa façon.

Comment il regarde :
  1. une photo avec la caméra UGREEN 2K (ffmpeg : celui du PATH, sinon celui de l'atelier IA, voir list_cameras.py) ;
  2. la photo est recalée sur la photo de l'appart rangé (cameras_test/reference.jpg). La webcam peut bouger un
     peu : on retrouve les mêmes repères dans les deux images (OpenCV) et on remet la photo dans le même cadre ;
  3. pour chaque zone dessinée par Hedi (menage_zones.json, outil : python3 menage_zones.py), le modèle de vision
     local (Ollama, qwen3-vl) voit la zone rangée puis la zone maintenant, et liste ce qui a été ajouté.
Tout reste sur le PC : rien ne part sur internet, aucun token.

Quand : toutes les 3 heures (choix de Hedi), seulement si
  - Valorant est fermé, même dans les menus : il prend la carte graphique (un relevé passe de 15 s à 10 min) ;
  - la carte graphique a de la place et n'est pas déjà très occupée ;
  - la caméra répond et la pièce est éclairée.
Sinon on réessaie un peu plus tard. Le modèle est libéré juste après le relevé, pour rendre sa mémoire.

Ce que ça donne :
  - un niveau de 0 (rangé) à 3 (gros bazar), selon le nombre d'objets ajoutés (niveau()) ;
  - Phospho le dit dans sa bulle, au calme (phospho_memory), avec des phrases écrites à l'avance
    (phospho_menage.toml) : quand ça empire, puis une fois par jour si ça dure (le ton monte), il remarque quand
    ça va mieux et il félicite quand c'est rangé (LED en or après un gros bazar) ;
  - sa chambre suit, en léger (choix de Hedi) : quelques objets qui traînent chez lui aussi
    (phospho_chambre, clé "bazar" ; ui/chambre/bazar.js).

Remise à zéro (caméra déplacée, meubles bougés) : python3 menage_zones.py, « Nouvelle photo » de l'appart rangé,
ajuster les zones, « Enregistrer » : la photo devient la nouvelle référence.
Console du launcher : un encadré MÉNAGE (launcher_console.py) avec le dernier relevé, ce qui a été vu, le prochain
relevé (ou pourquoi il attend) et la dernière phrase de Phospho. Lignes [MENAGE], [MENAGE DETAIL], [MENAGE PROCHAIN],
[MENAGE DIT] (étiquettes sans accent : la console ne lit que l'ASCII).
Essai : python3 menage.py (un relevé tout de suite), python3 menage.py --etat (les derniers relevés), dans un encadré.
À la demande (14 décembre) : « Phospho, c'est rangé ? » (question menage_regarder de phospho_reponses.toml) lance
demande() : un relevé tout de suite, puis la réponse dans sa bulle et à voix haute, avec son ton (DEMANDE_HUMEURS,
phrases demande_* de phospho_menage.toml). Mêmes conditions qu'un relevé normal (Valorant fermé, carte libre...).
Réglages (11 décembre), dans la page de réglages du dashboard (touche U), gardés dans menage_reglages.json (hors git) :
  actif   false : plus de photo du salon, Phospho n'en parle plus, sa chambre redevient rangée ;
  heures  un relevé toutes les N heures, de 1 à 12 (3 de base) ;
  camera  un bout du nom de la caméra du salon (« 2K »).
Relus tout seuls quand le fichier change (reglages()) : pas besoin de relancer.
Données (hors git) : menage.json, et la dernière photo dans cameras_test/. Test : python3 -m unittest test_menage
"""
import base64
import io
import json
import os
import random
import subprocess
import sys
import threading
import time
import tomllib
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

import list_cameras

ROOT = Path(__file__).resolve().parent
FILE = ROOT / "menage.json"
REGLAGES = ROOT / "menage_reglages.json"           # la page de réglages (touche U) : actif, heures, caméra
PHRASES = ROOT / "phospho_menage.toml"
ZONES_FICHIER = ROOT / "menage_zones.json"
DOSSIER = Path(list_cameras.DOSSIER)
REFERENCE_PHOTO = DOSSIER / "reference.jpg"       # l'appart rangé : les zones sont dessinées dessus
DERNIERE_PHOTO = DOSSIER / "menage_dernier.jpg"   # la photo du dernier relevé (écrasée à chaque fois)

MODELE = "qwen3-vl:30b-a3b-instruct"   # depuis la 4090 (13 décembre) ; avant : qwen3-vl:8b-instruct
OLLAMA = "http://127.0.0.1:11434"
CAMERA = "2K"                   # un bout du nom de la caméra du salon

INTERVALLE = 3 * 3600           # un relevé toutes les 3 heures (choix de Hedi)
PREMIER = 10 * 60               # au démarrage : pas de relevé avant 10 min
HEURES = (1, 12)                # bornes du réglage « un relevé toutes les N heures »
REESSAI = 15 * 60               # Valorant ouvert, carte graphique pleine : on réessaie dans 15 min
REESSAI_LONG = 60 * 60          # pièce dans le noir, caméra occupée, photo pas recalée : dans 1 h
VRAM_LIBRE = 14000              # Mo libres qu'il faut sur la carte graphique. Le modèle en prend 19 Go, mais le reste
                                # du PC en garde 6 à 7 (Whisper, la voix Kyutai, Chrome, Discord : 17,4 Go libres le
                                # 14 décembre). Ollama met alors quelques couches sur le processeur : le 30b ne fait
                                # travailler que 3 milliards de paramètres à la fois, ça reste rapide.
COUCHES = 48                    # couches du modèle (Qwen3 30B-A3B)
MO_PAR_COUCHE = 400             # Mo à peu près par couche sur la carte (19 Go / 48)
MARGE_CARTE = 2500              # Mo gardés pour la mémoire de travail, la lecture des images et le reste du PC
VRAM_IMAGE = 1500               # Mo libres qu'il faut quand le modèle est déjà chargé (pour lire les images)
CONTEXTE = 8192                 # mémoire de travail du modèle (Ollama en donne 32 768 : 8 Go de plus sur la carte)
GPU_OCCUPE = 75                 # % d'utilisation de la carte au-delà duquel on attend
SOMBRE = 40                     # luminosité moyenne (0 à 255) en dessous de laquelle la pièce est trop sombre
RATES_CAMERA = 3                # relevés de suite pas recalés : la caméra a bougé, Phospho le dit
GARDER = 400                    # relevés gardés dans menage.json (50 jours)
FRAIS = 12 * 3600               # un relevé plus vieux ne sert plus à parler du présent
CHAMBRE_OUBLI = 48 * 3600       # sans relevé depuis 2 jours, sa chambre redevient rangée
DEBUT_JOUR = 6                  # sa journée commence à 6 h (comme son dressing)
VALORANT_EXE = "valorant-win64-shipping.exe"
TYPES = ["canettes", "bouteilles", "vetements", "dechets", "vaisselle", "papiers"]

# Niveau selon le nombre d'objets ajoutés : 1-2 → 1, 3-5 → 2, 6 et plus → 3.
SEUILS = ((6, 3), (3, 2), (1, 1))
NOMS_NIVEAU = {0: "rangé", 1: "un peu de bazar", 2: "bazar", 3: "gros bazar"}
# L'humeur de sa bulle pour chaque cas (la page en fait une tête : clin d'œil, fatigué, content...)
# Le ton de sa voix (Kyutai) quand il le dit à voix haute (phospho_memory.menage, seulement si rien ne joue)
VOIX = {"leger": "calme", "bazar": "calme", "gros": "agace", "mieux": "excite", "ca_dure": "agace", "boude": "agace",
        "range": "excite", "range_gros": "excite", "camera": "calme"}
_dernier = {"cas": None}         # le cas de la dernière phrase de parler() (voix_du_dernier)
HUMEURS = {"leger": "taquin", "bazar": "taquin", "gros": "fatigue", "mieux": "encourage", "ca_dure": "fatigue",
           "boude": "fatigue", "range": "content", "range_gros": "content", "camera": "fatigue"}
# « {ou} » dans les phrases : où ça traîne, avec le bon petit mot. Les autres zones : « côté <nom> ».
OU = {"table basse": "sur la table basse", "canapé": "sur le canapé", "canape": "sur le canapé", "sol": "par terre",
      "chaise": "sur la chaise", "bureau": "sur le bureau", "fond": "au fond", "étagère": "sur l'étagère",
      "etagere": "sur l'étagère", "lit": "sur le lit", "meuble": "sur le meuble"}

CONSIGNE_COMPARE = (
    "Here are two photos of the same zone of a small apartment: {zone}. "
    "The first photo was taken when the place was tidy. The second photo was taken now, "
    "from the same point of view. "
    "Gray areas are masked or outside the picture: ignore them. "
    "Ignore people and what they wear, the microphone arm (a long dark metal arm with springs "
    "and a cable, it moves often), chairs or furniture that only moved, "
    "and changes of light, color or sharpness. "
    "List the objects that are in the second photo but NOT in the first one: "
    "things that were added and lie around. "
    "Do not list objects that are in both photos, even if they moved a little. "
    "Group identical objects in ONE entry with their number. Never write the same entry twice. "
    "For each entry: what it is (in French, 2 to 4 words), how many, its type. "
    "If nothing was added, return an empty list."
)

# Le modèle décrit d'abord l'objet (« quoi »), puis le range : décrire l'aide à regarder.
# Les limites l'empêchent de répéter le même objet sans fin.
SCHEMA = {
    "type": "object",
    "properties": {"objets": {
        "type": "array", "maxItems": 12,
        "items": {
            "type": "object",
            "properties": {
                "quoi": {"type": "string", "maxLength": 40},
                "nombre": {"type": "integer", "minimum": 1, "maximum": 15},
                "type": {"type": "string", "enum": TYPES},
            },
            "required": ["quoi", "nombre", "type"],
        },
    }},
    "required": ["objets"],
}

_lock = threading.Lock()
_started = False
_occupe = threading.Lock()      # un seul relevé à la fois (la boucle, ou Hedi qui demande)


# ── Données ─────────────────────────────────────────────────────────────────

_cache = {"cle": None, "data": None}


def lire():
    """menage.json, relu seulement s'il a changé (phospho_memory le consulte souvent)."""
    try:
        cle = (str(FILE), FILE.stat().st_mtime_ns)
    except OSError:
        cle = None
    if cle is None or cle != _cache["cle"]:
        try:
            data = json.loads(FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        _cache.update(cle=cle, data=data if isinstance(data, dict) else {})
    data = json.loads(json.dumps(_cache["data"]))          # une copie : on peut la modifier sans toucher au cache
    if not isinstance(data.get("releves"), list):
        data["releves"] = []
    return data


def ecrire(data):
    tmp = FILE.with_name(FILE.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, FILE)


# ── Réglages (la page de réglages du dashboard, touche U) ───────────────────

REGLAGES_DEFAUT = {"actif": True, "heures": INTERVALLE // 3600, "camera": CAMERA}
_reglages = {"cle": None, "data": dict(REGLAGES_DEFAUT)}
_boucle_etat = {"prochain": None, "raison": None}


def reglages():
    """menage_reglages.json complété par REGLAGES_DEFAUT, relu seulement s'il a changé.
    Une valeur absente ou fausse garde celle de base ; heures est ramené entre 1 et 12."""
    try:
        cle = (str(REGLAGES), REGLAGES.stat().st_mtime_ns)
    except OSError:
        return dict(REGLAGES_DEFAUT)                   # pas de fichier : les valeurs de base
    if cle != _reglages["cle"]:
        try:
            data = json.loads(REGLAGES.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            data = {}
        cfg = dict(REGLAGES_DEFAUT)
        if isinstance(data, dict):
            if isinstance(data.get("actif"), bool):
                cfg["actif"] = data["actif"]
            h = data.get("heures")
            if isinstance(h, (int, float)) and not isinstance(h, bool) and h == h:
                cfg["heures"] = max(HEURES[0], min(HEURES[1], h))
            c = data.get("camera")
            if isinstance(c, str) and c.strip():
                cfg["camera"] = c.strip()[:40]
        _reglages.update(cle=cle, data=cfg)
    return dict(_reglages["data"])


def intervalle():
    """Secondes entre deux relevés (réglage « heures »)."""
    return int(round(reglages()["heures"] * 3600))


def boucle_etat():
    """Pour la page de réglages : {"prochain": heure du prochain relevé (None si coupé), "raison": pourquoi il attend}."""
    return dict(_boucle_etat)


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
            print(f"[WARN] Ménage : {PHRASES.name} illisible : {exc}", flush=True)
        _phrases["mtime"] = mtime
    return _phrases["data"]


def dire(cas, rng=random, **valeurs):
    choix = phrases().get(cas) or [""]
    texte = rng.choice(choix if isinstance(choix, list) else [choix])
    try:
        return texte.format(**valeurs)
    except (KeyError, IndexError, ValueError):
        return texte


def ou(zone):
    """« sur la table basse », « par terre »... : où ça traîne, dit comme Phospho le dirait."""
    return OU.get(" ".join(str(zone).split()).lower(), f"côté {zone}")


def _objets(n):
    return f"{n} objet" + ("s" if n > 1 else "")


def _jours(n):
    return "un jour" if n <= 1 else f"{n} jours"


# ── Zones et images ─────────────────────────────────────────────────────────

def charger_zones():
    """[(nom, description pour le modèle, points)] dessinées par Hedi (menage_zones.json), ou [] s'il n'y en a pas."""
    try:
        data = json.loads(ZONES_FICHIER.read_text(encoding="utf-8"))
        zones = []
        for z in data["zones"]:
            if len(z.get("points", [])) < 3:
                continue
            description = f"the zone called « {z['nom']} » in French"
            if z.get("precision"):
                description += f" (note from the owner, in French: {z['precision']})"
            zones.append((z["nom"], description, [tuple(p) for p in z["points"]]))
        return zones
    except (OSError, ValueError, KeyError, TypeError):
        return []


def masque_zone(taille, points):
    """Masque (tableau de booléens) du polygone de la zone."""
    import numpy as np
    from PIL import Image, ImageDraw
    w, h = taille
    m = Image.new("L", taille, 0)
    ImageDraw.Draw(m).polygon([(x * w, y * h) for x, y in points], fill=255)
    return np.array(m) > 0


def decouper(image, points, largeur=896):
    """Le morceau de la photo qui contient la zone, le reste en gris."""
    from PIL import Image, ImageDraw
    w, h = image.size
    pts = [(x * w, y * h) for x, y in points]
    masque = Image.new("L", image.size, 0)
    ImageDraw.Draw(masque).polygon(pts, fill=255)
    gris = Image.new("RGB", image.size, (128, 128, 128))
    morceau = Image.composite(image, gris, masque)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    morceau = morceau.crop((int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))))
    if morceau.width > largeur:
        morceau = morceau.resize((largeur, round(morceau.height * largeur / morceau.width)))
    return morceau


def recaler(image, reference):
    """Recale la photo sur la référence : la webcam peut bouger un peu.

    Cherche les mêmes repères dans les deux images (SIFT, sinon ORB), garde ceux
    qui sont d'accord entre eux (RANSAC) et en déduit la déformation qui ramène la
    photo dans le cadre de la référence. Les zones dessinées sur la référence
    tombent alors au bon endroit. Ce qui sort du cadre devient gris.
    Renvoie (photo recalée ou telle quelle, masque des pixels valides ou None, message).
    """
    try:
        import cv2
        import numpy as np
    except ImportError:
        return image, None, "pas recalée : il manque opencv (python3 -m pip install opencv-python)"
    from PIL import Image
    ref = np.array(reference.convert("L"))
    cur = np.array(image.convert("L"))
    h, w = ref.shape
    s = min(1.0, 1280 / w)                       # repères cherchés en 1280 px : assez précis, rapide

    def prep(a):
        a = cv2.resize(a, (round(a.shape[1] * s), round(a.shape[0] * s)), interpolation=cv2.INTER_AREA)
        return cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(a)   # moins sensible à la lumière

    a, b = prep(ref), prep(cur)
    if hasattr(cv2, "SIFT_create"):
        outil, norme = cv2.SIFT_create(nfeatures=4000), cv2.NORM_L2
    else:
        outil, norme = cv2.ORB_create(nfeatures=4000), cv2.NORM_HAMMING
    ka, da = outil.detectAndCompute(a, None)
    kb, db = outil.detectAndCompute(b, None)
    if da is None or db is None or len(ka) < 30 or len(kb) < 30:
        return image, None, "pas recalée : pas assez de repères dans l'image"
    paires = cv2.BFMatcher(norme).knnMatch(db, da, k=2)
    bons = [p[0] for p in paires if len(p) == 2 and p[0].distance < 0.75 * p[1].distance]
    if len(bons) < 25:
        return image, None, f"pas recalée : seulement {len(bons)} repères communs"
    src = np.float32([kb[m.queryIdx].pt for m in bons]) / s
    dst = np.float32([ka[m.trainIdx].pt for m in bons]) / s
    H, garde = cv2.findHomography(src, dst, cv2.RANSAC, 3.0 / s)
    if H is None or int(garde.sum()) < 20:
        return image, None, "pas recalée : les repères ne sont pas d'accord entre eux"
    coins = np.float32([[0, 0], [w, 0], [w, h], [0, h]]).reshape(-1, 1, 2)
    ecart = float(np.abs(cv2.perspectiveTransform(coins, H) - coins).max()) / w
    if ecart > 0.35:
        return image, None, f"pas recalée : la caméra a trop bougé ({ecart:.0%}), refais la référence"
    photo = cv2.warpPerspective(np.array(image.convert("RGB")), H, (w, h),
                                borderMode=cv2.BORDER_CONSTANT, borderValue=(128, 128, 128))
    valide = cv2.warpPerspective(np.full(cur.shape, 255, np.uint8), H, (w, h))
    centre = cv2.perspectiveTransform(np.float32([[[w / 2, h / 2]]]), H)[0, 0] - (w / 2, h / 2)
    return (Image.fromarray(photo), Image.fromarray(valide),
            f"recalée : décalage de {float(np.hypot(*centre)):.0f} px, {int(garde.sum())} repères")


def changement(reference, photo, valide, points):
    """Part de la zone qui a changé entre la référence et la photo recalée (0 à 1), ou None.

    Chaque image est ramenée à la même luminosité moyenne dans la zone, pour
    que la lumière du jour ou des lampes compte moins qu'un objet posé.
    """
    try:
        import cv2
        import numpy as np
    except ImportError:
        return None
    if photo.size != reference.size:              # photo pas recalée, d'une autre taille
        return None
    zone = masque_zone(reference.size, points)
    if valide is not None:
        zone &= np.array(valide) > 200
    if zone.sum() < 100:
        return None
    a = cv2.GaussianBlur(np.array(reference.convert("L"), np.float32), (0, 0), 3)
    b = cv2.GaussianBlur(np.array(photo.convert("L"), np.float32), (0, 0), 3)
    za, zb = a[zone], b[zone]
    za = (za - za.mean()) / (za.std() + 1e-6)
    zb = (zb - zb.mean()) / (zb.std() + 1e-6)
    return float((np.abs(za - zb) > 1.0).mean())


def dedoublonner(objets):
    """Les objets du modèle, sans les entrées répétées : [{"quoi", "nombre", "type"}]."""
    propres, vus = [], set()
    for o in objets if isinstance(objets, list) else []:
        if not isinstance(o, dict):
            continue
        quoi = " ".join(str(o.get("quoi", "")).split())
        cle = quoi.lower()
        if not quoi or cle in vus:                 # le modèle se répète : on ne compte qu'une fois
            continue
        vus.add(cle)
        try:
            nombre = max(1, int(o.get("nombre", 1)))
        except (TypeError, ValueError):
            nombre = 1
        propres.append({"quoi": quoi, "nombre": nombre, "type": o.get("type") if o.get("type") in TYPES else None})
    return propres


def compter(objets):
    """type -> nombre, à partir de la liste du modèle (doublons comptés une fois)."""
    compte = {t: 0 for t in TYPES}
    for o in dedoublonner(objets):
        if o["type"]:
            compte[o["type"]] += o["nombre"]
    return compte


def niveau(n):
    """0 rangé, 1 un peu (1-2 objets ajoutés), 2 bazar (3-5), 3 gros bazar (6 et plus)."""
    return next((k for seuil, k in SEUILS if n >= seuil), 0)


# ── Caméra et modèle ────────────────────────────────────────────────────────

def prendre_photo(fichier):
    """Photo de la caméra du salon, en pleine taille (on découpe les zones ensuite)."""
    camera = reglages()["camera"]
    cam = next((c for c in list_cameras.lister() if camera in c[0]), None)
    if not cam:
        raise RuntimeError(f"caméra « {camera} » introuvable")
    os.makedirs(os.path.dirname(fichier), exist_ok=True)
    r = subprocess.run(
        [list_cameras.FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
         "-f", "dshow", "-i", "video=" + cam[1],
         "-t", "2", "-update", "1", "-q:v", "2", fichier],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if r.returncode != 0 or not os.path.exists(fichier):
        raise RuntimeError("photo ratée : " + r.stderr.strip())
    return fichier


def noter(morceaux, consigne):
    """Envoie une ou plusieurs images au modèle avec la consigne. Renvoie (objets, secondes)."""
    images = []
    for morceau in morceaux:
        tampon = io.BytesIO()
        morceau.save(tampon, "JPEG", quality=90)
        images.append(base64.b64encode(tampon.getvalue()).decode())
    corps = json.dumps({
        "model": MODELE, "prompt": consigne, "images": images,
        "format": SCHEMA, "stream": False,
        "options": {"temperature": 0, "num_predict": 800, "repeat_penalty": 1.1, "num_ctx": CONTEXTE,
                    **({"num_gpu": n} if (n := couches_gpu()) is not None else {})},
    }).encode()
    req = urllib.request.Request(OLLAMA + "/api/generate", corps, {"Content-Type": "application/json"})
    debut = time.time()
    with urllib.request.urlopen(req, timeout=300) as rep:
        reponse = json.load(rep)["response"]
    try:
        return json.loads(reponse).get("objets", []), time.time() - debut
    except json.JSONDecodeError:
        raise RuntimeError("réponse coupée ou illisible : " + reponse[:300])


_couches = {"n": None}


def _carte():
    """La mémoire de la carte graphique, mesurée tout de suite (nvidia-smi) : pc_health.snapshot() n'a encore
    rien mesuré dans un programme qui vient de démarrer (menage_test.py, python3 menage.py)."""
    try:
        import pc_health
        return pc_health._gpu() or (_pc().get("gpu") or {})
    except Exception:
        return _pc().get("gpu") or {}


def nb_couches(libre_mo):
    """Combien de couches mettre sur la carte avec libre_mo Mo libres ; None si tout tient (Ollama choisit)."""
    n = int((libre_mo - MARGE_CARTE) // MO_PAR_COUCHE)
    return None if n >= COUCHES else max(0, n)


def couches_gpu():
    """Les couches du modèle à mettre sur la carte, décidées au chargement du modèle et gardées tant qu'il est
    chargé (une autre valeur le ferait recharger). Sans ça, quand le reste du PC prend 6 à 7 Go, Ollama croyait
    que tout tenait et Windows rangeait en cachette le surplus dans la mémoire du PC : 4 fois plus lent
    (14 décembre : 99 % d'utilisation, 118 W)."""
    if modele_charge() is not True:
        gpu = _carte()
        used, total = gpu.get("vram_used_mb"), gpu.get("vram_total_mb")
        _couches["n"] = nb_couches(total - used) if used is not None and total else None
        if _couches["n"] is not None:
            print(f"[MENAGE CARTE] {_couches['n']} couches sur {COUCHES} sur la carte graphique, le reste sur le processeur",
                  flush=True)
    return _couches["n"]


def modele_charge():
    """True si Ollama a déjà le modèle en mémoire, False sinon, True si on ne sait pas."""
    try:
        with urllib.request.urlopen(OLLAMA + "/api/ps", timeout=3) as rep:
            return any(m.get("name") == MODELE or m.get("model") == MODELE
                       for m in json.load(rep).get("models", []))
    except (OSError, ValueError):
        return True


def liberer():
    """Demande à Ollama de sortir le modèle de la carte graphique tout de suite."""
    try:
        corps = json.dumps({"model": MODELE, "keep_alive": 0}).encode()
        req = urllib.request.Request(OLLAMA + "/api/generate", corps, {"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=30).close()
    except (OSError, ValueError):
        pass


# ── Le relevé ───────────────────────────────────────────────────────────────

def _pc():
    """Ce que mesure pc_health (carte graphique, jeu ouvert), ou {} si on ne sait pas."""
    try:
        import pc_health
        s = pc_health.snapshot()
        return s if s.get("ok") else {}
    except Exception:
        return {}


def _valorant_ouvert():
    """True si le jeu Valorant tourne (même dans les menus), None si on ne sait pas."""
    try:
        import psutil
        return any((p.info.get("name") or "").lower() == VALORANT_EXE for p in psutil.process_iter(["name"]))
    except Exception:
        return None


def empechement(pc, valorant, charge):
    """Pourquoi ne pas faire de relevé maintenant, ou None.
    pc : pc_health.snapshot() ; valorant : True / False / None ; charge : le modèle est déjà dans la carte."""
    if valorant or (pc or {}).get("game"):
        return "Valorant est ouvert"
    gpu = (pc or {}).get("gpu") or {}
    util, used, total = gpu.get("util"), gpu.get("vram_used_mb"), gpu.get("vram_total_mb")
    if util is not None and util >= GPU_OCCUPE:
        return f"la carte graphique est occupée ({util:.0f} %)"
    if used is not None and total:
        libre = total - used
        if libre < (VRAM_IMAGE if charge else VRAM_LIBRE):
            return f"pas assez de place sur la carte graphique ({libre / 1024:.1f} Go libres)"
    return None


def releve(now=None, force=False):
    """Un relevé : photo, recalage, comparaison zone par zone.
    Renvoie {"t", "total", "niveau", "zones", "objets", "duree", "recalage"}, ou {"raison", "attente"} si on n'a
    pas pu. force : sans regarder Valorant ni la carte graphique (essai à la main)."""
    now = time.time() if now is None else now
    zones = charger_zones()
    if not zones or not REFERENCE_PHOTO.exists():
        return {"raison": "pas encore réglé (python3 menage_zones.py)", "attente": intervalle()}
    if not force:
        charge = modele_charge()
        if not charge:
            # Le cerveau local de Phospho (16 Go) garde la carte 10 min après une question : on le sort
            try:
                import phospho_llm
                if phospho_llm.liberer_local():
                    time.sleep(3)                       # le temps que pc_health voie la place rendue
            except Exception:
                pass
        raison = empechement(_pc(), _valorant_ouvert(), charge)
        if raison:
            return {"raison": raison, "attente": REESSAI}
    from PIL import Image, ImageStat
    try:
        prendre_photo(str(DERNIERE_PHOTO))
        image = Image.open(DERNIERE_PHOTO).convert("RGB")
    except Exception as exc:
        return {"raison": f"photo impossible ({exc})"[:200], "attente": REESSAI_LONG}
    if ImageStat.Stat(image.convert("L")).mean[0] < SOMBRE:
        return {"raison": "la pièce est dans le noir", "attente": REESSAI_LONG}
    rangee = Image.open(REFERENCE_PHOTO).convert("RGB")
    image, valide, message = recaler(image, rangee)
    if valide is None:
        return {"raison": message, "attente": REESSAI_LONG, "pas_recalee": True}
    debut = time.time()
    par_zone, objets = {}, {}
    try:
        for nom, description, points in zones:
            liste, _ = noter([decouper(rangee, points), decouper(image, points)],
                             CONSIGNE_COMPARE.format(zone=description))
            liste = dedoublonner(liste)
            par_zone[nom] = sum(o["nombre"] for o in liste)
            objets[nom] = [[o["quoi"], o["nombre"]] for o in liste]
    except Exception as exc:
        return {"raison": f"le modèle ne répond pas ({type(exc).__name__})", "attente": REESSAI}
    finally:
        liberer()
    total = sum(par_zone.values())
    return {"t": now, "total": total, "niveau": niveau(total), "zones": par_zone, "objets": objets,
            "duree": round(time.time() - debut), "recalage": message}


def ranger(data, r, now):
    """Range un relevé (ou un essai raté) dans les données. Renvoie data."""
    if "raison" in r:
        data["essai"] = {"t": now, "raison": r["raison"]}
        if r.get("pas_recalee"):
            data["rates"] = data.get("rates", 0) + 1
        return data
    data["essai"] = None
    data["rates"] = 0
    dit = data.get("dit") or {}
    dit.pop("camera", None)                          # la caméra voit de nouveau : il pourra le redire un jour
    data["dit"] = dit
    data["releves"].append(r)
    del data["releves"][:-GARDER]
    if r["niveau"] == 0:
        data["depuis"] = None
    elif not data.get("depuis"):
        data["depuis"] = r["t"]
    return data


# ── Ce que Phospho en dit ───────────────────────────────────────────────────

def _jour(now):
    return (datetime.fromtimestamp(now) - timedelta(hours=DEBUT_JOUR)).date().isoformat()


def _pire_zone(r):
    """(zone, premier objet) où il y a le plus d'ajouts, ou (None, None)."""
    zones = {z: n for z, n in (r.get("zones") or {}).items() if n > 0}
    if not zones:
        return None, None
    zone = max(zones, key=lambda z: (zones[z], z))
    objets = (r.get("objets") or {}).get(zone) or []
    return zone, (objets[0][0] if objets else None)


def a_dire(data, now):
    """Ce que Phospho a à dire sur le ménage maintenant : {"cas", "releve", "niveau", "valeurs"}, ou None.
    Il parle quand ça empire, une fois par jour si ça dure (bazar et plus), quand ça va mieux, quand c'est rangé.
    Un petit désordre (niveau 1) doit être vu deux relevés de suite : un objet posé deux minutes ne compte pas."""
    dit = data.get("dit") or {}
    if data.get("rates", 0) >= RATES_CAMERA and not dit.get("camera"):
        return {"cas": "camera", "releve": dit.get("releve"), "niveau": dit.get("niveau", 0), "valeurs": {}}
    releves = data.get("releves") or []
    if not releves:
        return None
    r = releves[-1]
    if not isinstance(r.get("t"), (int, float)) or now - r["t"] > FRAIS or dit.get("releve") == r["t"]:
        return None
    deja, k = dit.get("niveau", 0), r.get("niveau", 0)
    zone, quoi = _pire_zone(r)
    jours = int((now - data["depuis"]) // 86400) if data.get("depuis") else 0
    valeurs = {"n": r.get("total", 0), "objets": _objets(r.get("total", 0)), "ou": ou(zone) if zone else "",
               "zone": zone or "", "quoi": quoi or "un truc", "Quoi": (quoi or "un truc")[:1].upper() + (quoi or "un truc")[1:],
               "jours": _jours(max(1, jours))}
    cas = None
    if k == 0:
        if deja >= 1:
            cas = "range_gros" if deja >= 2 else "range"
    elif k > deja:
        confirme = len(releves) >= 2 and releves[-2].get("niveau", 0) >= 1
        if k >= 2 or confirme:
            cas = {1: "leger", 2: "bazar", 3: "gros"}[min(k, 3)]
    elif k < deja:
        cas = "mieux"
    elif k >= 2 and dit.get("jour") != _jour(now):
        cas = "boude" if jours >= 3 else "ca_dure"
    if not cas:
        return None
    return {"cas": cas, "releve": r["t"], "niveau": k, "valeurs": valeurs}


def marquer(data, info, now):
    """Note ce que Phospho vient de dire (pour ne pas le redire)."""
    dit = data.get("dit") or {}
    if info["cas"] == "camera":
        dit["camera"] = True
    else:
        dit.update(releve=info["releve"], niveau=info["niveau"], jour=_jour(now), cas=info["cas"], t=now)
    data["dit"] = dit
    return data


def a_dire_maintenant(now=None):
    """Pour phospho_memory : vrai si Phospho a quelque chose à dire sur le ménage (sans le marquer).
    Ménage coupé dans les réglages : jamais."""
    if not reglages()["actif"]:
        return False
    now = time.time() if now is None else now
    with _lock:
        return a_dire(lire(), now) is not None


def parler(now=None, rng=random):
    """Phospho le dit : renvoie (texte, humeur, lumières en or) et note que c'est dit. None s'il n'y a rien
    (ou si le ménage est coupé dans les réglages)."""
    if not reglages()["actif"]:
        return None
    now = time.time() if now is None else now
    with _lock:
        data = lire()
        info = a_dire(data, now)
        if not info:
            return None
        texte = dire(info["cas"], rng, **info["valeurs"])
        if not texte:
            return None
        marquer(data, info, now)["dit"]["texte"] = texte
        ecrire(data)
    print(ligne_dit(now, texte), flush=True)
    _dernier["cas"] = info["cas"]
    return texte, HUMEURS.get(info["cas"]), info["cas"] == "range_gros"


def voix_du_dernier():
    """Le ton de la voix pour la dernière phrase de parler() : "calme", "excite" ou "agace"."""
    return VOIX.get(_dernier["cas"], "calme")


def niveau_chambre(now=None):
    """Le bazar de sa chambre : le niveau du dernier relevé, 0 s'il n'y en a pas depuis 2 jours
    ou si le ménage est coupé dans les réglages (sa chambre redevient rangée)."""
    if not reglages()["actif"]:
        return 0
    now = time.time() if now is None else now
    with _lock:
        releves = lire()["releves"]
    if not releves or not isinstance(releves[-1].get("t"), (int, float)) or now - releves[-1]["t"] > CHAMBRE_OUBLI:
        return 0
    return int(releves[-1].get("niveau", 0))


def for_prompt(now=None):
    """Le dernier relevé en quelques lignes, pour les réponses de Claude (phospho_llm, quand Hedi parle du ménage).
    "" si le ménage est coupé dans les réglages."""
    if not reglages()["actif"]:
        return ""
    now = time.time() if now is None else now
    with _lock:
        data = lire()
    releves = [r for r in data["releves"] if isinstance(r.get("t"), (int, float))]
    if not releves:
        return "Pas encore de relevé du salon."
    r = releves[-1]
    heures = (now - r["t"]) / 3600
    quand = "il y a moins d'une heure" if heures < 1 else f"il y a {round(heures)} h"
    lignes = [f"Dernier relevé : à {_heure(r['t'])} ({quand}). Niveau {r.get('niveau', 0)} sur 3 "
              f"({NOMS_NIVEAU.get(r.get('niveau', 0), '?')}), {_objets(r.get('total', 0))} en plus que sur la "
              "photo du salon rangé.",
              "Ce que la caméra a vu en plus : " + ligne_detail(r).replace("\u00a0", " ") + "."]
    if r.get("niveau", 0) and data.get("depuis"):
        jours = int((now - data["depuis"]) // 86400)
        if jours >= 1:
            lignes.append(f"Le bazar dure depuis {_jours(jours)}.")
    if len(releves) >= 2 and releves[-2].get("total") is not None:
        avant = releves[-2]["total"]
        sens = "plus" if r.get("total", 0) > avant else "moins" if r.get("total", 0) < avant else None
        if sens:
            lignes.append(f"Au relevé d'avant, il y avait {_objets(avant)} : il y en a {sens} maintenant.")
    if now - r["t"] > FRAIS:
        lignes.append("Ce relevé est vieux : l'appart a pu changer depuis.")
    return "\n".join(lignes)


# ── En fond ─────────────────────────────────────────────────────────────────

# ── L'encadré MÉNAGE ────────────────────────────────────────────────────────

def _heure(t):
    return datetime.fromtimestamp(t).strftime("%H:%M")


def ligne_releve(r):
    """« 21:13 · 3 objets en plus · niveau 2 (bazar) · 29 s »"""
    duree = f" · {r['duree']} s" if r.get("duree") is not None else ""
    return (f"{_heure(r['t'])} · {_objets(r['total'])} en plus · niveau {r['niveau']} "
            f"({NOMS_NIVEAU.get(r['niveau'], '?')}){duree}")


def _insecables(texte):
    """Espaces insécables à la française (avant : ; ! ? et », après «). L'encadré de la console ne coupe
    jamais une ligne à ces endroits : pas de point d'interrogation ni de guillemet seul au début d'une ligne."""
    for signe in ":;!?»":
        texte = texte.replace(" " + signe, "\u00a0" + signe)
    return texte.replace("« ", "«\u00a0")


def ligne_detail(r):
    """« sol : bouteille en verre · canapé : couverture grise », ou « rien de plus que la photo rangée »."""
    vus = [f"{zone} : " + ", ".join(quoi if n == 1 else f"{quoi}\u00a0×{n}" for quoi, n in liste)
           for zone, liste in (r.get("objets") or {}).items() if liste]
    return _insecables(" · ".join(vus)) or "rien de plus que la photo rangée"


def ligne_prochain(prochain, raison=None):
    """« prochain relevé vers 00:13 », ou « Valorant est ouvert : nouvel essai vers 21:45 »."""
    if raison:
        return _insecables(f"{raison} : nouvel essai vers {_heure(prochain)}")
    return f"prochain relevé vers {_heure(prochain)}"


def ligne_dit(t, texte):
    """La phrase dite, pour l'encadré. Le texte gardé dans menage.json reste sans espace insécable."""
    return f"[MENAGE DIT] {_heure(t)} " + _insecables(f"« {texte} »")


def annoncer(r):
    """Le dernier relevé dans l'encadré MÉNAGE de la console du launcher."""
    print(f"[MENAGE] {ligne_releve(r)}", flush=True)
    print(f"[MENAGE DETAIL] {ligne_detail(r)}", flush=True)


def cadre(titre, lignes, largeur_max=100):
    """Un encadré pour le terminal, comme ceux de la console du launcher."""
    lignes = [ligne if len(ligne) <= largeur_max else ligne[:largeur_max - 1] + "…" for ligne in lignes] or [""]
    largeur = max(len(titre) + 3, *(len(ligne) for ligne in lignes))
    haut = f"┌─ {titre} " + "─" * (largeur - len(titre) - 1) + "┐"
    return "\n".join([haut, *(f"│ {ligne.ljust(largeur)} │" for ligne in lignes), "└" + "─" * (largeur + 2) + "┘"])


# ── En fond ─────────────────────────────────────────────────────────────────

def faire_releve(force=False, bavard=True):
    """Un relevé maintenant, rangé dans menage.json. Renvoie le relevé (ou la raison de l'échec).
    bavard : écrit le relevé dans la console (l'encadré MÉNAGE du launcher)."""
    with _occupe:
        r = releve(force=force)
        with _lock:
            ecrire(ranger(lire(), r, time.time()))
    if bavard and "raison" not in r:
        annoncer(r)
    return r


# ── Hedi demande (« Phospho, c'est rangé ? ») ───────────────────────────────

# Le ton de la voix (Kyutai) et le visage pour chaque réponse à la demande
DEMANDE_HUMEURS = {"demande_range": ("excite", "content"), "demande_range_gros": ("excite", "content"),
                   "demande_mieux": ("excite", "encourage"), "demande_leger": ("calme", "taquin"),
                   "demande_bazar": ("agace", "taquin"), "demande_gros": ("agace", "fatigue"),
                   "demande_rate": ("calme", "fatigue")}


def reponse_demande(data, r, now):
    """Après un relevé demandé par Hedi : (cas, valeurs, lumières en or). data : menage.json avant ce relevé
    (pour savoir si c'était en bazar). r : le relevé, ou {"raison"} s'il n'a pas pu se faire."""
    if "raison" in r:
        return "demande_rate", {"raison": r["raison"]}, False
    avant = (data.get("dit") or {}).get("niveau", 0)
    releves = [x for x in data.get("releves") or [] if isinstance(x.get("t"), (int, float))]
    if releves:
        avant = max(avant, releves[-1].get("niveau", 0))
    k = r.get("niveau", 0)
    zone, quoi = _pire_zone(r)
    valeurs = {"n": r.get("total", 0), "objets": _objets(r.get("total", 0)), "ou": ou(zone) if zone else "",
               "zone": zone or "", "quoi": quoi or "un truc", "Quoi": (quoi or "un truc")[:1].upper() + (quoi or "un truc")[1:]}
    if k == 0:
        return ("demande_range_gros", valeurs, True) if avant >= 2 else ("demande_range", valeurs, False)
    if k < avant:
        return "demande_mieux", valeurs, False
    return {1: "demande_leger", 2: "demande_bazar"}.get(k, "demande_gros"), valeurs, False


def _dire_demande(texte, cas, lumieres):
    """Dans sa bulle et à voix haute, avec le ton du cas."""
    voix, visage = DEMANDE_HUMEURS.get(cas, ("calme", None))
    try:
        import phospho_memory
        phospho_memory.speak(texte, visage, label="Ménage")
    except Exception:
        pass
    try:
        import phospho_voice
        phospho_voice.announce(texte, humeur=voix)
    except Exception:
        pass
    if lumieres:
        try:
            import led_fans
            led_fans.effet("or")
        except Exception:
            pass


def _demande_fil(rng=random):
    try:
        with _lock:
            avant = lire()
        r = faire_releve()
    except Exception as exc:
        r = {"raison": f"relevé raté ({type(exc).__name__})"}
    now = time.time()
    cas, valeurs, lumieres = reponse_demande(avant, r, now)
    texte = dire(cas, rng, **valeurs)
    if not texte:
        return
    if "raison" not in r:
        with _lock:                                  # c'est dit : la bulle du calme ne le redira pas
            data = lire()
            marquer(data, {"cas": cas, "releve": r["t"], "niveau": r.get("niveau", 0)}, now)["dit"]["texte"] = texte
            ecrire(data)
    print(ligne_dit(now, texte), flush=True)
    _dire_demande(texte, cas, lumieres)


def demande(rng=random):
    """« Phospho, c'est rangé ? » : un relevé tout de suite, dans un fil à part (15 s à 1 min avec le modèle).
    Renvoie "lance", "deja" (un relevé tourne déjà), "coupe" (ménage coupé dans les réglages) ou "pas_regle"."""
    if not reglages()["actif"]:
        return "coupe"
    if not charger_zones() or not REFERENCE_PHOTO.exists():
        return "pas_regle"
    if _occupe.locked():
        return "deja"
    threading.Thread(target=_demande_fil, args=(rng,), name="menage-demande", daemon=True).start()
    return "lance"


def _prochain(dernier, now, attente=60):
    """Heure du prochain relevé : un intervalle après le dernier, et pas avant now + attente (secondes)."""
    return max(now + attente, dernier + intervalle())


def _dernier_releve():
    """Heure du dernier relevé gardé, 0 s'il n'y en a pas."""
    with _lock:
        releves = lire()["releves"]
    return releves[-1]["t"] if releves and isinstance(releves[-1].get("t"), (int, float)) else 0


def _annoncer_prochain(prochain, raison, cfg):
    """L'encadré MÉNAGE (ligne [MENAGE PROCHAIN]) et la page de réglages (boucle_etat)."""
    _boucle_etat.update(prochain=prochain if cfg["actif"] else None, raison=raison if cfg["actif"] else None)
    texte = ligne_prochain(prochain, raison) if cfg["actif"] else "coupé dans les réglages (touche U)"
    print(f"[MENAGE PROCHAIN] {texte}", flush=True)


def _boucle():
    with _lock:
        data = lire()
    releves = data["releves"]
    dernier = releves[-1]["t"] if releves and isinstance(releves[-1].get("t"), (int, float)) else 0
    prochain = _prochain(dernier, time.time(), PREMIER)
    if dernier:
        annoncer(releves[-1])                         # l'encadré n'est pas vide après un redémarrage
    else:
        print("[MENAGE] pas encore de relevé", flush=True)
    dit = data.get("dit") or {}
    if dit.get("texte") and isinstance(dit.get("t"), (int, float)):
        print(ligne_dit(dit["t"], dit["texte"]), flush=True)
    vu = reglages()
    _annoncer_prochain(prochain, None, vu)
    while True:
        time.sleep(30)
        cfg = reglages()
        if cfg != vu:                                 # changé dans la page de réglages : on recale le prochain
            if cfg["actif"]:
                prochain = _prochain(_dernier_releve(), time.time())
            vu = cfg
            _annoncer_prochain(prochain, None, cfg)
        if not cfg["actif"] or time.time() < prochain:
            continue
        try:
            r = faire_releve()
        except Exception as exc:                     # jamais d'arrêt de la boucle
            r = {"raison": f"relevé raté ({type(exc).__name__})", "attente": REESSAI_LONG}
        prochain = time.time() + r.get("attente", intervalle())
        _annoncer_prochain(prochain, r.get("raison"), cfg)


def start():
    """Lance les relevés en fond (une fois). Appelé au démarrage du serveur (control_server.start)."""
    global _started
    if _started:
        return
    _started = True
    threading.Thread(target=_boucle, name="menage", daemon=True).start()


def main():
    if "--etat" in sys.argv:
        data = lire()
        lignes = [f"{ligne_releve(r)}  ({ligne_detail(r)})" for r in data["releves"][-8:]] or ["pas encore de relevé"]
        if data.get("essai"):
            lignes.append(f"dernier essai raté à {_heure(data['essai']['t'])} : {data['essai']['raison']}")
        dit = data.get("dit") or {}
        if dit.get("texte"):
            lignes.append(f"Phospho a dit à {_heure(dit['t'])} : « {dit['texte']} »")
        print(cadre("MÉNAGE", lignes, 140))
        return 0
    r = faire_releve(force="--force" in sys.argv, bavard=False)
    if "raison" in r:
        print(cadre("MÉNAGE", [f"pas de relevé : {r['raison']}"]))
        return 1
    lignes = [ligne_releve(r)]
    lignes += [f"{zone} : " + ", ".join(quoi if n == 1 else f"{quoi} ×{n}" for quoi, n in liste)
               for zone, liste in r["objets"].items() if liste] or ["rien de plus que la photo rangée"]
    print(cadre("MÉNAGE", lignes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
