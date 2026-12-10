"""Essai du détecteur de bordel : photo avec la caméra du salon, note par Ollama.

Usage :
  python3 menage_test.py              photo avec la caméra UGREEN 2K
  python3 menage_test.py photo.jpg    note une photo déjà prise
  python3 menage_test.py --modele qwen2.5vl:3b   essaie un autre modèle
  python3 menage_test.py --zones      dessine les zones sur la photo (cameras_test/zones.jpg)
  python3 menage_test.py --reference photo.jpg   compte l'appart rangé : ce sera le zéro
  python3 menage_test.py --compare    compare chaque zone avec la photo rangée (ce qui a été ajouté)
Chaque photo est d'abord recalée sur la photo rangée (la webcam peut bouger un peu) :
cameras_test/recalage.jpg montre le résultat (les deux photos mélangées : pas de flou = bien recalé).
Les zones viennent de menage_zones.json (dessinées avec python3 menage_zones.py),
sinon de ZONES plus bas.
Tout reste en local (Ollama, port 11434). La photo va dans cameras_test/.
Le vrai détecteur, qui tourne tout seul toutes les 3 heures, est menage.py : ce script s'en sert pour les essais.
"""
import json
import os
import sys
import time

import list_cameras
import menage
from menage import (CONSIGNE_COMPARE, changement, compter, decouper, modele_charge, noter,
                    prendre_photo, recaler)

# Les zones de départ, en fractions de l'image (x, y), si menage_zones.json n'existe pas.
# Les vraies se dessinent avec python3 menage_zones.py.
ZONES = {
    # le canapé et la table basse se cachent l'un l'autre sur cette photo : une seule zone
    "table_basse": ("a coffee table in front of a sofa (count what lies on both; "
                    "cushions and blankets that belong to the sofa do not count)",
                    [(.03, 0), (.43, 0), (.43, .40), (.13, .56), (.08, .50), (.03, .30)]),
    "fond":        ("a black metal piece of furniture in the back",
                    [(.41, .05), (.53, .05), (.53, .42), (.43, .45), (.41, .30)]),
    "sol":         ("the floor",
                    [(.43, .42), (.53, .42), (.63, .38), (.63, .62), (.48, .62), (.43, .52)]),
    # la chaise blanche entre le bureau et la table basse, sert de desserte
    "chaise":      ("the seat of a white chair, used as a side table",
                    [(.14, .56), (.30, .47), (.43, .47), (.48, .62), (.53, .62), (.53, .93),
                     (.18, .93)]),
    "bureau":      ("the desk in the foreground (the microphone arm does not count)",
                    [(.53, .62), (.63, .62), (.63, .12), (1, 0), (1, 1), (.15, 1), (.15, .93),
                     (.53, .93)]),
}
COULEURS = [(43, 255, 136), (255, 194, 77), (77, 195, 255), (255, 92, 138),
            (197, 139, 255), (255, 138, 61), (125, 255, 224), (232, 255, 92)]   # comme menage_zones.html

CONSIGNE = (
    "This is a part of a photo of a small apartment: {zone}. "
    "Gray areas are masked: ignore them. "
    "Ignore people (someone may be sitting at the desk) and what they wear, "
    "and ignore the microphone arm (a long dark metal arm with springs and a cable). "
    "List the objects lying around here that should be put away. "
    "Group identical objects in ONE entry with their number "
    "(3 identical objects = one entry with nombre 3). Never write the same entry twice. "
    "A pair of shoes is one object. "
    "For each entry: what it is (in French, 2 to 4 words), how many, its type. "
    "Only list objects you are sure you see. If nothing lies around, return an empty list."
)

def charger_zones():
    """[(nom, description pour le modèle, points)] : menage_zones.json (menage.charger_zones), sinon ZONES."""
    return menage.charger_zones() or [(nom.replace("_", " "), description, points)
                                      for nom, (description, points) in ZONES.items()]


def apercu(fichier, sortie):
    """Dessine les zones sur la photo, pour vérifier qu'elles tombent bien."""
    from PIL import Image, ImageDraw
    image = Image.open(fichier).convert("RGBA")
    w, h = image.size
    calque = Image.new("RGBA", image.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(calque)
    for k, (zone, _, points) in enumerate(charger_zones()):
        pts = [(x * w, y * h) for x, y in points]
        c = COULEURS[k % len(COULEURS)]
        d.polygon(pts, fill=c + (60,), outline=c + (255,), width=6)
        try:
            d.text(pts[0], " " + zone, fill=(255, 255, 255, 255), font_size=h // 25)
        except TypeError:                  # vieux Pillow : police par défaut
            d.text(pts[0], " " + zone, fill=(255, 255, 255, 255))
    Image.alpha_composite(image, calque).convert("RGB").save(sortie, quality=85)


REFERENCE_PHOTO = str(menage.REFERENCE_PHOTO)


def melange(reference, photo, sortie):
    """Les deux photos mélangées, en plus petit : net = bien recalé, doublé = décalé."""
    from PIL import Image
    a = reference.convert("RGB").resize((1280, round(1280 * reference.height / reference.width)))
    b = photo.convert("RGB").resize(a.size)
    Image.blend(a, b, 0.5).save(sortie, quality=85)


REFERENCE = os.path.join(list_cameras.DOSSIER, "reference.json")


def charger_reference():
    """Nombre d'objets par zone quand l'appart est rangé ({} s'il n'y en a pas)."""
    try:
        with open(REFERENCE, encoding="utf-8") as f:
            return {k: int(v) for k, v in json.load(f)["zones"].items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def enregistrer_reference(comptes, fichier):
    """Garde les comptes de l'appart rangé, et sa photo (cameras_test/reference.jpg)."""
    import shutil
    photo = os.path.join(list_cameras.DOSSIER, "reference.jpg")
    if os.path.abspath(fichier) != os.path.abspath(photo):
        shutil.copyfile(fichier, photo)
    data = {"photo": "reference.jpg", "date": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "zones": {z: sum(c.values()) for z, c in comptes.items()}}
    with open(REFERENCE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def en_plus(comptes, reference):
    """Objets en plus de l'appart rangé, par zone (jamais moins de 0)."""
    return {z: max(0, sum(c.values()) - reference.get(z, 0)) for z, c in comptes.items()}


def total(comptes):
    """Nombre d'objets qui traînent, toutes zones."""
    return sum(sum(c.values()) for c in comptes.values())


def note(comptes):
    """Note de bordel provisoire : 1 point tous les 3 objets, 10 au plus."""
    return min(10, round(total(comptes) / 3))


def main():
    from PIL import Image
    args = sys.argv[1:]
    if "--modele" in args:
        i = args.index("--modele")
        menage.MODELE = args[i + 1]
        del args[i:i + 2]
    options = {a for a in args if a.startswith("--")}
    args = [a for a in args if not a.startswith("--")]
    voir_zones, reference, comparer = ("--zones" in options, "--reference" in options,
                                       "--compare" in options)
    if args:
        fichier = args[0]
    else:
        fichier = os.path.join(list_cameras.DOSSIER, "menage.jpg")
        print("Photo du salon...")
        prendre_photo(fichier)
    if voir_zones:
        sortie = os.path.join(list_cameras.DOSSIER, "zones.jpg")
        apercu(fichier, sortie)
        print(f"Zones dessinées dans {sortie}")
        return 0
    image = Image.open(fichier).convert("RGB")
    zones = charger_zones()

    # recalage sur la photo rangée (sauf pour la référence elle-même)
    photo_rangee, valide = None, None
    if not reference and os.path.exists(REFERENCE_PHOTO):
        photo_rangee = Image.open(REFERENCE_PHOTO).convert("RGB")
        image, valide, message = recaler(image, photo_rangee)
        print(message)
        if valide is not None:
            melange(photo_rangee, image, os.path.join(list_cameras.DOSSIER, "recalage.jpg"))
    if comparer and photo_rangee is None:
        print("Pas de photo rangée : lance d'abord python3 menage_test.py --reference <photo>")
        return 1

    print(f"{menage.MODELE} regarde {fichier} ...")
    if not modele_charge():
        print("(le modèle n'est pas encore en mémoire : la première zone prend 1 à 2 minutes)")
    comptes, listes, parts, duree = {}, {}, {}, 0
    for zone, description, points in zones:
        parts[zone] = changement(photo_rangee, image, valide, points) if photo_rangee else None
        print(f"  {zone} ...", end=" ", flush=True)
        if comparer:
            objets, d = noter([decouper(photo_rangee, points), decouper(image, points)],
                              CONSIGNE_COMPARE.format(zone=description))
        else:
            objets, d = noter([decouper(image, points)], CONSIGNE.format(zone=description))
        comptes[zone], listes[zone], duree = compter(objets), objets, duree + d
        print(f"{d:.0f} s")

    pc = lambda z: "-" if parts[z] is None else f"{parts[z]:.0%}"
    if reference:
        enregistrer_reference(comptes, fichier)
        print(f"\nRéférence « appart rangé » enregistrée ({total(comptes)} objets, {duree:.0f} s) :")
        for zone, _, _ in zones:
            print(f"  {zone[:16]:<17}{sum(comptes[zone].values()):>3}")
    elif comparer:
        n = total(comptes)
        x = "s" if n > 1 else ""
        print(f"\nNote de bordel : {min(10, round(n / 2))}/10   "
              f"({n} objet{x} ajouté{x} depuis la photo rangée, {duree:.0f} s)\n")
        print(f"  {'zone':<17}{'changé':>7}{'ajoutés':>9}")
        for zone, _, _ in zones:
            print(f"  {zone[:16]:<17}{pc(zone):>7}{sum(comptes[zone].values()):>9}")
    else:
        ref = charger_reference()
        plus = en_plus(comptes, ref)
        if ref:
            n = sum(plus.values())
            print(f"\nNote de bordel : {min(10, round(n / 2))}/10   "
                  f"({n} objet{'s' if n > 1 else ''} de plus que rangé, {duree:.0f} s)\n")
        else:
            print(f"\nNote de bordel : {note(comptes)}/10   ({total(comptes)} objets, {duree:.0f} s)")
            print("(pas encore de référence : python3 menage_test.py --reference <photo rangée>)\n")
        print(f"  {'zone':<17}{'changé':>7}{'vus':>5}{'rangé':>7}{'en plus':>9}")
        for zone, _, _ in zones:
            r = str(ref[zone]) if zone in ref else "?"
            print(f"  {zone[:16]:<17}{pc(zone):>7}{sum(comptes[zone].values()):>5}{r:>7}{plus[zone]:>9}")
    print()
    for zone, _, _ in zones:
        if listes[zone]:
            print(f"  {zone} : " + " ; ".join(
                f"{o.get('nombre', 1)} {o.get('quoi', '?')}" for o in listes[zone]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
