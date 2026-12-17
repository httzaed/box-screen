"""Les yeux de Phospho : la caméra face à Hedi (UGREEN 4K), côté serveur.

Rien ne s'allume sans l'accord de Hedi (choix du 10 décembre) :
  1. Le regard en direct (ses yeux te suivent, il sait si tu es là, il répond à ton sourire et à tes bâillements)
     démarre et s'arrête avec la touche O du dashboard, ou Ctrl+Alt+O de n'importe où (launcher.py).
     Mis en pause pendant une partie de Valorant, il reprend après. Il s'éteint tout seul si Hedi
     part plus de 20 min : il faudra rappuyer sur O.
  2. Une photo : Phospho la demande (bulle et voix), et seulement quand le regard est allumé.
     Sans O dans les 20 s, pas de photo. Le modèle local d'Ollama (qwen3-vl) la décrit,
     Phospho en fait une remarque. Rien ne part sur Internet ; seule la dernière photo est gardée
     (vue/derniere.jpg, hors git).

Il te reconnaît (11 décembre, vue_visage.py) : seul ton visage compte comme « Hedi » (présence, regard, photo).
Les autres visages sont seulement comptés (« autres ») : Phospho ne demande pas de photo et n'en prend pas
quand quelqu'un d'autre est devant la caméra.

La télé de la chambre (11 décembre, ui/chambre/tele.js) : quand la chambre est ouverte, la page lit GET /api/vue/tele
toutes les 250 ms. Le worker envoie alors l'image en 96 x 72 cases (un chiffre de luminosité par case, POST /api/vue/tele),
5 fois par seconde. Seulement regard allumé, hors partie et Hedi devant l'écran ; sinon la télé montre de la neige.
Rien n'est gardé : seule la dernière image en cases reste en mémoire, 1,5 s au plus.

Le travail sur les images est fait par vue_worker.py (atelier IA .phospho-ia, py -3.12 ia_setup.py vue).
Ce module tient l'état et décide : le worker lit /api/vue/consigne, envoie /api/vue/etat (10 fois par seconde
quand Hedi est là) et /api/vue/photo (la description). La page reçoit les évènements SSE vue, vue_info,
vue_demande et vue_remarque (ui/phospho/regard.js).

Réglages (facultatifs) dans phospho_vue.json :
  camera    un bout du nom de la caméra (défaut « 4K »)
  modele    le modèle Ollama qui voit les images (défaut qwen3-vl:8b-instruct)
  decalage  où est Hedi par rapport au dashboard, de -1 (à gauche) à 1 (à droite) ; défaut -0.3
  photos    false : Phospho ne demande jamais de photo
  decor     la pièce derrière Hedi, qui ne change pas (en anglais ou en français) : le modèle d'images n'en parle
            plus et ne se trompe plus dessus (10 décembre : il prenait l'enseigne bleue pour un néon)
  seuil     score à partir duquel un visage est le tien, de 0.4 à 0.9 ; défaut 0.6 (une photo de toi sur un
            téléphone passait à 0.36). Plus haut : plus strict.
  pouls     false : la caméra ne lit jamais ton pouls (15 décembre, pouls.py). À oui (défaut), regard allumé, elle le
            lit aussi en partie de Valorant, et seulement lui : la consigne porte « pouls » même quand « regard »
            est en pause, et le worker n'envoie alors que POST /api/vue/pouls.
Les potes de Hedi et la pudeur (14 décembre, phospho_potes.py) : chaque état du worker passe à phospho_potes.vus
(Hedi là, autres visages, numéros des potes reconnus) ; la consigne porte « retenir » pendant qu'on retient un pote ;
le worker répond à POST /api/vue/pote (pote_recu).
Test : python3 -m unittest test_phospho_vue
"""
import json
import re
import secrets
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "phospho_vue.json"
LOG = ROOT / "phospho_vue_log.jsonl"
LOG_MAX = 5 * 1024 * 1024
SECRET = secrets.token_urlsafe(32)              # donné au worker par ia_workers.py (PHOSPHO_VUE_KEY)

DEFAUTS = {"camera": "4K", "modele": "qwen3-vl:8b-instruct", "decalage": -0.3, "photos": True, "decor": "",
           "seuil": 0.6, "pouls": True}
DEMANDE_S = 20                  # s pour dire oui à une photo
PRESENT_AVANT = 60              # s devant l'écran avant qu'il demande une photo
ECART = 60 * 60                 # s entre deux demandes
ECART_RETOUR = 10 * 60          # après un retour (absence de 20 min ou plus), il peut redemander plus tôt
RETOUR = 20 * 60                # une absence de cette durée compte comme un départ
DEMANDES_JOUR = 6
ABSENT_FIN = 20 * 60            # parti depuis 20 min : le regard s'éteint (il faudra rappuyer sur O)
VU_EN_DIRECT = 3                # s : sans nouvelle du worker depuis plus longtemps, on ne sait pas
PHOTO_MAX = 5 * 60              # une photo en cours depuis plus longtemps est abandonnée
NB_AUTRES = 5                   # autres visages comptés au plus
TELE_L, TELE_H = 96, 72         # la télé de la chambre : 96 x 72 cases (4/3, comme un vieux poste)
TELE_DEMANDE = 3                # s : la page a regardé la télé il y a moins de 3 s, le worker envoie des images
TELE_FRAIS = 1.5                # s : une image plus vieille ne passe plus (neige)
SOUVENIR = 3 * 3600             # s pendant lesquels sa dernière photo nourrit ses réponses
CHAMPS = ("tenue", "tete", "fait")
# Jamais dans sa bouche, quelle que soit la source : son physique, sa santé (choix de Hedi, 10 décembre)
INTERDIT = re.compile(r"\b(mignon\w*|charmant\w*|craquant\w*|sexy|beau gosse|bogoss\w*|mang\w*|dormi\w*|"
                      r"fatigu\w*|poids|grossi\w*|maigr\w*|rides?|cernes?)\b", re.IGNORECASE)
EN_FOND = True                  # la phrase de Claude s'écrit dans un fil à part (les tests le coupent)

DEMANDES = (
    "Hedi, je peux te prendre en photo ? Appuie sur O.",
    "Je peux te regarder un peu mieux ? Une photo, juste pour moi. O pour oui.",
    "Hedi, tu me laisses te prendre en photo ? Touche O.",
    "Une petite photo, Hedi ? Je te dirai ce que je vois. O si tu veux.",
)

_lock = threading.Lock()
broadcast = None                # control_server branche ici _sse_broadcast(type, data) (demarrer)
_dit = {}                       # dernière ligne écrite par encadré de la console (YEUX : VUE, VUE PHOTO)
_cfg_cache = [None, None]       # (mtime, réglages)


def _nouvel_etat():
    return dict(regard=False, present=False, vu=None, present_depuis=None, absent_depuis=None, maj=None,
                demande=None, photo_ok=False, photo_en_cours=None, derniere_demande=0.0, refus=0,
                jour=None, demandes=0, retour=False, derniere=None, autres=0, noms=[])


_etat = _nouvel_etat()
_tele = {"vu": None, "g": None, "at": 0.0}     # la télé : dernière demande de la page, dernière image (en mémoire)


def reglages():
    """Les réglages de phospho_vue.json, complétés par DEFAUTS (relus si le fichier change)."""
    try:
        mtime = CONFIG.stat().st_mtime
    except OSError:
        return dict(DEFAUTS)
    if _cfg_cache[0] != mtime:
        try:
            data = json.loads(CONFIG.read_text(encoding="utf-8-sig"))
            if not isinstance(data, dict):
                raise ValueError
        except (OSError, ValueError):
            data = {}
        cfg = dict(DEFAUTS)
        for k, v in data.items():
            if k in DEFAUTS:
                cfg[k] = v
        try:
            cfg["decalage"] = max(-1.0, min(1.0, float(cfg["decalage"])))
        except (TypeError, ValueError):
            cfg["decalage"] = DEFAUTS["decalage"]
        try:
            cfg["seuil"] = max(0.4, min(0.9, float(cfg["seuil"])))
        except (TypeError, ValueError):
            cfg["seuil"] = DEFAUTS["seuil"]
        if cfg["seuil"] != cfg["seuil"]:
            cfg["seuil"] = DEFAUTS["seuil"]
        _cfg_cache[:] = [mtime, cfg]
    return dict(_cfg_cache[1])


def _afficher(tag, texte):
    """Une ligne pour l'encadré YEUX de la console du launcher (launcher_console.py), seulement si elle change."""
    if _dit.get(tag) != texte:
        _dit[tag] = texte
        print(f"[{tag}] {'caméra' if tag == 'VUE' else 'photo'} : {texte}", flush=True)


def demarrer(diffuser):
    """Appelé par control_server.start : les évènements partent par le SSE."""
    global broadcast
    broadcast = diffuser
    _afficher("VUE", "éteinte · O (ou Ctrl+Alt+O) pour l'allumer")


def _envoyer(type_, data):
    if broadcast:
        try:
            broadcast(type_, data)
        except Exception:
            pass


def _dire(texte):
    """Phospho le dit à voix haute (si sa voix est allumée ; jamais en compétitive)."""
    try:
        import phospho_voice
        phospho_voice.announce(texte)
    except Exception:
        pass


def _en_partie():
    try:
        import valorant_source
        with valorant_source._lock:
            return valorant_source._state["live"].get("state") in ("PREGAME", "INGAME")
    except Exception:
        return False


_valo_ouvert = {"t": 0.0, "v": False}


def _valorant_ouvert(now=None):
    """True si Valorant tourne, même dans les menus (13 décembre). Le modèle de vision et Valorant ensemble :
    la photo passait de 20 s à plus de 4 min (« timed out »), comme le ménage. Relu toutes les 10 s au plus."""
    now = time.time() if now is None else now
    if now - _valo_ouvert["t"] >= 10:
        try:
            import menage
            v = bool(menage._valorant_ouvert())
        except Exception:
            v = False
        _valo_ouvert.update(t=now, v=v)
    return _valo_ouvert["v"]


def _journal(entree):
    try:
        if LOG.exists() and LOG.stat().st_size > LOG_MAX:
            n = 1
            while LOG.with_name(LOG.name + f".{n}").exists():
                n += 1
            for k in range(n, 1, -1):                      # .1 → .2, … : rien n'est effacé
                LOG.with_name(LOG.name + f".{k - 1}").rename(LOG.with_name(LOG.name + f".{k}"))
            LOG.rename(LOG.with_name(LOG.name + ".1"))
        with LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entree, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _jour(now):
    return time.strftime("%Y-%m-%d", time.localtime(now))


def _autres(now):
    """Sous _lock. Combien d'autres visages que le tien le worker voit en ce moment (0 s'il ne dit plus rien)."""
    maj = _etat["maj"]
    return _etat["autres"] if maj and now - maj < VU_EN_DIRECT else 0


def _qui(autres, noms):
    """Les autres visages en clair : les prénoms des potes reconnus, puis le reste. « Sam et quelqu'un d'autre »."""
    reste = max(0, autres - len(noms))
    gens = list(noms) + (["quelqu'un d'autre"] if reste == 1 else [f"{reste} autres visages"] if reste else [])
    return " et ".join([", ".join(gens[:-1]), gens[-1]] if len(gens) > 1 else gens)


def _pas_seul(autres, noms):
    """Pourquoi pas de photo : « pas de photo : Sam est devant la caméra »."""
    qui = _qui(autres, noms)
    return f"pas de photo : {qui} {'est' if max(autres, len(noms)) <= 1 else 'sont'} devant la caméra"


def _ligne_vue(present, autres, noms=()):
    """La ligne de l'encadré YEUX quand la caméra est allumée. noms : les prénoms des potes reconnus."""
    if noms:
        return f"tu es là · {_qui(autres, noms)} aussi" if present else f"{_qui(autres, noms)} devant la caméra, pas toi"
    if present:
        return "tu es là" + ("" if not autres else " · quelqu'un d'autre aussi" if autres == 1
                             else f" · {autres} autres visages")
    if autres:
        return "quelqu'un d'autre devant la caméra, pas toi" if autres == 1 else f"{autres} visages, pas toi"
    return "personne devant la caméra"


def touche(now=None):
    """Touche O (page) ou Ctrl+Alt+O (launcher). Une photo est demandée : c'est oui.
    Sinon : allume ou éteint le regard en direct. Renvoie ce qui s'est passé."""
    now = time.time() if now is None else now
    with _lock:
        if _etat["demande"] is not None and now - _etat["demande"] <= DEMANDE_S and _autres(now):
            _etat.update(demande=None)                     # quelqu'un est arrivé : pas de photo de lui
            info = {"regard": _etat["regard"], "quoi": "photo_non"}
            _afficher("VUE PHOTO", _pas_seul(_etat["autres"], _etat["noms"]))
        elif _etat["demande"] is not None and now - _etat["demande"] <= DEMANDE_S:
            _etat.update(demande=None, photo_ok=True, refus=0)
            info = {"regard": _etat["regard"], "quoi": "photo_oui"}
            _afficher("VUE PHOTO", "oui · photo en cours…")
        elif _etat["regard"]:
            _etat.update(_nouvel_etat(), derniere_demande=_etat["derniere_demande"], jour=_etat["jour"],
                         demandes=_etat["demandes"], refus=_etat["refus"], derniere=_etat["derniere"])
            info = {"regard": False, "quoi": "eteint"}
            _afficher("VUE", "éteinte · O (ou Ctrl+Alt+O) pour l'allumer")
        else:
            _etat.update(regard=True, present=False, vu=None, present_depuis=None, absent_depuis=now, maj=None)
            info = {"regard": True, "quoi": "allume", "partie": _en_partie()}
            _afficher("VUE", "allumée · l'atelier ouvre la caméra…")
    _journal({"at": round(now), "quoi": info["quoi"]})
    _envoyer("vue_info", info)
    return info


def consigne(now=None):
    """Pour le worker : faut-il filmer, faut-il prendre une photo (une seule fois par oui)."""
    now = time.time() if now is None else now
    cfg = reglages()
    partie = _en_partie()
    annulee = None
    with _lock:
        if _etat["photo_en_cours"] and now - _etat["photo_en_cours"] > PHOTO_MAX:
            _etat["photo_en_cours"] = None
        if _etat["photo_ok"] and _autres(now):
            _etat["photo_ok"] = False                  # quelqu'un est arrivé entre le oui et la photo
            annulee = _pas_seul(_etat["autres"], _etat["noms"])
        photo = bool(_etat["photo_ok"] and _etat["regard"] and not partie)
        if photo:
            _etat.update(photo_ok=False, photo_en_cours=now)
        elif partie:
            _etat["photo_ok"] = False
        pouls = bool(_etat["regard"] and cfg["pouls"] is True)
        if partie and _etat["regard"]:
            _afficher("VUE", "en pause : partie en cours (reprend après)"
                      + (" · seulement ton pouls" if pouls else ""))
        d = _etat["derniere"]
        avant = "; ".join(f"{k} : {d[k]}" for k in CHAMPS if d and d.get(k)) if d else ""
        reponse = {"regard": _etat["regard"] and not partie, "photo": photo, "camera": str(cfg["camera"]),
                   "modele": str(cfg["modele"]), "avant": avant, "decor": str(cfg["decor"] or "")[:600],
                   "seuil": cfg["seuil"], "pouls": pouls,
                   "tele": bool(_etat["regard"] and not partie and _tele["vu"] is not None
                                and now - _tele["vu"] < TELE_DEMANDE)}
    try:
        import phospho_potes
        if reponse["regard"]:
            reponse.update(phospho_potes.consigne(now))
    except Exception:
        pass
    if annulee:
        _afficher("VUE PHOTO", annulee)
        _journal({"at": round(now), "quoi": "photo_pas_seul"})
        _envoyer("vue_info", {"regard": True, "quoi": "photo_non"})
    return reponse


def _nombre(v, lo, hi):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    if v != v:
        return None
    return round(max(lo, min(hi, v)), 3)


def _prenoms(potes):
    """Les prénoms des potes reconnus (phospho_potes), [] si aucun ou si leur fiche ne se lit pas."""
    if not potes:
        return []
    try:
        import phospho_potes
        return phospho_potes.prenoms(potes)
    except Exception:
        return []


def etat(body, now=None):
    """Ce que voit le worker. Met à jour la présence, relaie à la page, décide d'une demande de photo."""
    now = time.time() if now is None else now
    if not isinstance(body, dict):
        return False
    present = body.get("present") is True
    autres = _nombre(body.get("autres"), 0, NB_AUTRES)
    autres = int(autres) if autres is not None else 0
    potes = [str(n) for n in body.get("potes") or [] if isinstance(n, (str, int)) and str(n).isdigit()][:NB_AUTRES] \
        if isinstance(body.get("potes"), list) else []
    noms = _prenoms(potes)
    mesure = {"present": present}
    if present:
        for k, lo, hi in (("x", -1, 1), ("y", -1, 1), ("sourire", 0, 1), ("baille", 0, 1), ("yeux", 0, 1)):
            mesure[k] = _nombre(body.get(k), lo, hi)
        if mesure["x"] is None or mesure["y"] is None:
            return False
    cfg = reglages()
    envois, demande, parti = [], None, False
    with _lock:
        if not _etat["regard"]:
            return False
        _etat["maj"] = now
        _etat.update(autres=autres, noms=noms)
        if present:
            if not _etat["present"]:
                absence = now - _etat["absent_depuis"] if _etat["absent_depuis"] else 0
                _etat.update(present=True, present_depuis=now, absent_depuis=None,
                             retour=_etat["retour"] or absence >= RETOUR)
            _etat["vu"] = now
        elif _etat["present"]:
            _etat.update(present=False, absent_depuis=now, present_depuis=None)
        if not present and _etat["absent_depuis"] and now - _etat["absent_depuis"] > ABSENT_FIN:
            garde = {k: _etat[k] for k in ("derniere_demande", "jour", "demandes", "refus", "derniere")}
            _etat.update(_nouvel_etat(), **garde)
            parti = True
        if not parti:
            _afficher("VUE", "allumée · " + _ligne_vue(_etat["present"], autres, noms))
            envois.append(("vue", {**mesure, "decalage": cfg["decalage"]}))
            demande = _demande(now, cfg)
    if parti:
        _afficher("VUE", "éteinte : parti depuis 20 min · O pour rallumer")
        _journal({"at": round(now), "quoi": "parti"})
        _envoyer("vue_info", {"regard": False, "quoi": "parti"})
        return True
    for e in envois:
        _envoyer(*e)
    try:
        import phospho_potes                   # les potes : salut, présentation, pudeur
        phospho_potes.vus(present, autres, potes, now)
    except Exception as exc:
        print(f"[POTES] {type(exc).__name__}: {exc}", flush=True)
    if demande:
        _journal({"at": round(now), "quoi": "demande"})
        _envoyer("vue_demande", {"texte": demande, "secondes": DEMANDE_S})
        _dire(demande)
    return True


def _demande(now, cfg):
    """Sous _lock. La phrase de demande si c'est le moment, sinon None. Gère aussi la demande restée sans réponse."""
    e = _etat
    if e["demande"] is not None:
        if now - e["demande"] > DEMANDE_S:
            e.update(demande=None, refus=e["refus"] + 1)
            _afficher("VUE PHOTO", "pas de réponse · il redemandera plus tard")
            _envoyer("vue_info", {"regard": True, "quoi": "photo_non"})
        return None
    if e["jour"] != _jour(now):
        e.update(jour=_jour(now), demandes=0)
    if (not cfg["photos"] or not e["regard"] or not e["present"] or e["photo_ok"] or e["photo_en_cours"]
            or e["autres"]                                     # quelqu'un d'autre est là : pas de photo
            or e["demandes"] >= DEMANDES_JOUR or now - (e["present_depuis"] or now) < PRESENT_AVANT or _en_partie()
            or _valorant_ouvert(now)):                       # Valorant ouvert : la photo ne finit pas
        return None
    ecart = ECART * 2 ** min(e["refus"], 2)                # pas de réponse : il demande moins souvent
    if e["retour"] and e["derniere_demande"]:
        ecart = min(ecart, ECART_RETOUR)
    if e["derniere_demande"] and now - e["derniere_demande"] < ecart:
        return None
    e.update(demande=now, derniere_demande=now, demandes=e["demandes"] + 1, retour=False)
    _afficher("VUE PHOTO", f"demandée · O pour oui ({DEMANDE_S} s) · {e['demandes']}/{DEMANDES_JOUR} aujourd'hui")
    return DEMANDES[e["demandes"] % len(DEMANDES)]


def _propre(v, n=80):
    return " ".join(str(v).split())[:n] if isinstance(v, str) else ""


def photo(body, now=None):
    """La description de la photo par le worker. Claude écrit la phrase de Phospho (en fond, quelques secondes) ;
    sans Claude, la phrase des yeux locaux. Phospho la dit si Hedi est toujours là."""
    now = time.time() if now is None else now
    if not isinstance(body, dict):
        return False
    with _lock:
        _etat["photo_en_cours"] = None
        d_avant = _etat["derniere"]
    if body.get("erreur") or body.get("personne") is False:
        raison = "personne" if body.get("personne") is False else _propre(body.get("erreur"), 200)
        _afficher("VUE PHOTO", "ratée : " + ("personne sur la photo" if raison == "personne" else raison))
        _journal({"at": round(now), "quoi": "photo_ratee", "raison": raison})
        _envoyer("vue_info", {"regard": True, "quoi": "photo_ratee", "personne": body.get("personne") is False})
        return True
    d = {k: _propre(body.get(k)) for k in CHAMPS}
    details = body.get("details")
    d["details"] = ", ".join(_propre(x, 60) for x in details[:5] if isinstance(x, str)) if isinstance(details, list) else ""
    avant = "; ".join(f"{k} : {d_avant[k]}" for k in CHAMPS if d_avant and d_avant.get(k)) if d_avant else ""
    locale = _propre(body.get("phrase"), 160)
    _afficher("VUE PHOTO", "vue · Phospho cherche quoi te dire…")
    if EN_FOND:
        threading.Thread(target=_remarque, args=(d, locale, avant, now), daemon=True, name="vue-remarque").start()
    else:
        _remarque(d, locale, avant, now)
    return True


def _ecrire(d, avant):
    """La phrase écrite par Claude (phospho_llm.remarque_photo), ou None."""
    try:
        import phospho_llm
        return phospho_llm.remarque_photo(d, avant)
    except Exception:
        return None


def _remarque(d, locale, avant, now):
    phrase, source = _ecrire(d, avant), "claude"
    if not phrase:
        phrase, source = locale, "yeux"
    phrase = _propre(phrase, 160)
    if phrase and INTERDIT.search(phrase):
        _journal({"at": round(now), "quoi": "phrase_refusee", "phrase": phrase, "source": source})
        phrase = ""
    with _lock:
        _etat["derniere"] = {**d, "phrase": phrase, "at": now}
        present = _etat["regard"] and _etat["present"]
    _journal({"at": round(now), "quoi": "photo", **d, "phrase": phrase, "source": source})
    heure = time.strftime("%H:%M", time.localtime(now))
    _afficher("VUE PHOTO", f"{heure} « {phrase} »" + (" (yeux)" if source == "yeux" else "") if phrase
              else f"{heure} · rien à dire")
    if phrase and present and not _en_partie():
        _envoyer("vue_remarque", {"texte": phrase})
        _dire(phrase)


def pote_recu(body, now=None):
    """Le worker a retenu (ou pas) le visage d'un nouveau pote (phospho_potes)."""
    import phospho_potes
    return phospho_potes.pote_recu(body, now)


def tele_recue(body, now=None):
    """Une image pour la télé de la chambre (worker) : {"g": 96 x 72 chiffres, de 0 noir à 9 clair}."""
    now = time.time() if now is None else now
    g = body.get("g") if isinstance(body, dict) else None
    if not isinstance(g, str) or len(g) != TELE_L * TELE_H or not g.isascii() or not g.isdigit():
        return False
    with _lock:
        if not _etat["regard"]:
            return False
        _tele.update(g=g, at=now)
    return True


def tele(now=None):
    """Pour la page (la télé de la chambre) : l'image en cases si Hedi est devant l'écran, sinon de la neige.
    Chaque demande dit au worker de continuer à envoyer des images (TELE_DEMANDE)."""
    now = time.time() if now is None else now
    partie = _en_partie()
    with _lock:
        _tele["vu"] = now
        signal = bool(_etat["regard"] and not partie and _etat["present"] and _tele["g"]
                      and now - _tele["at"] < TELE_FRAIS)
        if not _etat["regard"]:
            _tele.update(g=None, at=0.0)
        return {"signal": signal, "l": TELE_L, "h": TELE_H, "g": _tele["g"] if signal else None,
                "regard": _etat["regard"], "partie": partie}


def for_prompt(now=None):
    """Pour les réponses de Claude : ce que Phospho a vu de Hedi (photo récente), et s'il le voit en ce moment."""
    now = time.time() if now is None else now
    with _lock:
        d, regard, present, maj = _etat["derniere"], _etat["regard"], _etat["present"], _etat["maj"]
    lignes = []
    if d and now - d["at"] < SOUVENIR:
        minutes = max(1, round((now - d["at"]) / 60))
        vu = "; ".join(f"{k} : {d[k]}" for k in (*CHAMPS, "details") if d.get(k))
        if vu:
            lignes.append(f"Il y a {minutes} min, Hedi t'a laissé le prendre en photo avec la caméra. Tu as vu : {vu}.")
    if regard and maj and now - maj < VU_EN_DIRECT:
        lignes.append("En ce moment, la caméra est allumée avec son accord : "
                      + ("tu le vois devant l'écran." if present else "il n'est pas devant l'écran."))
    return "\n".join(lignes)


def status(now=None):
    now = time.time() if now is None else now
    with _lock:
        e = dict(_etat)
    d = e["derniere"]
    return {"regard": e["regard"], "present": e["present"], "en_partie": _en_partie(),
            "autres": e["autres"] if e["maj"] and now - e["maj"] < VU_EN_DIRECT else 0,
            "worker": bool(e["maj"] and now - e["maj"] < VU_EN_DIRECT),
            "demande": e["demande"] is not None, "photo_en_cours": bool(e["photo_en_cours"]),
            "demandes_aujourdhui": e["demandes"] if e["jour"] == _jour(now) else 0,
            "derniere": {k: d[k] for k in (*CHAMPS, "phrase")} | {"il_y_a_min": round((now - d["at"]) / 60)} if d else None,
            "reglages": reglages()}


def _remise_a_zero():
    """Pour les tests."""
    _dit.clear()
    with _lock:
        _etat.clear()
        _etat.update(_nouvel_etat())
        _tele.update(vu=None, g=None, at=0.0)
