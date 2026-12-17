"""Les habitants de la ville de Phospho (PLAN_VILLE.md, étape 8). Pour l'instant : les 12 fondateurs.

Choix de Hedi (15 décembre) : 12 fondateurs le premier jour, puis une naissance à chaque étape d'écoute (pas encore fait).
Ils sont écrits à l'avance dans phospho_habitants.toml (relu s'il change), sans IA. Ils naissent dans le labo (touche N) :
la page demande la liste (GET /api/habitants), joue la scène, et prévient à chaque naissance (POST /api/habitants/nes).
Une personne née l'est pour toujours : sa date est gardée dans habitants.json. Scène coupée : les autres naissent la fois d'après.
Dans la ville (touche Y), la page les fait vivre avec leurs heures : « dort », « ailleurs » (ui/ville/habitants.js).
« camp » et « secret » servent à l'histoire de la ville : ils ne sortent jamais d'ici (sinon Hedi lirait la suite dans la page).

Essai : python3 habitants.py (qui est né), python3 habitants.py --oublier (tout le monde retourne dans les tubes)
Test : python3 -m unittest test_habitants
"""
import json
import os
from pathlib import Path
import threading
import time
import tomllib

ROOT = Path(__file__).resolve().parent
LISTE = ROOT / "phospho_habitants.toml"
FICHIER = ROOT / "habitants.json"
PUBLIC = ("id", "nom", "metier", "quartier", "veut", "habitude", "dort", "ailleurs")

_lock = threading.Lock()


def fondateurs():
    """Les fondateurs, dans l'ordre des naissances. Fichier illisible : personne (le labo garde sa scène sans nom)."""
    try:
        data = tomllib.loads(LISTE.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        print(f"[Habitants] {LISTE.name} illisible : {exc}", flush=True)
        return []
    return [f for f in data.get("fondateur", []) if f.get("id") and f.get("nom")]


def _lire():
    try:
        data = json.loads(FICHIER.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    if not isinstance(data.get("nes"), dict):
        data["nes"] = {}
    return data


def _ecrire(data):
    tmp = Path(str(FICHIER) + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, FICHIER)


def view():
    """Pour la page : chaque fondateur, et sa date de naissance (None : encore dans son tube)."""
    nes = _lire()["nes"]
    return {"fondateurs": [{**{k: f.get(k) for k in PUBLIC}, "ne": nes.get(f["id"])} for f in fondateurs()]}


def naitre(ident, now=None):
    """Quelqu'un vient de sortir de son tube. True si on le connaît. Déjà né : sa première date reste."""
    if ident not in {f["id"] for f in fondateurs()}:
        return False
    with _lock:
        data = _lire()
        if ident not in data["nes"]:
            data["nes"][ident] = round(time.time() if now is None else now)
            _ecrire(data)
    return True


def main():
    import argparse
    import sys
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    parser = argparse.ArgumentParser(description="Les habitants de la ville de Phospho")
    parser.add_argument("--oublier", action="store_true", help="tout le monde retourne dans les tubes (pour revoir la scène)")
    if parser.parse_args().oublier:
        with _lock:
            _ecrire({**_lire(), "nes": {}})
        print("Les fondateurs sont de retour dans les tubes.")
    for f in view()["fondateurs"]:
        ne = time.strftime("né·e le %d/%m à %H:%M", time.localtime(f["ne"])) if f["ne"] else "dans son tube"
        print(f"{f['nom']}, {f['metier']} : {ne}")


if __name__ == "__main__":
    main()
