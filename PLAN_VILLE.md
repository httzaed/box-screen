# PLAN : la ville de Phospho (touche Y)

Écrit le 11 décembre au soir, à partir du croquis fait avec Hedi le même soir. À lire avant de continuer.

## 0. État : toutes les étapes faites sauf la 8 (les habitants, Hedi verra plus tard) ; la 7 en simple (11 décembre, soir)

1. **Choix de Hedi après le plan** : le fond rouge ne doit plus être une dystopie. Le mur de la chambre montre la même ville en vert et en rouge : seule la palette suit le thème. `villePrete(ph)` appelle `villePixels(false, ph)` ; la dystopie (`villePixels(true, …)`, `ui/chambre/ville_rouge.js`) n'est plus dessinée.
2. **Étape 0** : `test_phosphor_ville.cjs` réécrit (640 x 360, couleurs lues dans `chambre.css`, même ville dans les deux thèmes, clarté, métro, soleil). `CLAUDE.md` corrigé.
3. **Étape 1** : l'écran de la ville, dossier `ui/ville/`, touche Y. La ville du mur répétée sur les 8 quartiers. Test : `test_phosphor_ville_ecran.cjs`.
4. **Étape 2** : chaque quartier a sa rue (`ui/chambre/ville_quartiers.js`). Le ciel, les nuages et la ville du fond sont les mêmes partout ; seule la rue (plan 3) change. Premières rues, avec les immeubles existants et quelques outils nouveaux :
   - Labo : ateliers, le grand immeuble « LABO » et son antenne.
   - Artistes : six tours de verre sans nom, une palissade et une grue (les noms et les hauteurs arrivent à l'étape 4).
   - Gare : la gare et son horloge, « GRANDES LIGNES », le métro, le kiosque, l'abribus, des taxis.
   - Mairie : colonnes, enseigne, drapeau, entre un immeuble haussmannien et des boutiques.
   - Arène : un stade en arc, ses arcades et deux pylônes de projecteurs (en attendant l'étape 6).
   - Boulevard : la rue du mur, sans son train.
   - Jardins : la coop, une serre, la cantine, les graines, des toits plantés et des arbres.
   - Chez Phospho : sa petite maison (toit pointu, œil-de-bœuf, sa tête-écran au-dessus de la porte), une laverie, une boulangerie, un disquaire.
   Chaque quartier a sa plaque de rue. On arrive chez Phospho.
5. **Étape 3** : `ville.py` et GET `/api/ville` (`test_ville.py`). Une partie par quartier, chacune avec sa `version`. Pour l'instant seulement `artistes` ; les autres parties arrivent avec leurs étapes (5 à 11).
6. **Étape 4** : le quartier des artistes suit tes écoutes. Ce qui a changé par rapport à la partie 3.2 : la place. Une rue fait un écran, il tient 11 tours, pas 50. Donc 11 parcelles : tes 10 artistes les plus écoutés, plus une parcelle pour le meilleur nouvel artiste (sa tour en chantier, avec la grue). La largeur d'une tour suit la longueur du nom, sa hauteur va de 80 à 250 pixels. L'artiste du mois a des fenêtres presque blanches, une antenne et des arêtes allumées. Le 11 décembre : THEODORA en tête, La Rvfleuze en chantier.
7. **Le quartier d'affaires** (demande de Hedi, même soir) : les tours ne sont plus côte à côte ni rangées par taille. Chaque parcelle a sa place (ton plus écouté au milieu), les tours sont larges et se chevauchent, les plus hautes derrière, et aucun nom n'est caché. Quatre formes de tour : verre, bandes, gradins, biseau.
8. **Étape 5** : la rame du métro, c'est le morceau en cours, avec « ARTISTE - TITRE » sur son flanc. Elle fait le tour de la ville pendant le morceau (de la gare à la gare), va à la station suivante en pause, dort en gare quand rien ne joue. Chaque quartier a sa station au milieu du tablier, avec son nom. Le tablier est maintenant sur sa propre couche : la rame passe derrière les immeubles. La place devant la gare a été dégagée pour qu'on voie la rame à quai. Le tableau à palettes de la gare : pas encore (le tableau de la chambre le fait déjà).
9. **Le métro plus haut** (demande de Hedi, même soir : « on la voit pas ») : dans l'écran de la ville, le tablier passe à la ligne 82 au lieu de 192, au-dessus des immeubles bas ; la rame passe derrière les tours des artistes et les immeubles hauts du boulevard. Le mur de la chambre garde son métro. La mairie a été baissée pour que son drapeau reste sous le métro.
10. **Le métro monte et descend** (demande de Hedi, même soir : « à des endroits stratégiques ») : chaque station a sa hauteur, le tablier est plat autour d'elle et monte ou descend en douceur entre deux (21° au plus). Haut pour passer au-dessus des tours des artistes et du drapeau de la mairie (la mairie a retrouvé sa hauteur), bas sur la place de la gare (la rame sort de la grande halle), au-dessus des gradins de l'arène et au ras de la serre des jardins (la serre est passée sous la station, la cantine à sa place). Chaque voiture de la rame penche avec le tablier.
11. **La pause** (demande de Hedi, même soir) : les fenêtres de la rame clignotent puis s'éteignent, la rame ralentit pendant ce temps et s'arrête là où elle est. Au play, les lumières se rallument et elle repart. Le titre reste lisible. Avant, elle allait à la station suivante.
12. **Les escalators** (demande de Hedi, même soir) : un seul modèle de volée (56 x 40 pixels), répliqué en zigzag du trottoir jusqu'au bout du quai, à droite de chaque station, avec une entrée « M » en bas. Les marches bougent : une seule planche de 4 images pour toutes les volées, qui défile par transform, toutes sur la même horloge ; le navigateur les anime seul, rien n'est calculé à chaque image.
13. **Étape 6, l'arène** : éteinte hors partie. Pendant un match (PREGAME, INGAME), les arcades et les projecteurs s'allument, la foule entre par la grande porte, le tableau affiche « VS » puis le score de la manche (ton équipe en vert, l'autre en rouge). À la fin : quand tu arrives à l'arène dans les 15 minutes, victoire, feu d'artifice ; défaite, les lumières s'éteignent une à une. Avant, le stade t'attend allumé avec le score final. La statue en or de ton agent du mois devant l'entrée (Hush), un drapeau sur le toit pour chaque montée de rang. Une montée de rang, c'est un nouveau meilleur rang de l'acte en compétitive (le placement ne compte pas, un aller-retour Or 1 / Or 2 non plus, sinon il y en aurait eu 31) : 15 drapeaux le 11 décembre, gardés dans `ville.json`.
14. **Étape 7, en simple** (choix de Hedi : « quelque chose de basique pour l'instant, on développe plus tard ») : l'arrêté du jour sur un panneau devant la mairie, « ARRETE N 1 » puis le texte. 30 arrêtés écrits à l'avance dans `phospho_ville.toml`, un par jour (la journée commence à 6 h), dans l'ordre, puis on recommence. Pas encore : le visage de Phospho au fronton, l'arrêté au briefing, l'arrêté qui se voit en ville.
15. **Les habitants** (étape 8, commencée le 15 décembre) : 12 fondateurs le premier jour, puis une naissance à chaque étape d'écoute (choix de Hedi). Fait : la liste (`phospho_habitants.toml`, validée par Hedi, Victor remplacé par Simone) et leur sortie du labo (touche N). Fait le 16 décembre : ils vivent dans leur quartier (`ui/ville/habitants.js`), avec leurs heures, leurs rencontres et leur fiche. Ensuite : une histoire de 7 jours, la tour de verre contre les jardins, avec une conséquence dessinée chaque matin.
16. **Étape 9, le boulevard** : trois devantures. Le cinéma (celui du mur) : le soir, sa marquise annonce « TA JOURNEE » et les gens font la queue ; quand tu as vu le générique de fin de journée jusqu'au bout, « COMPLET » et la file s'en va. Le kiosque à musique, à la place des étals du marché, sous les guirlandes : le numéro de la dernière leçon de thérémine sur l'estrade, et le matin qui suit une leçon (6 h à 13 h), Phospho y joue, des notes montent. L'atelier de couture, à la place du fleuriste : la tenue du jour de Phospho en vitrine, et au fond un mannequin sous un drap tant qu'il coud (rien de la surprise). Sur le boulevard, l'escalator est passé à gauche du quai : à droite, il cachait le cinéma.
17. **Étape 10, les jardins** : ils poussent avec tes jours de musique d'affilée. Un cran par jour de musique qui suit un jour de musique ; une série cassée, ils s'arrêtent, ils ne meurent pas (31 crans le 11 décembre, pleins à 90). Les arbres grandissent, le lierre monte sur les façades, des fleurs le long du trottoir. La série en cours sur un panneau (« 18 JOURS »). L'allée des disques d'or à droite : un disque par numéro 1 du classement du dimanche (un socle vide en attendant le premier).
18. **Étape 11, chez Phospho et le mur** : par les fenêtres de sa maison, sa chambre (le tableau de gare à gauche, la cheminée à droite, son feu qui vacille). La rame du mur de la chambre est maintenant celle du morceau en cours : le titre sur le flanc, les fenêtres allumées quand ça joue, éteintes en pause ou quand rien ne joue. La vue de sa fenêtre et le mur sont ainsi la même ville. Pas retenu : sa fenêtre qui s'éteint quand il dort, les sacs poubelle.
19. **Étape 12, pour finir** : la page /phospho a un onglet « Sa ville » dans « Ses trucs » : l'arrêté du jour en clair (avec ses accents), les jours de musique d'affilée, la pousse des jardins, la statue et les drapeaux de l'arène, le kiosque, les trois plus hautes tours. `CLAUDE.md` est à jour (`ville.py`, la route `/api/ville`, `ui/ville/`, la touche Y, `ville.json`). Vérifié : `ui_assemble --verifie`, tous les tests de la ville.
20. **La circulation** (demande de Hedi, 11 décembre, après l'étape 12) : les véhicules roulent et font le tour de la ville, sur deux voies (en haut vers la gauche, en bas vers la droite), 16 par voie, tous à la même vitesse sur une voie. Ils ne sont plus dans le dessin des rues : une planche, deux copies de chaque véhicule à un tour d'écart, une seule horloge. Le trottoir d'en face passe devant eux. Le mur de la chambre ne change pas. Plus tard, si Hedi veut : qu'ils s'arrêtent aux feux et aux passages piétons.


---

## 1. La ville en 5 lignes

- La ville de Phospho est faite de la vie de Hedi. Chaque quartier lit quelque chose que Box Screen sait déjà : écoutes, Valorant, humeur de Phospho, nuits, ménage.
- On la voit en grand sur un nouvel écran (touche Y) : un long panorama en pixel art qu'on fait défiler, avec un métro aérien au-dessus des bâtiments, qui passe derrière les tours des artistes.
- Le mur du fond de la chambre montre un morceau de la même ville : la vue depuis la fenêtre de Phospho.
- Aucun appel à Claude : tout est calculé, ou écrit à l'avance (Hedi surveille les tokens).
- On construit un quartier à la fois. Hedi teste et commite entre deux.

---

## 2. Ce que Hedi a déjà dit

1. Il veut une ville qui vit seule et qui est politique. C'est ce qui l'a accroché dans « la ville vivante » (6 décembre).
2. Utopie en vert, dystopie en rouge (mur de la chambre, 5 décembre). **Changé le 11 décembre** : la même ville en vert et en rouge, plus de dystopie.
3. Sa base de dessin : `ville_pixel_art.py`, et la ville actuelle du mur (8 décembre). On garde ces outils.
4. Croquis du 11 décembre : six lieux (labo, artistes, gare, mairie, arène, jardins). Puis un métro aérien au-dessus des bâtiments, qui passe derrière les tours des artistes.
5. « La ville du mur : un projet à part entière » (`CLAUDE.md`, 11 décembre).

---

## 3. Le tour de la ville

De gauche à droite. Le panorama fait le tour : après Chez Phospho, on revient au labo. Le métro est une ligne en boucle, une station par quartier.

```
 labo · artistes · gare · mairie · arène · boulevard · jardins · chez Phospho · (labo...)
 ══════════════ métro aérien, au-dessus des bâtiments, une station par quartier ══════════════
```

Pour chaque quartier : ce qu'on voit, ce qui le fait vivre, d'où vient la donnée.

### 3.1 Le labo

1. **On voit** : le bâtiment à coupole, les cabines par les vitres, la porte ronde du sas. Des petits Phospho en sortent et marchent vers la ville.
2. **Ce qui le fait vivre** : chaque étape de ton écoute (100e écoute d'un morceau, jours de musique d'affilée...) fait naître un habitant. Il sort du sas le jour de l'étape et part s'installer en ville. Avec les paliers actuels : 2 ou 3 par semaine.
3. **Les habitants** se promènent dans toute la ville. Chacun garde son étape : un clic sur lui, « né le jour de ta 100e écoute de Witchy ».
4. **Données** : `etapes.json` (`dernieres`). Les habitants sont gardés dans `ville.json`, jamais effacés.

### 3.2 Le quartier des artistes

1. **On voit** : une tour par artiste, son nom en haut dans la petite police de pixels (3 x 5).
2. **Hauteur** : le nombre d'écoutes de l'artiste, nettoyé comme le Wrapped (`wrapped._prepare` : sans les débats ni les infos). Échelle en racine carrée, sinon le premier écrase tout (avant nettoyage, le 11 décembre : 236 écoutes pour le premier, 26 pour le 30e).
3. **Quels artistes** : ceux qui ont au moins 10 écoutes. Environ 50 aujourd'hui avant nettoyage, donc moins après.
4. **Artiste du mois** (`phospho_gouts`) : tour toute allumée, antenne qui brille.
5. **Nouvel artiste** (première écoute il y a moins de 14 jours) : un chantier avec une grue. La tour monte au fil des écoutes.
6. **Artiste oublié** (pas écouté depuis 60 jours, même règle que les extraits) : tour éteinte, lierre qui monte. Elle se rallume quand il revient.
7. **Place fixe** : chaque tour garde sa parcelle, dans l'ordre d'arrivée (`ville.json`). La ligne des toits ne se mélange pas d'un jour à l'autre.
8. **Le métro** passe derrière les tours hautes et au-dessus des petites (croquis).

### 3.3 La gare

1. **On voit** : la gare et son horloge, le tableau à palettes au-dessus de l'entrée, et au-dessus la station du métro sous un auvent.
2. **La rame, c'est le morceau en cours.** Elle fait le tour de la ville pendant la durée du morceau : sa place suit la position dans le morceau. Le titre est écrit sur son flanc. Pause : elle s'arrête à la station la plus proche. Rien ne joue : elle dort en gare.
3. **Le tableau à palettes** donne le titre et l'artiste, comme celui de la chambre.
4. **Données** : ce que la page reçoit déjà (`liveLyrics`, `/api/status`, `music_on`). La position vient du lecteur, comme pour `rythme_prevu.py`.

### 3.4 La mairie

1. **On voit** : colonnes, fronton, et le visage de Phospho sur un écran au milieu du fronton. Un drapeau.
2. **Le visage** suit son humeur du jour (`phospho_humeur`).
3. **L'arrêté du jour**, sur le panneau devant la mairie. Un par jour, écrit à l'avance dans `phospho_ville.toml` (sans IA), dans la culture politique de Phospho. Exemples :
   - « Arrêté n° 1 : le métro est gratuit. Tout le monde monte. »
   - « Arrêté n° 14 : les loyers sont gelés jusqu'au printemps. »
   - « Arrêté n° 27 : la pub de la tour de verre devient un mur d'expression libre. »
4. **Le matin**, Phospho lit l'arrêté dans son briefing. Quand c'est possible, l'arrêté se voit en ville le jour même : métro gratuit, les portiques de la station restent ouverts ; pub remplacée, le panneau change.
5. **Données** : `phospho_humeur`, `phospho_ville.toml`, numéro de l'arrêté dans `ville.json`.

### 3.5 L'arène

1. **On voit** : un stade, deux pylônes de projecteurs, un tableau de score. C'est la seule touche de rouge dans la ville verte (rouge = Valorant).
2. **Hors partie** : éteinte, quelques habitants devant.
3. **Partie lancée** (PREGAME, INGAME) : projecteurs allumés, foule d'habitants qui entre, score de la manche sur le tableau.
4. **Victoire** : feu d'artifice au-dessus du stade. **Défaite** : les lumières s'éteignent une à une.
5. **Devant l'entrée** : la statue de ton agent du mois (le même que la figurine de la chambre).
6. **Montée de rang** : un drapeau de plus sur le toit (gardé dans `ville.json`).
7. **Données** : `/api/valorant/screen` (déjà lu par la page), `phospho_chambre.figurine()`, `valorant_history.json`.

### 3.6 Le boulevard

Trois devantures qui montrent la vie de Phospho :

1. **Le cinéma** : le soir, la marquise annonce le générique de fin de journée. Quand Hedi le regarde, la file se forme devant. (La ville du mur a déjà un cinéma et sa file : le reprendre.)
2. **Le kiosque à musique** : le matin du spectacle du thérémine, Phospho y joue, les habitants autour. Le numéro de la leçon est sur l'affiche.
3. **L'atelier de couture** : en vitrine, la tenue du jour. Au fond, un mannequin sous un drap tant qu'il coud. Rien de la surprise n'est montré, comme dans le dressing.
4. **Données** : `phospho_theremine`, `phospho_dressing.view()`, l'évènement `generique-fin`.

### 3.7 Les jardins

1. **On voit** : la coop avec ses toits plantés, la cantine, des serres.
2. **Ils poussent** avec les jours de musique d'affilée (`etapes.serie`). Une série cassée : ils arrêtent de pousser, ils ne meurent pas.
3. **L'allée des disques d'or** : un disque sur un socle pour chaque numéro 1 du classement du dimanche (`phospho_classement.disques_or()`), comme le mur de la chambre.

### 3.8 Chez Phospho

1. **On voit** : sa petite maison. Par la fenêtre, sa chambre (le tableau de gare, la cheminée qui rougeoie).
2. **Pas retenu** (Hedi, 11 décembre) : la fenêtre qui s'éteint quand il dort (puis la ville fenêtre par fenêtre), et les sacs poubelle devant sa porte quand l'appart est en bazar.
3. **La vue depuis sa fenêtre**, c'est le mur du fond de la chambre. C'est ici que les deux se rejoignent.

---

## 4. Comment elle vit

1. **L'heure** : jour, couchant, nuit, comme le mur (`phase()` de `chambre/murs.js`).
2. **Le sommeil** : quand Phospho dort, la ville dort.
3. **Le vert et le rouge** : en thème Valorant, la même ville passe au rouge toute seule (les 17 couleurs viennent du thème, `villePalette`). Rien à dessiner en plus, et plus de dystopie (choix de Hedi, 11 décembre).
4. **Ce qui ne bouge pas** : la ville est tirée avec une graine fixe, comme le mur. Seules les données la changent.

---

## 5. Comment c'est fait

Ne pas réécrire ce qui marche (règle 6). La ville du mur a déjà tout : 4 plans en parallaxe, 640 x 360 pixels par plan, 17 couleurs du thème, tramage, halos, polices en pixels, immeubles, métro aérien, passants, voitures.

1. **Un écran à part** : dossier `ui/ville/` (style, HTML, script, une fermeture). Classes `vl-` (`vi-` est déjà pris par Valorant).
   - Touche Y. ← → défiler, 1 à 8 aller à un quartier, R passer dans la chambre, Échap fermer.
   - Une seule pièce à la fois : ouvrir la ville ferme la chambre, le labo et le dressing.
   - Phospho passe au-dessus : classe `ville-ici` sur `body` dès l'ouverture, comme `labo-ici`.
   - `window.ville.show() / hide() / toggle()`.
2. **Le dessin** : `villePixels` reste la seule fonction de dessin de la ville.
   - On lui ajoute un quartier : `villePixels(valo, ph, quartier, donnees)`. Sans quartier, c'est la scène d'aujourd'hui, au pixel près : le mur de la chambre ne change pas (un test le prouve).
   - Un quartier = un tronçon de 640 pixels.
   - Les quartiers vont dans de nouveaux morceaux, **entre `chambre/ville_rouge.js` et `chambre/ville_rue.js`** : `villePixels` est une seule fonction de `ville_calcul.js` à `ville_rue.js`, ils doivent être dedans pour avoir les outils (`R`, `P`, `SPR`...). Le choix du quartier se fait au début de la composition, dans `ville_rue.js`.
   - `villePixels` est dans la fermeture de la chambre. Pour l'écran de la ville, l'exposer une fois : `window.chambre.ville = { pixels: villePixels, palette: villePalette }`, à côté du reste de `window.chambre`.
3. **Ce qui bouge** (la rame, les fenêtres qui s'éteignent, le feu d'artifice, les habitants qui marchent) n'est pas dans `villePixels`. Une petite toile par-dessus, redessinée seulement quand ça bouge. Même règle que le labo : un dessin posé ne change plus, le reste passe par une toile, `transform` et `opacity`. Pas de filtre CSS.
4. **Mémoire graphique** : 8 tronçons de 4 plans, c'est 8 fois le mur.
   - Ne garder que le tronçon à l'écran et ses voisins (3 au plus), libérer les autres.
   - Calculer au calme (environ 0,1 s par tronçon), jamais pendant un défilement.
   - Rester sous la mémoire de la chambre (230 Mo en 1080p, 286 en 1440p).
5. **Les données** : nouveau module `ville.py`, sans IA ni réseau.
   - `etat(now)` : ce que les quartiers lisent (tours des artistes, habitants, arrêté du jour, drapeaux, disques d'or, série de jours, bazar, tenue, leçon). Recalculé au plus toutes les 5 minutes (`wrapped._prepare` : 0,13 s pour 3000 écoutes).
   - GET `/api/ville` dans `control_server.py`. Le direct (morceau, Valorant, sommeil) vient de ce que la page reçoit déjà, pas de `/api/ville`.
   - Données gardées dans `ville.json` (parcelles des artistes, habitants, drapeaux, numéro de l'arrêté). Hors git (règle 4) : `.gitignore`, et partie 8 de `CLAUDE.md`.
   - Phrases sans IA dans `phospho_ville.toml` : les arrêtés, et ce que dit Phospho quand un habitant arrive ou qu'une tour sort de terre. Relu s'il change, comme `phospho_menage.toml`.
6. **Tests** : `test_ville.py` (unittest), `test_phosphor_ville_ecran.cjs` (l'écran), et `test_phosphor_ville.cjs` remis à jour (étape 0).

---

## 6. Les étapes, dans l'ordre

Une étape à la fois. Hedi teste et commite entre deux.

0. **Remettre la ville du mur d'aplomb** (restes du 8 décembre)
   - `test_phosphor_ville.cjs` a l'air cassé : il garde l'ancienne taille (384 x 216) alors que le code dessine en 640 x 360, et il coupe la page à `drawArt` sans prendre `villePrete` ni `villePalette`. Le lancer d'abord (`node --test test_phosphor_ville.cjs`), puis le remettre à jour.
   - `CLAUDE.md` (5.7, ligne `chambre/`) dit aussi 384 x 216 : corriger.
   - Vérifier le jour et le couchant dans la vraie page.
1. **L'écran qui défile** : `ui/ville/`, touche Y, la scène d'aujourd'hui répétée sur les 8 tronçons, ← →, 1 à 8, Échap. `villePixels` exposé. Rien d'autre.
2. **Les quartiers dans `villePixels`** : le paramètre `quartier`, la scène d'aujourd'hui inchangée sans lui (test : mêmes pixels). Un premier tronçon simple par quartier, fait avec les immeubles qui existent déjà, pour que le tour de la ville existe.
3. **`ville.py` et `/api/ville`**, avec `test_ville.py`. Encore rien de neuf à l'écran.
4. **Le quartier des artistes.** Le plus fort : à faire tôt.
5. **La gare et la rame du morceau en cours.** La toile par-dessus arrive ici.
6. **L'arène.**
7. **La mairie et l'arrêté du jour**, avec `phospho_ville.toml` et le briefing du matin.
8. **Le labo et les habitants.**
9. **Le boulevard.**
10. **Les jardins et l'allée des disques d'or.**
11. **Chez Phospho**, puis le mur de la chambre branché sur la même ville (la rame du mur = le morceau en cours).
12. **Pour finir**
    - `python3 ui_assemble.py --verifie && node ui_assemble.cjs --verifie`.
    - `CLAUDE.md` : `ville.py` (5.5 ou 5.6), la route (5.6), `ui/ville/` (5.7), la touche Y (6, plus de lettre libre), `ville.json` (8).
    - Page /phospho : l'arrêté du jour dans « Ses trucs ».

---

## 7. À trancher par Hedi

1. **La touche Y** pour la ville : prise le 11 décembre (étape 1).
2. **Le lien avec le jeu** : décidé, non. La ville reste à part (Hedi, 11 décembre : le jeu n'est pas encore décidé).
3. **Les tours des artistes** : depuis le début de l'historique, ou seulement les 3 derniers mois (la ville change plus vite) ?
4. **L'ordre des quartiers** sur le tour : celui de la partie 3 (le croquis, plus le boulevard et Chez Phospho) ?

---

## 8. Idées gardées pour plus tard

1. La ville sur l'écran du boîtier : il fait 1920 x 462, un panorama tout trouvé.
2. Les habitués (gardés pour le 14 décembre) : un pote reconnu par la caméra devient un habitant, avec son prénom.
3. Phospho qui se promène en ville pendant les 6 h d'absence de Hedi, et le raconte dans son journal.
4. Les habitants qui viennent lui parler (déjà prévu dans le jeu).
