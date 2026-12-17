"""Les potes de Hedi et la pudeur de Phospho (14 décembre, socle de vue_visage.py du 11 décembre).

Tout passe par la caméra 4K des yeux de Phospho : rien ne marche quand le regard est éteint (touche O).

Les potes (« les habitués ») :
1. Un seul visage inconnu est devant la caméra avec Hedi depuis 20 s : Phospho se présente (bulle et voix) et
   propose de le retenir. Il faut l'accord de la personne : elle dit « Phospho, je m'appelle » et son prénom
   (avec le mot de réveil, en face de la caméra). « Non merci » : rien n'est gardé. Elle peut aussi le demander
   d'elle-même : « Phospho, retiens-moi », « Phospho, tu me reconnais ? ».
2. Le prénom dit, et toujours un seul inconnu : consigne « retenir » pour l'atelier (vue_worker.py), qui garde
   10 empreintes de son visage (vue/potes/<numéro>.npy, 128 nombres par image, aucune photo). Plusieurs inconnus :
   il ne retient personne (on ne sait pas qui parle).
3. Ensuite il le reconnaît : il le salue par son prénom quand il revient (pas vu depuis 3 h), lui rappelle le
   morceau qu'on écoutait à sa dernière visite ou son record au blind test (les parties jouées pendant ses visites).
4. Un pote pas venu depuis 30 jours (et venu deux fois au moins) : Phospho demande des nouvelles à Hedi, une fois,
   quand Hedi est seul.
5. « Phospho, oublie-moi » (un seul pote devant la caméra) ou « Phospho, oublie <prénom> » : son fichier et sa
   fiche sont effacés tout de suite.

La pudeur : quand quelqu'un d'autre est devant l'écran (pote ou inconnu, vu depuis moins d'une minute, invite()),
Phospho ne lit pas son journal de la nuit, ne sort pas les écoutes de Hedi (moments de musique, briefing,
classement, son oublié), le ménage ne le gronde pas, et ses réponses (cerveau local ou Claude) savent que Hedi
n'est pas seul (pour_prompt). Ce qu'il a gardé pour lui est noté (retenir) ; une fois les invités partis, Hedi
seul devant l'écran, il le fait remarquer, une fois (« J'ai rien dit devant lui »).

Données (hors git) : vue/potes.json (prénoms, visites, morceaux), vue/potes/ (empreintes). Phrases :
phospho_potes.toml. Test : python3 -m unittest test_phospho_potes
"""
import json
import random
import re
import threading
import time
import tomllib
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FICHIER = ROOT / "vue" / "potes.json"
DOSSIER = ROOT / "vue" / "potes"
PHRASES = ROOT / "phospho_potes.toml"

GARDE = 60                # s : quelqu'un d'autre vu il y a moins d'une minute, Phospho reste discret
INCONNU_AVANT = 20        # s qu'un inconnu doit rester avant que Phospho se présente
ECART_DEMANDE = 2 * 3600  # s entre deux présentations
DEMANDES_JOUR = 3
ATTENTE = 120             # s pour dire son prénom après la présentation
RETENUE_MAX = 30          # s : l'atelier n'a pas répondu, on abandonne
ARRIVEE = 3 * 3600        # un pote pas vu depuis 3 h qui revient : il est salué
VISITE_ECART = 15 * 60    # deux passages à moins de 15 min font la même visite
NOUVELLES_JOURS = 30
NOUVELLES_VISITES = 2
MORCEAU_S = 5             # s entre deux regards au morceau en cours (pendant une visite)
VISITES_MAX = 50

_lock = threading.Lock()
_phrases = {"mtime": None, "data": {}}


def _nouveau():
    return {"autres_vu": None, "inconnus": 0, "inconnu_depuis": None, "presents": {}, "retenu": set(),
            "attente": None, "retenue": None, "derniere_demande": 0.0, "jour": None, "demandes": 0,
            "hedi": False, "morceau_at": 0.0, "qui": None}


_e = _nouveau()


# ── Fichiers ──────────────────────────────────────────────────────────────────

def _fold(text):
    text = unicodedata.normalize("NFKD", str(text).lower().replace("’", "'"))
    return " ".join(re.findall(r"[a-z0-9']+", text.encode("ascii", "ignore").decode()))


def charger():
    try:
        data = json.loads(FICHIER.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("potes", {})
    data.setdefault("suivant", 1)
    return data


def _ecrire(data):
    try:
        FICHIER.parent.mkdir(parents=True, exist_ok=True)
        tmp = FICHIER.with_name(FICHIER.name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(FICHIER)
    except OSError:
        pass


def phrase(cle, rng=random, **valeurs):
    try:
        mtime = PHRASES.stat().st_mtime
    except OSError:
        mtime = None
    if mtime != _phrases["mtime"]:
        try:
            _phrases.update(mtime=mtime, data=tomllib.loads(PHRASES.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            _phrases.update(mtime=mtime, data={})
    options = [p for p in _phrases["data"].get(cle) or []
               if set(re.findall(r"\{(\w+)\}", p)) <= {k for k, v in valeurs.items() if v not in (None, "")}]
    return rng.choice(options).format_map(valeurs) if options else ""


def _dire(texte, humeur="calme", voix=True):
    """Sa bulle, et sa voix si voix=True."""
    if not texte:
        return
    from phospho_text import strip_tags
    try:
        import phospho_memory
        phospho_memory.speak(strip_tags(texte), "content", label="Potes")
    except Exception:
        pass
    if voix:
        try:
            import phospho_voice
            phospho_voice.announce(texte, humeur=humeur)
        except Exception:
            pass


def _au_calme():
    try:
        import phospho_voice
        if phospho_voice.phase != "repos":
            return False
    except Exception:
        pass
    try:
        import phospho_llm
        return not phospho_llm._in_game()
    except Exception:
        return True


def _morceau():
    try:
        import wrapped
        cur = wrapped.tracker._now_playing()
    except Exception:
        return None
    if cur and cur.get("title"):
        return {"artiste": cur.get("artist") or "", "titre": cur["title"]}
    return None


# ── Ce que voit la caméra ─────────────────────────────────────────────────────

def vus(present, autres, potes, now=None):
    """Chaque état du worker (phospho_vue.etat, regard allumé) : Hedi là ou non, combien d'autres visages,
    lesquels sont des potes. Salue les potes qui arrivent, se présente à un inconnu, la pudeur."""
    now = time.time() if now is None else now
    potes = [str(p) for p in (potes or []) if str(p).isdigit()][:5]
    data = charger()
    connus = {n for n in potes if n in data["potes"]}
    a_dire, change = [], False
    with _lock:
        _e["hedi"] = bool(present)
        if autres:
            _e["autres_vu"] = now
        inconnus = max(0, int(autres or 0) - len(connus))
        if inconnus == 1:
            _e["inconnu_depuis"] = _e["inconnu_depuis"] or now
        else:
            _e["inconnu_depuis"] = None
        _e["inconnus"] = inconnus
        if autres:
            _e["qui"] = _qui(data, connus, inconnus)
        for n in list(_e["presents"]):
            if now - _e["presents"][n] > GARDE:
                del _e["presents"][n]
        # Les potes : arrivée, visite, morceau en cours
        for n in connus:
            p = data["potes"][n]
            dernier = float(p.get("dernier_vu") or 0)
            if now - dernier >= ARRIVEE and n not in _e["presents"]:
                a_dire.append(_salut(p))
            visites = p.setdefault("visites", [])
            if visites and now - float(visites[-1]["fin"]) <= VISITE_ECART:
                visites[-1]["fin"] = round(now)
            else:
                visites.append({"debut": round(now), "fin": round(now)})
                del visites[:-VISITES_MAX]
            p["dernier_vu"] = round(now)
            _e["presents"][n] = now
            change = True
        if connus and now - _e["morceau_at"] >= MORCEAU_S:
            _e["morceau_at"] = now
            m = _morceau()
            if m:
                cle = f"{m['artiste']}|{m['titre']}"
                for n in connus:
                    vis = data["potes"][n]["visites"][-1]
                    morceaux = vis.setdefault("morceaux", {})
                    morceaux[cle] = morceaux.get(cle, 0) + MORCEAU_S
        # Un inconnu : il se présente
        jour = time.strftime("%Y-%m-%d", time.localtime(now))
        if _e["jour"] != jour:
            _e.update(jour=jour, demandes=0)
        if (inconnus == 1 and present and _e["inconnu_depuis"] and now - _e["inconnu_depuis"] >= INCONNU_AVANT
                and now - _e["derniere_demande"] >= ECART_DEMANDE and _e["demandes"] < DEMANDES_JOUR
                and not _e["attente"] and not _e["retenue"]):
            demande = True
        else:
            demande = False
        retenue = _e["retenue"]
        if retenue and now - retenue["depuis"] > RETENUE_MAX:
            _e["retenue"] = None
            a_dire.append(phrase("rate", prenom=retenue["prenom"]))
        if _e["attente"] and now > _e["attente"]["jusqu"]:
            _e["attente"] = None
    if change:
        _ecrire(data)
    if demande and _au_calme():
        with _lock:
            _e.update(derniere_demande=now, attente={"jusqu": now + ATTENTE})
            _e["demandes"] += 1
        a_dire.append(phrase("demande"))
    for t in a_dire:
        _dire(t, "excite")
    _apres(now, data)


def _qui(data, connus, inconnus):
    """Comment parler de ceux qui étaient là : le prénom d'un seul pote, « ton invité », « tes invités »."""
    if len(connus) == 1 and not inconnus:
        return data["potes"][next(iter(connus))]["prenom"]
    return "ton invité" if len(connus) + inconnus <= 1 else "tes invités"


def _salut(p, rng=random):
    """Le bonjour d'un pote qui revient : parfois avec le morceau de sa dernière visite ou son record."""
    prenom = p["prenom"]
    extras = []
    visites = p.get("visites") or []
    if visites:
        morceaux = visites[-1].get("morceaux") or {}
        if morceaux:
            cle = max(morceaux, key=morceaux.get)
            artiste, _, titre = cle.partition("|")
            extras.append(phrase("salut_morceau", rng, prenom=prenom, artiste=artiste, titre=titre))
    score = record_blindtest(p)
    if score:
        extras.append(phrase("salut_blindtest", rng, prenom=prenom, score=score))
    extras = [x for x in extras if x]
    if extras and rng.random() < 0.7:
        return rng.choice(extras)
    return phrase("salut", rng, prenom=prenom)


def record_blindtest(p):
    """Le meilleur score des parties de blind test jouées pendant ses visites, ou 0."""
    try:
        import blindtest
        parties = blindtest.lire().get("parties") or []
    except Exception:
        return 0
    best = 0
    for v in p.get("visites") or []:
        for partie in parties:
            if v["debut"] - 60 <= float(partie.get("date") or 0) <= v["fin"] + 600:
                best = max(best, int(partie.get("score") or 0))
    return best


def _apres(now, data):
    """Hedi seul devant l'écran : ce qu'il a gardé pour lui pendant la visite, des nouvelles d'un pote."""
    with _lock:
        seul = _e["hedi"] and (_e["autres_vu"] is None or now - _e["autres_vu"] > GARDE)
        retenu, qui = set(_e["retenu"]), _e["qui"]
        if seul and retenu:
            _e["retenu"] = set()
    if not seul:
        return
    if retenu:
        _dire(phrase("rien_dit_menage" if "menage" in retenu else "rien_dit", qui=qui or "ton invité")
              or phrase("rien_dit", qui=qui or "ton invité"), voix=False)
        return
    for n, p in data["potes"].items():
        visites = p.get("visites") or []
        jours = int((now - float(p.get("dernier_vu") or now)) // 86400)
        if (len(visites) >= NOUVELLES_VISITES and jours >= NOUVELLES_JOURS
                and float(p.get("nouvelles_at") or 0) < float(p.get("dernier_vu") or 0) and _au_calme()):
            p["nouvelles_at"] = round(now)
            _ecrire(data)
            _dire(phrase("nouvelles", prenom=p["prenom"], jours=jours), voix=False)
            return


# ── La pudeur ─────────────────────────────────────────────────────────────────

def invite(now=None):
    """Quelqu'un d'autre que Hedi est là (vu il y a moins d'une minute, ou entendu il y a moins de 3) : Phospho reste discret."""
    now = time.time() if now is None else now
    with _lock:
        if _e["autres_vu"] is not None and now - _e["autres_vu"] <= GARDE:
            return True
    return _voix("invite", now) is True


def _voix(quoi, now):
    """Ce que dit la reconnaissance des voix (phospho_qui.py) : invite() ou nom()."""
    try:
        import phospho_qui
        return getattr(phospho_qui, quoi)(now)
    except Exception:
        return None


def retenir(quoi):
    """Phospho vient de garder quelque chose pour lui (menage, journal, ecoutes) : il le dira une fois seul."""
    with _lock:
        _e["retenu"].add(str(quoi))


def presents(now=None):
    """Les prénoms des potes devant la caméra en ce moment."""
    now = time.time() if now is None else now
    data = charger()
    with _lock:
        ids = [n for n, t in _e["presents"].items() if now - t <= GARDE]
        inconnus = _e["inconnus"] if _e["autres_vu"] and now - _e["autres_vu"] <= GARDE else 0
    return [data["potes"][n]["prenom"] for n in ids if n in data["potes"]], inconnus


def pour_prompt(now=None):
    """Pour les réponses du cerveau : qui est là avec Hedi. "" s'il est seul."""
    if not invite(now):
        return ""
    noms, inconnus = presents(now)
    voix = _voix("nom", now)                            # un pote reconnu à la voix, pas vu par la caméra
    if voix and voix not in ("Hedi", "un invité", *noms):
        noms, inconnus = noms + [voix], max(0, inconnus - 1)
    gens = noms + (["quelqu'un que tu ne connais pas"] if inconnus == 1 else
                   [f"{inconnus} personnes que tu ne connais pas"] if inconnus else [])
    return "Avec Hedi devant l'écran en ce moment : " + (", ".join(gens) or "quelqu'un d'autre") + "."


# ── Retenir et oublier ────────────────────────────────────────────────────────

def consigne(now=None):
    """Pour l'atelier (phospho_vue.consigne) : {"retenir": numéro} pendant qu'on retient un pote."""
    now = time.time() if now is None else now
    with _lock:
        r = _e["retenue"]
        if r and now - r["depuis"] <= RETENUE_MAX:
            return {"retenir": r["n"]}
    return {}


def pote_recu(body, now=None):
    """La réponse de l'atelier : {"n", "images"} (c'est fait) ou {"n", "erreur"}."""
    now = time.time() if now is None else now
    if not isinstance(body, dict):
        return False
    n = str(body.get("n") or "")
    with _lock:
        r = _e["retenue"]
        if not r or r["n"] != n:
            return False
        _e["retenue"] = None
    if body.get("images"):
        data = charger()
        data["potes"][n] = {"prenom": r["prenom"], "depuis": round(now), "dernier_vu": round(now),
                            "visites": [{"debut": round(now), "fin": round(now)}]}
        _ecrire(data)
        with _lock:
            _e["presents"][n] = now
        _dire(phrase("retenu", prenom=r["prenom"]), "excite")
        print(f"[POTES] nouveau pote : {r['prenom']} (n° {n})", flush=True)
    else:
        _effacer_fichier(n)
        _dire(phrase("rate", prenom=r["prenom"]))
        print(f"[POTES] {r['prenom']} pas retenu : {str(body.get('erreur') or '')[:120]}", flush=True)
    return True


def _effacer_fichier(n):
    try:
        (DOSSIER / f"{n}.npy").unlink()
    except OSError:
        pass


def oublier(n):
    """Efface un pote : sa fiche et ses empreintes. Renvoie son prénom, ou None."""
    data = charger()
    p = data["potes"].pop(str(n), None)
    if p is None:
        return None
    _ecrire(data)
    _effacer_fichier(n)
    try:
        import phospho_qui
        phospho_qui.effacer(n)                          # sa voix aussi
    except Exception:
        pass
    with _lock:
        _e["presents"].pop(str(n), None)
    print(f"[POTES] oublié : {p['prenom']} (n° {n})", flush=True)
    return p["prenom"]


# ── Ce qu'on lui dit (phospho_voice.answer, avant les commandes) ──────────────

PRENOM = re.compile(r"(?:je m'appelle|je m appelle|moi c'est|moi c est|mon prénom c'est|mon prenom c est|"
                    r"appelle-moi|appelle moi)\s+([A-Za-zÀ-ÖØ-öø-ÿ][\wÀ-ÖØ-öø-ÿ'-]{1,20})", re.IGNORECASE)
PAS_PRENOM = {"pas", "rien", "non", "personne", "phospho", "hedi", "comment", "quoi"}
REFUS = re.compile(r"^(?:phospho )?(?:non|non merci|pas la peine|laisse tomber|non c est bon|sans facon|jamais)$")
RETIENS = re.compile(r"\b(?:retiens moi|retiens mon visage|souviens toi de moi|memorise moi|enregistre moi)\b")
RECONNAIS = re.compile(r"\b(?:tu me reconnais|tu sais qui je suis|c est qui moi|tu te souviens de moi)\b")
OUBLIE_MOI = re.compile(r"\b(?:oublie moi|oublie mon visage|efface moi|efface mon visage)\b")
OUBLIE = re.compile(r"\b(?:oublie|efface)\s+([a-z][a-z'-]{1,20})\b")


def entendu(texte, now=None):
    """Une phrase dite à Phospho. Renvoie sa réponse si elle concerne les potes, sinon None (le reste du
    chemin habituel : commandes, cerveau)."""
    now = time.time() if now is None else now
    w = _fold(texte)
    data = charger()
    with _lock:
        attente = _e["attente"] and now <= _e["attente"]["jusqu"]
        inconnus = _e["inconnus"] if _e["autres_vu"] and now - _e["autres_vu"] <= 5 else 0
        ici = [n for n, t in _e["presents"].items() if now - t <= 5 and n in data["potes"]]
    m = PRENOM.search(str(texte).replace("’", "'"))
    if m and m.group(1).lower() not in PAS_PRENOM and (attente or inconnus):
        prenom = m.group(1)[:1].upper() + m.group(1)[1:]
        if inconnus != 1:
            return phrase("plusieurs") if inconnus > 1 else None
        n = str(data["suivant"])
        data["suivant"] += 1
        _ecrire(data)
        with _lock:
            _e.update(attente=None, retenue={"n": n, "prenom": prenom, "depuis": now})
        return phrase("regarde", prenom=prenom)
    if attente and REFUS.match(w):
        with _lock:
            _e["attente"] = None
        return phrase("refus")
    if RETIENS.search(w) or RECONNAIS.search(w):
        if len(ici) == 1 and not inconnus:
            return phrase("reconnu", prenom=data["potes"][ici[0]]["prenom"])
        if inconnus == 1:
            with _lock:
                _e["attente"] = {"jusqu": now + ATTENTE}
            return phrase("demande_prenom" if RETIENS.search(w) else "pas_reconnu")
        if inconnus > 1:
            return phrase("plusieurs")
        return None
    if OUBLIE_MOI.search(w):
        if len(ici) == 1:
            prenom = oublier(ici[0])
            return phrase("oublie", prenom=prenom) if prenom else None
        return None
    m = OUBLIE.search(w)
    if m:
        cible = m.group(1)
        for n, p in data["potes"].items():
            if _fold(p["prenom"]) == cible:
                prenom = oublier(n)
                return phrase("oublie", prenom=prenom)
    return None


def prenoms(ids):
    """Les prénoms de ces numéros de potes (pour la console, phospho_vue) ; un numéro inconnu est ignoré."""
    data = charger()
    return [data["potes"][n]["prenom"] for n in dict.fromkeys(str(i) for i in ids) if n in data["potes"]]


def liste():
    """Les potes retenus, sans empreinte : pour la page (GET /api/potes)."""
    data = charger()
    return [{"prenom": p["prenom"], "depuis": p.get("depuis"), "visites": len(p.get("visites") or []),
             "dernier_vu": p.get("dernier_vu")} for p in data["potes"].values()]


def remise_a_zero():
    """Pour les tests."""
    with _lock:
        _e.clear()
        _e.update(_nouveau())
