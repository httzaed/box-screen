"""Le salon des potes : ils scannent un QR code et jouent avec leur téléphone (14 décembre).

Pour l'instant au blind test (blindtest.py) : les extraits passent sur les enceintes du PC, chacun répond sur
son téléphone, le serveur juge chaque joueur. Le dashboard montre le QR code (touche P pendant que Phospho
prépare les extraits), les joueurs qui arrivent, puis le score de chacun.

Comment on entre :
  - le QR code donne http://<adresse du PC>:7420/salon?c=<code>. Le code (6 lettres) change à chaque lancement
    de Box Screen : quelqu'un du réseau qui ne voit pas l'écran ne peut pas entrer ;
  - le téléphone donne un prénom (16 lettres au plus, pas deux fois le même) et reçoit un jeton gardé dans le
    téléphone (localStorage) : un pote qui recharge la page reste le même joueur ;
  - un joueur est « là » si son téléphone a donné des nouvelles depuis moins de PRESENT s (la page le fait
    toutes les demi-secondes). Hedi peut retirer un joueur depuis le dashboard.

Les scores (prénoms et points, rien d'autre) sont gardés dans salon.json (hors git) : chaque partie, et pour
chaque prénom ses parties, ses victoires, son meilleur score et son total. C'est le « tableau des potes ».

Routes (control_server.py) :
  GET  /salon                    la page du téléphone (salon.html)
  POST /api/salon/rejoindre      {code, nom, t?} → {ok, t, nom}
  GET  /api/salon/moi?t=         l'état pour ce téléphone (partie, manche, score, morceau dévoilé, fin)
  POST /api/salon/reponse        {t, texte} → la réponse jugée
  POST /api/salon/quitter        {t}
  GET  /api/salon                (PC seulement) code, adresse, joueurs, tableau
  GET  /api/salon/qr.svg?ip=     (PC seulement) le QR code
  POST /api/salon/retirer        (PC seulement) {id}

Essai : python3 salon.py (l'adresse et le QR code dans le terminal).
Test : python3 -m unittest test_salon
"""
import hmac
import json
import os
from pathlib import Path
import secrets
import threading
import time
import unicodedata

ROOT = Path(__file__).resolve().parent
FILE = ROOT / "salon.json"

PORT = 7420
LETTRES = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"   # sans I, L, O, 0, 1 : rien à confondre
CODE_N = 6
NOM_MAX = 16
JOUEURS_MAX = 10
PRESENT = 15          # s : un téléphone muet depuis plus longtemps n'est plus « là »
OUBLI = 6 * 3600      # s : un joueur muet depuis 6 h sort du salon (son score reste dans le tableau)
ECART_REPONSE = 0.3   # s : deux réponses d'un même téléphone (pas de rafale)
GARDER = 200          # parties gardées dans le fichier

_lock = threading.Lock()
_salon = {"code": "".join(secrets.choice(LETTRES) for _ in range(CODE_N)), "joueurs": {}}


# ── Prénoms ─────────────────────────────────────────────────────────────────

def nettoyer_nom(nom):
    """Le prénom tel qu'on le montre : espaces resserrés, sans caractères de contrôle ni < >, 16 lettres au plus."""
    texte = "".join(" " if unicodedata.category(ch)[0] == "C" else ch for ch in str(nom or "") if ch not in "<>&\"`")
    texte = " ".join(texte.split())
    return texte[:NOM_MAX].strip()


def plier(nom):
    """Le prénom pour comparer : sans accents ni majuscules (« Léa » = « lea »)."""
    t = unicodedata.normalize("NFKD", nettoyer_nom(nom).casefold())
    return "".join(ch for ch in t if not unicodedata.combining(ch))


# ── Le salon (en mémoire) ───────────────────────────────────────────────────

def code():
    return _salon["code"]


def _menage(now):
    for t in [t for t, j in _salon["joueurs"].items() if now - j["vu"] > OUBLI]:
        del _salon["joueurs"][t]


def rejoindre(code_donne, nom, jeton=None, now=None):
    """Un téléphone entre (ou change de prénom). Renvoie {ok, t, nom} ou {ok: False, message}."""
    now = time.time() if now is None else now
    if not hmac.compare_digest(str(code_donne or "").strip().upper().encode(), _salon["code"].encode()):
        return {"ok": False, "message": "Ce QR code n'est plus le bon. Rescanne celui de l'écran."}
    nom = nettoyer_nom(nom)
    if not plier(nom):
        return {"ok": False, "message": "Il faut un prénom."}
    with _lock:
        _menage(now)
        joueurs = _salon["joueurs"]
        jeton = str(jeton or "")
        moi = joueurs.get(jeton)
        for t, j in joueurs.items():
            if t != jeton and plier(j["nom"]) == plier(nom):
                return {"ok": False, "message": f"« {j['nom']} » est déjà là. Prends un autre prénom."}
        if moi is None:
            if len(joueurs) >= JOUEURS_MAX:
                return {"ok": False, "message": "Le salon est plein (10 joueurs)."}
            jeton = secrets.token_hex(12)
            moi = joueurs[jeton] = {"id": secrets.token_hex(4), "nom": nom, "depuis": now, "vu": now, "rep": 0.0}
        moi["nom"], moi["vu"] = nom, now
        return {"ok": True, "t": jeton, "nom": nom}


def joueur(jeton, now=None):
    """Le joueur de ce jeton (et il est « vu » maintenant), ou None."""
    now = time.time() if now is None else now
    with _lock:
        j = _salon["joueurs"].get(str(jeton or ""))
        if j is not None:
            j["vu"] = now
        return dict(j) if j else None


def peut_repondre(jeton, now=None):
    """Pas plus d'une réponse toutes les ECART_REPONSE s par téléphone."""
    now = time.monotonic() if now is None else now
    with _lock:
        j = _salon["joueurs"].get(str(jeton or ""))
        if j is None or now - j["rep"] < ECART_REPONSE:
            return False
        j["rep"] = now
        return True


def quitter(jeton):
    with _lock:
        return _salon["joueurs"].pop(str(jeton or ""), None) is not None


def retirer(ident):
    """Hedi retire un joueur depuis le dashboard (par son petit numéro, jamais par le jeton)."""
    with _lock:
        for t, j in list(_salon["joueurs"].items()):
            if j["id"] == str(ident or ""):
                del _salon["joueurs"][t]
                return True
    return False


def presents(now=None):
    """[(jeton, prénom)] des téléphones là maintenant, dans l'ordre d'arrivée (pour lancer une partie)."""
    now = time.time() if now is None else now
    with _lock:
        _menage(now)
        return [(t, j["nom"]) for t, j in sorted(_salon["joueurs"].items(), key=lambda kv: kv[1]["depuis"])
                if now - j["vu"] <= PRESENT]


def joueurs(now=None):
    """Pour le dashboard : [{id, nom, la}] (jamais les jetons)."""
    now = time.time() if now is None else now
    with _lock:
        _menage(now)
        return [{"id": j["id"], "nom": j["nom"], "la": now - j["vu"] <= PRESENT}
                for j in sorted(_salon["joueurs"].values(), key=lambda j: j["depuis"])]


# ── L'adresse et le QR code ─────────────────────────────────────────────────

def _rang(ip):
    """Les adresses de la box d'abord (192.168…), puis 10…, puis le reste (WSL, VPN…)."""
    return (0 if ip.startswith("192.168.") else 1 if ip.startswith("10.") else 2, ip)


def adresses():
    try:
        import phospho_https
        ips = phospho_https.adresses()
    except Exception:
        ips = []
    return sorted(ips, key=_rang) or ["127.0.0.1"]


def adresse(k=0, port=PORT):
    """L'adresse à mettre dans le QR code (k : la k-ième adresse du PC, si la première n'est pas la bonne)."""
    ips = adresses()
    return f"http://{ips[k % len(ips)]}:{port}/salon?c={_salon['code']}"


def qr_svg(k=0):
    import qr_code
    return qr_code.svg(adresse(k))


# ── Le tableau des potes (salon.json) ───────────────────────────────────────

def lire():
    try:
        data = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("parties", [])
    data.setdefault("joueurs", {})
    return data


def ecrire(data):
    tmp = FILE.with_name(FILE.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, FILE)


def enregistrer(jeu, classement, maxi=None, now=None):
    """Une partie finie : classement = [{nom, score}] du premier au dernier. Met à jour le tableau.
    Renvoie le tableau de ce jeu."""
    now = time.time() if now is None else now
    classement = [{"nom": nettoyer_nom(c["nom"]), "score": int(c["score"])} for c in classement if nettoyer_nom(c.get("nom"))]
    with _lock:
        data = lire()
        haut = max((c["score"] for c in classement), default=0)
        data["parties"].append({"date": now, "jeu": jeu, "max": maxi, "classement": classement})
        del data["parties"][:-GARDER]
        for c in classement:
            fiche = data["joueurs"].setdefault(plier(c["nom"]), {"nom": c["nom"], "jeux": {}})
            fiche["nom"] = c["nom"]
            s = fiche["jeux"].setdefault(jeu, {"parties": 0, "victoires": 0, "meilleur": 0, "total": 0})
            s["parties"] += 1
            s["total"] += c["score"]
            s["meilleur"] = max(s["meilleur"], c["score"])
            if haut > 0 and c["score"] == haut and len(classement) > 1:
                s["victoires"] += 1
            s["dernier"] = now
        ecrire(data)
    return tableau(jeu)


def tableau(jeu="blindtest", n=10):
    """Les meilleurs de ce jeu : [{nom, meilleur, parties, victoires, moyenne}], meilleur score d'abord."""
    lignes = []
    for fiche in lire()["joueurs"].values():
        s = (fiche.get("jeux") or {}).get(jeu)
        if not s or not s.get("parties"):
            continue
        lignes.append({"nom": fiche["nom"], "meilleur": s["meilleur"], "parties": s["parties"],
                       "victoires": s["victoires"], "moyenne": round(s["total"] / s["parties"], 1)})
    lignes.sort(key=lambda l: (-l["meilleur"], -l["victoires"], -l["moyenne"], plier(l["nom"])))
    return lignes[:n]


def etat(k=0):
    """Pour le dashboard (GET /api/salon)."""
    ips = adresses()
    return {"code": _salon["code"], "adresse": adresse(k), "adresses": len(ips), "joueurs": joueurs(),
            "tableau": tableau()}


# ── La page du téléphone ────────────────────────────────────────────────────

PAGE = ROOT / "salon.html"


def page():
    """salon.html avec les polices du dashboard, ou None si le fichier manque."""
    try:
        html = PAGE.read_text(encoding="utf-8")
    except OSError:
        return None
    try:
        import phospho_page
        polices = phospho_page.polices()
    except Exception:
        polices = ""
    return html.replace("/*POLICES*/", polices, 1)


if __name__ == "__main__":
    import qr_code
    print(f"Le salon des potes : {adresse()}")
    print(f"(autres adresses du PC : {', '.join(adresses()[1:]) or 'aucune'})")
    print(qr_code.texte_console(adresse()))
    print("Tableau du blind test :")
    for k, l in enumerate(tableau(), 1):
        print(f"  {k}. {l['nom']} : {l['meilleur']} points ({l['parties']} parties, {l['victoires']} victoires)")
