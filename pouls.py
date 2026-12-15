"""Ton pouls pendant tes matchs de Valorant (15 décembre, demande de Hedi : « le stress du match »).

La caméra 4K lit ton pouls sur ton visage (vue_worker.py + pouls_calcul.py, atelier IA) quand le regard est allumé
(touche O) et que le réglage « pouls » de phospho_vue.json est à oui (page U, partie Yeux). En partie, la caméra
reste allumée seulement pour ça : ni regard, ni photo, ni télé, aucune image gardée.
Le worker envoie une mesure toutes les 2 s (POST /api/vue/pouls : bpm, confiance). Ce module la range dans
pouls_log.jsonl (hors git) avec le moment : en partie ou non, le match et la manche lus sur l'écran
(valorant_source._state["screen"]). Une mesure est sûre (champ « sur ») si sa confiance atteint CONF_MIN, ou si
elle suit les précédentes (15 décembre, essais de Hedi : de vraies séries régulières restaient sous le seuil) :
confiance d'au moins CONF_SUITE et les SUITE_N mesures d'avant, faites dans les SUITE_S dernières secondes, à
SUITE_ECART bpm au plus. Jamais sous MIN_SUR_BPM. Les mesures pas sûres sont gardées dans le journal mais pas comptées.

resume_match(id) : ton cœur pendant ce match, manche par manche (moyenne, plus haut), ton repos (tes mesures
hors partie des 7 derniers jours, sinon le calme du match) et la manche où il est monté le plus haut.
Servi au récap (GET /api/pouls?match=<id>, ui/valorant/recap.js : un petit cœur sous chaque manche) et aux fiches
de coaching (coach_fiches.py, section « Mon cœur »).

Console du launcher (15 décembre) : la ligne [VUE POULS hh:mm:ss] de l'encadré YEUX (launcher_console.py) donne
ton pouls lissé, et la manche en partie. Écrite seulement quand il bouge de 2 bpm ou plus, ou toutes les 15 s ;
après 30 s sans mesure sûre : « pas de mesure sûre ».

Ce n'est pas un appareil médical : une estimation, à quelques battements près.
Test : python3 -m unittest test_pouls
"""
import datetime as _dt
import json
import os
from pathlib import Path
import statistics
import threading
import time

ROOT = Path(__file__).resolve().parent
LOG = ROOT / "pouls_log.jsonl"
LOG_MAX = 5 * 1024 * 1024
BPM = (40, 200)
CONF_MIN = 0.6                  # sous ce seuil la mesure seule n'est pas sûre (pouls_calcul.frequence)
CONF_SUITE = 0.2                # ... mais elle l'est si elle suit les précédentes :
SUITE_N = 2                     # les 2 mesures d'avant
SUITE_S = 7                     # faites dans les 7 dernières secondes (une toutes les 2 s)
SUITE_ECART = 4                 # à 4 bpm au plus de celle-ci
MIN_SUR_BPM = 50                # sous 50 bpm, jamais sûre (sous les lampes rouges, les faux signaux tombaient à 42-48)
LISSE = 3                       # médiane des 3 dernières mesures sûres (un saut isolé ne compte pas)
REPOS_JOURS = 7
MIN_MATCH = 10                  # mesures sûres pour parler d'un match
MIN_MANCHE = 2
FRAIS = 10                      # s : une mesure plus vieille n'est plus « en direct »
EN_PARTIE = ("PREGAME", "INGAME")

_lock = threading.Lock()
_derniers = []                  # les dernières mesures sûres (bpm), pour lisser
_recentes = []                  # (heure, bpm) des dernières mesures assez bonnes pour former une série
_direct = {"bpm": None, "confiance": 0.0, "at": 0.0}
_console = {"bpm": None, "texte": None, "at": 0.0, "sur": 0.0}
CONSOLE_ECART = 2               # bpm : la ligne de la console change à partir de 2 bpm d'écart
CONSOLE_RAFRAICHIR = 15         # s : sinon, une ligne toutes les 15 s (l'heure montre qu'elle est fraîche)
CONSOLE_PAS_SUR = 30            # s sans mesure sûre : on le dit


def _contexte():
    """(état de Valorant, match, manche) à cet instant."""
    try:
        import valorant_source as valo
        with valo._lock:
            etat = (valo._state.get("live") or {}).get("state")
            scr = valo._state.get("screen") or {}
            return etat, scr.get("match") if etat in EN_PARTIE else None, scr.get("round") if etat == "INGAME" else None
    except Exception:
        return None, None, None


def _nombre(v, lo, hi):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    return v if v == v and lo <= v <= hi else None


def recu(body, now=None, contexte=None):
    """Une mesure du worker. Renvoie True si elle est rangée."""
    now = time.time() if now is None else now
    if not isinstance(body, dict):
        return False
    bpm = _nombre(body.get("bpm"), *BPM)
    conf = _nombre(body.get("confiance"), 0, 1)
    if bpm is None or conf is None:
        return False
    etat, match, manche = contexte if contexte is not None else _contexte()
    with _lock:
        sur = suit(bpm, conf, now)
        if sur:
            _derniers.append(bpm)
            del _derniers[:-LISSE]
            lisse = statistics.median(_derniers)
            _direct.update(bpm=round(lisse), confiance=round(conf, 2), at=now)
        else:
            lisse = None
    ligne = {"t": _dt.datetime.fromtimestamp(now).isoformat(timespec="seconds"), "ts": round(now, 1),
             "bpm": round(bpm, 1), "lisse": round(lisse, 1) if lisse is not None else None, "conf": round(conf, 3),
             "sur": sur,
             "etat": etat, "match": match, "round": manche if isinstance(manche, int) else None}
    _ecrire(ligne)
    _afficher(now, lisse, etat, manche)
    return True


def suit(bpm, conf, now):
    """Vrai si la mesure est sûre : confiance haute, ou dans une série régulière. À appeler sous _lock."""
    if conf >= CONF_SUITE:
        _recentes.append((now, bpm))
    del _recentes[:-(SUITE_N + 1)]
    if bpm < MIN_SUR_BPM:
        return False
    if conf >= CONF_MIN:
        return True
    if conf < CONF_SUITE:
        return False
    avant = [b for t, b in _recentes[:-1] if now - t <= SUITE_S]
    return len(avant) >= SUITE_N and all(abs(b - bpm) <= SUITE_ECART for b in avant[-SUITE_N:])


def _afficher(now, lisse, etat, manche):
    """La ligne [VUE POULS] de l'encadré YEUX de la console du launcher, seulement quand elle change."""
    with _lock:
        if lisse is not None:
            bpm = round(lisse)
            _console["sur"] = now
            ou = (f" · en partie, manche {manche}" if etat == "INGAME" and isinstance(manche, int)
                  else " · en partie" if etat in EN_PARTIE else "")
            texte = f"{bpm} bpm{ou}"
            proche = _console["bpm"] is not None and abs(bpm - _console["bpm"]) < CONSOLE_ECART
            if proche and texte.split(" · ")[1:] == (_console["texte"] or "").split(" · ")[1:] \
                    and now - _console["at"] < CONSOLE_RAFRAICHIR:
                return
            _console["bpm"] = bpm
        else:
            if now - _console["sur"] < CONSOLE_PAS_SUR:
                return
            texte = "pas de mesure sûre (tête qui bouge, trop sombre ?)"
            if texte == _console["texte"] and now - _console["at"] < CONSOLE_RAFRAICHIR:
                return
            _console["bpm"] = None
        _console.update(texte=texte, at=now)
    heure = time.strftime("%H:%M:%S", time.localtime(now))
    print(f"[VUE POULS {heure}] pouls : {texte}", flush=True)


def _ecrire(ligne):
    try:
        if LOG.exists() and LOG.stat().st_size > LOG_MAX:
            os.replace(LOG, LOG.with_suffix(".jsonl.1"))
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
    except OSError as exc:
        print(f"[POULS] journal pas écrit ({type(exc).__name__})", flush=True)


def lignes(chemin=None):
    """Toutes les mesures (journal courant et son .1), les plus anciennes d'abord."""
    chemin = Path(chemin) if chemin else LOG
    out = []
    for f in (chemin.with_suffix(".jsonl.1"), chemin):
        try:
            with open(f, encoding="utf-8") as fh:
                for line in fh:
                    try:
                        row = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(row, dict) and isinstance(row.get("ts"), (int, float)):
                        out.append(row)
        except OSError:
            continue
    return out


def _valeur(row):
    """Le pouls retenu d'une mesure sûre (lissé), ou None. Les lignes d'avant le 15 décembre 22 h n'ont pas
    « sur » : leur confiance seule décide."""
    sur = row.get("sur")
    if sur is None:
        sur = (row.get("conf") or 0) >= CONF_MIN
    if not sur:
        return None
    v = row.get("lisse") if row.get("lisse") is not None else row.get("bpm")
    return v if isinstance(v, (int, float)) else None


def repos(rows, avant):
    """Ton pouls au calme : la médiane de tes mesures hors partie des 7 jours avant `avant`, ou None."""
    vals = [_valeur(r) for r in rows if r.get("etat") not in EN_PARTIE and avant - REPOS_JOURS * 86400 <= r["ts"] < avant]
    vals = [v for v in vals if v is not None]
    return round(statistics.median(vals)) if len(vals) >= MIN_MATCH else None


def resume_match(match_id, rows=None):
    """Ton cœur pendant ce match, ou None s'il n'y a pas assez de mesures sûres."""
    if not match_id:
        return None
    rows = lignes() if rows is None else rows
    du_match = [r for r in rows if r.get("match") == match_id and _valeur(r) is not None]
    if len(du_match) < MIN_MATCH:
        return None
    vals = [_valeur(r) for r in du_match]
    par_manche = {}
    for r in du_match:
        if isinstance(r.get("round"), int):
            par_manche.setdefault(r["round"], []).append(_valeur(r))
    manches = {n: {"moy": round(statistics.mean(v)), "max": round(max(v)), "n": len(v)}
               for n, v in sorted(par_manche.items()) if len(v) >= MIN_MANCHE}
    base = repos(rows, du_match[0]["ts"])
    source = "jours"
    if base is None:                                          # pas de mesure au calme : le calme du match
        base = round(sorted(vals)[max(0, len(vals) // 10)])
        source = "match"
    pic = max(manches.items(), key=lambda kv: kv[1]["max"]) if manches else None
    return {"match": match_id, "mesures": len(vals), "moy": round(statistics.mean(vals)), "max": round(max(vals)),
            "repos": base, "repos_de": source, "manches": manches,
            "pic": {"manche": pic[0], "bpm": pic[1]["max"]} if pic else None}


def direct(now=None):
    """La dernière mesure sûre si elle a moins de 10 s : {"bpm", "confiance"}, sinon None."""
    now = time.time() if now is None else now
    with _lock:
        if _direct["bpm"] is None or now - _direct["at"] > FRAIS:
            return None
        return {"bpm": _direct["bpm"], "confiance": _direct["confiance"]}
