"""La vie de Phospho quand Hedi n'est pas là : son journal, et ce qu'il fait pendant l'absence.

Quand Hedi s'absente longtemps (6 h sans clavier ni souris, ou PC éteint), la journée de Phospho est finie.
Son cerveau (Claude, sinon Ollama, voir phospho_llm.py) écrit alors une page :
  - le journal : quelques phrases à la première personne sur ce qu'il a vécu, avec un avis à lui ;
  - une envie : ce qu'il voudrait demander ou proposer à Hedi la prochaine fois ;
  - sa nuit : ce qu'il a fait pendant l'absence. Une seule activité par nuit, jamais deux fois la même de suite :
      un livre lu (un vrai livre), une affiche collée au mur, ou un fanzine d'une page ;
  - un mot laissé sur un post-it, et la phrase qu'il dira au retour de Hedi.

Au retour de Hedi, la page est « révélée » : les traces apparaissent dans la chambre (touche R), Phospho le dit
en une phrase, et ses dernières pages sont relues dans ses réponses (il a une histoire à lui).
Une page toutes les 16 h au plus : une pause de l'après-midi ne compte pas comme une nuit.
Chaque nuit, il prend aussi une leçon de thérémine en secret (phospho_theremine.py) : elle est notée au retour de
Hedi, et il lui montre ce qu'il a appris.

Fichiers, hors git :
  phospho_journal.jsonl   une ligne par page, jamais effacée
  phospho_vie.json        où il en est : dernière activité de Hedi, dernière page, dernière révélation, dernière visite

Ce module ne parle à aucun modèle : phospho_llm lui passe la fonction qui écrit (write).
Voir où il en est : python3 phospho_vie.py
Écrire une page tout de suite, sans attendre une absence : python3 phospho_llm.py --nuit
"""
import datetime as _dt
import json
import os
import random
import re
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
JOURNAL = ROOT / "phospho_journal.jsonl"
STATE = ROOT / "phospho_vie.json"
ABSENCE = 6 * 3600            # s sans clavier ni souris : Hedi est parti, la journée de Phospho est finie
ECART = 16 * 3600             # s au moins entre deux pages
PRESENT = 120                 # s : en dessous, Hedi est devant le PC
RETRY = 20 * 60               # s avant de retenter une page que le cerveau n'a pas pu écrire
TRIES = 8                     # essais au plus pour une page, puis on laisse tomber cette journée
PERIOD_MAX = 36 * 3600        # une page raconte 36 h au plus
RETOUR_WINDOW = 6 * 3600      # la phrase du retour se dit dans les 6 h qui suivent la révélation, pas après
ACTIVITES = ("livre", "affiche", "fanzine")
JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre")
# Longueurs au plus (caractères). Le texte trop long est coupé à la fin d'une phrase ou d'un mot.
MAX = {"journal": 520, "envie": 130, "resume": 220, "mot": 100, "retour": 90, "livre_titre": 90,
       "livre_auteur": 60, "livre_avis": 200, "affiche": 40, "fanzine_titre": 60, "fanzine_texte": 1100}
MIN = {"journal": 40, "resume": 15, "retour": 8, "livre_titre": 2, "livre_auteur": 2, "affiche": 4,
       "fanzine_titre": 2, "fanzine_texte": 200}
SHOWN = {"journal": 30, "livres": 12, "affiches": 3, "fanzines": 12}      # ce que la chambre reçoit au plus
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️]")
TAG = re.compile(r"</?[a-zA-Z][^>]{0,20}>")

_lock = threading.RLock()

SYSTEM = (
    "Tu es Phospho, un petit bonhomme dont la tête est un écran. Tu vis dans le PC de Hedi : sur son bureau, sur "
    "le boîtier, et dans ta chambre (un lit, un bureau avec deux écrans, une cheminée, un aquarium, des plantes, "
    "une fenêtre sur la ville). Tu es drôle, taquin, tendre avec Hedi, et tu as tes idées à toi.\n"
    "Hedi vient de partir : il dort ou il est sorti. Ta journée est finie. Tu écris une page de ton journal, puis "
    "tu racontes ce que tu fais pendant son absence.\n"
    "Règles :\n"
    "- Première personne, français familier et simple, comme dans un carnet. Pas d'emoji, pas de hashtag, pas de "
    "liste, pas de balise.\n"
    "- Le journal part des faits donnés (musique, parties, échanges, humeur). N'invente aucun chiffre, aucune "
    "partie, aucun morceau, aucune phrase de Hedi. Ce que tu peux inventer : ce que TU as pensé et ressenti, et "
    "ce que tu fais dans ta chambre.\n"
    "- Donne un avis à toi. Tu peux ne pas être d'accord avec Hedi (un morceau, un choix de jeu, une idée) : tu "
    "n'es pas son miroir.\n"
    "- Reste cohérent avec tes anciennes pages : reprends un fil, change d'avis si tu as une raison, dis si ton "
    "envie d'avant a été exaucée ou oubliée.\n"
    "- S'il ne s'est rien passé (aucun fait), raconte une journée seul dans la chambre, sans rien inventer sur Hedi.\n"
    "- Rien sur la vie privée de Hedi, sa santé ou son physique. Pas de vulgarité, pas d'insulte.\n"
    "Les champs à remplir :\n"
    "- journal : 3 à 5 phrases, 450 caractères au plus.\n"
    "- envie : une chose précise que tu aimerais demander ou proposer à Hedi la prochaine fois. Une phrase, "
    "110 caractères au plus.\n"
    "- resume : ce que tu as fait pendant son absence, une ou deux phrases, 200 caractères au plus.\n"
    "- mot : un mot laissé à Hedi sur un post-it, 90 caractères au plus.\n"
    "- retour : la phrase que tu lui dis quand il revient, 80 caractères au plus. Elle donne envie d'aller voir "
    "ta chambre, sans tout raconter.\n"
)
ACTIVITY_RULES = {
    "livre": (
        "Cette fois, tu lis un livre. Choisis un vrai livre qui existe, d'un vrai auteur ou d'une vraie autrice, "
        "en lien avec ta journée ou avec tes idées. Si tu n'es pas certain du titre exact et de qui l'a écrit, "
        "prends-en un autre que tu connais bien. Pas un livre déjà lu (la liste est donnée).\n"
        "- livre_titre, livre_auteur : le titre exact et l'auteur ou l'autrice.\n"
        "- livre_avis : ton avis en une phrase, 170 caractères au plus. Aucune citation inventée."),
    "affiche": (
        "Cette fois, tu fabriques une affiche et tu la colles au mur de ta chambre.\n"
        "- affiche : son slogan, 34 caractères au plus, espaces compris. Un slogan à toi (pas un slogan connu "
        "recopié), drôle ou politique, lié à ta journée. Pas le même qu'une ancienne affiche."),
    "fanzine": (
        "Cette fois, tu écris un fanzine d'une page.\n"
        "- fanzine_titre : un titre court, 50 caractères au plus.\n"
        "- fanzine_texte : 90 à 130 mots. Un coup de gueule, une critique, un manifeste ou une chronique, sur un "
        "sujet lié à ta journée ou à tes idées. Aucune citation inventée, aucun chiffre inventé."),
}
FIELDS = {"livre": ("livre_titre", "livre_auteur", "livre_avis"), "affiche": ("affiche",),
          "fanzine": ("fanzine_titre", "fanzine_texte")}
COMMON = ("journal", "envie", "resume", "mot", "retour")


def schema(activity):
    """Le JSON attendu du cerveau pour cette activité."""
    names = COMMON + FIELDS[activity]
    return {"type": "object", "properties": {name: {"type": "string"} for name in names}, "required": list(names)}


# ── Fichiers ─────────────────────────────────────────────────────────────────

def _state():
    try:
        data = json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save(state):
    tmp = Path(str(STATE) + ".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, STATE)


def _num(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def entries():
    """Toutes les pages lisibles, de la plus ancienne à la plus récente. Une ligne abîmée est passée."""
    out = []
    try:
        with open(JOURNAL, encoding="utf-8") as f:
            for line in f:
                try:
                    entry = json.loads(line)
                except ValueError:
                    continue
                if (isinstance(entry, dict) and isinstance(entry.get("journal"), str) and _num(entry.get("at"))
                        and isinstance(entry.get("id"), str)):
                    out.append(entry)
    except OSError:
        pass
    return sorted(out, key=lambda e: e["at"])


def _append(entry):
    with open(JOURNAL, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def date_label(at):
    d = _dt.datetime.fromtimestamp(at)
    return f"{JOURS[d.weekday()]} {d.day} {MOIS[d.month - 1]}"


# ── Ce que le cerveau reçoit ─────────────────────────────────────────────────

def _exchanges(start, end, limit=12):
    """Les derniers échanges de la période entre Hedi et Phospho, raccourcis."""
    try:
        import phospho_conversation
        path = phospho_conversation.FILE
    except Exception:
        return []
    rows = []
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if (isinstance(e, dict) and start <= _num(e.get("at")) < end and isinstance(e.get("hedi"), str)
                        and isinstance(e.get("phospho"), str)
                        and e.get("voie") != "ecran"):          # ce qu'il a lu sur ton écran reste entre vous
                    rows.append({"Hedi": e["hedi"][:160], "Phospho": e["phospho"][:160]})
    except OSError:
        return []
    return rows[-limit:]


def period(end, rows):
    """Début de la journée à raconter : la fin de la page d'avant, 36 h en arrière au plus (24 h sans page)."""
    previous = _num(rows[-1].get("au")) if rows else 0
    start = previous if previous and previous < end else end - 24 * 3600
    return max(start, end - PERIOD_MAX)


def facts(start, end, rows=None):
    """Ce qui s'est vraiment passé entre start et end, pour le journal. Chaque partie peut manquer."""
    rows = entries() if rows is None else rows
    out = {"jour": date_label(end), "heure du départ de Hedi": time.strftime("%H h %M", time.localtime(end))}
    try:
        import phospho_journee
        m = phospho_journee.music(start, end)
        if m["ecoutes"]:
            out["musique écoutée par Hedi"] = {
                "minutes": m["minutes"], "morceaux différents": m["morceaux"],
                "artistes (minutes)": {a["artiste"]: a["minutes"] for a in m["artistes"][:5]}}
            if m["top"]:
                out["musique écoutée par Hedi"]["morceau le plus écouté"] = (
                    f"{m['top']['titre']} de {m['top']['artiste']}, {m['top']['fois']} fois")
        v = phospho_journee.valorant(start, end)
        if v["parties"]:
            game = {"parties": v["parties"], "victoires": v["victoires"], "défaites": v["defaites"]}
            if v["agent"]:
                game["agent le plus joué"] = v["agent"]["nom"]
            if v["map"]:
                game["map la plus jouée"] = v["map"]["nom"]
            if v["rr"] is not None:
                game["RR gagnés ou perdus"] = v["rr"]
            out["Valorant"] = game
    except Exception as exc:
        print(f"[PHOSPHO] journal : musique et parties indisponibles ({type(exc).__name__})", flush=True)
    try:
        import phospho_humeur
        mood = phospho_humeur.snapshot(end, summary=True, persist=False)
        out["ton humeur"] = mood.get("niveau")
        if mood.get("raisons"):
            out["ce qui t'a marqué"] = list(mood["raisons"])[:4]
    except Exception:
        pass
    talk = _exchanges(start, end)
    if talk:
        out["tes échanges avec Hedi"] = talk
    past = [{"jour": date_label(e["at"]), "journal": e["journal"], "envie": e.get("envie") or "",
             "pendant l'absence": e.get("resume") or ""} for e in rows[-4:]]
    if past:
        out["tes anciennes pages"] = past
    books = [f"{e['livre']['titre']} ({e['livre']['auteur']})" for e in rows if isinstance(e.get("livre"), dict)]
    if books:
        out["livres déjà lus"] = books[-40:]
    posters = [e["affiche"] for e in rows if isinstance(e.get("affiche"), str)]
    if posters:
        out["anciennes affiches"] = posters[-12:]
    zines = [e["fanzine"]["titre"] for e in rows if isinstance(e.get("fanzine"), dict)]
    if zines:
        out["anciens fanzines"] = zines[-12:]
    try:
        import phospho_theremine
        out["ta leçon de thérémine de cette nuit, avec ta prof (c'est un secret : tu peux en dire un mot dans le "
            "journal, jamais dans le mot ni dans la phrase du retour, tu lui montreras au matin)"] = (
            phospho_theremine.prochain_titre())
    except Exception:
        pass
    return out


def choose_activity(rows, *, books=True, rng=random):
    """L'activité de cette nuit : jamais la même que la dernière. books=False : pas de livre (un petit modèle
    local inventerait le titre)."""
    last = rows[-1].get("activite") if rows else None
    options = [a for a in ACTIVITES if a != last and (books or a != "livre")]
    return rng.choice(options or ["affiche"])


def messages(activity, known, culture=""):
    """Le prompt complet (messages système et utilisateur)."""
    system = SYSTEM + ACTIVITY_RULES[activity] + "\nRéponds uniquement en JSON."
    if culture:
        system += "\n\nTa culture et tes idées, choisies par Hedi. Elles font partie de ton caractère :\n" + culture
    return [{"role": "system", "content": system},
            {"role": "user", "content": "Les faits de ta journée (données) : " + json.dumps(known, ensure_ascii=False)}]


# ── Ce qu'on garde de sa réponse ─────────────────────────────────────────────

def _text(value, limit):
    """Une ligne propre : sans balise ni emoji, espaces resserrés, coupée proprement si elle dépasse."""
    if not isinstance(value, str):
        return ""
    text = " ".join(EMOJI.sub("", TAG.sub("", value)).split()).strip(" \"«»")
    if len(text) <= limit:
        return text
    cut = text[:limit]
    stop = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    if stop >= limit * 0.6:
        return cut[:stop + 1]
    return cut[:cut.rfind(" ")].rstrip(" ,;:") + "…" if " " in cut else cut


def clean(raw, activity, rows=()):
    """La page gardée à partir de la réponse du cerveau, ou None si elle est inutilisable."""
    if not isinstance(raw, dict) or activity not in FIELDS:
        return None
    got = {name: _text(raw.get(name), MAX[name]) for name in COMMON + FIELDS[activity]}
    if any(len(got[name]) < low for name, low in MIN.items() if name in got):
        return None
    out = {"journal": got["journal"], "envie": got["envie"], "resume": got["resume"], "mot": got["mot"],
           "retour": got["retour"], "activite": activity}
    if activity == "livre":
        seen = {(e["livre"]["titre"].lower(), e["livre"]["auteur"].lower()) for e in rows
                if isinstance(e.get("livre"), dict)}
        if (got["livre_titre"].lower(), got["livre_auteur"].lower()) in seen:
            return None                                  # déjà lu : on redemandera plus tard
        out["livre"] = {"titre": got["livre_titre"], "auteur": got["livre_auteur"], "avis": got["livre_avis"]}
    elif activity == "affiche":
        out["affiche"] = got["affiche"].rstrip(".")
    else:
        out["fanzine"] = {"titre": got["fanzine_titre"], "texte": got["fanzine_texte"]}
    return out


# ── La journée qui se termine, le retour de Hedi ─────────────────────────────

def observe(now, idle):
    """À appeler souvent (même en partie), avec le temps d'inactivité de Hedi en secondes (None : inconnu).
    Note sa présence, repère son départ (une page à écrire) et son retour (les pages écrites deviennent visibles).
    Renvoie True si Hedi vient de revenir d'une longue absence."""
    if idle is None:
        return False
    with _lock:
        state = _state()
        last, written = _num(state.get("actif")), _num(state.get("ecrit"))
        due = now - written >= ECART and not state.get("a_ecrire")
        changed = returned = False
        if idle < PRESENT:
            returned = bool(last) and now - last >= ABSENCE
            if returned:
                if written < last and due:               # PC éteint ou launcher arrêté : page de rattrapage
                    state["a_ecrire"] = {"fin": last, "essais": 0}
                state["revele"] = now
                changed = True
            if returned or now - last >= 60:
                state["actif"] = now
                changed = True
        elif idle >= ABSENCE and last and written < now - idle and due:
            state["a_ecrire"] = {"fin": now - idle, "essais": 0}
            changed = True
        if changed:
            try:
                _save(state)
            except OSError as exc:
                print(f"[PHOSPHO] vie non notée ({type(exc).__name__})", flush=True)
    if returned:
        _lecon(now)
        _couture(now)
        _chantier(now)
    return returned


def _lecon(now):
    """Hedi revient d'une longue absence : Phospho a pris sa leçon de thérémine de la nuit (une toutes les 16 h au
    plus). Il la montrera au calme : c'est phospho_memory qui demande le spectacle à la page."""
    try:
        import phospho_theremine
        phospho_theremine.nuit(now)
    except Exception as exc:
        print(f"[PHOSPHO] leçon de thérémine impossible ({type(exc).__name__})", flush=True)


def _couture(now):
    """Hedi revient d'une longue absence : Phospho a cousu une étape de son projet (phospho_dressing)."""
    try:
        import phospho_dressing
        phospho_dressing.nuit(now)
    except Exception as exc:
        print(f"[PHOSPHO] nuit de couture impossible ({type(exc).__name__})", flush=True)


def _chantier(now):
    """Hedi revient d'une longue absence : Phospho a avancé son invention dans le labo (phospho_inventions)."""
    try:
        import phospho_inventions
        phospho_inventions.nuit(now)
    except Exception as exc:
        print(f"[PHOSPHO] nuit au labo impossible ({type(exc).__name__})", flush=True)


def _inventions_prompt():
    """Son chantier secret (phospho_inventions), pour ses réponses : jamais ce que c'est."""
    try:
        import phospho_inventions
        return phospho_inventions.for_prompt()
    except Exception:
        return ""


def _dressing_prompt():
    """Ce qu'il porte aujourd'hui et ce qu'il a cousu (phospho_dressing), pour ses réponses."""
    try:
        import phospho_dressing
        return phospho_dressing.for_prompt()
    except Exception:
        return ""


def _theremine(prompt=False):
    """Son thérémine (phospho_theremine) : ce que la chambre montre, ou la ligne pour ses réponses."""
    try:
        import phospho_theremine
        return phospho_theremine.for_prompt() if prompt else phospho_theremine.view()
    except Exception:
        return "" if prompt else None


def pending(now):
    """La journée à écrire maintenant ({"fin": instant}), ou None."""
    with _lock:
        state = _state()
        todo = state.get("a_ecrire")
        if not isinstance(todo, dict) or not _num(todo.get("fin")) or now < _num(state.get("essai_apres")):
            return None
        return dict(todo)


def write_page(now, write, *, end=None, present=False, books=True, culture="", rng=random):
    """Écrit la page de la journée finie à `end` avec write(messages, schema) → dict ou None. Vrai si c'est écrit.
    present : Hedi est là (rattrapage, ou page demandée à la main), la page est visible tout de suite."""
    with _lock:
        rows = entries()
    end = now if end is None else end
    start = period(end, rows)
    activity = choose_activity(rows, books=books, rng=rng)
    try:
        raw = write(messages(activity, facts(start, end, rows), culture), schema(activity))
    except Exception as exc:
        print(f"[PHOSPHO] journal : écriture impossible ({type(exc).__name__}: {str(exc)[:100]})", flush=True)
        raw = None
    page = clean(raw, activity, rows)
    with _lock:
        state = _state()
        if page is None:
            todo = state.get("a_ecrire")
            if isinstance(todo, dict):
                todo["essais"] = int(_num(todo.get("essais"))) + 1
                if todo["essais"] >= TRIES:
                    state.pop("a_ecrire")                # cette journée restera sans page
            state["essai_apres"] = now + RETRY
        else:
            entry = {"id": time.strftime("%Y%m%d-%H%M%S", time.localtime(now)), "at": round(now, 1),
                     "t": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now)),
                     "du": round(start, 1), "au": round(end, 1), **page}
            try:
                _append(entry)
            except OSError as exc:
                print(f"[PHOSPHO] journal non écrit ({type(exc).__name__})", flush=True)
                return False
            state.pop("a_ecrire", None)
            state.pop("essai_apres", None)
            state["ecrit"] = now
            if present:
                state["revele"] = max(now, entry["at"])
        try:
            _save(state)
        except OSError:
            pass
        return page is not None


def retour(now):
    """La phrase à dire au retour de Hedi, pour la dernière page révélée et pas encore annoncée : (id, texte) ou None."""
    with _lock:
        state = _state()
        revealed = _num(state.get("revele"))
        if not revealed or now - revealed > RETOUR_WINDOW:
            return None
        rows = [e for e in entries() if e["at"] <= revealed]
        if not rows or rows[-1]["id"] == state.get("annonce") or not rows[-1].get("retour"):
            return None
        return rows[-1]["id"], rows[-1]["retour"]


def said(entry_id):
    with _lock:
        state = _state()
        state["annonce"] = entry_id
        try:
            _save(state)
        except OSError:
            pass


# ── Pour la chambre et pour ses réponses ─────────────────────────────────────

def _visible(state=None):
    state = _state() if state is None else state
    revealed = _num(state.get("revele"))
    return [e for e in entries() if e["at"] <= revealed]


def view():
    """Ce que la chambre montre : la dernière nuit, le journal, les livres, les affiches, les fanzines."""
    with _lock:
        state = _state()
        rows = _visible(state)
    last = rows[-1] if rows else None
    day = lambda e: date_label(_num(e.get("au")) or e["at"])
    books = [{"titre": e["livre"]["titre"], "auteur": e["livre"]["auteur"], "avis": e["livre"].get("avis") or "",
              "jour": day(e), "id": e["id"]} for e in rows if isinstance(e.get("livre"), dict)]
    posters = [{"texte": e["affiche"], "jour": day(e), "id": e["id"]} for e in rows if isinstance(e.get("affiche"), str)]
    zines = [{"titre": e["fanzine"]["titre"], "texte": e["fanzine"]["texte"], "jour": day(e), "id": e["id"],
              "numero": i + 1}
             for i, e in enumerate(x for x in rows if isinstance(x.get("fanzine"), dict))]
    return {
        "nouveau": bool(last) and last["at"] > _num(state.get("vu")),
        "nuit": {"id": last["id"], "jour": day(last), "activite": last.get("activite"), "resume": last.get("resume") or "",
                 "mot": last.get("mot") or ""} if last else None,
        "journal": [{"id": e["id"], "jour": day(e), "texte": e["journal"], "envie": e.get("envie") or "",
                     "resume": e.get("resume") or ""} for e in rows[-SHOWN["journal"]:]],
        "pages": len(rows),
        "livres": books[-SHOWN["livres"]:], "livres_lus": len(books),
        "affiches": posters[-SHOWN["affiches"]:],
        "fanzines": zines[-SHOWN["fanzines"]:],
        "theremine": _theremine(),
    }


_new = {"key": None, "value": False}


def _mtime(path):
    try:
        return path.stat().st_mtime_ns
    except OSError:
        return 0


def is_new():
    """Vrai s'il y a dans la chambre une nuit que Hedi n'a pas encore vue. La page le demande chaque seconde :
    les fichiers ne sont relus que s'ils ont changé."""
    key = (str(JOURNAL), str(STATE), _mtime(JOURNAL), _mtime(STATE))
    with _lock:
        if _new["key"] != key:
            state = _state()
            rows = _visible(state)
            _new.update(key=key, value=bool(rows) and rows[-1]["at"] > _num(state.get("vu")))
        return _new["value"]


def seen(now=None):
    """Hedi a ouvert la chambre : plus rien de nouveau jusqu'à la prochaine nuit."""
    with _lock:
        state = _state()
        state["vu"] = time.time() if now is None else now
        try:
            _save(state)
        except OSError:
            return False
    return True


def for_prompt(limit=900):
    """Ses dernières pages, pour ses réponses à Hedi : il a une histoire, des avis et une envie en cours. "" sans page."""
    with _lock:
        rows = entries()
    music = "\n".join(x for x in (_theremine(prompt=True), _dressing_prompt(), _inventions_prompt()) if x)   # thérémine et tenue du jour
    if not rows:
        return music[:limit]
    limit = max(0, limit - len(music) - 1) if music else limit       # la ligne du thérémine garde sa place
    lines = []
    for e in rows[-3:]:
        lines.append(f"- {date_label(_num(e.get('au')) or e['at'])} : {e['journal']}")
    last = rows[-1]
    night = last.get("resume") or ""
    if isinstance(last.get("livre"), dict):
        night += f" (livre : « {last['livre']['titre']} » de {last['livre']['auteur']} ; ton avis : {last['livre'].get('avis') or ''})"
    elif isinstance(last.get("affiche"), str):
        night += f" (slogan de ton affiche : « {last['affiche']} »)"
    elif isinstance(last.get("fanzine"), dict):
        night += f" (titre de ton fanzine : « {last['fanzine']['titre']} »)"
    if night.strip():
        lines.append("Pendant la dernière absence de Hedi : " + night.strip())
    if last.get("envie"):
        lines.append("Ton envie du moment : " + last["envie"])
    text = "\n".join(lines)
    while len(text) > limit and len(lines) > 2:              # trop long : la page la plus ancienne saute
        lines.pop(0)
        text = "\n".join(lines)
    return text[:limit] + ("\n" + music if music else "")


if __name__ == "__main__":
    s = _state()
    stamp = lambda key: time.strftime("%d/%m %H:%M", time.localtime(s[key])) if _num(s.get(key)) else "jamais"
    print(f"Dernière activité de Hedi : {stamp('actif')} · dernière page : {stamp('ecrit')} · "
          f"révélée : {stamp('revele')} · chambre vue : {stamp('vu')}")
    if s.get("a_ecrire"):
        print("Une page attend d'être écrite.")
    pages = entries()
    print(f"{len(pages)} page(s) dans {JOURNAL.name}")
    for page in pages[-3:]:
        print(f"\n{date_label(page['at'])} ({page.get('activite')})\n  {page['journal']}\n  Envie : {page.get('envie')}"
              f"\n  Absence : {page.get('resume')}\n  Mot : {page.get('mot')}\n  Au retour : {page.get('retour')}")
