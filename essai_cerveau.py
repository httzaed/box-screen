"""Essai des cerveaux locaux de Phospho (14 décembre) : les mêmes questions, posées à plusieurs modèles Ollama,
avec la consigne complète que reçoit Claude (culture, journal, ce qu'il a vu, ménage, humeur) et ses outils.

Les questions viennent de tes vrais échanges (phospho_conversation.jsonl, ceux auxquels Claude ou Ollama a
répondu). La réponse de l'époque est mise à côté pour comparer.

Outils : « musique », « matchs » et « pc » marchent pour de vrai (lecture seule). « jouer », « ouvrir » et
« volume » sont simulés : rien ne se lance, le résultat dit seulement ce qu'il aurait fait.

Rien n'est dit, rien n'est retenu, rien ne part chez Claude. Chaque modèle est sorti de la carte graphique
après son tour. Lancer de préférence launcher ouvert (Whisper et Kyutai chargés, comme en vrai).

    python3 essai_cerveau.py                      # 20 questions, les 3 modèles
    python3 essai_cerveau.py --nombre 10 --graine 3
    python3 essai_cerveau.py --modeles mistral-small3.2:24b
    python3 essai_cerveau.py --manche 2           # Mistral seul, avec la consigne du cerveau local (voir LOCAL_RULE)

Manche 2 : le local dit lui-même quand une question n'est pas pour lui (champ « claude » : culture, politique,
phrase qu'il ne comprend pas). Elle partirait alors chez Claude ; ici on la note seulement. Une réponse qui dit
« j'ai lancé » sans outil, ou une demande de musique, d'appli ou de son sans outil, est redemandée une fois.
Le même outil avec la même demande n'est lancé qu'une fois par question.

Résultat : essai_cerveau/<date>.md (hors git, tes questions y sont).
"""
import argparse
import json
import random
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SORTIE = ROOT / "essai_cerveau"
API = "http://127.0.0.1:11434"
MODELES = ["mistral-small3.2:24b", "qwen3:30b-a3b-instruct-2507-q4_K_M", "qwen3-vl:30b-a3b-instruct"]
CONTEXTE = 8192            # comme le ménage : sans limite, Ollama réserve bien plus et déborde sur le processeur
TOURS = 2                  # allers-retours d'outils au plus, comme TOOL_ROUNDS de phospho_llm
SIMULES = {"jouer", "ouvrir", "volume"}
VOIES = {"claude", "local", "ollama"}
MANCHE2 = ["mistral-small3.2:24b"]

LOCAL_RULE = (
    " Tu tournes en local, sur le PC de Hedi. Tu réponds au quotidien : discuter avec lui, sa musique, ses "
    "matchs, son PC, son appart, toi et ta vie. Une autre version de toi, plus savante, prend le reste. "
    "Mets « claude » à true et laisse « reponse » vide dans ces cas : une question de culture générale, "
    "d'histoire, de politique, de science ou d'actualité (qui est X, c'est quoi Y, combien de...) ; une phrase "
    "coupée, sans queue ni tête ou mal transcrite, dont tu n'es pas sûr du sens ; une question qui demande "
    "une vraie réflexion. Dans le doute, true. Sinon « claude » à false et tu réponds. "
    "N'invente aucun fait : rien sur Hedi qui ne soit dans les données ou les outils, rien sur toi qui ne soit "
    "dans ton journal, aucun chiffre. Ne dis jamais que tu as lancé, mis, ouvert ou réglé quelque chose si tu "
    "n'as pas appelé l'outil, et appelle chaque outil une seule fois par demande."
)
LOCAL_SCHEMA = {"type": "object", "properties": {"reponse": {"type": "string"},
                                                "humeur": {"type": "string", "enum": ["calme", "excite", "agace"]},
                                                "claude": {"type": "boolean"}},
                "required": ["reponse", "claude"]}
ANNONCE = re.compile(r"\b(j'ai|je t'ai|je viens de|c'est) (bien )?(lanc|mis\b|ouvert|coup|baiss|mont|r[eé]gl|remis)")
DEMANDE = re.compile(r"\b(mets?|mais du|mais de la|lance|joue|ouvre|baisse|monte|coupe|remets)\b")


# ── Les questions ───────────────────────────────────────────────────────────

def _plier(texte):
    texte = unicodedata.normalize("NFKD", str(texte).lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", texte).strip()


def echanges():
    """Tous les échanges gardés, du plus ancien au plus récent (fichiers rangés compris)."""
    import phospho_conversation
    fichiers = [p for _, p in phospho_conversation.versions()] + [phospho_conversation.FILE]
    out = []
    for chemin in fichiers:
        try:
            lignes = chemin.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for ligne in lignes:
            try:
                e = json.loads(ligne)
            except ValueError:
                continue
            if isinstance(e, dict) and e.get("hedi") and e.get("phospho"):
                out.append(e)
    return out


def choisir(liste, nombre=20, graine=1):
    """Des questions libres variées : réponses du cerveau seulement (pas les commandes), sans doublon,
    au moins 3 mots. La moitié parmi les plus récentes, le reste au hasard dans tout l'historique."""
    vues, bonnes = set(), []
    for e in reversed(liste):
        if str(e.get("voie") or "") not in VOIES:
            continue
        cle = _plier(e["hedi"])
        if len(cle.split()) < 3 or cle in vues:
            continue
        vues.add(cle)
        bonnes.append(e)
    recentes = bonnes[:nombre // 2]
    reste = bonnes[nombre // 2:]
    tirage = random.Random(graine).sample(reste, min(len(reste), nombre - len(recentes)))
    return recentes + tirage


# ── La consigne ─────────────────────────────────────────────────────────────

def consigne(question, local=False):
    """Le prompt système que reçoit Claude pour une question (sans l'historique de l'époque).
    local=True : avec la consigne du cerveau local (LOCAL_RULE)."""
    import phospho_llm as llm
    system = llm.REPLY_SYSTEM_CLAUDE + llm.TOOLS_RULE + llm.HUMEUR_RULE + (LOCAL_RULE if local else "")
    culture = llm._culture()
    if culture:
        system += llm.CULTURE_RULE + culture
    journal = llm._journal()
    if journal:
        system += llm.VIE_RULE + journal
    vue = llm._vue()
    if vue:
        system += llm.VUE_RULE + vue
    menage = llm._menage(question)
    if menage:
        system += llm.MENAGE_RULE + menage
    return system


def outils_ollama():
    """Les outils de Claude (phospho_outils.TOOLS) au format d'Ollama."""
    import phospho_outils
    return [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                              "parameters": t["input_schema"]}} for t in phospho_outils.TOOLS]


def lancer_outil(nom, entree):
    """Exécute un outil. Ceux qui agissent sont simulés : rien ne se lance pendant l'essai."""
    if nom in SIMULES:
        return json.dumps({"essai": "rien lancé pendant l'essai", "aurait fait": entree}, ensure_ascii=False)
    import phospho_outils
    return phospho_outils.run(nom, entree)


# ── Ollama ──────────────────────────────────────────────────────────────────

def _http(chemin, corps=None, delai=300):
    data = json.dumps(corps).encode() if corps is not None else None
    req = urllib.request.Request(API + chemin, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=delai) as r:
        return json.load(r)


def installes():
    return {m.get("name") for m in _http("/api/tags", delai=5).get("models", [])}


def sur_la_carte(modele):
    """Part du modèle sur la carte graphique (1.0 : tout ; moins : il déborde sur le processeur)."""
    try:
        for m in _http("/api/ps", delai=5).get("models", []):
            if m.get("name") == modele and m.get("size"):
                return m.get("size_vram", 0) / m["size"], m["size"] / 1e9
    except (OSError, ValueError):
        pass
    return None, None


def charger(modele):
    debut = time.monotonic()
    _http("/api/generate", {"model": modele, "prompt": "", "keep_alive": "10m",
                            "options": {"num_ctx": CONTEXTE}})
    return time.monotonic() - debut


def liberer(modele):
    try:
        _http("/api/generate", {"model": modele, "keep_alive": 0}, delai=30)
    except (OSError, ValueError):
        pass


def _chat(modele, messages, *, outils=None, format_=None):
    corps = {"model": modele, "messages": messages, "stream": False, "think": False, "keep_alive": "10m",
             "options": {"temperature": 0.6, "num_ctx": CONTEXTE, "num_predict": 400}}
    if outils:
        corps["tools"] = outils
    if format_:
        corps["format"] = format_
    try:
        return _http("/api/chat", corps)
    except urllib.error.HTTPError as e:
        if e.code != 400:
            raise
        e.close()
        corps.pop("think")                       # modèle qui ne connaît pas le réglage de réflexion
        return _http("/api/chat", corps)


def a_redemander(question, texte, appels, pour_claude):
    """Vrai si la réponse annonce une action sans outil, ou si Hedi demandait une action et rien n'a été appelé."""
    if pour_claude or appels:
        return False
    import phospho_llm as llm
    return bool(ANNONCE.search(llm._fold(texte)) or DEMANDE.search(llm._fold(question)))


def repondre(modele, question, local=False):
    """Une réponse comme celle de Claude : outils d'abord si besoin, puis le JSON {reponse, humeur}.
    local=True : manche 2 (champ « claude », annonce sans outil redemandée une fois)."""
    debut = time.monotonic()
    r = _repondre(modele, question, local)
    if local and a_redemander(question, r["texte"], r["outils"], r["claude"]):
        r2 = _repondre(modele, question, local, relance=True)
        r2.update(redemandee=True, avant=r["texte"])
        r = r2
    r["temps"] = time.monotonic() - debut
    return r


def _repondre(modele, question, local, relance=False):
    import phospho_llm as llm
    format_ = ('{"reponse": "...", "humeur": "calme|excite|agace", "claude": true|false}' if local
               else '{"reponse": "...", "humeur": "calme|excite|agace"}')
    demande = f"Hedi vient de dire : {question}\n\nFormat : {format_}"
    if relance:
        demande += ("\n\nAttention : ta première réponse annonçait une action, ou Hedi en demandait une, sans "
                    "qu'aucun outil soit appelé. S'il demande de jouer, ouvrir ou régler le son, appelle l'outil. "
                    "Sinon, réponds sans dire que tu l'as fait.")
    messages = [{"role": "system", "content": consigne(question, local)},
                {"role": "user", "content": demande}]
    debut, appels, mots, secondes = time.monotonic(), [], 0, 0.0
    deja = {}
    outils = outils_ollama()
    contenu = ""
    for tour in range(TOURS + 1):
        out = _chat(modele, messages, outils=outils if tour < TOURS else None)
        mots += int(out.get("eval_count") or 0)
        secondes += (out.get("eval_duration") or 0) / 1e9
        msg = out.get("message") or {}
        demandes = msg.get("tool_calls") or []
        if not demandes:
            contenu = msg.get("content") or ""
            break
        messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": demandes})
        for d in demandes:
            f = d.get("function") or {}
            nom, entree = f.get("name"), f.get("arguments") or {}
            if isinstance(entree, str):
                try:
                    entree = json.loads(entree)
                except ValueError:
                    entree = {}
            cle = f"{nom} {json.dumps(entree, ensure_ascii=False, sort_keys=True)}"
            if cle in deja:                                  # le même outil, la même demande : une seule fois
                resultat = deja[cle]
            else:
                resultat = deja[cle] = lancer_outil(nom, entree)
                appels.append(f"{nom} {json.dumps(entree, ensure_ascii=False)}")
            messages.append({"role": "tool", "content": resultat, "tool_name": nom})
    texte, humeur = llm._parse(contenu, "reponse"), llm._parse(contenu, "humeur")
    if not isinstance(texte, str):
        # Pas de JSON : on redemande la même réponse au format exigé, sans outils
        messages.append({"role": "assistant", "content": contenu})
        messages.append({"role": "user", "content": "Redonne exactement ta réponse au format JSON demandé."})
        out = _chat(modele, messages, format_=LOCAL_SCHEMA if local else llm.REPLY_SCHEMA)
        mots += int(out.get("eval_count") or 0)
        secondes += (out.get("eval_duration") or 0) / 1e9
        contenu = (out.get("message") or {}).get("content") or ""
        texte, humeur = llm._parse(contenu, "reponse"), llm._parse(contenu, "humeur")
    texte = texte if isinstance(texte, str) else ""
    pour_claude = bool(local and llm._parse(contenu, "claude") is True)
    rejet = ""
    if pour_claude:
        pass
    elif texte.strip():
        _, rejet = llm.check(llm.strip_tags(texte), {}, extra=question, max_len=None, facts_only=False)
    else:
        rejet = "réponse vide"
    return {"texte": texte.strip(), "humeur": humeur if humeur in llm.HUMEURS_VOIX else "",
            "temps": time.monotonic() - debut, "outils": appels, "rejet": rejet or "", "claude": pour_claude,
            "vitesse": mots / secondes if secondes else None}


# ── Le compte rendu ─────────────────────────────────────────────────────────

def _f(x, n=1):
    return "?" if x is None else f"{x:.{n}f}".replace(".", ",")


def compte_rendu(questions, resultats, infos, local=False):
    lignes = [f"# Essai des cerveaux locaux · {time.strftime('%d/%m/%Y %H h %M')}" + (" · manche 2" if local else ""), "",
              f"{len(questions)} questions. Outils jouer, ouvrir, volume simulés.", "", "## Résumé", ""]
    for modele, info in infos.items():
        rep = resultats.get(modele) or []
        if not rep:
            lignes.append(f"1. **{modele}** : {info.get('erreur') or 'pas essayé'}")
            continue
        temps = sorted(r["temps"] for r in rep)
        vit = [r["vitesse"] for r in rep if r["vitesse"]]
        carte = info.get("carte")
        lignes += [f"1. **{modele}**",
                   f"   - chargement : {_f(info.get('chargement'))} s, {_f(info.get('taille'))} Go, "
                   f"{'?' if carte is None else round(carte * 100)} % sur la carte graphique",
                   f"   - temps de réponse : {_f(sum(temps) / len(temps))} s en moyenne, "
                   f"{_f(temps[len(temps) // 2])} s au milieu, {_f(temps[-1])} s au pire",
                   f"   - vitesse : {_f(sum(vit) / len(vit), 0) if vit else '?'} tokens par seconde",
                   f"   - outils appelés : {sum(len(r['outils']) for r in rep)} fois",
                   f"   - réponses vides ou refusées par les garde-fous : {sum(1 for r in rep if r['rejet'])}",
                   f"   - laissées à Claude : {sum(1 for r in rep if r.get('claude'))}",
                   f"   - redemandées (action sans outil) : {sum(1 for r in rep if r.get('redemandee'))}",
                   ""]
    lignes += ["## Les réponses", ""]
    for i, q in enumerate(questions, 1):
        lignes += [f"### {i}. {q['hedi']}", "", f"- **À l'époque** ({q.get('voie')}) : {q['phospho']}"]
        for modele in infos:
            rep = resultats.get(modele) or []
            if i > len(rep):
                continue
            r = rep[i - 1]
            bout = f"- **{modele}** ({_f(r['temps'])} s"
            bout += f", {r['humeur']}" if r["humeur"] else ""
            bout += f", outils : {' ; '.join(r['outils'])}" if r["outils"] else ""
            bout += f", refusée : {r['rejet']}" if r["rejet"] else ""
            bout += f", redemandée, avant : « {r.get('avant')} »" if r.get("redemandee") else ""
            if r.get("claude"):
                lignes.append(bout + ") : → pour Claude")
            else:
                lignes.append(bout + f") : {r['texte'] or '(rien)'}")
        lignes.append("")
    return "\n".join(lignes) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description="Essai des cerveaux locaux de Phospho")
    p.add_argument("--modeles", default="")
    p.add_argument("--manche", type=int, default=1, choices=(1, 2))
    p.add_argument("--nombre", type=int, default=20)
    p.add_argument("--graine", type=int, default=1)
    a = p.parse_args(argv)
    local = a.manche == 2
    modeles = [m.strip() for m in a.modeles.split(",") if m.strip()] or (MANCHE2 if local else MODELES)
    try:
        presents = installes()
    except (OSError, ValueError):
        print("Ollama ne répond pas sur le port 11434. Lance-le, puis recommence.")
        return 1
    questions = choisir(echanges(), a.nombre, a.graine)
    if not questions:
        print("Aucune question libre trouvée dans phospho_conversation.jsonl.")
        return 1
    print(f"{len(questions)} questions, {len(modeles)} modèles.")
    resultats, infos = {}, {}
    for modele in modeles:
        if modele not in presents:
            infos[modele] = {"erreur": f"pas installé (ollama pull {modele})"}
            print(f"\n{modele} : pas installé. Commande : ollama pull {modele}")
            continue
        print(f"\n── {modele} ──")
        try:
            duree = charger(modele)
            carte, taille = sur_la_carte(modele)
            infos[modele] = {"chargement": duree, "carte": carte, "taille": taille}
            print(f"chargé en {_f(duree)} s · {_f(taille)} Go · "
                  f"{'?' if carte is None else round(carte * 100)} % sur la carte")
            resultats[modele] = []
            for i, q in enumerate(questions, 1):
                r = repondre(modele, q["hedi"], local)
                resultats[modele].append(r)
                dit = "→ pour Claude" if r.get("claude") else (r["texte"][:90] or "(rien)")
                print(f"{i:2}. {_f(r['temps'])} s · {dit}")
        except (OSError, ValueError) as e:
            infos.setdefault(modele, {})["erreur"] = f"{type(e).__name__} : {e}"
            print(f"échec : {e}")
        finally:
            liberer(modele)
    SORTIE.mkdir(exist_ok=True)
    chemin = SORTIE / f"{time.strftime('%Y-%m-%d_%Hh%M')}{'_manche2' if local else ''}.md"
    chemin.write_text(compte_rendu(questions, resultats, infos, local), encoding="utf-8")
    print(f"\nCompte rendu : {chemin.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
