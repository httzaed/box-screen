"""La ville de Phospho : ce que les quartiers de l'écran de la ville lisent (touche Y, PLAN_VILLE.md).

Sans IA ni réseau. GET /api/ville (control_server.py) renvoie etat(). Chaque partie a sa « version » : la page ne
redessine un quartier que si sa version change.

Pour l'instant : le quartier des artistes (étape 4), l'arène (étape 6), la mairie (étape 7, en simple), le boulevard
(étape 9) et les jardins (étape 10). Les autres quartiers arrivent avec leurs étapes.

Le quartier des artistes : une tour par artiste, pour tes plus écoutés (TOURS parcelles, écoutes nettoyées comme le
Wrapped). Une parcelle est réservée au meilleur nouvel artiste (première écoute il y a moins de NOUVEAU_J jours) : sa tour
est en chantier, avec une grue. Chaque tour garde sa parcelle (ville.json) : une parcelle ne change d'artiste que quand un
artiste sort du classement et qu'un autre y entre.
  - hauteur : racine carrée des écoutes, de 0 (la moins écoutée des tours) à 1 (la plus écoutée) ;
  - lumière : la part des fenêtres allumées, selon la dernière écoute (moitié moins tous les DEMI_VIE_J jours) ;
  - état : « mois » (l'artiste du mois de Phospho, phospho_gouts.json : tour toute allumée), « chantier »,
    « oublie » (pas écouté depuis OUBLIE_J jours : éteinte, du lierre), sinon « normal ».

L'arène : la statue de ton agent du mois devant l'entrée (le même que la figurine de la chambre,
phospho_chambre.figurine) et un drapeau sur le toit pour chaque montée de rang. Une montée de rang : en compétitive, un
match où tu dépasses ton meilleur rang de l'acte (le premier match de l'acte, le placement, ne compte pas ; un aller-retour
Or 1 / Or 2 ne plante pas un drapeau à chaque fois). Les drapeaux sont gardés dans ville.json, jamais effacés. Ce qui
bouge pendant un match (projecteurs, foule, score, feu d'artifice) vient de la page (/api/valorant, toutes les 3 s).

La mairie : l'arrêté du jour, sur le panneau devant elle. Un par jour (la journée commence à 6 h, comme celle de
Phospho), dans l'ordre de phospho_ville.toml, puis on recommence. Son numéro monte d'un chaque jour (ville.json).
Pour l'instant c'est tout : plus tard, le visage de Phospho au fronton, l'arrêté lu au briefing, l'arrêté qui se voit en ville.

Le boulevard : le kiosque à musique (le numéro de la dernière leçon de thérémine ; le matin qui suit une leçon, de 6 h à
13 h, Phospho y joue) et l'atelier de couture (un mannequin sous un drap tant qu'il coud, phospho_dressing). Le cinéma et
la tenue en vitrine viennent de la page.

Les jardins : ils poussent avec les jours de musique d'affilée. Chaque jour de musique qui suit un jour de musique les
fait pousser d'un cran (pousse) ; une série cassée, ils arrêtent de pousser, ils ne meurent pas (le compte ne descend
jamais). La série en cours est sur le panneau du jardin. L'allée des disques d'or : un disque pour chaque numéro 1 du
classement du dimanche (phospho_classement), comme le mur de la chambre.

Essai : python3 ville.py   (les tours, de gauche à droite, puis l'arène et l'arrêté du jour)
"""
import hashlib
import json
import os
import time
import tomllib
import unicodedata
from datetime import datetime, timedelta
from collections import Counter
from pathlib import Path

import etapes
import phospho_chambre
import phospho_classement
import wrapped

ROOT = Path(__file__).resolve().parent
FICHIER = ROOT / "ville.json"            # les parcelles (hors git)
GOUTS = ROOT / "phospho_gouts.json"      # l'artiste du mois de Phospho
VALO_HIST = ROOT / "valorant_history.json"  # tes matchs (rang, agent)
ARRETES = ROOT / "phospho_ville.toml"       # les arrêtés du jour, écrits à l'avance

TOURS = 11              # parcelles du quartier des artistes (de gauche à droite)
MIN_ECOUTES = 10        # pour avoir une tour
NOUVEAU_J = 14          # première écoute plus récente : nouvel artiste, sa tour est en chantier
NOUVEAU_MIN = 3         # écoutes pour qu'un nouvel artiste ait son chantier
OUBLIE_J = 60           # pas écouté depuis : la tour s'éteint (même règle que les extraits oubliés)
DEMI_VIE_J = 7          # la lumière d'une tour baisse de moitié tous les 7 jours sans écoute
NOM_MAX = 15            # lettres au plus sur l'enseigne (police en pixels de 3 x 5)
CACHE_S = 60            # etat() est recalculé au plus une fois par minute
DRAPEAUX_MAX = 24       # drapeaux sur le toit de l'arène (les plus récents ; tous restent dans ville.json)
ARRETE_MAX = 110        # lettres au plus sur le panneau de la mairie (5 lignes de 23)
DEBUT_JOUR_H = 6        # la journée de Phospho commence à 6 h

_cache = {"t": 0.0, "etat": None}


def nom_pixel(nom):
    """Le nom tel que l'enseigne peut l'écrire : capitales sans accent, chiffres, espace, point, tiret. Coupé à NOM_MAX
    lettres, à la fin d'un mot si possible."""
    s = unicodedata.normalize("NFD", str(nom or "")).encode("ascii", "ignore").decode().upper().replace("$", "S")
    s = "".join(c if c.isalnum() or c in " .-" else " " for c in s)
    s = " ".join(s.split())
    if len(s) <= NOM_MAX:
        return s
    mots, out = s.split(" "), ""
    for m in mots:
        if len((out + " " + m).strip()) > NOM_MAX:
            break
        out = (out + " " + m).strip()
    return out or s[:NOM_MAX]


def _lire(path, defaut):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaut


def _ecrire(path, data):
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def artiste_du_mois():
    """La clé de l'artiste du mois de Phospho, ou None."""
    a = (_lire(GOUTS, {}) or {}).get("artiste_du_mois") or {}
    return a.get("ak") or None


def _parcelles(choisis, anciennes):
    """Garde chaque artiste sur sa parcelle. Les parcelles libérées vont aux nouveaux venus, dans l'ordre du classement."""
    garde = [ak if ak in choisis else None for ak in (list(anciennes) + [None] * TOURS)[:TOURS]]
    for ak in choisis:
        if ak not in garde and None in garde:
            garde[garde.index(None)] = ak
    return garde


def artistes(now=None, rows=None, mois=None, fichier=None):
    """Le quartier des artistes : {"version", "tours": [...] dans l'ordre des parcelles, "candidats"}.

    rows : écoutes déjà nettoyées (wrapped._prepare) ; mois : clé de l'artiste du mois ; fichier : ville.json (essais).
    """
    now = time.time() if now is None else now
    rows = wrapped._prepare(wrapped.load_history()) if rows is None else rows
    mois = artiste_du_mois() if mois is None else mois
    fichier = FICHIER if fichier is None else fichier
    n, nom, premiere, derniere = Counter(), {}, {}, {}
    for r in rows:
        ak = r.get("ak")
        if not ak or not r.get("t"):
            continue
        n[ak] += 1
        nom.setdefault(ak, Counter())[r.get("a") or ak] += 1
        premiere[ak] = min(premiere.get(ak, r["t"]), r["t"])
        derniere[ak] = max(derniere.get(ak, r["t"]), r["t"])
    jours = lambda t: (now - t) / 86400
    nouveaux = [ak for ak in n if jours(premiere[ak]) < NOUVEAU_J and n[ak] >= NOUVEAU_MIN]
    chantier = max(nouveaux, key=lambda k: (n[k], derniere[k]), default=None)
    classes = [ak for ak in sorted(n, key=lambda k: (-n[k], premiere[k])) if n[ak] >= MIN_ECOUTES and ak != chantier]
    choisis = classes[:TOURS - 1] + ([chantier] if chantier else classes[TOURS - 1:TOURS])
    data = _lire(fichier, {}) or {}
    places = _parcelles(choisis, data.get("parcelles") or [])
    if places != data.get("parcelles"):
        data["parcelles"] = places
        try:
            _ecrire(fichier, data)
        except OSError as e:
            print(f"[VILLE] parcelles non enregistrées ({type(e).__name__})", flush=True)
    hauts = [n[ak] ** .5 for ak in places if ak]
    bas_h, haut_h = (min(hauts), max(hauts)) if hauts else (0, 1)
    tours = []
    for i, ak in enumerate(places):
        if not ak:
            continue
        d = jours(derniere[ak])
        etat = ("chantier" if ak == chantier else "mois" if ak == mois else "oublie" if d >= OUBLIE_J else "normal")
        tours.append({
            "parcelle": i, "ak": ak, "artiste": nom[ak].most_common(1)[0][0], "nom": nom_pixel(nom[ak].most_common(1)[0][0]),
            "ecoutes": n[ak], "hauteur": round((n[ak] ** .5 - bas_h) / ((haut_h - bas_h) or 1), 3),
            "lumiere": round(max(.08, .5 ** (d / DEMI_VIE_J)) if etat != "oublie" else 0, 2), "etat": etat,
            "jours": round(d, 1),
        })
    # La version ne change que si ce qui se voit change (pas « jours », qui bouge à chaque seconde)
    vu = [[t["parcelle"], t["nom"], t["hauteur"], t["lumiere"], t["etat"]] for t in tours]
    version = hashlib.sha1(json.dumps(vu).encode()).hexdigest()[:10]
    return {"version": version, "tours": tours, "candidats": len([ak for ak in n if n[ak] >= MIN_ECOUTES])}


def montees(rows):
    """Les montées de rang de l'historique Valorant (rows : les matchs, dict ou liste), du plus ancien au plus récent :
    [{"id", "at" (secondes), "tier"}]. En compétitive seulement ; par acte, chaque match qui dépasse le meilleur rang de
    l'acte (le premier match de l'acte ne compte pas)."""
    matchs = []
    for r in (rows.values() if isinstance(rows, dict) else rows if isinstance(rows, list) else []):
        if not isinstance(r, dict) or str(r.get("mode") or "").lower() != "competitive":
            continue
        at, tier = phospho_chambre._quand(r.get("at")), r.get("tier")
        if at is None or not isinstance(tier, int) or isinstance(tier, bool) or tier < 3:
            continue
        matchs.append((at, str(r.get("id") or at), r.get("season_id") or r.get("season") or "", tier))
    out, meilleur = [], {}
    for at, mid, acte, tier in sorted(matchs):
        if acte not in meilleur:
            meilleur[acte] = tier
        elif tier > meilleur[acte]:
            meilleur[acte] = tier
            out.append({"id": mid, "at": round(at), "tier": tier})
    return out


def arene(now=None, hist=None, fichier=None):
    """L'arène : {"version", "statue": {"agent", "nom", "slug"} ou None, "drapeaux": [{"tier", "at"}] du plus ancien au plus
    récent (DRAPEAUX_MAX au plus), "montees" : combien en tout}.

    hist : valorant_history.json déjà lu ; fichier : ville.json (essais)."""
    now = time.time() if now is None else now
    hist = _lire(VALO_HIST, {}) if hist is None else hist
    rows = (hist or {}).get("rows") if isinstance(hist, dict) else None
    fichier = FICHIER if fichier is None else fichier
    fig = phospho_chambre.figurine(rows or {}, now)
    statue = {"agent": fig["agent"], "nom": nom_pixel(fig["agent"]), "slug": fig["slug"]} if fig else None
    data = _lire(fichier, {}) or {}
    gardes = data.get("drapeaux") if isinstance(data.get("drapeaux"), dict) else {}
    neufs = {m["id"]: {"at": m["at"], "tier": m["tier"]} for m in montees(rows or {}) if m["id"] not in gardes}
    if neufs:
        data["drapeaux"] = {**gardes, **neufs}
        try:
            _ecrire(fichier, data)
        except OSError as e:
            print(f"[VILLE] drapeaux non enregistrés ({type(e).__name__})", flush=True)
    tous = sorted((d for d in {**gardes, **neufs}.values() if isinstance(d, dict)), key=lambda d: d.get("at") or 0)
    drapeaux = [{"tier": d.get("tier"), "at": d.get("at")} for d in tous[-DRAPEAUX_MAX:]]
    vu = [statue and statue["nom"], [d["tier"] for d in drapeaux]]
    return {"version": hashlib.sha1(json.dumps(vu).encode()).hexdigest()[:10], "statue": statue, "drapeaux": drapeaux,
            "montees": len(tous)}


def texte_pixel(texte, n=ARRETE_MAX):
    """Un texte tel que le panneau peut l'écrire : capitales sans accent, chiffres, espace et . - ' , : ! ?"""
    s = unicodedata.normalize("NFD", str(texte or "").replace("’", "'")).encode("ascii", "ignore").decode().upper()
    s = "".join(c if c.isalnum() or c in " .-',:!?" else " " for c in s)
    return " ".join(s.split())[:n].strip()


_arretes = {"mtime": None, "liste": [], "brut": []}


def arretes(path=None):
    """Les arrêtés de phospho_ville.toml (relus si le fichier change), en texte pour le panneau. Leur texte d'origine
    (avec les accents, pour la page /phospho) est dans _arretes["brut"], dans le même ordre."""
    path = Path(path or ARRETES)
    try:
        mtime = path.stat().st_mtime
        if mtime != _arretes["mtime"] or path != _arretes.get("path"):
            data = tomllib.loads(path.read_text(encoding="utf-8"))
            paires = [(texte_pixel(a.get("texte")), " ".join(str(a.get("texte")).split())) for a in data.get("arrete") or []
                      if isinstance(a, dict) and texte_pixel(a.get("texte"))]
            _arretes.update(mtime=mtime, path=path, liste=[p for p, _ in paires], brut=[b for _, b in paires])
    except (OSError, tomllib.TOMLDecodeError) as e:
        print(f"[VILLE] arrêtés illisibles ({type(e).__name__})", flush=True)
        _arretes.update(mtime=None, liste=[], brut=[])
    return _arretes["liste"]


def mairie(now=None, fichier=None, liste=None):
    """La mairie : {"version", "numero", "texte" (pour le panneau), "phrase" (le texte d'origine)}, l'arrêté du jour. Le
    numéro monte d'un chaque jour (ville.json)."""
    now = time.time() if now is None else now
    fichier = FICHIER if fichier is None else fichier
    brut = None
    if liste is None:
        liste = arretes()
        brut = _arretes.get("brut") if len(_arretes.get("brut") or []) == len(liste) else None
    brut = brut or liste
    jour = datetime.fromtimestamp(now - DEBUT_JOUR_H * 3600).strftime("%Y-%m-%d")
    data = _lire(fichier, {}) or {}
    m = data.get("mairie") if isinstance(data.get("mairie"), dict) else {}
    numero = m.get("numero") if isinstance(m.get("numero"), int) and m.get("numero") > 0 else 0
    if m.get("jour") != jour:
        numero += 1
        data["mairie"] = {"jour": jour, "numero": numero}
        try:
            _ecrire(fichier, data)
        except OSError as e:
            print(f"[VILLE] arrêté non enregistré ({type(e).__name__})", flush=True)
    texte = liste[(numero - 1) % len(liste)] if liste else ""
    phrase = brut[(numero - 1) % len(brut)] if brut else ""
    return {"version": hashlib.sha1(json.dumps([numero, texte]).encode()).hexdigest()[:10], "numero": numero, "texte": texte,
            "phrase": phrase}


KIOSQUE_H = (6, 13)       # Phospho joue au kiosque le matin qui suit une leçon de thérémine
KIOSQUE_LECON_H = 14      # une leçon de moins de 14 h : c'est celle de la nuit


def boulevard(now=None, theremine=None, dressing=None):
    """Le boulevard : {"version", "lecons", "kiosque", "couture"}. theremine, dressing : leurs view() (essais)."""
    now = time.time() if now is None else now
    try:
        if theremine is None:
            import phospho_theremine
            theremine = phospho_theremine.view(now)
    except Exception as e:
        print(f"[VILLE] thérémine illisible ({type(e).__name__})", flush=True)
        theremine = {}
    try:
        if dressing is None:
            import phospho_dressing
            dressing = phospho_dressing.view(now)
    except Exception as e:
        print(f"[VILLE] dressing illisible ({type(e).__name__})", flush=True)
        dressing = {}
    lecons = theremine.get("lecons") if isinstance(theremine, dict) and isinstance(theremine.get("lecons"), int) else 0
    show = (theremine or {}).get("spectacle") if isinstance(theremine, dict) else None
    at = show.get("at") if isinstance(show, dict) and isinstance(show.get("at"), (int, float)) else None
    heure = datetime.fromtimestamp(now).hour
    kiosque = bool(at and 0 <= now - at < KIOSQUE_LECON_H * 3600 and KIOSQUE_H[0] <= heure < KIOSQUE_H[1])
    couture = bool(isinstance(dressing, dict) and dressing.get("couture"))
    vu = [lecons, kiosque, couture]
    return {"version": hashlib.sha1(json.dumps(vu).encode()).hexdigest()[:10], "lecons": lecons, "kiosque": kiosque, "couture": couture}


DISQUES_MAX = 12          # disques d'or dans l'allée (les plus récents)


def jardins(now=None, rows=None, disques=None):
    """Les jardins : {"version", "pousse", "serie", "disques": [{"artiste", "titre"}] du plus vieux au plus récent}.
    rows : l'historique déjà préparé (wrapped._prepare) ; disques : les numéros 1 (essais)."""
    now = time.time() if now is None else now
    rows = wrapped._prepare(wrapped.load_history()) if rows is None else rows
    jours = {etapes.jour(x["t"]) for x in rows if isinstance(x, dict) and isinstance(x.get("t"), (int, float))}
    pousse = sum(1 for j in jours if j - timedelta(days=1) in jours)
    auj = etapes.jour(now)
    serie = etapes.serie(jours, auj) or etapes.serie(jours, auj - timedelta(days=1))   # aujourd'hui pas encore écouté : la série tient
    if disques is None:
        try:
            disques = phospho_classement.lire().get("or") or []
        except Exception as e:
            print(f"[VILLE] classement illisible ({type(e).__name__})", flush=True)
            disques = []
    liste = [{"artiste": nom_pixel(d.get("artiste") or d.get("artist") or ""), "titre": nom_pixel(d.get("titre") or d.get("title") or "")}
             for d in disques if isinstance(d, dict)][-DISQUES_MAX:]
    vu = [pousse, serie, liste]
    return {"version": hashlib.sha1(json.dumps(vu).encode()).hexdigest()[:10], "pousse": pousse, "serie": serie, "disques": liste}


def etat(now=None):
    """Tout ce que l'écran de la ville lit (GET /api/ville). Gardé une minute."""
    now = time.time() if now is None else now
    if _cache["etat"] is not None and 0 <= now - _cache["t"] < CACHE_S:
        return _cache["etat"]
    rows = wrapped._prepare(wrapped.load_history())
    out = {"artistes": artistes(now, rows), "arene": arene(now), "mairie": mairie(now), "boulevard": boulevard(now),
           "jardins": jardins(now, rows)}
    _cache.update(t=now, etat=out)
    return out


def main():
    a = artistes()
    print(f"Quartier des artistes : {len(a['tours'])} tours sur {TOURS} parcelles ({a['candidats']} artistes à {MIN_ECOUTES} écoutes ou plus)")
    for t in a["tours"]:
        print(f"  {t['parcelle'] + 1:>2}. {t['artiste'][:28]:<28} {t['ecoutes']:>4} écoutes · hauteur {t['hauteur']:.2f}"
              f" · lumière {t['lumiere']:.2f} · {t['etat']} (dernière écoute il y a {t['jours']} j)")
    ar = arene()
    st = ar["statue"]
    print(f"Arène : statue de {st['agent']} (ton agent du mois)" if st else "Arène : pas de statue (aucun match ce mois-ci)")
    print(f"  {ar['montees']} montées de rang, {len(ar['drapeaux'])} drapeaux sur le toit")
    m = mairie()
    print(f"Mairie : arrêté n° {m['numero']} : {m['texte']}")
    jd = jardins()
    print(f"Jardins : {jd['pousse']} jours de pousse, série en cours {jd['serie']} jours, {len(jd['disques'])} disques d'or")
    b = boulevard()
    print(f"Boulevard : {b['lecons']} leçons de thérémine" + (", Phospho joue au kiosque" if b["kiosque"] else "")
          + (", un mannequin sous un drap à l'atelier" if b["couture"] else ""))


if __name__ == "__main__":
    main()
