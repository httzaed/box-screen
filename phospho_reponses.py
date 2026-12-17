"""Questions et réponses de base de Phospho, lues dans phospho_reponses.toml.

Le fichier décrit les formulations et les réponses. Ici, seulement :
  - le moteur qui reconnaît la question (mots entiers, la formulation la plus longue gagne) ;
  - les SOURCES de données ({rr}, {titre}…) et les ACTIONS (paroles, touches multimédia, minuteur…).
Ajouter une question qui utilise une source existante : seulement le fichier.
Ajouter un nouveau type de donnée : une fonction ici, déclarée dans SOURCES ou ACTIONS.

Vérifier le fichier : python phospho_reponses.py
"""
import json
import random
import re
import string
import threading
import time
import tomllib
import unicodedata
from pathlib import Path

from phospho_text import strip_tags

FILE = Path(__file__).with_name("phospho_reponses.toml")
WAKE_PREFIX = re.compile(r"^(?:(?:he|hey|eh|ok|dis) )?phospho ")


def words(text):
    """« C’est quoi ce son ? » → « c est quoi ce son » (minuscules, sans accents ni ponctuation)."""
    t = unicodedata.normalize("NFKD", str(text or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", t))


# ── Petits outils de mise en forme ──────────────────────────────────────────

MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre")
JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")


def _date(t):
    d = time.localtime(t)
    return f"{d.tm_mday} {MOIS[d.tm_mon - 1]}"


def _fois(n):
    return "une fois" if n == 1 else f"{n} fois"


def _duree(minutes):
    """Minutes → « 45 minutes », « 1 h 20 »."""
    m = int(round(minutes))
    if m < 60:
        return "une minute" if m == 1 else f"{m} minutes"
    return f"{m // 60} h" + (f" {m % 60:02d}" if m % 60 else "")


def _secondes(s):
    """Secondes → « 4 minutes 10 », « 30 secondes »."""
    s = max(0, int(round(s)))
    if s < 60:
        return "1 seconde" if s == 1 else f"{s} secondes"          # « Minuteur de 1 seconde », pas « de une »
    m, r = divmod(s, 60)
    if m >= 60:
        return _duree(m)
    return (("1 minute" if m == 1 else f"{m} minutes") + (f" {r:02d}" if r else ""))


def _pluriel(n, mot):
    return f"{n} {mot}" + ("s" if n > 1 else "")


def _num(x):
    """Nombre à lire en français : 20.4 → « 20,4 », 55.0 → « 55 »."""
    return f"{x:g}".replace(".", ",") if isinstance(x, float) else str(x)


# ── Sources de données ──────────────────────────────────────────────────────
# Chaque source reçoit le contexte (texte entendu, musique en cours) et renvoie un dict de valeurs.
# Une valeur absente ou None → la réponse « sinon » de la question.

def _horloge(ctx):
    now = time.localtime()
    return {"heure": time.strftime("%H h %M", now),
            "jour": f"{JOURS[now.tm_wday]} {_date(time.time())}"}


def _clean_track(track):
    import wrapped
    artist = wrapped.clean_artist(track.get("artist"))[0] or strip_tags(track.get("artist") or "")
    title = wrapped.clean_title(track.get("title"), track.get("artist") or "")[0]
    return strip_tags(title), strip_tags(artist)


def _morceau(ctx):
    track = ctx.music()
    if not track.get("title"):
        return {}
    try:
        title, artist = _clean_track(track)
    except Exception:
        title, artist = strip_tags(track["title"]), strip_tags(track.get("artist") or "")
    return {"titre": title, "artiste": artist,
            "de_artiste": f" de <titre>{artist}</titre>" if artist else ""}


def _morceau_ecoutes(ctx):
    track = ctx.music()
    if not track.get("title"):
        return {}
    import wrapped
    a, t = words(track.get("artist")), words(track.get("title"))
    plays = [p for p in wrapped.load_history() if words(p.get("artist")) == a and words(p.get("title")) == t]
    if not plays:
        return {}
    title = _morceau(ctx)["titre"]
    first = min(p.get("t") or time.time() for p in plays)
    return {"titre": title, "fois": _fois(len(plays)), "ecoutes": len(plays), "depuis": _date(first)}


def _paroles(ctx):
    line = strip_tags(ctx.music().get("current_line") or "").strip()
    return {"ligne": line or None}


def _wrapped(period):
    def source(ctx):
        import wrapped
        s = wrapped.stats(period)
        if s.get("empty"):
            return {}
        out = {}
        artists, tracks, tot = s.get("top_artists") or [], s.get("top_tracks") or [], s.get("totals") or {}
        if artists:
            out.update(artiste=artists[0]["artist"], artiste_temps=_duree(artists[0].get("minutes") or 0))
        if tracks:
            out.update(son=tracks[0]["title"], son_artiste=tracks[0]["artist"], son_fois=_fois(tracks[0]["plays"]))
        if tot.get("minutes"):
            out.update(total_temps=_duree(tot["minutes"]), total_sons=tot.get("tracks"))
        return out
    return source


def _valorant_rang(ctx):
    import valorant_source
    rank = valorant_source.snapshot().get("rank") or {}
    out = {"rr": rank.get("rr"), "rang": strip_tags(rank["tier"]) if rank.get("tier") else None}
    rr, tid = rank.get("rr"), rank.get("tier_id")
    if isinstance(rr, int) and isinstance(tid, int) and 3 <= tid < 27 and rr < 100:
        nxt = valorant_source.tier_info(tid + 1)[0]
        if isinstance(nxt, str):
            out.update(rr_manquants=100 - rr, rang_suivant=nxt)
    return out


def _valorant_note(comp):
    def source(ctx):
        import valorant_source
        day = ((valorant_source.snapshot().get("today") or {}).get("competitive" if comp else "all") or {})
        return {"note": day.get("perf")}
    return source


RESULTATS = {"win": "Victoire", "loss": "Défaite", "draw": "Égalité"}
HUMEUR_RESULTAT = {"win": "excite", "loss": "calme", "draw": "calme"}


def _valorant_dernier(comp):
    def source(ctx):
        import valorant_source
        matches = valorant_source.snapshot().get("matches_comp" if comp else "matches") or []
        if not matches:
            return {}
        m = matches[0]
        rounds = (m.get("rounds_won"), m.get("rounds_lost"))
        return {HUMEUR: HUMEUR_RESULTAT.get(m.get("result")),
                "resultat": RESULTATS.get(m.get("result"), "Dernier match"),
                "sur_map": f" sur <en>{strip_tags(m['map'])}</en>" if m.get("map") else "",
                "score": f", {rounds[0]} à {rounds[1]}" if None not in rounds else ""}
    return source


def _valorant_jour(ctx):
    import valorant_source
    today = valorant_source.snapshot().get("today") or {}
    day = today.get("all") or {}
    if not day.get("games"):
        return {}
    parts = [_pluriel(day.get("wins") or 0, "victoire"), _pluriel(day.get("losses") or 0, "défaite")]
    if day.get("draws"):
        parts.append(_pluriel(day["draws"], "égalité"))
    rr = (today.get("rr") or {}).get("delta")
    rr_txt = ""
    if isinstance(rr, int):
        rr_txt = (f", {rr} RR gagnés" if rr > 0 else f", {-rr} RR perdus" if rr < 0 else ", RR inchangés")
    return {HUMEUR: "excite" if isinstance(rr, int) and rr > 0 else None,
            "bilan": " et ".join([", ".join(parts[:-1]), parts[-1]]) if len(parts) > 1 else parts[0],
            "rr_jour": rr_txt, "parties": day["games"], "note": day.get("perf")}


def _valorant_meilleurs(ctx):
    import valorant_source
    with valorant_source._lock:
        stats = valorant_source._state.get("stats") or {}
        views = [(stats.get("season_all") or {}, "cette saison"), (stats.get("all") or {}, "depuis le début")]
    view, label = next(((v, l) for v, l in views if v.get("best_maps")), ({}, ""))
    if not view:
        return {}
    out = {"periode": label}
    for key, prefix in (("best_maps", "map"), ("worst_maps", "pire_map"), ("best_agents", "agent")):
        best = (view.get(key) or [None])[0]
        if best:
            out.update({prefix: strip_tags(best["name"]), f"{prefix}_victoires": best.get("winrate"),
                        f"{prefix}_parties": best.get("games")})
    return out


def _pc(ctx):
    import pc_health
    s = pc_health.snapshot()
    if not s.get("ok"):
        return {}
    gpu, ram, procs = s.get("gpu") or {}, s.get("ram") or {}, s.get("procs") or []
    top = procs[0] if procs else {}
    name = re.sub(r"\.exe$", "", str(top.get("name") or ""), flags=re.I) or None
    cpu = (s.get("cpu") or {}).get("pct")
    rounded = lambda x: round(x) if isinstance(x, (int, float)) else None
    return {"cpu": rounded(cpu), "ram": rounded(ram.get("pct")),
            "ram_go": float(ram["used_gb"]) if isinstance(ram.get("used_gb"), (int, float)) else None,
            "gpu_temp": rounded(gpu.get("temp")), "top_nom": name, "top_cpu": rounded(top.get("cpu"))}


def _paris(ctx):
    import phospho_memory
    data = json.loads(Path(phospho_memory.FILE).read_text(encoding="utf-8"))
    total = data.get("bets") or 0
    return {"gagnes": data.get("wins", 0), "total": total} if total else {}


# ── Minuteur ────────────────────────────────────────────────────────────────

_timer = {"timer": None, "end": 0.0, "label": ""}
_timer_lock = threading.Lock()

NOMBRES = {"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8,
           "neuf": 9, "dix": 10, "onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15, "seize": 16,
           "vingt": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60}
UNITES = {"seconde": 1, "secondes": 1, "sec": 1, "s": 1, "minute": 60, "minutes": 60, "min": 60, "mn": 60,
          "heure": 3600, "heures": 3600, "h": 3600}


def parse_duree(text):
    """Durée dite à voix haute, en secondes (3 h au plus), ou None.
    « cinq minutes » → 300, « 1 h 30 » → 5400, « 2 minutes 30 » → 150, « une demi-heure » → 1800,
    « un quart d'heure » → 900, « minuteur 10 » → 600 (des minutes par défaut)."""
    w = words(text).split()
    total, value, last_unit, skip = 0, None, None, False
    for i, x in enumerate(w):
        if skip:
            skip = False
            continue
        n = int(x) if x.isdigit() else NOMBRES.get(x)
        nxt = w[i + 1] if i + 1 < len(w) else ""
        if n is not None:
            if value is not None and ((value >= 20 and value % 10 == 0 and n < 10) or (value == 10 and 7 <= n <= 9)):
                value += n                                       # « vingt cinq », « dix sept »
            else:
                value = n
        elif x in UNITES and value is not None:
            total += value * UNITES[x]
            last_unit, value = UNITES[x], None
        elif x in ("quart", "quarts"):
            total += (value or 1) * 900
            value = None
        elif x in ("demi", "demie"):
            if nxt in UNITES:                                    # « une demi-heure »
                total += UNITES[nxt] // 2
                skip, value = True, None
            elif last_unit:                                      # « une heure et demie »
                total += last_unit // 2
    if value is not None:                                        # nombre sans unité à la fin
        total += value * (last_unit // 60 if last_unit in (60, 3600) else 60)
    return total if 0 < total <= 3 * 3600 else None


def _minuteur_fini(label):
    text = f"Ding ! Les {label} sont passées." if label.endswith("s") else f"Ding ! {label.capitalize()}, c’est fini."
    with _timer_lock:
        _timer.update(timer=None, end=0.0, label="")
    for say in (_say_bubble, _say_box, _say_voice):
        try:
            say(text)
        except Exception as exc:
            print(f"[Phospho] minuteur : {type(exc).__name__}: {exc}", flush=True)


def _say_bubble(text):
    import phospho_memory
    phospho_memory.speak(text)


def _say_box(text):
    import panel_alerts
    panel_alerts.push(text, "Minuteur", "epic", 10000)


def _say_voice(text):
    import phospho_voice
    phospho_voice.announce(text, humeur="excite")      # « Ding ! » : la fin du minuteur se remarque


def _minuteur_lancer(ctx):
    seconds = parse_duree(ctx.text)
    if not seconds:
        return {}
    label = _secondes(seconds)
    with _timer_lock:
        if _timer["timer"]:
            _timer["timer"].cancel()
        t = threading.Timer(seconds, _minuteur_fini, args=(label,))
        t.daemon = True
        _timer.update(timer=t, end=time.monotonic() + seconds, label=label)
        t.start()
    return {"duree": label}


def _minuteur_annuler(ctx):
    with _timer_lock:
        if not _timer["timer"]:
            return {ECHEC: True}
        _timer["timer"].cancel()
        _timer.update(timer=None, end=0.0, label="")
    return {"ok": True}


def _minuteur(ctx):
    with _timer_lock:
        if not _timer["timer"]:
            return {}
        return {"reste": _secondes(_timer["end"] - time.monotonic()), "duree": _timer["label"]}


# ── Rappels (« rappelle-moi dans 20 minutes de sortir le linge ») ───────────

RAPPELS_MAX = 5
_rappels = []                     # [{"timer", "end", "texte"}], à part du minuteur (plusieurs à la fois)
TOKEN = re.compile(r"[^\W_]+['’]?")
DECLENCHEURS = {"rappelle", "rappelles", "rappeler", "rappel"}
MOTS_DUREE = set(NOMBRES) | set(UNITES) | {"et", "demi", "demie", "quart", "quarts", "d"}
POSSESSIFS = {"mon": "ton", "ma": "ta", "mes": "tes", "me": "te", "m'": "t'", "m’": "t’", "moi": "toi",
              "mien": "tien", "mienne": "tienne", "miens": "tiens", "miennes": "tiennes"}
FIN_POLIE = ("s il te plait", "s il vous plait", "stp", "svp", "merci", "phospho")
VOYELLE = re.compile(r"^[aeiouyhàâäéèêëîïôöûùü]", re.IGNORECASE)


def parse_rappel(text):
    """(secondes, texte, forme) d'un rappel dit à voix haute, ou None.
    forme : "de" (une chose à faire : « sortir le linge ») ou "que" (une chose à savoir).
    Le texte garde ses accents ; « mon » devient « ton » (Phospho te le redit).
    secondes vaut None s'il n'y a pas de durée, texte "" s'il n'y a rien à rappeler."""
    toks = TOKEN.findall(str(text or ""))
    norm = [words(t) for t in toks]
    debut = None
    for i, w in enumerate(norm):
        if w in DECLENCHEURS:
            debut = i + 1
            break
        if w in ("fais", "fait") and norm[i + 1:i + 3] == ["moi", "penser"]:
            debut = i + 3
            break
    if debut is None:
        return None
    secondes, garde, i = None, [], debut
    while i < len(norm):
        w = norm[i]
        ici = w == "d" and i + 1 < len(norm) and norm[i + 1] == "ici"
        if w == "dans" or ici:
            j = i + (2 if ici else 1)
            while j < len(norm) and (norm[j].isdigit() or norm[j] in MOTS_DUREE) \
                    and not (norm[j] == "d" and (j + 1 >= len(norm) or norm[j + 1] not in ("heure", "heures"))):
                j += 1
            duree = parse_duree(" ".join(toks[i + (2 if ici else 1):j]))
            if duree:
                secondes = duree
                i = j
                continue
        garde.append(i)
        i += 1
    mots = [toks[k] for k in garde]
    while mots and words(mots[0]) in ("moi", "nous", "toi", "le", "la", "les"):
        mots.pop(0)
    forme = "de"
    if mots and words(mots[0]) in ("de", "d", "a", "au", "aux"):
        if words(mots[0]) in ("au", "aux"):
            mots[0] = "le" if words(mots[0]) == "au" else "les"
        else:
            mots.pop(0)
    elif mots and words(mots[0]) in ("que", "qu"):
        forme = "que"
        mots.pop(0)
    texte = " ".join(mots)
    fin = words(texte)
    changé = True
    while changé:
        changé = False
        for poli in FIN_POLIE:
            if fin.endswith(poli) and len(words(texte).split()) > len(poli.split()):
                n = len(poli.split())
                mots = mots[:-n]
                texte, fin, changé = " ".join(mots), words(" ".join(mots)), True
    mots = [POSSESSIFS.get(m.lower(), m) for m in mots]
    texte = re.sub(r"(['’]) ", r"\1", " ".join(mots)).strip()
    return secondes, texte, forme


def rappel_dit(texte, forme):
    """« de sortir le linge », « d'appeler maman », « que la lessive est finie », « qu'il pleut »."""
    if forme == "que":
        return ("qu'" if VOYELLE.match(texte) else "que ") + texte
    return ("d'" if VOYELLE.match(texte) else "de ") + texte


def _rappel_fini(rappel):
    with _timer_lock:
        if rappel in _rappels:
            _rappels.remove(rappel)
    texte = rappel["texte"]
    phrase = (f"Hedi, c'est l'heure {rappel_dit(texte, 'de')} !" if rappel["forme"] == "de"
              else f"Hedi, je te rappelle {rappel_dit(texte, 'que')}.")
    import phospho_memory
    import panel_alerts
    import phospho_voice
    for say in (lambda: phospho_memory.speak(phrase, label="Rappel"),
                lambda: panel_alerts.push(texte[:60], "Rappel", "epic", 12000),
                lambda: phospho_voice.announce(phrase, humeur="excite")):
        try:
            say()
        except Exception as exc:
            print(f"[Phospho] rappel : {type(exc).__name__}: {exc}", flush=True)


def _rappel_lancer(ctx):
    found = parse_rappel(ctx.text)
    if not found or not found[1]:
        return {ECHEC: True, "pourquoi": "Je te rappelle quoi, Hedi ? Dis par exemple « rappelle-moi dans "
                                         "vingt minutes de sortir le linge »."}
    secondes, texte, forme = found
    if not secondes:
        return {ECHEC: True, "pourquoi": f"Dans combien de temps, Hedi ? Dis par exemple « rappelle-moi dans "
                                         f"vingt minutes {rappel_dit(texte, forme)} »."}
    rappel = {"end": time.monotonic() + secondes, "texte": texte, "forme": forme}
    with _timer_lock:
        while len(_rappels) >= RAPPELS_MAX:                 # le plus ancien laisse sa place
            _rappels.pop(0)["timer"].cancel()
        t = threading.Timer(secondes, _rappel_fini, args=(rappel,))
        t.daemon = True
        rappel["timer"] = t
        _rappels.append(rappel)
        t.start()
    print(f"[Phospho] rappel dans {_secondes(secondes)} : {texte}", flush=True)
    return {"duree": _secondes(secondes), "rappel": rappel_dit(texte, forme)}


# ── Surveillance (« préviens-moi quand mon rendu est fini », phospho_surveille.py) ──

def _surveiller(ctx):
    import phospho_surveille
    ok, phrase = phospho_surveille.ajouter(ctx.text)
    return {"phrase": phrase} if ok else {ECHEC: True, "phrase": phrase}


def _surveiller_quoi(_ctx):
    import phospho_surveille
    return {"phrase": phospho_surveille.quoi()}


def _surveiller_stop(_ctx):
    import phospho_surveille
    return {"phrase": phospho_surveille.arreter()}


def _leds(ctx):
    """« Mets les LED en blanc » (phospho_leds.py)."""
    import phospho_leds
    ok, phrase = phospho_leds.regler(ctx.text)
    return {"phrase": phrase} if ok else {ECHEC: True, "phrase": phrase}


def _regarder_ecran(ctx):
    """« Phospho, c'est quoi ça ? » : il regarde l'écran (phospho_ecran.py). La vraie réponse arrive après."""
    import phospho_ecran
    pourquoi = phospho_ecran.demande(ctx.text)
    return {ECHEC: True, "pourquoi": pourquoi} if pourquoi else {}


def _prendre_photo(_ctx):
    """« Phospho, prends une photo » (phospho_vue.demander). La photo part juste après, la remarque suit."""
    import phospho_vue
    pourquoi = phospho_vue.demander()
    return {ECHEC: True, "pourquoi": pourquoi} if pourquoi else {}


def _fenetres(_ctx):
    """« Quelles fenêtres sont ouvertes ? » (phospho_fenetres.py)."""
    import phospho_fenetres
    return {"phrase": phospho_fenetres.dire()}


def _ouvrir_source(_ctx):
    """« Ouvre la source » : la page de sa dernière recherche (phospho_internet.py)."""
    import phospho_internet
    ok, phrase = phospho_internet.ouvrir_source()
    return {"phrase": phrase} if ok else {ECHEC: True, "phrase": phrase}


def _phrase_de(module, fonction, avec_texte=True):
    """Une action dont le module fabrique la phrase : (vrai, phrase), ou (faux, pourquoi pas)."""
    def action(ctx):
        import importlib
        f = getattr(importlib.import_module(module), fonction)
        ok, phrase = f(ctx.text) if avec_texte else f()
        return {"phrase": phrase} if ok else {ECHEC: True, "phrase": phrase}
    return action


# ── Actions ─────────────────────────────────────────────────────────────────

def _paroles_on(ctx):
    import render
    render.set_lyrics_only(True)


def _paroles_off(ctx):
    import render
    render.set_lyrics_only(False)


def _traduction(on):
    def action(ctx):
        import lyrics_translate
        lyrics_translate.set_enabled(on)
    return action


def _cacher(ctx):
    return {}                    # appliqué par phospho_voice à la fin de la réponse (« Je me cache. » d'abord)


def _revenir(ctx):
    import phospho_voice
    phospho_voice.configure({"hidden": False})


VK = {"suivant": 0xB0, "precedent": 0xB1, "pause": 0xB3, "plus": 0xAF, "moins": 0xAE}


def press(key, times=1):
    """Touche multimédia Windows (la même que sur le clavier)."""
    import ctypes
    user32 = ctypes.windll.user32
    for _ in range(times):
        user32.keybd_event(VK[key], 0, 0, 0)
        user32.keybd_event(VK[key], 0, 2, 0)


def _dj_lancer(ctx):
    """« Mets du Peggy Gou » : lance un morceau déjà écouté (phospho_dj.py)."""
    import phospho_dj
    track = phospho_dj.find(ctx.text)
    if not track:
        return {ECHEC: True}
    phospho_dj.play(track["vid"])
    return {"titre": track["titre"], "artiste": track["artiste"]}


def _radio_lancer(ctx):
    """« Phospho, lance la radio » (phospho_radio.py)."""
    import phospho_radio
    out = phospho_radio.allumer()
    return {"nom": out.get("nom") or phospho_radio.config()["radio"]["nom"],
            "quand": "après ce morceau" if out.get("attend") else "tout de suite"}


def _radio_couper(ctx):
    """« Phospho, coupe la radio » : le morceau en cours finit, puis pause."""
    import phospho_radio
    if not phospho_radio.couper().get("ok"):
        return {ECHEC: True}


def _suivant(ctx):
    """« Suivant » : pendant la radio, son morceau suivant ; sinon la touche multimédia."""
    try:
        import phospho_radio
        if phospho_radio.allumee() and phospho_radio.suivant():
            return
    except Exception:
        pass
    press("suivant", 1)


def _accepter(ctx):
    """« Vas-y » : Hedi dit oui au morceau que Phospho vient de proposer (son artiste du mois, un son oublié)."""
    import phospho_memory
    track = phospho_memory.accept()
    if not track:
        return {ECHEC: True}
    return {"titre": track["titre"], "artiste": track.get("artiste") or ""}


def _generique(ctx):
    """« Bonne nuit » : le générique de la journée défile sur le dashboard."""
    import phospho_memory
    phospho_memory.show("generique")


def _blindtest(ctx):
    """« Phospho, blind test » : la page ouvre le jeu (même chemin que le générique)."""
    import phospho_memory
    phospho_memory.show("blindtest")


def _classement(ctx):
    """« Phospho, le classement » : la page lance l'émission du top 10 de la semaine."""
    import phospho_memory
    phospho_memory.show("classement")


def _ouvrir(ctx):
    """« Phospho, lance Valo » : ouvre une appli de la liste fermée (phospho_ouvrir.toml)."""
    import phospho_ouvrir
    result = phospho_ouvrir.ouvrir(ctx.text, source="voix")
    if result.get("ouvert"):
        return {"appli": result["ouvert"]}
    return {ECHEC: True, "appli": result.get("nom")}


def _menage_regarder(ctx):
    """« Phospho, c'est rangé ? » : un relevé du ménage tout de suite (menage.demande). La vraie réponse arrive
    après le relevé, dans sa bulle et à voix haute ; ici, juste « je regarde »."""
    import menage
    etat = menage.demande()
    if etat == "lance":
        return {"ok": True}
    return {ECHEC: True, "pourquoi": {
        "deja": "Je suis déjà en train de regarder, Hedi. Deux secondes.",
        "coupe": "Le ménage est coupé dans les réglages, Hedi. Touche U pour le rallumer.",
        "pas_regle": "Je n'ai pas encore la photo de l'appart rangé, Hedi. Lance python3 menage_zones.py.",
    }.get(etat, "Je ne peux pas regarder l'appart pour l'instant, Hedi.")}


def _volume_appli(ctx):
    """« Baisse Discord », « coupe Valo », « Chrome à 30 % » : le son d'une seule appli (phospho_volume.py)."""
    import phospho_volume
    result = phospho_volume.regler(ctx.text, texte=ctx.text, source="voix")
    if result.get("fait"):
        return {"appli": result["appli"], "fait": result["fait"]}
    return {ECHEC: True, "pourquoi": result.get("pourquoi")}


def _media(key, times=1):
    def action(ctx):
        press(key, times)
    return action


def _play_pause(want_playing):
    """Pause / lecture : une seule touche bascule les deux, donc on regarde d'abord l'état."""
    def action(ctx):
        playing = ctx.music().get("playing")
        if playing is None or bool(playing) != want_playing:
            press("pause")
    return action


def _humeur(ctx):
    import phospho_humeur
    mood = phospho_humeur.snapshot()
    level = mood["niveau"]
    reason = mood["raisons"][0] if mood["raisons"] else None
    return {"niveau": "tranquille" if level == "normal" else level,
            "raison": reason[:1].upper() + reason[1:] if reason else None}


def _souvenir(ctx):
    import phospho_llm
    memory = phospho_llm.find_souvenir()
    if memory is None:
        return None
    ctx.metadata["souvenir"] = memory["date"]
    return {"souvenir": memory["text"]}


def _bilan_phospho(ctx):
    import phospho_llm
    return {"bilan": phospho_llm.evening_reply()}


def _gouts(ctx):
    import phospho_gouts
    import phospho_humeur
    import wrapped

    state = phospho_gouts.snapshot() if phospho_humeur.in_game() else phospho_gouts.update()
    artist = (state.get("artiste_du_mois") or {}).get("artist")
    if ctx.question != "avis_morceau":
        return {"artiste_du_mois": artist}
    now_playing = ctx.music() or wrapped.tracker.current() or {}
    if now_playing.get("playing") is False or not now_playing.get("artist") or not now_playing.get("title"):
        return {}
    relation = phospho_gouts.relation(now_playing["artist"], now_playing["title"])
    if relation == "chouchou":
        ctx.metadata["gouts_blush"] = True
        return {"avis": "…"}
    if relation == "artiste_du_mois":
        return {"avis": "Carrément. C'est mon artiste du mois !"}
    if relation == "pas_son_truc":
        return {"avis": "Bof, mais je danse quand même."}
    return {"avis": "Ça s'écoute, je me laisse porter."}


SOURCES = {
    "gouts": (_gouts, {"artiste_du_mois", "avis"}),
    "souvenir": (_souvenir, {"souvenir"}),
    "humeur": (_humeur, {"niveau", "raison"}),
    "bilan_phospho": (_bilan_phospho, {"bilan"}),
    "horloge": (_horloge, {"heure", "jour"}),
    "morceau": (_morceau, {"titre", "artiste", "de_artiste"}),
    "morceau_ecoutes": (_morceau_ecoutes, {"titre", "fois", "ecoutes", "depuis"}),
    "paroles": (_paroles, {"ligne"}),
    "wrapped_semaine": (_wrapped("week"), {"artiste", "artiste_temps", "son", "son_artiste", "son_fois",
                                           "total_temps", "total_sons"}),
    "wrapped_mois": (_wrapped("month"), {"artiste", "artiste_temps", "son", "son_artiste", "son_fois",
                                         "total_temps", "total_sons"}),
    "valorant_rang": (_valorant_rang, {"rr", "rang", "rr_manquants", "rang_suivant"}),
    "valorant_note": (_valorant_note(False), {"note"}),
    "valorant_note_comp": (_valorant_note(True), {"note"}),
    "valorant_dernier": (_valorant_dernier(False), {"resultat", "sur_map", "score"}),
    "valorant_dernier_comp": (_valorant_dernier(True), {"resultat", "sur_map", "score"}),
    "valorant_jour": (_valorant_jour, {"bilan", "rr_jour", "parties", "note"}),
    "valorant_meilleurs": (_valorant_meilleurs, {"periode", "map", "map_victoires", "map_parties", "pire_map",
                                                 "pire_map_victoires", "pire_map_parties", "agent",
                                                 "agent_victoires", "agent_parties"}),
    "pc": (_pc, {"cpu", "ram", "ram_go", "gpu_temp", "top_nom", "top_cpu"}),
    "paris": (_paris, {"gagnes", "total"}),
    "minuteur": (_minuteur, {"reste", "duree"}),
}

ACTIONS = {
    "paroles_on": (_paroles_on, set()),
    "paroles_off": (_paroles_off, set()),
    "traduction_on": (_traduction(True), set()),
    "traduction_off": (_traduction(False), set()),
    "cacher": (_cacher, set()),
    "revenir": (_revenir, set()),
    "media_suivant": (_suivant, set()),
    "media_precedent": (_media("precedent"), set()),
    "media_pause": (_play_pause(False), set()),
    "media_lecture": (_play_pause(True), set()),
    "volume_plus": (_media("plus", 5), set()),                 # 5 crans de Windows ≈ 10 %
    "volume_moins": (_media("moins", 5), set()),
    "minuteur_lancer": (_minuteur_lancer, {"duree"}),
    "minuteur_annuler": (_minuteur_annuler, set()),
    "dj_lancer": (_dj_lancer, {"titre", "artiste"}),
    "radio_lancer": (_radio_lancer, {"nom", "quand"}),
    "radio_couper": (_radio_couper, set()),
    "accepter": (_accepter, {"titre", "artiste"}),
    "generique": (_generique, set()),
    "blindtest": (_blindtest, set()),
    "classement": (_classement, set()),
    "ouvrir": (_ouvrir, {"appli"}),
    "volume_appli": (_volume_appli, {"appli", "fait", "pourquoi"}),
    "menage_regarder": (_menage_regarder, {"pourquoi"}),
    "rappel_lancer": (_rappel_lancer, {"duree", "rappel", "pourquoi"}),
    "leds": (_leds, {"phrase"}),
    "regarder_ecran": (_regarder_ecran, {"pourquoi"}),
    "prendre_photo": (_prendre_photo, {"pourquoi"}),
    "fenetres": (_fenetres, {"phrase"}),
    "ouvrir_source": (_ouvrir_source, {"phrase"}),
    "meteo": (_phrase_de("phospho_meteo", "dire"), {"phrase"}),
    "mission": (_phrase_de("phospho_missions", "lancer"), {"phrase"}),
    "dossier": (_phrase_de("phospho_missions", "montrer", False), {"phrase"}),
    "cache_cache": (_phrase_de("cache_cache", "demander", False), {"phrase"}),
    "cache_ou": (_phrase_de("cache_cache", "ou_es_tu", False), {"phrase"}),
    "cache_fin": (_phrase_de("cache_cache", "abandonner", False), {"phrase"}),
    "signes": (_phrase_de("skip_langue", "montrer", False), {"phrase"}),
    "verifier_telechargements": (_phrase_de("skip_garde", "verifier", False), {"phrase"}),
    "surveiller": (_surveiller, {"phrase"}),
    "surveiller_quoi": (_surveiller_quoi, {"phrase"}),
    "surveiller_stop": (_surveiller_stop, {"phrase"}),
}

ECHEC = "_echec"                 # une source ou une action renvoie {ECHEC: True} → la réponse « sinon »

KEYS = {"nom", "dit", "motifs", "avec", "sans", "reponse", "sinon", "donnees", "action", "hors_partie", "humeur"}
HUMEURS = ("calme", "excite", "agace")   # le ton de la voix Kyutai (champ « humeur » d'une question)
HUMEUR = "_humeur"                       # une source peut choisir le ton selon ce qu'elle a trouvé (victoire...)


# ── Lecture et vérification du fichier ─────────────────────────────────────

def _fields(text):
    return {f for _, f, _, _ in string.Formatter().parse(text) if f}


def load(path=FILE):
    """(config, problèmes). config = {"general": {...}, "questions": [...]} prête pour match()."""
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    problems, questions, names, seen = [], [], set(), {}
    general = {"rien_entendu": "J’ai rien entendu. Tu réessaies ?", "incompris": "Tu peux me demander « Tu sais faire quoi ? ».",
               "en_partie": "Pas pendant une partie.", "erreur": "Ça n’a pas marché, désolé.",
               **(data.get("general") or {})}
    for i, q in enumerate(data.get("question") or []):
        where = f"question {i + 1} ({q.get('nom', '?')})"
        unknown = set(q) - KEYS
        if unknown:
            problems.append(f"{where} : champ inconnu {', '.join(sorted(unknown))}")
        if q.get("humeur") is not None and q.get("humeur") not in HUMEURS:
            problems.append(f"{where} : humeur « {q.get('humeur')} » inconnue ({', '.join(HUMEURS)})")
        name = q.get("nom")
        if not name:
            problems.append(f"{where} : pas de nom")
        elif name in names:
            problems.append(f"{where} : nom déjà utilisé")
        names.add(name)
        answers = q.get("reponse")
        answers = [answers] if isinstance(answers, str) else answers
        if not answers or not all(isinstance(a, str) and a.strip() for a in answers):
            problems.append(f"{where} : pas de réponse")
            answers = []
        provided = set()
        for kind, table in (("donnees", SOURCES), ("action", ACTIONS)):
            ref = q.get(kind)
            if ref is not None:
                if ref not in table:
                    problems.append(f"{where} : {kind} inconnue « {ref} »")
                else:
                    provided |= table[ref][1]
        for text in answers + ([q["sinon"]] if q.get("sinon") else []):
            missing = _fields(text) - provided
            if missing:
                problems.append(f"{where} : {{{', '.join(sorted(missing))}}} n'est fourni par aucune source")
        phrases = []
        for raw in q.get("dit") or []:
            exact = raw.strip().startswith("=")
            w = words(raw.strip().lstrip("="))
            if not w:
                problems.append(f"{where} : formulation vide « {raw} »")
                continue
            phrases.append((w, exact))
        motifs = []
        for m in q.get("motifs") or []:
            try:
                motifs.append(re.compile(m))
            except re.error as exc:
                problems.append(f"{where} : motif invalide « {m} » ({exc})")
        if not phrases and not motifs:
            problems.append(f"{where} : aucune formulation (« dit » ou « motifs »)")
        avec = tuple(sorted(words(x) for x in q.get("avec") or []))
        sans = tuple(sorted(words(x) for x in q.get("sans") or []))
        for p in phrases:
            key = (p, avec, sans)
            if key in seen:
                problems.append(f"{where} : « {p[0]} » est déjà dans la question {seen[key]}")
            seen[key] = name
        questions.append({**q, "nom": name, "phrases": phrases, "motifs_re": motifs, "avec_w": avec,
                          "sans_w": sans, "reponses": answers})
    return {"general": general, "questions": questions}, problems


_state = {"config": None, "mtime": None, "error": ""}
_lock = threading.Lock()


def config():
    """Le fichier, relu s'il a changé. En cas d'erreur, la dernière version correcte reste en place."""
    try:
        mtime = FILE.stat().st_mtime_ns
    except OSError:
        mtime = None
    with _lock:
        if mtime == _state["mtime"] and _state["config"] is not None:
            return _state["config"]
        _state["mtime"] = mtime
        try:
            cfg, problems = load(FILE)
            if problems:
                raise ValueError("; ".join(problems[:3]) + (" …" if len(problems) > 3 else ""))
            _state.update(config=cfg, error="")
            print(f"[Phospho] {len(cfg['questions'])} questions de base chargées", flush=True)
        except (OSError, ValueError, tomllib.TOMLDecodeError) as exc:
            _state["error"] = f"{FILE.name} : {exc}"
            print(f"[Phospho] {_state['error']} (la version précédente reste active)", flush=True)
            if _state["config"] is None:
                _state["config"] = {"general": load_general_fallback(), "questions": []}
        return _state["config"]


def load_general_fallback():
    return {"rien_entendu": "J’ai rien entendu. Tu réessaies ?", "incompris": "Tu peux me demander l’heure.",
            "en_partie": "Pas pendant une partie.", "erreur": "Ça n’a pas marché, désolé."}


# ── Reconnaissance ──────────────────────────────────────────────────────────

def _contains(haystack, phrase):
    return f" {phrase} " in f" {haystack} "


def match(text, cfg=None):
    """La question reconnue (dict du fichier), ou None. Sans le « Phospho » du début."""
    cfg = cfg or config()
    w = WAKE_PREFIX.sub("", words(text) + " ").strip()
    if not w:
        return None
    best, best_score = None, 0
    for q in cfg["questions"]:
        if q["sans_w"] and any(_contains(w, s) for s in q["sans_w"]):
            continue
        bonus = 0
        if q["avec_w"]:
            if not any(_contains(w, a) for a in q["avec_w"]):
                continue
            bonus = 1
        score = 0
        for phrase, exact in q["phrases"]:
            if (w == phrase) if exact else _contains(w, phrase):
                score = max(score, len(phrase.split()) + (50 if exact else 0))
        if not score and any(m.search(w) for m in q["motifs_re"]):
            score = 50
        if score and score + bonus > best_score:
            best, best_score = q, score + bonus
    return best


class Context:
    def __init__(self, text, read_music, metadata=None):
        self.text = text
        self.metadata = {} if metadata is None else metadata
        self._read_music = read_music
        self._music = None

    def music(self):
        if self._music is None:
            try:
                self._music = (self._read_music() if self._read_music else None) or {}
            except Exception:
                self._music = {}
        return self._music


def _fill(text, values):
    """La réponse remplie, ou None si une {valeur} manque."""
    fields = _fields(text)
    if any(values.get(f) is None for f in fields):
        return None
    return text.format_map({f: _num(values[f]) for f in fields})


def respond(question, text, read_music, *, metadata=None):
    """Réponse à une question reconnue : source, action, puis texte (avec balises de prononciation)."""
    general = config()["general"]
    ctx = Context(text, read_music, metadata)
    ctx.question = question["nom"]
    values = {}
    try:
        if question.get("donnees"):
            values.update(SOURCES[question["donnees"]][0](ctx) or {})
        if question.get("action"):
            values.update(ACTIONS[question["action"]][0](ctx) or {})
    except Exception as exc:
        print(f"[Phospho] {question['nom']} : {type(exc).__name__}: {exc}", flush=True)
        return _fill(question.get("sinon") or "", values) or general["erreur"]
    options = [] if values.get(ECHEC) else [r for r in question["reponses"] if _fill(r, values) is not None]
    if options:
        humeur = values.get(HUMEUR) or question.get("humeur")
        if metadata is not None and humeur in HUMEURS:
            metadata["humeur"] = humeur            # phospho_voice le met devant la phrase dite (pas dans la bulle)
        return _fill(random.choice(options), values)
    return _fill(question.get("sinon") or "", values) or general["erreur"]


def check():
    """Vérifie le fichier : liste des problèmes (vide si tout va bien)."""
    try:
        return load(FILE)[1]
    except (OSError, tomllib.TOMLDecodeError) as exc:
        return [str(exc)]


if __name__ == "__main__":
    import sys
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    problems = check()
    if problems:
        print(f"{len(problems)} problème(s) dans {FILE.name} :")
        for p in problems:
            print("  -", p)
        raise SystemExit(1)
    cfg, _ = load(FILE)
    print(f"{FILE.name} : {len(cfg['questions'])} questions, aucun problème.")
    for q in sys.argv[1:]:
        found = match(q, cfg)
        print(f"  « {q} » → {found['nom'] if found else 'Ollama'}")
