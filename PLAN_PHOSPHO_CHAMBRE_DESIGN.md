# Plan de design : la chambre de Phospho

Plan pour la phase de design. Rien n'est codé ici. Le but est d'arriver à des maquettes
validées, puis à un prompt court pour Codex ou ChatGPT.

Le design suit le système Phosphor (celui du dashboard). Les noms entre accents graves
(`signal`, `surface-screen`...) sont ses tokens. Aucune couleur, police ou forme nouvelle.

---

## 0. Rappel de l'idée

- Phospho a une pièce à lui. Elle se remplit d'objets gagnés avec des données déjà présentes.
- V1 : 3 objets seulement.
  1. Un disque pour l'artiste du mois.
  2. Un trophée pour un clutch gagné.
  3. Un cadre pour un échange que tu as aimé (clic sur Phospho après une réponse).
- Affichage dans le dashboard uniquement (à l'époque `phosphor_ui.html`, aujourd'hui `ui/chambre/`). Rien sur le boîtier, aucun appel à l'IA.

---

## 1. Où elle vit

- Une vue plein écran du dashboard, sur le modèle du Wrapped (qui s'ouvre avec W).
- Entrée :
  - un bouton « Chambre » avec son Keycap ;
  - la touche R (choix validé). C était déjà prise par « Compét. » sur l'écran Valorant.
- Sortie : Échap, comme les autres vues.
- Format : 1920 × 1080 sans défilement. Sous 1100 px de large, une seule colonne qui défile.

---

## 2. La mise en page

La chambre prend tout l'écran. On est plongé dedans : les murs, le sol et le plafond partent des bords de l'écran et filent vers le mur du fond.

1. La pièce (tout l'écran)
   - Cinq faces : mur du fond, mur gauche, mur droit, sol, plafond.
   - Les murs dépassent derrière l'écran, pour qu'on ne voie jamais leur bord.
   - Glisser dans le vide fait tourner le regard (environ 28 degrés de chaque côté, 9 en hauteur). Double-clic pour recentrer.
   - Au départ, le regard est un peu tourné vers la gauche, vers le mur des paroles.

2. Par-dessus la pièce
   - En haut à gauche : le titre numéroté (exemple : `07 Chambre`).
   - En haut à droite : le bouton « Inventaire » (touche I) et Échap.
   - L'inventaire est fermé au départ. Ouvert, c'est un petit panneau flottant, une ligne par objet.
   - En bas à gauche : l'aide en une ligne.

3. Le quadrillage
   - Toutes les faces portent un quadrillage en `line`.
   - Sur les murs de côté, le sol et le plafond, il défile vers nous, lentement et sans à-coup. Le mur du fond reste fixe.
   - `prefers-reduced-motion` l'arrête.

---

## 3. Le style de la pièce

- Le cube est fait en CSS 3D (5 plans avec `perspective`). Pas de moteur 3D, pas de dépendance.
- Chaque face est un plan `surface-screen`, un peu plus sombre pour les côtés et le plafond (`surface-sunken`).
- Sur le mur gauche, les paroles ont leur propre bande sans quadrillage, pour rester lisibles.
- Les arêtes sont des traits `line-strong`. L'arête de l'ouverture porte le dégradé `signal` > `line` > `signal-alt` des panneaux.
- Mur du fond : l'étagère et le cadre.
- Mur gauche : les paroles (voir 3.1).
- Mur droit : libre en V1, gardé pour la suite.
- Les objets sont en SVG, dans le style de Phospho : 3 tons à plat (`mascot-light`, `mascot-mid`, `mascot-dark`) et `mascot-glass` pour les parties vitrées. Ils sont posés à plat contre leur mur, avec un léger décalage en profondeur.
- Une seule couleur d'accent : `signal`. Elle sert au survol, à l'objet sélectionné, à l'objet qui vient d'arriver et à la ligne chantée.
- Formes carrées (`radius-none`). Seuls Phospho et sa bulle sont ronds.
- Pas d'ombre portée. La lumière vient des halos (`glow-hover`, `glow-active`).
- Pas d'emoji, pas de bibliothèque d'icônes.
- Thème `valo` : rien à dessiner en plus. La pièce passe au rouge toute seule.

### 3.1 Les paroles sur le mur gauche

- Les paroles du morceau en cours défilent de bas en haut sur toute la face, comme projetées.
- Ligne chantée : style `lyric-now`, couleur `ink`, halo `signal`.
- Lignes passées et à venir : `text-dim`, puis `text-ghost` vers le haut et le bas du mur.
- Le texte suit la perspective du mur (il rétrécit vers le fond). À vérifier en maquette qu'il reste lisible.
- Pas de musique ou pas de paroles : le mur reste vide, avec une seule ligne `text-faint` (« Rien ne joue »).
- Les données viennent du flux de paroles que le dashboard reçoit déjà. Rien de nouveau côté serveur.
- `prefers-reduced-motion` : la ligne change sans glisser.

---

## 4. Les 3 objets

### 4.1 Le disque

- Où : sur l'étagère, à gauche.
- Dessin : une pochette carrée, le disque qui dépasse à moitié.
- Gagné : un disque par mois, pour l'artiste du mois de Phospho (`phospho_gouts.json`). Ils s'accumulent.
- Rangement : debout côte à côte sur l'étagère, le plus récent devant, pochette visible. Les autres ne montrent que leur tranche, avec le mois écrit dessus. Au-delà de 12, une deuxième étagère.
- Ligne d'inventaire : « Peggy Gou · 15 écoutes · décembre 2026 ».

### 4.2 Le trophée

- Où : sur l'étagère, à droite.
- Dessin : une coupe à angles droits sur un socle, avec un coin coupé (`cut-chip`).
- Gagné : à chaque clutch gagné. V1 : un seul trophée, avec un compteur.
- Ligne d'inventaire : « Clutch gagné · Lotus · 4 déc. » puis « × 3 » si plusieurs.

### 4.3 Le cadre

- Où : au mur, au centre.
- Dessin : un cadre carré, quatre coins marqués en `line-strong`.
- Contenu : la phrase de l'échange aimé, en `mono`, coupée à 2 lignes.
- Gagné : quand tu gardes une réponse (« Je garde ça. »). V1 : le cadre montre le dernier.
- Ligne d'inventaire : les premiers mots de la phrase, puis la date.

### 4.4 Les états d'un objet

| État | Rendu |
|---|---|
| Pas encore gagné | Silhouette en pointillés `text-ghost`, sans remplissage |
| Gagné | Dessin complet, 3 tons |
| Survol | Contour `signal`, `glow-hover`, infobulle d'une phrase |
| Sélectionné | `glow-active`, la ligne d'inventaire passe en fond `signal` et texte `on-signal` |
| Tout juste arrivé | 3 clignotements par paliers (1,4 s), puis état gagné |
| Focus clavier | Contour plein `signal` de 2 px, décalé de 3 à 4 px |

Une couleur ne porte jamais le sens seule : chaque état a aussi un mot ou un chiffre dans l'inventaire.

---

## 5. Phospho dans sa chambre

- Il est dans le cube, avec son visage du moment (humeur).
- Il est déplaçable : tu le glisses sur le sol, il rétrécit quand il va vers le fond. Il ne sort pas du cube.
- Glisser Phospho le déplace. Glisser dans le vide fait tourner le cube. Les deux gestes ne se mélangent pas.
- Sa place est gardée d'une visite à l'autre.
- Un clic sur un objet : il le commente dans sa bulle, en une phrase courte et fixe.
  - Disque : « Mon artiste du mois. »
  - Trophée : « Celui-là, je l'ai vu en direct. »
  - Cadre : « Tu m'avais dit de garder ça. »
- Pièce vide : « C'est un peu vide. Ça va venir. »
- En partie Valorant : la chambre ne s'ouvre pas toute seule et ne dit rien (même règle que l'humeur).

---

## 6. Les textes

- Français, tutoiement, phrases courtes.
- Écrits en minuscules dans le code. Les capitales viennent du CSS (boutons, titres de panneau).
- Faits séparés par un point médian : « Lotus · 4 déc. ».
- Nombres et dates au format français.
- Polices : Oxanium (`display`) pour le titre et les chiffres, JetBrains Mono (`mono`) pour le reste. Pas d'italique.

---

## 7. Le mouvement

- Mécanique, jamais élastique : pas de rebond, pas de fondu long.
- Transitions de 0,12 à 0,25 s.
- Arrivée d'un objet : clignotement par paliers.
- Les paroles glissent d'une ligne à la suivante. La rotation du cube suit la souris sans inertie.
- `prefers-reduced-motion` coupe tout. L'effet CRT reste par-dessus s'il est activé.

---

## 8. Les maquettes à produire

Six écrans, dans cet ordre :

1. Pièce vide (premier jour), thème `phosphor`.
2. Pièce avec les 3 objets, plusieurs disques sur l'étagère et les paroles qui défilent sur le mur gauche.
3. Un objet sélectionné, avec la bulle de Phospho et la ligne d'inventaire active.
4. La même pièce en thème `valo`.
5. Version étroite (moins de 1100 px), en une colonne.
6. Le cube tourné au maximum vers la gauche, pour vérifier les paroles et les objets sous cet angle.

Plus une planche à part : les 3 objets seuls, dans leurs 6 états.

---

## 9. Choix validés avec Hedi (5 décembre)

1. Touche d'entrée : R.
2. La pièce est un volume en 3D, un cube dans lequel on regarde.
3. Phospho est déplaçable dans la pièce.
4. Un disque par mois, ils s'accumulent.
5. Les paroles défilent sur une face du mur.
6. La vue est immersive : la chambre prend tout l'écran, avec un quadrillage qui défile sur les murs.

Risques à surveiller en maquette :
- La lisibilité des paroles sur un mur en perspective.
- Le poids de la 3D si le dashboard tourne pendant une partie (la vue ne s'anime que quand elle est ouverte).

---

## 10. Hors périmètre de la V1

- Tout autre objet.
- Tout affichage sur le boîtier.
- Toute phrase écrite par l'IA.
- Le réglage de la pièce par l'utilisateur (déplacer les objets, changer le décor).

---

## 11. La suite

1. Produire les maquettes du chapitre 8.
2. Les valider.
3. Écrire le prompt court pour Codex, avec les maquettes et ce plan en référence.
