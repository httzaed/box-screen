"""Les nombres écrits en lettres avant la voix Kyutai (voix_serveur.py).

Kyutai lit mal les chiffres (« 15 h 42 » sonnait comme de l'allemand, 13 décembre) : on les lui donne en mots.
Heures (15 h 42, 15h05, 15:42), décimaux (3,5 ou 1.2), pourcentages, ordinaux (1er, 2e, 100e),
milliers séparés par des espaces (3 000), « 1v2 » de Valorant (un contre deux), négatifs.
Piper n'en a pas besoin : seul voix_serveur.py s'en sert.
"""
import re

UNITES = ["zéro", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix", "onze", "douze",
          "treize", "quatorze", "quinze", "seize"]
DIZAINES = {2: "vingt", 3: "trente", 4: "quarante", 5: "cinquante", 6: "soixante"}


def _moins_de_100(n):
    if n <= 16:
        return UNITES[n]
    if n < 20:
        return "dix-" + UNITES[n - 10]
    d, u = divmod(n, 10)
    if d in (7, 9):                                    # soixante-dix, quatre-vingt-dix
        base = "soixante" if d == 7 else "quatre-vingt"
        reste = 10 + u
        if d == 7 and u == 1:
            return "soixante et onze"
        return base + "-" + _moins_de_100(reste)
    if d == 8:
        return "quatre-vingts" if u == 0 else "quatre-vingt-" + UNITES[u]
    if u == 0:
        return DIZAINES[d]
    if u == 1:
        return DIZAINES[d] + " et un"
    return DIZAINES[d] + "-" + UNITES[u]


def _moins_de_1000(n):
    c, r = divmod(n, 100)
    if c == 0:
        return _moins_de_100(r)
    tete = "cent" if c == 1 else UNITES[c] + " cent"
    if r == 0:
        return tete + ("s" if c > 1 else "")
    return tete + " " + _moins_de_100(r)


def cardinal(n):
    """Un entier en lettres (orthographe traditionnelle)."""
    if n < 0:
        return "moins " + cardinal(-n)
    if n < 1000:
        return _moins_de_1000(n)
    morceaux = []
    for valeur, nom in ((10 ** 9, "milliard"), (10 ** 6, "million")):
        q, n = divmod(n, valeur)
        if q:
            morceaux.append(f"{cardinal(q)} {nom}{'s' if q > 1 else ''}")
    q, n = divmod(n, 1000)
    if q:
        mots = cardinal(q)
        if mots.endswith(("cents", "quatre-vingts")):      # « deux cent mille », « quatre-vingt mille »
            mots = mots[:-1]
        morceaux.append("mille" if q == 1 else mots + " mille")
    if n:
        morceaux.append(_moins_de_1000(n))
    return " ".join(morceaux)


def ordinal(n, feminin=False):
    if n == 1:
        return "première" if feminin else "premier"
    mots = cardinal(n)
    if mots.endswith("cinq"):
        return mots + "uième"
    if mots.endswith("neuf"):
        return mots[:-1] + "vième"
    if mots.endswith("quatre-vingts") or mots.endswith("cents"):
        mots = mots[:-1]
    if mots.endswith("e"):
        mots = mots[:-1]
    return mots + "ième"


def _heure(h, m):
    h, m = int(h), int(m or 0)
    if not (0 <= h <= 24 and 0 <= m < 60):
        return None
    if h in (0, 24):
        texte = "minuit"
    elif h == 12:
        texte = "midi"
    else:
        mot = cardinal(h)
        mot = mot[:-2] + "une" if mot.endswith("un") else mot     # une heure, vingt et une heures
        texte = mot + (" heure" if h == 1 else " heures")
    return texte + (" " + cardinal(m) if m else "")


def _decimal(entier, apres):
    zeros = len(apres) - len(apres.lstrip("0"))
    reste = apres.lstrip("0")
    mots = ["zéro"] * zeros + ([cardinal(int(reste))] if reste else [])
    return cardinal(int(entier)) + " virgule " + " ".join(mots or ["zéro"])


SEP = "[   ]"
MOTIFS = [
    # heures : 15 h 42, 15h05, 15 h, 15:42
    (re.compile(r"\b(\d{1,2})\s?h\s?(\d{2})?\b(?![\w%])"), lambda m: _heure(m.group(1), m.group(2))),
    (re.compile(r"\b(\d{1,2}):(\d{2})\b"), lambda m: _heure(m.group(1), m.group(2))),
    # Valorant : 1v2, 1v1
    (re.compile(r"\b(\d)\s?v\s?(\d)\b", re.I), lambda m: f"{cardinal(int(m.group(1)))} contre {cardinal(int(m.group(2)))}"),
    # milliers séparés par des espaces : 3 000, 12 500 000
    (re.compile(rf"\b\d{{1,3}}(?:{SEP}\d{{3}})+\b"), lambda m: cardinal(int(re.sub(SEP, "", m.group())))),
    # ordinaux : 1er, 1re, 2e, 100e, 3ème
    (re.compile(r"\b(\d+)(er|re|ère|e|ème|eme)\b", re.I),
     lambda m: ordinal(int(m.group(1)), m.group(2).lower() in ("re", "ère"))),
    # décimaux : 3,5 ou 1.25
    (re.compile(r"\b(\d+)[.,](\d+)\b"), lambda m: _decimal(m.group(1), m.group(2))),
    # pourcentages
    (re.compile(r"(\d+)\s?%"), lambda m: cardinal(int(m.group(1))) + " pour cent"),
    # négatifs collés : -5
    (re.compile(r"(?<![\w-])-(\d+)\b"), lambda m: "moins " + cardinal(int(m.group(1)))),
    # le reste
    (re.compile(r"\d+"), lambda m: cardinal(int(m.group()))),
]


def en_mots(texte):
    """Remplace les nombres d'un texte par des mots."""
    for motif, faire in MOTIFS:
        texte = motif.sub(lambda m: faire(m) or m.group(), texte)
    return texte
