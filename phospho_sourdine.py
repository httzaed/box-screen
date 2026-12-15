"""La musique baisse quand Phospho parle ou t'écoute (15 décembre, demande de Hedi).

Pendant qu'il t'écoute (après « Phospho » ou Ctrl+Maj+Espace), qu'il réfléchit, qu'il te répond, et pendant
ses annonces (minuteur, rappel, match, briefing...), le son des lecteurs de musique (Chrome, Edge, Firefox,
Spotify : `LECTEURS`) descend à 30 % de son volume (`NIVEAU`, réglage « sourdine_niveau » de phospho_voice.json),
puis remonte 0,8 s après la fin (`RETOUR` : la fenêtre de réponse ne fait pas monter et descendre le son).
Seulement si une musique joue (music_playback.music_on). Le dashboard (Chrome du profil .phosphor-profile :
blind test, thérémine, extraits) n'est jamais baissé. Si tu touches au volume pendant ce temps, on ne le remet
pas : ton réglage gagne. Si le launcher plante pendant la baisse, le son est remis au prochain lancement
(phospho_sourdine.json, hors git).

Le mixeur de Windows passe par pycaw (comme phospho_volume.py) ; sans pycaw, rien ne se passe.
Réglage : « sourdine » de phospho_voice.json (page U, partie Voix : « Baisser la musique quand il parle »).
Lancé par control_server.start (start()). Test : python3 -m unittest test_phospho_sourdine
"""
import json
from pathlib import Path
import threading
import time

ROOT = Path(__file__).resolve().parent
FILE = ROOT / "phospho_sourdine.json"
LECTEURS = {"chrome.exe", "msedge.exe", "firefox.exe", "spotify.exe"}
DASHBOARD = ".phosphor-profile"          # le profil Chrome du dashboard (phosphor.PROFILE_DIR)
NIVEAU = 0.30                            # la musique descend à 30 % de son volume
RETOUR = 0.8                             # secondes de calme avant de remettre le son
TOUR = 0.15                              # secondes entre deux coups d'œil à la voix
MARGE = 0.02                             # volume touché par Hedi : plus de 2 points d'écart

_started = False


class Sourdine:
    """La décision, sans Windows : mixeur.lister() -> {clé: volume}, mixeur.regler(clé, volume)."""

    def __init__(self, mixeur, baisse=None, niveau=NIVEAU):
        self.mixeur = mixeur
        self.niveau = niveau
        self.baisse = dict(baisse or {})        # clé -> [volume d'avant, volume mis]
        self.calme_depuis = None

    def maj(self, actif, musique, now):
        """Vrai si quelque chose a changé (l'état est à enregistrer)."""
        if actif:
            self.calme_depuis = None
            if self.baisse or not musique:
                return False
            for cle, volume in self.mixeur.lister().items():
                mis = round(volume * self.niveau, 3)
                if volume - mis > 0.01:
                    self.mixeur.regler(cle, mis)
                    self.baisse[cle] = [volume, mis]
            return bool(self.baisse)
        if not self.baisse:
            return False
        if self.calme_depuis is None:
            self.calme_depuis = now
        if now - self.calme_depuis < RETOUR:
            return False
        self.remettre()
        return True

    def remettre(self):
        """Remet chaque lecteur à son volume d'avant, sauf si Hedi y a touché entre-temps."""
        actuels = self.mixeur.lister() if self.baisse else {}
        for cle, (avant, mis) in self.baisse.items():
            actuel = actuels.get(cle)
            if actuel is not None and abs(actuel - mis) <= MARGE:
                self.mixeur.regler(cle, avant)
        self.baisse.clear()
        self.calme_depuis = None


# ── Le mixeur de Windows ────────────────────────────────────────────────────

def _du_dashboard(proc):
    """Vrai si ce programme (ou son parent) est le Chrome du dashboard."""
    p, n = proc, 0
    while p is not None and n < 3:
        try:
            if any(DASHBOARD in part for part in p.cmdline()):
                return True
            p = p.parent()
        except Exception:
            return False
        n += 1
    return False


class Mixeur:
    """Les lecteurs de musique dans le mixeur de Windows. Clé : « programme:pid »."""

    def _sessions(self):
        from pycaw.pycaw import AudioUtilities
        import psutil
        out = {}
        for s in AudioUtilities.GetAllSessions():
            if not s.Process:
                continue
            try:
                nom, pid = s.Process.name().lower(), s.Process.pid
            except Exception:
                continue
            if nom not in LECTEURS or _du_dashboard(psutil.Process(pid)):
                continue
            out[f"{nom}:{pid}"] = s.SimpleAudioVolume
        return out

    def lister(self):
        import phospho_volume
        return phospho_volume._com(lambda: {k: float(v.GetMasterVolume()) for k, v in self._sessions().items()})

    def regler(self, cle, volume):
        import phospho_volume

        def work():
            v = self._sessions().get(cle)
            if v is not None:
                v.SetMasterVolume(max(0.0, min(1.0, float(volume))), None)
        phospho_volume._com(work)


def lire():
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
        return data.get("baisse") or {} if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def ecrire(baisse):
    try:
        if baisse:
            tmp = FILE.with_suffix(".json.tmp")
            tmp.write_text(json.dumps({"baisse": baisse}), encoding="utf-8")
            tmp.replace(FILE)
        elif FILE.exists():
            FILE.unlink()
    except OSError:
        pass


def _musique():
    try:
        import music_playback
        return music_playback.music_on() is True
    except Exception:
        return False


def _boucle():
    import phospho_voice
    s = Sourdine(Mixeur(), lire())
    if s.baisse:                                   # le launcher s'est arrêté pendant une baisse
        try:
            s.remettre()
            print("[SOURDINE] son remis après un arrêt pendant une baisse", flush=True)
        except Exception as exc:
            print(f"[SOURDINE] son pas remis ({type(exc).__name__}: {exc})", flush=True)
        ecrire({})
    erreurs = 0
    while True:
        time.sleep(TOUR)
        try:
            reglage = phospho_voice.settings
            s.niveau = float(reglage.get("sourdine_niveau", NIVEAU))
            actif = bool(reglage.get("sourdine", True)) and phospho_voice.occupe()
            musique = _musique() if actif and not s.baisse else True
            if s.maj(actif, musique, time.monotonic()):
                ecrire(s.baisse)
            erreurs = 0
        except ImportError:
            print("[SOURDINE] pycaw manque : python3 -m pip install pycaw", flush=True)
            return
        except Exception as exc:
            erreurs += 1                             # la baisse reste notée : le son sera remis au prochain essai
            if erreurs <= 3:
                print(f"[SOURDINE] {type(exc).__name__}: {exc}", flush=True)
            time.sleep(min(30, 2 * erreurs))


def start():
    global _started
    if _started:
        return
    _started = True
    threading.Thread(target=_boucle, name="phospho-sourdine", daemon=True).start()
