"""Les LED et la couleur du dashboard à la voix (17 décembre) : « mets les LED en blanc », « éteins les LED »,
« les LED à 30 % », « mets le dashboard en rose », « les LED et le dashboard en rose », « remets tout comme avant ».

Change seulement les couleurs et la lumière de led_fans (boîtier, ventilateurs, clavier), jamais les modes : des LED
qui suivent la musique continuent de la suivre. La carte graphique reste à part (gpu_led.py).
Le dashboard : une des dix palettes de couleurs.py ; la page ouverte change toute seule (ui/phospho/evenements.js).
« Comme avant » : les réglages d'avant le premier changement fait à la voix (phospho_leds.json, hors git).
Question « leds » de phospho_reponses.toml. Test : python3 -m unittest test_phospho_ordres
"""
import json
import os
import re
from pathlib import Path

FILE = Path(__file__).with_name("phospho_leds.json")
CHAMPS = ("case_color", "case_color2", "fan_color", "fan_color2", "keyboard_color", "keyboard_color2",
          "brightness", "keyboard_min_brightness")
COULEURS = {                  # mot dit : (couleur de led_colors, nom dit)
    "rouge": ("red", "rouge"), "corail": ("coral", "corail"), "orange": ("orange", "orange"),
    "dore": ("gold", "doré"), "or": ("gold", "or"), "jaune": ("yellow", "jaune"), "vert": ("green", "vert"),
    "verte": ("green", "vert"), "menthe": ("mint", "menthe"), "turquoise": ("teal", "turquoise"),
    "cyan": ("azure", "cyan"), "bleu": ("blue", "bleu"), "bleue": ("blue", "bleu"), "indigo": ("indigo", "indigo"),
    "lavande": ("lavender", "lavande"), "violet": ("violet", "violet"), "violette": ("violet", "violet"),
    "magenta": ("magenta", "magenta"), "rose": ("pink", "rose"), "blanc": ("white", "blanc"),
    "blanche": ("white", "blanc"), "chaud": ("warm_white", "blanc chaud"),
}
DASHBOARD = re.compile(r"\b(dashboard|dash ?board|dashbord|tableau de bord)\b")
# Les couleurs sans palette prennent la plus proche
PALETTES = {"red": "rouge", "coral": "orange", "orange": "orange", "gold": "or", "yellow": "or", "green": "vert",
            "mint": "vert", "teal": "cyan", "azure": "cyan", "blue": "bleu", "indigo": "violet", "lavender": "violet",
            "violet": "violet", "magenta": "rose", "pink": "rose", "white": "blanc", "warm_white": "blanc"}
AIDE = "Dis-moi une couleur, Hedi : rouge, orange, jaune, vert, bleu, violet, rose ou blanc."


def _lire():
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
        return {k: data[k] for k in (*CHAMPS, "dashboard") if k in data}
    except (OSError, ValueError, TypeError):
        return {}


def _garder(avant, **valeurs):
    """Le point de retour : les valeurs d'avant le premier changement à la voix. Plus rien à garder : pas de fichier."""
    garde = {**valeurs, **avant}
    if not garde:
        FILE.unlink(missing_ok=True)
        return
    tmp = FILE.with_name(FILE.name + ".tmp")
    tmp.write_text(json.dumps(garde), encoding="utf-8")
    os.replace(tmp, FILE)


def _dashboard(w):
    """La partie « dashboard » d'une phrase : (vrai si c'est fait, ce qu'il faut dire)."""
    import couleurs
    import reglages
    avant = _lire()
    if re.search(r"\b(comme avant|normale?|d avant)\b", w):
        if "dashboard" not in avant:
            return False, "Je n'ai pas changé le dashboard, Hedi."
        reglages._ecrire_json(couleurs.CONFIG, {"couleur": avant.pop("dashboard")})
        _garder(avant)
        return True, "Dashboard comme avant."
    directes = {"citron": "lime", "lime": "lime"}
    noms = [directes.get(m) or PALETTES[COULEURS[m][0]] for m in w.split() if m in directes or m in COULEURS]
    if not noms:
        return False, AIDE
    _garder(avant, dashboard=couleurs.couleur())
    reglages._ecrire_json(couleurs.CONFIG, {"couleur": noms[-1] if len(noms) > 1 and "chaud" in w.split() else noms[0]})
    return True, f"Dashboard en {dict(couleurs.COULEURS)[noms[0]].lower()}."


def regler(text, leds=None):
    """(vrai si c'est fait, ce qu'il faut dire). Les LED, le dashboard, ou les deux (« remets tout comme avant »)."""
    import phospho_reponses
    w = phospho_reponses.words(text)
    tout = re.search(r"\btout comme avant\b", w)
    faits = []
    if tout or re.search(r"\bleds?\b", w):
        faits.append(_leds(w, leds))
    if tout or DASHBOARD.search(w):
        faits.append(_dashboard(w))
    bons = [dit for ok, dit in faits if ok]
    if bons:
        return True, " ".join(bons)
    return False, "Je n'avais rien changé, Hedi." if tout else faits[0][1] if faits else AIDE


def _leds(w, leds=None):
    if leds is None:
        import led_fans as leds
    cfg, avant = leds.get_cfg(), _lire()
    ecran = {"dashboard": avant.pop("dashboard")} if "dashboard" in avant else {}
    if re.search(r"\b(comme avant|normales?|d avant)\b", w):
        if not avant:
            return False, "Je n'ai rien changé aux LED, Hedi."
        leds.set_cfg(**avant)
        _garder(ecran)
        return True, "LED comme avant."
    if re.search(r"\b(eteins|eteint|eteindre|eteignes|coupe|couper)\b", w):
        neuf, dit = {"brightness": 0.0, "keyboard_min_brightness": 0.0}, "LED éteintes."
    elif re.search(r"\b(allume|allumer|rallume|rallumer)\b", w) and not any(m in COULEURS for m in w.split()):
        neuf = {"brightness": avant.get("brightness") or 1.0,
                "keyboard_min_brightness": avant.get("keyboard_min_brightness", 0.3)}
        dit = "LED allumées."
    else:
        dites = [COULEURS[m] for m in w.split() if m in COULEURS]
        part = re.search(r"\b(\d{1,3})\b", w)
        neuf, mots = {}, []
        if dites:
            une = dites[-1] if dites[-1][0] == "warm_white" else dites[0]
            deux = une if une[0] == "warm_white" else dites[1] if len(dites) > 1 else une
            for zone in ("case", "fan", "keyboard"):
                neuf[f"{zone}_color"], neuf[f"{zone}_color2"] = une[0], deux[0]
            mots.append("en " + (une[1] if une == deux else f"{une[1]} et {deux[1]}"))
            if not cfg.get("brightness"):               # éteintes : une couleur les rallume
                neuf.update(brightness=avant.get("brightness") or 1.0,
                            keyboard_min_brightness=avant.get("keyboard_min_brightness", 0.3))
        if part:
            niveau = min(100, int(part.group(1)))
            neuf["brightness"] = niveau / 100
            mots.append(f"à {niveau} %")
        if not neuf:
            return False, AIDE
        dit = f"LED {' '.join(mots)}."
    _garder({**avant, **ecran}, **{k: cfg[k] for k in neuf if k in cfg})
    leds.set_cfg(**neuf)
    return True, dit
