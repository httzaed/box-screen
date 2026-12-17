"""La couleur du dashboard (17 décembre) : dix palettes, choisies dans la page de réglages (touche U).

Les palettes sont dans ui/tableau/palettes.css (une par bloc). Ici : leurs noms, la couleur choisie, gardée dans
dashboard.json, et son écriture sur <body> quand le serveur envoie la page (data-couleur), pour que le dashboard
s'ouvre tout de suite dans la bonne couleur.

L'écran du boîtier prend la même couleur (`boitier()`, lu à chaque image par render_audio_viz.py et render_ascii.py),
sauf en vert : là, il garde ses dégradés d'origine (violet vers orange).
En mode Valorant, le rouge du dashboard reste (body.valo passe avant les palettes).
Ajouter une couleur : un bloc dans palettes.css, une ligne dans COULEURS. Test : python3 -m unittest test_couleurs
"""
import json
import re
import time
from pathlib import Path

CONFIG = Path(__file__).resolve().parent / "dashboard.json"
PALETTES = Path(__file__).resolve().parent / "ui" / "tableau" / "palettes.css"
# L'écran du boîtier : le ton de la palette pour chaque couleur dessinée, et la couleur d'origine (gardée en vert).
# viz1 vers viz2 : le dégradé du spectre ; ascii1 vers ascii2 : celui du texte ASCII au repos.
BOITIER_TONS = {"sig": "sig", "fond": "pan2", "ink": "ink", "viz1": "alt", "viz2": "sig", "label": "dim2",
                "ascii1": "sig", "ascii2": "alt"}
BOITIER_VERT = {"sig": (43, 255, 136), "fond": (4, 25, 14), "ink": (234, 255, 243), "viz1": (140, 82, 255),
                "viz2": (255, 145, 77), "label": (180, 160, 255), "ascii1": (221, 0, 255), "ascii2": (255, 40, 0)}
_boitier = {"t": None, "couleur": None, "tons": BOITIER_VERT}
COULEURS = (
    ("vert", "Vert"), ("rouge", "Rouge"), ("violet", "Violet"), ("bleu", "Bleu"), ("cyan", "Cyan"),
    ("rose", "Rose"), ("orange", "Orange"), ("or", "Or"), ("lime", "Citron"), ("blanc", "Blanc"),
)
DEFAUT = "vert"


def reglages():
    """{"couleur": ...}, relu à chaque fois. Fichier absent, abîmé ou couleur inconnue : vert."""
    try:
        data = json.loads(CONFIG.read_text(encoding="utf-8-sig"))
        choix = data.get("couleur") if isinstance(data, dict) else None
    except (OSError, ValueError):
        choix = None
    return {"couleur": choix if choix in [c for c, _ in COULEURS] else DEFAUT}


def couleur():
    return reglages()["couleur"]


def habiller(page):
    """La page du dashboard avec la couleur choisie écrite sur <body>."""
    return page.replace("</head><body>", f'</head><body data-couleur="{couleur()}">', 1)


def ton(nom, defaut, id_=None):
    """Un ton de la palette choisie (« sig », « pan2 »...), en #rrggbb ; defaut si on ne le trouve pas."""
    try:
        bloc = re.search(r"\.pal-%s\{([^}]*)\}" % (id_ or couleur()), PALETTES.read_text(encoding="utf-8"))
        return re.search(r"--p-%s:(#[0-9a-f]{6})" % nom, bloc.group(1)).group(1)
    except (OSError, AttributeError):
        return defaut


def boitier(now=None):
    """Les couleurs de l'écran du boîtier (clés de BOITIER_VERT), en (r, v, b).
    Appelé à chaque image : le choix est relu au plus une fois par seconde. Au moindre problème, celles d'origine."""
    now = time.monotonic() if now is None else now
    if _boitier["t"] is not None and 0 <= now - _boitier["t"] < 1:
        return _boitier["tons"]
    _boitier["t"] = now
    choix = couleur()
    if choix != _boitier["couleur"]:
        tons = dict(BOITIER_VERT)
        if choix != DEFAUT:
            for cle, nom in BOITIER_TONS.items():
                h = ton(nom, None, choix)
                if h:
                    tons[cle] = tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))
        _boitier.update(couleur=choix, tons=tons)
    return _boitier["tons"]
