# PLAN_PHOSPHO_JEU.md : le jeu de Phospho

Jeu de gestion de ville où on écrit du code. Tout ce qui suit a été décidé par Hedi (nuit du 7 au 8 décembre).
Le tableau de travail complet : https://claude.ai/artifact/Di6SFHx7vy65qLA39EmDYj

---

## 1. Le jeu en 5 lignes

- On pilote Phospho. Il reprend une ville de circuits infectée par un capitaliste.
- Les habitants sont devenus des bots : ils ont perdu leur individualité. Même tenue pour tous.
- Le geste du joueur : reprogrammer. Il écrit des règles dans un petit langage de code inventé pour le jeu.
- Chaque quartier libéré rallume un des huit cœurs du générateur principal.
- Le jeu est pour Hedi, sur son PC, et il doit avoir un impact sur Box Screen.

---

## 2. Direction éditoriale

1. **De quoi parle le jeu** : la vie d'un héros qui sauve une ville. On le suit sur la durée, avec ses hauts et ses bas.
2. **Une bonne décision** est bonne pour les habitants.
3. **Qui décide** : Phospho avec son équipe.
4. **Le ton** : drôle et tendre.
5. **Ce qu'on en garde en finissant** : « moi aussi, je veux créer des trucs et changer le monde ».

---

## 3. L'histoire

### 3.1 Le début

1. Phospho se réveille, à la campagne.
2. Il reçoit une lettre de Skip, son amoureux, qui est en ville : « Le capitaliste est en train de tous nous réduire à l'esclavage. Viens nous sauver. »
3. Il vient en ville. Son objectif : retrouver Skip.
4. La ville, c'est la merde. Vraiment la merde.
5. Il va voir le capitaliste, il lui pète la gueule, il prend le pouvoir.
6. Les bots ne se rendent pas compte qu'il a pris le pouvoir (ils sont encore infectés).
7. Première action du joueur : reprogrammer l'équipe du capitaliste. Le capitaliste l'avait programmée pour lui, Phospho la programme pour servir la ville.
8. Les bots sont trop contents de revenir à eux-mêmes.
9. Premier truc remis en marche : un des cœurs du générateur principal.

### 3.2 Le milieu

1. Le générateur principal a huit cœurs. Chaque cœur rallume un quartier différent.
2. Phospho redonne de la liberté aux bots au fur et à mesure qu'il refait tourner des trucs de la ville.
3. Le capitaliste est affaibli, mais il fait encore des coups bas : des pannes.
4. Skip laisse des traces de son passage dans chaque quartier : des morceaux de code. Ils vont dans la librairie de Phospho.
5. Jusqu'à la fin, on n'est pas sûr : Skip est-il devenu un bot ?

### 3.3 La fin

1. Phospho ne retrouve pas Skip avant d'avoir rallumé tous les cœurs.
2. Le capitaliste prend Skip en otage. Il va le faire devenir un bot pour toujours.
3. Pour le sauver, Phospho doit utiliser la fonction `skip`.
4. `skip` se débloque juste avant la fin, grâce à tout le code accumulé dans la librairie.

### 3.4 Le mystère

Phospho est-il un bot comme les autres ? Le jeu y répond pendant la partie. Hedi trouvera la réponse en écrivant l'histoire.
En attendant : aucune scène ne doit dire clairement qu'il en est un, ou qu'il n'en est pas un.

---

## 4. Ce qu'on voit

1. La ville vue d'un peu au-dessus : des circuits imprimés qui transportent des personnes ou des données.
2. Phospho planifie et programme, plutôt depuis sa petite maison.
3. Les moments décisifs : la ville tourne un moment, puis la tête de Phospho apparaît en grand. Content ou triste selon le résultat.
4. D'autres bonshommes écrans viennent lui parler : ils demandent, se plaignent, informent.

---

## 5. Le langage

1. Première règle écrite par Hedi : `while alive, if corrupted, stop`.
2. Mots d'aujourd'hui : `while`, `if`, `not` (structure), `alive`, `corrupted` (états), `work`, `stop` (actions).
3. Deux écritures donnent le même programme : sur une ligne avec des virgules, ou sur plusieurs lignes avec un retrait.
4. Une action hors d'un `while` ne se fait qu'une fois. C'est le `while` qui fait recommencer.
5. `skip` est connu du langage mais refusé : « pas encore dans ta librairie ».
6. Le langage doit rester petit au début et grandir avec la ville.

---

## 6. Ce qui est construit : le premier morceau

Un quartier, un cœur, huit bots, le langage, le verdict de Phospho.

| Fichier | Rôle |
|---|---|
| `phospho_jeu.html` | la page du jeu, à part du dashboard. Repères : `// ── Jeu : fonctions de calcul ──` (langage et vie du quartier, sans navigateur, `window.jeu`), puis `// ── Jeu : écran ──` (dessin, éditeur, Phospho). |
| `phospho_jeu.py` | ce que le serveur donne à la page : la page elle-même et les images de `phospho_kit/`. |
| `control_server.py` | deux routes : `/jeu` (la page) et `/jeu/kit/<tenue>-<visage>.png` (les images). |
| `test_phospho_jeu.cjs` | `node --test test_phospho_jeu.cjs` : langage, quartier, verdict, couleurs et polices du dashboard. |
| `test_phospho_jeu.py` | `python3 -m unittest test_phospho_jeu` : lecture de la page, noms d'images refusés. |

Adresse : http://127.0.0.1:7420/jeu (après relance de `launcher.py`).

Comment ça marche :

1. Au début, les huit bots sont corrompus (tenue rouge) et suivent le programme du capitaliste : ils portent tout à sa tour.
2. Un bot corrompu qui ne travaille pas revient à lui-même au bout de quelques secondes (tenue verte). Chacun a son temps à lui.
3. Un bot revenu à lui qui travaille recharge le cœur.
4. Le capitaliste corrompt de nouveau un bot de temps en temps. Sans garde-fou dans le programme, ce bot vole le cœur.
5. Après chaque reprogrammation, la ville tourne 12 secondes, puis la tête de Phospho donne le verdict.
6. Cœur à 100 % : le quartier est libéré.

Les réglages sont dans `R` (début des fonctions de calcul). Les images viennent de `phospho_kit/` : tenue `normal` pour Phospho et les bots revenus à eux, tenue `valo` pour les bots corrompus.

---

## 7. Pas encore fait

1. L'impact sur Box Screen (faire réagir le Phospho du dashboard avec `window.phospho.react` et `dire`, par le SSE).
2. La sauvegarde de la partie (aujourd'hui : seul le texte du programme est gardé, dans le navigateur).
3. La librairie qui grandit, et les morceaux de code laissés par Skip.
4. Les quartiers 2 à 8, et ce que chaque quartier est.
5. Le début de l'histoire (réveil, lettre, arrivée, bagarre) en scènes.
6. Les habitants qui viennent parler à Phospho.
7. La petite maison de Phospho.
8. Ajouter le jeu à `CLAUDE.md` (carte des fichiers, routes).
