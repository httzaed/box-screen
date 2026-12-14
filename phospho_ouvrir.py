"""Phospho ouvre tes applis : « Phospho, lance Valo », « ouvre Discord », « ouvre le gestionnaire des tâches ».

La liste est fermée, dans phospho_ouvrir.toml : Phospho n'ouvre que ce qui y est écrit. Ni la voix ni Claude
ne peuvent lui faire lancer une autre commande : ils donnent un nom, ce module cherche ce nom dans la liste.

Deux chemins :
  - sans IA : la question « ouvrir » de phospho_reponses.toml (action ouvrir) ;
  - avec Claude : l'outil « ouvrir » de phospho_outils.py, quand la phrase n'a pas été reconnue telle quelle.
En partie de Valorant, ni l'un ni l'autre ne passe (hors_partie, et Claude n'est pas appelé en partie).

Chaque appli a plusieurs essais, le premier qui marche gagne (chemin du programme, menu Démarrer, page web).
Tout passe par os.startfile (comme un double-clic) : le gestionnaire des tâches s'ouvre même s'il demande
les droits d'administrateur. Journal : phospho_ouvrir_log.jsonl.

Vérifier la liste : python3 phospho_ouvrir.py
Essai : python3 phospho_ouvrir.py discord
"""
import difflib
import json
import os
import re
import subprocess
import threading
import time
import tomllib
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILE = ROOT / "phospho_ouvrir.toml"
LOG = ROOT / "phospho_ouvrir_log.jsonl"
LOG_MAX = 5 * 1024 * 1024             # au-delà, le journal passe en .1 (jamais effacé)
DOUBLE = 10                           # la même appli redemandée dans les 10 s : on ne la relance pas
MENU_CACHE = 600                      # la liste du menu Démarrer est relue toutes les 10 min au plus
KINDS = ("exe", "systeme", "menu", "url", "riot")
RIOT_INSTALLS = "%ProgramData%\\Riot Games\\RiotClientInstalls.json"
RIOT_ARGS = "--launch-product={jeu} --launch-patchline=live"

_lock = threading.Lock()
_state = {"mtime": None, "apps": {}, "error": "", "last": {}, "menu": None, "menu_at": 0.0}


def mots(text):
    """« Ouvre-moi DaVinci ! » → « ouvre moi davinci » (comme phospho_reponses.words)."""
    t = unicodedata.normalize("NFKD", str(text or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", t))


# ── La liste ────────────────────────────────────────────────────────────────

def load(path=FILE):
    """(applis, problèmes). applis = {id: {"nom", "noms", "essais", "processus"}}."""
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    apps, problems, seen = {}, [], {}
    for key, app in data.items():
        if not isinstance(app, dict):
            problems.append(f"{key} : pas une appli")
            continue
        nom = str(app.get("nom") or "").strip()
        noms = [mots(n) for n in app.get("noms") or [] if mots(n)]
        essais = [e for e in app.get("essais") or [] if isinstance(e, dict)]
        if not nom:
            problems.append(f"{key} : pas de nom")
        if not noms:
            problems.append(f"{key} : aucun nom à entendre")
        if not essais:
            problems.append(f"{key} : aucun essai")
        for e in essais:
            kinds = [k for k in KINDS if k in e]
            if len(kinds) != 1:
                problems.append(f"{key} : essai incompris {e}")
            if set(e) - set(KINDS) - {"args"}:
                problems.append(f"{key} : champ inconnu dans {e}")
        for n in noms:
            if n in seen and seen[n] != key:
                problems.append(f"« {n} » est à la fois dans {seen[n]} et {key}")
            seen[n] = key
        processus = app.get("processus") or []
        if not isinstance(processus, list) or not all(isinstance(x, str) and x.strip() for x in processus):
            problems.append(f"{key} : processus doit être une liste de noms (« Discord.exe »)")
            processus = []
        if mots(key) not in noms:
            noms.append(mots(key))
        apps[key] = {"nom": nom or key, "noms": noms, "essais": essais, "processus": processus}
    return apps, problems


def applis():
    """La liste, relue si le fichier a changé. En cas d'erreur, la dernière version correcte reste."""
    try:
        mtime = FILE.stat().st_mtime_ns
    except OSError:
        mtime = None
    with _lock:
        if mtime == _state["mtime"] and _state["apps"]:
            return _state["apps"]
        _state["mtime"] = mtime
        try:
            apps, problems = load(FILE)
            if problems:
                raise ValueError("; ".join(problems[:3]))
            _state.update(apps=apps, error="")
        except (OSError, ValueError, tomllib.TOMLDecodeError) as exc:
            _state["error"] = f"{FILE.name} : {exc}"
            print(f"[Phospho] {_state['error']} (la version précédente reste active)", flush=True)
        return _state["apps"]


def ids():
    return list(applis())


def trouver(texte):
    """L'appli dont on parle (son id), ou None. Le nom le plus tôt dans la phrase gagne, puis le plus long."""
    apps = applis()
    w = f" {mots(texte)} "
    if mots(texte) in apps:
        return mots(texte)
    best = None
    for key, app in apps.items():
        for n in app["noms"]:
            at = w.find(f" {n} ")
            if at >= 0 and (best is None or (at, -len(n)) < best[0]):
                best = ((at, -len(n)), key)
    if best:
        return best[1]
    names = {n: key for key, app in apps.items() for n in app["noms"]}   # « discor » → discord
    tokens = mots(texte).split()
    for size in (3, 2, 1):                               # morceaux de la phrase, les plus longs d'abord
        for i in range(len(tokens) - size + 1):
            close = difflib.get_close_matches(" ".join(tokens[i:i + size]), list(names), n=1, cutoff=0.85)
            if close:
                return names[close[0]]
    return None


# ── Lancer ──────────────────────────────────────────────────────────────────

def _vars(path):
    """%LOCALAPPDATA%, %ProgramFiles(x86)%… remplacés (inconnu : laissé tel quel, l'essai échouera)."""
    return re.sub(r"%([^%]+)%", lambda m: os.environ.get(m.group(1), m.group(0)), str(path))


def _start(target, args="", cwd=None):
    """Comme un double-clic (ShellExecute). Lève OSError si Windows refuse."""
    os.startfile(target, "open", args or "", cwd)


def _chrome():
    for root in ("%ProgramFiles%", "%ProgramFiles(x86)%", "%LOCALAPPDATA%"):
        exe = Path(_vars(root + "\\Google\\Chrome\\Application\\chrome.exe"))
        if "%" not in str(exe) and exe.is_file():
            return str(exe)
    return None


def _menu():
    """Les applis du menu Démarrer (Get-StartApps : aussi celles du Store), [(nom, AppID)]."""
    now = time.time()
    if _state["menu"] is not None and now - _state["menu_at"] < MENU_CACHE:
        return _state["menu"]
    command = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
                             capture_output=True, timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        rows = json.loads(out.stdout.decode("utf-8", "replace") or "[]")
    except (OSError, ValueError, subprocess.SubprocessError):
        rows = []
    rows = [rows] if isinstance(rows, dict) else rows
    found = [(str(r.get("Name") or ""), str(r.get("AppID") or "")) for r in rows if isinstance(r, dict)]
    _state.update(menu=[f for f in found if f[0] and f[1]], menu_at=now)
    return _state["menu"]


def _riot(jeu):
    """Le client Riot là où il est installé (RiotClientInstalls.json), avec le jeu à lancer."""
    try:
        data = json.loads(Path(_vars(RIOT_INSTALLS)).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    for key in ("rc_default", "rc_live"):
        exe = data.get(key) if isinstance(data, dict) else None
        if exe and Path(exe).is_file():
            return exe
    return None


def _essayer(essai):
    """Lance un essai. Renvoie ce qui a été lancé (texte court), ou None s'il ne s'applique pas ici."""
    if "riot" in essai:
        exe = _riot(essai["riot"])
        if not exe:
            return None
        _start(exe, RIOT_ARGS.format(jeu=essai["riot"]), str(Path(exe).parent))
        return f"riot {essai['riot']}"
    if "exe" in essai:
        exe = Path(_vars(essai["exe"]))
        if "%" in str(exe) or not exe.is_file():
            return None
        _start(str(exe), essai.get("args", ""), str(exe.parent))
        return f"exe {exe.name}"
    if "systeme" in essai:
        _start(essai["systeme"], essai.get("args", ""))
        return f"systeme {essai['systeme']}"
    if "menu" in essai:
        wanted = mots(essai["menu"])
        apps = _menu()
        hit = next((a for a in apps if mots(a[0]) == wanted), None) or \
            next((a for a in apps if mots(a[0]).startswith(wanted + " ")), None)
        if not hit:
            return None
        _start("shell:AppsFolder\\" + hit[1])
        return f"menu {hit[0]}"
    if "url" in essai:
        chrome = _chrome()
        if chrome:
            _start(chrome, essai["url"])
        else:
            _start(essai["url"])
        return f"url {essai['url']}"
    return None


def _journal(row):
    try:
        if LOG.exists() and LOG.stat().st_size > LOG_MAX:
            n = 1
            while LOG.with_name(f"{LOG.name}.{n}").exists():
                n += 1
            LOG.rename(LOG.with_name(f"{LOG.name}.{n}"))
        with LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass


def ouvrir(quoi, source="voix", now=None):
    """Ouvre l'appli dont parle « quoi ». {"ouvert": nom, "appli": id} ou {"erreur": ..., ["appli": id]}."""
    now = time.time() if now is None else now
    key = trouver(quoi)
    row = {"t": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now)), "quoi": str(quoi or "")[:80],
           "source": source}
    if not key:
        _journal({**row, "ok": False, "pourquoi": "pas dans la liste"})
        return {"erreur": "cette appli n'est pas dans la liste de Phospho : rien ouvert",
                "applis possibles": [a["nom"] for a in applis().values()]}
    app = applis()[key]
    row["appli"] = key
    if now - _state["last"].get(key, -DOUBLE) < DOUBLE:
        _journal({**row, "ok": True, "pourquoi": "déjà demandée à l'instant"})
        return {"ouvert": app["nom"], "appli": key}
    tried = []
    for essai in app["essais"]:
        try:
            done = _essayer(essai)
        except OSError as exc:
            tried.append(f"{next(k for k in KINDS if k in essai)} : {exc}"[:120])
            continue
        if done:
            _state["last"][key] = now
            _journal({**row, "ok": True, "lance": done, "rates": tried})
            return {"ouvert": app["nom"], "appli": key}
        tried.append(f"{next(k for k in KINDS if k in essai)} absent")
    _journal({**row, "ok": False, "rates": tried})
    return {"erreur": f"{app['nom']} introuvable sur le PC", "appli": key, "nom": app["nom"]}


if __name__ == "__main__":
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    apps, problems = load(FILE)
    if len(sys.argv) > 1:
        print(json.dumps(ouvrir(" ".join(sys.argv[1:]), source="essai"), ensure_ascii=False))
    else:
        for key, app in apps.items():
            print(f"{key:13} {app['nom']:28} {', '.join(app['noms'])}")
        print("\n".join(problems) if problems else f"\n{len(apps)} applis, aucun problème.")
