#!/usr/bin/env python3
"""titres.py : les invités (« ft. ») que l'extension YouTube mélangeait.

Jusqu'au 17 décembre, l'extension (youtube_sync/content.js) ne prenait que le premier mot après « ft. », le
mettait en minuscules et le déplaçait à la fin du titre : « Video ft. Ravyn Lenae » arrivait en
« Video  Lenae ft.  ravyn ». Les deux espaces après « ft. » signent ce cas.

- reparer(titre) : le nom mélangé → le bon nom (les majuscules perdues sont devinées).
- abimer(titre)  : le bon nom → l'ancien nom mélangé. Les réglages de paroles d'avant (décalage, version
  choisie) sont rangés sous cet ancien nom : lyrics_source s'en sert pour les reprendre.

Ranger les fichiers qui ont l'ancienne clé (extraits, analyses, jeu de rythme, blind test), launcher FERMÉ :
    python3 titres.py            montre ce qui changerait, ne touche à rien
    python3 titres.py --ranger   le fait (une copie .before-titres.json.bak de chaque fichier d'abord)
"""
import json
import re
import shutil
import socket
import sys
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
_MELANGE = re.compile(r"^(.*?)\s*\bft\. {2,}(\S+)\s*$", re.IGNORECASE)
_TROU = re.compile(r"\( | {2,}| (?=,)")          # l'endroit d'où « ft. X » a été retiré
_FT = re.compile(r"ft\.\s+[^\s,]+", re.IGNORECASE)


def _majuscule(mot, suite):
    """Les majuscules sont perdues : « jt » → JT, « jeez SUAVE » → JEEZ, « ravyn » → Ravyn."""
    nom = suite.strip(" ,)]")
    if re.fullmatch(r"[a-z]{1,3}\W*", mot) or (len(nom) > 1 and nom.isupper()):
        return mot.upper()
    return mot[:1].upper() + mot[1:]


def reparer(titre):
    """« Video (Visualizer)  Lenae ft.  ravyn » → « Video (Visualizer) ft. Ravyn Lenae ». Sinon, rien ne change."""
    m = _MELANGE.match(titre) if isinstance(titre, str) else None
    if not m or re.search(r"\bft\. {2,}", m.group(1), re.IGNORECASE):
        return titre
    corps, mot = m.groups()
    trou = _TROU.search(corps)
    if corps.endswith("(") or not trou:
        return f"{corps}{'' if corps.endswith('(') else ' '}ft. {_majuscule(mot, '')}".strip()
    avant, suite = corps[:trou.start()], corps[trou.end():]
    debut = avant + ("(" if trou.group().startswith("(") else " ")
    nom = re.split(r"\s[–—|]\s|\s?[(\[]", suite)[0]
    return f"{debut}ft. {_majuscule(mot, nom)}{'' if suite.startswith(',') else ' '}{suite}".strip()


def abimer(titre):
    """Le nom que l'ancienne extension aurait envoyé (copie de son calcul)."""
    invites = _FT.findall(titre or "")
    if not invites:
        return titre
    uniques = list(dict.fromkeys(i.lower() for i in invites))
    fin = " ".join("ft. " + u.split(".")[1] for u in uniques)
    return f"{_FT.sub('', titre).strip()} {fin}"


# ── Ranger les fichiers ───────────────────────────────────────────────────────

# fichier → les dictionnaires rangés par morceau (« artiste|titre »)
FICHIERS = {"extraits/index.json": ("morceaux", "echecs"), "analyses/index.json": ("morceaux", "echecs"),
            "rythme.json": ("partition", "oreille", "decalages"), "blindtest.json": ("rates",)}


def changements(ecoutes):
    """{ancienne clé: (nouvelle clé, titre propre)} d'après l'historique d'écoute."""
    import wrapped
    out = {}
    for r in ecoutes:
        titre = r.get("title") or ""
        if reparer(titre) == titre:
            continue
        artiste = wrapped.clean_artist(r.get("artist"))[0]
        ancien = wrapped.clean_title(titre, r.get("artist"), repare=False)[0]
        nouveau = wrapped.clean_title(titre, r.get("artist"))[0]
        a, b = (f"{wrapped._key(artiste)}|{wrapped._key(t)}" for t in (ancien, nouveau))
        if a != b:
            out[a] = (b, nouveau)
    return out


def ranger(data, parties, cles):
    """Change les clés dans data. Si la nouvelle clé existe déjà, elle gagne et l'ancienne reste. Renvoie la liste."""
    faits = []
    for partie in parties:
        d = data.get(partie)
        if not isinstance(d, dict):
            continue
        for ancien, (nouveau, titre) in cles.items():
            if ancien in d and nouveau not in d:
                d[nouveau] = d.pop(ancien)
                if isinstance(d[nouveau], dict) and "title" in d[nouveau]:
                    d[nouveau]["title"] = titre
                faits.append(f"{partie} : {ancien} → {nouveau}")
    for p in data.get("parties") or []:                    # jeu de rythme : l'historique des parties
        if isinstance(p, dict) and p.get("cle") in cles:
            p["cle"] = cles[p["cle"]][0]
    return faits


def main(argv):
    import wrapped
    faire = "--ranger" in argv
    if faire:
        with socket.socket() as s:
            s.settimeout(1)
            if s.connect_ex(("127.0.0.1", 7420)) == 0:
                print("Le launcher tourne encore : ferme-le d'abord, sinon il réécrirait par-dessus.")
                return 1
    cles = changements(wrapped.load_history())
    for nom, parties in FICHIERS.items():
        f = DOSSIER / nom
        if not f.exists():
            continue
        data = json.loads(f.read_text(encoding="utf-8"))
        faits = ranger(data, parties, cles)
        print(f"{nom} : {len(faits)} à ranger" if not faire else f"{nom} : {len(faits)} rangés")
        for x in faits:
            print("   ", x)
        if faire and faits:
            copie = f.with_name(f.stem + ".before-titres.json.bak")
            if not copie.exists():
                shutil.copy2(f, copie)
            tmp = f.with_name(f.name + ".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(f)
    if not faire:
        print("Rien n'a été changé. Pour le faire, launcher fermé : python3 titres.py --ranger")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
