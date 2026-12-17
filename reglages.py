"""La page de réglages du dashboard (touche U, 11 décembre).

Ce qui ne se réglait qu'en ouvrant un fichier JSON, rangé au même endroit, en sept parties : couleur du
dashboard, voix, réveil, cerveau (Claude), LED, yeux (la caméra 4K), ménage (la caméra du salon).

Chaque réglage reste dans son fichier et passe par le module qui le possède :
  dashboard       dashboard.json, lu par couleurs.py (les palettes sont dans ui/tableau/palettes.css)
  voix et réveil  phospho_voice.configure  (phospho_voice.json)
  cerveau         phospho_llm.configure    (phospho_llm.json)
  LED             led_fans.set_cfg         (led_config.json)
  yeux            phospho_vue.json, relu tout seul par phospho_vue.reglages() quand il change
  ménage          menage_reglages.json, relu tout seul par menage.reglages() quand il change
Rien ne demande de relancer le launcher. Seul le nom de la caméra des yeux attend le prochain allumage (O).

Jamais de secret : la clé de Claude (et celle de HenrikDev) n'est ni lue ici ni envoyée. La page sait
seulement si la clé de Claude est là (phospho_llm.status()).

Les couleurs, modes, vitesses et luminosité des LED restent dans le panneau LED du dashboard ; les réglages
déjà dans le panneau Journal (micro, voix, volume...) y restent aussi : la page les reprend, mêmes fichiers.

Routes (le PC seulement) : GET /api/reglages, POST /api/reglages {"cle": "voix.volume", "valeur": 0.7},
et POST /api/reglages {"essai": "voix"} (bouton « Écouter sa voix » : il dit une phrase avec sa voix réglée).
Page : ui/reglages/. Test : python3 -m unittest test_reglages
"""
import ast
import json
import os
import random
import re
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VISAGE = ROOT / "vue" / "mon_visage.npy"        # les empreintes du visage de Hedi (vue_visage.py), comptées ici

PARTIES = (
    ("dashboard", "Couleur", "Le dashboard, ses pièces et Phospho. En mode Valorant, le rouge reste.", "dashboard.json"),
    ("voix", "Voix", "Comment Phospho te parle", "phospho_voice.json"),
    ("reveil", "Réveil", "Comment il t'écoute", "phospho_voice.json"),
    ("cerveau", "Cerveau", "Qui écrit ses phrases et ses réponses", "phospho_llm.json"),
    ("led", "LED", "Ce que le panneau LED ne règle pas", "led_config.json"),
    ("yeux", "Yeux", "La caméra 4K face à toi", "phospho_vue.json"),
    ("menage", "Ménage", "La caméra du salon", "menage_reglages.json"),
)
NOMS_VOIX = {"fr_FR-tom-medium": "Tom", "fr_FR-siwis-medium": "Siwis"}
SEUILS_REVEIL = [0.0] + [round(0.40 + 0.05 * i, 2) for i in range(11)]       # 0 : celui appris avec le modèle
TEXTE = re.compile(r"[\w .()+\-]{1,40}")
ESSAIS_VOIX = ("Voilà ma voix. Ça te va, Hedi ?", "Un, deux, un, deux. Tu m'entends bien, Hedi ?",
               "C'est comme ça que tu me veux, Hedi ?")
_lock = threading.Lock()


def _r(cle, nom, sorte, aide="", src=None, champ=None, **plus):
    partie = cle.split(".")[0]
    return {"cle": cle, "partie": partie, "nom": nom, "sorte": sorte, "aide": aide,
            "src": src or partie, "champ": champ or cle.split(".", 1)[1], **plus}


REGLAGES = [
    # ── Dashboard ──
    _r("dashboard.couleur", "Couleur du dashboard", "choix",
       "En mode Valorant, le rouge reste.", "dashboard", format="palette"),
    # ── Voix ──
    _r("voix.spoken", "Réponse à voix haute", "oui_non", "Non : il te répond seulement dans sa bulle.", "voix"),
    _r("voix.voice", "Sa voix", "choix", "Les deux voix Piper installées.", "voix",
       choix=[[v, n] for v, n in NOMS_VOIX.items()], depend="voix.spoken"),
    _r("voix.radio", "Timbre robotique", "oui_non", "Un petit grain de vieux poste sur sa voix.", "voix",
       depend="voix.spoken"),
    _r("voix.volume", "Volume", "nombre", "", "voix", mini=0, maxi=1, pas=0.05, format="pourcent",
       depend="voix.spoken"),
    _r("voix.sourdine", "Baisser la musique quand il parle", "oui_non",
       "Pendant qu'il t'écoute et te répond, la musique descend à 30 %, puis remonte.", "voix"),
    _r("voix.lipsync_ms", "Bouche et voix", "nombre",
       "Plus haut : sa bouche bouge plus tard. Si elle part avant sa voix, monte ; si elle part après, baisse.",
       "voix", mini=-250, maxi=500, pas=10, entier=True, unite="ms", depend="voix.spoken"),
    # ── Réveil ──
    _r("reveil.enabled", "Ctrl + Maj + Espace", "oui_non", "Le raccourci pour lui parler sans dire son nom.", "voix"),
    _r("reveil.wake", "Réveil par « Phospho »", "oui_non",
       "Le micro reste ouvert pour repérer son nom, en mémoire seulement. Coupé en partie compétitive.", "voix"),
    _r("reveil.wake_seuil", "Exigence du réveil", "choix",
       "Auto : celle apprise avec le modèle. Plus haut : moins de faux réveils, mais il faut dire « Phospho » "
       "plus net.", "voix", choix=[[v, "auto" if v == 0 else f"{v:.2f}".replace(".", ",")] for v in SEUILS_REVEIL],
       depend="reveil.wake"),
    _r("reveil.suite", "Fenêtre de réponse", "oui_non",
       "Après sa réponse, il t'écoute encore un peu sans que tu dises « Phospho ».", "voix"),
    _r("reveil.suite_s", "Durée de la fenêtre", "nombre", "", "voix", mini=2, maxi=15, pas=1, entier=True,
       unite="s", depend="reveil.suite"),
    # ── Cerveau ──
    _r("cerveau.enabled", "Phrases écrites par l'IA", "oui_non",
       "Non : plus d'IA du tout, seulement ses phrases écrites à l'avance.", "cerveau"),
    _r("cerveau.local", "Cerveau local d'abord", "oui_non",
       "Oui : le modèle de la 4090 répond au quotidien, Claude garde les questions difficiles. "
       "Non : Claude d'abord, comme avant.", "cerveau", depend="cerveau.enabled"),
    _r("cerveau.claude", "Claude", "oui_non", "Non : Ollama seul, rien ne sort du PC.", "cerveau",
       depend="cerveau.enabled"),
    _r("cerveau.claude_model", "Modèle de Claude", "choix",
       "Prix pour un million de tokens lus / écrits : Haiku 0,10 / 0,50 $, Sonnet 2 / 10 $, Opus 4 / 20 $.",
       "cerveau", depend="cerveau.claude"),
    _r("cerveau.claude_daily", "Appels à Claude par jour", "nombre",
       "Au-delà, Ollama prend le relais jusqu'à minuit. Contre un bug qui tournerait en boucle.", "cerveau",
       mini=0, maxi=1000, pas=25, entier=True, unite="appels", depend="cerveau.claude"),
    _r("cerveau.claude_outils", "Claude fouille tes données", "oui_non",
       "Pour répondre, il peut chercher dans ta musique, tes matchs et ton PC. Chaque recherche coûte un appel.",
       "cerveau", depend="cerveau.claude"),
    _r("cerveau.internet", "Internet", "oui_non",
       "Claude cherche sur le web quand ta question en a besoin. 1 centime de dollar par recherche, plus la lecture.",
       "cerveau", depend="cerveau.claude"),
    _r("cerveau.internet_max", "Recherches par jour", "nombre", "Au-delà, il dit qu'il a fini pour aujourd'hui.", "cerveau",
       mini=0, maxi=100, pas=5, entier=True, unite="recherches", depend="cerveau.internet"),
    _r("cerveau.carnet", "Il retient ce que tu lui dis", "oui_non",
       "Ses notes restent sur le PC. « Phospho, oublie ça » en retire une. Non : il ne note rien et ne s'en sert pas.",
       "cerveau", depend="cerveau.enabled"),
    _r("cerveau.ollama", "Modèle de secours (Ollama)", "choix", "Le petit secours quand ni le local ni Claude ne répondent.", "cerveau",
       depend="cerveau.enabled"),
    # ── LED ──
    _r("led.keyboard_enabled", "Clavier G915", "oui_non", "Non : Box Screen n'envoie plus de couleurs au clavier.",
       "led"),
    _r("led.win_flames", "Flammes des victoires", "oui_non",
       "Sur les ventilateurs, après 3 victoires de suite à Valorant.", "led"),
    _r("led.case_length", "Ruban du boîtier", "nombre", "La part du ruban du boîtier qui s'allume.", "led",
       mini=0.1, maxi=1, pas=0.05, format="pourcent"),
    # ── Yeux ──
    _r("yeux.photos", "Demandes de photo", "oui_non",
       "Non : il ne t'en demande plus jamais. Son regard (O) reste.", "vue"),
    _r("yeux.decalage", "Où tu es", "nombre",
       "Ses yeux te cherchent de ce côté du dashboard.", "vue",
       mini=-1, maxi=1, pas=0.05, format="cote"),
    _r("yeux.seuil", "Reconnaissance de ton visage", "nombre",
       "Plus haut : plus strict. 0,60 de base (ta photo sur un téléphone : 0,36).", "vue",
       mini=0.4, maxi=0.9, pas=0.05, format="decimal"),
    _r("yeux.pouls", "Ton pouls en match", "oui_non",
       "Regard allumé (O), la caméra lit ton pouls, aussi en partie, et seulement lui : ton cœur dans le récap.", "vue"),
    _r("yeux.camera", "Caméra", "texte", "Un bout de son nom, lu au prochain allumage (O).", "vue"),
    # ── Ménage ──
    _r("menage.actif", "Ménage", "oui_non",
       "Non : plus de photo du salon, Phospho n'en parle plus et sa chambre redevient rangée.", "menage"),
    _r("menage.heures", "Un relevé toutes les", "nombre", "Seulement Valorant fermé et la pièce éclairée.", "menage",
       mini=1, maxi=12, pas=1, entier=True, unite="h", depend="menage.actif"),
    _r("menage.camera", "Caméra du salon", "texte", "Un bout de son nom.", "menage", depend="menage.actif"),
]
PAR_CLE = {r["cle"]: r for r in REGLAGES}
PUBLIC = ("cle", "partie", "nom", "sorte", "aide", "mini", "maxi", "pas", "entier", "unite", "format", "depend")


# ── Les modules qui possèdent chaque réglage (importés à la demande : les tests les remplacent) ──

def _module(nom):
    if nom == "voix":
        import phospho_voice
        return phospho_voice
    if nom == "cerveau":
        import phospho_llm
        return phospho_llm
    if nom == "led":
        import led_fans
        return led_fans
    if nom == "vue":
        import phospho_vue
        return phospho_vue
    if nom == "menage":
        import menage
        return menage
    if nom == "dashboard":
        import couleurs
        return couleurs
    raise ValueError(nom)


def _lire(r):
    mod = _module(r["src"])
    if r["src"] == "voix":
        return mod.settings.get(r["champ"])
    if r["src"] == "cerveau":
        s = mod.settings()
        return (list(s.get("models") or []) or [None])[0] if r["champ"] == "ollama" else s.get(r["champ"])
    if r["src"] == "led":
        return mod.get_cfg().get(r["champ"])
    return mod.reglages().get(r["champ"])


def _nom_claude(model):
    """« claude-sonnet-5-5 » → « Sonnet 5.5 »."""
    parts = str(model).split("-")
    return " ".join([parts[1].capitalize(), ".".join(parts[2:])]).strip() if len(parts) > 2 else str(model)


def _choix(r, valeur=None):
    """Les choix possibles, [[valeur, nom]]. Une valeur actuelle hors liste y est ajoutée (on ne la perd pas)."""
    if r["cle"] == "cerveau.claude_model":
        choix = [[m, _nom_claude(m)] for m in _module("cerveau").CLAUDE_PRICES]
    elif r["cle"] == "dashboard.couleur":
        choix = [list(c) for c in _module("dashboard").COULEURS]
    elif r["cle"] == "cerveau.ollama":
        choix = [[m, m] for m in (_module("cerveau").settings().get("models") or [])]
    else:
        choix = [list(c) for c in r.get("choix") or []]
    if valeur is not None and not any(_meme(c[0], valeur) for c in choix):
        nom = _nom_claude(valeur) if r["cle"] == "cerveau.claude_model" else str(valeur)
        choix.append([valeur, nom])
    return choix


def _meme(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 1e-9
    return a == b


# ── Lire tout ──

def etat(now=None):
    """Tous les réglages avec leur valeur, et quelques infos du moment par partie. Jamais de clé."""
    now = time.time() if now is None else now
    reglages = []
    for r in REGLAGES:
        d = {k: r[k] for k in PUBLIC if k in r}
        try:
            d["valeur"] = _lire(r)
        except Exception as exc:                        # un module absent ne casse pas toute la page
            d["valeur"], d["indispo"] = None, f"{type(exc).__name__}"
        if r["sorte"] == "choix":
            try:
                d["choix"] = _choix(r, d["valeur"])
            except Exception:
                d["choix"] = []
        reglages.append(d)
    return {"parties": [{"id": i, "nom": n, "sous_titre": s, "fichier": f} for i, n, s, f in PARTIES],
            "reglages": reglages, "infos": infos(now)}


# ── Changer un réglage ──

def valider(r, valeur):
    """La valeur propre pour ce réglage, ou ValueError avec une phrase simple."""
    sorte = r["sorte"]
    if sorte == "oui_non":
        if type(valeur) is not bool:
            raise ValueError("Il faut oui ou non.")
        return valeur
    if sorte == "nombre":
        if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or valeur != valeur:
            raise ValueError("Il faut un nombre.")
        if not r["mini"] - 1e-9 <= valeur <= r["maxi"] + 1e-9:
            raise ValueError(f"Entre {r['mini']} et {r['maxi']}.")
        v = r["mini"] + round((valeur - r["mini"]) / r["pas"]) * r["pas"]
        v = min(r["maxi"], max(r["mini"], round(v, 4)))
        return int(round(v)) if r.get("entier") else float(v)
    if sorte == "choix":
        for c in _choix(r):
            if _meme(c[0], valeur):
                return c[0]
        raise ValueError("Ce choix n'existe pas.")
    if sorte == "texte":
        if not isinstance(valeur, str) or not TEXTE.fullmatch(valeur.strip()):
            raise ValueError("De 1 à 40 lettres, chiffres ou espaces.")
        return valeur.strip()
    raise ValueError("Réglage inconnu.")


def _ecrire_json(path, changes):
    """Fusionne changes dans un petit fichier JSON de réglages (écrit à côté puis remplacé d'un coup)."""
    with _lock:
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        data.update(changes)
        tmp = Path(str(path) + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)


def changer(cle, valeur, now=None):
    """Change un réglage dans son fichier, par son module. Renvoie etat(). ValueError si refusé."""
    r = PAR_CLE.get(cle) if isinstance(cle, str) else None
    if r is None:
        raise ValueError("Réglage inconnu.")
    v = valider(r, valeur)
    mod = _module(r["src"])
    if r["src"] == "voix":
        mod.configure({r["champ"]: v})
    elif r["src"] == "cerveau":
        mod.configure({"model": v} if r["champ"] == "ollama" else {r["champ"]: v})
    elif r["src"] == "led":
        mod.set_cfg(**{r["champ"]: v})
    elif r["src"] in ("vue", "dashboard"):
        _ecrire_json(mod.CONFIG, {r["champ"]: v})
    else:
        _ecrire_json(mod.REGLAGES, {r["champ"]: v})
    return etat(now)


def essayer_voix(rng=random):
    """Bouton « Écouter sa voix » : Phospho dit une phrase avec sa voix réglée (phospho_voice.announce)."""
    mod = _module("voix")
    if not mod.settings.get("spoken"):
        return {"ok": False, "erreur": "Réponse à voix haute coupée : il ne parle pas."}
    phrase = rng.choice(ESSAIS_VOIX)
    if not mod.announce(phrase):
        return {"ok": False, "erreur": "Il ne peut pas parler maintenant (partie compétitive ?)."}
    return {"ok": True, "phrase": phrase}


# ── Les infos du moment, quelques lignes par partie ──

def _pluriel(n, mot):
    return f"{n} {mot}" + ("s" if n > 1 else "")


def _heure(t):
    return time.strftime("%H:%M", time.localtime(t))


def _prix(n):
    return f"{n:.2f}".replace(".", ",")


def visages(path=None):
    """Combien d'images du visage de Hedi sont enregistrées (lu dans l'en-tête du .npy, sans numpy), ou 0."""
    path = Path(path or VISAGE)
    try:
        with open(path, "rb") as f:
            tete = f.read(12)
            if tete[:6] != b"\x93NUMPY":
                return 0
            taille = int.from_bytes(tete[8:10], "little") if tete[6] == 1 else int.from_bytes(tete[8:12], "little")
            f.seek(10 if tete[6] == 1 else 12)
            info = ast.literal_eval(f.read(min(taille, 4096)).decode("latin-1").strip())
        forme = info.get("shape") or (0,)
        return int(forme[0]) if forme else 0
    except (OSError, ValueError, SyntaxError, TypeError, IndexError, AttributeError):
        return 0


def _infos_reveil():
    s = _module("voix").status()
    lignes = []
    if s.get("wake_error"):
        lignes.append("Réveil en panne : " + str(s["wake_error"]))
    elif s.get("wake") and not s.get("wake_model"):
        lignes.append("Le modèle du réveil manque : python3 train_wakeword.py")
    elif s.get("wake"):
        lignes.append("Micro ouvert, il attend « Phospho »." if s.get("wake_listening")
                      else "Micro du réveil fermé en ce moment.")
    lignes.append(f"Aujourd'hui : {_pluriel(int(s.get('wakes_today') or 0), 'réveil')}, "
                  f"{int(s.get('false_wakes_today') or 0)} faux.")
    return lignes


def _infos_cerveau():
    mod = _module("cerveau")
    mod.available()                                     # Ollama revu au plus une fois par minute (cache)
    s = mod.status()
    c = s.get("claude") or {}
    lignes = []
    if not s.get("enabled"):
        lignes.append("IA coupée : seulement ses phrases écrites à l'avance.")
    elif s.get("cerveau") == "local":
        lignes.append(f"Il pense en local ({(s.get('local') or {}).get('modele')}), Claude pour les questions "
                      "difficiles.")
    elif s.get("cerveau") == "claude":
        lignes.append("Il pense avec Claude.")
    elif s.get("cerveau") == "ollama":
        lignes.append(f"Il pense avec Ollama ({s.get('model')}).")
    else:
        lignes.append("Il ne pense pas pour l'instant : ni Claude ni Ollama.")
    lignes.append("Clé de Claude : réglée." if c.get("cle") else "Pas de clé de Claude dans phospho_llm.json.")
    if c.get("cle"):
        texte = f"Claude aujourd'hui : {int(c.get('appels') or 0)} appels sur {int(c.get('limite') or 0)}"
        prix = getattr(mod, "CLAUDE_PRICES", {}).get(c.get("modele"))
        if prix:
            cout = (int(c.get("entree") or 0) * prix[0] + int(c.get("sortie") or 0) * prix[1]) / 1e6
            texte += f", environ {_prix(cout)} $"
        lignes.append(texte + ".")
    if c.get("cle") and mod.settings().get("internet"):
        try:
            import phospho_internet
            n = phospho_internet.compte()
            if n["recherches"]:
                lignes.append(f"Internet aujourd'hui : {_pluriel(n['recherches'], 'recherche')}, {_prix(n['cout'])} $.")
        except Exception:
            pass
    if c.get("erreur"):
        lignes.append("Claude en pause : " + str(c["erreur"]))
    return lignes


def _infos_yeux():
    mod = _module("vue")
    s = mod.status()
    lignes = ["Regard allumé." if s.get("regard") else "Regard éteint : touche O pour l'allumer."]
    if s.get("regard"):
        lignes.append("L'atelier IA voit la caméra." if s.get("worker") else "Pas de nouvelle de l'atelier IA.")
    n = visages()
    lignes.append(f"Ton visage : {_pluriel(n, 'image')} enregistrée{'s' if n > 1 else ''}." if n
                  else "Ton visage n'est pas enregistré (vue_visage.py).")
    lignes.append(f"Demandes de photo aujourd'hui : {int(s.get('demandes_aujourdhui') or 0)} sur "
                  f"{getattr(mod, 'DEMANDES_JOUR', 6)}.")
    return lignes


def _infos_carte(now=None):
    """La puissance de la carte graphique (pc_health.Garde) : la limite réglée, le conseil, le plus haut du jour."""
    try:
        import pc_health
        r = pc_health.resume_carte(now)
    except Exception:
        r = None
    if not r:
        return ["Carte graphique : pas de mesure pour l'instant."]
    conseil, defaut = r["conseil"], round(r["defaut"])
    if r["limite"] is None:
        lignes = [f"Carte graphique : limite inconnue. Il faut {conseil} W au plus (80 % de {defaut})."]
    elif r["limite_ok"]:
        lignes = [f"Carte graphique : limite à {round(r['limite'])} W, c'est bon (80 % de {defaut} : {conseil} W)."]
    else:
        lignes = [f"Carte graphique : limite à {round(r['limite'])} W, trop haute. "
                  f"Baisse-la à {conseil} W (80 % de {defaut})."]
    if r["max_w"] is not None:
        heure = time.strftime("%H h %M", time.localtime(r["max_t"]))
        lignes.append(f"Plus haut aujourd'hui : {r['max_w']} W, à {heure}.")
    return lignes


def _infos_menage():
    mod = _module("menage")
    lignes = []
    releves = mod.lire()["releves"]
    if releves and isinstance(releves[-1].get("t"), (int, float)):
        lignes.append("Dernier relevé : " + mod.ligne_releve(releves[-1]))
    else:
        lignes.append("Pas encore de relevé.")
    b = mod.boucle_etat()
    if not mod.reglages()["actif"]:
        lignes.append("Coupé : pas de photo du salon.")
    elif b.get("prochain"):
        texte = mod.ligne_prochain(b["prochain"], b.get("raison"))
        lignes.append(texte[:1].upper() + texte[1:] + ".")
    return lignes


def infos(now=None):
    """{partie: [lignes]}. Une partie dont le module ne répond pas n'a pas de ligne."""
    sources = {"reveil": _infos_reveil, "cerveau": _infos_cerveau, "yeux": _infos_yeux, "menage": _infos_menage,
               "led": lambda: ["Couleurs, modes, vitesses et luminosité : dans le panneau LED du dashboard."]
                              + _infos_carte(),
               "voix": lambda: ["Le panneau Journal garde ses propres boutons : ce sont les mêmes réglages."]}
    out = {}
    for partie, f in sources.items():
        try:
            out[partie] = f()
        except Exception:
            out[partie] = []
    return out
