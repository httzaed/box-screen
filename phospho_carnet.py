"""Le carnet de Phospho : ce qu'il retient de toi (17 décembre).

Deux façons d'y entrer :
  - tu le lui dis : « Phospho, retiens que je déteste le jazz » ;
  - il apprend tout seul : 10 minutes après la fin d'une conversation, le cerveau local (jamais Claude) relit tes
    phrases et note ce qui vaut la peine (un projet, un goût, un avis, un bout de ta vie).

Garde-fous : chaque note apprise doit citer tes mots exacts, sinon elle est jetée. Il n'apprend jamais tout seul un
sujet intime (santé, argent...). Si tu le lui demandes, il le garde, mais cette note ne part jamais chez Claude.
Quand quelqu'un d'autre est devant l'écran, ou quand un pote vient de dire son prénom, il n'apprend rien et ne
montre rien. Le reste du temps il ne reconnaît pas les voix : une note fausse se retire avec « oublie ça ».

À la voix : « retiens que... », « tu sais quoi sur moi ? », « oublie ça » (la dernière note dont il a parlé),
« oublie ce que je t'ai dit sur le montage », « oublie tout ce que tu sais sur moi » (il demande de confirmer).
Au calme, il te demande des nouvelles d'un projet noté depuis 2 jours ou plus : une fois par projet, et une
question tous les 2 jours au plus.

Réglage : page U, « Il retient ce que tu lui dis » (phospho_llm.json, "carnet"). Données : phospho_carnet.json
(hors git). Voir ses notes : python3 phospho_carnet.py ; en retirer une : python3 phospho_carnet.py --oublier 3
Test : python3 -m unittest test_phospho_carnet
"""
import json
import os
import re
import sys
import threading
import time
import unicodedata
from pathlib import Path

FILE = Path(__file__).with_name("phospho_carnet.json")
GENRES = ("projet", "gout", "avis", "vie")
NOTES_MAX = 200               # au-delà, la plus ancienne note apprise s'en va (jamais une note que tu as demandée)
PROMPT_MAX = 12               # notes données au cerveau pour une question
CALME = 10 * 60               # s sans échange avant de relire une conversation
LOT = 20                      # échanges relus à la fois
ESSAI = 20 * 60               # s avant de réessayer après un échec
INVITE_APRES = 3 * 3600       # après « je m'appelle X », on ne sait plus qui parle : rien d'appris pendant ce temps
PROJET_AGE = (2 * 86400, 21 * 86400)
QUESTION_GAP = 2 * 86400
ORAL = 10 * 60                # s pendant lesquelles « oublie ça » vise la dernière note dont il a parlé

_lock = threading.RLock()
_oral = {"n": None, "jusqua": 0.0, "tout": 0.0}
_essai = {"apres": 0.0}

RETIENS = re.compile(r"^\W*(?:phospho\W+)?(?:(?:est[- ]ce que )?tu peux )?"
                     r"(?:retiens|retenir|note|noter|m[ée]morise|souviens[- ]toi|rappelle[- ]toi|n['’ ]?oublie pas)"
                     r"(?: bien)?(?:\s+que\s+|\s+qu['’]\s*|\s+(?:ça|ca)\s*[:,.]\s*)(.+)$", re.I | re.S)
QUOI = re.compile(r"\b(?:(?:tu sais|t as|c est) quoi (?:sur|de) moi|(?:qu est ce que|que) tu (?:sais|as retenu|as note) (?:sur|de) moi"
                  r"|(?:qu est ce que )?tu as retenu quoi|qu est ce que tu as retenu|tu retiens quoi (?:sur|de) moi)\b")
OUBLIE_CA = re.compile(r"^(?:phospho )?(?:non )?oublie(?: ca| cette note| ce que je viens de (?:te )?dire)(?: phospho)?$")
OUBLIE_SUR = re.compile(r"^(?:phospho )?oublie (?:que|qu|ce que (?:je t ai dit|tu sais) (?:sur|de|a propos de)) (.+)$")
OUBLIE_TOUT = re.compile(r"^(?:phospho )?oublie (?:vraiment )?tout(?: ce que tu sais)?(?: (?:sur|de) moi)?$")
PRENOM = re.compile(r"\bje m appelle\b")
# Sujets intimes : jamais appris tout seul, et jamais envoyés à Claude
INTIME = re.compile(
    r"\b(?:sante|malad\w*|depress\w*|deprim\w*|anxi\w*|angoiss\w*|medic\w*|medecin|psy\w*|therap\w*|hopital|"
    r"allerg\w*|suicid\w*|mourir|drogu\w*|alcool\w*|sexe\w*|sexuel\w*|couche avec|salaire|dettes?|decouvert|"
    r"banque|compte en banque|carte bancaire|mot de passe|code secret|iban|police|agress\w*|viol\w*)\b")
VIDES = set("a ai as au aux avec ca ce ces cette dans de des dis dit du elle en est et etre fait il ils j je l la "
            "le les leur ma mais me mes moi mon n ne nous on ou par pas plus pour qu que qui quoi s sa se ses si son "
            "sont sur t ta te tes toi ton tu un une vous y c d m hedi phospho tout tres veut aime va".split())

CONSIGNE = (
    "Tu es la mémoire de Phospho, le petit personnage du PC de Hedi. On te donne les phrases de Hedi, transcrites "
    "de sa voix, avec la réponse de Phospho pour comprendre. Note seulement ce qui sera encore utile dans une "
    "semaine pour mieux connaître Hedi. Genres : « projet » (ce qu'il fait ou veut faire), « gout » (ce qu'il aime "
    "ou déteste), « avis » (ce qu'il pense), « vie » (ses proches, ses habitudes). "
    "« note » : une phrase courte à la troisième personne, qui commence par « Hedi ». "
    "« mots » : les mots exacts de Hedi qui le prouvent, recopiés sans rien changer. "
    "Ne note jamais : une commande (mets, ouvre, quelle heure), une politesse, une blague, une question, une phrase "
    "mal transcrite ou dont tu n'es pas sûr, une phrase dite par quelqu'un d'autre, ce que Phospho a dit, un sujet "
    "intime (santé, argent, sexualité). Le plus souvent il n'y a rien à noter : renvoie alors une liste vide. "
    'Réponds en JSON : {"notes": [{"note": "...", "mots": "...", "genre": "projet|gout|avis|vie"}]}'
)
SCHEMA = {"type": "object", "properties": {"notes": {"type": "array", "items": {
    "type": "object", "properties": {"note": {"type": "string"}, "mots": {"type": "string"},
                                     "genre": {"type": "string", "enum": list(GENRES)}},
    "required": ["note", "mots", "genre"]}}}, "required": ["notes"]}


# ── Le fichier ──

def _fold(text):
    text = unicodedata.normalize("NFKD", str(text).lower())
    return " ".join(re.findall(r"[a-z0-9]+", "".join(c for c in text if not unicodedata.combining(c))))


def _mots(text):
    return {w for w in _fold(text).split() if w not in VIDES and len(w) > 1}


def charger(now=None):
    """Le carnet. Premier lancement : il apprend à partir de maintenant, sans relire les vieilles conversations."""
    data = None
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        pass
    except (OSError, ValueError):
        # Fichier abîmé : mis de côté, jamais écrasé
        try:
            os.replace(FILE, FILE.with_name(f"phospho_carnet.abime-{int(time.time())}.json"))
        except OSError:
            pass
    if not isinstance(data, dict) or not isinstance(data.get("notes"), list):
        data = {"suivant": 1, "lu": time.time() if now is None else now, "question": 0.0, "notes": []}
    return data


def _ecrire(data):
    tmp = FILE.with_name(FILE.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, FILE)


def actif():
    try:
        import phospho_llm
        return bool(phospho_llm.settings().get("carnet", True))
    except Exception:
        return False


def _invite():
    try:
        import phospho_potes
        return phospho_potes.invite()
    except Exception:
        return False


def _ajouter(data, texte, mots, genre, source, now):
    """Ajoute une note. Déjà sue (mêmes mots ou presque) : la note d'avant est remplacée. Renvoie son numéro."""
    neufs = _mots(texte)
    for note in data["notes"]:
        vieux = _mots(note["texte"])
        if neufs and vieux and len(neufs & vieux) / len(neufs | vieux) >= 0.75:
            if source == "dit" or note["source"] != "dit":
                note.update(texte=texte, mots=mots, genre=genre, source=source, t=now)
            return note["n"]
    n = data["suivant"]
    data["suivant"] = n + 1
    data["notes"].append({"n": n, "texte": texte, "mots": mots, "genre": genre, "source": source, "t": now,
                          "demande": None})
    while len(data["notes"]) > NOTES_MAX:
        vieille = next((x for x in data["notes"] if x["source"] != "dit"), data["notes"][0])
        data["notes"].remove(vieille)
    return n


def _prive(note):
    return bool(INTIME.search(_fold(note["texte"] + " " + note["mots"])))


# ── À la voix ──

def entendu(texte, now=None):
    """Une phrase dite à Phospho. Sa réponse si elle concerne son carnet, sinon None (le chemin habituel)."""
    now = time.time() if now is None else now
    if not actif():
        return None
    w = _fold(texte)
    m = RETIENS.match(str(texte).strip())
    tout = OUBLIE_TOUT.match(w)
    sur = OUBLIE_SUR.match(w)
    if not (m or tout or sur or QUOI.search(w) or OUBLIE_CA.match(w)):
        return None
    if _invite():
        return "Mon carnet, je l'ouvre seulement quand Hedi est seul."
    with _lock:
        data = charger(now)
        if m:
            mots = m.group(1).strip(" .!…\"«»")[:200]
            if len(_mots(mots)) < 1:
                return "Que je retienne quoi, Hedi ?"
            _oral.update(n=_ajouter(data, mots, mots, "vie", "dit", now), jusqua=now + ORAL)
            _ecrire(data)
            return "C'est noté dans mon carnet, Hedi."
        if tout:
            if not data["notes"]:
                return "Mon carnet est déjà vide, Hedi."
            if now > _oral["tout"]:
                _oral["tout"] = now + 60
                return (f"J'ai {len(data['notes'])} notes sur toi. Redis « oublie tout » dans la minute, "
                        "et je les efface pour de bon.")
            data["notes"] = []
            data["lu"] = now
            _ecrire(data)
            _oral.update(n=None, tout=0.0)
            return "C'est fait, mon carnet est vide."
        if OUBLIE_CA.match(w):
            if _oral["n"] is None or now > _oral["jusqua"]:
                return None
            return _retirer(data, _oral["n"])
        if sur:
            cherche = _mots(sur.group(1))
            notes = [(len(cherche & _mots(x["texte"] + " " + x["mots"])), x["t"], x["n"]) for x in data["notes"]]
            mieux = max(notes, default=(0, 0, None))
            # « oublie que » : la moitié des mots au moins, pour ne pas effacer la mauvaise note
            if not mieux[0] or mieux[0] < len(cherche) / 2:
                return "Je n'ai rien là-dessus dans mon carnet."
            return _retirer(data, mieux[2])
        if not data["notes"]:
            return "Pas grand-chose encore. Dis-moi « retiens que », et je le note dans mon carnet."
        dernieres = sorted(data["notes"], key=lambda x: x["t"])[-3:]
        _oral.update(n=dernieres[-1]["n"], jusqua=now + ORAL)
        total = len(data["notes"])
        tete = "J'ai une note sur toi" if total == 1 else f"J'ai {total} notes sur toi"
        tete += ". Les dernières : " if total > 3 else " : "
        return tete + " ; ".join(_citer(x) for x in dernieres) + "."


def _citer(note):
    return f"tu m'as dit « {note['mots']} »" if note["source"] == "dit" else note["texte"].rstrip(" .!")


def _retirer(data, n):
    note = next((x for x in data["notes"] if x["n"] == n), None)
    _oral["n"] = None
    if note is None:
        return "Je n'ai rien là-dessus dans mon carnet."
    data["notes"].remove(note)
    _ecrire(data)
    return f"Oublié : {_citer(note)}."


# ── Pour le cerveau ──

def for_prompt(question, *, claude, now=None):
    """Les notes à donner avec une question, les plus proches du sujet d'abord. claude : sans les notes intimes."""
    now = time.time() if now is None else now
    if not actif():
        return ""
    with _lock:
        data = charger(now)
    notes = [x for x in data["notes"] if not (claude and _prive(x))]
    if not notes:
        return ""
    cherche = _mots(question)
    notes.sort(key=lambda x: (len(cherche & _mots(x["texte"])), x["t"]), reverse=True)
    from phospho_conversation import quand
    lignes = []
    for x in notes[:PROMPT_MAX]:
        texte = f"Hedi t'a dit : « {x['mots']} »" if x["source"] == "dit" else x["texte"]
        lignes.append(f"- {texte} ({quand(x['t'], now)})")
        if x.get("demande") and now - x["demande"] <= ORAL:
            lignes.append(f"  Tu viens de lui demander où il en est, à propos de « {x['mots']} ».")
    return "\n".join(lignes)


# ── Il apprend tout seul ──

def apprendre(now, ecrire):
    """Relit la dernière conversation finie. ecrire(system, user, schema) : le cerveau local, texte JSON ou None.
    Renvoie les notes ajoutées, ou None s'il n'y avait rien à relire (ou si le cerveau n'a pas répondu)."""
    import phospho_conversation
    if now < _essai["apres"] or not actif():
        return None
    with _lock:
        data = charger(now)
        if not FILE.exists():
            _ecrire(data)                               # le point de départ
            return None
    depuis = data.get("lu", now)
    tous = phospho_conversation.recent(200)
    neufs = [e for e in tous if e["at"] > depuis]
    if not neufs or now - neufs[-1]["at"] < CALME:
        return None
    lot = neufs[:LOT]
    noms = [e["at"] for e in tous if PRENOM.search(_fold(e["hedi"]))]
    utiles = [e for e in lot if e.get("voie") in ("claude", "local") and not e.get("invite")
              and not any(0 <= e["at"] - t <= INVITE_APRES for t in noms) and len(_fold(e["hedi"]).split()) >= 3]
    ajoutees = []
    if utiles:
        texte = "\n".join(f"Hedi : {e['hedi']}\nPhospho : {e['phospho']}" for e in utiles)
        brut = ecrire(CONSIGNE, texte, SCHEMA)
        try:
            proposees = json.loads(brut)["notes"]
        except (TypeError, ValueError, KeyError):
            _essai["apres"] = now + ESSAI
            return None
        for p in proposees[:4] if isinstance(proposees, list) else ():
            note = _verifier(p, utiles)
            if note:
                ajoutees.append(note)
    with _lock:
        data = charger(now)                             # relu : Hedi a pu parler au carnet pendant ce temps
        if data.get("lu", 0) > lot[-1]["at"]:
            return None                                 # « oublie tout » pendant l'écriture
        for texte, mots, genre in ajoutees:
            _ajouter(data, texte, mots, genre, "appris", now)
        data["lu"] = lot[-1]["at"]
        _ecrire(data)
    return [a[0] for a in ajoutees]


def _verifier(p, echanges):
    """(note, mots, genre) si la note tient : mots exacts de Hedi, aucun nom ni chiffre ajouté, rien d'intime."""
    if not isinstance(p, dict) or p.get("genre") not in GENRES:
        return None
    note, mots = " ".join(str(p.get("note") or "").split()), " ".join(str(p.get("mots") or "").split()).strip(" «»\"")
    cite = _fold(mots)
    if len(cite.split()) < 3 or not 8 <= len(note) <= 160 or not _fold(note).startswith("hedi"):
        return None
    source = next((e["hedi"] for e in echanges if f" {cite} " in f" {_fold(e['hedi'])} "), None)
    if source is None or source.strip().endswith("?") or INTIME.search(_fold(note + " " + source)):
        return None
    import phospho_llm
    propre, pourquoi = phospho_llm.check(note, {}, extra=source, max_len=160, facts_only=True)
    return None if pourquoi else (propre, mots[:200], p["genre"])


# ── Il demande des nouvelles d'un projet ──

def _projet(data, now):
    if now - (data.get("question") or 0) < QUESTION_GAP:
        return None
    return next((x for x in data["notes"] if x["genre"] == "projet" and not x.get("demande") and len(x["mots"]) <= 90
                 and PROJET_AGE[0] <= now - x["t"] <= PROJET_AGE[1] and not _prive(x)), None)


def a_demander(now):
    if not actif():
        return False
    with _lock:
        return _projet(charger(now), now) is not None


def demander(now):
    """La question à poser maintenant (notée comme posée), ou None."""
    with _lock:
        data = charger(now)
        note = _projet(data, now)
        if note is None:
            return None
        note["demande"] = data["question"] = now
        _ecrire(data)
        _oral.update(n=note["n"], jusqua=now + ORAL)
    return f"Au fait Hedi, tu m'avais dit « {note['mots'].rstrip(' .!…')} ». T'en es où ?"


def nombre():
    with _lock:
        return len(charger()["notes"])


def remise_a_zero():
    """Pour les tests."""
    _oral.update(n=None, jusqua=0.0, tout=0.0)
    _essai["apres"] = 0.0


if __name__ == "__main__":
    carnet = charger()
    if sys.argv[1:2] == ["--oublier"] and len(sys.argv) == 3 and sys.argv[2].isdigit():
        print(_retirer(carnet, int(sys.argv[2])))
    elif not carnet["notes"]:
        print("Le carnet est vide.")
    else:
        for x in carnet["notes"]:
            jour = time.strftime("%d/%m", time.localtime(x["t"]))
            print(f"{x['n']:>3}. {jour} {x['genre']:<6} {'dit' if x['source'] == 'dit' else 'appris':<6} {x['texte']}"
                  + ("  [reste sur le PC]" if _prive(x) else ""))
