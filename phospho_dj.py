"""Phospho DJ : « mets du Peggy Gou » lance un morceau que Hedi a déjà écouté.

Les morceaux viennent de l'historique d'écoute (listening_history.jsonl), qui garde l'identifiant de la vidéo
YouTube de chaque écoute. Phospho ne cherche donc rien sur internet : un artiste jamais écouté n'est pas trouvé.

Pour lancer la vidéo sans empiler les onglets :
  - si un onglet YouTube est en lecture, l'extension youtube_sync reçoit l'adresse dans la réponse à son
    prochain envoi de position et change de vidéo dans le même onglet ;
  - sinon (rien ne joue, ou extension pas à jour), la vidéo s'ouvre dans un nouvel onglet au bout de 3 s.
"""
import difflib
import random
import re
import threading
import time
import webbrowser
from collections import Counter

VID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
TAB_ALIVE_S = 4.0            # un onglet YouTube a envoyé sa position il y a moins de 4 s : il est en lecture
FALLBACK_S = 3.0             # sans prise en charge par l'onglet au bout de 3 s : nouvel onglet
TOP = 5                      # « mets du X » pioche parmi les 5 morceaux de X les plus écoutés
# Mots de la demande qui ne font pas partie du nom cherché
FILLER = {"phospho", "mets", "met", "remets", "joue", "lance", "balance", "envoie", "passe", "moi", "nous", "du",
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
    """Lance la vidéo. Renvoie "onglet" (confiée à l'onglet YouTube en lecture) ou "nouveau" (nouvel onglet)."""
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
    """Appelé à chaque position reçue de l'extension : l'onglet YouTube est en lecture.
    Renvoie l'adresse à ouvrir dans cet onglet s'il y en a une en attente, sinon None."""
    now = time.monotonic() if now is None else now
    with _lock:
        _state["seen"] = now
        address, _state["pending"] = _state["pending"], None
        if address and _state["timer"]:
            _state["timer"].cancel()
            _state["timer"] = None
    return address
