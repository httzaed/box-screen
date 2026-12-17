"""Aligne un morceau dans un processus qui peut être arrêté au lancement du jeu.

Fait aussi les extraits de 15 s (extraits.py, route /api/extraits/...) : même bail, même calcul à part.
Un extrait passe avant le karaoké : il ne prend que quelques secondes, même quand le PC est utilisé.
Et l'analyse de la structure sonore (analyse_son.py, route /api/analyse/...), entre les extraits et le karaoké,
seulement si librosa est installé (py -3.12 ia_setup.py analyse).
Et les phrases de Skip (skip_voix.py, route /api/skip/...), juste avant l'analyse."""
import json
import os
from contextlib import redirect_stderr
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import warnings
from urllib.request import Request, urlopen
from urllib.error import HTTPError

# Pas de barres de progression ni d'avertissements à chaque ligne dans launcher-watchdog.log :
# stable-ts affiche « Adjustment » même avec verbose=None, et « Failed to align the last N words »
# est déjà traité (la ligne garde son minutage estimé). Hérité par le sous-processus de calcul.
os.environ["TQDM_DISABLE"] = "1"
# Le rattrapage du karaoké tourne en fond pendant des heures : peu de cœurs, et la priorité la plus basse
# (voir start_calculation), pour que le jeu, la voix et le reste passent toujours avant.
CORES = max(1, (os.cpu_count() or 4) // 4)
for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(_var, str(CORES))
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
warnings.filterwarnings("ignore", category=UserWarning)

from karaoke_align import clean


def api(route, body=None, base="align"):
    data = json.dumps(body).encode() if body is not None else None
    request = Request(f"http://127.0.0.1:7420/api/{base}/" + route, data=data,
                      headers={"Content-Type": "application/json"})
    # Une réservation de morceau n'est pas rejouée. Les appels suivants
    # portent son identifiant et peuvent être retentés avant la fin du bail de 30 s.
    attempts = 3 if route in ("heartbeat", "result") else 1
    for attempt in range(attempts):
        try:
            with urlopen(request, timeout=5) as response:
                return json.load(response)
        except (OSError, ValueError) as exc:
            client_error = isinstance(exc, HTTPError) and 400 <= exc.code < 500
            if client_error or attempt + 1 == attempts:
                raise OSError(f"API locale /{base}/{route} : {exc}") from exc


# Ce qui encombre un titre YouTube et gêne la recherche de la version audio
JUNK = re.compile(r"[\(\[][^\)\]]*(clip|officiel|official|video|vidéo|visuali[sz]er|lyrics?|paroles|audio|"
                  r"hd|hq|4k|live|session|color|music)[^\)\]]*[\)\]]", re.I)


def search_terms(artist, title):
    base = " ".join(JUNK.sub(" ", title).split()) or title
    return [f"{artist} {base} audio", f"{artist} {base}", f"{artist} {base} topic"]


def pick_url(ydl, job):
    """La vidéo écoutée si on la connaît, sinon une version de la même durée (à 2 s près)."""
    vid = job.get("video_id") or ""
    if re.fullmatch(r"[a-zA-Z0-9_-]{11}", vid):
        try:
            info = ydl.extract_info("https://www.youtube.com/watch?v=" + vid, download=False)
            if info.get("duration") and abs(info["duration"] - job["duration"]) <= 2:
                return info["webpage_url"]
        except Exception:
            pass                                   # vidéo retirée ou privée : on cherche une autre version
    seen = set()
    for query in search_terms(job["artist"], job["title"]):
        found = ydl.extract_info("ytsearch6:" + query, download=False).get("entries") or []
        for e in found:
            if not e or e.get("id") in seen:
                continue
            seen.add(e.get("id"))
            if e.get("duration") and abs(e["duration"] - job["duration"]) <= 2:
                return e["webpage_url"]
    raise ValueError("Aucune version de la bonne durée")


def word_times(line, pieces):
    """Heures de chaque mot de la ligne (découpage par espaces) à partir des morceaux renvoyés par
    l'alignement, qui découpe parfois autrement (« j'ai » en « j' » + « ai », ponctuation collée…).

    pieces : [(texte, début, fin)]. On repère chaque morceau dans la ligne, dans l'ordre, puis chaque mot
    prend le début de son premier caractère minuté et la fin du dernier. None si un mot reste sans heure."""
    at = [None] * len(line)
    pos = 0
    folded = line.casefold()
    for text, t0, t1 in pieces:
        piece = text.strip().casefold()
        if not piece:
            continue
        k = folded.find(piece, pos)
        if k < 0:
            continue                               # morceau introuvable : les autres suffisent souvent
        for c in range(k, k + len(piece)):
            at[c] = (t0, t1)
        pos = k + len(piece)
    out = []
    for m in re.finditer(r"\S+", line):
        times = [at[c] for c in range(m.start(), m.end()) if at[c] is not None]
        if not times:
            return None
        out.append([m.start(), m.end(), min(t for t, _ in times), max(t for _, t in times)])
    return out


class AudioDownloadError(ValueError):
    pass


def download_audio(job, directory):
    opts = {"quiet": True, "noprogress": True, "noplaylist": True, "format": "bestaudio/best",
            "outtmpl": str(Path(directory) / "audio.%(ext)s"),
            "js_runtimes": {"deno": {}, "node": {}},
            "socket_timeout": 15, "retries": 1, "extractor_retries": 1,
            "remote_components": ["ejs:github"]}
    cookies = Path(__file__).resolve().with_name("cookies.txt")
    if cookies.is_file():
        opts["cookiefile"] = str(cookies)
    try:
        from yt_dlp import YoutubeDL

        with YoutubeDL(opts) as ydl:
            url = ("https://www.youtube.com/watch?v=" + job["video_id"]
                   if job.get("kind") == "mixage" else pick_url(ydl, job))
            info = ydl.extract_info(url, download=True)
            if abs(info["duration"] - job["duration"]) > 2:
                raise ValueError("Durée différente")
            return ydl.prepare_filename(info), info["id"]
    except Exception as exc:
        raise AudioDownloadError(str(exc)) from exc


def align(job, directory):
    path, source = download_audio(job, directory)
    # Les avertissements utiles de yt-dlp restent visibles. Seules les barres
    # de progression de stable-ts et les messages du modèle sont absorbés.
    with open(os.devnull, "w", encoding="utf-8") as quiet, redirect_stderr(quiet):
        return align_audio(job, path, source)


def align_audio(job, path, source):
    import torch
    torch.set_num_threads(CORES)
    import stable_whisper
    import whisper
    sr = whisper.audio.SAMPLE_RATE
    model = stable_whisper.load_model("small")
    audio = whisper.load_audio(path)
    duration = len(audio) / sr
    voice = vocals(path, audio, sr)
    # Où tombe chaque ligne dans cet audio : heure LRC × vitesse + décalage, les réglages qui servent
    # déjà à afficher les paroles de ce morceau (audio = lrc × speed + offset, voir lyrics_source).
    offset, speed = float(job.get("offset") or 0.0), float(job.get("speed") or 1.0)
    pad = 1.5 if job.get("calibrated") else 4.0
    lines = [(i, t * speed + offset, clean(raw)) for i, (t, raw) in enumerate(job["lines"]) if clean(raw)]
    # Langue : sur une partie chantée, après l'intro.
    start = int(max(0.0, lines[0][1]) * sr)
    mel = whisper.log_mel_spectrogram(whisper.pad_or_trim(voice[start:])).to(model.device)
    _, probabilities = model.detect_language(mel)
    language = max(probabilities, key=probabilities.get)
    output = {}
    # Ligne par ligne, chacune dans sa fenêtre : l'alignement ne peut plus se perdre sur tout le morceau
    # (refrains répétés, longs passages instrumentaux).
    for k, (i, at, line) in enumerate(lines):
        nxt = lines[k + 1][1] if k + 1 < len(lines) else at + 8
        w0 = max(0.0, at - pad)
        # +1 s après la marge : une ligne chantée déborde souvent sur l'heure LRC de la suivante
        w1 = min(duration, max(at + 1.0, min(nxt, at + 12)) + pad + 1.0)
        if w1 - w0 < 0.5:
            continue
        clip = voice[int(w0 * sr):int(w1 * sr)]
        words = align_line(model, clip, line, language, w0)
        if words:                                  # sinon cette ligne garde le minutage estimé
            output[str(i)] = words
    return {"source": source, "duration": duration, "lines": output}


def align_line(model, clip, line, language, start):
    def measure(**options):
        try:
            result = model.align(clip, line, language=language, regroup=False, vad=False, verbose=None, **options)
        except Exception:
            return None
        if result:
            pieces = [(w.word, w.start + start, w.end + start) for seg in result.segments for w in seg.words]
            return word_times(line, pieces)
        return None

    words = measure()
    if words and len(words) > 1 and words[0][2] == words[0][3] and all(t0 < t1 for _, _, t0, t1 in words[1:]):
        # Le découpage préalable peut réduire le premier mot à zéro. Un second
        # passage donne son début si la fin mesurée reste proche du repère initial.
        retry = measure(presplit=False)
        end = words[0][3]
        if retry and 0.05 <= end - retry[0][2] <= 0.6 and abs(end - retry[0][3]) <= 0.2:
            words[0][2] = retry[0][2]
    return words


def vocals(path, audio, sr):
    """La voix seule (demucs), une fois pour tout le morceau ; le mix complet si demucs échoue."""
    try:
        from stable_whisper.audio.demucs import demucs_audio
        out = demucs_audio(path, output_sr=sr, verbose=None)
        voice = out.cpu().numpy() if hasattr(out, "cpu") else out
        voice = voice.reshape(-1).astype("float32")
        return voice if len(voice) else audio
    except Exception as exc:
        print(f"[Karaoké] demucs indisponible, alignement sur le mix complet : {exc}", flush=True)
        return audio


# ── Extraits (début du morceau, silence du départ sauté) ─────────────────────

SILENCE_DB = -45        # en dessous : silence
SILENCE_MIN = 0.3       # s : silence assez long pour compter
SILENCE_MAX = 60        # s : on ne cherche le début que dans la première minute


def silence_debut(ffmpeg_log):
    """Heure où le son commence, d'après la sortie de silencedetect. 0 si le morceau commence tout de suite.
    ValueError si la première minute n'est que du silence."""
    starts = [float(x) for x in re.findall(r"silence_start: (-?[0-9.]+)", ffmpeg_log)]
    ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", ffmpeg_log)]
    if not starts or starts[0] > 0.05:
        return 0.0
    if not ends:
        raise ValueError("Pas de son dans la première minute")
    return round(ends[0], 2)


def ffmpeg_coupe(source, debut, longueur, sortie, codec):
    """La commande qui coupe l'extrait : fondu court au début, fondu d'1 s à la fin, même volume pour tous."""
    filtre = (f"afade=t=in:d=0.05,afade=t=out:st={max(0.0, longueur - 1):g}:d=1,"
              "loudnorm=I=-16:TP=-1.5:LRA=11")
    options = ["-c:a", "libopus", "-b:a", "96k"] if codec == "opus" else ["-c:a", "libvorbis", "-q:a", "4"]
    return ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{debut:g}", "-t", f"{longueur:g}",
            "-i", str(source), "-af", filtre, "-ar", "48000", "-ac", "2", *options, "-f", "ogg", str(sortie)]


def extrait(job, directory, run=subprocess.run):
    path, source = download_audio(job, directory)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    detect = run(["ffmpeg", "-hide_banner", "-nostats", "-t", str(SILENCE_MAX), "-i", str(path), "-af",
                  f"silencedetect=noise={SILENCE_DB}dB:d={SILENCE_MIN}", "-f", "null", "-"],
                 capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=flags)
    debut = silence_debut(detect.stderr or "")
    longueur = float(job.get("longueur") or 15)
    part = Path(directory) / "extrait.ogg"
    erreur = ""
    for codec in ("opus", "vorbis"):                 # libopus manque dans certains ffmpeg
        done = run(ffmpeg_coupe(path, debut, longueur, part, codec), capture_output=True, text=True,
                   encoding="utf-8", errors="replace", creationflags=flags)
        if done.returncode == 0 and part.is_file() and part.stat().st_size > 0:
            break
        erreur = (done.stderr or "").strip().splitlines()[-1:] or [f"code {done.returncode}"]
        erreur = erreur[0]
    else:
        raise RuntimeError("ffmpeg : " + erreur)
    sortie = Path(job["sortie"])
    tmp = sortie.with_name(sortie.name + ".part")
    shutil.copyfile(part, tmp)
    os.replace(tmp, sortie)
    return {"source": source, "debut": debut, "duree": longueur}


# ── Analyse de la structure sonore (analyse_calcul.py) ──────────────────────

def analyse(job, directory):
    path, source = download_audio(job, directory)
    import analyse_calcul
    with open(os.devnull, "w", encoding="utf-8") as quiet, redirect_stderr(quiet):
        data = analyse_calcul.analyser(path)
    data.update(source=source, artist=job["artist"], title=job["title"])
    sortie = Path(job["sortie"])
    tmp = sortie.with_name(sortie.name + ".part")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, sortie)
    return {"source": source, "duree": data["duree"]}


# ── La voix de Skip (skip_voix.py, skip_coupe.py) ───────────────────────────

def phrases_skip(job, directory):
    path, source = download_audio(job, directory)
    if source != job["video_id"]:                    # les heures des phrases ne valent que pour la version calée
        raise AudioDownloadError("La version calée n'est plus sur YouTube")
    import skip_coupe
    with open(os.devnull, "w", encoding="utf-8") as quiet, redirect_stderr(quiet):
        return skip_coupe.fabriquer(job, path, directory)


_ANALYSE_PRETE = None


def analyse_prete():
    """librosa est-il installé dans l'atelier ? Sinon on ne demande pas de travail d'analyse."""
    global _ANALYSE_PRETE
    if _ANALYSE_PRETE is None:
        import importlib.util
        _ANALYSE_PRETE = importlib.util.find_spec("librosa") is not None
        if not _ANALYSE_PRETE:
            print("[Analyse] librosa absent : py -3.12 ia_setup.py analyse", flush=True)
    return _ANALYSE_PRETE


def compute(job, directory):
    if job.get("kind") == "mixage":
        import mixage
        try:
            mixage.fabriquer(job, directory)
            result = {"ok": True}
        except mixage.GPUIndisponible as exc:
            print(f"[Mixage] {exc}", flush=True)
            result = {"error": str(exc)}
        except Exception as exc:
            print(f"[Mixage] {type(exc).__name__}: {exc}", flush=True)
            result = {"error": "Préparation impossible. Vérifie le journal de l’atelier puis réessaie."}
        Path(directory, "result.json").write_text(json.dumps(result), encoding="utf-8")
        return
    if job.get("kind") == "skip":
        try:
            result = phrases_skip(job, directory)
        except Exception as exc:
            stage = "Téléchargement audio" if isinstance(exc, AudioDownloadError) else "Coupe"
            detail = str(exc).strip() or type(exc).__name__
            print(f"[Skip] {stage} · {job['artist']} - {job['title']} : {detail[:1800]}", flush=True)
            result = {"error": f"{stage} : {detail.splitlines()[0]}"[:240]}
        Path(directory, "result.json").write_text(json.dumps(result), encoding="utf-8")
        return
    if job.get("kind") == "analyse":
        try:
            result = analyse(job, directory)
        except Exception as exc:
            stage = "Téléchargement audio" if isinstance(exc, AudioDownloadError) else "Analyse"
            detail = str(exc).strip() or type(exc).__name__
            print(f"[Analyse] {stage} · {job['artist']} - {job['title']} : {detail[:1800]}", flush=True)
            result = {"error": f"{stage} : {detail.splitlines()[0]}"[:240]}
        Path(directory, "result.json").write_text(json.dumps(result), encoding="utf-8")
        return
    if job.get("kind") == "extrait":
        try:
            result = extrait(job, directory)
        except Exception as exc:
            stage = "Téléchargement audio" if isinstance(exc, AudioDownloadError) else "Coupe"
            detail = str(exc).strip() or type(exc).__name__
            print(f"[Extraits] {stage} · {job['artist']} - {job['title']} : {detail[:1800]}", flush=True)
            result = {"error": f"{stage} : {detail.splitlines()[0]}"[:240]}
        Path(directory, "result.json").write_text(json.dumps(result), encoding="utf-8")
        return
    try:
        result = align(job, directory)
    except Exception as exc:
        stage = "Téléchargement audio" if isinstance(exc, AudioDownloadError) else "Alignement"
        detail = str(exc).strip() or type(exc).__name__
        print(f"[Karaoké] {stage} · {job['artist']} - {job['title']} : {detail[:1800]}", flush=True)
        result = {"error": f"{stage} : {detail.splitlines()[0]}"[:240]}
    Path(directory, "result.json").write_text(json.dumps(result), encoding="utf-8")


def start_calculation(job, directory):
    Path(directory, "job.json").write_text(json.dumps(job), encoding="utf-8")
    flags = getattr(subprocess, "IDLE_PRIORITY_CLASS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--calcul", directory],
                            stdin=subprocess.DEVNULL, creationflags=flags)


TAGS = {"mixage": "[Mixage]", "extraits": "[Extraits]", "skip": "[Skip]", "analyse": "[Analyse]", "align": "[Karaoké]"}


def run_one(base, stop):
    """Demande un travail à /api/<base>/job et le fait. Renvoie True si un travail a été pris."""
    job = None
    try:
        job = api("job", base=base)
        if not job:
            return False
        with tempfile.TemporaryDirectory() as directory:
            if not api("heartbeat", {"id": job["id"]}, base=base):
                return True
            child = start_calculation(job, directory)
            try:
                while child.poll() is None:
                    if stop.wait(1) or not api("heartbeat", {"id": job["id"]}, base=base):
                        break
                else:
                    path = Path(directory, "result.json")
                    result = (json.loads(path.read_text(encoding="utf-8")) if path.exists()
                              else {"error": f"Calcul interrompu (code {child.returncode})"})
                    api("result", {**result, "id": job["id"]}, base=base)
            finally:
                if child.poll() is None:
                    child.terminate()
                child.wait()
        return True
    except (OSError, ValueError) as exc:
        title = f" · {job['artist']} - {job['title']}" if job else ""
        print(f"{TAGS[base]} {exc}{title}", flush=True)
        return bool(job)


def run(stop):
    while not stop.is_set():
        # La demande du mixeur passe avant les travaux automatiques.
        for base in ("mixage", "extraits", "skip", "analyse", "align"):
            if stop.is_set():
                break
            if base == "analyse" and not analyse_prete():
                continue
            if run_one(base, stop):
                break
        stop.wait(2)


def wait_for_stop(stop):
    while os.read(sys.stdin.fileno(), 1):
        pass
    stop.set()


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--calcul":
        directory = sys.argv[2]
        compute(json.loads(Path(directory, "job.json").read_text(encoding="utf-8")), directory)
        sys.exit(0)
    stop = threading.Event()
    threading.Thread(target=wait_for_stop, args=(stop,), daemon=True).start()
    run(stop)
