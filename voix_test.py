"""Essai d'une nouvelle voix pour Phospho : Chatterbox Multilingual (Resemble AI), sur la carte graphique.

Ne touche à rien de Box Screen : tourne dans son propre environnement, .phospho-voix/.
  .phospho-voix/Scripts/python.exe voix_test.py            les phrases d'essai
  .phospho-voix/Scripts/python.exe voix_test.py "texte"    une phrase à toi

1. Piper dit une phrase avec la voix actuelle de Phospho (fr_FR-tom-medium) : c'est la voix de référence.
2. Chatterbox redit les phrases d'essai avec cette voix, sur plusieurs tons (calme, normal, énervé).
3. Tout est rangé dans voix_essais/ (hors git). Le temps de calcul de chaque phrase est affiché.
"""
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parent
SORTIE = ROOT / "voix_essais"
PIPER = ROOT / "models" / "piper" / "fr_FR-tom-medium.onnx"

REFERENCE = ("Salut Édi, c'est Phospho. J'ai passé la nuit à ranger mes disques, et j'ai trouvé un vieux morceau "
             "que tu n'écoutes plus du tout. On le remet ce soir, ou tu préfères que je le garde pour moi ?")

# (nom du fichier, texte, exaggeration, cfg_weight) : exaggeration monte = plus d'émotion ; cfg_weight bas = plus lent
ESSAIS = [
    ("1_calme", "Bonne nuit Édi. Je baisse les lumières, je reste là si tu as besoin de moi.", 0.3, 0.5),
    ("2_normal", "Trois victoires d'affilée ! Tu sais que Hush n'a jamais aussi bien joué ce mois-ci ?", 0.5, 0.5),
    ("3_content", "Attends, attends... c'est ta centième écoute de ce morceau. On fête ça, non ?", 0.8, 0.4),
    ("4_enerve", "Édi, ça fait trois jours que le carton de pizza est sur la table. Tu comptes le garder en souvenir ?",
     1.1, 0.3),
    ("5_anglais_melange", "J'ai lancé ta playlist, mais franchement, ce titre, c'est un vrai banger, tu trouves pas ?",
     0.6, 0.5),
]


def piper_reference(chemin):
    """La voix actuelle de Phospho, sur une phrase d'une dizaine de secondes."""
    from piper import PiperVoice
    voix = PiperVoice.load(PIPER)
    morceaux = list(voix.synthesize(REFERENCE))
    son = np.concatenate([m.audio_float_array for m in morceaux])
    sf.write(chemin, son, morceaux[0].sample_rate)
    print(f"Référence Piper : {chemin.name} ({len(son) / morceaux[0].sample_rate:.1f} s)")


def main():
    import torch
    if not torch.cuda.is_available():
        raise SystemExit("PyTorch ne voit pas la carte graphique : réinstalle torch avec --index-url .../cu124")
    print("Carte :", torch.cuda.get_device_name(0))
    SORTIE.mkdir(exist_ok=True)
    reference = SORTIE / "0_reference_piper.wav"
    piper_reference(reference)

    from chatterbox.mtl_tts import ChatterboxMultilingualTTS
    debut = time.time()
    modele = ChatterboxMultilingualTTS.from_pretrained(device="cuda")
    print(f"Chatterbox chargé en {time.time() - debut:.1f} s")

    essais = ESSAIS
    if len(sys.argv) > 1:
        essais = [("perso", " ".join(sys.argv[1:]), 0.5, 0.5)]
    for nom, texte, exag, cfg in essais:
        for avec in (True, False):
            debut = time.time()
            options = {"audio_prompt_path": str(reference)} if avec else {}
            son = modele.generate(texte, language_id="fr", exaggeration=exag, cfg_weight=cfg, **options)
            son = son.squeeze().detach().cpu().numpy()
            calcul = time.time() - debut
            duree = len(son) / modele.sr
            fichier = SORTIE / f"{nom}_{'voix_phospho' if avec else 'voix_chatterbox'}.wav"
            sf.write(fichier, son, modele.sr)
            print(f"{fichier.name:42s} {duree:4.1f} s de voix, calculée en {calcul:4.1f} s")
    memoire = torch.cuda.max_memory_allocated() / 2**30
    print(f"Mémoire de la carte prise au plus : {memoire:.1f} Go")
    print("Les fichiers sont dans", SORTIE)


if __name__ == "__main__":
    main()
