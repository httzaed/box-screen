"""Outil pour dessiner les zones du détecteur de bordel sur la photo de la caméra.

Usage : python3 menage_zones.py [photo]
Ouvre une page dans le navigateur (menage_zones.html). On y dessine les zones
(bureau, chaise, table basse...) sur la photo, puis « Enregistrer » écrit
menage_zones.json, que menage.py (le relevé toutes les 3 heures) et menage_test.py utilisent tout seuls.
La photo sur laquelle on dessine devient aussi la référence de l'appart rangé (cameras_test/reference.jpg) :
c'est à elle que chaque nouvelle photo est comparée. L'ancienne référence est gardée en reference.avant.jpg.
Photo par défaut : la référence actuelle, sinon cameras_test/menage.jpg. « Nouvelle photo » en reprend une
(à faire quand l'appart est rangé).
« Terminer » dans la page (ou Ctrl+C ici) arrête l'outil.
"""
import json
import math
import os
import shutil
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import menage
import menage_test
import phospho_page

ICI = Path(__file__).resolve().parent
PAGE = ICI / "menage_zones.html"
FICHIER = ICI / "menage_zones.json"
REFERENCE = Path(menage.REFERENCE_PHOTO)
PHOTO_NOUVELLE = Path(menage_test.list_cameras.DOSSIER) / "menage.jpg"
PHOTO_DEFAUT = REFERENCE if REFERENCE.exists() else PHOTO_NOUVELLE
MAX_CORPS = 200_000
MAX_ZONES = 20
MAX_POINTS = 60

etat = {"photo": PHOTO_DEFAUT, "origine": ""}
verrou = threading.Lock()


def zones_actuelles():
    """Les zones enregistrées, sinon celles écrites dans menage_test.py."""
    try:
        data = json.loads(FICHIER.read_text(encoding="utf-8"))
        return {"source": "fichier", "zones": data["zones"]}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {"source": "defaut", "zones": [
        {"nom": nom.replace("_", " "), "precision": "", "points": [list(p) for p in points]}
        for nom, (_, points) in menage_test.ZONES.items()]}


def nettoyer(data):
    """Vérifie les zones envoyées par la page. Renvoie la liste propre, ou ValueError."""
    zones = data.get("zones") if isinstance(data, dict) else None
    if not isinstance(zones, list) or not zones or len(zones) > MAX_ZONES:
        raise ValueError(f"il faut entre 1 et {MAX_ZONES} zones")
    propres, vus = [], set()
    for k, z in enumerate(zones, 1):
        if not isinstance(z, dict):
            raise ValueError(f"zone {k} illisible")
        pts = z.get("points")
        if not isinstance(pts, list) or not 3 <= len(pts) <= MAX_POINTS:
            raise ValueError(f"zone {k} : il faut entre 3 et {MAX_POINTS} points")
        points = []
        for p in pts:
            if not (isinstance(p, list) and len(p) == 2 and all(
                    isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in p)):
                raise ValueError(f"zone {k} : point illisible")
            points.append([round(min(1.0, max(0.0, float(v))), 4) for v in p])
        nom = " ".join(str(z.get("nom", "")).split())[:40] or f"zone {k}"
        base, n = nom, 2
        while nom.lower() in vus:                  # deux zones du même nom : la deuxième devient « nom 2 »
            nom, n = f"{base} {n}", n + 1
        vus.add(nom.lower())
        precision = " ".join(str(z.get("precision", "")).split())[:200]
        propres.append({"nom": nom, "precision": precision, "points": points})
    return propres


def taille(photo):
    """[largeur, hauteur] de la photo, ou None."""
    try:
        from PIL import Image
        with Image.open(photo) as im:
            return list(im.size)
    except Exception:
        return None


def enregistrer(zones, photo):
    """Écrit menage_zones.json (l'ancien est gardé en menage_zones.json.1)."""
    try:
        nom_photo = Path(photo).resolve().relative_to(ICI).as_posix()
    except ValueError:
        nom_photo = str(photo)
    data = {"photo": nom_photo, "taille": taille(photo),
            "enregistre": time.strftime("%Y-%m-%dT%H:%M:%S"), "zones": zones}
    # une ligne par zone, pour que le fichier reste lisible
    lignes = [f' "{cle}": {json.dumps(val, ensure_ascii=False)}' for cle, val in data.items() if cle != "zones"]
    lignes.append(' "zones": [\n  ' + ",\n  ".join(json.dumps(z, ensure_ascii=False) for z in zones) + "\n ]")
    tmp = FICHIER.with_name(FICHIER.name + ".tmp")
    tmp.write_text("{\n" + ",\n".join(lignes) + "\n}\n", encoding="utf-8")
    if FICHIER.exists():
        shutil.copyfile(FICHIER, FICHIER.with_name(FICHIER.name + ".1"))
    os.replace(tmp, FICHIER)
    return nouvelle_reference(photo)


def nouvelle_reference(photo):
    """Les zones sont dessinées sur cette photo : elle devient la référence de l'appart rangé.
    Renvoie True si la référence a changé (l'ancienne est gardée en reference.avant.jpg)."""
    photo = Path(photo).resolve()
    if not photo.exists() or photo == REFERENCE.resolve():
        return False
    if REFERENCE.exists():
        shutil.copyfile(REFERENCE, REFERENCE.with_name("reference.avant.jpg"))
    shutil.copyfile(photo, REFERENCE)
    return True


class Page(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def envoyer(self, code, corps, type_):
        self.send_response(code)
        self.send_header("Content-Type", type_)
        self.send_header("Content-Length", str(len(corps)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corps)

    def json(self, code, obj):
        self.envoyer(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self):
        chemin = self.path.split("?")[0]
        if chemin == "/":
            try:
                html = PAGE.read_text(encoding="utf-8")
            except OSError:
                return self.json(500, {"erreur": f"{PAGE.name} introuvable"})
            self.envoyer(200, html.replace("/*POLICES*/", phospho_page.polices(), 1).encode("utf-8"),
                         "text/html; charset=utf-8")
        elif chemin == "/photo":
            try:
                corps = Path(etat["photo"]).read_bytes()
            except OSError:
                return self.json(404, {"erreur": "pas de photo"})
            self.envoyer(200, corps, "image/jpeg")
        elif chemin == "/zones":
            self.json(200, zones_actuelles())
        elif chemin == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
        else:
            self.json(404, {"erreur": "inconnu"})

    def do_POST(self):
        chemin = self.path.split("?")[0]
        origine = self.headers.get("Origin")
        if origine and origine != etat["origine"]:   # seule notre page a le droit d'écrire
            return self.json(403, {"ok": False, "erreur": "origine refusée"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if not 0 <= n <= MAX_CORPS:
            return self.json(413, {"ok": False, "erreur": "envoi trop gros"})
        corps = self.rfile.read(n)
        if chemin == "/enregistrer":
            try:
                zones = nettoyer(json.loads(corps or b"{}"))
            except ValueError as e:
                return self.json(400, {"ok": False, "erreur": str(e)})
            with verrou:
                reference = enregistrer(zones, etat["photo"])
                if reference:
                    etat["photo"] = REFERENCE
            print(f"Zones enregistrées : {', '.join(z['nom'] for z in zones)}"
                  + (" (et la photo est la nouvelle référence)" if reference else ""))
            self.json(200, {"ok": True, "noms": [z["nom"] for z in zones], "fichier": FICHIER.name,
                            "reference": reference})
        elif chemin == "/nouvelle_photo":
            try:
                with verrou:
                    menage.prendre_photo(str(PHOTO_NOUVELLE))
                    etat["photo"] = PHOTO_NOUVELLE
            except Exception as e:
                return self.json(500, {"ok": False, "erreur": str(e)})
            self.json(200, {"ok": True})
        elif chemin == "/arreter":
            self.json(200, {"ok": True})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
        else:
            self.json(404, {"ok": False, "erreur": "inconnu"})


def main():
    if len(sys.argv) > 1:
        etat["photo"] = Path(sys.argv[1]).resolve()
    serveur = ThreadingHTTPServer(("127.0.0.1", 0), Page)      # port libre au hasard
    adresse = f"http://127.0.0.1:{serveur.server_address[1]}"
    etat["origine"] = adresse
    print(f"Page des zones : {adresse}/")
    print(f"Photo : {etat['photo']}")
    if not Path(etat["photo"]).exists():
        print("Pas encore de photo : le bouton « Nouvelle photo » de la page en prend une.")
    print("« Terminer » dans la page, ou Ctrl+C ici, pour arrêter.")
    webbrowser.open(adresse + "/")
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        serveur.server_close()
    print("Arrêté.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
