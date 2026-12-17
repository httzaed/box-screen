"""Les ordres que tu apprends à Phospho (17 décembre), sans IA.

  « Phospho, quand je dis mode montage, ouvre DaVinci et coupe Discord »
  Il relit l'ordre et attend ton oui (une minute, sans redire son nom si la fenêtre de réponse est ouverte).
  Ensuite : « Phospho, mode montage ».

Si tu t'arrêtes après « quand je dis mode montage », il demande quoi faire et attend la suite. Avant ton oui, tu
peux ajouter : « et mets les LED en bleu ». Aussi : « tu connais quels ordres ? », « oublie l'ordre mode montage ».

Un ordre ne contient que des commandes que Phospho sait déjà faire (PERMIS : des actions de phospho_reponses.toml).
Ils peuvent aussi partir tout seuls (`comprendre_moment`, fil `_boucle` toutes les 5 s) :
  « quand Casse est là, mets les LED et le dashboard en rose »   un pote reconnu par la caméra (regard allumé, O) ;
                                        pas deux fois s'il s'absente moins de 30 min. Aussi « quand Casse s'en va ».
  « tous les soirs à 23 heures, éteins les LED »   « à 23 heures » sans « tous les » : une seule fois
  « quand je gagne, mets les LED en or »           aussi « quand je perds », « quand mon match est fini »
Phospho montre dans sa bulle qu'un ordre est parti (pour un pote : seulement s'il y a un raté, il vient de le saluer).

Rien d'autre ne peut y entrer : ni programme hors de sa liste, ni terminal, ni suppression. Chaque commande est
revérifiée au moment de la lancer. Devant un invité, il n'apprend et n'oublie aucun ordre (mais il les exécute).

Données : phospho_ordres.json (hors git). Les voir : python3 phospho_ordres.py
Appelé par phospho_voice.answer, après le carnet et avant les commandes. Test : python3 -m unittest test_phospho_ordres
"""
import difflib
import json
import os
import re
import threading
import time
from pathlib import Path

FILE = Path(__file__).with_name("phospho_ordres.json")
ORDRES_MAX = 30
ETAPES_MAX = 6
ATTENTE = 60                  # s pour dire oui
NOM_MAX = 6                   # mots
PERMIS = {"ouvrir", "volume_appli", "dj_lancer", "radio_lancer", "radio_couper", "media_suivant", "media_precedent",
          "media_pause", "media_lecture", "volume_plus", "volume_moins", "paroles_on", "paroles_off",
          "traduction_on", "traduction_off", "leds", "minuteur_lancer", "blindtest"}
# « tu ouvres DaVinci » → « ouvre DaVinci »
VERBES = {"ouvres": "ouvre", "ouvrir": "ouvre", "coupes": "coupe", "couper": "coupe", "montes": "monte",
          "monter": "monte", "baisses": "baisse", "baisser": "baisse", "lances": "lance", "lancer": "lance",
          "met": "mets", "mettre": "mets", "eteint": "éteins", "eteindre": "éteins", "allumes": "allume",
          "rallumes": "rallume", "affiches": "affiche", "enleves": "enlève", "remet": "remets", "demarres": "démarre"}
DEBUTS = set(VERBES) | {"ouvre", "coupe", "monte", "baisse", "lance", "mets", "eteins", "allume", "rallume", "affiche",
                        "enleve", "remets", "demarre", "relance", "augmente", "diminue", "pause", "minuteur", "stop",
                        "arrete", "cache", "mute", "ferme", "joue", "traduis", "suivant"}
APPRENDS = re.compile(r"^\W*(?:phospho\W+)?(?:apprends(?:[- ]moi)?(?: ça| ca)?(?: que)?\W+)?"
                      r"(?:quand|si|lorsque|d[èe]s que)\s+je\s+(?:te\s+)?dis\s+(.+)$", re.I | re.S)
# « Quand Casse est là, mets les LED en rose » (17 décembre à 1 h 30) : la couleur changeait tout de suite
CONDITION = re.compile(r"^(?:quand|lorsque|des que|chaque fois que|a chaque fois que|si) (?!je (?:te )?dis\b|tu (?:peux|veux)\b|possible\b)")
OUI = re.compile(r"^(?:oui|ouais|ok|okay|d accord|carrement|parfait|vas y|garde|c est (?:bon|ca)|exactement|yes|nickel)\b")
NON = re.compile(r"^(?:non|nan|annule|laisse tomber|oublie(?: ca)?$|pas du tout|arrete)\b")
LISTE = re.compile(r"\b(?:(?:tu connais|je t ai appris|t as appris|tu as appris|il y a) quels? ordres?|quels? ordres? "
                   r"(?:tu connais|je t ai appris|tu as)|(?:c est quoi|donne moi|liste) (?:mes|les|tes) ordres)\b")
OUBLIE = re.compile(r"^(?:oublie|supprime|efface|enleve)(?: l| le| la| mon)?( ordre)? (.+)$")
APPEL = re.compile(r"^(?:lance|active|mets|passe en|passe|enclenche|demarre|mets toi en)(?: le| la| l| en)? ")

_lock = threading.RLock()
_attente = {"nom": None, "etapes": [], "jusqua": 0.0, "moment": None}


def _words(text):
    import phospho_reponses as rep
    return rep.WAKE_PREFIX.sub("", rep.words(text) + " ").strip()


def charger():
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
        return [o for o in data["ordres"] if isinstance(o.get("nom"), str) and isinstance(o.get("etapes"), list)]
    except FileNotFoundError:
        return []
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        try:                                            # abîmé : mis de côté, jamais écrasé
            os.replace(FILE, FILE.with_name(f"phospho_ordres.abime-{int(time.time())}.json"))
        except OSError:
            pass
        return []


def _ecrire(ordres):
    tmp = FILE.with_name(FILE.name + ".tmp")
    tmp.write_text(json.dumps({"ordres": ordres}, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, FILE)


def _invite():
    try:
        import phospho_potes
        return phospho_potes.invite()
    except Exception:
        return False


# ── Comprendre ──

def _question(etape):
    """La question de phospho_reponses.toml pour cette commande, seulement si elle est permise."""
    import phospho_reponses as rep
    q = rep.match(etape)
    return q if q and q.get("action") in PERMIS else None


def _propre(morceau):
    """Un morceau de phrase en commande : « et tu coupes Discord » → « coupe Discord »."""
    mots = morceau.strip(" ,.;:!?…\"«»").split()
    while mots and _words(mots[0]) in ("et", "puis", "ensuite", "apres", "alors", "tu", "aussi", "me", "ajoute", "que"):
        mots.pop(0)
    if mots and _words(mots[0]) in VERBES:
        mots[0] = VERBES[_words(mots[0])]
    elif mots and _words(mots[0]) in DEBUTS:
        mots[0] = mots[0].lower()
    return " ".join(mots)


def etapes(texte):
    """(commandes reconnues, premier morceau pas compris ou None)."""
    morceaux = [_propre(m) for m in re.split(r"\s*(?:[,;.]|\bet\b|\bpuis\b|\bensuite\b)\s*", texte, flags=re.I)]
    out, verbe = [], None
    for m in (m for m in morceaux if m):
        premier = _words(m).split()[:1]
        if premier and premier[0] in DEBUTS:
            verbe = m.split()[0]
            if not _question(m):
                return out, m
            out.append(m)
        elif out and _question(f"{verbe} {m}") and _question(f"{verbe} {m}")["nom"] == _question(out[-1])["nom"] \
                and _question(out[-1])["action"] in ("ouvrir", "volume_appli"):
            out.append(f"{verbe} {m}")                  # « ouvre DaVinci et Discord »
        elif out and _question(out[-1])["action"] in ("leds", "dj_lancer"):
            out[-1] += f" et {m}"                       # « les LED en rouge et bleu », un artiste avec « et »
        else:
            return out, m
    return out, None


def decouper(phrase, nom_max=NOM_MAX):
    """(nom, étapes, morceau pas compris) : où finit le nom et où commencent les commandes."""
    phrase = phrase.strip(" .!?…")
    mots = phrase.split()
    coupes = [i for i in range(1, min(len(mots), nom_max + 1))
              if _words(_propre(" ".join(mots[i:]))).split()[:1] and
              _words(_propre(" ".join(mots[i:]))).split()[0] in DEBUTS]
    # Une virgule finit le nom : « grand ménage, supprime mes fichiers » ne fait pas un nom à elle toute seule
    virgule = next((i for i in range(1, min(len(mots), nom_max + 1)) if mots[i - 1].endswith((",", ":", ";"))), None)
    if virgule:
        coupes = [i for i in coupes if i < virgule] + [virgule]
    rate = None
    for i in coupes:
        faites, reste = etapes(" ".join(mots[i:]))
        nom = " ".join(mots[:i]).strip(" ,.;:!?…\"«»")
        if faites and reste is None:
            return nom, faites, None
        rate = rate or (nom, faites, reste)
    if rate:
        return rate
    return phrase.strip(" ,.;:\"«»"), [], None


def _nom_refuse(nom):
    w = _words(nom)
    if not w or len(w) < 4 or len(w.split()) > NOM_MAX:
        return "Il me faut un nom d'ordre de deux ou trois mots, Hedi. Par exemple « mode montage »."
    import phospho_reponses as rep
    if rep.match(nom) or OUI.match(w) or NON.match(w):
        return f"« {nom} », je sais déjà ce que ça veut dire. Choisis un autre nom, Hedi."
    return None


def trouver(texte, ordres=None):
    """L'ordre appelé par cette phrase, ou None. La phrase entière doit être son nom (à une faute près)."""
    ordres = charger() if ordres is None else ordres
    w = re.sub(r" (?:s il te plait|stp|phospho)$", "", _words(texte))
    noms = {_words(o["nom"]): o for o in ordres if not o.get("moment")}
    for essai in (w, APPEL.sub("", w)):
        if essai in noms:
            return noms[essai]
    for essai in (w, APPEL.sub("", w)):
        proche = difflib.get_close_matches(essai, list(noms), n=1, cutoff=0.86)
        if proche and len(essai) >= 6:
            return noms[proche[0]]
    return None


# ── Parler ──

def _liste(faites):
    dits = [f"« {e} »" for e in faites]
    return dits[0] if len(dits) == 1 else ", ".join(dits[:-1]) + " et " + dits[-1]


def _proposer(nom, faites, now, moment=None):
    _attente.update(nom=nom, etapes=faites, jusqua=now + ATTENTE, moment=moment)
    remplace = " Ça remplace l'ancien." if any(_words(o["nom"]) == _words(nom) for o in charger()) else ""
    if moment:
        return f"{nom[:1].upper()}{nom[1:]}, je fais : {_liste(faites)}.{remplace} Je le garde ?"
    return f"Quand tu dis « {nom} », je fais : {_liste(faites)}.{remplace} Je le garde ?"


def _pas_compris(morceau):
    return (f"« {morceau} », je ne sais pas le faire. Je sais ouvrir tes applis, régler le son, mettre ta musique, "
            "les LED, les paroles ou un minuteur.")


def entendu(texte, read_music, now=None, en_partie=False):
    """La réponse de Phospho si la phrase concerne un ordre, sinon None (le chemin habituel)."""
    now = time.time() if now is None else now
    w = _words(texte)
    with _lock:
        if _attente["nom"] and now > _attente["jusqua"]:
            _attente.update(nom=None, etapes=[])
        m = APPRENDS.match(str(texte).strip())
        if m:
            nom, faites, rate = decouper(m.group(1))
            if not faites and rate is None and len(_words(nom).split()) > NOM_MAX:
                return None                             # « quand je dis que... » : une vraie phrase, pour le cerveau
            if _words(nom).split()[:1] in (["que"], ["qu"], ["ca"]) or (not faites and str(texte).strip().endswith("?")):
                return None
            if _invite():
                return "Les ordres, je les apprends seulement quand Hedi est seul."
            refus = _nom_refuse(nom)
            if refus:
                return refus
            if rate is not None:
                _attente.update(nom=nom, etapes=faites, jusqua=now + ATTENTE, moment=None)
                return _pas_compris(rate) + " Redis-moi juste quoi faire."
            if not faites:
                _attente.update(nom=nom, etapes=[], jusqua=now + ATTENTE, moment=None)
                return f"Et quand tu dis « {nom} », je fais quoi ?"
            return _proposer(nom, faites[:ETAPES_MAX], now)
        if _attente["nom"]:
            reponse = _suite(texte, w, now)
            if reponse:
                return reponse
        reponse = _automatique(texte, w, now)
        if reponse:
            return reponse
        if LISTE.search(w):
            ordres = charger()
            if not ordres:
                return "Aucun pour l'instant. Dis-moi « quand je dis mode montage, ouvre DaVinci »."
            return f"J'en connais {len(ordres)} : " + ", ".join(f"« {o['nom']} »" for o in ordres[:8]) + "."
        m = OUBLIE.match(w)
        if m:
            ordres = charger()
            cible = trouver(m.group(2), ordres) or _trouver_moment(m.group(2), ordres, bool(m.group(1)))
            if cible:
                if _invite():
                    return "Ça, c'est à Hedi de me le dire, quand il est seul."
                ordres.remove(cible)
                _ecrire(ordres)
                return f"Oublié : « {cible['nom']} »."
            return "Je ne connais pas cet ordre." if m.group(1) else None
        ordres = charger()
        ordre = trouver(texte, ordres) if ordres else None
        if ordre is None:
            return _condition(texte, w)
        ordre["fois"] = int(ordre.get("fois") or 0) + 1
        try:
            _ecrire(ordres)
        except OSError:
            pass
    return executer(ordre, read_music, en_partie)


def _condition(texte, w):
    """« Quand X arrive, fais Y », et X ne lui dit rien : surtout, il ne le fait pas tout de suite."""
    if not CONDITION.match(w):
        return None
    _, faites, _ = decouper(texte)
    if not faites:
        return None
    return ("Ce moment-là, je ne sais pas le reconnaître, Hedi. Je n'ai rien changé. Je sais attendre un pote que je "
            "connais, une heure, ou la fin d'un match.")


def _suite(texte, w, now):
    """La phrase d'après, pendant qu'il attend un oui ou la liste des choses à faire."""
    nom, faites = _attente["nom"], _attente["etapes"]
    if NON.match(w):
        _attente.update(nom=None, etapes=[])
        return "Ok, je ne garde rien."
    if faites and OUI.match(w):
        if _invite():
            return "J'attends que Hedi soit seul pour le garder."
        ordres = [o for o in charger() if _words(o["nom"]) != _words(nom)]
        if len(ordres) >= ORDRES_MAX:
            return f"J'ai déjà {ORDRES_MAX} ordres, Hedi. Fais-m'en oublier un d'abord."
        moment = _attente["moment"]
        _ecrire(ordres + [{"nom": nom, "etapes": faites, "t": now, "fois": 0, **({"moment": moment} if moment else {})}])
        _attente.update(nom=None, etapes=[])
        if moment:
            return "C'est retenu, je m'en occupe." + (
                " Il faut juste que mon regard soit allumé, avec la touche O." if moment["sorte"] == "pote" else "")
        return f"C'est retenu. Dis « Phospho, {nom} » quand tu veux."
    ajout = re.match(r"^(et|ajoute|puis|aussi)\b", w)
    if faites and not ajout:
        return None                                     # autre chose : la question reste ouverte jusqu'à la minute
    neuves, rate = etapes(texte)
    if rate is not None:
        return _pas_compris(rate) if neuves or ajout or _words(rate).split()[0] in DEBUTS else None
    if not neuves:
        return None
    return _proposer(nom, (faites + neuves)[:ETAPES_MAX], now, _attente["moment"])


# ── Les ordres qui partent tout seuls ──

PAS_FINI = 30 * 60            # s d'absence avant qu'un pote « arrive » une deuxième fois
PARTI = 10 * 60               # s sans le voir, caméra allumée : il est parti
RETARD = 10 * 60              # s : une heure ratée de peu (launcher relancé) est rattrapée
MATCH_FRAIS = 15 * 60         # s : un match fini depuis plus longtemps ne compte pas
PAS = 5
HEURE = re.compile(r"^(?:(?P<tous>tous les (?:jours|soirs|matins|midis)|chaque (?:soir|matin|jour|midi|nuit))|(?P<une>ce soir|"
                   r"cette nuit|demain matin|demain soir|demain|aujourd hui))?\s*(?P<quand>quand il (?:est|sera))?\s*"
                   r"(?:a |vers )?(?P<h>\d{1,2}|minuit|midi|[a-z]+)(?: ?h(?:eures?)?)?(?: ?(?P<m>\d{1,2}|et demie?|et quart|"
                   r"moins le quart))?(?P<part> du matin| du soir| de l apres midi)?$")
POTE = re.compile(r"^(?:quand|lorsque|des que|chaque fois que|a chaque fois que|si) (?P<qui>[a-z]+(?: [a-z]+){0,3}?) "
                  r"(?:(?P<la>est (?:la|ici|arrivee?|chez moi)|arrive|debarque|vient|passe|se pointe)|"
                  r"(?P<part>s en va|part|repart|est partie?|n est plus la|rentre chez (?:lui|elle)))"
                  r"(?: (?:chez moi|a la maison|me voir))?$")
MATCH = re.compile(r"^(?:quand|lorsque|des que|chaque fois que|a chaque fois que|si) (?:(?P<gagne>(?:je|on) gagne|j ai gagne|"
                   r"on a gagne)|(?P<perd>(?:je|on) perds?|j ai perdu|on a perdu)|(?:(?:le|mon|ma|un|une|la) )?"
                   r"(?P<fin>(?:match|partie|game) (?:est )?(?:finie?|terminee?|se termine)))"
                   r"(?: (?:un|une|le|la|mon|ma) (?:match|partie|game|ranked))?$")
AUTO = re.compile(r"^(?:quand|lorsque|des que|chaque fois que|a chaque fois que|si|tous les|chaque|a \d|a minuit|a midi|"
                  r"ce soir|cette nuit|demain) ?")
_suivi = {"potes": {}, "match": None, "pret": False}
_fil = {"lance": False, "musique": None}


def _cle_prenom(nom):
    """« CAS » et « Casse » s'écrivent pareil : lettres doublées et e, s, t muets de la fin retirés."""
    w = re.sub(r"(.)\1+", r"\1", _words(nom).replace(" ", ""))
    return re.sub(r"(?<=..)[es]+$", "", w) or w


def _pote(nom):
    """Le prénom du pote retenu qui ressemble à ce nom, ou None."""
    import phospho_potes
    connus = {_cle_prenom(p["prenom"]): p["prenom"] for p in phospho_potes.liste()}
    cle = _cle_prenom(nom)
    if cle in connus:
        return connus[cle]
    proche = difflib.get_close_matches(cle, list(connus), n=1, cutoff=0.8) if len(cle) >= 4 else []
    return connus[proche[0]] if proche else None


def _heure(m):
    """(heure, minute) d'une expression HEURE, ou None."""
    import phospho_reponses as rep
    mot = m.group("h")
    h = 0 if mot == "minuit" else 12 if mot == "midi" else int(mot) if mot.isdigit() else rep.NOMBRES.get(mot)
    if h is None:
        return None
    mn = m.group("m") or "0"
    mn = {"et demi": 30, "et demie": 30, "et quart": 15, "moins le quart": -15}.get(mn) if not mn.isdigit() else int(mn)
    if m.group("part") in (" du soir", " de l apres midi") and 1 <= h <= 11:
        h += 12
    if mn < 0:
        h, mn = (h - 1) % 24, 60 + mn
    return (h % 24, mn) if h <= 24 and mn < 60 else None


def _prochaine(h, mn, now, demain=False):
    """La prochaine fois qu'il sera cette heure."""
    t = time.localtime(now)
    jour = t.tm_mday + (1 if demain or (t.tm_hour, t.tm_min) >= (h, mn) else 0)
    return time.mktime((t.tm_year, t.tm_mon, jour, h, mn, 0, 0, 0, -1))


def comprendre_moment(phrase, now):
    """(moment, son nom) ; (None, raison) si on comprend sans pouvoir ; (None, None) sinon."""
    w = _words(phrase)
    m = MATCH.match(w)
    if m:
        res, nom = (("win", "quand tu gagnes") if m.group("gagne") else ("loss", "quand tu perds") if m.group("perd")
                    else ("fin", "à la fin d'un match"))
        return {"sorte": "match", "resultat": res}, nom
    m = HEURE.match(w)
    if m and (m.group("h").isdigit() or m.group("h") in ("minuit", "midi") or re.search(r"\bheures?\b", w)):
        hm = _heure(m)
        if hm:
            dit = f"{hm[0]} h" + (f" {hm[1]:02d}" if hm[1] else "")
            if m.group("tous") or m.group("quand"):
                return {"sorte": "heure", "h": hm[0], "m": hm[1]}, f"tous les jours à {dit}"
            a = _prochaine(*hm, now, demain="demain" in (m.group("une") or ""))
            return {"sorte": "heure", "h": hm[0], "m": hm[1], "le": a}, f"une seule fois, à {dit}"
    m = POTE.match(w)
    if m and m.group("qui") not in ("je", "tu", "on", "il", "elle", "ca", "ce", "c", "quelqu un", "le soir", "la nuit"):
        prenom = _pote(m.group("qui"))
        if not prenom:
            return None, (f"Je ne connais pas {m.group('qui').title()}, Hedi. Il faut qu'il se mette devant la caméra et me "
                          "dise « Phospho, je m'appelle » et son prénom.")
        part = bool(m.group("part"))
        return ({"sorte": "pote", "qui": prenom, "sens": "part" if part else "la"},
                f"quand {prenom} {'s' + chr(39) + 'en va' if part else 'est là'}")
    return None, None


def _automatique(texte, w, now):
    """« Quand Casse est là, mets les LED en rose » : propose l'ordre. None si ce n'est pas ça."""
    if not AUTO.match(w):
        return None
    nom, faites, rate = decouper(re.sub(r"^\W*phospho\W+", "", str(texte).strip(), flags=re.I), nom_max=11)
    moment, dit = comprendre_moment(nom, now)
    if moment is None:
        return dit if faites and dit else None
    if str(texte).strip().endswith("?") or (not faites and rate is not None and _words(rate).split()[0] not in DEBUTS):
        return None                                     # « quand je perds, tu penses quoi de mon jeu ? »
    if _invite():
        return "Les ordres, je les apprends seulement quand Hedi est seul."
    if rate is not None or not faites:
        _attente.update(nom=dit, etapes=faites, jusqua=now + ATTENTE, moment=moment)
        return _pas_compris(rate) + " Redis-moi juste quoi faire." if rate is not None \
            else f"{dit[:1].upper()}{dit[1:]}, je fais quoi ?"
    return _proposer(dit, faites[:ETAPES_MAX], now, moment)


def _trouver_moment(cherche, ordres, sur):
    """« oublie l'ordre de Casse », « oublie l'ordre de 23 heures » : le seul ordre automatique qui en parle."""
    if not sur:
        return None
    vides = {"de", "du", "des", "quand", "a", "les", "le", "la", "l", "d", "est", "tous", "jours", "pour", "avec", "heures",
             "heure", "h", "je", "tu", "une", "un", "s", "en", "va"}
    mots = {_cle_prenom(x) for x in _words(cherche).split() if x not in vides}
    bons = [o for o in ordres if o.get("moment") and mots
            and mots <= {_cle_prenom(x) for x in _words(o["nom"]).split()}]
    return bons[0] if len(bons) == 1 else None


def _potes_vus(now):
    """(prénoms devant la caméra, la caméra regarde)."""
    import phospho_potes
    import phospho_vue
    etat = phospho_vue.status(now)
    if not (etat.get("regard") and etat.get("worker")):
        return [], False
    return phospho_potes.presents(now)[0], True


def evenements(now):
    """Ce qui vient d'arriver : [("pote", prénom, "la" | "part")], [("match", "win" | "loss" | "draw")]."""
    out = []
    try:
        ici, regarde = _potes_vus(now)
    except Exception:
        ici, regarde = [], False
    for nom in ici:
        p = _suivi["potes"].setdefault(nom, {"vu": None, "la": False})
        if not p["la"] and (p["vu"] is None or now - p["vu"] >= PAS_FINI or p.get("parti")):
            out.append(("pote", nom, "la"))
        p.update(vu=now, la=True, parti=False)
    for nom, p in _suivi["potes"].items():
        if nom in ici or not p["la"]:
            continue
        if not regarde:
            p["aveugle"] = now                          # caméra éteinte : on ne sait pas s'il est parti
        elif now - max(p["vu"], p.get("aveugle") or 0) >= PARTI:
            p.update(la=False, parti=True)
            out.append(("pote", nom, "part"))
    try:
        import phospho_match
        recap = phospho_match._lire_valorant()[0] or {}
        mid = recap.get("match_id")
        if mid and mid != _suivi["match"]:
            fin = phospho_match.fin_du_match(recap)
            frais = fin is not None and now - fin <= MATCH_FRAIS
            if _suivi["pret"] and frais and recap.get("result") in ("win", "loss", "draw") \
                    and str(recap.get("mode") or "").lower() not in phospho_match.SANS:
                out.append(("match", recap["result"]))
            _suivi["match"] = mid
        _suivi["pret"] = True
    except Exception:
        pass
    return out


def a_lancer(ordres, faits, now):
    """Les ordres à lancer maintenant. Change « dernier » et retire ceux qui ne servaient qu'une fois : renvoie
    (à lancer, ordres à garder, vrai si la liste a changé)."""
    lancer, garder, change = [], [], False
    jour = time.strftime("%Y-%m-%d", time.localtime(now))
    for o in ordres:
        m = o.get("moment")
        if not isinstance(m, dict):
            garder.append(o)
            continue
        part, reste = False, True
        if m.get("sorte") == "pote":
            part = ("pote", m.get("qui"), m.get("sens")) in faits
        elif m.get("sorte") == "match":
            part = any(f[0] == "match" and m.get("resultat") in ("fin", f[1]) for f in faits)
        elif m.get("sorte") == "heure" and m.get("le"):
            part = 0 <= now - m["le"] < RETARD
            reste = now < m["le"]
        elif m.get("sorte") == "heure":
            t = time.localtime(now)
            voulu = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, m["h"], m["m"], 0, 0, 0, -1))
            part = 0 <= now - voulu < RETARD and o.get("dernier") != jour and o.get("t", 0) < voulu
            if part:
                o["dernier"] = jour
        if part:
            o["fois"] = int(o.get("fois") or 0) + 1
            lancer.append(o)
        if reste:
            garder.append(o)
        change = change or part or not reste
    return lancer, garder, change


def tour(now=None):
    now = time.time() if now is None else now
    faits = evenements(now)
    with _lock:
        ordres = charger()
        lancer, garder, change = a_lancer(ordres, faits, now)
        if change:
            _ecrire(garder)                             # avant de lancer : un plantage ne le relance pas en boucle
    for o in lancer:
        try:
            import phospho_voice
            en_partie = phospho_voice._in_game()
        except Exception:
            en_partie = False
        texte = executer(o, _fil["musique"] or dict, en_partie)
        if o["moment"]["sorte"] != "pote" or not texte.endswith("c'est parti."):
            try:
                import phospho_memory
                phospho_memory.speak(texte, label="Ordre")
            except Exception as exc:
                print(f"[ORDRES] bulle : {type(exc).__name__}: {exc}", flush=True)
    return lancer


def _boucle():
    while True:
        time.sleep(PAS)
        try:
            tour()
        except Exception as exc:
            print(f"[ORDRES] {type(exc).__name__}: {exc}", flush=True)
            time.sleep(30)


def start(read_music=None):
    """Lance le fil (une fois). Appelé au démarrage du serveur (control_server.start)."""
    _fil["musique"] = read_music
    if not _fil["lance"]:
        _fil["lance"] = True
        threading.Thread(target=_boucle, daemon=True, name="ordres").start()


# ── Faire ──

def executer(ordre, read_music, en_partie=False):
    """Lance chaque commande, dans l'ordre. Une commande ratée n'arrête pas les autres."""
    import phospho_reponses as rep
    rates, faites = [], 0
    for etape in ordre["etapes"][:ETAPES_MAX]:
        q = _question(etape)
        if q is None:
            rates.append(f"« {etape} », je ne sais plus le faire")
            continue
        if en_partie and q.get("hors_partie"):
            rates.append(f"« {etape} », pas pendant une partie")
            continue
        try:
            ctx = rep.Context(etape, read_music)
            ctx.question = q["nom"]
            valeurs = rep.ACTIONS[q["action"]][0](ctx) or {}
            if valeurs.get(rep.ECHEC):
                pourquoi = str(valeurs.get("pourquoi") or valeurs.get("phrase") or "").strip(" .")
                rates.append(f"« {etape} » n'a pas marché" + (f" ({pourquoi})" if pourquoi else ""))
            else:
                faites += 1
        except Exception as exc:
            print(f"[ORDRES] {etape} : {type(exc).__name__}: {exc}", flush=True)
            rates.append(f"« {etape} » n'a pas marché")
    print(f"[ORDRES] {ordre['nom']} : {faites} fait(s), {len(rates)} raté(s)", flush=True)
    if not rates:
        return f"{ordre['nom'][:1].upper()}{ordre['nom'][1:]}, c'est parti."
    debut = f"{ordre['nom'][:1].upper()}{ordre['nom'][1:]}, c'est parti, sauf : " if faites else "Raté, Hedi : "
    return debut + " ; ".join(rates) + "."


def remise_a_zero():
    """Pour les tests."""
    _attente.update(nom=None, etapes=[], jusqua=0.0, moment=None)
    _suivi.update(potes={}, match=None, pret=False)


if __name__ == "__main__":
    tous = charger()
    print("Aucun ordre." if not tous else "")
    for o in tous:
        print(f"« {o['nom']} » ({o.get('fois', 0)} fois) : " + ", ".join(o["etapes"]))
