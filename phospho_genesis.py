"""Client local en lecture seule. Aucune dépendance au dépôt Genesis."""
import http.client
import json
import os
import re
import threading
import unicodedata
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from pathlib import Path
from urllib.parse import urlencode

FILE = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Phospho" / "genesis.json"
POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix="genesis")
LOCK = threading.Lock()
UNAVAILABLE = "Genesis indisponible."


def words(text):
    plain = unicodedata.normalize("NFD", text.casefold())
    return " ".join(re.findall("[a-z0-9]+", "".join(c for c in plain if not unicodedata.combining(c))))


def matches(text):
    return bool(re.search(r"\bgenesis\b", words(text)))


def get(resource, **params):
    port = int(os.environ.get("GENESIS_PORT", "8400"))
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=0.45)
    try:
        path = "/v1/" + resource + ("?" + urlencode(params) if params else "")
        connection.request("GET", path)
        response = connection.getresponse()
        if response.status == 404:
            raise LookupError
        if response.status != 200:
            raise OSError("Service indisponible")
        return json.loads(response.read(256 * 1024))
    finally:
        connection.close()


def load():
    if not FILE.exists():
        return {}
    return json.loads(FILE.read_text(encoding="utf-8"))


def commit(change):
    if not change:
        return
    key, changes = change
    with LOCK:
        data = load()
        entry = data.setdefault(key, {})
        if "day" in changes and entry.get("day", -1) > changes["day"]:
            return
        entry.update(changes)
        FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        tmp.replace(FILE)


def identity(response):
    return response["world_id"] + "/" + response["branch_id"]


def describe(p, day):
    start = f"Jour {day}. {p['name']}, numéro {p['id']}, village {p['village_id']}. "
    if p["death"]:
        return start + f"Décès au jour {p['death']}, à {p['age']} ans."
    return start + (f"{p['age']} ans, santé {p['health']} sur 100, "
                    f"{p['hunger']} jours de faim cumulés et {len(p['children'])} enfants enregistrés.")


def spoken_numbers(q):
    # Nombres usuels transcrits en toutes lettres par la reconnaissance vocale.
    units = "zero un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize".split()
    def fr(n):
        if n < 17:
            return units[n]
        if n < 20:
            return "dix " + units[n-10]
        if n < 100:
            tens = min(n//10, 6) if n < 80 else 8
            prefix = {2:"vingt",3:"trente",4:"quarante",5:"cinquante",6:"soixante",8:"quatre vingt"}[tens]
            r = n - 10*tens
            return prefix + ((" et " if r in (1,11) and tens!=8 else " ")+fr(r) if r else "")
        return ("cent" if n<200 else units[n//100]+" cent") + (" "+fr(n%100) if n%100 else "")
    match = re.search(r"\b(?:numero|habitant|jour|don) ([a-z ]+)",q)
    if not match:
        return q
    values = {fr(i):str(i) for i in range(1,1000)}
    values["quatre vingts"] = "80"
    tail = q[match.start(1):]
    for size in range(min(9,len(tail.split())),0,-1):
        phrase = " ".join(tail.split()[:size])
        if phrase in values:
            return q[:match.start(1)] + values[phrase] + tail[len(phrase):]
    return q


def consult(text):
    q = re.sub(r"\bgenesis\b", " ", words(text)).strip()
    q = spoken_numbers(" ".join(q.split()))
    world = get("world")
    key = identity(world)
    with LOCK:
        saved = load().get(key, {})
    status = world["data"]

    def fetch(resource, **params):
        response = get(resource, **params)
        if identity(response) != key:
            raise OSError("Monde différent")
        return response

    if re.search(r"\b(bilan|nuit|nouveautes|depuis|passe|changements)\b", q) and "demande" not in q:
        first = "day" not in saved or saved["day"] > world["day"] or saved.get("after", 0) > (status["last_event_id"] or 0)
        start = 0 if first else saved["after"]
        report = fetch("events", after_id=start, limit=1)
        day = report["day"]
        data = report["data"]
        counts = data["counts"]
        prefix = "Premier bilan depuis le début" if first else f"Depuis le dernier bilan du jour {saved['day']}"
        result = (f"{prefix}, au jour {day}, {counts.get('naissance',0)} naissances, "
                  f"{counts.get('décès',0)} décès, {counts.get('foyer',0)} nouveaux foyers "
                  f"et {counts.get('don',0)} dons.")
        if not first and not counts:
            result = f"Aucun nouvel événement enregistré entre le jour {saved['day']} et le jour {day}."
        if saved.get("follow"):
            p = fetch("people/" + str(saved["follow"]))
            result += " Suivi. " + describe(p["data"], p["day"])
        return result, (key, {"day":day, "after":data["through_id"]})

    if re.search(r"\b(arrete|stop|annule)\b.*\bsuivi\b",q):
        return "Suivi de Genesis arrêté.", (key, {"follow":None})
    village = re.search(r"\b(?:village|rive) (?:numero )?(1|2|un|deux|ouest|est)\b",q)
    if village and not re.search(r"\b(habitant|demande|parle)\b", q):
        i = 1 if village[1] in ("1","un","ouest") else 2
        response = fetch(f"villages/{i}")
        v = response["data"]
        rule = "dès le premier manque" if v["granary_rule"] == "besoin" else "en cas de santé critique"
        return (f"Au jour {response['day']}, village {i}, {v['population']} habitants, "
                f"{v['rations']:.2f} rations au grenier, {v['hungry_today']} personnes ont eu faim. "
                f"Le grenier intervient {rule}."), None

    talk = re.search(r"\b(?:demande|parle) (?:a |au |l )*(?:(?:habitant |numero |n |no )*)([a-z]+|\d+)\b(.*)",q)
    q = re.sub(r"\best (?:elle |il )?devenu(e?) ", r"devenu\1 ", q)
    q = re.sub(r"\b(?:devient|devenu|devenue) (?:quoi )?", "trouve ", q)
    target = re.search(r"\b(?:habitant|numero|n|no|suis|suivre|trouve|cherche|devenue?|va|est|sur|de) (?:l |le |la |habitant |numero |n |no )*([a-z]+|\d+)\b",q)
    if "suivi" in q and not talk:
        if not saved.get("follow"):
            return "Aucun habitant suivi dans cette partie.", None
        who = str(saved["follow"])
    elif talk:
        who = talk[1]
    elif target and target[1] not in ("en","le","la","il","elle","ce","monde","jeu","population","que"):
        who = target[1]
    elif q.isdigit():
        who = q
    else:
        pause = "en pause" if status["paused"] else "en cours"
        return f"Genesis est {pause}. Jour {world['day']}, {status['population']} habitants.", None

    if not who.isdigit():
        choices = fetch("people", name=who)["data"]["items"]
        if not choices:
            return "Je ne trouve pas cet habitant dans Genesis.", None
        if len(choices)>1:
            options = ", ".join(f"numéro {p['id']}, {p['age']} ans, village {p['village_id']}" for p in choices[:5])
            return f"Je trouve {len(choices)} personnes avec ce prénom. {options}. Précise le numéro dans ta demande Genesis.", None
        who = str(choices[0]["id"])
    response = fetch("people/" + who)
    p = response["data"]
    if talk and not p["death"]:
        question = talk[2].strip()
        if not question:
            return "Pose ta question après le numéro de l’habitant.", None
        speech = fetch("dialogue", id=who, question=question[:300])
        return f"{p['name']}, numéro {who}, répond au jour {speech['day']}. " + speech["data"]["text"], None
    if re.search(r"\b(suis|suivre)\b",q) and not p["death"]:
        return "Suivi activé. "+describe(p,response["day"]), (key, {"follow":p["id"]})
    return describe(p,response["day"]), None


def answer(text, metadata=None):
    if not matches(text):
        return None
    try:
        message, change = POOL.submit(consult,text).result(timeout=1.5)
        if metadata is not None:
            metadata["genesis_change"] = change
        else:
            commit(change)
        return message
    except KeyError:
        return UNAVAILABLE
    except LookupError:
        return "Je ne trouve pas cet habitant dans Genesis."
    except (OSError, ValueError, TypeError, AttributeError, http.client.HTTPException, TimeoutError):
        return UNAVAILABLE


if __name__ == "__main__":
    import sys
    print(answer("Genesis " + " ".join(sys.argv[1:])))
