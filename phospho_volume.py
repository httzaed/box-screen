"""Le volume de chaque appli : « Phospho, baisse Discord », « monte Valo », « coupe Discord », « Chrome à 30 % ».

Comme le mixeur de volume de Windows : seul le son de cette appli change, pas celui du PC ni des autres.
Les applis sont celles de phospho_ouvrir.toml qui ont un « processus » (Discord.exe, chrome.exe…).
Attention : YouTube et Chrome sont le même programme, chrome.exe. Baisser Chrome baisse aussi la musique
quand elle joue sur YouTube.

Il faut pycaw dans l'environnement principal : python3 -m pip install pycaw
Seul le son qui sort par la sortie par défaut de Windows est réglé (tes enceintes Realtek).

Deux chemins, comme ouvrir :
  - sans IA : la question « volume_appli » de phospho_reponses.toml (action volume_appli) ;
  - avec Claude : l'outil « volume » de phospho_outils.py.

Essai : python3 phospho_volume.py              (les applis qui font du son en ce moment)
        python3 phospho_volume.py baisse discord
"""
import json
import re
import threading
import time
from pathlib import Path

import phospho_ouvrir

ROOT = Path(__file__).resolve().parent
LOG = ROOT / "phospho_volume_log.jsonl"
LOG_MAX = 5 * 1024 * 1024
PAS = 0.20                  # « baisse » et « monte » : 20 points
PLANCHER = 0.05             # « baisse » ne descend pas sous 5 % (pour couper : « coupe »)
REMIS = 0.50                # « remets le son » d'une appli tombée à 0 : 50 %

# Nombres dits en lettres (Whisper écrit parfois « trente pour cent »)
NOMBRES = {"dix": 10, "vingt": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60,
           "soixante dix": 70, "quatre vingt": 80, "quatre vingts": 80, "quatre vingt dix": 90, "cent": 100,
           "la moitie": 50, "moitie": 50, "zero": 0, "fond": 100, "max": 100, "maximum": 100}
COUPER = re.compile(r"\b(coupe|couper|mute|muter|mutes|silence|chut)\b")
REMETTRE = re.compile(r"\b(demute|demuter|unmute|remets le son|remet le son|remets du son|rallume|reactive|"
                      r"rends le son|rend le son)\b")
BAISSER = re.compile(r"\b(baisse|baisser|baisses|diminue|diminuer|moins fort|descends|descend)\b")
MONTER = re.compile(r"\b(monte|monter|montes|augmente|augmenter|plus fort|remonte|remonter)\b")


def ordre(texte):
    """Ce qui est demandé : ("regler", 0.3), ("couper", None), ("remettre", None), ("baisser"|"monter", pas).
    Le pas vaut None (20 points) ou ce qui est dit après « de » : « baisse Discord de 10 » → ("baisser", 0.1)."""
    w = phospho_ouvrir.mots(texte)
    de = re.search(r"\bde (\d{1,3})\b", w)
    if de and int(de.group(1)) <= 100:
        if BAISSER.search(w):
            return "baisser", int(de.group(1)) / 100
        if MONTER.search(w):
            return "monter", int(de.group(1)) / 100
    chiffre = re.search(r"\b(\d{1,3})\b", w)
    if chiffre and int(chiffre.group(1)) <= 100:
        return "regler", int(chiffre.group(1)) / 100
    for mot in sorted(NOMBRES, key=len, reverse=True):
        if re.search(rf"\b(a|au|sur) ({mot})\b", w) or re.search(rf"\b{mot} (pour cent|pourcent|pourcents)\b", w):
            return "regler", NOMBRES[mot] / 100
    if REMETTRE.search(w):
        return "remettre", None
    if COUPER.search(w):
        return "couper", None
    if BAISSER.search(w):
        return "baisser", None
    if MONTER.search(w):
        return "monter", None
    return None, None


def nouveau(action, niveau, actuel, muet):
    """(volume, muet) après l'ordre, volume de 0 à 1. niveau : le volume voulu, ou le pas pour baisser et monter."""
    if action == "regler":
        return max(0.0, min(1.0, niveau)), niveau <= 0
    if action == "couper":
        return actuel, True
    if action == "remettre":
        return (actuel if actuel > 0.01 else REMIS), False
    pas = niveau if niveau else PAS
    if action == "baisser":
        return max(PLANCHER, round(actuel - pas, 2)), False
    if action == "monter":
        return min(1.0, round(actuel + pas, 2)), False
    return actuel, muet


# ── Le mixeur de Windows (pycaw) ───────────────────────────────────────────

def _sessions(processus):
    """Les volumes (ISimpleAudioVolume) des sessions de son de ces programmes. À appeler dans _com()."""
    from pycaw.pycaw import AudioUtilities
    wanted = {p.lower() for p in processus}
    found = []
    for s in AudioUtilities.GetAllSessions():
        proc = s.Process
        try:
            name = proc.name().lower() if proc else ""
        except Exception:
            name = ""
        if name in wanted:
            found.append(s.SimpleAudioVolume)
    return found


def _com(work, timeout=5):
    """Fait le travail dans un fil à lui, avec COM ouvert puis fermé (les fils du serveur n'ont pas COM)."""
    box = {}

    def run():
        import comtypes
        try:
            comtypes.CoInitialize()
        except OSError:
            pass
        try:
            box["ok"] = work()
        except Exception as exc:                # noqa: BLE001 : on rapporte, on ne casse rien
            box["err"] = exc
        finally:
            try:
                comtypes.CoUninitialize()
            except OSError:
                pass

    t = threading.Thread(target=run, name="phospho-volume", daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        raise TimeoutError("le mixeur de Windows ne répond pas")
    if "err" in box:
        raise box["err"]
    return box["ok"]


def _appliquer(processus, action, niveau):
    """Règle les sessions. Renvoie (volume, muet) après, ou None si l'appli ne fait pas de son."""
    def work():
        vols = _sessions(processus)
        if not vols:
            return None
        actuel, muet = float(vols[0].GetMasterVolume()), bool(vols[0].GetMute())
        volume, muet = nouveau(action, niveau, actuel, muet)
        for v in vols:
            v.SetMasterVolume(volume, None)
            v.SetMute(1 if muet else 0, None)
        del vols
        return volume, muet
    return _com(work)


def etat():
    """[(programme, volume en %, muet)] de tout ce qui fait du son en ce moment."""
    def work():
        from pycaw.pycaw import AudioUtilities
        out = []
        for s in AudioUtilities.GetAllSessions():
            try:
                name = s.Process.name() if s.Process else "Système"
            except Exception:
                name = "?"
            v = s.SimpleAudioVolume
            out.append((name, round(v.GetMasterVolume() * 100), bool(v.GetMute())))
        return out
    return _com(work)


# ── L'ordre ────────────────────────────────────────────────────────────────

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


def fait(volume, muet):
    """« est coupé », « est à 40 % »."""
    return "est coupé" if muet else f"est à {round(volume * 100)} %"


def regler(appli, action=None, niveau=None, texte="", source="voix"):
    """Règle le son d'une appli. appli : un nom (« discord ») ou la phrase entière.
    action : regler, couper, remettre, baisser, monter (sinon lu dans texte). niveau : de 0 à 100
    (le volume voulu pour regler, de combien pour baisser et monter ; rien : 20 points).
    Renvoie {"appli": nom, "fait": "est à 40 %", "volume": 40, "muet": False} ou {"erreur", "pourquoi", ...}."""
    row = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "quoi": str(texte or appli or "")[:80], "source": source}
    key = phospho_ouvrir.trouver(appli or texte)
    apps = phospho_ouvrir.applis()
    if action is None:
        action, lu = ordre(texte or appli)
        niveau = lu * 100 if lu is not None else niveau
    if action == "regler" and niveau is None:
        action = None
    if not key or not apps[key].get("processus"):
        nom = apps[key]["nom"] if key else None
        _journal({**row, "ok": False, "pourquoi": "pas d'appli à régler"})
        return {"erreur": "pas une appli dont je peux régler le son", "appli": nom,
                "pourquoi": f"Je ne sais pas régler le son de {nom}, Hedi." if nom else
                            "Je ne sais pas de quelle appli tu parles, Hedi.",
                "applis possibles": [a["nom"] for a in apps.values() if a.get("processus")]}
    app = apps[key]
    row["appli"] = key
    if action not in ("regler", "couper", "remettre", "baisser", "monter"):
        _journal({**row, "ok": False, "pourquoi": "ordre incompris"})
        return {"erreur": "baisser, monter, couper, remettre ou un niveau ?", "appli": app["nom"],
                "pourquoi": f"Tu veux que je baisse ou que je monte {app['nom']}, Hedi ?"}
    try:
        after = _appliquer(app["processus"], action, (niveau or 0) / 100)
    except ImportError:
        _journal({**row, "ok": False, "pourquoi": "pycaw manquant"})
        return {"erreur": "pycaw n'est pas installé", "appli": app["nom"],
                "pourquoi": "Il me manque pycaw pour régler le son des applis, Hedi."}
    except Exception as exc:                    # noqa: BLE001
        _journal({**row, "ok": False, "pourquoi": f"{type(exc).__name__}: {exc}"[:160]})
        return {"erreur": f"{type(exc).__name__} : {str(exc)[:80]}", "appli": app["nom"],
                "pourquoi": f"J'ai pas réussi à régler {app['nom']}, Hedi."}
    if after is None:
        _journal({**row, "ok": False, "pourquoi": "pas de son"})
        return {"erreur": "cette appli ne fait pas de son en ce moment", "appli": app["nom"],
                "pourquoi": f"{app['nom']} ne fait pas de son en ce moment, Hedi."}
    volume, muet = after
    _journal({**row, "ok": True, "action": action, "volume": round(volume * 100), "muet": muet})
    return {"appli": app["nom"], "fait": fait(volume, muet), "volume": round(volume * 100), "muet": muet}


if __name__ == "__main__":
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) > 1:
        phrase = " ".join(sys.argv[1:])
        print(json.dumps(regler(phrase, texte=phrase, source="essai"), ensure_ascii=False))
    else:
        try:
            for name, pct, muet in etat():
                print(f"{name:32} {pct:3d} %{'  (coupé)' if muet else ''}")
        except ImportError:
            print("Il manque pycaw : python3 -m pip install pycaw")
