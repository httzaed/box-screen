"""zapping.py : tes belles actions Valorant, gardées en vidéo et reliées au match.

Hedi appuie lui-même sur Alt+F10 (Instant Replay de NVIDIA) après une belle action. NVIDIA range le clip
dans Videos\\NVIDIA\\<appli>\\. Ce module retrouve chaque clip et le relie au match et à la manche :

1. l'heure de fin du clip : dans le nom du fichier (NVIDIA y écrit l'heure), sinon la date du fichier ;
2. sa durée : lue dans le fichier mp4 lui-même (boîte mvhd), sans ffmpeg ;
3. le match et les manches couvertes : le journal de l'écran (valorant_screen_log.jsonl, une ligne à chaque
   changement du HUD, avec l'heure, le match et la manche) ;
4. ce qui s'est passé : les récaps (valorant_recaps.json) donnent mes kills, mes clutchs, l'arme, la manche
   gagnée ou perdue. Le récap arrive après le match : en attendant, le clip est « en attente ».

Un clip filmé hors de Valorant (bureau, autre jeu) est noté « hors jeu » et pas montré.
Aucune IA, aucun réseau. Les clips ne sont jamais déplacés, renommés ni effacés : ils restent où NVIDIA les met.

Données : zapping.json (hors git). Le dossier surveillé peut se changer dans ce fichier : "dossier".
Routes (control_server.py) : GET /api/zapping (la liste), GET /zapping/<n>.mp4 (la vidéo, avec Range).
Test : python3 -m unittest test_zapping
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import re
import struct
import threading
import time
from pathlib import Path

_HERE = Path(__file__).resolve().parent
DATA_PATH = _HERE / "zapping.json"
SCREEN_LOG = _HERE / "valorant_screen_log.jsonl"
RECAPS = _HERE / "valorant_recaps.json"
DOSSIER_DEFAUT = Path.home() / "Videos" / "NVIDIA"

DUREE_DEFAUT = 60.0      # si la durée du mp4 est illisible
MARGE = 5.0              # secondes ajoutées de chaque côté du clip pour chercher dans le journal
FRAIS = 10.0             # un fichier modifié il y a moins de 10 s est peut-être encore en écriture
PAUSE_SCAN = 15.0        # au plus un passage sur le dossier toutes les 15 s
ATTENTE_MAX = 3 * 86400  # un clip sans récap au bout de 3 jours reste comme il est (manche seulement)
_NOM_HEURE = re.compile(r"(\d{4})\.(\d{2})\.(\d{2}) - (\d{2})\.(\d{2})\.(\d{2})")

_lock = threading.Lock()
_etat = {"scan": 0.0, "data": None}
_cache: dict = {}        # fichier lu -> (clé taille/date, contenu)


# ── Le fichier mp4 ──────────────────────────────────────────────────────────────────────────

def duree_mp4(path) -> float | None:
    """Durée d'un mp4 en secondes, lue dans la boîte moov/mvhd. None si on ne la trouve pas."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            fin = f.tell()
            moov = _boite(f, 0, fin, b"moov")
            if moov is None:
                return None
            mvhd = _boite(f, moov[0], moov[1], b"mvhd")
            if mvhd is None:
                return None
            f.seek(mvhd[0])
            version = f.read(1)[0]
            f.read(3)
            if version == 1:
                f.read(16)
                echelle, duree = struct.unpack(">IQ", f.read(12))
            else:
                f.read(8)
                echelle, duree = struct.unpack(">II", f.read(8))
            return duree / echelle if echelle else None
    except Exception:
        return None


def _boite(f, debut: int, fin: int, nom: bytes):
    """Cherche la boîte `nom` entre debut et fin. Rend (début du contenu, fin de la boîte) ou None."""
    pos = debut
    while pos + 8 <= fin:
        f.seek(pos)
        tete = f.read(8)
        if len(tete) < 8:
            return None
        taille, typ = struct.unpack(">I4s", tete)
        entete = 8
        if taille == 1:
            taille = struct.unpack(">Q", f.read(8))[0]
            entete = 16
        elif taille == 0:
            taille = fin - pos
        if taille < entete:
            return None
        if typ == nom:
            return pos + entete, pos + taille
        pos += taille
    return None


def heure_fin(path, mtime: float) -> float:
    """Heure de fin du clip : celle du nom (« Valorant 2026.12.09 - 18.52.33.02.DVR.mp4 »), sinon la date du fichier."""
    m = _NOM_HEURE.search(Path(path).name)
    if m:
        try:
            return _dt.datetime(*map(int, m.groups())).timestamp()
        except ValueError:
            pass
    return mtime


# ── Ce que Box Screen sait du jeu ───────────────────────────────────────────────────────────

def _lire_cache(path: Path, lire):
    try:
        st = path.stat()
    except OSError:
        return None
    cle = (st.st_size, st.st_mtime)
    old = _cache.get(str(path))
    if old and old[0] == cle:
        return old[1]
    try:
        val = lire(path)
    except Exception:
        val = None
    _cache[str(path)] = (cle, val)
    return val


def _lire_journal(path: Path) -> list:
    """[(heure, match, manche)] pour chaque ligne du journal de l'écran qui a un match, dans l'ordre."""
    out = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"match"' not in line:
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            m, t = d.get("match"), d.get("t")
            if not m or not t:
                continue
            try:
                ts = _dt.datetime.fromisoformat(t).timestamp()
            except ValueError:
                continue
            out.append((ts, str(m), d.get("round")))
    out.sort(key=lambda x: x[0])
    return out


def journal() -> list:
    """Le journal de l'écran, l'ancien (.1) puis l'actuel."""
    out = []
    for p in (SCREEN_LOG.with_suffix(".jsonl.1"), SCREEN_LOG):
        out += _lire_cache(p, _lire_journal) or []
    return out


def recaps() -> dict:
    """match -> récap (valorant_recaps.json)."""
    def lire(p):
        items = (json.loads(p.read_text(encoding="utf-8")) or {}).get("items") or {}
        return {k: (v or {}).get("recap") for k, v in items.items() if isinstance(v, dict)}
    return _lire_cache(RECAPS, lire) or {}


def dans_le_jeu(lignes: list, debut: float, fin: float):
    """Le match et les manches vus pendant [debut, fin]. Rend (match, [manches]) ou (None, [])."""
    vus: dict = {}
    for ts, m, r in lignes:
        if ts < debut:
            continue
        if ts > fin:
            break
        vus.setdefault(m, []).append(r)
    if not vus:
        return None, []
    match = max(vus, key=lambda m: len(vus[m]))
    manches = sorted({r for r in vus[match] if isinstance(r, int)})
    return match, manches


# ── Ce qui s'est passé ──────────────────────────────────────────────────────────────────────

def manche_infos(recap: dict, n: int) -> dict | None:
    """Mes kills, mon clutch, l'arme et le résultat de la manche n (numérotée à partir de 1)."""
    rounds = (recap or {}).get("rounds") or []
    r = next((x for x in rounds if x.get("n") == n), None)
    if r is None:
        return None
    me = recap.get("me") or {}
    vs = next((c.get("vs") for c in me.get("clutches") or [] if c.get("round") == n), None)
    return {"manche": n, "kills": int(r.get("my_kills") or 0), "clutch": vs, "arme": r.get("weapon") or "",
            "gagnee": bool(r.get("win"))}


def _poids(i: dict) -> tuple:
    return ((i["clutch"] or 0) * 10 + i["kills"] * 2 + (20 if i["kills"] >= 5 else 0), i["manche"])


def meilleure_manche(recap: dict, manches: list) -> dict | None:
    """Parmi les manches couvertes par le clip, celle où il s'est passé le plus (clutch, puis kills).
    À égalité, la plus récente : Hedi appuie juste après l'action."""
    infos = [i for i in (manche_infos(recap, n) for n in manches) if i]
    if not infos:
        return None
    return max(infos, key=_poids)


def titre(i: dict | None) -> str:
    """« Clutch 1v2 · 3 kills » ; « Ace » ; « 2 kills » ; « Manche perdue »."""
    if not i:
        return ""
    bouts = []
    if i["kills"] >= 5:
        bouts.append("Ace")
    if i["clutch"]:
        bouts.append(f"Clutch 1v{i['clutch']}")
    if 0 < i["kills"] < 5:
        bouts.append(f"{i['kills']} kill" + ("s" if i["kills"] > 1 else ""))
    if not bouts:
        bouts.append("Manche gagnée" if i["gagnee"] else "Manche perdue")
    return " · ".join(bouts)


def relier(clip: dict, lignes: list, recs: dict, now: float | None = None) -> dict:
    """Remplit match, manches, carte, agent et titre d'un clip. Ne touche pas à son numéro ni au fichier."""
    now = time.time() if now is None else now
    fin = clip["fin"]
    debut = fin - (clip.get("duree") or DUREE_DEFAUT)
    match, manches = dans_le_jeu(lignes, debut - MARGE, fin + MARGE)
    if match is None:
        clip.update({"etat": "hors_jeu", "match": None, "manches": []})
        return clip
    clip.update({"match": match, "manches": manches})
    rec = recs.get(match)
    if not rec:
        clip["etat"] = "attente" if now - fin < ATTENTE_MAX else "sans_recap"
        clip["titre"] = f"Manche {manches[-1]}" if manches else "Valorant"
        return clip
    best = meilleure_manche(rec, manches)
    clip.update({"etat": "pret", "map": rec.get("map") or "", "agent": rec.get("agent") or "",
                 "mode": rec.get("mode") or "", "resultat": rec.get("result") or "",
                 "manche": best["manche"] if best else (manches[-1] if manches else None),
                 "kills": best["kills"] if best else 0, "clutch": best["clutch"] if best else None,
                 "arme": best["arme"] if best else "", "gagnee": best["gagnee"] if best else None,
                 "titre": titre(best) or "Valorant"})
    return clip


# ── Le dossier de NVIDIA et la mémoire ──────────────────────────────────────────────────────

def _charger() -> dict:
    if _etat["data"] is None:
        try:
            d = json.loads(DATA_PATH.read_text(encoding="utf-8"))
            if not isinstance(d, dict) or not isinstance(d.get("clips"), dict):
                raise ValueError
        except Exception:
            d = {"v": 1, "clips": {}, "suivant": 1}
        _etat["data"] = d
    return _etat["data"]


def _ecrire(d: dict) -> None:
    tmp = DATA_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, DATA_PATH)


def dossier(d: dict | None = None) -> Path:
    d = d if d is not None else _charger()
    return Path(d.get("dossier") or DOSSIER_DEFAUT)


def scan(force: bool = False, now: float | None = None) -> dict:
    """Cherche les nouveaux clips et relie ceux qui attendent leur récap. Rend la mémoire."""
    now = time.time() if now is None else now
    with _lock:
        d = _charger()
        if not force and now - _etat["scan"] < PAUSE_SCAN:
            return d
        _etat["scan"] = now
        racine = dossier(d)
        vus = set()
        nouveaux = []
        if racine.is_dir():
            for p in racine.rglob("*.mp4"):
                try:
                    st = p.stat()
                except OSError:
                    continue
                if now - st.st_mtime < FRAIS:
                    continue
                cle = str(p)
                vus.add(cle)
                if cle not in d["clips"]:
                    nouveaux.append((p, st))
        a_relier = [c for k, c in d["clips"].items() if c.get("etat") == "attente" and k in vus]
        change = False
        for k, c in d["clips"].items():
            absent = racine.is_dir() and k not in vus
            if bool(c.get("absent")) != absent:
                c["absent"] = absent
                change = True
        if nouveaux or a_relier:
            lignes, recs = journal(), recaps()
            for p, st in sorted(nouveaux, key=lambda x: x[1].st_mtime):
                clip = {"n": d["suivant"], "fichier": str(p), "nom": p.name, "taille": st.st_size,
                        "fin": heure_fin(p, st.st_mtime), "duree": duree_mp4(p) or DUREE_DEFAUT,
                        "ajoute": round(now)}
                d["suivant"] += 1
                d["clips"][str(p)] = relier(clip, lignes, recs, now)
            for c in a_relier:
                relier(c, lignes, recs, now)
            change = True
        if change:
            try:
                _ecrire(d)
            except Exception as e:
                print(f"[ZAPPING] écriture impossible : {e}")
        attente = {c["match"] for c in d["clips"].values() if c.get("etat") == "attente" and c.get("match")}
    if attente:
        _demander_recaps(attente, now)
    return d


_demandes: dict = {}     # match -> heure de la dernière demande de récap


def a_demander(matchs: set, lignes: list, now: float) -> list:
    """Les matchs finis (plus rien au journal depuis 5 min) dont on n'a pas demandé le récap depuis 1 h."""
    dernier: dict = {}
    for ts, m, _r in lignes:
        if m in matchs:
            dernier[m] = ts
    return sorted(m for m in matchs
                  if now - dernier.get(m, 0) > 300 and now - _demandes.get(m, 0) > 3600)


def _demander_recaps(matchs: set, now: float) -> None:
    """Le récap arrive tout seul après un match compétitif. Pour les autres, on le demande (une fois par heure
    au plus), dans un fil à part : la demande peut prendre 40 s."""
    todo = a_demander(matchs, journal(), now)
    if not todo:
        return
    for m in todo:
        _demandes[m] = now

    def run():
        try:
            import valorant_source
        except Exception:
            return
        for m in todo:
            try:
                valorant_source.recap_for(m)
            except Exception as e:
                print(f"[ZAPPING] récap du match {m[:8]} : {e}")
        _relier_attente()

    threading.Thread(target=run, name="zapping-recaps", daemon=True).start()


def _relier_attente() -> None:
    with _lock:
        d = _charger()
        lignes, recs = journal(), recaps()
        for c in d["clips"].values():
            if c.get("etat") == "attente":
                relier(c, lignes, recs)
        try:
            _ecrire(d)
        except Exception as e:
            print(f"[ZAPPING] écriture impossible : {e}")


def liste(force: bool = False) -> dict:
    """Pour la page : les clips de Valorant, du plus récent au plus ancien."""
    d = scan(force)
    clips = [c for c in d["clips"].values()
             if c.get("etat") in ("pret", "attente", "sans_recap") and not c.get("absent")]
    clips.sort(key=lambda c: c["fin"], reverse=True)
    garde = ("n", "nom", "fin", "duree", "etat", "match", "manches", "manche", "map", "agent", "mode",
             "resultat", "kills", "clutch", "arme", "gagnee", "titre", "taille")
    return {"ok": True, "dossier": str(dossier(d)), "existe": dossier(d).is_dir(),
            "clips": [{k: c.get(k) for k in garde} for c in clips]}


def chemin(n: int) -> Path | None:
    """Le fichier du clip n, s'il existe encore et qu'il est bien dans le dossier surveillé."""
    with _lock:
        d = _charger()
        racine = dossier(d).resolve()
        for c in d["clips"].values():
            if c.get("n") == n:
                p = Path(c["fichier"])
                try:
                    p.resolve().relative_to(racine)
                except (ValueError, OSError):
                    return None
                return p if p.is_file() else None
    return None


def envoyer(handler, n: int) -> None:
    """Envoie le clip n au navigateur, en morceaux, avec Range (pour avancer dans la vidéo)."""
    p = chemin(n)
    if p is None:
        handler._send(404, "text/plain", "Not found")
        return
    taille = p.stat().st_size
    debut, fin = 0, taille - 1
    rng = handler.headers.get("Range") or ""
    m = re.fullmatch(r"bytes=(\d*)-(\d*)", rng.strip())
    partiel = bool(m and (m.group(1) or m.group(2)))
    if partiel:
        if m.group(1):
            debut = int(m.group(1))
            if m.group(2):
                fin = min(int(m.group(2)), taille - 1)
        else:
            debut = max(0, taille - int(m.group(2)))
        if debut > fin:
            handler.send_response(416)
            handler.send_header("Content-Range", f"bytes */{taille}")
            handler.end_headers()
            return
    try:
        handler.send_response(206 if partiel else 200)
        handler.send_header("Content-Type", "video/mp4")
        handler.send_header("Accept-Ranges", "bytes")
        handler.send_header("Content-Length", str(fin - debut + 1))
        if partiel:
            handler.send_header("Content-Range", f"bytes {debut}-{fin}/{taille}")
        handler.end_headers()
        with open(p, "rb") as f:
            f.seek(debut)
            reste = fin - debut + 1
            while reste > 0:
                bloc = f.read(min(1 << 20, reste))
                if not bloc:
                    break
                handler.wfile.write(bloc)
                reste -= len(bloc)
    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
        pass                                   # le navigateur a coupé (il avance dans la vidéo) : normal


if __name__ == "__main__":
    r = liste(force=True)
    print(f"Dossier : {r['dossier']} ({'trouvé' if r['existe'] else 'introuvable'})")
    for c in r["clips"]:
        quand = _dt.datetime.fromtimestamp(c["fin"]).strftime("%d/%m %H:%M")
        print(f"#{c['n']:<3} {quand}  {c.get('map') or '?':<8} manche {c.get('manche') or '?':<3} {c['titre']}  ({c['etat']})")
