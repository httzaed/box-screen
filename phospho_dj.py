"""Phospho DJ : « mets du Peggy Gou » lance un morceau que Hedi a déjà écouté.

Les morceaux viennent de l'historique d'écoute (listening_history.jsonl), qui garde l'identifiant de la vidéo
YouTube de chaque écoute. Phospho ne cherche donc rien sur internet : un artiste jamais écouté n'est pas trouvé.

Pour lancer la vidéo sans empiler les onglets :
  - si un onglet YouTube est ouvert, l'extension youtube_sync reçoit l'adresse dans la réponse à son prochain
    envoi (la position toutes les 0,5 s en lecture, un signe de vie toutes les 1,5 s en pause) et change de
    vidéo dans le même onglet ;
  - sinon (aucun onglet YouTube, ou extension pas à jour), la vidéo s'ouvre dans un nouvel onglet au bout de 4 s.

Une exception : un morceau que Phospho propose lui-même (« le son oublié ») peut dater d'avant que les vidéos
soient notées dans l'historique. Sa vidéo est alors cherchée sur YouTube avec yt-dlp (celui de l'atelier IA,
le même que le karaoké), une seule fois, au moment où Hedi accepte.
"""
import difflib
import random
import re
import subprocess
import sys
import threading
import time
import webbrowser
from collections import Counter

VID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
TAB_ALIVE_S = 6.0            # un onglet YouTube s'est signalé il y a moins de 6 s (lecture ou pause) : il est là
FALLBACK_S = 4.0             # sans prise en charge par l'onglet au bout de 4 s : nouvel onglet
TOP = 5                      # « mets du X » pioche parmi les 5 morceaux de X les plus écoutés
SEARCH_S = 25                # temps laissé à yt-dlp pour trouver une vidéo
# Dans l'atelier IA : la première vidéo que YouTube donne pour « artiste titre » (sans rien télécharger)
SEARCH_CODE = ("import sys\n"
               "from yt_dlp import YoutubeDL\n"
               "with YoutubeDL({'quiet': True, 'no_warnings': True, 'extract_flat': True, 'skip_download': True}) as y:\n"
               "    found = y.extract_info('ytsearch1:' + sys.argv[1], download=False) or {}\n"
               "print('VID=' + str(((found.get('entries') or [{}])[0] or {}).get('id') or ''))\n")
# Mots de la demande qui ne font pas partie du nom cherché
FILLER = {"phospho", "mets", "met", "mais", "mes", "mai", "metz", "mait", "remets", "joue", "lance", "balance", "envoie", "passe", "moi", "nous", "du",
          "de", "des", "la", "le", "les", "l", "d", "un", "une", "peu", "stp", "s", "il", "te", "plait", "plais",
          "je", "veux", "voudrais", "ecouter", "entendre", "fais", "son", "sons", "morceau", "titre", "chanson",
          "musique", "dernier", "derniere", "tu", "peux", "pourrais", "mettre", "jouer", "lancer", "a", "au", "en"}

_lock = threading.Lock()
_state = {"seen": 0.0, "pending": None, "timer": None}


def url(vid):
    return f"https://www.youtube.com/watch?v={vid}"


def _words(text):
    import wrapped
    return re.findall(r"[a-z0-9]+", wrapped._fold(text))


def query(text):
    """Ce qu'il reste de la demande une fois les mots de commande retirés : « mets moi du peggy gou » → « peggy gou »."""
    return " ".join(w for w in _words(text) if w not in FILLER)


def _music():
    import wrapped
    return wrapped._prepare(wrapped.load_history())


def find(text, plays=None, rng=random):
    """Le morceau à lancer pour cette demande : {"vid", "artiste", "titre"} ou None.
    On cherche d'abord un artiste, puis un titre. « le dernier X » prend le morceau de X écouté le plus récemment."""
    import wrapped
    wanted = query(text)
    if not wanted:
        return None
    plays = [p for p in (_music() if plays is None else plays) if VID_RE.match(str(p.get("vid") or ""))]
    if not plays:
        return None
    key = wrapped._key(wanted)
    names, titles = {}, {}
    for p in plays:
        names.setdefault(p["ak"], Counter())[p["a"]] += 1
        titles.setdefault(p["tk"], Counter())[p["ti"]] += 1
    artist = _best(key, {ak: ak for ak in names})
    pool, title_key = plays, key
    if artist:
        pool = [p for p in plays if p["ak"] == artist]
        # « peggy gou woman » : ce qui reste après l'artiste est le titre. Artiste trouvé de justesse : pas de titre.
        title_key = key.replace(artist, "", 1) if artist in key else ""
    track = _best(title_key, {tk: wrapped._key(c.most_common(1)[0][0]) for tk, c in titles.items()
                              if not artist or tk.startswith(artist + "|")}) if len(title_key) >= 3 else None
    if track:
        pool = [p for p in pool if p["tk"] == track]
    elif not artist:
        return None
    if not pool:
        return None
    if track:
        chosen = pool[-1]
    elif re.search(r"\bdern", " ".join(_words(text))):
        chosen = pool[-1]
    else:
        top = [tk for tk, _ in Counter(p["tk"] for p in pool).most_common(TOP)]
        pick = rng.choice(top)
        chosen = [p for p in pool if p["tk"] == pick][-1]
    return {"vid": chosen["vid"], "artiste": names[chosen["ak"]].most_common(1)[0][0],
            "titre": titles[chosen["tk"]].most_common(1)[0][0]}


def _best(key, candidates):
    """La clé dont le nom est contenu dans la demande (le plus long gagne), sinon le nom le plus proche."""
    if not key:
        return None
    inside = [k for k, name in candidates.items() if name and len(name) >= 3 and name in key]
    if inside:
        return max(inside, key=lambda k: len(candidates[k]))
    starts = [k for k, name in candidates.items() if len(key) >= 4 and name.startswith(key)]
    if starts:
        return min(starts, key=lambda k: len(candidates[k]))
    by_name = {}
    for k, name in candidates.items():
        by_name.setdefault(name, k)
    close = difflib.get_close_matches(key, list(by_name), n=1, cutoff=0.75)   # la voix écorche les noms
    return by_name[close[0]] if close else None


# ── Lancer la vidéo ──────────────────────────────────────────────────────────

def _open(address):
    try:
        webbrowser.open(address)
    except Exception as exc:
        print(f"[DJ] vidéo non ouverte ({type(exc).__name__})", flush=True)


def _fallback(address):
    with _lock:
        if _state["pending"] != address:
            return                                      # l'onglet YouTube l'a prise entre-temps
        _state["pending"] = None
    _open(address)


def play(vid, now=None):
    """Lance la vidéo. Renvoie "onglet" (confiée à l'onglet YouTube ouvert) ou "nouveau" (nouvel onglet)."""
    if not VID_RE.match(str(vid or "")):
        raise ValueError("vid")
    now = time.monotonic() if now is None else now
    address = url(vid)
    with _lock:
        alive = now - _state["seen"] <= TAB_ALIVE_S
        if _state["timer"]:
            _state["timer"].cancel()
            _state["timer"] = None
        if alive:
            _state["pending"] = address
            timer = threading.Timer(FALLBACK_S, _fallback, args=(address,))
            timer.daemon = True
            _state["timer"] = timer
            timer.start()
            return "onglet"
        _state["pending"] = None
    _open(address)
    return "nouveau"


def seen(now=None):
    """Appelé à chaque position ou signe de vie reçu de l'extension : un onglet YouTube est ouvert.
    Renvoie l'adresse à ouvrir dans cet onglet s'il y en a une en attente, sinon None."""
    now = time.monotonic() if now is None else now
    with _lock:
        _state["seen"] = now
        address, _state["pending"] = _state["pending"], None
        if address and _state["timer"]:
            _state["timer"].cancel()
            _state["timer"] = None
    return address


# ── Un morceau proposé par Phospho ─────────────────────────────────

def search(text, run=subprocess.run):
    """L'identifiant de la première vidéo YouTube pour « artiste titre », ou None. Ne lève jamais."""
    text = " ".join(str(text or "").split())
    if not text:
        return None
    try:
        import ia_workers
        python = str(ia_workers.PYTHON) if ia_workers.PYTHON.is_file() else sys.executable
        done = run([python, "-c", SEARCH_CODE, text], capture_output=True, text=True, timeout=SEARCH_S,
                   encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as exc:
        print(f"[DJ] recherche YouTube impossible ({type(exc).__name__})", flush=True)
        return None
    for line in reversed((done.stdout or "").splitlines()):
        if line.startswith("VID="):
            vid = line[4:].strip()
            return vid if VID_RE.match(vid) else None
    return None


def launch(track, on_fail=None):
    """Lance un morceau {"vid", "artiste", "titre"}. Sans vidéo connue, elle est cherchée sur YouTube en arrière-plan,
    puis lancée ; on_fail() est appelé si elle reste introuvable. Renvoie "lancé" ou "recherche"."""
    if VID_RE.match(str(track.get("vid") or "")):
        play(track["vid"])
        return "lancé"

    def work():
        vid = search(f"{track.get('artiste') or ''} {track.get('titre') or ''}")
        if vid:
            print(f"[DJ] vidéo retrouvée pour « {track.get('titre')} » : {vid}", flush=True)
            play(vid)
        elif on_fail:
            on_fail()

    thread = threading.Thread(target=work, daemon=True, name="phospho-dj-recherche")
    thread.start()
    return "recherche"
