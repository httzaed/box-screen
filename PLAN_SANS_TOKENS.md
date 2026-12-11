# PLAN_SANS_TOKENS.md : cinq idées qui ne coûtent (presque) rien en tokens

Écrit le 9 décembre. Choisies par Hedi le même jour, toutes les cinq. **Idées 0 (les extraits), 1 (le blind test) et 2 (le classement du dimanche) faites le 9
décembre. Idée 3 (le jeu de rythme) faite le 11 décembre, revue avec Hedi (voir 5.0).** Le reste n'est pas commencé.

Le point commun : tout tourne en local, avec ce que le PC fait déjà (demucs, Whisper, Piper, la détection des
coups, l'historique d'écoute). Une seule idée appelle Claude, une fois par nuit (la radio), et elle a une
version sans Claude.

| # | Idée | Appels à Claude | Quand |
|---|---|---|---|
| 0 | Les extraits (socle commun) | 0 | en premier |
| 1 | Le blind test | 0 | après 0 |
| 2 | Le classement du dimanche soir | 0 | après 0 |
| 3 | Le jeu de rythme sur le clavier | 0 | quand Hedi veut, ne dépend de rien |
| 4 | La radio pas chère | 1 par nuit, ou 0 avec Ollama | après 0 |
| 5 | Phospho joue tes morceaux au thérémine | 0 | **seulement quand les 21 leçons de base sont finies** |
| 6 | Le zapping (clips Valorant) | 0 | quand Hedi veut, ne dépend de rien |

Ordre conseillé : 0, 1, 2, 3, 4, puis 5 le moment venu. Le 6 peut se faire à tout moment. Chaque idée est un chantier à part : on la finit, Hedi
l'essaie quelques jours, puis on passe à la suivante.

---

## 1. Règles pour tout le plan

1. Lire `CLAUDE.md` d'abord. Ses règles s'appliquent : sauvegarde `.before-<sujet>`, vérification d'intégrité
   après chaque écriture, tests par nom, pas de `git add -A`, phrases simples.
2. **Aucun appel à Claude**, sauf la radio (idée 4), et seulement par le moment prévu pour elle. Ne pas passer
   par `phospho_llm.write()` ou les outils de Phospho pour « faire plus joli » ailleurs.
3. Les phrases de Phospho sont écrites à l'avance, dans des fichiers `.toml` comme `phospho_reponses.toml`,
   avec plusieurs variantes par situation. Garder ses tics : il dit souvent « Hedi », il finit souvent par
   une question.
4. Les nouvelles données (scores, classements, extraits) vont hors git : les ajouter au `.gitignore` dès leur
   création. Les journaux tournent en `.1`, rien n'est effacé.
5. Le travail lourd (téléchargements, calculs audio) se fait dans l'atelier IA (`.phospho-ia/`), en priorité
   Windows la plus basse, comme `align_worker.py`. Jamais pendant une partie de Valorant : le jeu arrête déjà
   les workers IA, garder ce principe.
6. Touches : les lettres libres sont **J O Q U Y Z** (H ouvre le dressing, K et N servent dedans). Ce plan en
   prend deux : **Q** (blind test) et **J** (jeu de rythme). Il reste O, U, Y, Z. Mettre à jour la section 6 de
   `CLAUDE.md`.
7. Couleurs et polices : celles du système Phosphor, rien de nouveau.
8. À la fin de chaque idée : mettre `CLAUDE.md` à jour (carte des fichiers, routes, touches, données).

---

## 2. Idée 0 : les extraits (socle commun)

Le blind test, le classement et la radio ont tous besoin de jouer un bout de morceau. On fait ce bout une
seule fois, bien.

### 2.1 Ce que c'est

Un nouveau module `extraits.py` (environnement principal) et un travail en plus pour l'atelier IA.

1. Pour un morceau de l'historique (artiste, titre, identifiant de vidéo YouTube de `listening_history.jsonl`),
   on garde **un extrait de 15 s** en fichier audio (`.ogg`, petit).
2. **Où couper** : au **début** du morceau (choix de Hedi, 9 décembre : il préfère deviner le début). On saute
   seulement le silence du départ (ffmpeg `silencedetect`). La version coupée est celle qu'il a écoutée (son
   identifiant YouTube), donc le début qu'il connaît. Le son est mis au même volume d'un extrait à l'autre
   (`loudnorm`).
3. Les extraits sont rangés dans `extraits/` (hors git), avec un index `extraits/index.json` : clé du morceau
   (même clé que `wrapped._key`), fichier, début, durée, date.
4. Le nom du fichier ne donne **jamais** le titre (un numéro au hasard). Le blind test en a besoin.

### 2.2 Qui les fabrique

1. L'atelier IA les télécharge, avec le yt-dlp qui sert déjà au karaoké (`ia_setup.py karaoke`).
   Télécharger seulement la partie utile si yt-dlp le permet (`download_ranges`), sinon le morceau entier
   puis couper avec ffmpeg (déjà installé dans l'atelier par `ia_setup.py`).
2. Le plus simple : ajouter ce travail à `align_worker.py`, qui sait déjà demander un travail au serveur,
   télécharger et rendre un résultat. Nouvelle route `/api/extraits/job`, même principe de bail que
   `/api/align/job`. Pas un nouveau worker.
3. On prépare à l'avance, même quand Hedi utilise le PC (son choix : il n'a pas à attendre ; c'est court et en
   priorité Windows la plus basse), jamais en partie :
   - le top 10 de la semaine en cours (pour le classement) ;
   - les 60 morceaux les plus écoutés de tout l'historique (pour le blind test) ;
   - les 20 morceaux « oubliés » : beaucoup écoutés, plus du tout depuis 60 jours (les 3 extraits du passé du
     blind test) ;
   - plus tard, les morceaux choisis pour la radio du lendemain.
4. Un échec (vidéo supprimée, refus de YouTube) est noté et pas retenté avant 7 jours.

### 2.3 Comment la page les joue

1. Route `/extraits/<numéro>.ogg` dans `control_server.py`.
2. La page les joue **par Web Audio** (`fetch` puis `decodeAudioData`), comme le thérémine, et pas par une
   balise `<audio>`.
   - **À vérifier tout de suite** : une balise `<audio>` dans la fenêtre Phosphor crée une session média
     Windows. `smtc.py` la lirait comme un morceau, l'historique (`wrapped.py`) pourrait la compter, et les
     paroles chercheraient « Phosphor ». Avec Web Audio, Chrome n'en crée normalement pas : le tester avec
     `smtc.py` avant d'aller plus loin.
3. Pendant un extrait, la musique YouTube est mise en pause. L'extension `youtube_sync` reçoit déjà des
   ordres dans la réponse du serveur (Phospho DJ) : ajouter `pause` et `reprise`. Penser à mettre à jour son
   numéro de version dans `manifest.json`, et dire à Hedi de recharger l'extension.

### 2.4 Tests

`test_extraits.py` : choix des morceaux (semaine, plus écoutés, oubliés), bail du travail, pas en partie, index lu et écrit, nom de fichier sans titre, fichier vérifié, échec pas retenté avant 7 jours, ordres
pause et reprise pour YouTube. Dans `test_align_worker.py` : silence du départ trouvé, coupe demandée à ffmpeg.
`test_phosphor_extraits.cjs` : la page (lecture, arrêt, pause et reprise de YouTube).

---

## 3. Idée 1 : le blind test

### 3.1 Ce que voit et entend Hedi

1. Il dit « Phospho, blind test » ou appuie sur **Q**.
2. Un écran de jeu s'ouvre sur le dashboard, dans le style des autres (Wrapped, Deathmap). Phospho annonce la
   partie : 10 extraits.
3. Pour chaque extrait : 15 s de musique, un compte à rebours, Phospho qui « réfléchit » à côté. Hedi répond à
   voix haute (« c'est Rosalía ! ») ou tape sa réponse.
4. Réponse : l'artiste rapporte 1 point, le titre 2 points, un bonus si c'est en moins de 5 s. Phospho réagit
   (phrases toutes faites) et la pochette s'affiche avec le titre.
5. Fin de partie : le score, le meilleur score, et les morceaux ratés.

### 3.2 Ce qui le rend vivant

1. **Il ressort tes ratés.** Un morceau raté revient dans une prochaine partie, plus souvent les jours suivants,
   jusqu'à ce que Hedi le trouve.
   Fait : un raté revient jusqu'à ce que Hedi trouve le **titre**. 3 ratés au plus par partie ; un raté de moins
   de 3 jours revient 9 fois sur 10, un plus ancien 1 fois sur 2.
2. **Il pioche aussi dans le passé.** 3 extraits sur 10 viennent de morceaux très écoutés il y a des mois et plus
   du tout depuis (la même idée que « le son oublié »).
3. **Le carnet de scores** est dans la chambre (un objet de plus : un buzzer sur une étagère). Clic : les
   10 dernières parties. Fait : le buzzer est à droite du trophée, le carnet s'ouvre dans le lecteur de la
   chambre (une partie par page : score, titres trouvés, morceaux à retrouver).

### 3.3 Comment c'est fait

1. **Côté serveur** : `blindtest.py`. Il choisit les extraits (parmi ceux prêts dans `extraits/`), garde la
   partie en cours, note les réponses. Données : `blindtest.json` (hors git). Routes `/api/blindtest/...`.
2. **La réponse à voix haute** :
   - le micro reste à l'écoute sans le mot « Phospho » pendant chaque extrait. Fait autrement que prévu : à
     chaque manche, le serveur ouvre le micro comme le bouton du micro (`phospho_voice.listen()`), et le rouvre
     après chaque phrase tant que la manche dure. La phrase entendue va à `blindtest.entendu()` ;
   - Whisper transcrit en local, comme d'habitude ;
   - on compare avec l'artiste et le titre en tolérant les fautes. `phospho_dj.py` sait déjà retrouver un
     morceau malgré une transcription approximative (`_words`, `difflib`) : s'en servir, ne pas refaire.
   - attention, ça se passe pendant que la musique joue sur les enceintes : l'annuleur d'écho de
     `voice_worker.py` est là pour ça. À essayer pour de vrai avec Hedi.
3. **La page** : nouveau dossier `ui/blindtest/` (style, HTML, script, une fermeture), avec sa ligne
   `@inclure` dans `ui/page.html`. Placé avant Wrapped, comme la Deathmap, pour que **Q** passe en premier.
   `window.blindtest.show() / hide()`.
4. **Sans réseau, sans IA** : tout est local.

### 3.4 Tests

`test_blindtest.py` (choix des extraits, ratés qui reviennent, points, bonus de vitesse, réponse floue reconnue,
mauvaise réponse refusée) et `test_phosphor_blindtest.cjs` (la page : touches, compte à rebours, écran de fin).

---

## 4. Idée 2 : le classement du dimanche soir

### 4.1 Ce que voit et entend Hedi

1. Le dimanche soir, la première fois qu'il est devant le PC sans musique après 19 h, Phospho propose :
   « Hedi, c'est l'heure du classement. On regarde ? » (Ou à tout moment : « Phospho, le classement ».)
2. Une émission de télé sur le dashboard : le top 10 de la semaine, du 10 au 1.
3. Pour chaque place : le rang, le mouvement (« monte de 4 », « nouvelle entrée », « retour dans le
   classement », « numéro 1 pour la troisième semaine »), 15 s de l'extrait, et une phrase de Phospho.
4. Les LED suivent : flash sur chaque nouvelle place, et l'or pour le numéro 1.
5. À la fin, le numéro 1 rejoint la chambre.

### 4.2 Comment c'est fait

1. **Les chiffres** : `wrapped.stats("week", offset)` donne une semaine du lundi au dimanche. Le dimanche soir,
   la semaine qui se finit est `offset=0` et celle d'avant `offset=-1`, pour les mouvements. Si l'émission est
   regardée en retard (lundi à mercredi) : `-1` et `-2`. Rien à recalculer.
2. **La mémoire des semaines** : `phospho_classement.json` (hors git) garde chaque top 10. Il sert pour
   « numéro 1 pour la troisième semaine », « retour », et le « palmarès du mois ».
3. **Les phrases** : `phospho_classement.toml`, plusieurs variantes par cas (nouvelle entrée, grosse montée,
   chute, numéro 1 qui tient, numéro 1 détrôné). Le texte utilise les chiffres (écoutes, minutes) comme le font
   déjà `phospho_reponses.py` et `phospho_journee.py`. Phospho les dit avec Piper :
   `phospho_voice.announce(texte)`.
4. **La page** : `ui/classement/`. Elle joue les extraits (idée 0) et pilote les LED par l'API existante
   (`/api/led/color` ou un nouvel effet court dans `led_fans.py`, à voir selon ce qui est le plus simple).
5. **Dans la chambre** : un mur de disques d'or, un par numéro 1 du mois. Attention : `phospho_chambre.py` a
   déjà un trophée (les clutchs de Valorant). Ne pas le réutiliser, faire un objet à part.
6. Si Hedi rate le dimanche, l'émission reste disponible jusqu'au mercredi, puis elle est notée comme manquée
   (et Phospho le fait remarquer la fois suivante).
   Fait un peu autrement : « Phospho, le classement » donne la dernière semaine finie à n'importe quel moment.
   Une émission proposée le dimanche et jamais regardée est remarquée une fois, au début de la suivante.
7. Fait aussi : les LED passent par `led_fans.effet()` (flash blanc à chaque place, or 7 s pour le numéro 1) ;
   le mur de disques d'or est au-dessus du lit, sur le mur de gauche de la chambre, un disque par semaine
   (le plan disait « du mois » : un par semaine montre mieux les numéros 1 qui tiennent).

### 4.3 Tests

`test_classement.py` : mouvements (montée, chute, nouvelle entrée, retour après une absence), semaines au
numéro 1, quand l'émission est proposée (dimanche après 19 h, pas pendant la musique, pas en partie), une
seule fois par semaine.

---

## 5. Idée 3 : le jeu de rythme sur le clavier

### 5.0 Ce qui a changé le 11 décembre (fait, `rythme.py`, `ui/rythme/`)

Depuis le 10 décembre, `analyse_son.py` connaît d'avance les coups des morceaux les plus écoutés et `rythme_prevu.py`
les cale sur ce qui joue. Choix de Hedi :

1. **Touches** : W pour la grosse caisse, D pour la caisse claire.
2. **Un catalogue** : J ouvre la liste du morceau en cours et des morceaux analysés, rangés Facile, Moyen, Dur (niveau
   calculé d'après les notes par seconde). Choisir un morceau le lance (la version YouTube analysée).
3. **Deux modes** : partition (morceau analysé et calé : les notes tombent à l'avance, façon Guitar Hero, et la
   difficulté suit les parties) ; oreille (sinon : grosse caisse seule, sur les coups détectés en direct).
4. **Tolérance** : ±40 ms parfait, ±90 ms bien.
5. **Deux classements séparés**, un par mode.
6. **Calibrage au doigt** (16 frappes sur les grosses caisses), à la place des clics Web Audio.

Le reste de cette partie (5.1 à 5.5) est le plan de départ, gardé pour mémoire.

### 5.1 Ce que voit Hedi

1. Il appuie sur **J** pendant qu'un morceau joue (n'importe lequel, rien à préparer).
2. Deux pistes : grosse caisse et caisse claire. Hedi tape une touche pour chaque coup qu'il entend (par défaut
   **Espace** pour la grosse caisse, **Entrée** pour la caisse claire ; à confirmer avec lui).
3. Sur le G915, les deux touches s'allument à chaque coup détecté. Bonne frappe : la touche passe au vert.
   Raté : rouge.
4. Sur le dashboard : les coups défilent comme une partition, les frappes de Hedi par-dessus, un score de
   précision en direct.
5. Phospho danse mieux quand Hedi est précis, et se trompe de pas quand Hedi rate (`phospho/danse.js`).
6. À la fin du morceau : la précision, le meilleur score sur ce morceau, et le classement de ses morceaux.

### 5.2 Le point délicat : on ne connaît pas l'avenir

La détection des coups (`rhythm_dsp.py`) écoute le son qui sort : elle sait qu'un coup **vient** de tomber,
pas qu'il **va** tomber. Donc :

1. **Le jeu ne montre pas de notes à l'avance.** Hedi joue à l'oreille, comme sur un vrai instrument.
2. On note chaque frappe de Hedi en la comparant aux coups détectés autour d'elle (± 90 ms au départ, à régler).
3. On compte deux choses : les frappes justes sur toutes ses frappes, et les coups couverts sur tous les coups.
   Les deux comptent, sinon taper sans arrêt serait gagnant.
4. **Le retard** : entre le son des enceintes, la capture du loopback et l'affichage, il y a un retard. On le
   mesure une fois, au premier lancement : la page joue des clics (Web Audio), la détection les entend, et on
   garde l'écart moyen. Il est rangé dans `rythme.json`.
5. Le BPM (`bpm_source.get_bpm()`) sert seulement pour l'affichage (la grille de la partition), pas pour noter.

### 5.3 Comment c'est fait

1. **Les coups jusqu'à la page** : un nouvel évènement SSE `rythme_coup` (piste, heure) envoyé par
   `control_server._sse_broadcast`, seulement pendant une partie. Les frappes de Hedi sont lues dans la page.
2. **Le clavier** : `ghub_keyboard.py` envoie une image de 21 × 6 touches, au plus 30 fois par seconde. C'est
   assez pour allumer deux touches. Passer par `led_fans.py`, qui possède le clavier, avec un état « jeu »
   prioritaire pendant la partie. G Hub reste ouvert, comme toujours.
3. **La page** : `ui/rythme/`, une fermeture, placée tôt dans `ui/page.html` pour que ses touches passent avant
   les autres pendant la partie. Pendant le jeu, Espace et Entrée ne font rien d'autre.
4. **Les scores** : `rythme.json` (hors git), par morceau (clé `wrapped._key`).
5. **Pas en partie de Valorant** : le jeu refuse de s'ouvrir.

### 5.4 Tests

`test_rythme.py` (notation : frappes justes, coups couverts, retard soustrait, taper sans arrêt ne gagne pas,
meilleur score par morceau) et `test_phosphor_rythme.cjs` (touches captées pendant la partie et seulement là).

### 5.5 À essayer avec Hedi avant de finir

La détection fait de fausses caisses claires sur certains morceaux (voix, synthés). Essayer sur 5 morceaux de
styles différents, et ajuster la tolérance. Si une piste est trop fausse sur un morceau, ne garder que la
grosse caisse pour ce morceau.

---

## 6. Idée 4 : la radio pas chère

### 6.1 Ce qu'entend Hedi

1. « Phospho, lance la radio. » Phospho enchaîne les morceaux de l'historique et parle entre deux : il présente
   le titre, raconte une anecdote, fait une dédicace, lance un flash info à sa sauce.
2. Le ton : une radio pirate de gauche, avec un nom et des jingles (Piper + un petit son de la page).
3. « Phospho, coupe la radio » : il s'arrête à la fin du morceau.

### 6.2 Pourquoi elle coûte peu

1. **Un seul appel à Claude par nuit.** Pendant la nuit de Phospho (`phospho_vie.py`, 6 h d'absence), un nouveau
   moment `radio` dans `phospho_llm.py` écrit **toutes** les interventions du lendemain d'un coup : 30 à 40
   textes courts, en JSON, à partir de faits donnés (morceaux choisis, écoutes, artiste du mois, journée de la
   veille). Pas d'outils, pas de réflexion longue. Il est compté dans `claude_daily` comme les autres.
2. **Dans la journée, zéro appel.** Phospho lit ces textes avec Piper.
3. **Version zéro token** : le même moment écrit par Ollama en local (il est déjà le secours de Claude). Moins
   bien, gratuit. Un réglage `radio_cerveau` : `claude`, `ollama`, ou `aucun` (alors seulement des phrases toutes
   faites d'un `phospho_radio.toml`).
4. Si les textes du jour sont épuisés, il repasse aux phrases toutes faites. Il ne rappelle jamais Claude dans la
   journée.

### 6.3 Comment c'est fait

1. `phospho_radio.py` : la programmation (une file de morceaux tirée de l'historique, avec un peu de « son
   oublié » et l'artiste du mois), les textes du jour, l'état (allumée ou non). Données : `phospho_radio.json`
   (hors git).
2. Lancer les morceaux : `phospho_dj.play(vid)`, qui change déjà la vidéo dans l'onglet YouTube.
3. Savoir quand un morceau finit : la position envoyée par l'extension (et `smtc.py` en secours).
4. **Parler par-dessus la musique** : baisser le son de YouTube pendant que Phospho parle, puis le remettre.
   Ajouter un ordre `volume` à l'extension `youtube_sync` (elle tient déjà l'élément vidéo). L'annuleur d'écho
   de `voice_worker.py` n'est pas concerné : Phospho parle, il n'écoute pas.
5. La radio s'arrête toute seule en partie compétitive (comme le micro), et reprend après si Hedi le veut.

### 6.4 Tests

`test_phospho_radio.py` : programmation (pas deux fois le même artiste de suite, pas de morceau exclu du
Wrapped), un seul appel au moment `radio` par nuit, aucun appel dans la journée même quand les textes manquent,
repli Ollama puis phrases toutes faites, arrêt en compétitive.

---

## 7. Idée 5 : Phospho joue tes morceaux au thérémine

**À ne commencer que quand Phospho a fini ses 21 leçons de base** (`PROGRAMME` dans `phospho_theremine.py`).
Le 9 décembre, il en est à 4. À une leçon par nuit, la dernière tombe vers la fin décembre au plus tôt.

### 7.1 Ce que vit Hedi

1. Après la dernière leçon (Amazing Grace), Mme Ondine lui dit qu'il est prêt à jouer « la musique de Hedi ».
2. Chaque semaine, Phospho choisit le morceau le plus écouté par Hedi et l'apprend la nuit.
3. **Première nuit : il déchiffre.** Le matin, il joue le refrain, faux, en hésitant. Les nuits suivantes, il
   progresse sur ce morceau. Au bout de 4 ou 5 nuits, c'est propre.
4. Hedi reconnaît sa musique, jouée par son mascotte, en mélodie de thérémine. Les morceaux appris rejoignent
   le cahier de leçons, et Phospho les ressort en révision.

### 7.2 D'où vient la mélodie

1. Le karaoké aligné sépare déjà la voix du morceau avec demucs (`vocals()` dans `align_worker.py`), et connaît
   l'heure de chaque mot (`karaoke_aligned`).
2. **Pendant ce calcul**, alors que la voix seule est en mémoire, on en tire la mélodie du refrain :
   - le refrain : la ligne de paroles qui revient le plus souvent, prise à sa première apparition avec le
     décalage du morceau (`offset`, `speed`). Les extraits (idée 0) prennent le début : cette règle n'existe
     qu'ici ;
   - une note par mot : la hauteur médiane de la voix pendant ce mot, arrondie au demi-ton le plus proche ;
   - mesure de la hauteur : un algorithme YIN en numpy (court, sans nouvelle dépendance ; `bpm_source.py` a
     déjà une version sans librosa pour le BPM). `librosa.pyin` seulement s'il est déjà dans l'atelier.
   - on ramène le tout dans la zone du thérémine (`haut`), et on écrit dans le format de `PROGRAMME`
     (`"la4:0.5 do5:1 ..."`, tempo 60 pour que 1 temps = 1 s).
3. Résultat rangé dans `phospho_melodies.json` (hors git), par morceau. **On ne garde pas l'audio.**
4. Pour un morceau déjà aligné avant ce changement : un petit travail de rattrapage la nuit (re-télécharger,
   demucs, mélodie), pour le top 5 de la semaine seulement.
5. Un morceau sans paroles synchronisées ou sans voix claire (rap très parlé, instrumental) est sauté : on prend
   le suivant du classement. Phospho peut le dire : « J'ai essayé ton morceau de rap, Hedi, mais au thérémine,
   ça ne donne rien. »

### 7.3 Dans `phospho_theremine.py`

1. `prochaine()` : une fois le `PROGRAMME` fini, alterner entre « ton morceau de la semaine » (s'il y a une
   mélodie prête) et les révisions actuelles.
2. Une leçon de morceau de Hedi est une ligne `{"id": "hedi:<clé>", "morceau": ..., "nuit": 1..5}`. Ses notes
   viennent de `phospho_melodies.json`, pas de `_BY_ID` : adapter `_show()` et `_texts()` pour ce cas.
3. **Son niveau sur ce morceau** est à part : il commence bas la première nuit (il déchiffre) et monte nuit après
   nuit, même si son niveau général est déjà bon. La page sait déjà jouer plus ou moins juste avec `niveau`.
4. Nouvelles phrases (annonce, après, mot de la prof) pour le déchiffrage, les progrès et le morceau fini.
5. La page n'a presque rien à changer : elle joue déjà des notes avec un tempo et un niveau
   (`ui/phospho/theremine.js`).

### 7.4 Tests

Dans `test_phospho_theremine.py` : rien ne change tant que le `PROGRAMME` n'est pas fini ; après, l'alternance ;
niveau propre au morceau qui monte ; morceau sans mélodie sauté. Nouveau `test_melodie.py` : YIN sur un son
synthétique de hauteur connue, une note par mot, arrondi au demi-ton, mise dans la zone du thérémine, format
`PROGRAMME` relu par `parse()`.

---

## 7 bis. Idée 6 : le zapping

Ajoutée le 9 décembre au soir. Pas de numéro de section neuf pour ne pas décaler les autres.

### 7b.1 Ce que vit Hedi

1. En partie, il fait un clutch ou un ace. Il ne fait rien : Box Screen garde le clip tout seul.
2. Le soir, ses actions du jour passent à la suite, dans le générique de fin de journée (ou sur un écran à
   part si le générique n'est pas prêt), avec la map, l'agent, le round.
3. Phospho peut le dire au retour : « Hedi, j'ai gardé ton ace sur Ascent, tu veux le revoir ? »

### 7b.2 Ce qui est déjà vérifié chez Hedi (9 décembre)

1. Instant Replay de l'application NVIDIA marche. Touche de sauvegarde : **Alt+F10** (par défaut).
2. Les clips arrivent dans `C:\Users\tour\Videos\NVIDIA\<nom de l'appli>\`. L'essai est allé dans
   `Desktop\` : il a été fait hors du jeu. Dans Valorant, NVIDIA devrait créer un autre sous-dossier
   (`VALORANT\` ou proche). **Surveiller tout `Videos\NVIDIA\`**, pas un seul sous-dossier.

### 7b.3 Comment c'est fait

1. **Le déclencheur** : la détection des clutchs et des aces existe déjà dans `valorant_source.py` (alertes,
   trophée des clutchs). La retrouver par grep et s'y brancher, ne rien refaire.
2. **Le moment** : appuyer sur Alt+F10 quelques secondes après la fin du round (le clip garde ce qui précède).
   Régler la durée d'Instant Replay à 1 ou 2 minutes côté NVIDIA suffit.
3. **Appuyer sur la touche** : nouveau module `zapping.py`, `SendInput` par ctypes (Alt+F10), sans nouvelle
   dépendance. Une seule frappe par action, et au plus une toutes les 20 s.
   - **À essayer avec Hedi avant tout le reste** : qu'une frappe envoyée par un programme pendant Valorant est
     bien prise par NVIDIA, et que Vanguard (l'anti-triche) ne réagit pas. Essai hors compétitive d'abord
     (partie non classée ou Ctrl+Alt+G).
   - Vérifier aussi qu'Instant Replay est allumé : s'il s'est coupé tout seul, aucun fichier n'arrive. Après
     chaque frappe, attendre le nouveau fichier ; rien au bout de 15 s = noter « Instant Replay éteint ? » et le
     dire à Hedi une fois par jour au plus.
4. **Relier le clip à l'action** : le nouveau fichier `.mp4` apparu dans `Videos\NVIDIA\` juste après la frappe.
   Index `zapping.json` (hors git) : fichier, date, map, agent, round, type (clutch 1v2, ace...), match.
   **Ne jamais déplacer ni effacer les clips** : ils restent où NVIDIA les met.
5. **Les montrer** : route `/zapping/<numéro>.mp4` dans `control_server.py`, qui lit le fichier à sa place.
   - Même piège que les extraits (idée 0) : une balise `<video>` qui fait du son crée une session média
     Windows, et `smtc.py` la prendrait pour un morceau. Essayer avec `smtc.py`. Si besoin : vidéo muette, et
     le son par Web Audio.
6. **Réglage** : `zapping` dans `valorant_config.json` (allumé ou non, touche, dossier), pour le cas où Hedi
   change le raccourci NVIDIA.

### 7b.4 Tests

`test_zapping.py` : une frappe par action, pas deux en 20 s, fichier relié à la bonne action, rien d'effacé,
alerte « Instant Replay éteint » au plus une fois par jour, rien en dehors d'une partie.

---

## 8. Ce que ce plan ne fait pas

1. Pas de nouveau matériel (l'imprimante à tickets et le capteur de pouls attendent).
2. Pas d'appel à Claude en dehors du moment `radio`, une fois par nuit.
3. Pas de changement au thérémine avant la fin des leçons de base.
4. Pas de réécriture de ce qui marche : on branche sur `wrapped.py`, `phospho_dj.py`, `phospho_voice.py`,
   `align_worker.py`, `rhythm_dsp.py`, `led_fans.py`.

## 9. Compte rendu attendu à la fin de chaque idée

1. Ce qui marche, ce qui reste à essayer avec Hedi.
2. Les fichiers créés et modifiés, les sauvegardes `.before-`.
3. Les tests ajoutés, et les commandes pour les lancer chez lui.
4. Les lignes `git add` fichier par fichier et le message de commit (`[ADD]` ou `[REP]`), sans commiter.
