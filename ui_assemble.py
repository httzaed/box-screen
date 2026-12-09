"""Assemble la page du dashboard à partir de `ui/page.html` et de ses morceaux.

`ui/page.html` est le squelette : les balises, les commentaires de bloc, et une ligne
par morceau à inclure :

    /*@inclure ui/valorant/recap.js*/        dans un <style> ou un <script>
    <!--@inclure ui/chambre/chambre.html-->  dans le HTML

Chaque ligne est remplacée par le contenu du fichier, tel quel. Le navigateur reçoit donc
une seule page, comme avant le découpage. Rien d'autre n'est transformé.

    python3 ui_assemble.py --verifie          contrôle les morceaux (à lancer après chaque écriture)
    python3 ui_assemble.py --ou 8123          dit à quel morceau appartient la ligne 8123 de la page
    python3 ui_assemble.py --compare F.html   compare la page assemblée à un fichier, octet par octet
    python3 ui_assemble.py --sha              empreinte de la page assemblée

Test : python3 -m unittest test_ui_assemble
"""
import hashlib
import re
import sys
import threading
from pathlib import Path

ICI = Path(__file__).parent
SQUELETTE = ICI / "ui" / "page.html"

# Le saut de ligne qui suit la marque fait partie de la marque : le morceau apporte le sien.
_INCLURE = re.compile(rb"(?:/\*|<!--)@inclure (ui/[A-Za-z0-9_./-]+)(?:\*/|-->)(?:\r?\n)?")
_cache = {"cle": None, "octets": b""}
_verrou = threading.Lock()


def morceaux(squelette=None):
    """Les chemins inclus par le squelette, dans l'ordre de la page (ex. 'ui/labo/labo.css')."""
    if squelette is None:
        squelette = SQUELETTE.read_bytes()
    return [m.group(1).decode("ascii") for m in _INCLURE.finditer(squelette)]


def _lire(chemin):
    if ".." in chemin.split("/"):
        raise ValueError(f"Chemin refusé dans ui/page.html : {chemin}")
    try:
        data = (ICI / chemin).read_bytes()
    except OSError as e:
        raise FileNotFoundError(f"Morceau de page introuvable : {chemin} (cité dans ui/page.html)") from e
    if data and not data.endswith(b"\n"):
        data += b"\r\n"            # un morceau sans saut de ligne final ne doit pas coller au suivant
    return data


def _parties(squelette):
    """Découpe le squelette : liste de (chemin ou None, octets)."""
    parts, pos = [], 0
    for m in _INCLURE.finditer(squelette):
        if m.start() > pos:
            parts.append((None, squelette[pos:m.start()]))
        chemin = m.group(1).decode("ascii")
        parts.append((chemin, _lire(chemin)))
        pos = m.end()
    if pos < len(squelette):
        parts.append((None, squelette[pos:]))
    return parts


def _cle():
    """Change dès qu'un fichier de la page change (date et taille de chacun)."""
    st = SQUELETTE.stat()
    cle = [(st.st_mtime_ns, st.st_size)]
    for chemin in morceaux():
        st = (ICI / chemin).stat()
        cle.append((chemin, st.st_mtime_ns, st.st_size))
    return cle


def octets():
    """La page entière, en octets. Relue seulement si un fichier a changé."""
    with _verrou:
        try:
            cle = _cle()
        except OSError:
            cle = None
        if cle is None or cle != _cache["cle"]:
            data = b"".join(d for _, d in _parties(SQUELETTE.read_bytes()))
            _cache["cle"], _cache["octets"] = cle, data
        return _cache["octets"]


def page():
    """La page entière, en texte, fins de ligne en \\n (ce que lisait `read_text` avant le découpage)."""
    return octets().decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")


def ou(ligne):
    """(chemin, ligne dans ce fichier) pour une ligne de la page assemblée (la première est 1).
    Une ligne à cheval sur deux fichiers est comptée dans celui où elle finit."""
    vue, dernier = 0, (None, None)
    for chemin, data in _parties(SQUELETTE.read_bytes()):
        n = data.count(b"\n")
        dernier = (chemin or "ui/page.html (squelette)", ligne - vue if chemin else None)
        if ligne <= vue + n:
            return dernier
        vue += n
    return dernier if ligne == vue + 1 else (None, None)


def verifie():
    """Liste des problèmes trouvés (vide si tout va bien)."""
    soucis = []
    squelette = SQUELETTE.read_bytes()
    cites = morceaux(squelette)
    for chemin in sorted(set(cites)):
        if cites.count(chemin) > 1:
            soucis.append(f"{chemin} : cité {cites.count(chemin)} fois dans ui/page.html")
    for chemin in ["ui/page.html"] + cites:
        f = ICI / chemin
        if not f.is_file():
            soucis.append(f"{chemin} : fichier absent")
            continue
        data = f.read_bytes()
        if not data:
            soucis.append(f"{chemin} : fichier vide")
        if b"\x00" in data:
            soucis.append(f"{chemin} : octet nul (écriture abîmée)")
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            soucis.append(f"{chemin} : pas de l'UTF-8")
        if chemin != "ui/page.html":
            if data and not data.endswith(b"\n"):
                soucis.append(f"{chemin} : pas de saut de ligne à la fin (fichier coupé ?)")
            if _INCLURE.search(data):
                soucis.append(f"{chemin} : une marque @inclure dans un morceau (elle ne serait pas suivie)")
    connus = set(cites) | {"ui/page.html"}
    for f in sorted((ICI / "ui").rglob("*")):
        rel = f.relative_to(ICI).as_posix()
        if f.is_file() and f.suffix in (".css", ".js", ".html") and ".before-" not in f.name and rel not in connus:
            soucis.append(f"{rel} : fichier présent mais cité nulle part dans ui/page.html")
    if soucis:
        return soucis
    data = b"".join(d for _, d in _parties(squelette))
    if not data.rstrip().endswith(b"</body></html>"):
        soucis.append("la page ne finit pas par </body></html>")
    return soucis


def _main(argv):
    for flux in (sys.stdout, sys.stderr):          # console Windows : ne jamais planter sur un caractère
        try:
            flux.reconfigure(errors="replace")
        except Exception:
            pass
    if "--verifie" in argv:
        soucis = verifie()
        for s in soucis:
            print("PROBLÈME :", s)
        if not soucis:
            data = octets()
            lignes = data.count(b"\n") + 1
            print(f"OK : {len(morceaux())} morceaux, page de {len(data)} octets, {lignes} lignes")
        return 1 if soucis else 0
    if "--ou" in argv:
        ligne = int(argv[argv.index("--ou") + 1])
        chemin, n = ou(ligne)
        print(f"ligne {ligne} de la page : {chemin}" + (f", ligne {n}" if n else ""))
        return 0
    if "--compare" in argv:
        autre = Path(argv[argv.index("--compare") + 1]).read_bytes()
        data = octets()
        if data == autre:
            print(f"IDENTIQUE : {len(data)} octets")
            return 0
        i = next((k for k, (a, b) in enumerate(zip(data, autre)) if a != b), min(len(data), len(autre)))
        ligne = data[:i].count(b"\n") + 1
        print(f"DIFFÉRENT : {len(data)} octets contre {len(autre)}, premier écart à l'octet {i} (ligne {ligne} de la page)")
        return 1
    if "--sha" in argv:
        print(hashlib.sha256(octets()).hexdigest())
        return 0
    print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
