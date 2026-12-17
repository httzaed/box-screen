"""Le résultat du match à voix haute (14 décembre, demande de Hedi).

À la fin de chaque match de Valorant, compétitive comprise, quand l'écran de récap s'ouvre dans les menus,
Phospho dit une phrase courte, dans sa bulle et à voix haute, avec le ton qui va (voix Kyutai) :
  - victoire : excité ; trois victoires de suite ou plus : encore plus ;
  - défaite : calme ; trois défaites de suite ou plus : agacé ;
  - égalité : calme ;
  - en compétitive, les RR du match à la fin de la phrase (il attend qu'ils arrivent, 40 s au plus),
    et la montée de rang (excité) ou la descente (calme).
Jamais pendant une partie : si la suivante est déjà lancée (sélection des agents), il se tait.
Pas pour le Deathmatch ni le Team Deathmatch (pas de vraie victoire d'équipe).

Sans IA : les phrases sont dans phospho_match.toml (relu s'il change). Le récap vient de valorant_source
(_state["recap"], lu chez Riot moins de 15 s après la fin, sinon chez HenrikDev). Un fil regarde toutes les 2 s
(start(), lancé par control_server.start). Un match n'est dit qu'une fois, même après un redémarrage
(phospho_match.json, hors git), et seulement s'il a fini il y a moins de 15 min.
Essai : python3 phospho_match.py (la phrase du dernier match, sans la dire). Test : python3 -m unittest test_phospho_match
"""
from datetime import datetime
import json
from pathlib import Path
import random
import threading
import time
import tomllib

ROOT = Path(__file__).resolve().parent
PHRASES = ROOT / "phospho_match.toml"
FILE = ROOT / "phospho_match.json"

TOUR = 2                      # secondes entre deux coups d'œil au récap
ATTENTE_RR = 40               # en compétitive : on attend les RR au plus 40 s après le récap
FRAIS = 15 * 60               # un match fini depuis plus longtemps n'est pas dit
SERIE = 3                     # trois de suite : la phrase de la série
SANS = {"deathmatch", "team deathmatch"}
EN_PARTIE = ("PREGAME", "INGAME")
HUMEURS = {"victoire": ("excite", "content"), "victoire_serie": ("excite", "content"),
           "defaite": ("calme", "fatigue"), "defaite_serie": ("agace", "fatigue"), "egalite": ("calme", None),
           "promu": ("excite", "content"), "retrograde": ("calme", "fatigue")}

_started = False
_phrases = {"mtime": None, "data": {}}


# ── Phrases ─────────────────────────────────────────────────────────────────

def phrases():
    try:
        mtime = PHRASES.stat().st_mtime_ns
    except OSError:
        return _phrases["data"]
    if mtime != _phrases["mtime"]:
        try:
            _phrases["data"] = tomllib.loads(PHRASES.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError) as exc:
            print(f"[MATCH] {PHRASES.name} illisible : {exc}", flush=True)
        _phrases["mtime"] = mtime
    return _phrases["data"]


def dire(cas, rng=random, **valeurs):
    choix = phrases().get(cas) or [""]
    texte = rng.choice(choix if isinstance(choix, list) else [choix])
    try:
        return texte.format(**valeurs)
    except (KeyError, IndexError, ValueError):
        return texte


# ── Ce qu'il dit (fonctions pures, testées) ─────────────────────────────────

def fin_du_match(recap):
    """Heure de fin du match (secondes), ou None si on ne sait pas."""
    try:
        debut = datetime.fromisoformat(str(recap.get("started_at")).replace("Z", "+00:00")).timestamp()
    except (TypeError, ValueError):
        return None
    return debut + (recap.get("duration_s") or 0)


def serie(matches, match_id, result):
    """Combien de matchs de suite avec ce résultat, celui-ci compris (Deathmatch sauté)."""
    rows = [m for m in matches or [] if str(m.get("mode") or "").lower() not in SANS]
    if not rows or rows[0].get("match_id") != match_id:
        rows = [{"match_id": match_id, "result": result}] + [m for m in rows if m.get("match_id") != match_id]
    n = 0
    for m in rows:
        if m.get("result") != result:
            break
        n += 1
    return n


def competitive(recap):
    return str(recap.get("mode") or "").lower() in ("compétition", "competition", "competitive")


def phrase(recap, matches, rng=random):
    """(texte, humeur de la voix, visage) pour ce récap, ou None (pas de résultat, Deathmatch...)."""
    result = recap.get("result")
    if result not in ("win", "loss", "draw") or str(recap.get("mode") or "").lower() in SANS:
        return None
    me = recap.get("me") or {}
    rw, rl = recap.get("rounds_won"), recap.get("rounds_lost")
    v = {"score": f"{rw} à {rl}" if None not in (rw, rl) else "", "map": recap.get("map") or "",
         "kills": me.get("kills") if me.get("kills") is not None else "", "morts": me.get("deaths") or 0,
         "agent": recap.get("agent") or ""}
    n = serie(matches, recap.get("match_id"), result)
    v["n"] = n
    cas = {"win": "victoire", "loss": "defaite", "draw": "egalite"}[result]
    if result != "draw" and n >= SERIE:
        cas += "_serie"
    texte = dire(cas, rng, **v)
    humeur, visage = HUMEURS[cas]
    rr = recap.get("rr") or {}
    if competitive(recap) and isinstance(rr.get("earned"), int):
        suite = "rr_gagne" if rr["earned"] >= 0 else "rr_perdu"
        texte += " " + dire(suite, rng, rr=abs(rr["earned"]))
        if rr.get("move") in ("up", "down") and rr.get("tier"):
            cas_rang = "promu" if rr["move"] == "up" else "retrograde"
            texte += " " + dire(cas_rang, rng, rang=rr["tier"])
            humeur, visage = HUMEURS[cas_rang]
    return " ".join(texte.split()), humeur, visage


# ── En fond ─────────────────────────────────────────────────────────────────

def lire():
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def ecrire(data):
    try:
        tmp = FILE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(FILE)
    except OSError:
        pass


class Guetteur:
    """Regarde le récap ; quand un nouveau match arrive (et ses RR en compétitive), renvoie ce qu'il faut dire."""

    def __init__(self, dit=None):
        self.dit = dit                     # dernier match dit (ou vu au démarrage)
        self.attend = None                 # (match_id, depuis) : on attend les RR

    def voir(self, recap, matches, etat_live, now, rng=random):
        """(texte, humeur, visage) à dire maintenant, ou None."""
        mid = (recap or {}).get("match_id")
        if not mid or mid == self.dit:
            return None
        fin = fin_du_match(recap)
        if fin is not None and now - fin > FRAIS:
            self.dit, self.attend = mid, None   # vieux match (cache relu au démarrage) : jamais dit
            return None
        if etat_live in EN_PARTIE:
            if self.attend and self.attend[0] == mid:
                self.dit, self.attend = mid, None   # la partie suivante a commencé : trop tard
            return None
        if not self.attend or self.attend[0] != mid:
            self.attend = (mid, now)
        rr = (recap.get("rr") or {}).get("earned")
        if competitive(recap) and not isinstance(rr, int) and now - self.attend[1] < ATTENTE_RR:
            return None
        self.dit, self.attend = mid, None
        return phrase(recap, matches, rng)


def _skip(recap):
    """Skip ajoute parfois son mot, quand Phospho a fini (skip_voix.py)."""
    quoi = {"win": "gagner", "loss": "perdre"}.get((recap or {}).get("result"))
    if not quoi:
        return
    try:
        import skip_voix
        skip_voix.reagir(f"Hedi vient de {quoi} un match de Valorant. Skip réagit.")
    except Exception as exc:
        print(f"[Skip] {type(exc).__name__}: {exc}", flush=True)


def _dire(texte, humeur, visage):
    print(f"[MATCH] {texte}", flush=True)
    try:
        import phospho_memory
        phospho_memory.speak(texte, visage, label="Match")
    except Exception:
        pass
    try:
        import phospho_voice
        phospho_voice.announce(texte, humeur=humeur)
    except Exception:
        pass


def _lire_valorant():
    import copy
    import valorant_source as valo
    with valo._lock:
        return (copy.deepcopy(valo._state.get("recap")), copy.deepcopy(valo._state.get("matches") or []),
                (valo._state.get("live") or {}).get("state"))


def _boucle():
    data = lire()
    g = Guetteur(data.get("dit"))
    while True:
        time.sleep(TOUR)
        try:
            recap, matches, live = _lire_valorant()
            avant = g.dit
            dit = g.voir(recap, matches, live, time.time())
            if g.dit != avant:
                ecrire({"dit": g.dit})
            if dit:
                _dire(*dit)
                _skip(recap)
        except Exception as exc:                   # jamais d'arrêt de la boucle
            print(f"[MATCH] {type(exc).__name__}: {exc}", flush=True)
            time.sleep(30)


def start():
    """Lance le guetteur (une fois). Appelé au démarrage du serveur (control_server.start)."""
    global _started
    if _started:
        return
    _started = True
    threading.Thread(target=_boucle, name="phospho-match", daemon=True).start()


if __name__ == "__main__":
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cache = ROOT / "valorant_cache.json"
    try:
        etat = json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        etat = {}
    recap = etat.get("recap")
    if not recap:
        print("Pas de récap en mémoire (valorant_cache.json).")
    else:
        print(phrase(recap, etat.get("matches") or []) or "Rien à dire pour ce match (Deathmatch, pas de résultat).")
