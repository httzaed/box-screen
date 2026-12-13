"""Essai de Pocket TTS (Kyutai) pour la voix de Phospho, en français, puis le filtre hologramme par-dessus.

Tourne dans .phospho-voix/ (pip install pocket-tts), sur le processeur : la carte graphique reste libre.
  .phospho-voix/Scripts/python.exe voix_kyutai.py           les phrases d'essai
  .phospho-voix/Scripts/python.exe voix_kyutai.py --cuda    la même chose sur la carte graphique
  .phospho-voix/Scripts/python.exe voix_kyutai.py "texte"   une phrase à toi
  .phospho-voix/Scripts/python.exe voix_kyutai.py --voix excite3,excite4   seulement ces extraits
  .phospho-voix/Scripts/python.exe voix_kyutai.py --estelle  ajoute la voix estelle (pas essayée sinon)

Chaque humeur ne dit que les phrases qui vont avec elle (HUMEURS) : pas de phrase contente avec une voix agacée.

Voix essayées :
  - estelle, la voix française du catalogue de Kyutai ;
  - chaque fichier son de voix_essais/refs/ (wav, m4a, mp3...) : un extrait d'une dizaine de secondes par humeur,
    par exemple calme.m4a, excite.m4a, agace.m4a. Kyutai copie la voix ET le ton de l'extrait.
Sortie : voix_essais/kyutai/<voix>__<phrase>.wav et la même en hologramme (<voix>__<phrase>__holo.wav).
"""
import inspect
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent
ESSAIS = ROOT / "voix_essais"
REFS = ESSAIS / "refs"
SORTIE = ESSAIS / "kyutai"

sys.path.insert(0, str(ROOT))
from voix_test import ESSAIS as PHRASES          # noqa: E402  les 5 mêmes phrases que pour Chatterbox
from voix_robot import FILTRES, normaliser       # noqa: E402

HOLO = FILTRES["4_hologramme"]
# Le début du nom de l'extrait (sans les chiffres) -> les phrases d'essai qu'il dit. Autre nom : toutes les phrases.
HUMEURS = {"calme": ["1_calme"], "excite": ["3_content", "2_normal"], "agace": ["4_enerve"]}
SONS = {".wav", ".m4a", ".mp3", ".ogg", ".flac", ".aac", ".webm"}


def ffmpeg():
    for chemin in (shutil.which("ffmpeg"), ROOT / ".phospho-ia" / "Scripts" / "ffmpeg.exe"):
        if chemin and Path(chemin).exists():
            return str(chemin)
    return None


def en_wav(fichier):
    """Kyutai veut du wav : les autres formats sont convertis à côté (refs/wav/)."""
    if fichier.suffix.lower() == ".wav":
        return fichier
    sortie = REFS / "wav" / (fichier.stem + ".wav")
    if not sortie.exists() or sortie.stat().st_mtime < fichier.stat().st_mtime:
        exe = ffmpeg()
        if not exe:
            raise SystemExit(f"Pas de ffmpeg pour convertir {fichier.name} : enregistre-le en .wav")
        sortie.parent.mkdir(exist_ok=True)
        subprocess.run([exe, "-y", "-loglevel", "error", "-i", str(fichier), "-ac", "1", "-ar", "24000", str(sortie)],
                       check=True)
    return sortie


def charger(device):
    from pocket_tts import TTSModel
    params = inspect.signature(TTSModel.load_model).parameters
    if "language" in params:
        try:
            modele = TTSModel.load_model(language="french")
        except Exception as exc:
            raise SystemExit(f"Le modèle français ne se charge pas : {exc}\n"
                             "Envoie ce message à Claude. S'il parle d'accès refusé (gated, 401, 403) : "
                             "accepte les conditions sur https://huggingface.co/kyutai/pocket-tts "
                             "puis lance : .phospho-voix/Scripts/hf.exe auth login")
    else:
        print("Attention : cette version de pocket-tts ne choisit pas la langue :", list(params))
        modele = TTSModel.load_model()
    if device == "cuda":
        modele = modele.to("cuda")
    return modele


def main():
    args, choix = [], None
    reste = sys.argv[1:]
    while reste:
        a = reste.pop(0)
        if a == "--voix" and reste:
            choix = {v.strip() for v in reste.pop(0).split(",") if v.strip()}
        elif not a.startswith("--"):
            args.append(a)
    device = "cuda" if "--cuda" in sys.argv else "cpu"
    SORTIE.mkdir(parents=True, exist_ok=True)
    REFS.mkdir(parents=True, exist_ok=True)

    debut = time.time()
    modele = charger(device)
    print(f"Pocket TTS chargé en {time.time() - debut:.1f} s ({device})")

    voix = {"estelle": "estelle"} if "--estelle" in sys.argv else {}
    for f in sorted(REFS.iterdir()):
        if f.is_file() and f.suffix.lower() in SONS and (choix is None or f.stem in choix):
            voix[f.stem] = str(en_wav(f))
    if not voix:
        raise SystemExit(f"Aucun extrait à essayer dans {REFS}" + (f" parmi {sorted(choix)}" if choix else ""))

    toutes = [(nom, texte) for nom, texte, *_ in PHRASES]
    for nom_voix, source in voix.items():
        humeur = nom_voix.rstrip("0123456789")
        if args:
            phrases = [("perso", " ".join(args))]
        elif humeur in HUMEURS:
            phrases = [(n, t) for n, t in toutes if n in HUMEURS[humeur]]
        else:
            phrases = toutes
        try:
            etat = modele.get_state_for_audio_prompt(source)
        except Exception as exc:
            print(f"{nom_voix} : voix refusée ({type(exc).__name__}: {str(exc)[:200]})")
            continue
        for nom, texte in phrases:
            debut = time.time()
            son = modele.generate_audio(etat, texte)
            son = son.detach().cpu().numpy() if hasattr(son, "detach") else np.asarray(son)
            son = son.astype(np.float64).squeeze()
            calcul = time.time() - debut
            sr = modele.sample_rate
            base = SORTIE / f"{nom_voix}__{nom}"
            sf.write(f"{base}.wav", normaliser(son), sr)
            sf.write(f"{base}__holo.wav", normaliser(HOLO(son, sr)), sr)
            print(f"{base.name:40s} {len(son) / sr:4.1f} s de voix, calculée en {calcul:4.1f} s")
    print("Les fichiers sont dans", SORTIE)


if __name__ == "__main__":
    main()
