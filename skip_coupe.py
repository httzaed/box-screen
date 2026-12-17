"""Coupe les phrases de Skip dans un morceau (atelier IA seulement, lancé par align_worker.py ; voir skip_voix.py).

La voix seule vient de demucs (analyse_calcul.separer_stereo, sur la carte graphique). Chaque phrase est coupée là où
la voix se tait vraiment : l'heure calée tombe souvent avant la fin d'un mot tenu (essai du 17 décembre avec Hedi).
Test : python3 -m unittest test_skip_coupe (il faut numpy)
"""
import os
from pathlib import Path
import shutil
import subprocess

import numpy as np

PAS = 0.02              # s : finesse de l'écoute
CALME_DB = 14           # une voix qui tombe de 14 dB sous le niveau de la phrase : elle a fini
CALME_S = 0.12          # et elle doit rester basse ce temps-là (sinon c'est un trou entre deux mots)
APRES = 1.6             # s : jusqu'où on laisse finir la phrase après l'heure calée
AVANT = 0.5             # s : jusqu'où on remonte pour ne pas manger le début


def bornes(mono, sr, t0, t1):
    """Où couper vraiment. L'alignement finit souvent avant la voix (une note tenue, une dernière syllabe) :
    on avance jusqu'à ce qu'elle se taise. Si elle enchaîne sans respirer : le creux le plus bas juste après."""
    n = int(sr * PAS)
    fin = len(mono) // n
    niveau = 20 * np.log10(np.sqrt((mono[:fin * n].reshape(-1, n) ** 2).mean(axis=1)) + 1e-6)
    i0, i1 = min(fin - 1, max(0, round(t0 / PAS))), min(fin - 1, max(1, round(t1 / PAS)))
    phrase_db = 10 * np.log10((10 ** (niveau[i0:i1 + 1] / 10)).mean())
    calme = niveau < phrase_db - CALME_DB
    tenu = round(CALME_S / PAS)

    def cherche(cases, suite):
        for k in cases:
            if calme[suite(k)].all():
                return k
        return None

    j = cherche(range(max(i0 + 1, i1 - 2), min(fin - tenu, i1 + round(APRES / PAS))), lambda k: slice(k, k + tenu))
    if j is None:
        a, b = max(i0 + 1, i1 - 2), min(fin, i1 + round(0.6 / PAS))
        j = a + int(np.argmin(niveau[a:b]))
    else:
        j += 3                                       # un peu de la queue de la voix
    i = cherche(range(i0 + 2, max(tenu, i0 - round(AVANT / PAS)), -1), lambda k: slice(k - tenu, k))
    if i is None:
        a, b = max(0, i0 - round(0.3 / PAS)), i0 + 3
        i = a + int(np.argmin(niveau[a:b]))
    else:
        i = max(0, i - 2)
    return i * n, min(len(mono), (j + 1) * n)


def couper(voix, sr, t0, t1):
    """voix : (canaux, échantillons). Renvoie le bout, avec des fondus courts et un volume égal pour tous."""
    i, j = bornes(voix.mean(axis=0), sr, t0, t1)
    bout = voix[:, i:j].astype(np.float32).copy()
    if bout.shape[1] < sr * 0.3:
        raise ValueError("passage trop court")
    fi, fo = int(sr * 0.015), int(sr * 0.10)
    bout[:, :fi] *= np.linspace(0, 1, fi)
    bout[:, -fo:] *= np.linspace(1, 0, fo)
    rms = float(np.sqrt((bout ** 2).mean()))
    if rms < 1e-4:
        raise ValueError("pas de voix à cet endroit")
    bout *= min(0.12 / rms, 0.95 / float(np.abs(bout).max()))
    return bout


def en_ogg(bout, sr, sortie, run=subprocess.run):
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    erreur = ""
    for options in (["-c:a", "libopus", "-b:a", "96k"], ["-c:a", "libvorbis", "-q:a", "4"]):   # libopus manque parfois
        done = run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "f32le", "-ar", str(sr),
                    "-ac", str(bout.shape[0]), "-i", "-", "-ar", "48000", *options, "-f", "ogg", str(sortie)],
                   input=bout.T.astype("<f4").tobytes(), capture_output=True, creationflags=flags)
        if done.returncode == 0 and Path(sortie).is_file() and Path(sortie).stat().st_size > 0:
            return
        erreur = done.stderr.decode("utf-8", "replace").strip()[-200:]
    raise RuntimeError("ffmpeg : " + (erreur or "rien écrit"))


def fabriquer(job, chemin, directory, separer=None):
    """Coupe toutes les phrases du travail, range le dossier d'un coup. Renvoie {"phrases": {"<ligne>": durée}}."""
    if separer is None:
        from analyse_calcul import separer_stereo as separer
    _, pistes, noms, sr = separer(chemin)
    voix = pistes[noms.index("vocals")].cpu().numpy()
    neuf = Path(directory) / "phrases"
    neuf.mkdir()
    durees = {}
    for p in job["phrases"]:
        d0 = max(0, int((p["t0"] - 2) * sr))
        autour = voix[:, d0:int((p["t1"] + 4) * sr)]
        try:
            bout = couper(autour, sr, p["t0"] - d0 / sr, p["t1"] - d0 / sr)
        except ValueError:
            continue                                        # pas de voix ici : une phrase de moins
        en_ogg(bout, sr, neuf / f"{int(p['i'])}.ogg")
        durees[str(int(p["i"]))] = round(bout.shape[1] / sr, 2)
    if not durees:
        raise ValueError("Aucune phrase audible")
    sortie = Path(job["sortie"])
    sortie.mkdir(parents=True, exist_ok=True)
    for f in neuf.iterdir():
        tmp = sortie / (f.name + ".part")
        shutil.copyfile(f, tmp)
        os.replace(tmp, sortie / f.name)
    return {"phrases": durees}
