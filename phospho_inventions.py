"""Les inventions de Phospho : le labo est son atelier.

La nuit (au retour de Hedi après une longue absence, comme la couture et le thérémine), Phospho avance d'une étape
sur son invention. Chaque étape apporte une pièce et une phrase-indice. Le plan se dessine peu à peu sur le panneau
« Chantier » du labo. Hedi ne sait pas ce qu'il construit : le nom n'est jamais donné avant la fin.

La dernière étape n'arrive que si la nouveauté existe vraiment dans Box Screen (`module` : un fichier Python du
projet). Sinon, Phospho attend sa dernière pièce. Le jour de la fin, l'invention est nommée et annoncée, et la
nouveauté se met en marche : son module demande `finie(id)` avant de servir.

À NE JAMAIS DIRE À HEDI : ce qu'il y a dans PROGRAMME. Voir PLAN_INVENTIONS.md (mêmes règles).

Sans IA, sans réseau. Données : phospho_inventions.json, à côté de phospho_vie.json (hors git).
Essai : python3 phospho_inventions.py --nuit (une étape tout de suite, notée comme essai).
Test : python3 -m unittest test_phospho_inventions
"""
import importlib.util
import json
import os
import threading
import time
from pathlib import Path

NAME = "phospho_inventions.json"
FILE = None                   # None : à côté de phospho_vie.json (les tests qui déplacent l'un déplacent l'autre)
ECART = 16 * 3600             # s au moins entre deux nuits de chantier : une pause de l'après-midi n'est pas une nuit
ATTENTE = "Il me manque une dernière pièce, Hedi. Elle n'existe pas encore. Quelqu'un doit me la fabriquer. Tu t'en occupes ?"

_lock = threading.RLock()

# Le programme, dans l'ordre. Une invention :
#   id, nom (dit seulement à la fin), module (le fichier Python de la nouveauté : sans lui, pas de dernière étape),
#   annonce (ce qu'il dit le jour de la fin), etapes (une par nuit : la pièce, l'indice qu'il en dit, le trait du plan).
# Le plan est un dessin au trait, en chemins SVG sur une grille de 200 x 120. Chaque étape en ajoute un morceau.
# Ses tics sont voulus : il dit souvent « Hedi » et finit souvent par une question.
PROGRAMME = [
    {"id": "radio", "nom": "La radio de Phospho", "module": "phospho_radio",
     "annonce": "Hedi, c'est fini. J'ai construit une radio. Ma radio à moi. Dis « Phospho, lance la radio », tu veux ?",
     "etapes": [
         {"piece": "Un mât en acier",
          "indice": "Cette nuit, j'ai monté un mât. Il touche presque le plafond du labo. Tu devines ?",
          "trait": "M40 112 L50 22 L60 112 M43 86 L57 86 M45 66 L55 66 M47 46 L53 46 M43 86 L55 66 M57 86 L45 66 M45 66 L53 46 M55 66 L47 46"},
         {"piece": "Une bobine de cuivre",
          "indice": "J'ai enroulé du cuivre toute la nuit. Trois cents tours. Je ne dis rien de plus, d'accord ?",
          "trait": "M66 104 q4 -9 8 0 q4 -9 8 0 q4 -9 8 0 q4 -9 8 0 M66 104 L60 104 M98 104 L104 104"},
         {"piece": "Un petit cristal",
          "indice": "J'ai trouvé un cristal. Il vibre tout seul quand on lui parle. Bizarre, non ?",
          "trait": "M120 34 l6 -4 l6 4 v9 l-6 4 l-6 -4 z M126 30 v17"},
         {"piece": "Des lampes en verre",
          "indice": "Des lampes en verre, comme dans les très vieux appareils. Elles chauffent. Tu sens d'ici ?",
          "trait": "M104 76 a6 8 0 1 1 12 0 v7 h-12 z M120 76 a6 8 0 1 1 12 0 v7 h-12 z M108 75 v6 M124 75 v6"},
         {"piece": "Une petite grille ronde",
          "indice": "Une grille ronde, avec un pied. Il va falloir que je m'habitue à parler dedans. Tu me trouves timide ?",
          "trait": "M152 58 a9 9 0 1 0 18 0 a9 9 0 1 0 -18 0 M154 55 h14 M153 59 h16 M154 63 h14 M161 67 v18 M152 85 h18"},
         {"piece": "Un cadran à aiguille",
          "indice": "Un cadran avec une aiguille. J'ai écrit des chiffres dessus, mais je ne sais pas encore à quoi ils servent. Une idée ?",
          "trait": "M92 90 h58 v22 h-58 z M105 107 a16 16 0 0 1 32 0 M121 107 l8 -11 M108 101 l2 2 M121 94 v3 M134 101 l-2 2"},
         {"piece": "Une pile de disques",
          "indice": "J'ai emprunté des disques dans ma chambre. Je les remets après, promis. Tu ne m'en veux pas ?",
          "trait": "M168 104 a12 6 0 1 0 24 0 a12 6 0 1 0 -24 0 M168 98 a12 6 0 0 1 24 0 M168 92 a12 6 0 0 1 24 0 M168 92 v12 M192 92 v12"},
         {"piece": "Trois notes",
          "indice": "J'ai composé trois notes cette nuit. Toujours les mêmes, dans le même ordre. Ça reste en tête, non ?",
          "trait": "M14 36 v-14 l10 -3 v14 M24 33 v-14 l10 -3 v14 M14 36 a3 2 0 1 1 -1 -1 M24 33 a3 2 0 1 1 -1 -1 M34 30 a3 2 0 1 1 -1 -1"},
         {"piece": "Un panneau lumineux",
          "indice": "Un panneau avec deux mots qui s'allument en rouge. Je ne te dis pas lesquels. Tu es curieux ?",
          "trait": "M134 8 h48 v15 h-48 z M138 12 h40 M138 19 h40"},
         {"piece": "Les ondes",
          "indice": "Tout est branché. J'ai appuyé sur le bouton, et quelque chose est parti dans l'air. Tu as entendu ?",
          "trait": "M62 20 a10 10 0 0 1 0 14 M67 15 a17 17 0 0 1 0 24 M72 10 a24 24 0 0 1 0 34 M38 20 a10 10 0 0 0 0 14 M33 15 a17 17 0 0 0 0 24 M28 10 a24 24 0 0 0 0 34"},
     ]},
]
_BY_ID = {row["id"]: row for row in PROGRAMME}
_RANG = {row["id"]: i + 1 for i, row in enumerate(PROGRAMME)}   # pour la page : un numéro, jamais l'id (il trahirait l'invention)


def _file():
    if FILE is not None:
        return Path(FILE)
    import phospho_vie
    return Path(phospho_vie.STATE).with_name(NAME)


def _num(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def _state():
    """L'état sur le disque, nettoyé : les nuits notées, dans l'ordre. Une nuit : {"n", "id", "etape", "at", "t"}."""
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data["nuits"] = [row for row in data.get("nuits") or []
                     if isinstance(row, dict) and row.get("id") in _BY_ID and _num(row.get("at"))
                     and isinstance(row.get("etape"), int)]
    vus = data.get("vus")
    data["vus"] = [x for x in vus if isinstance(x, str)] if isinstance(vus, list) else []
    return data


def _save(state):
    path = _file()
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def pret(module):
    """Vrai si la nouveauté existe dans le projet (son fichier Python est là). Remplacé dans les tests."""
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def _faites(rows, invention_id):
    return sum(row["id"] == invention_id for row in rows)


def finies_ids(rows):
    return [inv["id"] for inv in PROGRAMME if _faites(rows, inv["id"]) >= len(inv["etapes"])]


def en_cours(rows):
    """L'invention du chantier et sa prochaine étape (1 pour la première nuit). None : le programme est fini."""
    for inv in PROGRAMME:
        done = _faites(rows, inv["id"])
        if done < len(inv["etapes"]):
            return inv["id"], done + 1
    return None


def finie(invention_id):
    """Vrai si l'invention est finie : sa nouveauté peut servir. Les modules des nouveautés le demandent."""
    with _lock:
        return invention_id in finies_ids(_state()["nuits"])


def nuit(now, force=False):
    """Hedi revient d'une longue absence : Phospho a avancé d'une étape. Renvoie la nuit notée, ou None (la dernière
    a moins de 16 h, le programme est fini, ou il attend sa dernière pièce). force : une étape tout de suite
    (essai à la main) ; elle fait avancer le chantier mais ne compte pas pour les 16 h."""
    with _lock:
        state = _state()
        rows = state["nuits"]
        real = [row["at"] for row in rows if not row.get("essai")]
        if real and not force and now - real[-1] < ECART:
            return None
        step = en_cours(rows)
        if step is None:
            return None
        invention_id, etape = step
        inv = _BY_ID[invention_id]
        if etape >= len(inv["etapes"]) and not pret(inv["module"]):
            if state.get("attente") != invention_id:
                state["attente"] = invention_id
                try:
                    _save(state)
                except OSError:
                    pass
            return None
        row = {"n": (rows[-1]["n"] + 1) if rows else 1, "id": invention_id, "etape": etape, "at": round(now, 1),
               "t": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now))}
        if force:
            row["essai"] = True
        if etape >= len(inv["etapes"]):
            row["fini"] = True
            state.pop("attente", None)
        rows.append(row)
        try:
            _save(state)
        except OSError as exc:
            print(f"[PHOSPHO] inventions : nuit non notée ({type(exc).__name__})", flush=True)
            return None
        return row


def vu(cle):
    """La page a montré ce que Phospho avait à dire (une étape, ou la fin) : il ne le redit pas à chaque ouverture."""
    if not isinstance(cle, str) or not cle:
        return False
    with _lock:
        state = _state()
        if cle in state["vus"]:
            return True
        state["vus"] = (state["vus"] + [cle])[-50:]
        try:
            _save(state)
        except OSError:
            return False
        return True


def view(now=None):
    """Ce que le panneau « Chantier » du labo reçoit. Le nom de l'invention en cours n'y est jamais : seulement
    les pièces déjà arrivées, leurs traits du plan, l'indice de la dernière nuit et le nombre de nuits."""
    with _lock:
        state = _state()
    rows = state["nuits"]
    out = {"chantier": None, "finies": [], "dire": None}
    for inv_id in finies_ids(rows):
        inv = _BY_ID[inv_id]
        last = [row for row in rows if row["id"] == inv_id][-1]
        out["finies"].append({"id": inv_id, "nom": inv["nom"], "annonce": inv["annonce"], "at": last["at"],
                              "plan": [e["trait"] for e in inv["etapes"]]})
    step = en_cours(rows)
    if step is not None:
        inv_id, etape = step
        inv = _BY_ID[inv_id]
        done = inv["etapes"][:etape - 1]
        mine = [row for row in rows if row["id"] == inv_id]
        out["chantier"] = {
            "nuit": etape - 1, "nuits": len(inv["etapes"]),
            "pieces": [e["piece"] for e in done],
            "plan": [e["trait"] for e in done],
            "indice": done[-1]["indice"] if done else "",
            "depuis": mine[0]["at"] if mine else None,
            "attente": state.get("attente") == inv_id,
        }
    # Ce que Phospho a à dire en ouvrant le labo, une seule fois : la fin d'une invention, sinon le dernier indice
    if rows:
        last = rows[-1]
        cle = f"{_RANG[last['id']]}:{last['etape']}"
        if cle not in state["vus"]:
            inv = _BY_ID[last["id"]]
            texte = inv["annonce"] if last.get("fini") else inv["etapes"][last["etape"] - 1]["indice"]
            out["dire"] = {"cle": cle, "texte": texte, "fini": bool(last.get("fini"))}
    if out["chantier"] and out["chantier"]["attente"] and not out["dire"]:
        cle = f"attente:{_RANG[step[0]]}"
        if cle not in state["vus"]:
            out["dire"] = {"cle": cle, "texte": ATTENTE, "fini": False}
    return out


def for_prompt():
    """Une ligne pour ses réponses (cerveau de Phospho) : il a un chantier secret, sans dire ce que c'est."""
    seen = view()
    ch = seen["chantier"]
    parts = []
    if ch and ch["nuit"]:
        parts.append(f"Tu construis en secret une invention dans ton labo (nuit {ch['nuit']} sur {ch['nuits']}). "
                     f"Pièces déjà là : {', '.join(ch['pieces'])}. Ne dis jamais ce que c'est, même si on te le demande.")
    if seen["finies"]:
        parts.append("Tes inventions finies : " + ", ".join(f["nom"] for f in seen["finies"]) + ".")
    return " ".join(parts)


if __name__ == "__main__":
    import sys
    if "--nuit" in sys.argv:
        made = nuit(time.time(), force=True)
        print("Rien de neuf : programme fini, ou il attend sa dernière pièce." if made is None else
              f"Nuit {made['n']} : étape {made['etape']}" + (" (invention finie)" if made.get("fini") else ""))
    seen = view()
    ch = seen["chantier"]
    if ch:
        print(f"Chantier : nuit {ch['nuit']} sur {ch['nuits']}" + (" (attend sa dernière pièce)" if ch["attente"] else ""))
        for piece in ch["pieces"]:
            print(f"  - {piece}")
    else:
        print("Pas de chantier en cours.")
    print(f"Inventions finies : {len(seen['finies'])}")
