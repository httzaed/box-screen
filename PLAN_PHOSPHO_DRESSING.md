# PLAN : le dressing de Phospho (touche H)

## 0. État : construit (9 décembre, fin de journée)

Les parties 3.1 à 3.4 sont faites. Ce qui a changé par rapport au plan ci-dessous :

1. **Les cintres sont sur les deux murs** (8 par mur), pas seulement à gauche. Le fond est pour l'atelier : miroir au milieu, table de couture à gauche, mannequin à droite. Sinon les cintres cachaient le mannequin.
2. **La tenue portée laisse son cintre vide** (« Il la porte ») : il l'a sur lui.
3. **Le cintre choisi sort du portant** vers l'allée (seulement `transform`), sinon il restait caché derrière ses voisins.
4. **Aperçus en image** (`apercu(id, 'phospho' | 'cintre')`) : 'cintre' montre les habits seuls, sans tête, mains ni chaussures. Couronne et bonnet : le chapeau seul.
5. **Page /phospho** : un onglet « Dressing » dans « Ses trucs » (lecture seule).
6. **`phospho_vie.for_prompt()`** donne maintenant toujours la ligne de la tenue du jour : son cerveau sait ce qu'il porte.
7. Couleurs : celles proposées en 3.2 (fourrure panthère menthe pâle à taches noires, dans la palette Phosphor). Si Hedi veut une vraie panthère fauve : `PAN` dans `ui/phospho/tenues.js`.

Tests : `python3 -m unittest test_phospho_dressing test_phospho_vie`, `node --test test_phosphor_dressing.cjs`.

Écrit le 9 décembre pour passer le relais. À lire avant de continuer.

## 1. Ce que Hedi a choisi

1. **Touche** : H (D est prise par la Deathmap). Ajouter H à la liste des lettres prises dans `CLAUDE.md`.
2. **Lieu** : une troisième pièce 3D, comme le labo. Pas un coin de la chambre.
3. **Qui choisit** : Phospho s'habille seul chaque matin. Hedi peut imposer une tenue dans le dressing.
4. **Garde-robe** : une base au départ, des tenues qui arrivent avec le temps, et des tenues qu'il coud la nuit.
5. **Tenues demandées par Hedi (obligatoires, dans la base)** : fourrure panthère, costume trois pièces, salopette.

## 2. Ce qui est fait

| Fichier | État |
|---|---|
| `phospho_dressing.py` | fait. Garde-robe, couture de nuit, choix du matin, choix de Hedi. Sans IA, sans réseau. |
| `test_phospho_dressing.py` | fait. 25 tests, tous verts (`python3 -m unittest test_phospho_dressing`). Un test est sauté tant que `ui/phospho/tenues.js` n'existe pas. |

Rien d'autre n'a été touché. Aucun fichier existant n'a été modifié. Rien n'appelle encore le module.

Ce que fait `phospho_dressing.py` :

- `CATALOGUE` : 16 tenues. Base : `sweat`, `noir`, `pyjama`, `panthere`, `costume`, `salopette`. Évènement : `noel` (décembre seulement), `merch` (sweat de l'artiste du mois), `maillot` (3 victoires le même jour), `couronne` (montée de rang). Couture : `echarpe`, `bonnet`, `noeud`, `blouse`, `cape`, `echarpe2`.
- `COUTURE` : le programme, 18 nuits en tout. Une nuit = une étape. Les premières coutures sont ratées (écharpe trop longue, bonnet trop grand), puis il progresse. Même idée que le thérémine.
- `nuit(now)` : une étape de couture, 16 h au moins entre deux nuits.
- `du_jour(now)` : la tenue portée et la raison. Le jour commence à 6 h. Pyjama tout seul de 23 h à 6 h, sauf si Hedi a choisi.
- `imposer(id)` : Hedi choisit, ça tient jusqu'au lendemain matin. `imposer(None)` rend le choix à Phospho.
- `view()` : ce que la page reçoit. Les tenues à venir ne sont pas nommées (`a_venir` = leur nombre). La couture en cours non plus : le mannequin reste sous un drap. Le carnet de couture ne montre que les projets finis.
- `dit(id)` : la page a annoncé une nouvelle tenue.
- `for_prompt()` : une ligne pour son cerveau.
- Fichier d'état : `phospho_dressing.json`, à côté de `phospho_vie.json`.

## 3. Ce qui reste, dans l'ordre

### 3.1 Petits branchements Python (rapide)

1. `.gitignore` : ajouter `phospho_dressing.json` après `phospho_theremine.json`.
2. `phospho_vie.py`, dans `observe()`, après `_lecon(now)` : appeler `phospho_dressing.nuit(now)` dans un `try / except`, comme `_lecon`. Dans `for_prompt()`, ajouter la ligne de `phospho_dressing.for_prompt()` comme celle du thérémine.
3. `control_server.py` :
   - GET, à côté de `/api/phospho/theremine` : `elif p == "/api/phospho/dressing":` renvoie `json.dumps(phospho_dressing.view(), ensure_ascii=False)`.
   - POST : ajouter `["api", "phospho", "dressing"]` à la liste des chemins (celle qui contient `theremine`), puis :
     - corps `{"tenue": "costume"}` ou `{"tenue": null}` : `imposer(...)`, erreur 400 si `False` ;
     - corps `{"dit": "echarpe"}` : `dit(...)`.
     - répondre avec `view()` pour que la page se mette à jour en un seul appel.
4. Tests à compléter avec ces changements (`test_phospho_vie`, test du serveur s'il y en a un pour ces routes).

### 3.2 Dessiner les tenues : `ui/phospho/tenues.js` (le gros morceau)

Nouveau morceau dans la fermeture de Phospho. Ligne `@inclure` juste avant `ui/phospho/kit.js` (après `theremine.js`, où `window.phospho` est créé).

Le test Python attend ce format exact, pour comparer les identifiants avec le catalogue :

```js
  const TENUES = {
    sweat: { ... },
    noir: { ... },
    ...
  };
  // ── Fin des tenues
```

(4 espaces devant chaque identifiant, une tenue par ligne de départ.)

Ce que j'ai vérifié dans le dessin (`ui/phospho/dessin.js`, repère 420 x 540) :

- Couleurs du sweat : variables `--bx-l`, `--bx-m`, `--bx-d` sur `#bonhomme` (dégradés `bxm-suit` et `bxm-limb`). Les bras prennent donc la couleur tout seuls.
- En Valorant, `body.valo #bonhomme` remet le rouge. Un style posé en ligne passerait devant : **en mode Valorant, retirer les variables en ligne et cacher toutes les pièces** (il garde sa tenue rouge de match).
- Pantalon : couleurs écrites en dur dans `bxm-pants` et `bxm-cargo`. À passer en variables avec valeur de secours, par exemple `var(--bx-p1,#363a45)`, pour le costume et le pyjama.
- Constantes de la fermeture utilisables : `TORSO`, `HEM`, `POCKET`, `arm()`, `G` (tous les groupes), `root`.
- Repères : tête x 64 à 336, y 52 à 274. Antenne en (296, 44) : laisser la place (bonnet et couronne décalés à gauche). Torse x 110 à 290, y 284 à 395. Ourlet y 391 à 411. Poche y 344 à 390. Bras gauche x = 113, droit x = 253, poignet y 364 à 377, main en y 388. Jambes y 392 à 470, chaussures jusqu'à 486.

Méthode prévue (une pièce = un groupe `<g data-tenue="nom" display="none">`) :

1. **Où poser les groupes**
   - `dos` : premier enfant de `#bxm-body` (cape).
   - `torse` : juste **avant** `#bxm-tback`. Comme ça la vue de dos le recouvre pendant le tour sur lui-même, sans toucher à `animation.js`.
   - `tete` : dernier enfant de `#bxm-head`.
   - manches : cloner le premier `path` de `#bxm-arml` / `#bxm-armr` et de `#bxm-forel` / `#bxm-forer`, changer son `fill` (motif), et l'insérer avant la première `ellipse` de l'avant-bras (sous la main, sur le poignet).
2. **Une tenue qui couvre le sweat** (costume, fourrure, blouse, pyjama, pull, maillot) commence par un cache du col (`M144 300 Q142 272 172 267 Q200 261 228 267 Q258 272 256 300 Z`) puis `TORSO` rempli. Poche, logo et cordons disparaissent dessous.
3. **Motifs** dans les `<defs>` : `bxm-pan` (rosettes de panthère), `bxm-pyj` (rayures), `bxm-fin` (fines rayures du costume). Garder le préfixe `bxm-` partout.
4. **Aperçus pour le dressing** : cloner le dessin au repos, remplacer `bxm-` par un autre préfixe dans le texte (sinon les dégradés pointent vers le vrai Phospho), afficher les pièces de la tenue, poser les variables de couleur. Un seul dessin sert partout.
5. `kit.js` : la tenue `normal` du kit doit suivre la tenue portée (couleurs + pièces), et `version()` doit contenir l'identifiant de la tenue. Sinon le boîtier et le bureau gardent l'ancien sweat quand la page dort.
6. `copies.js` : rien à changer a priori. La copie vers le téléphone renvoie le dessin entier quand le nombre d'éléments change, et les attributs qui diffèrent ensuite. À vérifier quand même : les variables `--bx-p1` etc. ne sont pas dans la liste `vars` envoyée.
7. API : `window.phospho.tenue(id)` et `window.phospho.tenues` (liste, aperçu).
8. La page demande `/api/phospho/dressing` au chargement puis toutes les 60 s (pyjama à 23 h, nouveau jour, tenue neuve).
9. Annonce d'une tenue neuve : `window.phospho.dire(annonce, 9000)` au calme, un tour sur lui-même, puis POST `{"dit": id}`. Ne pas tomber en même temps que le spectacle du thérémine (`window.theremine.on`).

Couleurs. Règle du projet : ne pas inventer de couleurs. Proposition, à faire valider par Hedi :

| Tenue | Couleurs |
|---|---|
| `noir`, `merch`, `noeud` | gris et noirs déjà dans le dessin (`#3a3e48`, `#1a1c22`, `#0b0c0f`) |
| `panthere` | fond menthe pâle (`#d6f5e3`, `#8fb39f`, `#4d6e5c`), rosettes noires, cœur des taches dans la couleur du thème, col et poignets en fourrure claire |
| `costume` | anthracite du boîtier de sa tête (`#4a4f5b`, `#262a33`, `#111318`), chemise `#e8ebf0`, cravate et pochette dans la couleur du thème |
| `salopette` | son pantalon actuel qui monte en bavette, boutons `#c9ced8`, un tournevis dans la poche |
| `pyjama` | `#8fb39f`, `#4d6e5c`, `#1d3a2b`, rayures, bonnet de nuit |
| `noel` | vert du sweat, zigzags blancs et rouges (rouge du thème Valorant) |
| `maillot` | rouges du thème Valorant, bandes blanches, « HEDI » |
| `blouse` | blancs du labo, stylos bleu `#2b8cff` (couleurs réservées au labo : la blouse en vient) |

### 3.3 La pièce : dossier `ui/dressing/`

- Bloc à part (style, HTML, script), classes `dr-`. À placer **avant** le bloc du labo dans `ui/page.html` : ses touches passent en premier, et le test du labo (qui cherche le labo juste avant la chambre) reste vert.
- Coquille : copier celle du labo (`labo/piece.js`, `labo/labo.css`), longueur `--len:1200px` comme la chambre. Garder les `zoom` des faces (mémoire graphique).
- Règles du labo à respecter : pas de filtre CSS, un dessin posé ne change plus (seuls `transform` et `opacity` bougent), rester sous la mémoire de la chambre.
- Contenu prévu :
  1. mur gauche : le portant, une tenue par cintre (plans debout face à nous, en profondeur, comme les cabines). Cintres vides pour les tenues à venir, sans nom ;
  2. mur du fond : un grand miroir avec le reflet de Phospho dans sa tenue, et une étiquette « aujourd'hui » avec la raison ;
  3. mur droit : l'atelier. Machine à coudre, mannequin sous un drap tant que le projet n'est pas fini, carnet de couture.
- Touches : H ouvrir ou fermer, ←/→ choisir un cintre, Entrée la porter, Retour arrière rendre le choix à Phospho, R passer dans la chambre, Échap fermer.
- Une seule pièce à la fois : `show()` ferme la chambre et le labo. Pour l'inverse sans toucher à leurs fichiers : surveiller les classes `labo-ici` et `chambre-open` sur `body` et fermer le dressing quand elles arrivent.
- Phospho passe au-dessus : classe `dressing-ici` sur `body` dès l'ouverture (même raison que `labo-ici`).
- `window.dressing.show() / hide() / toggle()`.
- Test : `test_phosphor_dressing.cjs`, sur le modèle de `test_phosphor_labo.cjs`.

### 3.4 Pour finir

1. `python3 ui_assemble.py --verifie && node ui_assemble.cjs --verifie`.
2. `CLAUDE.md` : tableau Phospho (5.5), routes (5.6), dossier `ui/dressing/` (5.7), touches (6), données (8).
3. Phospho a aussi une page `/phospho` (téléphone) : bouton « Ses trucs », ajouter sa tenue du jour.

## 4. Idées gardées pour plus tard

- Combiner les accessoires cousus avec les tenues (bonnet + écharpe les jours froids).
- Après le programme de couture : de nouveaux projets (le programme s'allonge en ajoutant une entrée dans `CATALOGUE` et dans `COUTURE`).
- Une tenue par agent Valorant ou par genre de musique.
