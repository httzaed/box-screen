"""La météo (17 décembre) : « quel temps fait-il ? », « il pleut demain à Lyon ? », sans IA, sans clé, gratuit.

Les chiffres viennent d'Open-Meteo (open-meteo.com, licence CC BY 4.0). Seul le nom de la ville part sur internet.
La dernière ville demandée est gardée (phospho_meteo.json, hors git) : « quel temps fait-il ? » suffit ensuite.
Question « meteo » de phospho_reponses.toml. Essai : python3 phospho_meteo.py "quel temps demain à Villejuif ?"
Test : python3 -m unittest test_phospho_missions
"""
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

FILE = Path(__file__).with_name("phospho_meteo.json")
VILLES = "https://geocoding-api.open-meteo.com/v1/search?"
PREVISIONS = "https://api.open-meteo.com/v1/forecast?"
FRAIS = 10 * 60               # s : la même réponse resservie
DELAI = 8
JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
VILLE = re.compile(r"\b(?:à|a|sur|pour|de|vers)\s+((?:(?:La|Le|Les|L['’])\s*)?[A-ZÀ-ÖØ-Þ][\w'’-]*(?:[ -](?:sur|sous|en|de|du|la|le|les|"
                   r"[A-ZÀ-ÖØ-Þ][\w'’-]*))*)")
PAS_VILLE = {"phospho", "midi", "minuit", "hedi"}
CIEL = {0: "un ciel dégagé", 1: "un ciel presque dégagé", 2: "quelques nuages", 3: "un ciel couvert", 45: "du brouillard",
        48: "du brouillard givrant", 51: "un peu de bruine", 53: "de la bruine", 55: "beaucoup de bruine",
        56: "de la bruine verglaçante", 57: "de la bruine verglaçante", 61: "un peu de pluie", 63: "de la pluie",
        65: "beaucoup de pluie", 66: "de la pluie verglaçante", 67: "de la pluie verglaçante", 71: "un peu de neige",
        73: "de la neige", 75: "beaucoup de neige", 77: "des grains de neige", 80: "quelques averses", 81: "des averses",
        82: "de grosses averses", 85: "des averses de neige", 86: "de grosses averses de neige", 95: "de l'orage",
        96: "de l'orage et de la grêle", 99: "de l'orage et de la grêle"}
_cache = {}


def _lire():
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _json(adresse, **champs):
    with urllib.request.urlopen(adresse + urllib.parse.urlencode(champs), timeout=DELAI) as rep:
        return json.load(rep)


def ville_dite(text):
    """La ville citée dans la phrase (avec sa majuscule), ou None."""
    for m in VILLE.finditer(str(text)):
        nom = re.sub(r"[ -](?:sur|sous|en|de|du|la|le|les)$", "", m.group(1)).strip(" '’-")
        if nom.lower() not in PAS_VILLE and nom.lower() not in JOURS:
            return nom
    return None


def jours_voulus(w, now):
    """(décalages en jours, comment le dire) pour cette phrase."""
    auj = time.localtime(now).tm_wday
    if "apres demain" in w:
        return [2], "Après-demain"
    if "demain" in w:
        return [1], "Demain"
    if re.search(r"\bweek ?end\b", w):
        samedi = (5 - auj) % 7
        return ([0] if auj == 6 else [samedi, samedi + 1]), "Ce week-end"
    for i, jour in enumerate(JOURS):
        if re.search(rf"\b{jour}\b", w):
            return [(i - auj) % 7], jour.capitalize()
    return [0], "Aujourd'hui"


def _lieu(nom):
    for lieu in _json(VILLES, name=nom, count=1, language="fr", format="json").get("results") or []:
        return {"nom": lieu["name"], "lat": lieu["latitude"], "lon": lieu["longitude"]}
    return None


def _previsions(lieu, now):
    cle = (round(lieu["lat"], 2), round(lieu["lon"], 2))
    if cle in _cache and now - _cache[cle][0] < FRAIS:
        return _cache[cle][1]
    data = _json(PREVISIONS, latitude=lieu["lat"], longitude=lieu["lon"], timezone="auto", forecast_days=9,
                 current="temperature_2m,apparent_temperature,weather_code",
                 daily="weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max")
    _cache[cle] = (now, data)
    return data


def _degres(v):
    n = round(v)
    return f"moins {-n}" if n < 0 else str(n)


def phrase(lieu, data, decalages, quand):
    """Ce qu'il dit. La pluie d'abord si elle est probable."""
    d, out = data["daily"], []
    if decalages == [0]:
        c = data["current"]
        t, r = round(c["temperature_2m"]), round(c["apparent_temperature"])
        out.append(f"À {lieu['nom']}, il fait {_degres(t)} degrés" + (f", ressenti {_degres(r)}" if abs(t - r) >= 2 else "")
                   + f", avec {CIEL.get(c['weather_code'], 'un temps variable')}.")
    for i in decalages:
        nom = JOURS[time.strptime(d["time"][i], "%Y-%m-%d").tm_wday].capitalize() if len(decalages) > 1 else quand
        tete = nom if decalages == [0] or len(out) else f"{nom} à {lieu['nom']}"
        ciel = "" if decalages == [0] else f" {CIEL.get(d['weather_code'][i], 'un temps variable')},"
        pluie = d["precipitation_probability_max"][i]
        out.append(f"{tete} :{ciel} entre {_degres(d['temperature_2m_min'][i])} et {_degres(d['temperature_2m_max'][i])} degrés"
                   + (f", {round(pluie)} % de risque de pluie." if pluie is not None else "."))
    return " ".join(out)


def dire(text, now=None):
    """(vrai, la météo) ou (faux, pourquoi pas)."""
    import phospho_reponses
    now = time.time() if now is None else now
    nom, memoire = ville_dite(text), _lire()
    try:
        if nom:
            lieu = _lieu(nom)
            if not lieu:
                return False, f"Je ne trouve pas {nom}, Hedi."
            tmp = FILE.with_name(FILE.name + ".tmp")
            tmp.write_text(json.dumps(lieu, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, FILE)
        elif "lat" in memoire:
            lieu = memoire
        else:
            return False, "C'est pour quelle ville, Hedi ? Dis par exemple « quel temps à Villejuif »."
        decalages, quand = jours_voulus(phospho_reponses.words(text), now)
        return True, phrase(lieu, _previsions(lieu, now), decalages, quand)
    except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
        print(f"[METEO] {type(exc).__name__}: {exc}", flush=True)
        return False, "La météo ne répond pas, Hedi. Réessaie dans un instant."


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(dire(" ".join(sys.argv[1:]) or "quel temps fait-il ?")[1])
