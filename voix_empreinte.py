"""La signature d'une voix (17 décembre, PLAN_PHOSPHO_MALIN.md étape 10), dans l'atelier IA, sur le processeur.

Une phrase → 192 nombres (modèle CAM++ de 3D-Speaker, onnxruntime, environ 30 ms). Deux phrases de la même personne
donnent des nombres proches (score près de 1), deux personnes des nombres éloignés. On ne peut pas réécouter une
signature. Rien ne part sur internet, sauf le téléchargement du modèle (28 Mo, vérifié).
Qui parle est décidé par le serveur (phospho_qui.py) ; voice_worker.py ne fait qu'envoyer la signature.

  .phospho-ia/Scripts/python.exe voix_empreinte.py --apprendre   télécharge le modèle, apprend la voix de Hedi
  .phospho-ia/Scripts/python.exe voix_empreinte.py --micro       essai : parle (ou fais parler un pote), il dit le score
  .phospho-ia/Scripts/python.exe voix_empreinte.py --oublier     efface la voix de Hedi (Phospho redevient comme avant)

Test : python3 -m unittest test_phospho_qui
"""
import hashlib
import json
import os
import sys
import urllib.request
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
RATE = 16000
MODELE = ROOT / ".phospho-ia" / "models" / "campplus_sv_zh_en_16k.onnx"
ADRESSE = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/"
           "3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx")
SHA256 = "53cab20ba8f2eb2f6e2d89ecc18e88ef3222169b61b4419cbc13666744a4574b"
PAROLE_MIN = 1.0              # s de parole : en dessous, la signature ne veut rien dire
TRAME, PAS, FFT, MEL = 400, 160, 512, 80


def _banc():
    def mel(f):
        return 1127 * np.log(1 + np.asarray(f) / 700)
    points = np.linspace(mel(20.0), mel(RATE / 2), MEL + 2)
    f = mel(np.arange(FFT // 2) * RATE / FFT)
    bas, milieu, haut = points[:-2, None], points[1:-1, None], points[2:, None]
    return np.maximum(0, np.minimum((f - bas) / (milieu - bas), (haut - f) / (haut - milieu)))


BANC = _banc()
FENETRE = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(TRAME) / (TRAME - 1))) ** 0.85


def traits(son):
    """Les 80 bandes de fréquences toutes les 10 ms, comme Kaldi (vérifié : écart de 0,000005), moyenne retirée."""
    x = np.asarray(son, np.float64)
    n = 1 + (len(x) - TRAME) // PAS
    t = x[np.arange(TRAME)[None] + PAS * np.arange(n)[:, None]]
    t = t - t.mean(1, keepdims=True)
    t = np.concatenate([t[:, :1] * 0.03, t[:, 1:] - 0.97 * t[:, :-1]], 1) * FENETRE
    p = np.abs(np.fft.rfft(t, FFT))[:, :FFT // 2] ** 2
    m = np.log(np.maximum(p @ BANC.T, np.finfo(np.float32).eps))
    return (m - m.mean(0)).astype(np.float32)


def parole(son):
    """Le son sans ses silences (blocs de 20 ms, 100 ms gardés autour de la voix)."""
    son = np.asarray(son, np.float32)
    n = len(son) // 320
    if not n:
        return son[:0]
    blocs = son[:n * 320].reshape(n, 320)
    niveau = np.sqrt((blocs ** 2).mean(1))
    fort = niveau > max(0.004, 3 * float(np.quantile(niveau, 0.1)), 0.12 * float(np.quantile(niveau, 0.95)))
    garde = np.convolve(fort, np.ones(11), "same") > 0
    return blocs[garde].reshape(-1)


class Signature:
    """Le modèle, chargé à la première demande. Sans modèle, ou en panne : empreinte() donne None."""

    def __init__(self):
        self.session = None
        self.rate = False

    def empreinte(self, son):
        """(192 nombres, secondes de parole), ou (None, secondes)."""
        net = parole(son)
        duree = len(net) / RATE
        if duree < PAROLE_MIN or self.rate or not MODELE.is_file():
            return None, duree
        try:
            if self.session is None:
                import onnxruntime as ort
                options = ort.SessionOptions()
                options.intra_op_num_threads = 2
                self.session = ort.InferenceSession(str(MODELE), sess_options=options, providers=["CPUExecutionProvider"])
            e = self.session.run(None, {self.session.get_inputs()[0].name: traits(net[:RATE * 10])[None]})[0][0]
            return e / np.linalg.norm(e), duree
        except Exception as exc:
            self.rate = True
            print(f"[Voix] signature de la voix en panne ({type(exc).__name__}: {str(exc)[:120]})", flush=True)
            return None, duree


def telecharger():
    if MODELE.is_file() and hashlib.sha256(MODELE.read_bytes()).hexdigest() == SHA256:
        return
    print("Modèle des voix (28 Mo)…", flush=True)
    MODELE.parent.mkdir(parents=True, exist_ok=True)
    tmp = MODELE.with_name(MODELE.name + ".part")
    urllib.request.urlretrieve(ADRESSE, tmp)
    if hashlib.sha256(tmp.read_bytes()).hexdigest() != SHA256:
        tmp.unlink()
        raise SystemExit("Fichier abîmé, relance la commande.")
    os.replace(tmp, MODELE)
    print("  téléchargé et vérifié.")


def _lire(chemin):
    with wave.open(str(chemin), "rb") as w:
        if w.getframerate() != RATE or w.getnchannels() != 1 or w.getsampwidth() != 2:
            return np.empty(0, np.float32)
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768


def sons_de_hedi():
    """Tes phrases déjà enregistrées : l'entraînement du mot de réveil, et l'essai des oreilles."""
    exemples = ROOT / "models" / "phospho_exemples"
    return (sorted(p for p in exemples.glob("non_*.wav") if p.stem[4:].isdigit())
            + sorted((ROOT / "essai_oreilles").glob("*.wav")))


def apprendre():
    import phospho_qui
    telecharger()
    sig = Signature()
    es = [e for e, _ in (sig.empreinte(_lire(p)) for p in sons_de_hedi()) if e is not None]
    if len(es) < 6:
        raise SystemExit(f"Pas assez de phrases de toi ({len(es)}, il en faut 6). Lance d'abord essai_oreilles.py.")
    es = np.array(es)
    # Chaque phrase contre la moyenne des autres ; celles qui ne te ressemblent pas sont écartées
    somme = es.sum(0)
    scores = np.array([e @ ((somme - e) / np.linalg.norm(somme - e)) for e in es])
    bonnes = es[scores >= 0.4]
    if len(bonnes) < 6:
        raise SystemExit("Tes phrases ne se ressemblent pas assez entre elles. Colle ce message à Claude.")
    somme = bonnes.sum(0)
    scores = np.sort([e @ ((somme - e) / np.linalg.norm(somme - e)) for e in bonnes])
    phospho_qui.garder_hedi((somme / np.linalg.norm(somme)).tolist(), len(bonnes))
    print(f"C'est appris avec {len(bonnes)} phrases sur {len(es)}.")
    print(f"Tes scores : {scores[0]:.2f} au plus bas, {np.median(scores):.2f} au milieu.")
    print(f"Reconnu à partir de {phospho_qui.SEUIL_HEDI:.2f} : {100 * np.mean(scores >= phospho_qui.SEUIL_HEDI):.0f} % de tes phrases. "
          f"Pris pour un autre sous {phospho_qui.SEUIL_AUTRE:.2f} : {100 * np.mean(scores < phospho_qui.SEUIL_AUTRE):.0f} %.")


def micro():
    import phospho_qui
    import voice_worker
    telecharger()
    if not phospho_qui.hedi():
        raise SystemExit("Je ne connais pas encore ta voix : lance d'abord --apprendre.")
    sig = Signature()
    print("Ferme le launcher avant. Ctrl+C pour arrêter.")
    while True:
        input("\nEntrée, puis parle 2 ou 3 secondes : ")
        e, duree = sig.empreinte(voice_worker.capture(lambda: True))
        if e is None:
            print(f"  Pas assez de voix ({duree:.1f} s).")
            continue
        r = phospho_qui.juger(e.tolist(), duree)
        nom = {"hedi": "Hedi", "autre": "quelqu'un d'autre", None: "je ne suis pas sûr"}.get(r["qui"], r.get("prenom"))
        print(f"  {nom} · ressemblance avec Hedi {r['hedi']:.2f} · {duree:.1f} s de voix")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:] == ["--apprendre"]:
        apprendre()
    elif sys.argv[1:] == ["--micro"]:
        try:
            micro()
        except KeyboardInterrupt:
            print()
    elif sys.argv[1:] == ["--oublier"]:
        import phospho_qui
        phospho_qui.HEDI.unlink(missing_ok=True)
        print("Ta voix est effacée.")
    else:
        print(__doc__)
