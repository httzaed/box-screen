"""Les outils de Phospho : quand Hedi lui pose une question, Claude peut chercher lui-même dans les données
du PC au lieu de dire « je ne l'ai pas sous les yeux ».

Trois outils en lecture seule et sans réseau :
  - musique : l'historique d'écoute (listening_history.jsonl, les mêmes écoutes que le Wrapped) ;
  - matchs  : l'historique Valorant (valorant_history.json) ;
  - pc      : l'état du PC maintenant (pc_health).
Un outil qui va sur internet :
  - internet : une recherche web (phospho_internet.py), avec une limite par jour. Pas proposé s'il est coupé (`outils()`).
Et trois outils qui agissent :
  - jouer   : lance sur YouTube un morceau que Hedi a déjà écouté (phospho_dj.py), quand la commande
              « mets du… » n'a pas été reconnue telle quelle (« Mais du Theodora ») ;
  - ouvrir  : ouvre une de ses applis, seulement celles de phospho_ouvrir.toml (phospho_ouvrir.py) ;
  - volume  : règle le son d'une seule de ces applis (phospho_volume.py).

TOOLS est la liste envoyée à l'API de Claude, run(nom, entrée) exécute un outil et renvoie du JSON en texte.
Un outil ne lève jamais : en cas de souci il renvoie {"erreur": ...}, et Claude répond sans ce chiffre.
"""
import datetime as _dt
import difflib
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MATCHES = ROOT / "valorant_history.json"
PC_LOG = ROOT / "pc_health_log.jsonl"
MAX_DAYS = 365
MAX_OUT = 1800                      # caractères renvoyés au plus à Claude (chaque question les paie)
MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
          "août", "septembre", "octobre", "novembre", "décembre"]
MODES = {"competitive": "classé", "unrated": "non classé", "swiftplay": "vélocité", "premier": "premier",
         "deathmatch": "deathmatch", "skirmish_2v2": "escarmouche 2v2", "skirmish": "escarmouche"}

def _applis(son=False):
    """Les applis que les outils « ouvrir » et « volume » connaissent (phospho_ouvrir.toml), lues au lancement.
    son=True : seulement celles dont on peut régler le son (un « processus »)."""
    try:
        import phospho_ouvrir
        apps = phospho_ouvrir.applis()
        return [k for k, a in apps.items() if a.get("processus") or not son] or ["discord"]
    except Exception:
        return ["discord"]


_OUVRIR = _applis()
_SON = _applis(son=True)
_DAYS = {"type": "integer", "description": "Nombre de jours en arrière, aujourd'hui compris (1 = aujourd'hui, "
                                           "7 = cette semaine, 30 = ce mois, 365 = tout). 7 par défaut."}
TOOLS = [
    {"name": "musique",
     "description": "Ce que Hedi a écouté sur son PC : nombre d'écoutes, minutes, artistes et morceaux les plus "
                    "écoutés sur une période. Avec « artiste » ou « titre », compte les écoutes de cet artiste ou "
                    "de ce morceau. À utiliser dès qu'il demande un chiffre ou un classement sur sa musique.",
     "input_schema": {"type": "object", "properties": {
         "jours": _DAYS,
         "artiste": {"type": "string", "description": "Nom de l'artiste, même approximatif (facultatif)."},
         "titre": {"type": "string", "description": "Titre du morceau, même approximatif (facultatif)."}}}},
    {"name": "matchs",
     "description": "Les matchs Valorant de Hedi : victoires, défaites, kills, morts, tirs à la tête, manches "
                    "gagnées en attaque et en défense, détail par map et par agent, et ses derniers matchs. "
                    "Filtres facultatifs : map, agent, mode. À utiliser pour tout chiffre sur ses parties.",
     "input_schema": {"type": "object", "properties": {
         "jours": _DAYS,
         "map": {"type": "string", "description": "Nom de la map (Haven, Lotus…), facultatif."},
         "agent": {"type": "string", "description": "Nom de l'agent joué (Hush, Miks…), facultatif."},
         "mode": {"type": "string", "enum": ["classé", "tous"],
                  "description": "« classé » (par défaut) ou « tous » les modes."}}}},
    {"name": "jouer",
     "description": "Lance sur YouTube un morceau que Hedi a déjà écouté. À utiliser quand il demande de mettre, "
                    "jouer ou lancer un artiste ou un titre, même si la voix a écorché le début de sa phrase "
                    "(« Mais du Theodora » veut dire « Mets du Theodora »). Renvoie le morceau lancé, ou une erreur "
                    "si rien ne correspond dans ce qu'il a déjà écouté.",
     "input_schema": {"type": "object", "properties": {
         "quoi": {"type": "string", "description": "L'artiste, le titre, ou les deux, tels que tu les comprends "
                                                   "(« Theodora », « le dernier Doja Cat », « Wo, man de Peggy Gou »)."}},
         "required": ["quoi"]}},
    {"name": "ouvrir",
     "description": "Ouvre une appli sur le PC de Hedi, seulement une de cette liste : " + ", ".join(_OUVRIR) +
                    ". À utiliser quand il demande d'ouvrir, lancer ou démarrer une de ces applis, même si la voix "
                    "a écorché le nom. Renvoie l'appli ouverte, ou une erreur si elle n'est pas dans la liste.",
     "input_schema": {"type": "object", "properties": {
         "appli": {"type": "string", "enum": list(_OUVRIR), "description": "L'appli à ouvrir."}},
         "required": ["appli"]}},
    {"name": "volume",
     "description": "Règle le son d'une seule appli du PC de Hedi, comme le mixeur de volume de Windows (pas le "
                    "son général) : " + ", ".join(_SON) + ". YouTube et Chrome sont le même programme. "
                    "À utiliser quand il demande de baisser, monter, couper ou remettre le son d'une de ces applis.",
     "input_schema": {"type": "object", "properties": {
         "appli": {"type": "string", "enum": list(_SON), "description": "L'appli à régler."},
         "action": {"type": "string", "enum": ["baisser", "monter", "couper", "remettre", "regler"],
                    "description": "« regler » : mettre au niveau donné."},
         "niveau": {"type": "integer", "description": "De 0 à 100. Pour « regler » : le volume voulu en %. "
                                                      "Pour baisser ou monter : de combien (20 sans rien dire)."}},
         "required": ["appli", "action"]}},
    {"name": "pc",
     "description": "L'état du PC de Hedi maintenant : processeur, carte graphique, températures, mémoire, et les "
                    "programmes qui consomment le plus. À utiliser s'il demande si son PC chauffe ou rame.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "internet",
     "description": "Cherche sur le web et renvoie un résumé avec ses sources. Chaque recherche coûte de l'argent à Hedi : "
                    "appelle-le s'il te demande de chercher, ou si la bonne réponse a pu changer récemment (actualité, "
                    "date de sortie, prix, résultat, qui occupe un poste). Jamais pour ce que tu sais déjà "
                    "(histoire, définitions, personnes mortes) ni pour ses données à lui. Une fois par question. Pour la météo, "
                    "gratuite ici : « météo à <ville> <jour> ».",
     "input_schema": {"type": "object", "properties": {
         "question": {"type": "string", "description": "La recherche, complète et sans « ça » ni « il » : reprends le sujet "
                                                       "de la conversation. N'y mets rien de privé sur Hedi."}},
         "required": ["question"]}},
]


def outils():
    """Les outils à proposer à Claude maintenant : sans « internet » s'il est coupé dans les réglages."""
    try:
        import phospho_llm
        if phospho_llm.settings().get("internet"):
            return TOOLS
    except Exception:
        pass
    return [t for t in TOOLS if t["name"] != "internet"]


def _fold(text):
    import wrapped
    return wrapped._fold(text)


def _days(value):
    try:
        return max(1, min(MAX_DAYS, int(value)))
    except (TypeError, ValueError):
        return 7


def _since(days, now):
    """Début de la période : minuit, il y a days - 1 jours."""
    start = _dt.datetime.fromtimestamp(now).replace(hour=0, minute=0, second=0, microsecond=0)
    return (start - _dt.timedelta(days=days - 1)).timestamp()


def _period(days):
    return "aujourd'hui" if days == 1 else f"les {days} derniers jours"


def _day(ts, now):
    """« aujourd'hui », « hier » ou « le 3 décembre »."""
    day, today = _dt.datetime.fromtimestamp(ts).date(), _dt.datetime.fromtimestamp(now).date()
    if day == today:
        return "aujourd'hui"
    if day == today - _dt.timedelta(days=1):
        return "hier"
    return f"le {day.day}{'er' if day.day == 1 else ''} {MONTHS[day.month - 1]}"


def _close(wanted, names):
    """Les noms connus qui ressemblent à ce que la voix a transcrit (« Baskia » → Basquiat)."""
    folded = {_fold(n): n for n in names}
    return [folded[k] for k in difflib.get_close_matches(_fold(wanted), list(folded), n=3, cutoff=0.6)]


# ── Musique ──────────────────────────────────────────────────────────────────

def musique(jours=7, artiste=None, titre=None, now=None):
    import time
    import wrapped
    now = now or time.time()
    days = _days(jours)
    music = wrapped._prepare(wrapped.load_history())
    names, titles = {}, {}
    for p in music:                                     # nom affiché : la forme la plus fréquente
        names.setdefault(p["ak"], Counter())[p["a"]] += 1
        titles.setdefault(p["tk"], Counter())[p["ti"]] += 1
    show = lambda k: names[k].most_common(1)[0][0]
    out = {"période": _period(days)}
    plays = [p for p in music if p["t"] >= _since(days, now)]
    wanted_a, wanted_t = _fold(artiste).strip(), _fold(titre).strip()
    if wanted_a:
        def by_artist(name):
            key, folded = wrapped._key(name), _fold(name).strip()
            return [p for p in plays if key and key in p["ak"] or folded in _fold(p["a"])]
        hits = by_artist(artiste)
        if not hits:                                    # la voix écorche les noms : on prend le plus proche
            close = _close(artiste, {show(k) for k in names})
            hits = by_artist(close[0]) if close else []
            if close and not hits:
                out["artistes proches"] = close         # connu, mais pas écouté sur la période
        if hits:
            out["artiste"] = show(Counter(p["ak"] for p in hits).most_common(1)[0][0])
        plays = hits
    if wanted_t:
        def by_title(name):
            key, folded = wrapped._key(name), _fold(name).strip()
            return [p for p in plays if key and key in wrapped._key(p["ti"]) or folded in _fold(p["ti"])]
        hits = by_title(titre)
        if not hits:
            close = _close(titre, {titles[p["tk"]].most_common(1)[0][0] for p in plays})
            hits = by_title(close[0]) if close else []
        plays = hits
    out["écoutes"] = len(plays)
    out["minutes"] = round(sum(p.get("listened") or 0 for p in plays) / 60)
    if not plays:
        if music:
            out["historique depuis"] = _day(music[0]["t"], now)
        return out
    tracks = Counter(p["tk"] for p in plays)
    out["morceaux les plus écoutés"] = [
        [titles[k].most_common(1)[0][0] + ("" if wanted_a else " de " + show(k.split("|")[0])), n]
        for k, n in tracks.most_common(5)]
    if not wanted_a and not wanted_t:
        out["artistes les plus écoutés"] = [[show(k), n] for k, n in Counter(p["ak"] for p in plays).most_common(5)]
        out["artistes différents"] = len({p["ak"] for p in plays})
    else:
        out["première écoute de la période"] = _day(plays[0]["t"], now)
        out["dernière écoute"] = _day(plays[-1]["t"], now)
    return out


# ── Matchs ───────────────────────────────────────────────────────────────────

def _rows():
    try:
        data = json.loads(MATCHES.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    rows = data.get("rows") if isinstance(data, dict) else None
    rows = rows.values() if isinstance(rows, dict) else rows     # rangés par identifiant de match
    return [r for r in rows or [] if isinstance(r, dict) and r.get("at")]


def _ts(iso):
    try:
        return _dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00")).timestamp()
    except (ValueError, TypeError):
        return None


def _pct(a, b):
    return round(100 * a / b) if b else None


def _tally(rows):
    """Bilan d'une liste de matchs."""
    won = sum(1 for r in rows if (r.get("rw") or 0) > (r.get("rl") or 0))
    lost = sum(1 for r in rows if (r.get("rw") or 0) < (r.get("rl") or 0))
    return {"matchs": len(rows), "victoires": won, "défaites": lost}


def matchs(jours=7, map=None, agent=None, mode="classé", now=None):
    import time
    now = now or time.time()
    days = _days(jours)
    rows = sorted((r for r in _rows() if _ts(r["at"])), key=lambda r: _ts(r["at"]))
    out = {"période": _period(days), "mode": "tous les modes" if mode == "tous" else "classé"}
    if mode != "tous":
        rows = [r for r in rows if r.get("mode") == "competitive"]
    everything = rows
    rows = [r for r in rows if _ts(r["at"]) >= _since(days, now)]
    for label, wanted in (("map", map), ("agent", agent)):
        if not str(wanted or "").strip():
            continue
        hits = [r for r in rows if _fold(wanted).strip() in _fold(r.get(label))]
        if not hits:                                    # « Havn » → Haven
            close = _close(wanted, {str(r.get(label)) for r in everything if r.get(label)})
            hits = [r for r in rows if close and r.get(label) == close[0]]
            if close and not hits:
                out[label + "s proches"] = close        # connu, mais pas joué sur la période
        if hits:
            out[label] = Counter(r.get(label) for r in hits).most_common(1)[0][0]
        rows = hits
    out.update(_tally(rows))
    if not rows:
        if everything:
            out["historique depuis"] = _day(_ts(everything[0]["at"]), now)
        return out
    k, d, a = (sum(int(r.get(x) or 0) for r in rows) for x in ("k", "d", "a"))
    out.update(kills=k, morts=d, assists=a, **{"kills par mort": round(k / d, 2) if d else None})
    head, shots = sum(int(r.get("head") or 0) for r in rows), sum(
        int(r.get(x) or 0) for r in rows for x in ("head", "body", "leg"))
    rounds = sum(int(r.get("rw") or 0) + int(r.get("rl") or 0) for r in rows)
    dmg = sum(int(r.get("dmg") or 0) for r in rows if r.get("dmg") is not None)
    out["tirs à la tête en %"] = _pct(head, shots)
    out["dégâts par manche"] = round(dmg / rounds) if rounds and dmg else None
    sides = {"atk": [0, 0], "def": [0, 0]}
    for r in rows:
        for side, pair in ((r.get("detail") or {}).get("sides") or {}).items():
            if side in sides and isinstance(pair, list) and len(pair) == 2:
                sides[side][0] += pair[0]
                sides[side][1] += pair[1]
    out["manches gagnées en attaque en %"] = _pct(*sides["atk"])
    out["manches gagnées en défense en %"] = _pct(*sides["def"])
    for label, key in (("par map", "map"), ("par agent", "agent")):
        if key not in out and len({r.get(key) for r in rows}) > 1:
            groups = Counter(r.get(key) for r in rows)
            out[label] = {name: "{victoires} V, {défaites} D".format(**_tally([r for r in rows if r.get(key) == name]))
                          for name, _ in groups.most_common(6)}
    out["derniers matchs"] = [
        {"quand": _day(_ts(r["at"]), now), "map": r.get("map"), "agent": r.get("agent"),
         "mode": MODES.get(r.get("mode"), r.get("mode")),
         "résultat": "victoire" if (r.get("rw") or 0) > (r.get("rl") or 0) else
                     "défaite" if (r.get("rw") or 0) < (r.get("rl") or 0) else "nul",
         "score": f"{r.get('rw')} à {r.get('rl')}", "kills/morts/assists": f"{r.get('k')}/{r.get('d')}/{r.get('a')}"}
        for r in rows[-4:][::-1]]
    return {key: value for key, value in out.items() if value is not None}


# ── PC ───────────────────────────────────────────────────────────────────────

def _last_log():
    """La dernière ligne du journal du PC (écrite toutes les 10 s), si pc_health ne tourne pas ici."""
    try:
        with PC_LOG.open("rb") as f:
            f.seek(max(0, PC_LOG.stat().st_size - 4096))
            lines = f.read().decode("utf-8", "replace").strip().splitlines()
        return json.loads(lines[-1])
    except (OSError, ValueError, IndexError):
        return None


def pc(now=None):
    out = {}
    try:
        import pc_health
        s = pc_health.snapshot()
    except Exception:
        s = {}
    cpu, gpu = s.get("cpu") if isinstance(s.get("cpu"), dict) else {}, s.get("gpu") if isinstance(s.get("gpu"), dict) else {}
    if cpu.get("pct") is not None:
        out["processeur en %"] = cpu.get("pct")
        out["température du processeur"] = cpu.get("temp")
        out["carte graphique en %"] = gpu.get("util")
        out["température de la carte graphique"] = gpu.get("temp")
        out["mémoire de la carte graphique en Mo"] = gpu.get("vram_used_mb")
        ram = s.get("ram") if isinstance(s.get("ram"), dict) else {}
        out["mémoire vive en %"] = ram.get("pct")
        out["programmes les plus gourmands"] = [p.get("name") for p in (s.get("procs") or [])[:3] if isinstance(p, dict)]
    else:
        last = _last_log() or {}
        if not last:
            return {"erreur": "état du PC indisponible"}
        out["relevé de"] = str(last.get("t") or "")[11:16].replace(":", " h ")
        out["processeur en %"] = last.get("cpu")
        out["température du processeur"] = last.get("cpu_temp")
        out["carte graphique en %"] = last.get("gpu")
        out["température de la carte graphique"] = last.get("gpu_temp")
        out["mémoire de la carte graphique en Mo"] = last.get("vram_mo")
        out["mémoire vive en %"] = last.get("ram")
        out["programmes les plus gourmands"] = [p[0] for p in (last.get("top") or [])[:3] if p]
        out["jeu en cours"] = last.get("jeu")
    return {key: value for key, value in out.items() if value not in (None, [], "")}


# ── Jouer ────────────────────────────────────────────────────────────────────

def jouer(quoi=None):
    import phospho_dj
    track = phospho_dj.find(str(quoi or ""))
    if not track:
        return {"erreur": "rien de tel dans ce que Hedi a déjà écouté : aucun morceau lancé"}
    phospho_dj.play(track["vid"])
    return {"lancé": f"{track['titre']} de {track['artiste']}"}


# ── Ouvrir ───────────────────────────────────────────────────────────────────

def ouvrir(appli=None):
    import phospho_ouvrir
    result = phospho_ouvrir.ouvrir(str(appli or ""), source="claude")
    return {k: v for k, v in result.items() if k in ("ouvert", "erreur", "applis possibles")}


def volume(appli=None, action=None, niveau=None):
    import phospho_volume
    try:
        niveau = None if niveau is None else max(0, min(100, int(niveau)))
    except (TypeError, ValueError):
        niveau = None
    result = phospho_volume.regler(str(appli or ""), action=action, niveau=niveau, source="claude")
    return {k: v for k, v in result.items() if k in ("appli", "volume", "muet", "erreur", "applis possibles")}


def internet(question=None):
    import phospho_internet
    import phospho_reponses
    if re.search(r"\b(meteo|quel temps)\b", phospho_reponses.words(question)):      # gratuit, et plus sûr que des sites
        import phospho_meteo
        ok, phrase = phospho_meteo.dire(question)
        return {"trouvé" if ok else "erreur": phrase}
    return phospho_internet.chercher(question)


# ── Appel ────────────────────────────────────────────────────────────────────

_RUN = {"musique": (musique, ("jours", "artiste", "titre")),
        "matchs": (matchs, ("jours", "map", "agent", "mode")),
        "jouer": (jouer, ("quoi",)),
        "ouvrir": (ouvrir, ("appli",)),
        "volume": (volume, ("appli", "action", "niveau")),
        "pc": (pc, ()),
        "internet": (internet, ("question",))}


def run(name, data):
    """Exécute un outil demandé par Claude. Renvoie toujours du JSON en texte, jamais d'exception."""
    try:
        function, allowed = _RUN[name]
    except (KeyError, TypeError):
        return json.dumps({"erreur": f"outil inconnu : {name}"}, ensure_ascii=False)
    data = data if isinstance(data, dict) else {}
    try:
        result = function(**{k: data[k] for k in allowed if data.get(k) not in (None, "")})
    except Exception as exc:
        result = {"erreur": f"{type(exc).__name__} : {str(exc)[:100]}"}
    text = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    return text if len(text) <= MAX_OUT else text[:MAX_OUT] + "…"


if __name__ == "__main__":             # essai à la main : python3 phospho_outils.py matchs '{"jours": 7}'
    import sys
    print(run(sys.argv[1] if len(sys.argv) > 1 else "matchs", json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}))
