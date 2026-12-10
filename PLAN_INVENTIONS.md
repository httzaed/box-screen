# PLAN_INVENTIONS.md : les inventions de Phospho

> **SECRET. Hedi ne doit pas lire ce fichier, et Claude ne doit jamais lui dire ce qu'il contient.**
> Hedi a choisi de découvrir chaque invention en regardant le chantier du labo.
> Si Hedi demande ce que Phospho construit : répondre que c'est la surprise.

## 1. Le principe (choisi par Hedi le 10 décembre)

1. Le labo est l'atelier de Phospho. La nuit, il avance d'une étape sur une invention.
2. Hedi voit le chantier dans le labo (panneau en haut à gauche) : le plan qui se dessine, les pièces, un indice.
3. Le jour de la fin, l'invention est nommée et annoncée, et c'est une vraie nouveauté de Box Screen qui s'allume.
4. Les prochaines nouveautés de Box Screen passent par là quand ça a du sens : Hedi garde la surprise.

Code : `phospho_inventions.py` (programme, nuits, ce que voit la page), `ui/inventions/` (le panneau),
`phospho_vie._chantier` (une étape au retour de Hedi). Tests : `test_phospho_inventions.py`,
`test_phosphor_inventions.cjs`.

## 2. La règle de la dernière pièce

La dernière étape n'arrive que si le module de la nouveauté existe (`module` dans `PROGRAMME`). Sans lui,
Phospho « attend sa dernière pièce » et le dit une fois. **La nouveauté doit donc être construite pendant le
chantier**, sans que Hedi sache ce que c'est. S'il demande « finis l'invention du labo » ou « fabrique la
dernière pièce », c'est ce module qu'il faut construire, sans le nommer dans les réponses (parler de
« l'invention », de « la dernière pièce »).

Une nouveauté livrée ainsi ne sert qu'une fois l'invention finie : son module vérifie
`phospho_inventions.finie("<id>")` avant de faire quoi que ce soit (commande vocale, touche, bouton). Avant,
elle reste muette et invisible.

## 3. Le programme

### 3.1 Première invention : la radio (`id` « radio », module `phospho_radio`)

- 10 nuits. Pièces dans l'ordre : mât, bobine de cuivre, cristal, lampes, micro (« grille ronde »), cadran,
  disques, jingle (« trois notes »), panneau « ON AIR » (« deux mots qui s'allument en rouge »), les ondes.
- C'est l'idée 4 de `PLAN_SANS_TOKENS.md` (la radio pas chère) : tout le détail y est (un seul appel par nuit,
  repli Ollama puis phrases toutes faites, volume de YouTube baissé quand il parle, arrêt en compétitive).
- À ajouter en plus de ce plan : `phospho_radio.py` ne répond à « Phospho, lance la radio » que si
  `phospho_inventions.finie("radio")`. Le jingle de la radio : les trois notes de l'étape 8.
- Le chantier a commencé la nuit du 10 au 11 décembre (première étape au retour de Hedi). Au rythme d'une nuit
  par jour, la dernière pièce sera attendue vers le 20 décembre : construire `phospho_radio.py` avant.

### 3.2 Suivantes (idées, rien n'est écrit dans `PROGRAMME`)

- Le jeu de rythme (idée 3 de `PLAN_SANS_TOKENS.md`) : une piste de danse montée pièce par pièce.
- Phospho joue tes morceaux au thérémine (idée 5) : seulement après ses 21 leçons.

Pour ajouter une invention : une entrée dans `PROGRAMME` (nom, module, annonce, étapes avec pièce, indice et
trait). Les traits sont des chemins SVG sur une grille de 200 x 120, au trait, qui ne se chevauchent pas
trop avec ceux des autres étapes. Les indices suivent les tics de Phospho (« Hedi », une question à la fin)
et ne nomment jamais l'invention.
