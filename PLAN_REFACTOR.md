# Plan : découper les fichiers trop longs (d'abord la page Phosphor)

Plan écrit par Fable le 9 décembre 2026, pour Opus. À lire avec `CLAUDE.md`.
Les outils cités sont dans `refactor_outils/`. Ils ont été essayés sur une copie du projet (voir 1.3).

Trois parties, dans cet ordre :

1. **Partie A : la page `phosphor_ui.html`** (1,37 Mo) devient un dossier `ui/` de 108 petits fichiers. La page servie ne change pas d'un octet.
2. **Partie B : les gros fichiers Python** (`valorant_source.py`, `lyrics_source.py`). Plus délicat, gain plus petit. Seulement après accord de Hedi.
3. **Partie C : facultatif.**

Chaque partie se livre seule et testée. Ne pas enchaîner A puis B sans que Hedi ait vu A tourner.

---

## 1. À lire avant de commencer

### 1.1 Ce qui a été mesuré (9 décembre)

| Fichier | Taille | Remarque |
|---|---|---|
| `phosphor_ui.html` | 1 374 Ko, 16 293 lignes | 892 Ko de script, 367 Ko de style, 98 Ko de HTML. 19 balises `<script>` |
| `valorant_source.py` | 204 Ko, 178 fonctions | 80 fonctions (100 Ko) peuvent changer de fichier sans risque |
| `lyrics_source.py` | 162 Ko, 117 fonctions | 35 fonctions seulement (29 Ko) : le reste partage un état |
| `phospho_llm.py` | 97 Ko | 41 petites fonctions (17 Ko) et 19 Ko de textes en tête de fichier |
| `test_valorant_source.py` | 97 Ko | à découper avec son module |
| `control_server.py` | 82 Ko | aucun test ne couvre ses routes : on n'y touche pas (voir 4.5) |
| `voice_worker.py`, `render.py`, `coach_fiches.py`, `led_fans.py`, `launcher.py` | 42 à 66 Ko | laissés tels quels |

(1 Ko = 1000 octets dans tout ce plan.)

Dans la page, cinq scripts pèsent 792 Ko, soit 58 % de la page. Quatre sont **une seule fermeture** chacun (`(function () { ... })();`) :
Valorant (256 Ko), Phospho (206 Ko), la chambre (163 Ko), le labo (76 Ko). Le cinquième, le script du tableau de bord (91 Ko), est à part : ses variables sont globales.

Autre chiffre utile : les 71 copies `phosphor_ui.before-*.html` pèsent 76 Mo (1,4 Mo par copie). Après la partie A, une sauvegarde pèsera 10 à 30 Ko.

### 1.2 Le choix : une page assemblée par le serveur

La page est coupée en fichiers. Le serveur les recolle à chaque demande de `/` et envoie **une seule page, la même qu'aujourd'hui**.

- `ui/page.html` est le squelette : les balises, les commentaires de bloc, et une ligne par morceau.
- Une ligne `/*@inclure ui/valorant/recap.js*/` (dans un style ou un script) ou `<!--@inclure ui/chambre/chambre.html-->` (dans le HTML) est remplacée par le contenu du fichier, tel quel.
- Rien d'autre n'est transformé. Pas d'outil de build, pas de fichier généré sur le disque.

Pourquoi pas des `<script src="...">` et des `<link>` classiques :

1. Les gros scripts sont des fermetures. Deux fichiers chargés par `src` ne peuvent pas partager une fermeture. Il faudrait réécrire ces scripts. Deux réécritures ont déjà cassé le projet (règle 6 de `CLAUDE.md`).
2. Avec l'assemblage, on peut **prouver** que rien n'a changé : la page assemblée est comparée à l'ancienne, octet par octet.
3. L'ordre et le moment de chargement restent les mêmes. Le labo et Phospho y sont sensibles (voir les notes sur la carte graphique dans `CLAUDE.md`).

Conséquence à connaître : un morceau `.js` pris dans une fermeture n'est pas un programme entier. Il partage ses variables avec les autres morceaux de sa fermeture. C'est voulu.

### 1.3 Ce qui a été essayé sur une copie

1. Découpe avec `ui_decoupe.py` : 108 morceaux, squelette de 13 Ko, 207 lignes.
2. `ui_assemble.py --compare` : **IDENTIQUE**, 1 373 773 octets (sha256 `2f474445...506c5327`).
3. Page envoyée par `control_server._Handler` sur `/` : même empreinte avant et après.
4. Les 56 coupes de script tombent entre deux instructions (contrôlé avec l'analyseur acorn). Les coupes de style tombent entre deux règles. Aucune dans un commentaire.
5. Tests de la page, avant et après : mêmes résultats (labo 45, veille 21, gare 10, alertes PC 3, alertes de manche 3, jeu 24, page téléphone 13 ; côté Python 20 tests).
6. Page modifiée exprès (85 lignes ajoutées à quatre endroits, une retirée) : la découpe retrouve ses repères, la page reste identique.

### 1.4 Règles pour tout le plan

Celles de `CLAUDE.md`, plus celles-ci :

1. **Rien n'est réécrit.** On déplace du texte. Aucune ligne de code de la page ou d'une fonction Python ne change pendant un déplacement.
2. **Une étape à la fois.** Chaque étape a sa vérification. Si elle échoue : s'arrêter, ne pas bricoler, le dire à Hedi.
3. **Mêmes tests avant et après.** Le résultat de départ est noté à l'étape 0. Un test qui échouait déjà n'est pas à réparer ici.
4. **Commit seulement si Hedi le demande.** Les messages proposés sont donnés.
5. **Relancer le launcher, c'est Hedi.** Le serveur lit `control_server.py` au démarrage : tant qu'il n'est pas relancé, il sert l'ancienne page.
6. Commandes en syntaxe Git Bash, depuis `~/box-screen`.

---

## 2. Partie A : la page

### Étape A0 : état de départ

1. Demander à Hedi qu'aucun autre chantier ne soit ouvert sur `phosphor_ui.html` (une autre session qui l'écrit pendant la découpe ferait perdre son travail).
2. Vérifier la page (règle 2 de `CLAUDE.md`) :
   ```bash
   python3 -c "d=open('phosphor_ui.html','rb').read(); assert b'\x00' not in d; assert d.rstrip().endswith(b'</body></html>'); print(len(d))"
   ```
3. Lancer les tests de la page et **noter** les résultats :
   ```bash
   for t in test_phosphor_labo test_phosphor_veille test_phosphor_gare test_phosphor_ville test_phosphor_pc_alert test_phosphor_round_alerts test_phospho_jeu test_phospho_page; do echo "== $t"; node --test $t.cjs 2>&1 | grep -E "^# (pass|fail)"; done
   python3 -m unittest test_phospho_page test_phospho_jeu
   ```
   Attendu le 9 décembre : tout passe, **sauf `test_phosphor_ville.cjs` qui échoue déjà** (7 tests, voir 6.1).

### Étape A1 : poser les outils

```bash
cp refactor_outils/ui_assemble.py refactor_outils/ui_assemble.cjs refactor_outils/test_ui_assemble.py .
```

- `ui_assemble.py` : `page()` (le texte servi), `octets()`, `morceaux()`, `verifie()`, `ou(ligne)`. Garde la page en mémoire tant qu'aucun fichier ne change.
- `ui_assemble.cjs` : la même page pour les tests Node, et `--verifie` (chaque `<script>` est-il du JavaScript valide).
- `test_ui_assemble.py` : 14 tests.

Ces trois fichiers restent dans le projet. `ui_decoupe.py` ne sert qu'une fois et reste dans `refactor_outils/`.

### Étape A2 : la copie de référence

```bash
cp phosphor_ui.html phosphor_ui.before-decoupe.html
cmp phosphor_ui.html phosphor_ui.before-decoupe.html && echo "copie exacte"
```

Cette copie est la référence de toute la partie A. Elle est déjà ignorée par git (`*.before-*.html`). Ne pas la supprimer à la fin.

### Étape A3 : la découpe

```bash
python3 refactor_outils/ui_decoupe.py phosphor_ui.html --liste     # montre les coupes, n'écrit rien
python3 refactor_outils/ui_decoupe.py phosphor_ui.html             # écrit ui/
```

- Les coupes sont repérées par **du texte**, pas par des numéros de ligne. La page a pu changer depuis le 9 décembre : c'est prévu.
- Si l'outil répond « Table à corriger » : un repère a disparu ou existe en double. Chercher la ligne dans la page (`grep -n`), corriger **cette seule entrée** de `TABLE` dans `ui_decoupe.py` (un début de ligne qui n'existe qu'une fois, juste au début du morceau), relancer. L'outil n'écrit rien tant que la table n'est pas bonne.
- Avec `--liste`, vérifier qu'aucun morceau ne dépasse 40 000 octets, sauf `ui/tableau/polices.css` (61 Ko de polices). Le 9 décembre, le plus gros est `ui/valorant/hud.js` (36 Ko). Si du code ajouté depuis a fait grossir un morceau : ajouter une entrée `M(...)` à la table, sur une ligne de repère `// ── ... ──` au premier niveau de la fermeture.
- L'outil refuse d'écrire si `ui/` existe déjà.

### Étape A4 : la preuve

```bash
python3 ui_assemble.py --compare phosphor_ui.before-decoupe.html    # doit répondre IDENTIQUE
python3 ui_assemble.py --verifie                                    # doit répondre OK : 108 morceaux
node ui_assemble.cjs --verifie                                      # doit répondre OK : 19 scripts valides
python3 -c "import ui_assemble, pathlib; print(ui_assemble.page() == pathlib.Path('phosphor_ui.before-decoupe.html').read_text(encoding='utf-8'))"   # True
```

La dernière ligne compare le texte servi demain au texte servi aujourd'hui (`read_text`, comme le fait le serveur).

**Si une réponse n'est pas la bonne : supprimer `ui/`, ne rien brancher, chercher pourquoi.** Cause la plus probable : un fichier abîmé à l'écriture (voir règle 2 de `CLAUDE.md`). Refaire l'étape A3.

### Étape A5 : brancher

Sauvegarde `.before-decoupe` de chaque fichier avant de le changer (règle 1). Sept petits changements :

1. **`control_server.py`**, dans `do_GET`, la route `/` :
   ```python
   # avant
               if p in ("/","/index.html"):
                   self._send(200,"text/html; charset=utf-8",
                              (Path(__file__).parent / "phosphor_ui.html").read_text(encoding="utf-8"))
   # après
               if p in ("/","/index.html"):
                   import ui_assemble
                   self._send(200,"text/html; charset=utf-8",ui_assemble.page())
   ```
   Ce fichier est en CRLF : garder ses fins de ligne. Ne pas toucher au bloc `_HTML` plus haut (voir 6.5).
2. **`phospho_page.py`** : `DASHBOARD = ICI / "phosphor_ui.html"` devient `DASHBOARD = ICI / "ui" / "tableau" / "polices.css"`. La page /phospho y lit ses deux polices. Mettre à jour la docstring de `polices()`.
3. **Six tests Node** (`test_phosphor_labo.cjs`, `_veille`, `_gare`, `_ville`, `_pc_alert`, `_round_alerts`), une ligne chacun :
   ```js
   // avant
   const page = fs.readFileSync(path.join(__dirname, 'phosphor_ui.html'), 'utf8');
   // après
   const page = require('./ui_assemble.cjs').page();
   ```
   Les repères que ces tests cherchent dans `page` existent toujours : la page assemblée est la même.
4. **`test_phospho_jeu.cjs`**, test « les couleurs et les polices viennent du dashboard ». Attention, piège (voir 6.2) : ce test **se tait** si `phosphor_ui.html` n'existe pas. Remplacer ses trois premières lignes (`const dashboard = ...`, `if (!fs.existsSync(dashboard)) return;`, `const tableau = fs.readFileSync(...)`) par :
   ```js
   const tableau = require('./ui_assemble.cjs').page().toLowerCase();
   ```
5. **`.gitignore`** : ajouter `*.before-*.css` et `*.before-*.js` à côté de `*.before-*.html` (les sauvegardes des morceaux).
6. Mettre à jour la première ligne de commentaire des tests qui cite `phosphor_ui.html`.
7. `python3 -m py_compile control_server.py phospho_page.py`, puis contrôle d'intégrité de chaque fichier touché.

### Étape A6 : les tests

```bash
python3 -m unittest test_ui_assemble
# puis les mêmes commandes qu'à l'étape A0
```

Attendu : `test_ui_assemble` passe (14 tests), et **les mêmes résultats qu'à l'étape A0** pour le reste. À ce moment, le serveur qui tourne sert encore l'ancienne page : rien n'a bougé pour Hedi.

### Étape A7 : Hedi relance et regarde

Demander à Hedi de relancer `python3 launcher.py`. La page reçue est la même à l'octet près : ce tour ne vérifie que le branchement. Deux minutes :

1. Le dashboard s'affiche, en vert, Phospho en bas à droite.
2. Un morceau joue : paroles et spectre bougent.
3. R : la chambre (ville, tableau de gare, cheminée). Ctrl+Alt+L : le labo, puis E et X.
4. V : mode Valorant en rouge. S, D, puis Ctrl+Alt+G (fausse partie).
5. W, P, G.
6. La page /phospho sur l'iPhone garde ses polices.

Si la page est blanche ou affiche « Error: Morceau de page introuvable : ... » : le message nomme le fichier. Retour arrière en une commande : `cp control_server.before-decoupe.py control_server.py`, puis relance.

### Étape A8 : retirer l'ancienne page

Seulement après le oui de Hedi à l'étape A7 :

```bash
rm phosphor_ui.html          # la copie phosphor_ui.before-decoupe.html reste
python3 ui_assemble.py --verifie && node ui_assemble.cjs --verifie
```

Relancer les tests une dernière fois. Désormais `phosphor_ui.html` n'existe plus : si un fichier de ce nom réapparaît, c'est une erreur (une session avec de vieilles notes), il n'est lu par personne.

### Étape A9 : la doc

1. **`CLAUDE.md`** :
   - section 1 : la page n'est plus dans les gros fichiers. Écrire : « La page du dashboard est le dossier `ui/` (108 morceaux, assemblés par `ui_assemble.py`). Lire `ui/page.html` d'abord : c'est la carte. »
   - section 3, règle 2 : pour la page, la vérification devient `python3 ui_assemble.py --verifie && node ui_assemble.cjs --verifie`.
   - section 5.6 : `control_server.py` sert `/` avec `ui_assemble.page()`.
   - section 5.7 : remplacer « où chercher » par la table de la section 3 de ce plan (fichier et contenu, sans la colonne des anciennes lignes). **Garder tous les textes d'explication** (labo, chambre, veille, clignotement, mémoire graphique) : seul le « où » change.
   - ajouter les règles de la section 2.1 ci-dessous.
2. `README.md` (ligne « toute la page dans un seul fichier »), `WRAPPED.md`, `VALORANT.md`, `PLAN_PHOSPHO_*.md` : remplacer « dans `phosphor_ui.html` » par le bon fichier de `ui/` quand la phrase dit où est le code. `REFONTE_UNE_PAGE.md` est un plan terminé : ne pas le toucher.
3. Vérifier les noms des morceaux contre leur contenu. Les noms de ce plan viennent des repères `// ── ... ──` de la page ; si un nom trompe, renommer le fichier **et** sa ligne dans `ui/page.html`, puis `--verifie`.

### Étape A10 : commit (si Hedi le demande)

```bash
git add ui_assemble.py ui_assemble.cjs test_ui_assemble.py ui/page.html $(python3 -c "import ui_assemble; print(' '.join(ui_assemble.morceaux()))")
git rm --cached --ignore-unmatch phosphor_ui.html
git add control_server.py phospho_page.py .gitignore CLAUDE.md README.md test_phospho_jeu.cjs test_phosphor_labo.cjs test_phosphor_veille.cjs test_phosphor_gare.cjs test_phosphor_ville.cjs test_phosphor_pc_alert.cjs test_phosphor_round_alerts.cjs
git commit -m "[REP] page Phosphor découpée en morceaux (ui/), assemblée par le serveur"
```

Les fichiers sont nommés un par un (la liste des morceaux vient de l'outil). Ajouter à la main les autres docs modifiées.

`refactor_outils/` et ce plan restent hors de ce commit, sauf si Hedi veut les garder dans git. `ui_decoupe.py` ne sert plus après l'étape A8. Le dossier `refactor_outils/` peut être supprimé quand la partie B est finie ou abandonnée.

### 2.1 Les règles de travail sur la page, après la découpe

À recopier dans `CLAUDE.md` :

1. **Lire `ui/page.html` d'abord.** Il donne l'ordre des blocs et le nom de chaque morceau. Puis ouvrir seulement le morceau utile.
2. **Sauvegarde** : à côté du morceau, `ui/labo/mobilier.before-<sujet>.js`. Ces copies sont ignorées par git et par l'assembleur.
3. **Après chaque écriture** : `python3 ui_assemble.py --verifie && node ui_assemble.cjs --verifie`, puis le test du bloc.
4. **L'ordre des lignes `@inclure` compte.** Les morceaux d'une même fermeture se suivent. L'ordre des blocs décide quel écran reçoit les touches en premier (Deathmap avant Wrapped, labo avant chambre). Ne pas déplacer une ligne sans raison.
5. **Un morceau `.js` d'une fermeture ne tourne pas seul.** Il partage les variables des autres morceaux de sa fermeture. `node --check` sur un morceau seul ne veut rien dire : passer par `node ui_assemble.cjs --verifie`.
6. **Nouveau bloc** : un nouveau fichier dans le bon dossier, et sa ligne `@inclure` dans `ui/page.html`. Un fichier de `ui/` cité nulle part est signalé par `--verifie`.
7. **Une erreur du navigateur donne une ligne de la page entière.** `python3 ui_assemble.py --ou 8123` répond le morceau et la ligne dans ce morceau.
8. **Un morceau qui dépasse 40 Ko se coupe en deux**, entre deux instructions, sur un repère `// ── ... ──`. Couper ne change pas la page : `--compare` avec une copie le prouve.
9. Les morceaux sont en CRLF, comme l'ancienne page. Les garder. `ui/tableau/polices.css` ne se lit jamais en entier.

---

## 3. Table des morceaux

Dans l'ordre de la page. « Fermeture » : les morceaux `.js` d'un même dossier qui se suivent forment une seule fermeture, du premier au dernier.
Les tailles et les lignes sont celles du 9 décembre.

| Fichier | Ko | Anciennes lignes | Contenu |
|---|---|---|---|
| `ui/tableau/base.css` | 17 | 2 à 36 | réglages de base, police terminal, géométrie de la grille ASCII |
| `ui/tableau/une_page.css` | 13 | 37 à 95 | mise en page « tout sur un écran » |
| `ui/tableau/polices.css` | 61 | 96 à 99 | Oxanium et JetBrains Mono en base64 (2 lignes géantes). Ne pas le lire. Lu aussi par `phospho_page.py`. Garde en tête les 2 lignes de commentaire du thème |
| `ui/tableau/theme.css` | 30 | 100 à 369 | thème « Bad » : néon, coins coupés |
| `ui/valorant/theme_rouge.css` | 7 | 370 à 371 | couleurs rouges de `body.valo` |
| `ui/tableau/finitions.css` | 7 | 372 à 441 | échelle de verts, textes coupés, barre du haut, textes techniques, visu forcée, socle du boîtier 3D |
| `ui/valorant/tableau_de_bord.css` | 29 | 442 à 741 | dashboard Valorant plein écran |
| `ui/valorant/agent_direct.css` | 13 | 742 à 874 | panneau agent, flash au verrouillage, panneau « En direct » |
| `ui/valorant/recap.css` | 21 | 875 à 1090 | récap de fin de match, manches cliquables |
| `ui/valorant/matchs_pc.css` | 5 | 1091 à 1151 | derniers matchs, images d'agent, santé du PC, option compétition |
| `ui/valorant/stats.css` | 21 | 1152 à 1378 | écran Stats (touche S) |
| `ui/valorant/alertes.css` | 2 | 1379 à 1403 | cartes d'alerte |
| `ui/valorant/selection.css` | 15 | 1404 à 1558 | écran de sélection d'agent |
| `ui/valorant/en_partie.css` | 10 | 1559 à 1658 | écran En partie |
| `ui/valorant/hud.css` | 18 | 1659 à 1850 | En partie : ce qui vient de la lecture de l'écran |
| `ui/valorant/paroles.css` | 7 | 1851 à 1924 | panneau paroles en mode Valorant |
| `ui/tableau/page.html` | 25 | 1925 à 1996 | HTML du tableau de bord classique (de `<body>` à `</main>`) |
| `ui/valorant/paroles_alertes.html` | 1 | 1997 à 2011 | widget paroles, volet, flash, toast, boîte des alertes |
| `ui/valorant/tableau_de_bord.html` | 16 | 2012 à 2158 | `#valo-dash` |
| `ui/valorant/recap.html` | 4 | 2159 à 2198 | `#valo-recap` et le choix de la game |
| `ui/valorant/en_partie.html` | 4 | 2199 à 2229 | `#valo-ingame` |
| `ui/valorant/selection.html` | 3 | 2230 à 2256 | `#valo-select` |
| `ui/valorant/stats.html` | 4 | 2257 à 2289 | `#valo-stats` |
| `ui/tableau/etat.js` | 4 | 2291 à 2387 | `state`, mise à jour du transport (repère `// ── State`) |
| `ui/tableau/boitier_3d.js` | 16 | 2388 à 2608 | boîtier 3D et grille ASCII |
| `ui/tableau/apercu_ecran.js` | 25 | 2609 à 3090 | aperçu de l'écran du boîtier : spectre, ambiance, paroles, visu audio |
| `ui/tableau/api.js` | 16 | 3091 à 3439 | appels au serveur, `poll`, `updateLeds` (repère `// ── API Communication`) |
| `ui/tableau/evenements.js` | 6 | 3440 à 3611 | clics, pastilles de couleur, curseurs |
| `ui/tableau/paroles.js` | 7 | 3612 à 3746 | choix des paroles (menu des candidats) |
| `ui/tableau/clavier.js` | <1 | 3747 à 3769 | touches F et ↑/↓ (repère `Keyboard Shortcuts`) |
| `ui/tableau/sse.js` | 4 | 3770 à 3892 | `connectSSE`, flux `/api/events` |
| `ui/tableau/demarrage.js` | 2 | 3893 à 3911 | lancement : CRT, vues du boîtier, premiers appels |
| `ui/tableau/valorant_apercu.js` | 4 | 3912 à 4001 | état Valorant lu par le tableau, aperçu Valorant de l'écran |
| `ui/tableau/sante_pc.js` | 6 | 4002 à 4070 | panneau 04 Santé du PC |
| `ui/tableau/theme_bad.js` | 3 | 4072 à 4108 | remplissage des curseurs, zone active (un `<script>` à lui) |
| `ui/valorant/coeur.js` | 7 | 4110 à 4220 | début de la fermeture : état, compteurs animés, entrée et sortie, construction fixe |
| `ui/valorant/rendu.js` | 11 | 4221 à 4402 | rendu, badges, équipes |
| `ui/valorant/recap.js` | 14 | 4403 à 4589 | récap de fin de match (`fillRecap`, `showRound`) |
| `ui/valorant/recap_eco.js` | 11 | 4590 à 4746 | économie du récap |
| `ui/valorant/recap_choix.js` | 12 | 4747 à 4928 | choix de la game (bouton « Récap ») |
| `ui/valorant/agent_ascii.js` | 5 | 4929 à 5019 | artwork ASCII de l'agent |
| `ui/valorant/direct_menus.js` | 19 | 5020 à 5285 | panneau 02 dans les menus : stats générales, ton main |
| `ui/valorant/stats.js` | 9 | 5286 à 5418 | écran Stats, ton main en grand |
| `ui/valorant/courbe_rang.js` | 20 | 5419 à 5659 | courbe du rang, `fillStats` |
| `ui/valorant/selection.js` | 19 | 5660 à 5917 | écran de sélection d'agent (`fillSelect`) |
| `ui/valorant/en_partie.js` | 11 | 5918 à 6094 | écran En partie |
| `ui/valorant/hud.js` | 36 | 6095 à 6555 | lecture de l'écran pour l'affichage (`fillIngame`) |
| `ui/valorant/paroles.js` | 6 | 6556 à 6645 | widget paroles par-dessus les écrans Valorant |
| `ui/valorant/alertes_moteur.js` | 9 | 6646 à 6798 | alertes : file d'attente, score, touche M |
| `ui/valorant/alertes_catalogue.js` | 29 | 6799 à 7310 | `Q` : toutes les phrases d'alerte (un seul objet) |
| `ui/valorant/alertes_declencheurs.js` | 21 | 7311 à 7581 | `LORE`, `watch(v)` : ce qui déclenche une alerte |
| `ui/valorant/alertes_direct.js` | 15 | 7582 à 7799 | alertes d'après la lecture de l'écran (`watchScreen`, `valoWatchPc`) |
| `ui/valorant/sante_pc.js` | 5 | 7800 à 7867 | santé du PC en mode Valorant, fin de la fermeture |
| `ui/deathmap/deathmap.css` | 8 | 7879 à 7958 | style de la Deathmap et du panneau 07 |
| `ui/deathmap/deathmap.html` | 3 | 7960 à 7987 | `#deathmap` |
| `ui/deathmap/deathmap.js` | 27 | 7989 à 8418 | toute la Deathmap (`window.deathmap`) |
| `ui/wrapped/wrapped.css` | 29 | 8421 à 8696 | Wrapped et paroles seules |
| `ui/wrapped/wrapped.html` | 4 | 8698 à 8753 | `#lyrics-only` et le Wrapped |
| `ui/wrapped/wrapped.js` | 27 | 8755 à 9174 | `renderWrapped`, `renderLyricsOnly`, touches W, P, T |
| `ui/phospho/phospho.css` | 7 | 9190 à 9246 | style de Phospho, écran agrandi pour les paroles |
| `ui/phospho/phospho.html` | <1 | 9248 à 9248 | `<div id="bonhomme">` (une ligne) |
| `ui/phospho/visages.js` | 22 | 9250 à 9308 | début de la fermeture, `FACE` : tous les visages |
| `ui/phospho/dessin.js` | 30 | 9309 à 9570 | jambes, bras, le SVG entier |
| `ui/phospho/sons.js` | 7 | 9571 à 9651 | petits bruits (`SFX`), Maj + B |
| `ui/phospho/poses.js` | 7 | 9652 à 9713 | `POSES` |
| `ui/phospho/etat.js` | 7 | 9714 à 9801 | ce qu'il fait en fond, réactions passagères |
| `ui/phospho/occupations.js` | 13 | 9802 à 9986 | il s'occupe tout seul |
| `ui/phospho/animation.js` | 29 | 9987 à 10367 | boucle d'animation, timidité, morceau chouchou, `frame(t)` |
| `ui/phospho/danse.js` | 18 | 10368 à 10544 | `DANCES`, les pas, le calage sur le tempo |
| `ui/phospho/ecran_paroles.js` | 15 | 10545 à 10743 | la tête devient un écran (touche P), `animFace` |
| `ui/phospho/position.js` | 7 | 10744 à 10875 | position, glisser-déposer, taille |
| `ui/phospho/evenements.js` | 30 | 10876 à 11355 | réactions aux évènements du dashboard, `readPet` |
| `ui/phospho/copies.js` | 6 | 11356 à 11450 | copie vers le boîtier (`mirror`) et vers la page /phospho |
| `ui/phospho/theremine.js` | 13 | 11451 à 11627 | thérémine (son, spectacle), `window.theremine`, `window.phospho` |
| `ui/phospho/kit.js` | 6 | 11628 à 11713 | `exportKit`, fin de la fermeture |
| `ui/paroles/karaoke.html` | 7 | 11715 à 11847 | karaoké (style + script), `window.karaokeVoice` |
| `ui/paroles/calibreur.html` | 2 | 11848 à 11887 | calibreur automatique, bouton « Auto » |
| `ui/paroles/traduction.html` | 2 | 11888 à 11922 | traduction anglaise sous la ligne en cours |
| `ui/wrapped/bouton_boitier.html` | <1 | 11923 à 11938 | bouton « Sur le boîtier » du Wrapped |
| `ui/tableau/bandeau_ecran.html` | 1 | 11939 à 11961 | bandeau « rebranche l'écran » |
| `ui/tableau/etat_ia.html` | <1 | 11962 à 11975 | ligne d'état de l'IA (`/api/ia/status`) |
| `ui/phospho/reglages_voix.html` | 3 | 11976 à 12037 | réglages de la voix et des phrases écrites |
| `ui/labo/labo.css` | 17 | 12074 à 12184 | style du labo |
| `ui/labo/labo.html` | 3 | 12186 à 12228 | `#labo` |
| `ui/labo/piece.js` | 7 | 12230 à 12335 | début de la fermeture : entrée et sortie, rubans de LED, éclairage (touche E) |
| `ui/labo/cabine_calcul.js` | 11 | 12336 à 12489 | cabine de création : fonctions de calcul (`window.labo.cabine`) |
| `ui/labo/cabines.js` | 17 | 12490 à 12666 | place des cabines, style normal (`cabineLisse`, `majLisse`) |
| `ui/labo/pixels.js` | 11 | 12667 à 12803 | style pixels (`fondPixels`, `peindrePixels`) |
| `ui/labo/mobilier.js` | 27 | 12804 à 13085 | `MEUBLES`, `mobilier()`, `meubleSVG`, `tramer` |
| `ui/labo/commandes.js` | 4 | 13086 à 13140 | dessin 8 fois par seconde, style (touche X), touches, `window.labo` |
| `ui/chambre/chambre.css` | 27 | 13159 à 13362 | style de la chambre |
| `ui/chambre/chambre.html` | 21 | 13364 à 13545 | `#chambre` |
| `ui/chambre/decor.js` | 31 | 13547 à 13792 | début de la fermeture : meubles, plantes, détails du 7 décembre, vie secrète, thérémine sur le tapis |
| `ui/chambre/ville_calcul.js` | 10 | 13793 à 13919 | ville en pixels : outils, début de `villePixels` |
| `ui/chambre/ville_ciel.js` | 8 | 13920 à 14035 | `villePixels` : le ciel |
| `ui/chambre/ville_fond.js` | 9 | 14036 à 14165 | `villePixels` : les villes du fond |
| `ui/chambre/ville_metro.js` | 10 | 14166 à 14304 | `villePixels` : métro aérien, fenêtres, boutiques |
| `ui/chambre/ville_immeubles.js` | 22 | 14305 à 14594 | `villePixels` : immeubles du premier rang (ville verte) |
| `ui/chambre/ville_rouge.js` | 11 | 14595 à 14716 | `villePixels` : la ville rouge |
| `ui/chambre/ville_rue.js` | 28 | 14717 à 15067 | `villePixels` : la rue, ville verte et ville rouge, fin de la fonction |
| `ui/chambre/murs.js` | 10 | 15068 à 15228 | `drawArt`, parallaxe, paroles du mur gauche, clic droit du décalage |
| `ui/chambre/gare.js` | 7 | 15229 à 15345 | tableau de gare (`flapClean`, `flapBoard`) |
| `ui/chambre/objets.js` | 13 | 15346 à 15555 | disques, trophée, cadre, aquarium, avis de recherche, capsule, traces de la vie secrète |
| `ui/chambre/ouverture.js` | 8 | 15556 à 15673 | inventaire, touches, entrée et sortie, `window.chambre`, fin de la fermeture |
| `ui/autres/generique.html` | 6 | 15675 à 15781 | générique de fin (touche G) : commentaire, style, HTML, script |
| `ui/tableau/textes_techniques.html` | 2 | 15782 à 15817 | textes techniques retirés de l'écran (pastille « i ») |
| `ui/paroles/decalage_clic_droit.html` | 6 | 15818 à 15905 | clic droit sur les paroles : réglage du décalage |
| `ui/autres/veille.html` | 23 | 15906 à 16292 | veille en caractères (`window.veille`) |

---

## 4. Partie B : les gros fichiers Python

À faire seulement après accord de Hedi, la partie A en service depuis quelques jours.

### 4.1 Pourquoi c'est différent de la page

- Pour la page, on recolle du texte : la preuve « identique à l'octet » existe. En Python, elle n'existe pas.
- Les fonctions d'un module partagent son état (`_state`, `_lock`, `_history`...). `valorant_source.py` a 45 noms d'état, `lyrics_source.py` en a 50.
- Les tests remplacent des fonctions à la main (`vs._load_config = ...`, `vs._api_key = ...`). Une fonction partie dans un autre fichier ne verrait plus ce remplacement, et le test deviendrait faux sans le dire.

Donc : **seules les fonctions « pures » changent de fichier.** Les autres restent. `refactor_outils/py_deplacables.py` fait le tri (il lit, il n'écrit rien) :

```bash
python3 refactor_outils/py_deplacables.py valorant_source.py --noms
```

Une fonction est déplaçable si elle ne touche à aucun état du module, si aucun test ne la remplace (ni elle, ni un nom qu'elle lit), et si tout ce qu'elle appelle dans le module est déplaçable aussi. Relancer l'outil le jour du travail : le code aura bougé.

### 4.2 La méthode, pour chaque module

1. **Sauvegarde** : `valorant_source.before-decoupe.py`, et le test.
2. **État de départ** : lancer le test du module et noter le résultat (attention au piège 6.3). Noter aussi les noms du module :
   ```bash
   python3 -c "import valorant_source as m; print('\n'.join(sorted(dir(m))))" > /tmp/noms_avant.txt
   ```
3. **Créer le nouveau module** (`valorant_parse.py`). Y coller les fonctions choisies **sans en changer une ligne**, avec leurs `import` et les constantes qu'elles lisent. Docstring en tête, en français simple.
4. **Le nouveau module n'importe jamais l'ancien** (sinon import en rond). L'ordre est : `valorant_parse` en bas, puis `valorant_stats`, puis `valorant_source` tout en haut.
5. **Dans l'ancien module**, à la place du texte parti, une ligne qui rend les mêmes noms, un par un :
   ```python
   from valorant_parse import (tier_info, tier_short, map_name, queue_name, parse_presence, ...)
   ```
   Tous les noms, y compris ceux qui commencent par `_`. Pas de `import *`. Ainsi `valorant_source.parse_presence` marche toujours pour les 16 modules qui s'en servent.
6. **Une constante** suit les fonctions qui la lisent. Si les deux côtés la lisent : elle va dans le nouveau module, l'ancien l'importe. Si un test la remplace (`vs.HISTORY_PATH = ...`) : elle reste, et l'outil a déjà gardé ses lectrices.
7. **Vérifier** :
   - règle 2 de `CLAUDE.md` sur les deux fichiers (pas d'octet nul, `py_compile`, la fin est la bonne) ;
   - les noms : `/tmp/noms_apres.txt` doit contenir tous ceux de `/tmp/noms_avant.txt` (`comm -23 /tmp/noms_avant.txt /tmp/noms_apres.txt` ne répond rien) ;
   - le texte des fonctions déplacées est le même qu'avant (comparer `ast.dump` de chaque fonction entre la sauvegarde et le nouveau module) ;
   - le test du module : même résultat qu'à l'étape 2.
8. **Les tests suivent** : les tests des fonctions déplacées vont dans `test_valorant_parse.py` (règle 5 de `CLAUDE.md`), dans le même style que le fichier d'origine. Le total de tests qui passent ne doit pas baisser.
9. **Doc** : la carte des fichiers de `CLAUDE.md` (section 5) et le `.md` du sujet.
10. Hedi relance et joue une partie (ou Ctrl+Alt+G) avant le module suivant.

Un module à la fois. Un nouveau fichier à la fois dans un module.

### 4.3 `valorant_source.py` (204 Ko) : trois nouveaux fichiers

Chiffres du 9 décembre, donnés par l'outil.

| Nouveau fichier | Ce qui y va | Taille |
|---|---|---|
| `valorant_parse.py` | sections « Tables de traduction » et « Parsing » entières (26 fonctions, toutes pures), plus les pures de « Récap » (`riot_to_v4`, `parse_comp_update`, `keep_newer`, `_iso_ms`) | environ 35 Ko |
| `valorant_stats.py` | section « Statistiques sur tout l'historique » entière (6 fonctions), les 14 pures de « Historique local » (`aggregate_stats`, `extra_stats`, `build_stats`, `team_buy`...), « Écran de sélection » (`map_report`), les 5 pures de « Ta journée », `rr_from_elo`, `row_perf`, `match_list_rows` | environ 42 Ko |
| `valorant_conseils.py` | les pures de « Conseils de l'écran de sélection » (`tips_context`, `pregame_tips`...) | environ 17 Ko |

- Une fonction utile à plusieurs nouveaux fichiers (`is_standard`, `map_name`) va dans le plus bas : `valorant_parse.py`.
- Ce qui reste dans `valorant_source.py` (environ 105 Ko) : l'état, le client local, HenrikDev, l'historique sur disque, les récaps, la Deathmap, la boucle, et toute la lecture de l'écran (3 fonctions déplaçables sur 40).
- `test_valorant_source.py` (97 Ko, 62 tests) se coupe de la même façon : `test_valorant_parse.py`, `test_valorant_stats.py`, `test_valorant_conseils.py`.

### 4.4 `lyrics_source.py` (162 Ko) : un seul nouveau fichier

- `lyrics_texte.py` : `_parse_lrc`, le nettoyage artiste et titre (4 fonctions), et les pures du scoring (`_normalize_for_match`, `_fuzzy_match`, `_check_temporal_coherence`...). Au mieux 29 Ko.
- Le reste ne bouge pas : 82 fonctions sur 117 tiennent à l'état du module ou sont remplacées par les tests. `_run` fait 425 lignes, `_load_lyrics_for` 248.
- `lyrics_source.py` restera donc autour de 133 Ko. Aller plus loin demande de regrouper l'état dans un objet, donc de réécrire. Ce plan ne le fait pas (règle 6 de `CLAUDE.md`). À décider plus tard avec Hedi, sur un besoin précis.
- Attention : les titres de section de ce fichier ne sont plus justes (la section « Quota backoff » contient la lecture des sous-titres YouTube). Se fier à l'outil, pas aux titres.

### 4.5 Ce qu'on ne touche pas, et pourquoi

1. **`control_server.py`** (82 Ko) : `do_GET` et `do_POST` sont deux chaînes de 369 et 356 lignes. Aucun test ne couvre les routes. Les découper sans filet, c'est le risque que la règle 6 interdit.
2. **`render.py`** : il est rechargé à chaud. Un fichier sorti de lui ne serait pas rechargé avec lui.
3. **`voice_worker.py`** : il tourne dans l'autre Python (`.phospho-ia/`), et il est fait de trois classes.
4. **`led_fans.py`**, **`launcher.py`**, **`coach_fiches.py`** : sous 52 Ko. `led_fans._run_inner` fait 480 lignes d'un seul tenant : rien à déplacer sans réécrire.
5. **`phospho_llm.py`** (97 Ko) : seulement 17 Ko de petites fonctions pures. Voir C2 pour ses textes.

---

## 5. Partie C : facultatif, au choix de Hedi

- **C1. Réparer `test_phosphor_ville.cjs`** (voir 6.1). Petit, utile : ce test ne protège plus rien.
- **C2. Les textes de `phospho_llm.py`** : ses 254 premières lignes (19 Ko) sont des constantes et des consignes. Elles peuvent aller dans `phospho_llm_textes.py`, réimportées par leur nom. La constante `API` reste : un test la remplace.
- **C3. Les polices de `phospho_jeu.html`** : 61 des 95 Ko de cette page sont une copie des deux polices. `phospho_page.html` fait mieux : une marque `/*POLICES*/` que le serveur remplit. Faire pareil pour le jeu change la façon de servir la page et un test : à ne faire que si Hedi le veut.
- **C4. Retirer le bloc `_HTML` de `control_server.py`** (voir 6.5).
- **C5. Une ligne de commentaire en tête de chaque morceau de fermeture** (« morceau de la fermeture Valorant, voir ui/page.html »). La page change alors de quelques commentaires : plus de preuve à l'octet, vérification par `--verifie` et les tests.

---

## 6. Pièges trouvés en préparant ce plan

- **6.1 `test_phosphor_ville.cjs` échoue déjà**, avant tout changement : 7 tests, `VILLE_W is not defined`. Le test découpe `drawArt` dans la page, mais `VILLE_W` est défini plus haut depuis que la ville est dessinée par `villePixels`. Ne pas le compter comme une casse du découpage. Ne pas le réparer pendant la partie A.
- **6.2 `test_phospho_jeu.cjs` se tait si la page manque.** Son test des couleurs commence par `if (!fs.existsSync(dashboard)) return;`. Sans le changement de l'étape A5, il passerait en vert sans rien vérifier dès que `phosphor_ui.html` est retiré.
- **6.3 « NO TESTS RAN » n'est pas un succès.** `python3 -m unittest test_valorant_source` ne lance rien : ce fichier se lance avec `python3 test_valorant_source.py` (62 tests, le code de sortie dit s'il y a un échec). Pareil pour `test_lyrics_scoring.py` et quelques autres. Lire les premières lignes de chaque test pour savoir comment le lancer.
- **6.4 Fins de ligne.** La page sur le disque est en CRLF, mais le serveur l'envoie en `\n` (`read_text` les traduit). `ui_assemble.page()` fait pareil ; `ui_assemble.octets()` garde le CRLF. Ne pas « corriger » ça.
- **6.5 `_HTML` est du code mort.** En haut de `control_server.py`, un bloc lit `phosphor_ui.html` dans `_HTML` avec une page de secours. `_HTML` n'est lu nulle part. Après la découpe, ce bloc prendra sa page de secours sans effet. Le laisser pendant la partie A.
- **6.6 `.gitignore`** ignore `*.before-*.html`, `.py`, `.cjs`, `.toml`, `.json`, mais pas `.css` ni `.js`. Sans l'étape A5, les sauvegardes des morceaux partiraient dans git.
- **6.7 Deux coupes ne sont pas « propres » et c'est voulu** (sinon la page changerait) :
   - la ligne 1925 de l'ancienne page contient `</style></head><body>` puis 12 Ko de HTML. Le début reste dans le squelette, la suite ouvre `ui/tableau/page.html` ;
   - `ui/tableau/polices.css` commence par les deux lignes de commentaire du thème, parce que les polices sont au milieu du thème.
- **6.8 Écritures abîmées.** L'étape A3 écrit 109 fichiers d'un coup. Lancer l'outil avec le Python du PC, dans le dossier du PC. `--compare` voit tout fichier abîmé : c'est pour ça qu'il vient juste après.
- **6.9 Il n'y a pas de route `/ui/...`.** Les morceaux ne sont pas servis un par un. Ne pas ajouter de `<script src>` ou de `<link>` vers eux.

---

## 7. Ce que ce plan ne fait pas

1. Il ne change aucun comportement : ni la page, ni les LED, ni Phospho, ni le boîtier.
2. Il ne transforme pas les fermetures en vrais modules JavaScript. Si un jour c'est voulu : bloc par bloc, en commençant par ceux qui ont déjà une porte d'entrée nette (`window.veille`, `window.deathmap`), jamais tout d'un coup.
3. Il ne supprime aucune donnée ni aucune sauvegarde `.before`.
4. Il ne commite rien sans demande de Hedi.

---

## 8. Compte rendu attendu à la fin de chaque partie

Court, en mots simples, pour Hedi :

1. Ce qui a été fait (les étapes passées).
2. Les résultats des tests, avant et après, côte à côte.
3. La réponse de `--compare` (partie A).
4. Ce qui reste à faire par Hedi (relancer, regarder, dire si on commite).
5. Tout ce qui a surpris en route.
