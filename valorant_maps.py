"""valorant_maps.py : les plans des maps Valorant et la Deathmap (où tu meurs).

Trois choses :

1. Les plans. valorant-api.com donne, pour chaque map, l'image vue de dessus, les quatre nombres
   qui placent une position du jeu sur cette image, et la liste des repères (« A Main », « B Site »…).
   Tout est gardé sur le disque : valorant_maps.json (repères) et maps_icons/<map>.png (images).
   Le téléchargement se fait une fois, en arrière-plan, puis une vérification par semaine.

2. La Deathmap (écran du dashboard, touche D) : build() prend l'historique des matchs
   (valorant_history.json, champ detail.deaths écrit par valorant_source.detail_from_v4)
   et rend, map par map, chaque mort placée sur le plan.

3. Le coaching : zone() donne le repère le plus proche d'une position, et report_md() écrit
   le bilan par map et par zone (coaching/_deathmap.md). Sans IA. Sans réseau : si les plans
   ne sont pas encore sur le disque, les zones restent vides.

Position du jeu → position sur l'image (formule de valorant-api.com, x et y sont croisés) :
    u = y * xMultiplier + xScalarToAdd        (0 = bord gauche, 1 = bord droit)
    v = x * yMultiplier + yScalarToAdd        (0 = haut, 1 = bas)

Même sens pour toutes les maps : les images du jeu n'ont pas toutes les attaquants du même côté
(en bas sur Bind, à droite sur Haven). turns() dit de combien de quarts de tour tourner chaque map
pour que les attaquants soient en bas et les défenseurs en haut. build() tourne les points et
donne ce nombre à la page ("rot"), qui tourne l'image.

Essai :  python3 valorant_maps.py            télécharge les plans du pool et dit ce qui est prêt
         python3 valorant_maps.py --bilan    écrit coaching/_deathmap.md
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import threading
import time
import unicodedata
import urllib.request
from pathlib import Path

_HERE = Path(__file__).parent
CACHE_PATH = _HERE / "valorant_maps.json"
ICONS_DIR = _HERE / "maps_icons"
API_URL = "https://valorant-api.com/v1/maps"
ICON_HOST = "https://media.valorant-api.com/"
REFRESH_S = 7 * 86400                    # les repères sont relus une fois par semaine
RETRY_S = 600                            # après un échec réseau : nouvel essai dans 10 min
CACHE_VERSION = 1

# Pool compétitif de l'acte 6 de 2026 (du 13 octobre 2026 au 6 janvier 2027).
# Quand le pool change : mettre les 7 nouvelles maps dans "map_pool" de valorant_config.json.
POOL_DEFAULT = ("Abyss", "Bind", "Corrode", "Haven", "Lotus", "Summit", "Sunset")

SIDE_CODES = {"atk": 1, "def": 2}
SIDES_FR = {1: "attaque", 2: "défense"}
MONTHS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet",
          "août", "septembre", "octobre", "novembre", "décembre"]

_lock = threading.Lock()
_maps: dict = {}                         # nom de la map → {"uuid", "xm", "ym", "xa", "ya", "icon", "zones": [[nom, x, y]]}
_state = {"at": 0.0, "loaded": False, "running": False, "error": "", "next": 0.0}


# ── Petits outils ────────────────────────────────────────────────────────────

def slug(name) -> str:
    """« Lotus » → « lotus ». Sert de nom de fichier et d'adresse (/maps/lotus.png)."""
    text = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def _label(region, sup) -> str:
    """Nom d'une zone comme on le dit en jeu : « A Main », « Mid Courtyard », « Spawn attaquants »."""
    region, sup = str(region or "").strip(), str(sup or "").strip()
    low = sup.lower()
    if not region or not sup or low == region.lower():
        return region or sup
    if low.startswith("attacker"):
        return f"{region} attaquants"
    if low.startswith("defender"):
        return f"{region} défenseurs"
    return f"{sup} {region}"


def parse_api(payload) -> dict:
    """Réponse de valorant-api.com/v1/maps → {nom: plan}. Les maps sans repères (stand de tir,
    escarmouches) sont ignorées : on ne peut rien placer dessus."""
    out: dict = {}
    for m in (payload or {}).get("data") or []:
        if not isinstance(m, dict) or not m.get("displayName"):
            continue
        try:
            xm, ym = float(m.get("xMultiplier") or 0), float(m.get("yMultiplier") or 0)
            xa, ya = float(m.get("xScalarToAdd") or 0), float(m.get("yScalarToAdd") or 0)
        except (TypeError, ValueError):
            continue
        if not xm or not ym:
            continue
        zones = []
        for c in m.get("callouts") or []:
            loc = (c or {}).get("location") or {}
            name = _label(c.get("regionName"), c.get("superRegionName"))
            try:
                if name:
                    zones.append([name, round(float(loc["x"])), round(float(loc["y"]))])
            except (KeyError, TypeError, ValueError):
                continue
        icon = str(m.get("displayIcon") or "")
        out[str(m["displayName"])] = {"uuid": str(m.get("uuid") or "").lower(), "xm": xm, "ym": ym, "xa": xa, "ya": ya,
                                      "icon": icon if icon.startswith(ICON_HOST) else "", "zones": zones}
    return out


def to_uv(plan: dict, x, y) -> tuple[float, float]:
    """Position du jeu → position sur le plan, entre 0 et 1 (u vers la droite, v vers le bas)."""
    return y * plan["xm"] + plan["xa"], x * plan["ym"] + plan["ya"]


def turns(plan: dict | None) -> int:
    """Quarts de tour (sens des aiguilles d'une montre) pour avoir les attaquants en bas, les défenseurs en haut.
    Lu sur les repères « Spawn attaquants » et « Spawn défenseurs ». 0 si on ne peut pas le dire
    (repères absents, ou spawns trop proches comme sur Fracture où les attaquants sont des deux côtés)."""
    def center(word):
        pts = [to_uv(plan, x, y) for name, x, y in (plan or {}).get("zones") or [] if name.endswith(word)]
        spawn = [to_uv(plan, x, y) for name, x, y in (plan or {}).get("zones") or [] if name == "Spawn" + word]
        pts = spawn or pts
        return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)) if pts else None
    atk, dfn = center(" attaquants"), center(" défenseurs")
    if not atk or not dfn:
        return 0
    du, dv = dfn[0] - atk[0], dfn[1] - atk[1]              # des attaquants vers les défenseurs
    if max(abs(du), abs(dv)) < 0.15:
        return 0
    if abs(dv) >= abs(du):
        return 0 if dv < 0 else 2                           # déjà vers le haut, ou à l'envers
    return 1 if du < 0 else 3                               # attaquants à droite : un quart de tour ; à gauche : trois


def turn(u: float, v: float, k: int) -> tuple[float, float]:
    """Un point du plan (0 à 1) après k quarts de tour dans le sens des aiguilles d'une montre."""
    for _ in range(k % 4):
        u, v = 1 - v, u
    return u, v


def _nearest(plan: dict | None, x, y) -> str:
    best, best_d = "", None
    for name, zx, zy in (plan or {}).get("zones") or []:
        d = (zx - x) ** 2 + (zy - y) ** 2
        if best_d is None or d < best_d:
            best, best_d = name, d
    return best


# ── Cache disque et téléchargement ───────────────────────────────────────────

def _load_cache() -> None:
    """Relit valorant_maps.json une fois. Ne lève jamais."""
    with _lock:
        if _state["loaded"]:
            return
        _state["loaded"] = True
        try:
            data = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
            if data.get("v") == CACHE_VERSION and isinstance(data.get("maps"), dict):
                _maps.clear()
                _maps.update(data["maps"])
                _state["at"] = float(data.get("at") or 0)
        except Exception:
            pass


def plan(name) -> dict | None:
    """Le plan d'une map (repères, zones), ou None s'il n'est pas encore sur le disque."""
    _load_cache()
    with _lock:
        return _maps.get(str(name or ""))


def zone(map_name, x, y) -> str:
    """Le repère le plus proche d'une position du jeu : « A Main ». Vide si le plan manque."""
    try:
        return _nearest(plan(map_name), float(x), float(y))
    except (TypeError, ValueError):
        return ""


def zone_at(map_name, pos) -> str:
    """Comme zone(), pour une position [x, y] (ou None)."""
    return zone(map_name, pos[0], pos[1]) if isinstance(pos, (list, tuple)) and len(pos) >= 2 else ""


def icon_path(name_or_slug) -> Path | None:
    """Fichier de l'image d'une map, s'il existe. Le nom est nettoyé : jamais de chemin."""
    s = slug(name_or_slug)
    if not s:
        return None
    f = ICONS_DIR / f"{s}.png"
    return f if f.is_file() else None


def _get(url: str, timeout: float = 15) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "BoxScreen/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def refresh(pool=(), force: bool = False) -> bool:
    """Télécharge ce qui manque : les repères (une fois par semaine) et l'image des maps demandées.
    Renvoie True si tout ce qui est demandé est sur le disque. Ne lève jamais."""
    _load_cache()
    with _lock:
        missing = [m for m in pool if m not in _maps]
        stale = force or not _maps or bool(missing) or time.time() - _state["at"] > REFRESH_S
    ok = True
    if stale:
        try:
            fresh = parse_api(json.loads(_get(API_URL).decode("utf-8")))
            if not fresh:
                raise ValueError("réponse vide")
            with _lock:
                _maps.clear()
                _maps.update(fresh)
                _state["at"] = time.time()
                data = {"v": CACHE_VERSION, "at": _state["at"], "maps": dict(_maps)}
            _atomic_write(CACHE_PATH, json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        except Exception as e:
            ok = False
            with _lock:
                _state["error"] = f"plans des maps indisponibles ({e})"
            print(f"[VALORANT] Plans des maps indisponibles : {e}")
    for name in pool:
        p = plan(name)
        if not p:
            ok = False
            continue
        if icon_path(name) or not p.get("icon"):
            continue
        try:
            img = _get(p["icon"])
            if not img.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("ce n'est pas une image PNG")
            _atomic_write(ICONS_DIR / f"{slug(name)}.png", img)
            print(f"[VALORANT] Plan de {name} téléchargé ({len(img) // 1024} Ko)")
        except Exception as e:
            ok = False
            with _lock:
                _state["error"] = f"image de {name} indisponible ({e})"
            print(f"[VALORANT] Image de {name} indisponible : {e}")
    # L'erreur n'est montrée que s'il manque vraiment quelque chose (une vérification ratée ne gêne pas l'écran)
    ready = [bool(plan(n)) and bool(icon_path(n) or not plan(n).get("icon")) for n in pool]
    if ok or (ready and all(ready)):
        with _lock:
            _state["error"] = ""
    return ok


def ensure_async(pool=(), then=None) -> None:
    """Lance refresh() en arrière-plan si quelque chose manque. Rend la main tout de suite.
    then : fonction appelée une fois le téléchargement réussi (par exemple pour réécrire le bilan de coaching)."""
    _load_cache()
    pool = list(pool)
    with _lock:
        need = (not _maps or any(m not in _maps for m in pool) or time.time() - _state["at"] > REFRESH_S
                or any(not icon_path(m) for m in pool if (_maps.get(m) or {}).get("icon")))
        if not need or _state["running"] or time.time() < _state["next"]:
            return
        _state["running"] = True

    def work():
        done = False
        try:
            done = refresh(pool)
            if not done:
                with _lock:
                    _state["next"] = time.time() + RETRY_S
        finally:
            with _lock:
                _state["running"] = False
        if done and then:
            try:
                then()
            except Exception as e:
                print(f"[VALORANT] Après le téléchargement des plans : {e}")

    threading.Thread(target=work, daemon=True, name="valorant_maps").start()


def status() -> dict:
    _load_cache()
    with _lock:
        return {"maps": len(_maps), "loading": _state["running"], "error": _state["error"]}


# ── Deathmap ─────────────────────────────────────────────────────────────────

def _deaths(row: dict) -> list:
    """Les morts localisées d'un match : [manche, dixièmes de s, côté, x, y, x tueur, y tueur, 1re mort, arme]."""
    d = (row.get("detail") or {}).get("deaths")
    return [x for x in d if isinstance(x, list) and len(x) >= 5] if isinstance(d, list) else []


def _current(rows: list[dict], season: str):
    """Fonction « ce match est-il de l'acte en cours ? ». season : nom court de l'acte (« e11a6 »).
    Sans nom, l'acte du match le plus récent."""
    ids = {r.get("season_id") for r in rows if season and r.get("season") == season and r.get("season_id")}
    if not season and rows:
        last = max(rows, key=lambda r: r.get("at") or "")
        season = last.get("season") or ""
        ids = {last.get("season_id")} if last.get("season_id") else set()
    return lambda r: bool(season and r.get("season") == season) or (r.get("season_id") in ids if ids else False)


def build(rows: list[dict], pool, season: str = "") -> dict:
    """Données de l'écran Deathmap. rows : lignes de l'historique (parties à manches).

    Par map : "deaths" = une ligne par mort,
        [u, v, côté, 1re mort, compétition, acte en cours, u tueur, v tueur, zone, dixièmes de s, manche, match, arme]
    u et v entre 0 et 1 sur le plan ; côté 1 = attaque, 2 = défense, 0 = inconnu ;
    zone, match et arme sont des numéros dans "zones", "matches" et "weapons" (-1 = inconnu).
    "labels" = tous les repères de la map, [nom, u, v], pour les écrire sur le plan.
    "rot" = quarts de tour à donner à l'image (attaquants en bas) : les points sont déjà tournés."""
    _load_cache()
    pool = list(pool)
    cur = _current(rows, season)
    names = pool + sorted({r.get("map") for r in rows if r.get("map") and r.get("map") not in pool and _deaths(r)})
    out_maps, total, with_pos, games = [], 0, 0, 0
    for name in names:
        p = plan(name)
        rot = turns(p)
        mine = sorted((r for r in rows if r.get("map") == name), key=lambda r: r.get("at") or "")
        zones, weapons, matches, deaths = [], [], [], []
        zi, wi = {}, {}
        located = 0
        for r in mine:
            ds = _deaths(r)
            if not ds:
                continue
            located += 1
            if not p:
                continue
            won, lost = r.get("rw"), r.get("rl")
            matches.append({"at": r.get("at"), "agent": r.get("agent") or "", "mode": r.get("mode") or "",
                            "res": "V" if (won or 0) > (lost or 0) else "D" if (won or 0) < (lost or 0) else "N",
                            "score": f"{won}-{lost}"})
            comp, now = int(r.get("mode") == "competitive"), int(cur(r))
            for d in ds:
                n, t, side, x, y = d[:5]
                kx, ky = (d[5], d[6]) if len(d) > 6 else (None, None)
                first = int(bool(d[7])) if len(d) > 7 else 0
                weapon = d[8] if len(d) > 8 and d[8] else ""
                try:
                    u, v = turn(*to_uv(p, float(x), float(y)), rot)
                except (TypeError, ValueError):
                    continue
                ku = kv = None
                if kx is not None and ky is not None:
                    try:
                        ku, kv = (round(c, 4) for c in turn(*to_uv(p, float(kx), float(ky)), rot))
                    except (TypeError, ValueError):
                        ku = kv = None
                z = _nearest(p, x, y)
                if z and z not in zi:
                    zi[z] = len(zones)
                    zones.append(z)
                if weapon and weapon not in wi:
                    wi[weapon] = len(weapons)
                    weapons.append(weapon)
                deaths.append([round(u, 4), round(v, 4), SIDE_CODES.get(side, 0), first, comp, now, ku, kv,
                               zi.get(z, -1), t, n, len(matches) - 1, wi.get(weapon, -1)])
        total += len(deaths)
        with_pos += located
        games += len(mine)
        labels = [[z, round(u, 4), round(v, 4)] for z, u, v in
                  ((z, *turn(*to_uv(p, zx, zy), rot)) for z, zx, zy in (p or {}).get("zones") or [])]
        out_maps.append({"name": name, "slug": slug(name), "pool": name in pool, "ready": bool(p),
                         "icon": bool(icon_path(name)), "games": len(mine), "located": located,
                         "deaths": deaths, "zones": zones, "weapons": weapons, "matches": matches,
                         "labels": labels, "rot": rot})
    st = status()
    return {"ok": True, "pool": pool, "maps": out_maps, "total": total, "located": with_pos, "games": games,
            "season": season, "loading": st["loading"], "error": st["error"]}


# ── Bilan pour le coaching (coaching/_deathmap.md) ───────────────────────────

def _top(counts: dict, total: int, n: int = 6) -> str:
    items = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:n]
    return ", ".join(f"{k} {v} ({round(100 * v / total)} %)" for k, v in items) if total else ""


def report_md(rows: list[dict], pool, now: _dt.date | None = None) -> str:
    """Le bilan de tes morts par map et par zone, en Markdown. Vide s'il n'y a aucune mort localisée."""
    _load_cache()
    pool = list(pool)
    names = pool + sorted({r.get("map") for r in rows if r.get("map") and r.get("map") not in pool})
    blocks, grand, matches = [], 0, 0
    for name in names:
        p = plan(name)
        mine = [r for r in rows if r.get("map") == name and _deaths(r)]
        ds = [(d, r) for r in mine for d in _deaths(r)]
        if not ds:
            continue
        grand += len(ds)
        matches += len(mine)
        lines = [f"## {name} · {len(ds)} mort{'s' if len(ds) > 1 else ''} sur {len(mine)} match{'s' if len(mine) > 1 else ''}", ""]
        if not p:
            lines.append("- Plan de la map pas encore téléchargé : les zones ne sont pas connues.")
            blocks.append("\n".join(lines))
            continue
        zone_of = lambda d: _nearest(p, d[3], d[4]) or "zone inconnue"
        everywhere: dict = {}
        by_side: dict = {1: {}, 2: {}}
        firsts: dict = {}
        sources: dict = {}
        pairs: dict = {}
        early = 0
        for d, _r in ds:
            z = zone_of(d)
            everywhere[z] = everywhere.get(z, 0) + 1
            side = SIDE_CODES.get(d[2], 0)
            if side:
                by_side[side][z] = by_side[side].get(z, 0) + 1
            if len(d) > 7 and d[7]:
                firsts[z] = firsts.get(z, 0) + 1
            if d[1] < 200:
                early += 1
            if len(d) > 6 and d[5] is not None and d[6] is not None:
                src = _nearest(p, d[5], d[6]) or "zone inconnue"
                sources[src] = sources.get(src, 0) + 1
                pairs[f"{z} depuis {src}"] = pairs.get(f"{z} depuis {src}", 0) + 1
        lines.append("- Zones où je meurs le plus : " + _top(everywhere, len(ds)))
        for code in (1, 2):
            n = sum(by_side[code].values())
            if n:
                lines.append(f"- En {SIDES_FR[code]} ({n} morts) : " + _top(by_side[code], n, 5))
        nf = sum(firsts.values())
        if nf:
            lines.append(f"- Premières morts de la manche ({nf}) : " + _top(firsts, nf, 4))
        ns = sum(sources.values())
        if ns:
            lines.append(f"- Où étaient les tueurs ({ns} morts avec la position du tueur) : " + _top(sources, ns, 5))
            lines.append("- Duels perdus les plus fréquents : " + _top(pairs, ns, 5))
        lines.append(f"- Morts dans les 20 premières secondes de la manche : {early} ({round(100 * early / len(ds))} %)")
        blocks.append("\n".join(lines))
    if not grand:
        return ""
    day = now or _dt.date.today()
    head = ["# Deathmap : où je meurs", "",
            f"- Mis à jour le {day.day} {MONTHS[day.month - 1]} {day.year}.",
            f"- {grand} morts localisées sur {matches} matchs (parties à manches, tous modes, tout l'historique).",
            "- Zone = le repère de la map le plus proche de la mort. Les noms sont ceux du jeu, en anglais.",
            "- Pool en cours : " + ", ".join(pool) + ". Les autres maps jouées suivent.",
            "- La carte se regarde sur le dashboard, touche D.", ""]
    return "\n".join(head) + "\n" + "\n\n".join(blocks) + "\n"


if __name__ == "__main__":
    import sys
    ok = refresh(POOL_DEFAULT, force="--force" in sys.argv)
    for m in POOL_DEFAULT:
        p = plan(m)
        print(f"{m:10s} repères {'oui' if p else 'non'} · zones {len((p or {}).get('zones') or []):3d} · image {'oui' if icon_path(m) else 'non'}")
    print("Tout est prêt." if ok else "Il manque des choses (voir au-dessus). Nouvel essai au prochain lancement.")
    if "--bilan" in sys.argv:
        import valorant_source
        print(valorant_source.write_deathmap_report() or "Aucune mort localisée dans l'historique pour l'instant.")
