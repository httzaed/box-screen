"""Pistes du mixeur G915, préparées à la demande par l'atelier karaoké."""
import os
from pathlib import Path
import re
import threading
import time
import uuid

DIR = Path(__file__).resolve().parent / "analyses" / "mixage"
PISTES = ("vocals", "bass", "drums", "other")
TRAMES_PAR_BLOC_OGG = 8192
VIDEO = re.compile(r"[A-Za-z0-9_-]{11}")
_lock = threading.Lock()
_demande = {}


class GPUIndisponible(RuntimeError):
    """Le mixeur a besoin de CUDA pour préparer de nouvelles pistes."""


def piste(video, nom):
    if not VIDEO.fullmatch(video) or nom not in PISTES:
        return None
    f = DIR / video / (nom + ".ogg")
    return f if f.is_file() else None


def demander(m):
    video = (m or {}).get("video_id") or ""
    duree = (m or {}).get("duration") or 0
    if not VIDEO.fullmatch(video) or not 0 < duree <= 600:
        return {"message": "Lance un morceau YouTube de dix minutes maximum."}
    with _lock:
        if _demande.get("video_id") != video or _demande.get("erreur"):
            _demande.clear()
            _demande.update(video_id=video, duration=duree, artist=m["artist"], title=m["title"])
        _demande["ouvrir"] = time.monotonic() + 8
        return {"video": video, "message": "Ouvre l’onglet YouTube pour utiliser le mixeur."}


def ouvrir(video):
    with _lock:
        if not video or _demande.get("video_id") != video:
            return False
        return _demande.pop("ouvrir", 0) > time.monotonic()


def etat(video):
    if all(piste(video, nom) for nom in PISTES):
        return "prêt"
    with _lock:
        if _demande.get("video_id") != video:
            return "Demande ce morceau depuis le dashboard."
        return _demande.get("erreur") or ("Séparation en cours…" if _demande.get("id")
                                         else "En attente de l’atelier audio…")


def job():
    with _lock:
        if not _demande or _demande.get("termine") or _demande.get("erreur"):
            return None
        vid = _demande["video_id"]
        if all(piste(vid, nom) for nom in PISTES):
            _demande["termine"] = True
            return None
        if _demande.get("bail", 0) > time.monotonic():
            return None
        import karaoke_align
        if karaoke_align.in_game():
            return None
        token = uuid.uuid4().hex
        _demande.update(id=token, bail=time.monotonic() + 30)
        return {k: _demande[k] for k in ("video_id", "title", "artist", "duration", "id")} | {"kind": "mixage"}


def heartbeat(token):
    with _lock:
        if not token or token != _demande.get("id"):
            return False
        import karaoke_align
        if karaoke_align.in_game():
            _demande.pop("id")
            _demande.pop("bail")
            return False
        _demande["bail"] = time.monotonic() + 30
        return True


def finish(body):
    with _lock:
        if not body.get("id") or body["id"] != _demande.get("id"):
            return False
        if body.get("error"):
            _demande["erreur"] = body["error"]
        else:
            _demande["termine"] = True
        return True


def ecrire_piste(path, samples, sr):
    """Limite la taille de chaque appel à l'encodeur Vorbis sous Windows."""
    import soundfile as sf
    with sf.SoundFile(path, "w", samplerate=sr, channels=samples.shape[1], subtype="VORBIS") as sortie:
        for debut in range(0, len(samples), TRAMES_PAR_BLOC_OGG):
            sortie.write(samples[debut:debut + TRAMES_PAR_BLOC_OGG])


def fabriquer(job, directory):
    import torch
    if not torch.cuda.is_available():
        raise GPUIndisponible("CUDA indisponible. Réessaie quand la carte NVIDIA sera disponible.")

    from tempfile import TemporaryDirectory
    from align_worker import download_audio
    from analyse_calcul import separer_stereo

    path, source = download_audio(job, directory)
    if source != job["video_id"] or not VIDEO.fullmatch(source):
        raise ValueError("Version YouTube différente.")
    _, sources, noms, sr = separer_stereo(path, device="cuda")
    DIR.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=DIR) as tmp:
        paquet = Path(tmp) / "pistes"
        paquet.mkdir()
        for nom in PISTES:
            samples = sources[noms.index(nom)].cpu().numpy().T
            ecrire_piste(paquet / (nom + ".ogg"), samples, sr)
        # Un lecteur voit les quatre pistes ensemble, même après une interruption.
        destination = DIR / source
        try:
            paquet.rename(destination)
        except FileExistsError:
            # Un paquet ancien incomplet se répare piste par piste.
            for f in paquet.iterdir():
                if not (destination / f.name).is_file():
                    os.replace(f, destination / f.name)
