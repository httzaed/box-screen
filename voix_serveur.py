"""La voix de Phospho (Kyutai, Pocket TTS) dans son propre processus, avec l'environnement .phospho-voix/.

Pourquoi à part : chargé dans le service vocal (.phospho-ia/), pocket_tts restait bloqué à l'import de scipy
(13 décembre). Ici, dans .phospho-voix/ (Python 3.11, torch 2.6), il marche (essais de voix_kyutai.py).

Lancé par voice_worker.py (classe Kyutai) avec --parent <pid> : quand le service vocal s'arrête, ce processus
s'arrête aussi. (Pas en lisant l'entrée standard : un fil bloqué sur une lecture de l'entrée gelait le chargement
de Kyutai sous Windows, 13 décembre.) Écoute seulement 127.0.0.1:7424.
  GET  /etat  -> {"pret": bool, "humeurs": {"calme": 2, ...}}
  POST /dire  {"texte": "...", "humeur": "agace"} -> un WAV (mono, 16 bits), voix brute : l'hologramme et le
              volume sont faits par voice_worker.py
Extraits : models/voix_phospho/*.wav ; le début du nom donne l'humeur (calme1.wav, excite3.wav, agace2.wav).
Pour chaque phrase, un extrait de l'humeur voulue au hasard ; humeur absente ou inconnue : calme.

À la main (pour essayer) : .phospho-voix/Scripts/python.exe voix_serveur.py --essai "Salut Édi"
Sur la carte graphique si elle est là (bien plus rapide) ; --cpu pour rester sur le processeur.
"""
import inspect
import io
import json
import random
import sys
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import numpy as np

from voix_nombres import en_mots          # Kyutai lit mal les chiffres : on les lui donne en mots

ROOT = Path(__file__).resolve().parent
DOSSIER = ROOT / "models" / "voix_phospho"
PORT = 7424
HUMEURS = ("calme", "excite", "agace")
DEFAUT = "calme"

modele = None
etats = {h: [] for h in HUMEURS}
verrou = threading.Lock()


def charger(cpu=False):
    global modele
    print(f"[Voix] voix_serveur : chargement de Kyutai (Python {sys.version.split()[0]})…", flush=True)
    debut = time.monotonic()
    from pocket_tts import TTSModel
    if "language" in inspect.signature(TTSModel.load_model).parameters:
        m = TTSModel.load_model(language="french")
    else:
        m = TTSModel.load_model()
    appareil = "processeur"
    if not cpu:
        # Sur la carte graphique : bien plus rapide (le modèle ne prend que quelques centaines de Mo).
        try:
            import torch
            if torch.cuda.is_available():
                m = m.to("cuda") or m
                appareil = "carte graphique"
        except Exception as exc:
            print(f"[Voix] Kyutai reste sur le processeur ({type(exc).__name__}: {str(exc)[:120]})", flush=True)
    for f in sorted(DOSSIER.glob("*.wav")):
        humeur = f.stem.rstrip("0123456789").lower()
        if humeur in etats:
            etats[humeur].append(m.get_state_for_audio_prompt(str(f)))
    if not any(etats.values()):
        raise RuntimeError(f"aucun extrait calme, excite ou agace dans {DOSSIER}")
    m.generate_audio(next(e for v in etats.values() for e in v), "Bonjour.")    # le premier est lent
    modele = m
    compte = ", ".join(f"{h} {len(v)}" for h, v in etats.items() if v)
    print(f"[Voix] Kyutai prêt en {time.monotonic() - debut:.0f} s sur {appareil} ({compte})", flush=True)


def dire(texte, humeur=None):
    choix = etats.get(humeur or DEFAUT) or etats.get(DEFAUT) or next(v for v in etats.values() if v)
    debut = time.monotonic()
    with verrou:
        son = modele.generate_audio(random.choice(choix), en_mots(texte.strip()))
    son = son.detach().cpu().numpy() if hasattr(son, "detach") else np.asarray(son)
    son = np.asarray(son, dtype=np.float32).squeeze()
    crete = float(np.max(np.abs(son))) if son.size else 0.0
    if crete:
        son = son / crete * 0.9
    print(f"[Voix] Kyutai : {len(son) / modele.sample_rate:.1f} s de voix en {time.monotonic() - debut:.1f} s",
          flush=True)
    tampon = io.BytesIO()
    with wave.open(tampon, "wb") as w:
        w.setparams((1, 2, modele.sample_rate, 0, "NONE", "not compressed"))
        w.writeframes((np.clip(son, -1, 1) * 32767).astype("<i2").tobytes())
    return tampon.getvalue()


class Requetes(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _repondre(self, code, corps, sorte="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", sorte)
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def do_GET(self):
        if self.path == "/etat":
            corps = {"pret": modele is not None, "humeurs": {h: len(v) for h, v in etats.items()}}
            self._repondre(200, json.dumps(corps).encode())
        else:
            self._repondre(404, b"{}")

    def do_POST(self):
        if self.path != "/dire":
            return self._repondre(404, b"{}")
        try:
            demande = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            texte = str(demande.get("texte") or "")
            if modele is None:
                return self._repondre(503, b'{"erreur": "pas pret"}')
            if not any(c.isalnum() for c in texte):
                return self._repondre(400, b'{"erreur": "texte vide"}')
            self._repondre(200, dire(texte, demande.get("humeur")), "audio/wav")
        except Exception as exc:
            self._repondre(500, json.dumps({"erreur": f"{type(exc).__name__}: {exc}"[:300]}).encode())


def surveiller_parent(pid):
    """Attend la fin du service vocal (son numéro de processus), puis s'arrête."""
    import os
    if os.name == "nt":
        import ctypes
        noyau = ctypes.windll.kernel32
        poignee = noyau.OpenProcess(0x00100000, False, pid)          # SYNCHRONIZE
        if not poignee:
            os._exit(0)                                            # déjà parti
        noyau.WaitForSingleObject(poignee, 0xFFFFFFFF)
        os._exit(0)
    while os.getppid() == pid:
        time.sleep(2)
    os._exit(0)


def main():
    if "--essai" in sys.argv:
        charger(cpu="--cpu" in sys.argv)
        texte = " ".join(a for a in sys.argv[1:] if not a.startswith("--")) or "Salut Édi, c'est Phospho."
        sortie = ROOT / "voix_essais" / "serveur_essai.wav"
        sortie.parent.mkdir(exist_ok=True)
        sortie.write_bytes(dire(texte))
        print("Écrit :", sortie)
        return
    if "--parent" in sys.argv:
        pid = int(sys.argv[sys.argv.index("--parent") + 1])
        threading.Thread(target=surveiller_parent, args=(pid,), daemon=True).start()
    serveur = HTTPServer(("127.0.0.1", PORT), Requetes)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    import faulthandler                        # bloqué plus de 90 s : on écrit où (diagnostic)
    faulthandler.dump_traceback_later(90, exit=False)
    try:
        try:
            charger(cpu="--cpu" in sys.argv)
        except Exception as exc:
            if "--cpu" in sys.argv:
                raise
            print(f"[Voix] Kyutai : carte graphique en panne ({type(exc).__name__}: {str(exc)[:120]}), "
                  "nouvel essai sur le processeur", flush=True)
            for v in etats.values():
                v.clear()
            charger(cpu=True)
    except Exception as exc:
        print(f"[Voix] Kyutai pas chargé ({type(exc).__name__}: {str(exc)[:200]}), Piper garde la parole",
              flush=True)
        serveur.shutdown()
        return
    finally:
        faulthandler.cancel_dump_traceback_later()
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
