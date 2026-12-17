"""Goûts de Phospho, partagés entre la page, le bureau et le boîtier."""
from collections import Counter
import json
from pathlib import Path
import random
import threading
import time

import phospho_angles
import wrapped

FILE = Path(__file__).with_name("phospho_gouts.json")
WEEK = 7 * 86400
SEMAINE_MIN = 5          # écoutes : en dessous, le premier de la semaine n'est pas encore « ton son »
REFRESH = 60
REACTION_S = 2.8


def _month(now):
    return time.strftime("%Y-%m", time.localtime(now))


def _day(now):
    return time.strftime("%Y-%m-%d", time.localtime(now))


def _rank(rows, key, time_first=False):
    plays = Counter(row[key] for row in rows)
    times = Counter()
    latest = {}
    for row in rows:
        times[row[key]] += row.get("listened") or 0
        latest[row[key]] = row
    if time_first:
        order = sorted(plays, key=lambda k: (-times[k], -plays[k]))
    else:
        order = sorted(plays, key=lambda k: (-plays[k], -times[k]))
    return [(latest[k], plays[k]) for k in order]


def _track(row):
    return {"artist": row["a"], "title": row["ti"], "ak": row["ak"], "tk": row["tk"]}


def _meme_morceau(favorite, classes):
    """Le chouchou rangé sous un nom abîmé (« Cuenta , Shay ») : le même morceau sous son vrai nom (« Cuenta »), sinon None.

    L'ancienne extension YouTube mélangeait les invités (voir titres.py) : Phospho ne reconnaissait plus son morceau.
    """
    if not favorite or " , " not in favorite["title"] or any(row["tk"] == favorite["tk"] for row, _ in classes):
        return None
    debut = phospho_angles.identity(favorite["artist"], favorite["title"].split(" , ")[0])[1]
    return next((_track(row) for row, _ in classes if row["tk"] == debut), None)


class Gouts:
    def __init__(self, path):
        self.path = path
        self.lock = threading.RLock()
        try:
            self.data = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(self.data, dict):
                self.data = {}
        except (OSError, ValueError):
            self.data = {}
        self.refreshed_at = None
        self.updated_at = None
        self.session = None
        self.affinity = None
        self.preferes = set()    # les morceaux de Hedi (clés tk) : le plus écouté des 7 derniers jours et celui de toujours
        self.skip = None         # sur quel morceau Skip danse : "hedi", "phospho" ou None
        self.reaction = None
        self.blush_at = None

    def _save(self):
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    def import_favorite(self, body, now):
        artist, title = (body.get(k) for k in ("artist", "title"))
        if any(not isinstance(value, str) or not value.strip() or len(value) > 250 for value in (artist, title)):
            raise ValueError("Chouchou invalide.")
        artist, title = artist.strip(), title.strip()
        ak, tk = phospho_angles.identity(artist, title)
        if not ak or tk.endswith("|"):
            raise ValueError("Chouchou invalide.")
        with self.lock:
            if self.data.get("favorite_imported"):
                return False
            before = self.data.copy()
            self.data.update(favorite_imported=True,
                             chouchou={"artist": artist, "title": title, "ak": ak, "tk": tk, "at": now})
            try:
                self._save()
            except OSError:
                self.data = before
                raise
            self.refreshed_at = None
            self.updated_at = None
            self.session = None
            return True

    def refresh(self, now, rows, reroll=False):
        with self.lock:
            month = _month(now)
            rows = [row for row in rows if row["t"] <= now]
            data = self.data
            before = dict(data)
            if data.get("month") != month:
                previous = data.get("artiste_du_mois") or {}
                data.update(month=month, artiste_du_mois=None, pas_son_truc=None,
                            previous_artist=previous.get("ak") or data.get("previous_artist"))

            classes = _rank(rows, "tk")
            semaine = [x for x in _rank([row for row in rows if row["t"] > now - WEEK], "tk") if x[1] >= SEMAINE_MIN]
            self.preferes = {x[0][0]["tk"] for x in (semaine, classes) if x}
            favorite = data.get("chouchou")
            repare = _meme_morceau(favorite, classes)
            if repare:
                favorite = data["chouchou"] = {**repare, "at": favorite["at"]}
                self.session = None
            if not favorite or now - favorite["at"] >= WEEK:
                pool = classes[1:9]
                options = [_track(row) for row, _ in pool]
                alternate = [row for row in options if not favorite or row["tk"] != favorite["tk"]]
                if options:
                    data["chouchou"] = {**random.choice(alternate or options), "at": now}

            rolling = [row for row in rows if now - 30 * 86400 <= row["t"] <= now]
            month_rows = [row for row in rows if row["t"] <= now and _month(row["t"]) == month]
            month_artists = _rank(month_rows, "ak", time_first=True)
            excluded = {row["ak"] for row, _ in month_artists[:3]}
            artist = data.get("artiste_du_mois")
            if reroll or not artist:
                avoid = {data.get("previous_artist"), (artist or {}).get("ak")}
                options = [(row, count) for row, count in _rank(rolling, "ak", time_first=True)[1:8]
                           if count >= 5 and row["ak"] not in avoid]
                if options:
                    row, _ = random.choice(options)
                    artist = {"artist": row["a"], "ak": row["ak"]}
            if artist:
                artist = {**artist, "ecoutes": sum(row["ak"] == artist["ak"] for row in month_rows)}
                data["artiste_du_mois"] = artist
                excluded.add(artist["ak"])
            favorite_key = (data.get("chouchou") or {}).get("tk")
            dislike = data.get("pas_son_truc")
            invalid = dislike and (dislike["ak"] in excluded or dislike["tk"] == favorite_key)
            if invalid:
                data["pas_son_truc"] = None
            if reroll or not dislike or invalid:
                candidates = [_track(row) for row, count in _rank(rolling, "tk")
                              if count >= 4 and row["ak"] not in excluded
                              and row["tk"] != favorite_key and (not dislike or row["tk"] != dislike["tk"])]
                if candidates:
                    data["pas_son_truc"] = random.choice(candidates)
            if before != data:
                try:
                    self._save()
                except OSError:
                    self.data = before
                    raise
            self.refreshed_at = now
            return any((before.get(key) or {}).get(id_key) != (data.get(key) or {}).get(id_key)
                       for key, id_key in (("artiste_du_mois", "ak"), ("pas_son_truc", "tk")))

    def relation(self, artist, title):
        ak, tk = phospho_angles.identity(artist, title)
        if ak and ak == (self.data.get("artiste_du_mois") or {}).get("ak"):
            relation = "artiste_du_mois"
        elif tk == (self.data.get("pas_son_truc") or {}).get("tk"):
            relation = "pas_son_truc"
        else:
            relation = None
        if tk == (self.data.get("chouchou") or {}).get("tk"):
            return "chouchou"
        return relation

    def observe(self, now, track):
        with self.lock:
            if not track or not track.get("playing"):
                self.affinity = self.skip = None
                return
            identity = phospho_angles.identity(track["artist"], track["title"])
            session = (identity[1], track["started_at"])
            self.affinity = self.relation(track["artist"], track["title"])
            self.skip = "phospho" if self.affinity == "chouchou" else "hedi" if identity[1] in self.preferes else None
            if self.session == session:
                return
            self.session = session
            if self.affinity == "pas_son_truc":
                day = _day(now)
                if self.data.get("dislike_day") != day and now - track["started_at"] <= 10:
                    previous_day = self.data.get("dislike_day")
                    self.data["dislike_day"] = day
                    try:
                        self._save()
                    except OSError:
                        self.data["dislike_day"] = previous_day
                        print("[PHOSPHO] Réaction des goûts non enregistrée.", flush=True)
                    else:
                        self.reaction = {"id": str(track["started_at"]), "at": now}
            elif self.affinity in ("chouchou", "artiste_du_mois"):
                import phospho_humeur
                reason = "mon artiste du mois" if self.affinity == "artiste_du_mois" else "mon morceau chouchou"
                phospho_humeur.record("chouchou", now, reason, key=str(track["started_at"]))

    def view(self, now):
        with self.lock:
            reaction = self.reaction
            active = (reaction and self.affinity == "pas_son_truc"
                      and self.session and reaction["id"] == str(self.session[1])
                      and now - reaction["at"] < REACTION_S)
            return {key: self.data.get(key) for key in ("chouchou", "artiste_du_mois", "pas_son_truc")} | {
                "affinite": self.affinity,
                "skip": self.skip,
                "reaction": {"id": reaction["id"], "elapsed_ms": round((now - reaction["at"]) * 1000)}
                if active else None,
                "rougit": self.blush_at if self.blush_at is not None and now - self.blush_at < 2 else None,
            }


_instance = None
_lock = threading.Lock()


def _store():
    global _instance
    with _lock:
        if _instance is None or _instance.path != FILE:
            _instance = Gouts(FILE)
        return _instance


def _refresh(store, now, reroll=False):
    with store.lock:
        if not reroll and store.refreshed_at is not None and now - store.refreshed_at < REFRESH:
            return False
        return store.refresh(now, wrapped._prepare(wrapped.load_history()), reroll)


def update(now=None, *, refresh=True):
    now = time.time() if now is None else now
    store = _store()
    with store.lock:
        if refresh:
            try:
                _refresh(store, now)
            except OSError as exc:
                store.refreshed_at = now
                print(f"[PHOSPHO] Goûts non sauvegardés ({type(exc).__name__}).", flush=True)
        if store.updated_at is None or not 0 <= now - store.updated_at < 1:
            store.observe(now, wrapped.tracker.current())
            store.updated_at = now
        return store.view(now)


def snapshot(now=None):
    return _store().view(time.time() if now is None else now)


def import_favorite(body):
    return _store().import_favorite(body, time.time())


def reroll():
    store = _store()
    now = time.time()
    changed = _refresh(store, now, reroll=True)
    store.observe(now, wrapped.tracker.current())
    return changed, store.view(now)


def relation(artist, title):
    store = _store()
    with store.lock:
        return store.relation(artist, title)


def blush():
    store = _store()
    with store.lock:
        store.blush_at = time.time()
