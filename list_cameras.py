"""Liste les caméras branchées et prend une photo avec chacune.

Usage : python3 list_cameras.py
Photos rangées dans cameras_test/ (les .jpg sont ignorés par git).
ffmpeg : celui du PATH, sinon celui de .phospho-ia/Scripts.
"""
import os
import re
import shutil
import subprocess
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
DOSSIER = os.path.join(ICI, "cameras_test")
# ffmpeg vient avec l'atelier IA (.phospho-ia), comme pour align_worker.py
FFMPEG = shutil.which("ffmpeg") or next(
    (p for p in [os.path.join(ICI, ".phospho-ia", "Scripts", "ffmpeg.exe")] if os.path.exists(p)), None)


def lister():
    """Renvoie [(nom, nom_unique)] des caméras vues par DirectShow."""
    sortie = subprocess.run(
        [FFMPEG, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    ).stderr
    cameras = []
    en_attente = None
    for ligne in sortie.splitlines():
        m = re.search(r'"(.+)" \(video\)', ligne)
        if m:
            en_attente = m.group(1)
            continue
        m = re.search(r'Alternative name "(.+)"', ligne)
        if m and en_attente:
            cameras.append((en_attente, m.group(1)))
            en_attente = None
    if en_attente:
        cameras.append((en_attente, en_attente))
    return cameras


def photo(nom_unique, fichier):
    """Filme 2 s (le temps que l'exposition se règle) et garde la dernière image."""
    r = subprocess.run(
        [FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
         "-f", "dshow", "-i", "video=" + nom_unique,
         "-t", "2", "-update", "1", "-q:v", "2", fichier],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return r.returncode == 0 and os.path.exists(fichier), r.stderr.strip()


def main():
    if not FFMPEG:
        print("ffmpeg introuvable (ni dans le PATH, ni dans .phospho-ia).")
        return 1
    cameras = lister()
    if not cameras:
        print("Aucune caméra trouvée.")
        return 1
    os.makedirs(DOSSIER, exist_ok=True)
    for i, (nom, unique) in enumerate(cameras, 1):
        fichier = os.path.join(DOSSIER, f"camera_{i}.jpg")
        ok, err = photo(unique, fichier)
        print(f"{i}. {nom}")
        print(f"   id : {unique}")
        print(f"   photo : {fichier if ok else 'échec'}")
        if not ok and err:
            print(f"   erreur : {err.splitlines()[-1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
