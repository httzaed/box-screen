"""Phospho entend-il mieux avec la liste des noms ? (17 décembre, phospho_noms.py)

Tu dis 14 phrases, puis Whisper les relit deux fois : sans la liste, et avec. Il relit aussi 80 bruits déjà gardés
(models/phospho_exemples/non_auto_*.wav, aucune parole dedans) pour voir si la liste lui fait inventer des noms.
Rien ne part sur internet. Tes phrases restent dans essai_oreilles/ (hors git).

Launcher fermé (micro et carte graphique libres) :
  .phospho-ia/Scripts/python.exe essai_oreilles.py            enregistrer, puis comparer
  .phospho-ia/Scripts/python.exe essai_oreilles.py --relire   comparer avec les phrases déjà enregistrées
"""
import sys
import time
import wave
from pathlib import Path

import phospho_noms

DOSSIER = Path(__file__).with_name("essai_oreilles")
BRUITS = 80
# (phrase à dire, noms qui doivent être écrits)
PHRASES = [
    ("Quand Cass est là, mets les LED en rose", ["Cass"]),
    ("Pourquoi Bolloré rachète des médias ?", ["Bolloré"]),
    ("Ouvre Valo", ["Valo"]),
    ("Tu penses quoi de Mélenchon ?", ["Mélenchon"]),
    ("Baisse le son de Discord", ["Discord"]),
    ("Ouvre DaVinci", ["DaVinci"]),
    ("Hedi revient dans cinq minutes", ["Hedi"]),
    ("Je bosse sur Sans Transition ce soir", ["Sans Transition"]),
    ("On casse tout et on recommence", []),
    ("Il fait quel temps demain ?", []),
    ("Monte un peu le volume", []),
]


def phrases():
    """Les phrases fixes, plus trois avec tes artistes du moment."""
    artistes = [n for n in phospho_noms.noms() if n not in phospho_noms.FIXES][-phospho_noms.ARTISTES:][:3]
    return PHRASES + [(f"Mets du {a}", [a]) for a in artistes]


def trouves(texte, attendus):
    """Combien de noms attendus sont écrits (accents et majuscules ignorés)."""
    plat = " ".join(phospho_noms._plat(texte))
    return sum(f" {' '.join(phospho_noms._plat(n))} " in f" {plat} " for n in attendus)


def inventes(texte, deja=""):
    """Les noms de la liste écrits alors que personne ne les a dits."""
    return [n for n in phospho_noms.noms() if trouves(texte, [n]) and not trouves(deja, [n])]


def lire_wav(chemin):
    import numpy as np
    with wave.open(str(chemin), "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768


def enregistrer(liste):
    import numpy as np
    import voice_worker
    DOSSIER.mkdir(exist_ok=True)
    print(f"{len(liste)} phrases. Parle comme d'habitude, sans dire « Phospho ». Ctrl+C pour arrêter.")
    for n, (phrase, _) in enumerate(liste, 1):
        input(f"\n[{n}/{len(liste)}] Entrée, puis dis : {phrase}")
        audio = voice_worker.capture(lambda: True)
        if audio is None or not len(audio):
            print("  Rien entendu, on passe.")
            (DOSSIER / f"{n:02d}.wav").unlink(missing_ok=True)
            continue
        with wave.open(str(DOSSIER / f"{n:02d}.wav"), "wb") as out:
            out.setparams((1, 2, voice_worker.RATE, 0, "NONE", "not compressed"))
            out.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
        print(f"  OK ({len(audio) / voice_worker.RATE:.1f} s)")


def comparer(liste):
    import voice_worker
    parole = voice_worker.Speech()
    parole.load()
    parole.load_big()
    if getattr(parole, "big", None) is None:
        raise SystemExit("Le gros Whisper n'est pas chargé : ferme le launcher et réessaie.")
    avec = phospho_noms.indice(False, force=True)
    print(f"\nLa liste donnée : {avec}\n")

    def ecrire(son, indice):
        return parole._transcribe(son, indice, model=parole.big, language="fr", beam=5)

    bons, total, faux = [0, 0], 0, [0, 0]
    ecrire(lire_wav(next(iter(sorted(DOSSIER.glob("*.wav"))))), None)      # le premier passage est toujours lent
    temps = [0.0, 0.0]
    for n, (phrase, attendus) in enumerate(liste, 1):
        chemin = DOSSIER / f"{n:02d}.wav"
        if not chemin.exists():
            continue
        son, textes = lire_wav(chemin), []
        for i, indice in enumerate((None, avec)):
            debut = time.monotonic()
            textes.append(ecrire(son, indice))
            temps[i] += time.monotonic() - debut
            bons[i] += trouves(textes[i], attendus)
            faux[i] += len(inventes(textes[i], phrase))
        total += len(attendus)
        print(f"{n:2d}. {phrase}\n      sans : {textes[0]}\n      avec : {textes[1]}")
    bruits = sorted((voice_worker.ROOT / "models" / "phospho_exemples").glob("non_auto_*.wav"))[-BRUITS:]
    ecrits, sur_bruit = [0, 0], [[], []]
    for chemin in bruits:
        son = lire_wav(chemin)
        for i, indice in enumerate((None, avec)):
            texte = ecrire(son, indice)
            ecrits[i] += bool(texte.strip())
            if inventes(texte):
                sur_bruit[i].append(texte)
    print("\n                              sans la liste   avec la liste")
    print(f"noms bien écrits              {bons[0]:>3} sur {total:<3}      {bons[1]:>3} sur {total}")
    print(f"noms inventés dans tes phrases {faux[0]:>6}          {faux[1]:>6}")
    print(f"bruits où il écrit des mots   {ecrits[0]:>3} sur {len(bruits):<3}      {ecrits[1]:>3} sur {len(bruits)}")
    print(f"bruits où il invente un nom   {len(sur_bruit[0]):>3} sur {len(bruits):<3}      {len(sur_bruit[1]):>3} sur {len(bruits)}")
    print(f"temps pour tes phrases        {temps[0]:>5.1f} s         {temps[1]:>5.1f} s")
    for texte in sur_bruit[1][:6]:
        print(f"   inventé : {texte[:100]}")
    mieux = bons[1] > bons[0] and faux[1] <= faux[0] and len(sur_bruit[1]) <= len(sur_bruit[0]) + len(bruits) // 40
    print("\nMon avis : " + ("la liste aide, sans inventer. Tu peux l'allumer." if mieux else "laisse-la éteinte."))
    return mieux


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    choix = phrases()
    if "--relire" not in sys.argv:
        enregistrer(choix)
    if not list(DOSSIER.glob("*.wav")):
        raise SystemExit("Aucune phrase enregistrée.")
    comparer(choix)
    oui = input("\nAllumer la liste des noms ? (o/n) ").strip().lower().startswith("o")
    phospho_noms.activer(oui)
    print("Allumée. Relance le launcher." if oui else "Éteinte.")
