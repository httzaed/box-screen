"""Tout ce que Hedi et Phospho se disent, gardé sur le disque (hors git).

Une ligne par échange dans phospho_conversation.jsonl : l'heure, la phrase de Hedi, la réponse de Phospho
et la voie de la réponse (commande, claude, ollama...).

Rien n'est jamais effacé. Au-delà de 5 Mo, le fichier est rangé sous un numéro
(phospho_conversation.jsonl.1, puis .2, .3...) et un nouveau fichier commence.
Le plus grand numéro est le plus récent.

Le cerveau ne relit que les derniers échanges (recent) pour suivre le fil de la conversation.
"""
import json
import re
import threading
import time
from pathlib import Path

FILE = Path(__file__).with_name("phospho_conversation.jsonl")
MAX_SIZE = 5 * 1024 * 1024     # au-delà : le fichier est rangé sous un numéro
RECENT = 15                    # échanges relus par le cerveau
TAIL = 64 * 1024               # on ne relit que la fin du fichier (largement assez pour 15 échanges)
_lock = threading.Lock()


def versions():
    """Les anciens fichiers rangés, du plus ancien au plus récent : [(numéro, chemin)]."""
    found = []
    try:
        for path in FILE.parent.glob(FILE.name + ".*"):
            number = path.name[len(FILE.name) + 1:]
            if re.fullmatch(r"\d+", number):
                found.append((int(number), path))
    except OSError:
        pass
    return sorted(found)


def _rotate():
    """Range le fichier plein sous le numéro suivant. Aucun ancien fichier n'est remplacé."""
    if not FILE.exists() or FILE.stat().st_size <= MAX_SIZE:
        return
    old = versions()
    number = old[-1][0] + 1 if old else 1
    FILE.rename(FILE.with_name(f"{FILE.name}.{number}"))


def add(question, answer, voie="", now=None, invite=False):
    """Ajoute un échange. invite : quelqu'un d'autre était devant l'écran (le carnet n'en apprend rien). Jamais bloquant : une erreur d'écriture est ignorée. Vrai si c'est écrit."""
    question, answer = str(question or "").strip(), str(answer or "").strip()
    if not question or not answer:
        return False
    now = time.time() if now is None else now
    entry = {"t": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now)), "at": round(now, 1),
             "hedi": question, "phospho": answer, "voie": str(voie or "")}
    if invite:
        entry["invite"] = True
    with _lock:
        try:
            _rotate()
            with open(FILE, "a", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            return False
    return True


def _tail(path, limit):
    """Les derniers échanges lisibles d'un fichier, du plus ancien au plus récent."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - TAIL))
            data = f.read()
    except OSError:
        return []
    lines = data.split(b"\n")
    if size > TAIL:
        lines = lines[1:]                               # première ligne coupée en deux
    out = []
    for line in lines:
        try:
            entry = json.loads(line.decode("utf-8"))
        except ValueError:
            continue                                    # ligne abîmée : on passe
        if (isinstance(entry, dict) and isinstance(entry.get("hedi"), str) and isinstance(entry.get("phospho"), str)
                and isinstance(entry.get("at"), (int, float))):
            out.append(entry)
    return out[-limit:]


def recent(limit=RECENT):
    """Les derniers échanges, du plus ancien au plus récent. Juste après un rangement, on complète avec
    la fin du dernier fichier rangé pour ne pas perdre le fil."""
    if limit <= 0:
        return []
    with _lock:
        out = _tail(FILE, limit)
        if len(out) < limit:
            old = versions()
            if old:
                out = (_tail(old[-1][1], limit - len(out)) + out)[-limit:]
    return out


def quand(at, now=None):
    """Depuis quand, en mots simples : « à l'instant », « il y a 12 min », « il y a 3 h », « hier »..."""
    now = time.time() if now is None else now
    delta = max(0, now - at)
    if delta < 60:
        return "à l'instant"
    if delta < 3600:
        return f"il y a {int(delta // 60)} min"
    if delta < 6 * 3600:
        return f"il y a {int(delta // 3600)} h"
    days = (time.mktime(time.localtime(now)[:3] + (0, 0, 0, 0, 0, -1))
            - time.mktime(time.localtime(at)[:3] + (0, 0, 0, 0, 0, -1))) / 86400
    days = int(round(days))
    if days <= 0:
        return f"il y a {int(delta // 3600)} h"
    return "hier" if days == 1 else f"il y a {days} jours"
