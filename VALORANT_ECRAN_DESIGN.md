# Lecture de l'écran Valorant : ce qu'on peut afficher

Document de design. Rien n'est encore affiché : ce fichier décrit les données que
`valo_hud.py` sait lire, à quels moments elles existent, et comment les montrer sur
l'écran en partie du dashboard (voir « Écran en partie » dans `VALORANT.md`) et sur
le panel du boîtier.

## 1. Le principe

- Box Screen capture l'écran 2 fois par seconde, seulement quand Valorant est au
  premier plan et qu'une partie est en cours.
- Il lit des zones fixes du HUD (1920 × 1080). Rien n'est lu dans la mémoire du jeu.
- Coût mesuré : 0,2 % du processeur, environ 100 Mo de mémoire.
- Une valeur illisible vaut `null`. Le programme préfère une case vide à un faux chiffre.

## 2. Les données disponibles

### En permanence pendant une manche

| Donnée | Exemple | Fiabilité | Remarque |
|---|---|---|---|
| Score | 4-3 | très bonne | déjà connu par le client Riot |
| Chrono | 1:21, ou 13.48 | très bonne | `null` quand la spike est posée |
| Spike posée | oui / non | très bonne | icône rouge à la place du chrono |
| Joueurs en vie | 3 contre 2 | bonne | portraits du bandeau du haut |
| Vie, bouclier | 87, 23 | bonne | peut être vide si le décor gêne |
| Munitions | 24 / 72 | bonne | vide au couteau ou avec la spike |
| Tes crédits | 4 800 | très bonne | |
| Ton ultime | 6 / 8 | très bonne | le total dépend de l'agent (6 à 9) |
| Compétences prêtes | Q, E, C, X | moyenne | ne compte pas encore les charges |
| Tu regardes un coéquipier | oui / non | très bonne | voir l'attention ci-dessous |

Attention : quand tu es mort et que tu regardes un coéquipier, la vie, le bouclier,
les munitions, l'ultime et les compétences sont **les siens**. Il faut l'indiquer ou
ne pas les afficher.

### Dans le menu d'achat (touche B)

| Donnée | Exemple |
|---|---|
| Tes crédits | 5 000 |
| Minimum à la manche suivante | 9 000 |

### Quand tu tiens Tab (tableau des scores)

Pour les 10 joueurs, dans l'ordre affiché par le jeu (5 alliés puis 5 ennemis) :

| Donnée | Exemple | Remarque |
|---|---|---|
| Ultime | 6 / 8 ou READY | |
| K / D / A | 8 / 4 / 4 | |
| Crédits | 5 300 | alliés : en direct ; ennemis : figés au début de la manche |
| C'est toi | oui / non | repéré par le cadre jaune |

Résumé calculé par équipe : argent total, nombre d'ultimes prêts, total de points d'ultime.

Le tableau n'est lu que quand tu le tiens ouvert. La dernière lecture reste valable
toute la manche (les crédits ennemis ne bougent pas de la manche).

## 3. Ce qui vaut la peine d'être montré

Le HUD du jeu montre déjà ta vie, tes munitions et ton chrono. Les recopier n'apporte
rien. L'intérêt est dans ce que le jeu ne résume pas :

1. **Le rapport de force en direct** : joueurs en vie de chaque côté, spike posée ou non.
2. **L'économie des deux équipes** : argent total, et ce que l'adversaire va sans doute
   acheter (éco, force, achat complet).
3. **Les ultimes** : combien sont prêts de chaque côté.
4. **Les chances de gagner la manche**, qui bougent à chaque mort et à la pose de la spike
   (à construire, voir le point 6).

## 4. Idées d'affichage par moment du match

### Phase d'achat

- Bloc « Économie » : deux barres face à face, argent allié contre argent ennemi.
  Sous chaque barre, l'achat probable : « Éco », « Force » ou « Achat complet ».
  Repères déjà utilisés dans les stats (`TEAM_ECO` dans `valorant_source.py`) :
  éco sous 7 500, force jusqu'à 19 500, achat complet au-dessus. Ils portent sur
  l'équipement total : il faudra les régler pour l'argent du début de manche.
- Ultimes prêts : « 2 contre 1 », avec des petits losanges pleins ou vides.
- Ta ligne : tes crédits et le minimum à la manche suivante (« sûr d'avoir 9 000 »).
- Si le tableau n'a pas encore été ouvert cette manche : un rappel discret
  « Tiens Tab pour voir l'économie ».

### Pendant la manche

- Bandeau des vivants : 5 pastilles par équipe, pleines si en vie, vides si mort,
  et le chiffre en gros (« 3 v 2 »). C'est l'élément le plus important de l'écran.
- Spike posée : le bandeau passe en rouge avec un compte à rebours.
- Chances de gagner la manche : un pourcentage et une jauge, qui bougent à chaque mort.
- Ultimes prêts (dernier relevé du tableau).

### Quand tu es mort

- Mention « Tu regardes [agent] » ou simplement « Spectateur ».
- Garder le bandeau des vivants et les chances, cacher tes stats personnelles.

### Fin de manche

- Petit résumé : vivants à la fin, spike posée ou non, argent des deux équipes
  au début de la manche.

### Panel du boîtier

L'écran est petit : une seule information à la fois, en très gros.

- En phase d'achat : « 14 750 contre 16 650 » avec les achats probables.
- En manche : « 3 v 2 », et la spike en rouge quand elle est posée.

## 5. Règles d'affichage

- Donnée de plus de 3 secondes : grisée. Plus de 10 secondes : cachée.
- Valeur `null` : afficher « – », jamais 0.
- Crédits ennemis : préciser « au début de la manche » (au survol ou en petit).
- Jamais de pseudo à l'écran, comme le reste du dashboard.
- Couleurs : celles du mode jeu (#D0021B, #B5121B, #960018, #5E0B12). Pour les deux
  équipes, garder le turquoise et le rouge du jeu, que le joueur reconnaît.
- Tout doit tenir en 1920 × 1080 et en 1920 × 950, comme le reste du dashboard.

## 6. Ce qui reste à construire côté données

1. Brancher `valo_hud` dans `valorant_source` (un fil qui lit 2 fois par seconde) et
   publier les données dans `/api/valorant`, plus une route légère pour le rafraîchir souvent.
2. Garder le dernier tableau Tab de chaque manche.
3. Enregistrer chaque manche : argent des deux équipes, ultimes, vivants, spike, gagnant.
4. Chances de gagner la manche en direct : réglées d'abord sur l'historique Riot
   (moments des morts et de la pose de spike), puis sur l'argent et les ultimes
   quand environ 100 matchs auront été enregistrés.

## 7. Format des données (proposition)

Ce que la page recevrait, par exemple sous la clé `screen` de `/api/valorant` :

```json
{
  "active": true,
  "updated": 1795971074.8,
  "hud": {
    "score": [4, 3],
    "timer": 28,
    "spike": false,
    "alive": [5, 5],
    "shop": false,
    "spectating": false,
    "credits": 4850,
    "health": 100,
    "shield": null,
    "ammo": 12,
    "reserve": 36,
    "ult": [0, 7],
    "abilities": {"Q": false, "E": true, "C": false, "X": false}
  },
  "scoreboard": {
    "at": 1795971074.8,
    "round": 8,
    "allies": [
      {"ult": [5, 7], "k": 8, "d": 4, "a": 4, "credits": 5300},
      {"ult": "ready", "k": 7, "d": 4, "a": 1, "credits": 5800},
      {"ult": [0, 7], "k": 7, "d": 6, "a": 1, "credits": 4850, "me": true},
      {"ult": [6, 8], "k": 5, "d": 6, "a": 3, "credits": 7500},
      {"ult": [6, 8], "k": 3, "d": 5, "a": 1, "credits": 8850}
    ],
    "enemies": [
      {"ult": [0, 8], "k": 13, "d": 4, "a": 1, "credits": 5100},
      {"ult": "ready", "k": 5, "d": 6, "a": 2, "credits": 7050},
      {"ult": "ready", "k": 4, "d": 6, "a": 0, "credits": 6050},
      {"ult": [6, 8], "k": 2, "d": 7, "a": 1, "credits": 4500},
      {"ult": [5, 8], "k": 1, "d": 7, "a": 3, "credits": 5700}
    ],
    "summary": {
      "allies": {"credits": 32300, "ults_ready": 1},
      "enemies": {"credits": 28400, "ults_ready": 2}
    }
  }
}
```

Valeurs tirées d'une vraie capture (29/11, 17h51, phase d'achat de la manche 8).

## 8. Questions ouvertes

1. Où mettre le bandeau des vivants : en haut de l'écran en partie, sous le score,
   ou à la place du fil du match ?
2. Faut-il montrer les ultimes joueur par joueur (sans pseudo, avec l'agent),
   ou seulement le compte par équipe ?
3. Le rappel « Tiens Tab » : utile ou agaçant ?
4. Sur le panel du boîtier, l'économie et les vivants doivent-ils remplacer
   l'affichage actuel en partie, ou passer en alternance ?
