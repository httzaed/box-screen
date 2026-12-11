"""Installer un chantier dans son environnement Python 3.12 sous Windows."""
import argparse
import subprocess
import sys
import venv

from ia_workers import ENV, PYTHON, ROOT, model_env

PACKAGES = {
    "karaoke": ["stable-ts", "demucs", "faster-whisper", "yt-dlp[default]", "imageio-ffmpeg"],
    "voix": ["sounddevice", "numpy", "faster-whisper", "openwakeword", "piper-tts", "lingua-language-detector",
             "livekit"],  # livekit : annuleur d'écho WebRTC (musique des enceintes)
    "vue": ["mediapipe", "numpy", "imageio-ffmpeg"],   # les yeux de Phospho (vue_worker.py), sur le processeur
}                                                       # (mediapipe apporte OpenCV : la reconnaissance s'en sert)
# Le modèle du visage de MediaPipe (Face Landmarker), rangé dans .phospho-ia/models
VISAGE_URL = ("https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/"
              "float16/1/face_landmarker.task")


BIG_WHISPER = "large-v3-turbo"     # le même nom que BIG_MODEL dans voice_worker.py


def whisper():
    """Télécharge le gros Whisper des demandes (environ 1,6 Go). voice_worker.py le charge au prochain lancement."""
    if not (ENV / "voix.ready").is_file():
        raise RuntimeError("Atelier voix absent : lance d'abord py -3.12 ia_setup.py voix")
    code = f"from faster_whisper import download_model\nprint(download_model({BIG_WHISPER!r}))\n"
    subprocess.run([str(PYTHON), "-c", code], check=True, env=model_env(), cwd=ENV)
    print("Whisper", BIG_WHISPER, "téléchargé. Relance le launcher pour l'utiliser.")


def update():
    """Met yt-dlp à jour dans l'atelier : YouTube change souvent, et un yt-dlp ancien se fait refuser (erreur 403)."""
    if not PYTHON.exists():
        raise RuntimeError("Atelier absent : lance d'abord py -3.12 ia_setup.py karaoke")
    # [default] ajoute yt-dlp-ejs, le solveur des défis JS de YouTube (il lui faut aussi deno)
    subprocess.run([str(PYTHON), "-m", "pip", "install", "-U", "yt-dlp[default]"], check=True)
    print("yt-dlp à jour.")


def analyse():
    """Ajoute librosa à l'atelier karaoké : l'analyse de la structure sonore (analyse_calcul.py) en a besoin.
    align_worker.py la prend en compte à son prochain lancement (relancer le launcher)."""
    if not PYTHON.exists() or not (ENV / "karaoke.ready").is_file():
        raise RuntimeError("Atelier karaoké absent : lance d'abord py -3.12 ia_setup.py karaoke")
    subprocess.run([str(PYTHON), "-m", "pip", "install", "librosa"], check=True)
    check = "import librosa, sklearn, scipy.signal\nfrom demucs.pretrained import get_model\nget_model('htdemucs')\n"
    subprocess.run([str(PYTHON), "-c", check], check=True, env=model_env(), cwd=ENV)
    print("Analyse prête. Relance le launcher pour qu'elle démarre.")


def install(name):
    if sys.version_info[:2] != (3, 12):
        raise RuntimeError("Utilise Python 3.12 : py -3.12 ia_setup.py " + name)
    if not PYTHON.exists():
        venv.create(ENV, with_pip=True)
    ready = ENV / (name + ".ready")
    pending = ENV / (name + ".installing")
    pending.touch()
    ready.unlink(missing_ok=True)
    subprocess.run([str(PYTHON), "-m", "pip", "install", *PACKAGES[name]], check=True)
    if name == "karaoke":
        check = """import shutil, sys, imageio_ffmpeg, stable_whisper, yt_dlp, faster_whisper
from pathlib import Path
from demucs.pretrained import get_model
if not shutil.which('ffmpeg'):
    shutil.copyfile(imageio_ffmpeg.get_ffmpeg_exe(), Path(sys.executable).with_name('ffmpeg.exe'))
get_model('htdemucs')
stable_whisper.load_model('small', device='cpu')
"""
    elif name == "vue":
        check = f"""import shutil, sys, urllib.request, imageio_ffmpeg, numpy
from pathlib import Path
import mediapipe
from mediapipe.tasks.python import vision
if not shutil.which('ffmpeg'):
    shutil.copyfile(imageio_ffmpeg.get_ffmpeg_exe(), Path(sys.executable).with_name('ffmpeg.exe'))
modele = Path({str(ENV / "models" / "face_landmarker.task")!r})
modele.parent.mkdir(parents=True, exist_ok=True)
if not modele.is_file():
    urllib.request.urlretrieve({VISAGE_URL!r}, modele)
# reconnaissance du visage (vue_visage.py) : OpenCV, venu avec mediapipe, et le modele SFace (39 Mo)
import cv2
if not hasattr(cv2, 'FaceRecognizerSF'):
    raise SystemExit('OpenCV trop ancien pour la reconnaissance : ' + cv2.__version__)
sys.path.insert(0, {str(ROOT)!r})
import vue_visage
vue_visage.telecharger_modele()
"""
    else:
        check = """import sounddevice, numpy, onnxruntime, piper, lingua
from livekit.rtc import AudioProcessingModule
from openwakeword.utils import download_models
from faster_whisper import WhisperModel
WhisperModel('small', device='cpu', compute_type='int8')
download_models(model_names=['hey_jarvis'])
"""
    subprocess.run([str(PYTHON), "-c", check], check=True, env=model_env(), cwd=ENV)
    ready.touch()
    pending.unlink(missing_ok=True)
    print("Atelier prêt :", name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chantier", choices=[*PACKAGES, "maj", "whisper", "analyse"],
                        help="karaoke, voix, vue (les yeux de Phospho), maj (met yt-dlp à jour), whisper (gros modèle des demandes) "
                             "ou analyse (librosa, pour l'analyse des morceaux)")
    try:
        chantier = parser.parse_args().chantier
        {"maj": update, "whisper": whisper, "analyse": analyse}.get(chantier, lambda: install(chantier))()
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Installation incomplète : {exc}") from exc
