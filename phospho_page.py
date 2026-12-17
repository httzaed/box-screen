"""La page /phospho : Phospho seul en plein écran, faite aussi pour le téléphone.

La page est `phospho_page.html`. `control_server.py` la sert sur http://127.0.0.1:7420/phospho
(et sur le réseau de la maison : http://<adresse du PC>:7420/phospho).

Le dessin de Phospho vient du dashboard : à l'export du kit (ui/phospho/kit.js, `exportKit`), la page
envoie aussi le dessin entier, un par tenue, avec tous les visages dedans (un seul montré).
Il est rangé dans `phospho_kit/normal.svg` et `phospho_kit/valo.svg`. Tant qu'il manque, la page
prend les images PNG du kit (servies par /jeu/kit/).

Les polices (Oxanium, JetBrains Mono) sont reprises du dashboard, pour ne pas les copier deux fois.

Le vrai Phospho en direct (le « miroir ») : le dashboard envoie à POST /api/phospho/live son dessin entier une fois
(la « clé »), puis, à chaque image, seulement les éléments qui diffèrent de la clé (leurs attributs : bras, visage,
bouche...). La page les reçoit par GET /api/phospho/live (flux d'évènements) et les pose sur la même clé : Phospho
y fait exactement la même chose que sur le dashboard, net à toutes les tailles. Le dashboard n'envoie souvent que si
quelqu'un regarde (`watching()`). Sans image depuis LIVE_AGE secondes (dashboard caché, fermé), la page l'anime seule.

Test : python3 -m unittest test_phospho_page
"""
import hashlib
import json
import re
import threading
import time
from pathlib import Path

ICI = Path(__file__).parent
PAGE = ICI / "phospho_page.html"
DASHBOARD = ICI / "ui" / "tableau" / "polices.css"   # les polices du dashboard (voir ui_assemble.py)
KIT_DIR = ICI / "phospho_kit"

TENUES = ("normal", "valo")
MAX_SVG = 2_000_000
_version = {"cle": None, "v": ""}
_POLICES = re.compile(r"@font-face\{font-family:'(?:Oxanium|JetBrains Mono)'[^}]*\}")
_cache = {"cle": None, "css": ""}

LIVE_AGE = 1.5                  # secondes sans pose : la page reprend son animation à elle
MAX_PATCH = 400_000
_live = {"k": None, "svg": None, "vars": "", "p": {}, "seq": 0, "t": 0.0}
_cond = threading.Condition()
_vu = [0.0]                     # dernier moment où une page /phospho écoutait


def polices():
    """Les règles @font-face d'Oxanium et de JetBrains Mono lues dans ui/tableau/polices.css ("" si rien)."""
    try:
        cle = DASHBOARD.stat().st_mtime_ns
    except OSError:
        return ""
    if _cache["cle"] != cle:
        try:
            texte = DASHBOARD.read_text(encoding="utf-8")
        except OSError:
            return ""
        _cache["cle"], _cache["css"] = cle, "\n".join(_POLICES.findall(texte))
    return _cache["css"]


def palettes():
    """Les couleurs du dashboard (ui/tableau/palettes.css), ou "" si le fichier manque : la page reste verte."""
    try:
        return "\n" + DASHBOARD.with_name("palettes.css").read_text(encoding="utf-8")
    except OSError:
        return ""


def page():
    """Le texte de la page, avec les polices et les palettes du dashboard, ou None si le fichier manque."""
    try:
        html = PAGE.read_text(encoding="utf-8")
    except OSError:
        return None
    html = html.replace("/*POLICES*/", polices() + palettes(), 1)
    return html.replace("/*VERSION*/", hashlib.sha1(html.encode("utf-8")).hexdigest()[:12], 1)


def version():
    """L'empreinte de la page servie maintenant (dans /api/phospho/companion). Une page ouverte avec une autre version se
    recharge : la fenêtre du prompteur reste ouverte quand le launcher redémarre. Recalculée seulement si un fichier change."""
    try:
        cle = [(f.stat().st_mtime_ns, f.stat().st_size) for f in (PAGE, DASHBOARD, DASHBOARD.with_name("palettes.css"))]
    except OSError:
        return ""
    if _version["cle"] != cle:
        m = re.search(r"const PAGE_V = '(\w*)'", page() or "")
        _version.update(cle=cle, v=m.group(1) if m else "")
    return _version["v"]


def save_svg(tenue, data):
    """Range le dessin envoyé par le dashboard. ValueError si ce n'est pas un dessin propre."""
    if tenue not in TENUES:
        raise ValueError("Tenue inconnue.")
    if not isinstance(data, (bytes, bytearray)) or not 0 < len(data) <= MAX_SVG:
        raise ValueError("Dessin vide ou trop gros.")
    texte = bytes(data).decode("utf-8")
    if not _propre_svg(texte):
        raise ValueError("Dessin refusé.")
    KIT_DIR.mkdir(exist_ok=True)
    tmp = KIT_DIR / (tenue + ".svg.tmp")
    tmp.write_text(texte, encoding="utf-8")
    tmp.replace(KIT_DIR / (tenue + ".svg"))


def kit_svg(tenue):
    """Le dessin de la tenue (texte), ou None (tenue inconnue, pas encore envoyé)."""
    if tenue not in TENUES:
        return None
    try:
        return (KIT_DIR / (tenue + ".svg")).read_text(encoding="utf-8")
    except OSError:
        return None


# ── Le vrai Phospho en direct ────────────────────────────────────────────────

def _propre_svg(texte):
    bas = texte.lower()
    return texte.lstrip().startswith("<svg") and "<script" not in bas and "javascript:" not in bas \
        and not re.search(r"\son\w+\s*=", bas)


def _propre_patch(p):
    """Les éléments changés : {numéro: {attribut: valeur}}. Pas d'attribut d'évènement ni de lien javascript."""
    if not isinstance(p, dict):
        raise ValueError("Pose invalide.")
    propre = {}
    for i, attrs in p.items():
        if not str(i).isdigit() or not isinstance(attrs, dict):
            raise ValueError("Pose invalide.")
        for nom, val in attrs.items():
            if not isinstance(nom, str) or not isinstance(val, str) or nom.lower().startswith("on") \
                    or "javascript:" in val.lower():
                raise ValueError("Pose refusée.")
        propre[str(int(i))] = attrs
    return propre


def watching():
    """Quelqu'un regarde-t-il /phospho en ce moment ?"""
    return time.monotonic() - _vu[0] < 5


def live_post(data):
    """Reçoit la clé ou une pose du dashboard. Rend {"watch": bool} (et "cle": True s'il faut renvoyer la clé)."""
    if not isinstance(data, (bytes, bytearray)) or len(data) > MAX_SVG:
        raise ValueError("Envoi trop gros.")
    o = json.loads(bytes(data).decode("utf-8"))
    if not isinstance(o, dict) or not isinstance(o.get("k"), str) or not 0 < len(o["k"]) <= 40:
        raise ValueError("Envoi invalide.")
    vars_ = o.get("vars", "")
    if not isinstance(vars_, str) or len(vars_) > 600 or re.search(r"[<>{}]", vars_):
        raise ValueError("Couleurs invalides.")
    with _cond:
        if "svg" in o:
            if not isinstance(o["svg"], str) or not _propre_svg(o["svg"]):
                raise ValueError("Dessin refusé.")
            _live.update(k=o["k"], svg=o["svg"], vars=vars_, p={}, t=time.monotonic())
        else:
            if o["k"] != _live["k"]:
                return {"watch": watching(), "cle": True}
            if len(data) > MAX_PATCH:
                raise ValueError("Pose trop grosse.")
            _live.update(p=_propre_patch(o.get("p", {})), vars=vars_, t=time.monotonic())
        _live["seq"] += 1
        _cond.notify_all()
    return {"watch": watching()}


def live_messages(attente=2.0, fin=None):
    """Les messages du flux pour une page qui écoute (générateur sans fin, sauf `fin`).

    Premier message, puis à chaque nouvelle clé : {"k", "svg", "p", "vars", "live"}. Ensuite : {"p", "vars", "live"}.
    Rien de neuf pendant `attente` secondes : {"live": bool} (garde la connexion ouverte, dit si c'est figé)."""
    k_vu, seq_vu = None, -1
    while fin is None or not fin():
        _vu[0] = time.monotonic()
        with _cond:
            _cond.wait_for(lambda: _live["seq"] != seq_vu, timeout=attente)
            etat = dict(_live)
        _vu[0] = time.monotonic()
        vivant = etat["svg"] is not None and time.monotonic() - etat["t"] < LIVE_AGE
        if etat["seq"] == seq_vu:
            yield {"live": vivant}
            continue
        seq_vu = etat["seq"]
        if etat["svg"] is None:
            yield {"live": False}
        elif etat["k"] != k_vu:
            k_vu = etat["k"]
            yield {"k": etat["k"], "svg": etat["svg"], "p": etat["p"], "vars": etat["vars"], "live": vivant}
        else:
            yield {"p": etat["p"], "vars": etat["vars"], "live": vivant}


_ecrans = [0]
_ecrans_lock = threading.Lock()


def _compter(delta):
    """Le nombre de pages /phospho ouvertes, montré dans le cadre IPHONE de la console (launcher_console.py)."""
    with _ecrans_lock:
        _ecrans[0] = max(0, _ecrans[0] + delta)
        n = _ecrans[0]
    print("[IPHONE VU] " + (f"Phospho en direct sur {n} écran{'s' if n > 1 else ''}" if n else "Personne ne regarde"))


def live_stream(wfile):
    """Envoie le flux à une page jusqu'à ce qu'elle se déconnecte."""
    _compter(+1)
    try:
        for m in live_messages():
            try:
                wfile.write(b"data: " + json.dumps(m, separators=(",", ":")).encode("utf-8") + b"\n\n")
                wfile.flush()
            except (ConnectionError, BrokenPipeError, OSError):
                return
    finally:
        _compter(-1)
