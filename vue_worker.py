"""Les yeux de Phospho, côté atelier IA (.phospho-ia) : lancé et surveillé par ia_workers.py.

Rien ne tourne sans l'accord de Hedi : le worker demande au serveur toutes les secondes ce qu'il doit faire
(GET /api/vue/consigne, décidé par phospho_vue.py). La caméra n'est ouverte que si le regard est allumé
(touche O) et hors partie de Valorant ; sinon elle est fermée (son voyant s'éteint).

Regard en direct : la caméra (UGREEN 4K, réglage « camera » de phospho_vue.json) est lue par ffmpeg,
10 images par seconde en 480 x 270. MediaPipe (Face Landmarker, sur le processeur) trouve les visages (3 au plus) :
leur place, le sourire, la bouche ouverte, les yeux. Envoyé à POST /api/vue/etat. Aucune image n'est gardée.

Il te reconnaît (11 décembre, vue_visage.py) : chaque visage est comparé au tien (SFace), l'image passe alors en
960 x 540 (en 480 x 270, ton visage est trop petit). Seul ton visage compte (présence, regard) ; les autres sont
seulement comptés (champ « autres »). Sans modèle ou sans visage enregistré : le plus grand visage, comme avant.
Les potes (14 décembre, phospho_potes.py) : un autre visage est comparé aux potes retenus avec leur accord
(vue/potes/, vue_visage.Potes) ; leurs numéros partent dans le champ « potes ». Consigne « retenir » : 10 empreintes
du seul visage inconnu (vue_visage.Retenue), écrites dans vue/potes/<numéro>.npy, puis POST /api/vue/pote.

La télé de la chambre (11 décembre) : quand la page la regarde (consigne « tele »), l'image est réduite en 96 x 72 cases
(un chiffre de luminosité par case, en miroir, cadre 4/3) et envoyée à POST /api/vue/tele, 5 fois par seconde.
Le cadre suit le visage de Hedi (13 décembre, `Cadrage`) : zoom sur lui, image éclaircie (`TELE_GAMMA`).
Rien n'est gardé, ni ici ni sur le serveur (seulement la dernière image en cases, en mémoire).

Le pouls (15 décembre, pouls_calcul.py) : consigne « pouls » (regard allumé avec O, réglage « pouls » de
phospho_vue.json). Le front et les joues de ton visage, image par image, donnent ton pouls toutes les 2 s
(POST /api/vue/pouls). En partie de Valorant, la caméra reste allumée seulement pour ça : rien d'autre n'est envoyé
(ni présence, ni télé, ni photo) et aucune image n'est gardée.

Photo : seulement après le oui de Hedi (O pendant la demande). Une image en 1280 px, décrite par Ollama
(modèle qui voit les images, en local, déchargé juste après). La photo est gardée dans vue/derniere.jpg
(remplacée à chaque fois, hors git) ; la description part à POST /api/vue/photo.

Installer : py -3.12 ia_setup.py vue
Essai sans le serveur : .phospho-ia/Scripts/python.exe vue_worker.py --essai   (10 s de mesures dans la console)
Test : python3 -m unittest test_vue_worker
"""
import base64
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.request import Request, urlopen

import pouls_calcul
import vue_visage

ROOT = Path(__file__).resolve().parent
SERVEUR = "http://127.0.0.1:7420/api/vue/"
OLLAMA = "http://127.0.0.1:11434/api/generate"
MODELE_VISAGE = ROOT / ".phospho-ia" / "models" / "face_landmarker.task"
PHOTO = ROOT / "vue" / "derniere.jpg"
L, H, IPS = 480, 270, 10                     # taille et cadence de l'image analysée
LISSAGE = 0.35                               # 0 : immobile, 1 : pas de lissage
VU_APRES = 0.3                               # s de visage pour dire « il est là »
PARTI_APRES = 4                              # s sans visage pour dire « il n'est plus là » (tête tournée, main devant)
CREATION = getattr(subprocess, "CREATE_NO_WINDOW", 0)
TELE_L, TELE_H, TELE_IPS = 96, 72, 5         # la télé de la chambre : cases (4/3) et images par seconde
TELE_CADRE = 2.6                             # hauteur du cadre de la télé : 2,6 fois la hauteur du visage
TELE_LISSE = 0.2                             # le cadre suit le visage en douceur (0 : immobile, 1 : d'un coup)
TELE_PERDU = 3                               # s sans visage avant que le cadre se desserre sur toute l'image
TELE_GAMMA = 0.65                            # moins de 1 : image plus claire (les ombres remontent)
POULS_ENVOI = 2                              # s entre deux mesures du pouls envoyées au serveur

CONSIGNE = (
    "This photo was taken by the webcam on Hedi's desk, with his permission. Hedi is the man in front of the camera. "
    "You are Phospho, his small companion who lives on his screen: playful, warm, a bit cheeky, radical left like him. "
    "Look at him and fill the fields, all in French, short (a few words each): "
    "personne (is a person clearly in front of the camera), tenue (what he wears: clothes, colors, cap, headset...), "
    "tete (his visible expression and look: smiling, focused, hair, glasses...), "
    "details (up to 5 precise visible things: colors, clothes, cap, headset, mug, objects in his hands or on the desk), "
    "fait (what he seems to be doing: typing, drinking, on the phone, gaming, nothing...; just posing for the photo does not count). "
    "Then write phrase: ONE sentence Phospho says to him about what you see, in French, tutoiement, "
    "at most 110 characters, friendly teasing, you may say his name Hedi and end with a question. "
    "Talk about what he wears, what he is doing or the moment, like a buddy. "
    "He knows you are taking the picture: never say he looks at the camera or poses. "
    "Pick ONE precise visible detail (a color, a piece of clothing, a cap, a headset, a mug, an object in his hands "
    "or on the desk) and build the sentence on it, with humor. Avoid generic sentences that fit any photo. "
    "Never comment on his face, his smile, his looks or his body: no compliment or remark about being cute, "
    "handsome, beautiful or charming (no 'mignon', 'beau', 'charmant'), nothing about weight, skin, age or health, "
    "no question about eating or sleeping, and never guess feelings he does not show. "
    "Only say what you really see; if unsure, stay simple. No emoji."
)
CONSIGNE_DECOR = (" The room behind him never changes, here is what it contains: {decor}. Do not describe it, "
                  "do not put it in details and do not mention it in the phrase: focus on Hedi, what he wears, "
                  "holds or does, and what is new on the desk.")
CONSIGNE_AVANT = " Last time you saw him: {avant}. If something changed (clothes, look, activity), you may point it out."
# La photo avec un pote (17 décembre) : il a dit oui lui-même (phospho_vue.entendu)
CONSIGNE_DUO = (
    " IMPORTANT, this time there are two people: Hedi and a friend who agreed to be in the photo. You cannot tell which "
    "one is Hedi, so never say who wears what by name. Describe both in the fields, and write phrase to both of them "
    "(vous). All the rules above apply to the friend too. Never guess the friend's name, gender, origin or religion, "
    "nor what they are to each other.")
SCHEMA = {
    "type": "object",
    "properties": {
        "personne": {"type": "boolean"},
        "tenue": {"type": "string", "maxLength": 80},
        "tete": {"type": "string", "maxLength": 80},
        "fait": {"type": "string", "maxLength": 80},
        "details": {"type": "array", "maxItems": 5, "items": {"type": "string", "maxLength": 60}},
        "phrase": {"type": "string", "maxLength": 160},
    },
    "required": ["personne", "tenue", "tete", "fait", "details", "phrase"],
}


def ffmpeg():
    """celui du PATH, sinon celui copié à côté du Python de l'atelier (ia_setup.py)."""
    return shutil.which("ffmpeg") or str(Path(sys.executable).with_name("ffmpeg.exe"))


def trouver_camera(morceau):
    """Le nom unique DirectShow de la caméra dont le nom contient `morceau` (« 4K »), ou None."""
    sys.path.insert(0, str(ROOT))
    import list_cameras
    list_cameras.FFMPEG = list_cameras.FFMPEG or ffmpeg()
    for nom, unique in list_cameras.lister():
        if morceau.lower() in nom.lower():
            return unique
    return None


# ── Mesures (sans MediaPipe : testables seules) ──────────────────────────────

def mesure(points, formes):
    """points : les repères du visage (x, y entre 0 et 1, image telle que la caméra la donne).
    formes : {nom: score} (blendshapes de MediaPipe).
    x : où est Hedi vu depuis l'écran, -1 à gauche, 1 à droite (l'image de la caméra est inversée).
    y : -1 en haut, 1 en bas. sourire, baille (bouche grande ouverte), yeux (1 ouverts, 0 fermés) : 0 à 1."""
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
    f = lambda k: float(formes.get(k, 0.0))
    return {
        "x": max(-1.0, min(1.0, 1 - 2 * cx)),
        "y": max(-1.0, min(1.0, 2 * cy - 1)),
        "taille": max(xs) - min(xs),
        "sourire": (f("mouthSmileLeft") + f("mouthSmileRight")) / 2,
        "baille": f("jawOpen"),
        "yeux": 1 - (f("eyeBlinkLeft") + f("eyeBlinkRight")) / 2,
    }


class Suivi:
    """Lisse les mesures et décide de la présence (un visage perdu un instant ne fait pas partir Hedi)."""

    def __init__(self):
        self.lisse = None
        self.vu_depuis = None
        self.perdu_depuis = None
        self.present = False

    def image(self, m, t):
        """m : mesure(...) ou None (pas de visage). Renvoie ce qu'on envoie au serveur."""
        if m is not None:
            self.perdu_depuis = None
            if self.vu_depuis is None:
                self.vu_depuis = t
            if self.lisse is None:
                self.lisse = dict(m)
            else:
                for k, v in m.items():
                    self.lisse[k] += (v - self.lisse[k]) * LISSAGE
            if t - self.vu_depuis >= VU_APRES:
                self.present = True
        else:
            self.vu_depuis = None
            if self.perdu_depuis is None:
                self.perdu_depuis = t
            if t - self.perdu_depuis >= PARTI_APRES:
                self.present = False
                self.lisse = None
        if self.present and self.lisse:
            return {"present": True, **{k: round(v, 3) for k, v in self.lisse.items() if k != "taille"}}
        return {"present": False}


def lire_reponse(texte):
    """La réponse d'Ollama (JSON) → dict propre pour /api/vue/photo."""
    try:
        d = json.loads(texte)
    except (TypeError, ValueError):
        return {"erreur": "réponse illisible"}
    if not isinstance(d, dict):
        return {"erreur": "réponse illisible"}
    out = {"personne": d.get("personne") is True}
    for k, n in (("tenue", 80), ("tete", 80), ("fait", 80), ("phrase", 160)):
        v = d.get(k)
        out[k] = " ".join(v.split())[:n] if isinstance(v, str) else ""
    details = d.get("details")
    out["details"] = [" ".join(x.split())[:60] for x in details[:5] if isinstance(x, str) and x.strip()] \
        if isinstance(details, list) else []
    return out


# ── Serveur ──────────────────────────────────────────────────────────────────

def api(chemin, corps=None, timeout=2):
    entetes = {"X-Phospho-Worker": os.environ.get("PHOSPHO_VUE_KEY", "")}
    data = None
    if corps is not None:
        data = json.dumps(corps).encode()
        entetes["Content-Type"] = "application/json"
    with urlopen(Request(SERVEUR + chemin, data, entetes), timeout=timeout) as r:
        return json.load(r)


class Consigne(threading.Thread):
    """Demande au serveur, toutes les secondes, ce qu'il faut faire."""

    def __init__(self, stop):
        super().__init__(daemon=True, name="vue-consigne")
        self.stop = stop
        self.valeur = {"regard": False, "photo": False}
        self.photos = []                           # les oui de Hedi, un par photo
        self.lock = threading.Lock()

    def run(self):
        while not self.stop.is_set():
            try:
                c = api("consigne")
            except (OSError, ValueError):
                c = {"regard": False, "photo": False}
            with self.lock:
                self.valeur = c
                if c.get("photo"):
                    self.photos.append(c)
            self.stop.wait(1)

    def lire(self):
        with self.lock:
            photo = self.photos.pop(0) if self.photos else None
            return dict(self.valeur), photo


# ── Caméra ───────────────────────────────────────────────────────────────────

class Flux:
    """La caméra en continu, en images RGB de l x h pixels, lues par ffmpeg."""

    def __init__(self, camera, l=L, h=H):
        self.camera = camera
        self.l, self.h = l, h
        self.proc = None
        self.taille_fixe = True                    # on essaie d'abord 1280 x 720 (moins de travail pour ffmpeg)

    def ouvrir(self):
        entree = ["-f", "dshow", "-rtbufsize", "64M"]
        if self.taille_fixe:
            entree += ["-video_size", "1280x720"]
        args = [ffmpeg(), "-hide_banner", "-nostdin", "-loglevel", "error", *entree, "-i", "video=" + self.camera,
                "-vf", f"fps={IPS},scale={self.l}:{self.h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
        self.proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     stdin=subprocess.DEVNULL, creationflags=CREATION, bufsize=self.l * self.h * 3)

    def image(self):
        """Une image (octets RGB) ou None si la caméra ne donne rien."""
        if self.proc is None:
            self.ouvrir()
        n = self.l * self.h * 3
        data = self.proc.stdout.read(n)
        if data is None or len(data) < n:
            premiere = self.taille_fixe
            self.fermer()
            if premiere:
                self.taille_fixe = False           # la caméra refuse 1280 x 720 : sa taille à elle
            return None
        return data

    def fermer(self):
        if self.proc:
            try:
                self.proc.kill()
                self.proc.wait(timeout=3)
            except (OSError, subprocess.TimeoutExpired):
                pass
            self.proc = None


def detecteur(etapes=False):
    dire = (lambda t: print("[VUE ATELIER] atelier : " + t, flush=True)) if etapes else (lambda t: None)
    import mediapipe as mp
    dire("MediaPipe importé, chargement du modèle du visage…")
    from mediapipe.tasks.python import BaseOptions, vision
    options = vision.FaceLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(MODELE_VISAGE)),
        running_mode=vision.RunningMode.VIDEO, num_faces=vue_visage.NB_VISAGES, output_face_blendshapes=True)
    landmarker = vision.FaceLandmarker.create_from_options(options)
    dire("modèle du visage chargé")
    debut = time.monotonic()
    dernier = [-1]

    def analyser(image):
        """image : tableau RGB (hauteur, largeur, 3). Renvoie les visages vus (vue_visage.visage), peut-être aucun."""
        ts = max(dernier[0] + 1, int((time.monotonic() - debut) * 1000))
        dernier[0] = ts
        r = landmarker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=image), ts)
        visages = []
        for i, reperes in enumerate(r.face_landmarks or []):
            points = [(p.x, p.y) for p in reperes]
            formes = {c.category_name: c.score for c in r.face_blendshapes[i]} \
                if r.face_blendshapes and i < len(r.face_blendshapes) else {}
            visages.append(vue_visage.visage(points, mesure(points, formes)))
        return visages

    return analyser


def image_rgb(octets, flux):
    """Les octets lus par Flux → tableau RGB (hauteur, largeur, 3)."""
    import numpy as np
    return np.frombuffer(octets, np.uint8).reshape(flux.h, flux.l, 3)


class Cadrage:
    """Le cadre de la télé : un rectangle 4/3 centré sur le visage de Hedi, lissé d'une image à l'autre.
    Visage perdu : le cadre reste où il était TELE_PERDU s, puis se desserre doucement sur toute l'image."""

    def __init__(self):
        self.c = None                                # (centre x, centre y, hauteur) en pixels
        self.vu = None

    def suivre(self, points, hauteur, largeur, t):
        """points : les repères du visage (0 à 1) ou None. Renvoie (y0, x0, h, l) en pixels, dans l'image."""
        haut_max = min(hauteur, largeur * 3 / 4)
        if points:
            xs = [p[0] * largeur for p in points]
            ys = [p[1] * hauteur for p in points]
            fh = max(max(ys) - min(ys), 1.0)
            cible = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2 + fh * 0.15, fh * TELE_CADRE)
            self.vu = t
        elif self.c is not None and self.vu is not None and t - self.vu < TELE_PERDU:
            cible = self.c
        else:
            cible = (largeur / 2, hauteur / 2, haut_max)
        if self.c is None:
            self.c = cible
        else:
            self.c = tuple(a + (b - a) * TELE_LISSE for a, b in zip(self.c, cible))
        cx, cy, ch = self.c
        ch = max(min(ch, haut_max), min(TELE_H * 2, haut_max))
        cl = ch * 4 / 3
        x0 = min(max(cx - cl / 2, 0), largeur - cl)
        y0 = min(max(cy - ch / 2, 0), hauteur - ch)
        return int(y0), int(x0), int(ch), int(cl)


def tele_grille(image, l=TELE_L, h=TELE_H, cadre=None):
    """L'image pour la télé de la chambre : l x h cases, un chiffre par case (0 noir, 9 clair), en miroir comme
    une webcam. cadre : (y0, x0, hauteur, largeur) en pixels (Cadrage), sinon le plus grand 4/3 au centre.
    Canal le plus clair de chaque pixel (sous les lampes rouges, le rouge porte l'image), contraste étiré
    sur l'image, puis éclairci (TELE_GAMMA). None si l'image est trop petite."""
    import numpy as np
    img = np.asarray(image)
    if img.ndim != 3 or img.shape[2] < 3:
        return None
    hauteur, largeur = img.shape[:2]
    if cadre is None:
        ch = min(hauteur, largeur * 3 // 4)
        cl = min(largeur, ch * 4 // 3)
        cadre = ((hauteur - ch) // 2, (largeur - cl) // 2, ch, cl)
    y0, x0, ch, cl = cadre
    y0, x0 = max(0, int(y0)), max(0, int(x0))
    ch, cl = min(int(ch), hauteur - y0), min(int(cl), largeur - x0)
    if ch < h or cl < l:
        return None
    zone = img[y0:y0 + ch, x0:x0 + cl, :3].max(axis=2).astype(np.float32)
    ly = np.linspace(0, ch, h + 1).astype(int)
    lx = np.linspace(0, cl, l + 1).astype(int)
    somme = np.add.reduceat(np.add.reduceat(zone, ly[:-1], axis=0), lx[:-1], axis=1)
    cases = (somme / np.outer(np.diff(ly), np.diff(lx)))[:, ::-1]
    lo, hi = np.percentile(cases, (2, 98))
    hi = max(hi, lo + 12)                            # image presque unie : pas de bruit gonflé
    n = np.clip((cases - lo) / (hi - lo), 0, 1) ** TELE_GAMMA
    return (np.minimum(n * 10, 9.999).astype(np.uint8) + 48).tobytes().decode("ascii")


def nombre(v, defaut, lo, hi):
    """Un réglage reçu du serveur, borné ; le défaut s'il est illisible."""
    try:
        v = float(v)
    except (TypeError, ValueError):
        return defaut
    return defaut if v != v else max(lo, min(hi, v))


def prendre_photo(camera, fichier):
    """Une image en 1280 px de large (2 s de film : le temps que l'exposition se règle).
    stdin fermé (-nostdin, DEVNULL) : sinon ffmpeg lit le tuyau du launcher et se bloque (10 décembre).
    La caméra vient parfois d'être lâchée par le regard en direct : un deuxième essai après 2 s."""
    fichier.parent.mkdir(parents=True, exist_ok=True)
    tmp = fichier.with_name("photo-en-cours.jpg")
    erreur = "?"
    for essai in range(2):
        if essai:
            time.sleep(2)
        tmp.unlink(missing_ok=True)
        try:
            r = subprocess.run([ffmpeg(), "-hide_banner", "-nostdin", "-loglevel", "error", "-y", "-f", "dshow",
                                "-i", "video=" + camera, "-t", "2", "-vf", "scale=1280:-2", "-update", "1",
                                "-q:v", "3", str(tmp)], capture_output=True, text=True, encoding="utf-8",
                               errors="replace", stdin=subprocess.DEVNULL, creationflags=CREATION, timeout=20)
        except subprocess.TimeoutExpired:
            erreur = "la caméra n'a pas répondu (20 s)"
            continue
        if r.returncode == 0 and tmp.exists():
            os.replace(tmp, fichier)
            return fichier
        erreur = (r.stderr.strip().splitlines() or ["ffmpeg sans message"])[-1][:150]
    raise RuntimeError("photo ratée : " + erreur)


def decrire(fichier, modele, avant="", decor="", duo=False):
    consigne = (CONSIGNE + (CONSIGNE_DECOR.format(decor=decor) if decor else "")
                + (CONSIGNE_DUO if duo else CONSIGNE_AVANT.format(avant=avant) if avant else ""))
    corps = json.dumps({
        "model": modele, "prompt": consigne, "images": [base64.b64encode(fichier.read_bytes()).decode()],
        "format": SCHEMA, "stream": False, "keep_alive": 0,          # la carte graphique est libérée juste après
        # temperature basse : il invente moins (néon bleu, 10 décembre). num_ctx : sans lui, Ollama donne 32 768 de
        # mémoire de travail au modèle, et le 30b (13 décembre) ne tient plus sur la carte (29 Go au lieu de 19).
        "options": {"temperature": 0.2, "num_predict": 400, "num_ctx": 8192},
    }).encode()
    try:
        with urlopen(Request(OLLAMA, corps, {"Content-Type": "application/json"}), timeout=240) as r:
            return lire_reponse(json.load(r).get("response", ""))
    except TimeoutError:
        raise RuntimeError("Ollama n'a pas fini en 4 min (carte graphique ou processeur trop occupés)") from None


def faire_photo(camera, c):
    try:
        if not camera:
            raise RuntimeError("caméra introuvable")
        fichier = prendre_photo(camera, PHOTO)
        resultat = decrire(fichier, c.get("modele") or "qwen3-vl:8b-instruct", c.get("avant") or "", c.get("decor") or "",
                           duo=c.get("duo") is True)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as e:
        resultat = {"erreur": str(e)[:200]}
    try:
        api("photo", resultat, timeout=5)
    except (OSError, ValueError):
        pass
    print("[VUE ATELIER] atelier : photo envoyée :", resultat.get("phrase") or resultat.get("erreur") or "personne", flush=True)


# ── Boucle ───────────────────────────────────────────────────────────────────

def main():
    stop = threading.Event()

    def parent_parti():
        os.read(sys.stdin.fileno(), 1)
        stop.set()
    print("[VUE ATELIER] atelier : démarrage, chargement de MediaPipe…", flush=True)
    if not MODELE_VISAGE.is_file():
        print("[VUE ATELIER] atelier : modèle du visage absent : py -3.12 ia_setup.py vue", flush=True)
        return 1
    # Bloqué plus d'une minute : la pile de chaque fil part dans le log (launcher-watchdog.log), pour voir où.
    import faulthandler
    faulthandler.dump_traceback_later(60, exit=False)
    try:
        analyser = detecteur(etapes=True)
    except Exception as e:
        print(f"[VUE ATELIER] atelier : MediaPipe ne démarre pas : {type(e).__name__} : {e}"[:300], flush=True)
        raise
    finally:
        faulthandler.cancel_dump_traceback_later()
    # Sous Windows, une lecture en attente sur le tuyau de stdin peut bloquer d'autres appels sur les
    # fichiers du processus (MediaPipe ne finissait jamais de charger, 10 décembre) : on n'écoute stdin
    # qu'une fois MediaPipe prêt.
    threading.Thread(target=parent_parti, daemon=True).start()
    consigne = Consigne(stop)
    consigne.start()
    print("[VUE ATELIER] atelier : prêt · caméra fermée tant que tu n'appuies pas sur O", flush=True)
    camera, nom, flux, suivi, pistes = None, None, None, Suivi(), vue_visage.Pistes()
    cadrage = Cadrage()
    reco, reco_dit = vue_visage.Reconnaissance(), None
    potes, retenue, retenus = vue_visage.Potes(), None, set()
    dernier_envoi = dernier_tele = dernier_pouls = 0.0
    pouls = pouls_calcul.Pouls()
    while not stop.is_set():
        c, photo = consigne.lire()
        if (c.get("camera") or "4K") != nom:
            nom = c.get("camera") or "4K"
            camera = None
        if (c.get("regard") or c.get("pouls") or photo) and camera is None:
            try:
                camera = trouver_camera(nom)
            except (OSError, ValueError):
                camera = None
            if camera is None:
                print(f"[VUE ATELIER] atelier : caméra « {nom} » introuvable", flush=True)
                if photo:
                    faire_photo(None, photo)
                stop.wait(10)
                continue
        if photo:
            if flux:
                flux.fermer()                       # une seule appli à la fois sur la caméra
                flux = None
                time.sleep(1)                       # le temps que Windows la lâche
            faire_photo(camera, photo)
            continue
        if not c.get("regard") and not c.get("pouls"):
            if flux:
                flux.fermer()
                flux = None
                suivi, pistes = Suivi(), vue_visage.Pistes()
                pouls = pouls_calcul.Pouls()
                print("[VUE ATELIER] atelier : caméra éteinte", flush=True)
            stop.wait(0.5)
            continue
        t = time.monotonic()
        reco_ok = reco.pret(t)                      # relit le fichier de ton visage toutes les 5 s au plus
        if flux is not None and reco_ok != (flux.l == vue_visage.GL):
            flux.fermer()                           # visage enregistré (ou perdu) caméra allumée : autre taille
            flux = None
        if flux is None:
            flux = Flux(camera, *((vue_visage.GL, vue_visage.GH) if reco_ok else (L, H)))
            reco_dit = reco.raison
            print(f"[VUE ATELIER] atelier : caméra allumée · reconnaissance {reco.raison}", flush=True)
        elif reco.raison != reco_dit:
            reco_dit = reco.raison
            print(f"[VUE ATELIER] atelier : reconnaissance {reco.raison}", flush=True)
        octets = flux.image()
        if octets is None:
            stop.wait(2)                            # caméra prise par une autre appli, ou débranchée
            continue
        t = time.monotonic()
        image = None
        try:
            image = image_rgb(octets, flux)
            visages = analyser(image)
        except Exception as e:                      # une image abîmée ne doit pas tout arrêter
            print("[VUE ATELIER] atelier : analyse :", e, flush=True)
            visages = []
        reconnaitre = (lambda v: reco.score(image, v["points"])) if reco_ok else None
        seuil = nombre(c.get("seuil"), vue_visage.SEUIL, 0.3, 0.95)
        if reco_ok:
            potes.relire(t)
        identifier = (lambda v: potes.qui(reco.derniere)) if reco_ok and potes.liste else None
        hedi, autres = vue_visage.choisir(pistes, visages, t, reconnaitre, seuil, identifier)
        if c.get("pouls"):
            dernier_pouls = mesurer_pouls(pouls, image, hedi, t, dernier_pouls)
        if not c.get("regard"):
            continue                                # en partie : seulement le pouls
        envoi = suivi.image(hedi["mesure"] if hedi else None, t)
        envoi["autres"] = autres
        envoi["potes"] = vue_visage.potes_vus(pistes)
        retenue = retenir(c, retenue, retenus, pistes, t, reco if reco_ok else None, image)
        if envoi["present"] or t - dernier_envoi >= 1:
            dernier_envoi = t
            try:
                api("etat", envoi, timeout=1)
            except (OSError, ValueError):
                pass
        if c.get("tele") and image is not None and t - dernier_tele >= 1 / TELE_IPS:
            dernier_tele = t                        # la télé de la chambre : la page la regarde
            try:
                cadre = cadrage.suivre(hedi["points"] if hedi else None, image.shape[0], image.shape[1], t)
                g = tele_grille(image, cadre=cadre)
                if g:
                    api("tele", {"g": g}, timeout=1)
            except (OSError, ValueError):
                pass
    if flux:
        flux.fermer()
    return 0


def mesurer_pouls(pouls, image, hedi, t, dernier):
    """Ajoute la couleur du front et des joues de Hedi ; toutes les 2 s, envoie la mesure du pouls.
    Renvoie l'heure du dernier envoi."""
    rgb = None
    if hedi is not None and image is not None:
        rects = pouls_calcul.zones(hedi["points"], image.shape[1], image.shape[0])
        rgb = pouls_calcul.couleur(image, rects) if rects else None
    pouls.ajouter(t, rgb)
    if t - dernier < POULS_ENVOI:
        return dernier
    m = pouls.mesurer()
    if m:
        try:
            api("pouls", m, timeout=1)
        except (OSError, ValueError):
            pass
    return t


def retenir(c, retenue, retenus, pistes, t, reco, image):
    """La consigne « retenir » : réunit les empreintes du nouveau pote, les écrit, prévient le serveur.
    Renvoie la retenue en cours (ou None). retenus : les numéros déjà faits (la consigne dure un peu)."""
    numero = str(c.get("retenir") or "")
    if not numero.isdigit() or numero in retenus:
        return None
    if reco is None:
        retenus.add(numero)
        _pote(numero, erreur="reconnaissance éteinte (visage de Hedi pas enregistré ?)")
        return None
    if retenue is None or retenue.numero != numero:
        retenue = vue_visage.Retenue(numero, t)
        print(f"[VUE ATELIER] atelier : je retiens un nouveau pote (n° {numero})…", flush=True)

    def empreinte_de(piste):
        try:
            return reco.empreinte(image, piste.v["points"])
        except Exception:
            return None
    retenue.voir(pistes, t, empreinte_de)
    empreintes, raison = retenue.fini(t)
    if empreintes is None and raison is None:
        return retenue
    retenus.add(numero)
    if empreintes:
        try:
            vue_visage.ajouter(empreintes, vue_visage.DOSSIER_POTES / f"{numero}.npy", reset=True)
            _pote(numero, images=len(empreintes))
        except OSError as e:
            _pote(numero, erreur=f"écriture impossible ({type(e).__name__})")
    else:
        _pote(numero, erreur=raison)
    return None


def _pote(numero, **resultat):
    print(f"[VUE ATELIER] atelier : pote n° {numero} · " + (f"{resultat['images']} images" if "images" in resultat
                                                           else resultat.get("erreur", "")), flush=True)
    try:
        api("pote", {"n": numero, **resultat}, timeout=2)
    except (OSError, ValueError):
        pass


def essai():
    """10 s de mesures dans la console, sans le serveur."""
    camera = trouver_camera(sys.argv[2] if len(sys.argv) > 2 else "4K")
    if not camera:
        print("caméra introuvable")
        return 1
    reco = vue_visage.Reconnaissance()
    reco_ok = reco.pret()
    print("reconnaissance", reco.raison)
    analyser, suivi, pistes = detecteur(), Suivi(), vue_visage.Pistes()
    flux = Flux(camera, *((vue_visage.GL, vue_visage.GH) if reco_ok else (L, H)))
    fin = time.monotonic() + 10
    while time.monotonic() < fin:
        octets = flux.image()
        if octets is None:
            time.sleep(1)
            continue
        t = time.monotonic()
        image = image_rgb(octets, flux)
        reconnaitre = (lambda v: reco.score(image, v["points"])) if reco_ok else None
        hedi, autres = vue_visage.choisir(pistes, analyser(image), t, reconnaitre)
        print({**suivi.image(hedi["mesure"] if hedi else None, t), "autres": autres}, flush=True)
    flux.fermer()
    return 0


if __name__ == "__main__":
    sys.exit(essai() if "--essai" in sys.argv else main())
