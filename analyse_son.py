"""Analyse de la structure sonore des morceaux de Hedi : temps, mesures, tonalité, parties, drops, batterie.

Qui fait quoi :
1. Ici (environnement principal) : quels morceaux analyser, le travail donné à l'atelier IA (même bail de 30 s
   que le karaoké), le rangement dans `analyses/`, et le profil de Hedi (ce qu'il écoute, en moyenne).
2. `align_worker.py` (atelier IA) : télécharge le morceau entier (yt-dlp), puis `analyse_calcul.py` le sépare
   (demucs) et l'analyse (librosa). L'atelier écrit lui-même le fichier d'analyse à l'endroit donné.

Règles :
- Toute la bibliothèque (15 décembre) : d'abord les morceaux des extraits (top 10 de la semaine, 60 plus écoutés,
  20 oubliés), puis tout le reste, du plus au moins écouté (`extraits.morceaux_voulus(tous=True)`).
  Il faut la durée du morceau : sans elle, il attend la prochaine écoute.
- Seulement quand le PC n'est pas utilisé depuis 15 min (demucs est lourd), jamais en partie.
- Un échec n'est pas retenté avant 7 jours. Une analyse d'une ancienne version (`analyse_calcul.VERSION`) est refaite.
- Les heures d'une analyse sont celles de la version YouTube analysée (`source`).

Plus tard : les LED et la danse de Phospho calées sur ces analyses (temps, parties, drops connus d'avance).

Données (hors git) : `analyses/` (un .json par morceau et `index.json`).
Essai : python3 analyse_son.py (l'état et ton profil), python3 analyse_son.py --morceau "nom"
Test : python3 -m unittest test_analyse_son
"""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import threading
import time
import uuid

ROOT = Path(__file__).resolve().parent
DIR = ROOT / "analyses"
INDEX = DIR / "index.json"

RETRY = 7 * 86400       # un échec attend une semaine
BAIL = 30.0             # s : le travail est rendu si l'atelier ne donne plus de nouvelles
CACHE_S = 600.0         # s : la liste des morceaux voulus est recalculée au plus toutes les 10 min
REPOS_S = 900           # s sans clavier ni souris avant d'analyser (15 min, choix de Hedi)

_lock = threading.Lock()
_active = None
_liste = {"at": None, "morceaux": []}
_status = {"etat": "en attente"}


def version():
    import analyse_calcul
    return analyse_calcul.VERSION


# ── L'index ─────────────────────────────────────────────────────────────────

def lire_index():
    try:
        data = json.loads(INDEX.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("morceaux", {})
    data.setdefault("echecs", {})
    return data


def ecrire_index(data):
    DIR.mkdir(exist_ok=True)
    tmp = INDEX.with_name("index.json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, INDEX)


def nom_fichier(cle):
    return hashlib.sha1(cle.encode("utf-8")).hexdigest()[:12] + ".json"


# ── Les morceaux à analyser ─────────────────────────────────────────────────

def _voulus():
    import extraits
    now = time.monotonic()
    if _liste["at"] is None or now - _liste["at"] > CACHE_S:
        _liste["morceaux"] = extraits.morceaux_voulus(tous=True)
        _liste["at"] = now
    return _liste["morceaux"]


def a_faire(voulus, index, v, now=None):
    """Les morceaux voulus sans analyse à jour, sans échec de moins de 7 jours."""
    now = time.time() if now is None else now
    out = []
    for m in voulus:
        fait = index["morceaux"].get(m["cle"])
        if fait and int(fait.get("version") or 0) >= v and (DIR / fait.get("fichier", "")).is_file():
            continue
        echec = index["echecs"].get(m["cle"])
        if echec and now - float(echec.get("at") or 0) < RETRY:
            continue
        out.append(m)
    return out


# ── Le travail de l'atelier IA (même principe que extraits.py) ──────────────

def _en_partie():
    import karaoke_align
    return karaoke_align.in_game()


def _repos():
    """Secondes sans clavier ni souris (None si on ne sait pas)."""
    from windows_input import user_idle
    return user_idle()


def job():
    """Le prochain morceau à analyser, ou None. Appelé par align_worker toutes les 2 s environ."""
    global _active
    with _lock:
        if _en_partie():
            _active = None
            _status.update(etat="pause en partie")
            return None
        if _active and time.monotonic() < _active["until"]:
            return None
        _active = None
        index = lire_index()
        restants = a_faire(_voulus(), index, version())
        _status["a_faire"] = len(restants)
        if not restants:
            _status.update(etat="tout est analysé")
            return None
        repos = _repos()
        if repos is not None and repos < REPOS_S:
            _status.update(etat="en pause (PC utilisé)")
            return None
        m = restants[0]
        DIR.mkdir(exist_ok=True)
        _active = {**m, "id": uuid.uuid4().hex, "kind": "analyse",
                   "sortie": str(DIR / nom_fichier(m["cle"])), "until": time.monotonic() + BAIL}
        _status.update(etat="analyse", titre=f"{m['artist']} - {m['title']}")
        travail = {k: _active[k] for k in ("id", "kind", "artist", "title", "duration", "sortie")}
        if m["vid"]:
            travail["video_id"] = m["vid"]
        return travail


def heartbeat(token):
    global _active
    with _lock:
        if not _active or _active["id"] != token:
            return False
        if _en_partie():
            _active = None
            _status.update(etat="pause en partie")
            return False
        _active["until"] = time.monotonic() + BAIL
        return True


def fichier_valide(path):
    """Une analyse lisible et complète (l'atelier écrit d'abord un .part, puis le renomme)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return (isinstance(data, dict) and float(data.get("duree") or 0) > 0
            and isinstance(data.get("temps"), list) and isinstance(data.get("parties"), list))


def finish(body):
    """Résultat de l'atelier : {"id", "source", "duree"} ou {"id", "error"}."""
    global _active
    with _lock:
        if not _active or _active["id"] != body.get("id"):
            return False
        travail, _active = _active, None
        index = lire_index()
        sortie = Path(travail["sortie"])
        _status.pop("titre", None)
        try:
            if body.get("error"):
                raise ValueError(str(body["error"])[:240])
            if not fichier_valide(sortie):
                raise ValueError("Fichier absent ou abîmé")
            data = json.loads(sortie.read_text(encoding="utf-8"))
            index["morceaux"][travail["cle"]] = {
                "fichier": sortie.name, "version": int(data.get("version") or 0), "date": time.time(),
                "artist": travail["artist"], "title": travail["title"], "source": body.get("source"),
                "tempo": data.get("tempo"), "tonalite": data.get("tonalite")}
            index["echecs"].pop(travail["cle"], None)
            _status.update(etat="analyse terminée")
            print(f"[Analyse] {travail['artist']} - {travail['title']} : {data.get('tempo')} BPM, "
                  f"{data.get('tonalite')}, {len(data.get('parties') or [])} parties", flush=True)
        except (ValueError, TypeError) as exc:
            try:
                sortie.unlink()
            except OSError:
                pass
            index["echecs"][travail["cle"]] = {"at": time.time(), "raison": str(exc)[:240]}
            print(f"[Analyse] Échec {travail['artist']} - {travail['title']} : {exc}", flush=True)
            _status.update(etat="échec : " + str(exc)[:120])
        ecrire_index(index)
        return True


# ── Pour les autres modules ─────────────────────────────────────────────────

def lire(cle):
    """L'analyse d'un morceau (clé wrapped « artiste|titre »), ou None."""
    m = lire_index()["morceaux"].get(cle)
    if not m:
        return None
    try:
        return json.loads((DIR / m["fichier"]).read_text(encoding="utf-8"))
    except (OSError, ValueError, KeyError):
        return None


def status():
    index = lire_index()
    with _lock:
        out = {"prets": sum(1 for m in index["morceaux"].values() if (DIR / m.get("fichier", "")).is_file()),
               "echecs": len(index["echecs"]), "a_faire": _status.get("a_faire"), "etat": _status["etat"],
               "en_cours": bool(_active and time.monotonic() < _active["until"])}
        if out["en_cours"] and _status.get("titre"):
            out["titre"] = _status["titre"]
        return out


# ── Le profil de Hedi ───────────────────────────────────────────────────────

TEMPO_TRANCHES = [(0, 80, "lent (moins de 80)"), (80, 100, "posé (80-100)"), (100, 120, "moyen (100-120)"),
                  (120, 140, "rapide (120-140)"), (140, 999, "très rapide (140 et plus)")]


def _ecoutes():
    """Nombre d'écoutes de chaque morceau (clé wrapped)."""
    import wrapped
    return Counter(r["tk"] for r in wrapped._prepare(wrapped.load_history()))


def profil(analyses, ecoutes):
    """Le profil sonore, pondéré par le nombre d'écoutes. analyses : {cle: analyse}. Renvoie un dict."""
    poids = {c: max(1, ecoutes.get(c, 0)) for c in analyses}
    total = sum(poids.values())
    if not total:
        return {"morceaux": 0}

    def moyenne(f):
        vals = [(f(a), poids[c]) for c, a in analyses.items() if f(a) is not None]
        n = sum(p for _, p in vals)
        return sum(v * p for v, p in vals) / n if n else None

    tranches = Counter()
    for c, a in analyses.items():
        for lo, hi, nom in TEMPO_TRANCHES:
            if lo <= float(a.get("tempo") or 0) < hi:
                tranches[nom] += poids[c]
    tonalites = Counter()
    for c, a in analyses.items():
        tonalites[a.get("tonalite")] += poids[c]
    noms_parties = Counter()
    for c, a in analyses.items():
        for p in a.get("parties") or []:
            noms_parties[p.get("nom")] += 1
    mineur = sum(poids[c] for c, a in analyses.items() if a.get("mode") == "mineur")
    avec_drop = sum(poids[c] for c, a in analyses.items() if a.get("drops"))
    voix = moyenne(lambda a: (a.get("son") or {}).get("part", {}).get("vocals"))
    return {
        "morceaux": len(analyses), "ecoutes": total,
        "tempo_moyen": round(moyenne(lambda a: a.get("tempo")) or 0, 1),
        "tempos": {nom: round(100 * tranches[nom] / total) for _, _, nom in TEMPO_TRANCHES},
        "mineur_pct": round(100 * mineur / total),
        "tonalites": [t for t, _ in tonalites.most_common(3)],
        "drop_pct": round(100 * avec_drop / total),
        "energie": round(moyenne(lambda a: sum(a.get("energie") or [0]) / max(1, len(a.get("energie") or []))) or 0, 2),
        "basses": round(moyenne(lambda a: (a.get("son") or {}).get("basses")) or 0, 3),
        "brillance_hz": round(moyenne(lambda a: (a.get("son") or {}).get("brillance_hz")) or 0),
        "dynamique_db": round(moyenne(lambda a: (a.get("son") or {}).get("dynamique_db")) or 0, 1),
        "voix": round(voix, 3) if voix is not None else None,
        "densite": round(moyenne(lambda a: a.get("densite")) or 0, 2),
    }


def texte_profil(p):
    if not p.get("morceaux"):
        return "Pas encore d'analyse."
    lignes = [f"{p['morceaux']} morceaux analysés, comptés selon tes écoutes ({p['ecoutes']} écoutes).",
              f"1. Tempo : {p['tempo_moyen']:.0f} BPM en moyenne."]
    for nom, pct in p["tempos"].items():
        if pct:
            lignes.append(f"   - {nom} : {pct} %")
    lignes += [f"2. Mineur : {p['mineur_pct']} % (le reste en majeur). Tonalités les plus fréquentes : "
               + ", ".join(t for t in p["tonalites"] if t) + ".",
               f"3. Morceaux avec au moins un drop : {p['drop_pct']} %.",
               f"4. Énergie moyenne : {p['energie']} sur 1. Dynamique : {p['dynamique_db']} dB "
               "(petit chiffre = son compressé, fort tout le temps).",
               f"5. Basses : {round(100 * p['basses'])} % de l'énergie sous 150 Hz. Brillance : {p['brillance_hz']} Hz.",
               f"6. Batterie : {p['densite']} coups de kick ou caisse claire par seconde."]
    if p.get("voix") is not None:
        lignes.append(f"7. Voix : {round(100 * p['voix'])} % de l'énergie du morceau.")
    return "\n".join(lignes)


def _toutes():
    index = lire_index()
    out = {}
    for cle in index["morceaux"]:
        a = lire(cle)
        if a:
            out[cle] = a
    return out


if __name__ == "__main__":
    import argparse
    import sys
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    parser = argparse.ArgumentParser(description="État des analyses et profil sonore")
    parser.add_argument("--morceau", help="une partie du titre ou de l'artiste")
    args = parser.parse_args()
    if args.morceau:
        import analyse_calcul
        cherche = args.morceau.casefold()
        index = lire_index()
        trouves = [c for c, m in index["morceaux"].items()
                   if cherche in c.casefold() or cherche in f"{m['artist']} {m['title']}".casefold()]
        if not trouves:
            raise SystemExit("Aucune analyse pour ce morceau.")
        for cle in trouves[:3]:
            m = index["morceaux"][cle]
            print(f"== {m['artist']} - {m['title']} (version YouTube {m.get('source')})")
            print(analyse_calcul.resume(lire(cle)))
    else:
        index = lire_index()
        print(f"Analyses prêtes : {len(index['morceaux'])} · échecs : {len(index['echecs'])}")
        import analyse_calcul
        print(f"Reste à analyser : {len(a_faire(_voulus(), index, analyse_calcul.VERSION))} morceaux")
        print(texte_profil(profil(_toutes(), _ecoutes())))
