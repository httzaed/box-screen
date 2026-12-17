"""Les noms que Phospho entend mal (17 décembre, PLAN_PHOSPHO_MALIN.md étape 9).

Deux choses :
  - corriger(texte) : les erreurs vues dans son journal, réparées après coup (« Eddy » → « Hedi », « Bolo rachète des
    médias » → « Bolloré »…). Toujours actif, dans phospho_voice.py.
  - indice() : une liste de noms donnée à Whisper avant qu'il écrive. Risque : il peut inventer ces noms sur du bruit.
    Éteint tant que essai_oreilles.py ne l'a pas mesuré et que Hedi n'a pas dit oui (phospho_oreilles.json, hors git).
Bibliothèque standard seulement : voice_worker.py s'en sert aussi, dans l'atelier IA.
Test : python3 -m unittest test_phospho_noms
"""
import json
import re
import time
import unicodedata
from collections import Counter
from pathlib import Path

REGLAGE = Path(__file__).with_name("phospho_oreilles.json")
FIXES = ("Hedi", "Phospho", "Valo", "Sans Transition", "Bolloré", "Mélenchon", "DaVinci", "Discord")
ARTISTES = 12
JOURS = 60
GARDE = 10 * 60               # s
_cache = {"t": None, "noms": []}

CORRECTIONS = (
    # « mets du Eddy », « Eddy de Pretto » : un vrai Eddy, on n'y touche pas
    (re.compile(r"(?<!\bdu )(?<!\bde )(?<!d')\b(?:[EÉ]dd?(?:y|ie?)|H[eé]ddy|Hédi)\b(?! (?:de Pretto|Mitchell|Murphy|Merckx|Kenzo|Van))", re.I), "Hedi"),
    (re.compile(r"\bBoll?o(?=\b.*\b(?:m[ée]dias?|rach[eè]t|cnews|canal|europe 1|jdd|milliardaire))", re.I), "Bolloré"),
    (re.compile(r"\b(?:Boulor[ée]|Bolor[ée]|Beaulor[ée]|Bollor[eé]t?)(?!\w)", re.I), "Bolloré"),
    (re.compile(r"^\s*(?:Ovalo|O Valo|Ouvalo|Ouvre à l'eau)\s*[.?!]*\s*$", re.I), "Ouvre Valo"),
    # Le pote s'appelle Cass. « On casse tout », « Casse-toi » : le verbe ne bouge pas (minuscule, ou début de phrase)
    (re.compile(r"(?<=[\w,'] )(?:Casse|CAS|Cas)\b(?!-)|\b[Cc]asse(?= la menace\b)|(?<=oublie )casse\b(?!-)", re.UNICODE), "Cass"),
)
QU_ON = re.compile(r"^\s*(?:qu'on|quand|qu'en) (?P<qui>[\w-]+) (?:et|est|es) l[àa]\b", re.I)


def _plat(texte):
    t = unicodedata.normalize("NFKD", str(texte).lower())
    return re.findall(r"[a-z0-9]+", "".join(c for c in t if not unicodedata.combining(c)))


def corriger(texte):
    """La phrase avec les noms mal entendus remis à l'endroit."""
    for motif, bon in CORRECTIONS:
        texte = motif.sub(bon, texte)
    m = QU_ON.match(texte)                              # « Qu'on casse et là » → « Quand Cass est là »
    if m:
        try:
            import phospho_ordres
            pote = phospho_ordres._pote(m.group("qui"))
        except Exception:
            pote = None
        if pote:
            texte = f"Quand {pote} est là" + texte[m.end():]
    return texte


def noms(now=None):
    """Les noms utiles maintenant : les fixes, les potes retenus, les artistes les plus écoutés des 60 derniers jours."""
    now = time.time() if now is None else now
    if _cache["t"] is not None and 0 <= now - _cache["t"] < GARDE:
        return list(_cache["noms"])
    out = list(FIXES)
    try:
        import phospho_potes
        out += [p["prenom"] for p in phospho_potes.liste()][:8]
    except Exception:
        pass
    try:
        import wrapped
        compte = Counter(r["a"] for r in wrapped._prepare(wrapped.load_history())
                         if float(r.get("t") or 0) >= now - JOURS * 86400 and r.get("a"))
        out += [a for a, _ in compte.most_common(ARTISTES)]
    except Exception:
        pass
    _cache.update(t=now, noms=list(dict.fromkeys(str(n)[:40] for n in out)))
    return list(_cache["noms"])


def actif():
    try:
        return json.loads(REGLAGE.read_text(encoding="utf-8")).get("noms") is True
    except (OSError, ValueError, AttributeError):
        return False


def activer(oui):
    REGLAGE.write_text(json.dumps({"noms": bool(oui)}), encoding="utf-8")


def indice(reveil, force=False):
    """Ce qu'on donne à Whisper avant la phrase. reveil : elle commence par « Phospho ». None : rien."""
    nom = "Phospho ?" if reveil else None
    if not (force or actif()):
        return nom
    return ", ".join(noms()) + "." + (f" {nom}" if nom else "")


def recopie(texte, indice_donne):
    """Vrai si Whisper n'a fait que recopier la liste (au moins 3 mots, tous dedans)."""
    mots = _plat(texte)
    return len(mots) >= 3 and set(mots) <= set(_plat(indice_donne or ""))
