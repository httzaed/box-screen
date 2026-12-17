"""Le dressing de Phospho : sa garde-robe, la tenue qu'il choisit chaque matin, et ce qu'il coud la nuit.

Phospho a une troisième pièce, le dressing (touche H du dashboard). Sa garde-robe a trois origines :
    base        les tenues qui sont là dès le premier jour (sweat, sweat noir mat, pyjama, fourrure panthère,
                costume trois pièces, salopette) ;
    evenement   celles qui arrivent avec le temps (pull de Noël en décembre, sweat de l'artiste du mois,
                maillot après 3 victoires le même jour, couronne après une montée de rang) ;
    couture     celles qu'il coud lui-même, en secret, pendant les nuits de Hedi (la « nuit » de phospho_vie.py).
                Une nuit = une étape. Un projet prend 2 à 4 nuits. Les premiers sont ratés, il progresse.

Chaque matin (sa journée commence à 6 h), il choisit sa tenue tout seul, selon son humeur, le jour, le mois et
les matchs. Hedi peut lui en imposer une dans le dressing : elle tient jusqu'au lendemain matin. Après 23 h,
il passe en pyjama tout seul (sauf si Hedi a choisi).

Ce module ne parle à aucune IA et ne touche pas au réseau. Le dessin des tenues est dans la page
(ui/phospho/tenues.js) : les identifiants d'ici et de là-bas doivent rester les mêmes (test_phospho_dressing).
    nuit(now)        Hedi revient d'une longue absence : une étape de couture est faite
    observe(now)     les tenues qui arrivent avec le temps (appelé par view)
    du_jour(now)     la tenue qu'il porte maintenant, et pourquoi
    imposer(id)      Hedi choisit (None : il rend le choix à Phospho)
    bas_du_jour(now) en bas : le pantalon ou un des quatre kilts (BAS), et qui l'a choisi
    imposer_bas(id)  Hedi choisit le bas (None : il rend le choix à Phospho)
    dit(id)          la page a annoncé une nouvelle tenue
    view()           tout ce que la page et le dressing montrent
    for_prompt()     une ligne pour le cerveau de Phospho : il sait ce qu'il porte

Fichier, hors git : phospho_dressing.json, rangé à côté de phospho_vie.json.
Voir où il en est : python3 phospho_dressing.py
Faire une nuit de couture tout de suite : python3 phospho_dressing.py --nuit
"""
import json
import os
import random
import threading
import time
from pathlib import Path

NAME = "phospho_dressing.json"
FILE = None                   # None : à côté de phospho_vie.json (les tests qui déplacent l'un déplacent l'autre)
ECART = 16 * 3600             # s au moins entre deux nuits de couture : une pause de l'après-midi n'est pas une nuit
MATIN = 6                     # sa journée commence à 6 h : avant, c'est encore la veille
SOIR = 23                     # à partir de 23 h et jusqu'au matin : pyjama
VICTOIRES = 3                 # victoires en compétition le même jour pour gagner le maillot
ARTISTE_MAX = 14              # lettres du nom de l'artiste imprimées sur le sweat du mois
CARNET = 40                   # lignes que le carnet de couture montre au plus (les plus récentes)

_lock = threading.RLock()
_cache = {"key": None, "state": {}}

# Chaque tenue : son nom, son origine, son étiquette dans le dressing (histoire), ce qu'il dit le jour où elle
# arrive (annonce, sauf pour la base) et ses raisons de la mettre un matin ordinaire (raisons).
# Ses tics sont voulus : il dit souvent « Hedi » et finit souvent par une question.
CATALOGUE = [
    {"id": "sweat", "nom": "Le sweat", "origine": "base",
     "histoire": "Celui de tous les jours. Noir, avec un liseré qui brille.",
     "raisons": ["Le sweat de tous les jours. On ne change pas une tenue qui gagne, si ?",
                 "Aujourd'hui je fais simple, Hedi. Ça te va ?"]},
    {"id": "noir", "nom": "Le sweat noir mat", "origine": "base",
     "histoire": "Sans logo ni lumière. Pour les jours sombres.",
     "raisons": ["Aujourd'hui, pas une lumière sur moi. Tu me vois encore ?",
                 "Le noir mat, Hedi. Mode discret. Ça te va ?"]},
    {"id": "pyjama", "nom": "Le pyjama", "origine": "base",
     "histoire": "Il le met tout seul après 23 h.",
     "raisons": ["C'est dimanche, Hedi. Je reste en pyjama, ça te dérange ?"]},
    {"id": "panthere", "nom": "La fourrure panthère", "origine": "base",
     "histoire": "Fausse fourrure. Aucune panthère n'a été dérangée.",
     "raisons": ["J'ai sorti la fourrure, Hedi. Trop, ou pas assez ?",
                 "Aujourd'hui je suis une panthère. Tu entends le ronron ?"]},
    {"id": "costume", "nom": "Le costume trois pièces", "origine": "base",
     "histoire": "Veste, gilet, pantalon. Et la cravate.",
     "raisons": ["Costume trois pièces, Hedi. On a un rendez-vous important ?",
                 "Je me suis mis sur mon trente-et-un. Tu comptes les pièces ?"]},
    {"id": "salopette", "nom": "La salopette", "origine": "base",
     "histoire": "Pour bricoler. Il n'a encore rien réparé.",
     "raisons": ["La salopette, Hedi. Il y a quelque chose à réparer ?",
                 "Je suis en tenue de travail. On commence par quoi ?"]},
    {"id": "noel", "nom": "Le pull de Noël", "origine": "evenement",
     "histoire": "Sorti le 1er décembre, rangé le 1er janvier.",
     "annonce": "Hedi, c'est décembre. J'ai ressorti le pull de Noël. Il est moche, hein ? C'est fait exprès.",
     "raisons": ["Le pull de Noël, Hedi. Il gratte un peu. C'est normal ?",
                 "Décembre, donc pull de Noël. Tu veux le même ?"]},
    {"id": "merch", "nom": "Le sweat de l'artiste du mois", "origine": "evenement",
     "histoire": "Le nom imprimé change chaque mois.",
     "annonce": "Hedi, j'ai reçu le sweat de mon artiste du mois. Tu arrives à lire le nom ?",
     "raisons": ["Je porte mon artiste du mois, Hedi. Tu me mets un morceau ?",
                 "Le sweat du mois. Je suis fan, ça se voit ?"]},
    {"id": "maillot", "nom": "Le maillot de supporter", "origine": "evenement",
     "histoire": "Gagné le jour des 3 victoires. Il y a ton nom dessus.",
     "annonce": "Trois victoires dans la journée, Hedi. J'ai fait floquer un maillot à ton nom. Je le garde, d'accord ?",
     "raisons": ["Le maillot, Hedi. On joue aujourd'hui ?",
                 "Je suis ton premier supporter. Tu le savais ?"]},
    {"id": "couronne", "nom": "La couronne", "origine": "evenement",
     "histoire": "Arrivée le jour d'une montée de rang.",
     "annonce": "Tu es monté de rang, Hedi. Du coup j'ai mis une couronne. C'est moi qui la porte, ça te va ?",
     "raisons": ["La couronne, Hedi. Je la porte pour toi. Elle penche ?",
                 "Aujourd'hui je règne un peu. Tu permets ?"]},
    {"id": "echarpe", "nom": "L'écharpe", "origine": "couture",
     "histoire": "Sa première couture. Elle est beaucoup trop longue.",
     "annonce": "Hedi, cette nuit j'ai fini ma première écharpe. Je l'ai cousue moi-même. Elle est un peu longue, non ?",
     "raisons": ["Mon écharpe, Hedi. Je marche dessus, mais elle tient chaud. Tu la trouves comment ?"]},
    {"id": "bonnet", "nom": "Le bonnet", "origine": "couture",
     "histoire": "Un peu grand. Il tombe sur le côté.",
     "annonce": "Hedi, j'ai cousu un bonnet. Il est un peu grand pour ma tête. Ou c'est ma tête qui est carrée ?",
     "raisons": ["Le bonnet, Hedi. Il glisse un peu. Tu me le remets droit ?"]},
    {"id": "noeud", "nom": "Le nœud papillon", "origine": "couture",
     "histoire": "Le premier qu'il a réussi du premier coup.",
     "annonce": "Hedi, regarde : un nœud papillon. Cousu cette nuit. Il est droit, celui-là, tu as vu ?",
     "raisons": ["Nœud papillon aujourd'hui, Hedi. Chic, non ?"]},
    {"id": "blouse", "nom": "La blouse du labo", "origine": "couture",
     "histoire": "Noire, avec les stylos qui brillent dans la poche.",
     "annonce": "Hedi, j'ai fini ma blouse. Noire, avec des stylos qui brillent. Je peux aller surveiller les cabines maintenant ?",
     "raisons": ["La blouse, Hedi. Aujourd'hui je fais de la science. Tu veux être mon assistant ?"]},
    {"id": "cape", "nom": "La cape", "origine": "couture",
     "histoire": "Quatre nuits de travail. Elle ne fait pas voler.",
     "annonce": "Hedi, j'ai cousu une cape. Quatre nuits. Elle ne fait pas voler, j'ai essayé. Elle me va quand même ?",
     "raisons": ["La cape, Hedi. Aujourd'hui je sauve quelqu'un. Tu as besoin d'aide ?"]},
    {"id": "echarpe2", "nom": "L'écharpe, deuxième essai", "origine": "couture",
     "histoire": "La même, à la bonne longueur. Il a gardé la première.",
     "annonce": "Hedi, j'ai refait mon écharpe. À la bonne longueur cette fois. Je progresse, tu trouves ?",
     "raisons": ["Mon écharpe réussie, Hedi. Je ne marche plus dessus. Tu as vu la différence ?"]},
]
_BY_ID = {row["id"]: row for row in CATALOGUE}
BASE = [row["id"] for row in CATALOGUE if row["origine"] == "base"]

# Le programme de couture, dans l'ordre. nuits : le nombre de nuits du projet. carnet : ce qu'il note chaque nuit
# (une phrase par nuit, la dernière est celle de la fin). Le carnet ne se montre qu'une fois le projet fini :
# tant qu'il coud, le mannequin du dressing reste sous un drap.
COUTURE = [
    {"id": "echarpe", "nuits": 3, "carnet": [
        "Nuit 1. J'ai choisi la laine. Noire, avec un fil qui brille. Je ne sais pas encore où ça s'arrête, une écharpe.",
        "Nuit 2. Je continue tout droit. Personne ne m'a dit quand m'arrêter.",
        "Nuit 3. Finie. Elle fait trois fois ma taille. Je la garde."]},
    {"id": "bonnet", "nuits": 3, "carnet": [
        "Nuit 1. J'ai pris les mesures de ma tête. Elle a des coins.",
        "Nuit 2. Un bonnet, c'est rond. Ma tête, non. On verra.",
        "Nuit 3. Fini. Il est trop grand et il penche. Mais il a un pompon."]},
    {"id": "noeud", "nuits": 2, "carnet": [
        "Nuit 1. Un nœud papillon, c'est petit. Ça devrait aller vite.",
        "Nuit 2. Fini, et droit. Je crois que je commence à comprendre."]},
    {"id": "blouse", "nuits": 4, "carnet": [
        "Nuit 1. J'ai décalqué la blouse de l'établi du labo. Ne le dis à personne.",
        "Nuit 2. Les manches. Deux, de la même longueur. Presque.",
        "Nuit 3. La poche de poitrine. J'y ai mis trois stylos pour voir.",
        "Nuit 4. Finie. Noire, comme tout le reste. Je la trouve très sérieuse."]},
    {"id": "cape", "nuits": 4, "carnet": [
        "Nuit 1. Une cape, c'est un grand tissu. Le plus dur, c'est de le couper droit.",
        "Nuit 2. La doublure. Elle brille un peu.",
        "Nuit 3. L'attache du col. Je me suis piqué le gant.",
        "Nuit 4. Finie. J'ai sauté du lit pour l'essayer. Elle ne fait pas voler."]},
    {"id": "echarpe2", "nuits": 2, "carnet": [
        "Nuit 1. Je refais l'écharpe. Cette fois j'ai une règle.",
        "Nuit 2. Finie. Elle s'arrête aux genoux. C'est ça, une écharpe."]},
]
_COUTURE = {row["id"]: row for row in COUTURE}

_JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
_MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
         "novembre", "décembre")
# Le bas : le pantalon, ou un kilt (tartan noir, lignes vertes, rouges, les deux, ou à la couleur du dashboard ; demande de Hedi, 9 décembre).
# Il change tout seul certains matins (KILT_JOURS : à peu près un jour sur trois), Hedi peut choisir dans le dressing (touche K).
# Pas de kilt avec le pyjama ni la salopette (SANS_KILT) : il garde le pantalon.
BAS = {"pantalon": "Le pantalon", "kilt-vert": "Le kilt vert", "kilt-rouge": "Le kilt rouge", "kilt-mixte": "Le kilt vert et rouge",
       "kilt-couleur": "Le kilt à la couleur du dashboard"}
KILT_JOURS = 0.33
SANS_KILT = ("pyjama", "salopette")
KILT_RAISONS = ["Kilt aujourd'hui, Hedi. Il fait courant d'air, mais c'est la classe, non ?",
                "J'ai sorti le kilt. Tu ne demandes pas ce qu'il y a dessous, d'accord ?",
                "Aujourd'hui je suis en tartan. Tu trouves que ça me va ?"]

PAR_HEDI = "C'est toi qui as choisi, Hedi. Tu as bon goût, tu le sais ?"
LA_NUIT = "Il est tard, Hedi. Je me suis mis en pyjama. Tu ne dors pas ?"
ETRENNE = "Elle est toute neuve, Hedi. Je l'étrenne aujourd'hui, tu as vu ?"


# ── Fichier ──────────────────────────────────────────────────────────────────

def _file():
    if FILE is not None:
        return Path(FILE)
    import phospho_vie
    return Path(phospho_vie.STATE).with_name(NAME)


def _num(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def _state():
    """L'état relu seulement quand le fichier a changé (la page le demande souvent)."""
    path = _file()
    try:
        key = (str(path), path.stat().st_mtime_ns)
    except OSError:
        key = (str(path), 0)
    if _cache["key"] != key:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        data["nuits"] = [row for row in data.get("nuits") or []
                         if isinstance(row, dict) and row.get("id") in _COUTURE and _num(row.get("at"))
                         and isinstance(row.get("n"), int)]
        gained = data.get("gagne")
        data["gagne"] = {key_: _num(at) for key_, at in gained.items()
                         if key_ in _BY_ID and _num(at)} if isinstance(gained, dict) else {}
        new = data.get("nouveau")
        data["nouveau"] = [i for i in new if i in _BY_ID] if isinstance(new, list) else []
        row = data.get("bas_impose")
        if not (isinstance(row, dict) and row.get("id") in BAS and isinstance(row.get("jour"), str)):
            data.pop("bas_impose", None)
        for name in ("impose", "jour"):
            row = data.get(name)
            if not (isinstance(row, dict) and row.get("id") in _BY_ID and isinstance(row.get("jour"), str)):
                data.pop(name, None)
        _cache.update(key=key, state=data)
    return json.loads(json.dumps(_cache["state"]))            # une copie : l'appelant peut la modifier


def _save(state):
    path = _file()
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)
    _cache["key"] = None


def _try_save(state, what):
    try:
        _save(state)
    except OSError as exc:
        print(f"[PHOSPHO] dressing : {what} non noté ({type(exc).__name__})", flush=True)
        return False
    return True


def jour(now):
    """Le jour de Phospho : il commence à 6 h. À 2 h du matin, c'est encore la veille."""
    return time.strftime("%Y-%m-%d", time.localtime(now - MATIN * 3600))


def _date(at):
    d = time.localtime(at)
    return f"{_JOURS[d.tm_wday]} {d.tm_mday} {_MOIS[d.tm_mon - 1]}"


# ── La couture, la nuit ──────────────────────────────────────────────────────

def _faites(rows, project_id):
    return sum(row["id"] == project_id for row in rows)


def cousues(rows):
    """Les tenues qu'il a fini de coudre, dans l'ordre du programme."""
    return [p["id"] for p in COUTURE if _faites(rows, p["id"]) >= p["nuits"]]


def prochain(rows):
    """Le projet de la prochaine nuit et son étape (1 pour la première nuit). None : le programme est fini."""
    for project in COUTURE:
        done = _faites(rows, project["id"])
        if done < project["nuits"]:
            return project["id"], done + 1
    return None


def nuit(now, force=False):
    """Hedi revient d'une longue absence : Phospho a cousu une étape. Renvoie la nuit notée, ou None (la dernière
    a moins de 16 h, ou le programme est fini). force : une étape tout de suite (essai à la main) ; elle fait
    avancer le projet mais ne compte pas pour les 16 h."""
    with _lock:
        state = _state()
        rows = state["nuits"]
        real = [row["at"] for row in rows if not row.get("essai")]
        if real and not force and now - real[-1] < ECART:
            return None
        step = prochain(rows)
        if step is None:
            return None
        project_id, etape = step
        row = {"n": (rows[-1]["n"] + 1) if rows else 1, "id": project_id, "etape": etape, "at": round(now, 1),
               "t": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now))}
        if force:
            row["essai"] = True
        rows.append(row)
        if etape >= _COUTURE[project_id]["nuits"]:
            row["fini"] = True
            if project_id not in state["nouveau"]:
                state["nouveau"].append(project_id)
            state.pop("jour", None)                           # il la met tout de suite
        return row if _try_save(state, "nuit de couture") else None


# ── Ce qui arrive avec le temps ──────────────────────────────────────────────

def contexte(now):
    """Ce qui pèse sur son choix : le mois, le jour, son humeur, les victoires du jour, une montée de rang,
    son artiste du mois. Chaque source peut manquer (module absent, fichier vide) : la clé reste à sa valeur vide."""
    d = time.localtime(now)
    ctx = {"mois": d.tm_mon, "jour_du_mois": d.tm_mday, "semaine": d.tm_wday, "heure": d.tm_hour,
           "niveau": "normal", "victoires": 0, "montee": False, "artiste": ""}
    try:
        import phospho_humeur
        mood = phospho_humeur.snapshot(now, summary=True, persist=False)
        ctx["niveau"] = mood.get("niveau") or "normal"
        ctx["victoires"] = int(_num(mood.get("victoires")))
        ctx["montee"] = any("montée de rang" in str(reason) for reason in mood.get("raisons") or [])
    except Exception:
        pass
    try:
        import phospho_gouts
        artist = (phospho_gouts.snapshot(now).get("artiste_du_mois") or {}).get("artist")
        ctx["artiste"] = artist if isinstance(artist, str) else ""
    except Exception:
        pass
    return ctx


def _gagnees(ctx):
    """Les tenues d'évènement dont la condition est remplie en ce moment."""
    out = []
    if ctx.get("mois") == 12:
        out.append("noel")
    if ctx.get("artiste"):
        out.append("merch")
    if ctx.get("victoires", 0) >= VICTOIRES:
        out.append("maillot")
    if ctx.get("montee"):
        out.append("couronne")
    return out


def observe(now=None, ctx=None):
    """Note les tenues qui viennent d'arriver. Renvoie leurs identifiants (liste vide le plus souvent)."""
    now = time.time() if now is None else now
    ctx = contexte(now) if ctx is None else ctx
    with _lock:
        state = _state()
        fresh = [i for i in _gagnees(ctx) if i not in state["gagne"]]
        if not fresh:
            return []
        for tenue_id in fresh:
            state["gagne"][tenue_id] = round(now, 1)
            if tenue_id not in state["nouveau"]:
                state["nouveau"].append(tenue_id)
        state.pop("jour", None)                               # il met la nouvelle tout de suite
        return fresh if _try_save(state, "nouvelle tenue") else []


def garde_robe(state, ctx):
    """Ce qu'il a dans son dressing en ce moment, dans l'ordre du catalogue. Le pull de Noël n'y est qu'en
    décembre, le sweat de l'artiste du mois seulement quand il a un artiste du mois."""
    done = cousues(state["nuits"])
    owned = []
    for row in CATALOGUE:
        i = row["id"]
        if row["origine"] == "base" or i in done:
            owned.append(i)
        elif i in state["gagne"]:
            if i == "noel" and ctx.get("mois") != 12:
                continue
            if i == "merch" and not ctx.get("artiste"):
                continue
            owned.append(i)
    return owned


# ── Le choix du matin ────────────────────────────────────────────────────────

def choisir(day, owned, ctx, hier=None, nouveau=()):
    """La tenue d'un jour, et la raison. Toujours la même pour le même jour et le même contexte.
    Une tenue toute neuve passe d'abord. Sinon un tirage : chaque tenue a un poids, le contexte en pousse
    certaines (humeur, lundi, samedi, dimanche, décembre, froid, victoires, début du mois)."""
    fresh = [i for i in nouveau if i in owned]
    if fresh:
        return fresh[-1], ETRENNE
    weights = {i: 1.0 for i in owned if i != "pyjama"}
    lines = {}

    def pousse(tenue_id, weight, line=None):
        if tenue_id in owned:
            weights[tenue_id] = weights.get(tenue_id, 0) + weight
            if line:
                lines[tenue_id] = line

    level, week, month = ctx.get("niveau"), ctx.get("semaine"), ctx.get("mois")
    if level in ("ronchon", "maussade"):
        pousse("noir", 5, "Je suis d'humeur sombre aujourd'hui, Hedi. Ça se voit ?")
    elif level == "rayonnant":
        pousse("panthere", 5, "Je me sens en pleine forme, Hedi. J'ai sorti la fourrure, tu aimes ?")
        pousse("couronne", 3)
        pousse("cape", 3)
    elif level == "content":
        pousse("panthere", 2)
        pousse("noeud", 2)
    if week == 0:
        pousse("costume", 4, "C'est lundi, Hedi. On fait semblant d'être sérieux ?")
    elif week == 5:
        pousse("salopette", 4, "Samedi, c'est bricolage. Tu as un tournevis ?")
    elif week == 6:
        pousse("pyjama", 3)
    if month == 12:
        pousse("noel", 4)
        if ctx.get("jour_du_mois") in (24, 25):
            pousse("noel", 60, "Joyeux Noël, Hedi. Aujourd'hui le pull est obligatoire, non ?")
    if month in (11, 12, 1, 2):
        cold = "Il fait froid dehors, Hedi. Enfin, je crois. Tu es sorti ?"
        pousse("echarpe", 2, cold)
        pousse("echarpe2", 3, cold)
        pousse("bonnet", 2, cold)
    if ctx.get("victoires", 0) >= 1:
        pousse("maillot", 4, "Tu as gagné aujourd'hui, Hedi. Je remets le maillot, il porte chance ?")
    if ctx.get("jour_du_mois", 9) <= 3:
        pousse("merch", 4, "Nouveau mois, nouvel artiste sur mon sweat. Tu devines qui ?")
    if hier in weights and len(weights) > 1:
        weights[hier] *= 0.1                                  # rarement deux jours de suite
    if not weights:
        return "sweat", _BY_ID["sweat"]["raisons"][0]
    rng = random.Random(f"{day}|{level}|{len(owned)}")
    ids = list(weights)
    pick = rng.choices(ids, [weights[i] for i in ids])[0]
    return pick, lines.get(pick) or rng.choice(_BY_ID[pick]["raisons"])


def du_jour(now=None, ctx=None):
    """La tenue qu'il porte maintenant : {id, raison, par}. par : « hedi » si Hedi l'a imposée, sinon « phospho ».
    Le choix du matin est noté : il ne change pas dans la journée (sauf tenue neuve, ou choix de Hedi)."""
    now = time.time() if now is None else now
    ctx = contexte(now) if ctx is None else ctx
    with _lock:
        state = _state()
        day, owned = jour(now), garde_robe(state, ctx)
        forced = state.get("impose")
        if forced and forced["jour"] == day and forced["id"] in owned:
            return {"id": forced["id"], "raison": PAR_HEDI, "par": "hedi"}
        hour = ctx.get("heure", time.localtime(now).tm_hour)
        if hour >= SOIR or hour < MATIN:
            return {"id": "pyjama", "raison": LA_NUIT, "par": "phospho"}
        current = state.get("jour")
        if current and current["jour"] == day and current["id"] in owned:
            return {"id": current["id"], "raison": current.get("raison") or "", "par": "phospho"}
        hier = current["id"] if current else None
        pick, why = choisir(day, owned, ctx, hier, state["nouveau"])
        state["jour"] = {"jour": day, "id": pick, "raison": why}
        _try_save(state, "tenue du jour")
        return {"id": pick, "raison": why, "par": "phospho"}


def imposer(tenue_id, now=None, ctx=None):
    """Hedi choisit la tenue (elle tient jusqu'au lendemain matin). None : il rend le choix à Phospho.
    Renvoie False si la tenue n'est pas dans la garde-robe."""
    now = time.time() if now is None else now
    ctx = contexte(now) if ctx is None else ctx
    with _lock:
        state = _state()
        if tenue_id is None:
            state.pop("impose", None)
        elif isinstance(tenue_id, str) and tenue_id in garde_robe(state, ctx):
            state["impose"] = {"id": tenue_id, "jour": jour(now)}
        else:
            return False
        return _try_save(state, "choix de Hedi")


def bas_du_jour(now=None, tenue_id=None):
    """Le bas du moment : {id, nom, par, raison}. Hedi d'abord, sinon le choix de Phospho pour ce jour (toujours le même
    pour un jour donné). Avec le pyjama ou la salopette : toujours le pantalon."""
    now = time.time() if now is None else now
    with _lock:
        forced = _state().get("bas_impose")
    day = jour(now)
    if tenue_id in SANS_KILT:
        return {"id": "pantalon", "nom": BAS["pantalon"], "par": "phospho", "raison": ""}
    if forced and forced["jour"] == day:
        return {"id": forced["id"], "nom": BAS[forced["id"]], "par": "hedi", "raison": ""}
    rng = random.Random(f"bas|{day}")
    if rng.random() >= KILT_JOURS:
        return {"id": "pantalon", "nom": BAS["pantalon"], "par": "phospho", "raison": ""}
    pick = rng.choice([k for k in BAS if k != "pantalon"])
    return {"id": pick, "nom": BAS[pick], "par": "phospho", "raison": rng.choice(KILT_RAISONS)}


def imposer_bas(bas_id, now=None):
    """Hedi choisit le bas (jusqu'au lendemain matin). None : il rend le choix à Phospho. False si inconnu."""
    now = time.time() if now is None else now
    with _lock:
        state = _state()
        if bas_id is None:
            state.pop("bas_impose", None)
        elif isinstance(bas_id, str) and bas_id in BAS:
            state["bas_impose"] = {"id": bas_id, "jour": jour(now)}
        else:
            return False
        return _try_save(state, "bas choisi par Hedi")


def dit(tenue_id):
    """La page a annoncé la nouvelle tenue : elle n'est plus « nouvelle »."""
    with _lock:
        state = _state()
        if tenue_id not in state["nouveau"]:
            return False
        state["nouveau"] = [i for i in state["nouveau"] if i != tenue_id]
        return _try_save(state, "annonce")


# ── Pour la page, le dressing et ses réponses ────────────────────────────────

def view(now=None, ctx=None):
    """Ce que la page et le dressing reçoivent. Les tenues pas encore arrivées ne sont pas nommées (a_venir : leur
    nombre) : la surprise reste entière. La couture en cours n'est pas nommée non plus (le mannequin est sous un drap)."""
    now = time.time() if now is None else now
    ctx = contexte(now) if ctx is None else ctx
    observe(now, ctx)
    worn = du_jour(now, ctx)
    with _lock:
        state = _state()
    owned, rows = garde_robe(state, ctx), state["nuits"]
    done = cousues(rows)
    since = {row["id"]: row["at"] for row in rows if row.get("fini")}
    wardrobe = []
    for i in owned:
        row = _BY_ID[i]
        at = since.get(i) or state["gagne"].get(i)
        wardrobe.append({"id": i, "nom": row["nom"], "origine": row["origine"], "histoire": row["histoire"],
                         "depuis": _date(at) if at else ""})
    step = prochain(rows)
    sewing = None
    if step:
        sewing = {"etape": step[1] - 1, "nuits": _COUTURE[step[0]]["nuits"]}     # étapes faites, sur combien
    book = [{"n": row["n"], "jour": _date(row["at"]), "texte": _COUTURE[row["id"]]["carnet"][row["etape"] - 1],
             "tenue": _BY_ID[row["id"]]["nom"]}
            for row in rows if row["id"] in done and 1 <= row.get("etape", 0) <= len(_COUTURE[row["id"]]["carnet"])]
    news = next((i for i in state["nouveau"] if i in owned), None)
    artist = (ctx.get("artiste") or "").strip().upper()
    if len(artist) > ARTISTE_MAX:
        artist = artist[:ARTISTE_MAX - 1].rstrip() + "…"
    return {"tenue": {**worn, "nom": _BY_ID[worn["id"]]["nom"]},
            "bas": bas_du_jour(now, worn["id"]), "bas_choix": [{"id": k, "nom": v} for k, v in BAS.items()],
            "garde_robe": wardrobe, "a_venir": len(CATALOGUE) - len(wardrobe),
            "couture": sewing, "cousues": len(done), "carnet": book[-CARNET:],
            "annonce": {"id": news, "texte": _BY_ID[news]["annonce"]} if news else None,
            "artiste": artist}


def for_prompt():
    """Une ligne pour le cerveau de Phospho : ce qu'il porte, et où en est sa couture."""
    try:
        worn = du_jour()
        with _lock:
            rows = _state()["nuits"]
    except Exception:
        return ""
    line = f"Aujourd'hui tu portes : {_BY_ID[worn['id']]['nom'].lower()}"
    line += " (Hedi l'a choisie)." if worn["par"] == "hedi" else " (tu l'as choisie toi-même ce matin)."
    bas = bas_du_jour(tenue_id=worn["id"])
    if bas["id"] != "pantalon":
        line += f" En bas : {bas['nom'].lower()}, tartan noir" + (" (Hedi l'a choisi)." if bas["par"] == "hedi" else ".")
    done = cousues(rows)
    if done:
        line += " Tu couds tes habits toi-même la nuit ; déjà cousu : " + ", ".join(
            _BY_ID[i]["nom"].lower() for i in done) + "."
    elif rows:
        line += " La nuit, tu couds en secret ton premier habit (ne dis pas lequel)."
    return line


if __name__ == "__main__":
    import sys
    if "--nuit" in sys.argv:
        made = nuit(time.time(), force=True)
        print("Programme de couture fini." if made is None else
              f"Nuit {made['n']} : {_BY_ID[made['id']]['nom']}, étape {made['etape']} sur {_COUTURE[made['id']]['nuits']}"
              + (" (fini)" if made.get("fini") else ""))
    seen = view()
    print(f"Il porte : {seen['tenue']['nom']} ({'choix de Hedi' if seen['tenue']['par'] == 'hedi' else 'son choix'})")
    print(f"  « {seen['tenue']['raison']} »")
    print("Garde-robe : " + ", ".join(row["nom"] for row in seen["garde_robe"]))
    print(f"À venir : {seen['a_venir']} tenue(s)")
    if seen["couture"]:
        print(f"Couture en cours : {seen['couture']['etape']} nuit(s) sur {seen['couture']['nuits']}")
    else:
        print("Couture : programme fini.")
