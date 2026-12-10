"""Essai des yeux de Phospho, avant d'écrire les modules (10 décembre).

Rien n'est branché à Box Screen : ce script tourne seul, quand tu le lances.

  .phospho-ia/Scripts/python.exe vue_test.py            30 s de regard en direct : une fenêtre montre la caméra
                                                          avec ce qu'il mesure (Échap ou Q pour quitter)
  .phospho-ia/Scripts/python.exe vue_test.py --photo    une photo, décrite par Ollama, et la phrase de Phospho
  ... --camera 2K                                         une autre caméra (un bout de son nom)

Mesures : x (-1 gauche, 1 droite, vu depuis l'écran), y (-1 haut, 1 bas), sourire, baille (bouche ouverte),
yeux (1 ouverts). La photo va dans vue/derniere.jpg.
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

ROOT = Path(__file__).resolve().parent
OLLAMA = "http://127.0.0.1:11434/api/generate"
MODELE_VISAGE = ROOT / ".phospho-ia" / "models" / "face_landmarker.task"
PHOTO = ROOT / "vue" / "derniere.jpg"
L, H, IPS = 480, 270, 10                     # taille et cadence de l'image analysée
LISSAGE = 0.35                               # 0 : immobile, 1 : pas de lissage
VU_APRES = 0.3                               # s de visage pour dire « il est là »
PARTI_APRES = 1.5                            # s sans visage pour dire « il n'est plus là »
CREATION = getattr(subprocess, "CREATE_NO_WINDOW", 0)

CONSIGNE = (
    "This photo was taken by the webcam on Hedi's desk, with his permission. Hedi is the man in front of the camera. "
    "You are Phospho, his small companion who lives on his screen: playful, warm, a bit cheeky, radical left like him. "
    "Look at him and fill the fields, all in French, short (a few words each): "
    "personne (is a person clearly in front of the camera), tenue (what he wears: clothes, colors, cap, headset...), "
    "tete (his visible expression and look: smiling, focused, hair, glasses...), "
    "fait (what he seems to be doing: typing, eating, drinking, on the phone, gaming, nothing...). "
    "Then write phrase: ONE sentence Phospho says to him about what you see, in French, tutoiement, "
    "at most 110 characters, friendly teasing or a compliment, you may say his name Hedi and end with a question. "
    "Never comment on his body, weight, skin, age, attractiveness or health, and never guess feelings he does not show. "
    "Only say what you really see; if unsure, stay simple. No emoji."
)
CONSIGNE_AVANT = " Last time you saw him: {avant}. If something changed (clothes, look, activity), you may point it out."
SCHEMA = {
    "type": "object",
    "properties": {
        "personne": {"type": "boolean"},
        "tenue": {"type": "string", "maxLength": 80},
        "tete": {"type": "string", "maxLength": 80},
        "fait": {"type": "string", "maxLength": 80},
        "phrase": {"type": "string", "maxLength": 160},
    },
    "required": ["personne", "tenue", "tete", "fait", "phrase"],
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
    return out



class Flux:
    """La caméra en continu, en petites images RGB, lues par ffmpeg."""

    def __init__(self, camera):
        self.camera = camera
        self.proc = None
        self.taille_fixe = True                    # on essaie d'abord 1280 x 720 (moins de travail pour ffmpeg)

    def ouvrir(self):
        entree = ["-f", "dshow", "-rtbufsize", "64M"]
        if self.taille_fixe:
            entree += ["-video_size", "1280x720"]
        args = [ffmpeg(), "-hide_banner", "-loglevel", "error", *entree, "-i", "video=" + self.camera,
                "-vf", f"fps={IPS},scale={L}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]
        self.proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     stdin=subprocess.DEVNULL, creationflags=CREATION, bufsize=L * H * 3)

    def image(self):
        """Une image (octets RGB) ou None si la caméra ne donne rien."""
        if self.proc is None:
            self.ouvrir()
        n = L * H * 3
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


def detecteur():
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision
    options = vision.FaceLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(MODELE_VISAGE)),
        running_mode=vision.RunningMode.VIDEO, num_faces=1, output_face_blendshapes=True)
    landmarker = vision.FaceLandmarker.create_from_options(options)
    import numpy as np
    debut = time.monotonic()
    dernier = [-1]

    def analyser(octets):
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.frombuffer(octets, np.uint8).reshape(H, L, 3))
        ts = max(dernier[0] + 1, int((time.monotonic() - debut) * 1000))
        dernier[0] = ts
        r = landmarker.detect_for_video(image, ts)
        if not r.face_landmarks:
            return None
        points = [(p.x, p.y) for p in r.face_landmarks[0]]
        formes = {c.category_name: c.score for c in r.face_blendshapes[0]} if r.face_blendshapes else {}
        return mesure(points, formes)

    return analyser


def prendre_photo(camera, fichier):
    """Une image en 1280 px de large (2 s de film : le temps que l'exposition se règle)."""
    fichier.parent.mkdir(parents=True, exist_ok=True)
    tmp = fichier.with_name("photo-en-cours.jpg")
    r = subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-f", "dshow",
                        "-i", "video=" + camera, "-t", "2", "-vf", "scale=1280:-2", "-update", "1", "-q:v", "3",
                        str(tmp)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=CREATION, timeout=30)
    if r.returncode != 0 or not tmp.exists():
        raise RuntimeError("photo ratée : " + (r.stderr.strip().splitlines() or ["?"])[-1])
    os.replace(tmp, fichier)
    return fichier


def decrire(fichier, modele, avant=""):
    consigne = CONSIGNE + (CONSIGNE_AVANT.format(avant=avant) if avant else "")
    corps = json.dumps({
        "model": modele, "prompt": consigne, "images": [base64.b64encode(fichier.read_bytes()).decode()],
        "format": SCHEMA, "stream": False, "keep_alive": 0,          # la carte graphique est libérée juste après
        "options": {"temperature": 0.6, "num_predict": 400},
    }).encode()
    with urlopen(Request(OLLAMA, corps, {"Content-Type": "application/json"}), timeout=240) as r:
        return lire_reponse(json.load(r).get("response", ""))




def regard(camera, secondes=30):
    analyser, flux, suivi = detecteur(), Flux(camera), Suivi()
    try:
        import cv2
        import numpy as np
    except ImportError:
        cv2 = None
    fin, dernier = time.monotonic() + secondes, 0.0
    sourires = bailles = 0
    etat_avant = None
    while time.monotonic() < fin:
        octets = flux.image()
        if octets is None:
            print("la caméra ne donne rien (prise par une autre appli ?)")
            time.sleep(1)
            continue
        t = time.monotonic()
        e = suivi.image(analyser(octets), t)
        if e["present"] != etat_avant:
            etat_avant = e["present"]
            print(">>> tu es là" if e["present"] else ">>> plus personne")
        if e["present"]:
            sourires += e["sourire"] > 0.5
            bailles += e["baille"] > 0.55
        if t - dernier >= 0.5:
            dernier = t
            if e["present"]:
                print(f"x {e['x']:+.2f}  y {e['y']:+.2f}  sourire {e['sourire']:.2f}  "
                      f"baille {e['baille']:.2f}  yeux {e['yeux']:.2f}")
        if cv2 is not None:
            img = cv2.cvtColor(np.frombuffer(octets, np.uint8).reshape(H, L, 3), cv2.COLOR_RGB2BGR)
            img = cv2.resize(cv2.flip(img, 1), (L * 2, H * 2))
            vert = (136, 255, 43)
            if e["present"]:
                px, py = int((e["x"] + 1) / 2 * L * 2), int((e["y"] + 1) / 2 * H * 2)
                cv2.circle(img, (px, py), 10, vert, 2)
                lignes = [f"sourire {e['sourire']:.2f}", f"baille  {e['baille']:.2f}", f"yeux    {e['yeux']:.2f}"]
            else:
                lignes = ["personne"]
            for i, txt in enumerate(lignes):
                cv2.putText(img, txt, (12, 30 + 26 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.7, vert, 2)
            cv2.imshow("Phospho te regarde (essai)", img)
            if cv2.waitKey(1) & 0xFF in (27, ord("q")):
                break
    flux.fermer()
    if cv2 is not None:
        cv2.destroyAllWindows()
    print(f"fini. images avec sourire : {sourires}, avec bouche grande ouverte : {bailles}")


def main():
    args = sys.argv[1:]
    nom = args[args.index("--camera") + 1] if "--camera" in args else "4K"
    camera = trouver_camera(nom)
    if not camera:
        print(f"caméra « {nom} » introuvable (python3 list_cameras.py donne les noms)")
        return 1
    if "--photo" in args:
        modele = args[args.index("--modele") + 1] if "--modele" in args else "qwen3-vl:8b-instruct"
        print("photo dans 2 s...")
        fichier = prendre_photo(camera, PHOTO)
        print("photo :", fichier)
        debut = time.time()
        r = decrire(fichier, modele)
        print(json.dumps(r, ensure_ascii=False, indent=2))
        print(f"({time.time() - debut:.0f} s avec {modele})")
        return 0
    if not MODELE_VISAGE.is_file():
        print("modèle du visage absent :", MODELE_VISAGE)
        return 1
    regard(camera)
    return 0


if __name__ == "__main__":
    sys.exit(main())
