"""Le jeu de Phospho : ce que le serveur donne à la page du jeu.

La page est `phospho_jeu.html`, une page à part du dashboard. `control_server.py` la sert sur
http://127.0.0.1:7420/jeu et lui donne les images de Phospho rangées dans `phospho_kit/`
(les mêmes que sur le boîtier : tenue normale et tenue rouge, un visage par image).

Ici : seulement lire ces fichiers, sans rien écrire. Le jeu lui-même (le langage des bots,
la vie du quartier) est dans la page, testé par `test_phospho_jeu.cjs`.

Test : python3 -m unittest test_phospho_jeu
"""
import re
from pathlib import Path

ICI = Path(__file__).parent
PAGE = ICI / "phospho_jeu.html"
KIT_DIR = ICI / "phospho_kit"

# Un nom d'image du kit : la tenue, un tiret, le visage. Rien d'autre (pas de chemin).
_NOM = re.compile(r"(normal|valo)-[a-z0-9]{1,24}")


def page():
    """Le texte de la page du jeu, ou None si le fichier manque."""
    try:
        return PAGE.read_text(encoding="utf-8")
    except OSError:
        return None


def kit_image(nom):
    """Les octets de `phospho_kit/<nom>.png`, ou None (nom refusé, image absente)."""
    if not isinstance(nom, str) or not _NOM.fullmatch(nom):
        return None
    try:
        return (KIT_DIR / (nom + ".png")).read_bytes()
    except OSError:
        return None
