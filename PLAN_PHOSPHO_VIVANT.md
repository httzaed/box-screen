# Plan : Phospho plus vivant (bouche, phrases, humeur, souvenirs, goûts)

Plan pour Codex ou ChatGPT. Cinq chantiers, à faire dans cet ordre :

1. Sa bouche bouge quand il parle (voix Piper)
2. Des phrases musique plus variées
3. Une humeur qui dure toute la journée
4. « Ce jour-là » : des souvenirs tirés de l'historique
5. Ses propres goûts musicaux

L'ordre compte : le chantier 2 crée un système d'« angles » de phrases que les chantiers 3, 4 et 5 réutilisent.
Chaque chantier se livre seul, testé et commité, avant de passer au suivant.

---

## 0. À lire avant de coder

### Ce qui existe déjà (ne pas refaire)

- Voix : `voice_worker.py` (venv `.phospho-ia/`) fabrique le son avec Piper (`Speech.synth`), puis le joue
  dans un sous-processus `voice_worker.py --jouer` (`play_wav`, `winsound.PlaySound`, bloquant).
  Deux chemins : `speak_response` (réponse à une question) et `say_aloud` (annonce, fin de minuteur).
  Côté serveur : `phospho_voice.py` (`command`, `status`), routes `/api/voice/...` dans `control_server.py`.
- Bouche : dans `ui/phospho/` (à l'époque `phosphor_ui.html`), la face `chante` règle l'ouverture avec `G.sing` (attribut `ry`),
  à partir de `window.karaokeVoice(...)`. Dans `phospho_solo.py`, `_voice(now)` fait la même chose sans page.
- SSE : `control_server._sse_broadcast(type, data)` envoie déjà des évènements à la page (spectre, beat, paroles).
- Phrases écrites : `phospho_llm.py`. Trois moments : `match`, `journee`, `morceau`. Le moment `morceau`
  ne reçoit que trois faits (`_track_facts`) : nombre d'écoutes, date de première écoute, jours depuis.
  C'est pour ça que presque toutes ses phrases musique parlent du nombre d'écoutes
  (sur les 23 phrases du 2 décembre, une vingtaine).
- Le modèle renvoie une `humeur` par phrase (`content|taquin|encourage|fatigue`), mais `_say` l'oublie :
  `phospho_memory.speak(text)` ne reçoit que le texte. La page ne s'en sert donc pas.
- Bulle : `phospho_memory.py` (`speak`, `state`). La page lit `GET /api/phospho/companion`.
- Confiance : `trust` (0 à 100) dans le `localStorage` de la page (`phospho-confiance`).
- Morceau chouchou : `chooseFav()` dans la page, choix secret gardé une semaine dans `localStorage`
  (`phospho-chouchou`), parmi le top 2 à 9 du Wrapped. L'antenne se dresse quand il passe (`antPerkUntil`).
- Antenne baromètre : `antMood(w)` dans la page, position de repos selon la face et la pose.
- Historiques :
  - musique : `listening_history.jsonl`, lu par `wrapped.load_history()`. Il commence le 29 octobre 2026.
    Pour ne garder que la musique (sans Mediapart, podcasts…), passer par le même filtre que le Wrapped
    (`wrapped._prepare`, exclusions `wrapped_exclude.json`) ;
  - Valorant : `valorant_history.json`, clé `rows` (302 matchs, depuis septembre 2024), champs
    `at` (date ISO), `mode`, `map`, `agent`, `k`, `d`, `a`, `score`, `rw`, `rl`, `detail`.
- Réponses vocales : `phospho_reponses.toml` (questions, `donnees`, `action`), relu tout seul.

### Règles du projet (rappel de PLAN_PHOSPHO_IA.md)

1. Git : jamais `git add -A` ni `git add .`. Toujours lister les fichiers.
   Message : `[ADD] ...`, `[REP] ...`, `[DEL] ...`.
2. Fins de ligne : `phosphor_ui.html`, `panel.py`, `control_server.py` et `.gitignore` sont en CRLF. Les garder.
3. Intégrité : après chaque écriture, vérifier qu'il n'y a aucun octet NUL, la taille attendue et la fin attendue
   (`</body></html>` pour la page, dernière fonction présente pour un `.py`).
4. Tests : un `test_<module>.py` par module, sans matériel ni réseau. Relancer les tests existants touchés
   (`test_phospho_llm.py`, `test_voice_worker.py`, `test_phospho_voice.py`, `test_phospho_reponses.py`, `test_phospho_solo.py`).
5. Langue : commentaires, logs et docs en français simple. Pas de tiret long.
6. Petites modifications ciblées. Sauvegarde `<fichier>.before-<sujet>.<ext>` avant toute grosse modification.
7. Données perso (humeur, goûts, souvenirs) : fichiers JSON hors git, à ajouter au `.gitignore`.
8. Rien de lourd pendant une partie : tout ce qui appelle Ollama passe par `phospho_llm` et ses garde-fous existants.

---

## 1. Sa bouche bouge quand il parle

### Le but

Quand Phospho parle à voix haute, sa bouche s'ouvre et se ferme avec le volume de sa voix,
sur le dashboard, sur le boîtier et sur le bureau.

### Comment ça marche

1. Enveloppe du son (`voice_worker.py`) :
   - nouvelle fonction `envelope(audio, rate, step_ms=40)` : niveau RMS par tranche de 40 ms,
     divisé par le 95e centile (pour que la voix normale ouvre bien la bouche), borné entre 0 et 1,
     arrondi à un chiffre de 0 à 9. Résultat : une chaîne courte, par exemple `"0247986420..."` ;
   - calculée juste après `synth`, dans `speak_response` et dans `say_aloud`.
2. Envoi au serveur :
   - avant de lancer le sous-processus `--jouer` : `POST /api/voice/levels`
     `{"id": <ticket ou "annonce">, "step": 40, "levels": "...", "start": false}` ;
   - le sous-processus `--jouer` envoie `POST /api/voice/levels {"start": true}` juste avant `PlaySound`
     (le lancement d'un Python prend plusieurs centaines de ms : c'est lui qui sait quand le son part vraiment) ;
   - à la fin de la lecture, et dans le `finally` du parent (lecture coupée) : `{"stop": true}`.
3. Serveur (`phospho_voice.py` + route dans `control_server.py`) :
   - garde `{"levels", "step", "t0"}` ; `t0` = heure du `start` + un petit décalage réglable
     (`lipsync_ms` dans `phospho_voice.json`, 60 par défaut) ;
   - diffuse un évènement SSE `phospho_voice` à chaque changement (début, fin) ;
   - ajoute `voice_levels` à `GET /api/phospho/companion` (pour qui n'a pas le SSE) ;
   - oublie l'enveloppe à la fin du son ou au bout de `len(levels) * step + 1 s`.
4. Page (`phosphor_ui.html`) :
   - Phospho garde sa face et sa pose du moment. La bouche s'étire en hauteur avec la voix ;
     une petite ellipse remplace les bouches dessinées d'un trait ;
   - sa bouche reste immobile quand il est KO, hors ligne, caché ou en partie. S'il dort, il se réveille ;
   - ouverture lissée, avec une montée rapide et une descente un peu plus lente ;
   - comme le bureau (`phospho_desktop`) et le boîtier (`phospho_mirror`) recopient l'image de la page,
     ils en profitent sans rien changer.
5. Sans page (`phospho_solo.py`) :
   - l'enveloppe de parole prend le dessus sur la bouche du karaoké ;
   - la page exporte les visages sans leur bouche dans `phospho_kit/` ; le solo dessine une petite ellipse dessus.
6. Petits plus :
   - l'antenne se redresse un peu pendant qu'il parle ;
   - aucun bip de changement de face pendant la parole (les petits bruits couvriraient la voix).

### Tests

- `test_voice_worker.py` : `envelope` sur un faux son (silence, bruit, son qui monte) ; envoi `levels`, `start`, `stop`
  dans le bon ordre, `stop` aussi quand la lecture est coupée.
- `test_phospho_voice.py` : `t0` posé au `start`, enveloppe oubliée après la fin, `companion` la renvoie.
- `test_phospho_solo.py` : la voix passe avant le karaoké.
- Test manuel : « Phospho, quelle heure il est ? » ; la bouche doit bouger avec les syllabes, sans avance
  ni retard visible. Régler `lipsync_ms` si besoin.

### Fini quand

- Il ne parle plus bouche fermée, ni sur le dashboard, ni sur le boîtier, ni sur le bureau.
- Commit : `[ADD] Phospho : la bouche suit sa voix`.

---

## 2. Des phrases musique plus variées

### Le but

Arrêter les phrases « N écoutes ». Chaque phrase musique part d'un angle différent, choisi avant d'appeler le modèle.

### Les angles

Un « angle » = un type de fait. On ne donne au modèle QUE les faits de l'angle choisi :
il ne peut plus retomber sur le nombre d'écoutes.

| Angle | Quand | Faits donnés |
|---|---|---|
| `boucle_jour` | 3e écoute du morceau aujourd'hui | titre, artiste, écoutes aujourd'hui |
| `retour` | morceau pas écouté depuis 10 jours ou plus | titre, artiste, jours d'absence |
| `decouverte` | premier morceau jamais écouté d'un artiste (après 30 s d'écoute) | artiste, titre |
| `serie_artiste` | 3e morceau d'affilée du même artiste | artiste, nombre d'affilée |
| `heure` | écoute entre minuit et 5 h, ou morceau écouté surtout la nuit | titre, artiste, « la nuit », part de nuit |
| `classement` | le morceau devient n°1 de la semaine, ou dépasse le n°1 précédent | titre, artiste, morceau dépassé |
| `palier` | 10e, 25e, 50e, 100e écoute (l'ancien angle, gardé mais rare) | titre, artiste, nombre d'écoutes |

Les chantiers 3 et 5 ajouteront `artiste_du_mois`, `pas_son_truc` et `humeur`.

### Comment ça marche

1. Nouveau module `phospho_angles.py` (processus principal, sans IA) :
   - `candidates(st, plays, now)` : la liste des angles possibles pour le morceau qui démarre
     (`st` = `lyrics_source.get_state()`, `plays` = historique musique filtré comme le Wrapped) ;
   - `pick(candidates, recent)` : choisit un angle ; jamais le même que la phrase musique précédente,
     au plus 2 fois le même angle par jour, `palier` seulement s'il n'y a rien d'autre ;
   - `facts(angle, ...)` : le petit dictionnaire de faits de cet angle.
2. `phospho_llm.py` :
   - le moment `morceau` appelle `phospho_angles` à la place de `_track_facts` ;
   - `MOMENTS` : une description par angle (« Hedi réécoute un morceau oublié depuis longtemps », etc.) ;
   - `phospho_lines.json` garde l'angle de chaque phrase dite (`"angles": [[t, angle], ...]`, 50 dernières) ;
   - garde-fou de plus dans `check` : si l'angle n'est pas `palier`, une phrase qui parle d'écoutes ou de tours
     (expression du genre `\d+\s*(e|eme)?\s*(ecoutes?|fois|tours?)`) est rejetée ;
   - la règle « une fois par semaine et par morceau » reste, mais `decouverte`, `serie_artiste` et `heure`
     ne dépendent pas d'un morceau précis : on garde pour eux une clé par artiste ou par jour ;
   - le journal `phospho_llm_log.jsonl` note l'angle ;
   - essai : `python3 phospho_llm.py --essai morceau:retour` (un angle forcé).
3. Corriger l'humeur perdue : `_say(text, mood)` passe l'humeur à `phospho_memory.speak(text, mood)`,
   `state()` la renvoie, et la page fait une petite réaction quand la bulle s'ouvre :
   `content` → `content`, `taquin` → `clin`, `encourage` → `supporter`, `fatigue` → `fatigue`.

### Tests

- `test_phospho_angles.py` : chaque angle détecté sur un faux historique ; pas deux fois le même angle de suite ;
  `palier` seulement en dernier recours ; un angle sans données n'est pas proposé.
- `test_phospho_llm.py` : une phrase « 12 écoutes » rejetée hors `palier` ; l'angle est bien dans le journal ;
  l'humeur arrive jusqu'à `phospho_memory`.
- Test manuel : une soirée normale de musique, puis lire `phospho_lines.json` : au moins 4 angles différents.

### Fini quand

- Sur une journée, moins d'une phrase musique sur trois parle du nombre d'écoutes.
- Commit : `[ADD] Phospho : angles de phrases musique` puis `[REP] phospho_llm, phospho_memory : humeur des phrases`.

---

## 3. Une humeur qui dure toute la journée

### Le but

Phospho a une humeur du jour, de 0 à 100. Elle bouge avec ce qui se passe, change son attitude,
ses phrases et sa voix. Le soir, il raconte sa journée en une phrase.

### Le calcul (nouveau module `phospho_humeur.py`, fichier `phospho_humeur.json` hors git)

1. La journée commence à 5 h. Départ à 55, plus 20 % de l'écart de la veille (une super journée laisse un peu de bonne humeur).
2. Elle revient doucement vers 55 : 3 points par heure.
3. Évènements (valeurs de départ, à régler dans un dictionnaire en haut du fichier) :

| Évènement | Effet | Limite par jour |
|---|---|---|
| victoire | +8 | |
| défaite | -6 | -18 en tout |
| ace, clutch gagné | +5 | |
| montée de rang | +15 | |
| descente de rang | -8 | |
| caresse (page) | +2 | +10 en tout |
| chouchou ou artiste du mois qui passe | +3 | 2 fois |
| pari gagné | +6 | |
| pari perdu | -1 | |
| découverte musicale (angle `decouverte`) | +2 | 3 fois |
| PC qui chauffe | -3 | 1 fois |
| plus de 2 h de jeu sans pause | -4 | 1 fois |
| après 1 h du matin, PC encore actif | -2 par heure | |

4. Niveaux : 0 à 24 `ronchon`, 25 à 44 `maussade`, 45 à 64 `normal`, 65 à 84 `content`, 85 à 100 `rayonnant`.
5. Chaque évènement garde une courte raison (« victoire sur Abyss », « pari perdu ») : elles servent au bilan du soir.
6. Sources :
   - matchs : `phospho_llm._matches()` (même source que le moment `match`), rang depuis `valorant_source` ;
   - paris : `phospho_memory` (là où le pari est gagné ou perdu) ;
   - musique : chantiers 2 et 5 ;
   - caresses : la page envoie `POST /api/phospho/humeur {"event": "caresse"}` là où elle appelle déjà `trustAdd`
     (au plus une fois toutes les 20 s, comme aujourd'hui) ;
   - PC : `pc_health` (chaud, temps de jeu).
7. Routes : `GET /api/phospho/humeur` → `{"score", "niveau", "raisons"}`. Aussi ajouté à `/api/phospho/companion`.

### Ce que l'humeur change

1. Page :
   - au repos, la face `neutre` devient : `rayonnant` → `kiffe`, `content` → `content`, `normal` → `neutre`,
     `maussade` → `ennui`, `ronchon` → nouvelle face `boude` (sourcils froncés, bouche en biais, il croise les bras) ;
   - petites animations d'attente : toutes les 12 à 25 s quand il est rayonnant, 40 à 70 s quand il boude ;
   - il s'assoit au bout de 25 s quand il est maussade ou ronchon (45 s aujourd'hui) ;
   - antenne : `antMood` ajoute un décalage de repos (dressée quand il est rayonnant, tombante quand il boude).
2. `phospho_solo.py` : même correspondance avec les faces du kit (exporter `boude`).
3. Phrases (`phospho_llm`) :
   - fait `"humeur de Phospho": niveau` ajouté à tous les moments, rangé dans `CONTEXT_KEYS`
     (il ne suffit pas à rendre une phrase concrète) ;
   - une phrase dans `SYSTEM` : quand il boude, il râle sur SA journée à lui, jamais sur Hedi.
4. Voix : vitesse de Piper selon l'humeur (`length_scale` : 0,92 rayonnant, 1,0 normal, 1,1 ronchon).
   Vérifier à l'installation que la version de `piper` accepte ce réglage (`SynthesisConfig`) ; sinon, on laisse tomber.
5. Réponses vocales : nouvelle source `donnees = "humeur"` (`{niveau}`, `{raison}`) dans `phospho_reponses.py`,
   et la question `ca_va` du TOML s'en sert.

### Le bilan du soir

- Nouveau moment `soir` dans `phospho_llm.tick` : une fois par jour, la première fois après 22 h où le PC est actif,
  hors partie.
- Faits : niveau d'humeur, les 3 raisons qui ont le plus compté, victoires du jour, morceau le plus écouté du jour.
- Exemple de ton attendu : « Trois victoires et Little Simz en boucle, franchement ma journée était parfaite. »

### Garde-fous

- Les défaites ne peuvent pas faire descendre l'humeur sous `maussade` à elles seules (limite -18).
- `boude` reste mignon : jamais de colère dirigée vers Hedi, jamais de reproche sur son niveau.
- Rien n'est calculé pendant une partie au-delà des additions : le bilan attend la fin.

### Tests

- `test_phospho_humeur.py` : départ du jour (5 h, report de 20 %), retour vers 55, limites par jour, niveaux,
  raisons gardées, fichier relu après redémarrage.
- `test_phospho_llm.py` : moment `soir` une seule fois par jour, jamais en partie, faits bien construits.
- `test_phospho_reponses.py` : `ca_va` répond avec le niveau.

### Fini quand

- Après une bonne session, on voit son humeur sans rien lire : face, antenne, rythme.
- Le soir, une phrase qui résume vraiment la journée.
- Commit : `[ADD] Phospho : humeur du jour et bilan du soir`.

---

## 4. « Ce jour-là » : des souvenirs

### Le but

Une fois par jour, Phospho ressort un vrai souvenir : « Il y a un an, tu faisais 28 kills sur Ascent avec Hush »,
« Il y a un mois, Little Simz tournait en boucle ».

### Les données disponibles

- Valorant : depuis septembre 2024. Tous les écarts sont possibles, jusqu'à deux ans.
- Musique : depuis le 29 octobre 2026 seulement. Pour l'instant : une semaine, deux semaines, un mois.
  Les écarts plus longs s'ouvriront tout seuls avec le temps.

### Comment ça marche (nouveau module `phospho_souvenirs.py`)

1. Écarts testés : 7, 14, 30, 60, 90, 180, 365 et 730 jours. Chaque écart a son texte en toutes lettres
   (« il y a une semaine », « il y a un an », « il y a deux ans ») : pas de chiffre à vérifier.
2. Pour chaque écart, on regarde la journée correspondante :
   - musique (filtrée comme le Wrapped) : artiste le plus écouté (au moins 3 écoutes), morceau en boucle
     (au moins 3 écoutes), et si ce morceau a été réécouté depuis (sinon : « oublié depuis ») ;
   - Valorant : nombre de matchs, victoires, meilleur match (score, kills, map, agent), ace ou MVP si `detail` le dit.
3. Note de chaque souvenir : un match marquant ou un morceau oublié vaut plus qu'une journée banale ;
   à note égale, le plus ancien gagne (c'est plus surprenant). Rien de marquant : pas de souvenir ce jour-là.
4. Jamais deux fois la même journée : `phospho_lines.json` garde `"souvenirs": {"<date du souvenir>": t}`.
5. Moment `souvenir` dans `phospho_llm.tick` : une fois par jour, entre 10 h et 23 h, au moins 2 h après la phrase
   du matin, hors partie, et pas pendant que Hedi parle à Phospho.
6. Faits donnés au modèle : `"quand": "il y a un an"`, puis les faits du souvenir. Description du moment :
   « Phospho se rappelle ce que Hedi faisait ce jour-là. »
   Une défaite peut être racontée avec tendresse ou humour. Une défaite banale passe après les bons souvenirs.
7. Affichage : bulle, plus une petite étiquette « Souvenir » au-dessus du texte (dashboard et bureau).
8. Voix : question « raconte-moi un souvenir » dans le TOML, `donnees = "souvenir"` (le meilleur souvenir pas encore raconté).
   Si rien : « J'ai rien de beau en stock aujourd'hui. »

### Tests

- `test_phospho_souvenirs.py` : faux historiques ; bon choix de l'écart ; journée banale ignorée ;
  jamais deux fois la même date ; défaite sans intérêt sautée ; musique non prise en compte avant le 29 octobre.
- `test_phospho_llm.py` : moment `souvenir` une fois par jour, respect des horaires et de l'écart avec le matin.

### Fini quand

- Chaque jour, un souvenir vrai, sans erreur de date ni de chiffre.
- Commit : `[ADD] Phospho : souvenirs « ce jour-là »`.

---

## 5. Ses propres goûts

### Le but

Phospho n'est plus seulement un miroir. Il a un artiste du mois, qu'il annonce, et un morceau qui n'est
« pas son truc », sur lequel il râle pour rire avant de danser quand même. Son chouchou secret reste secret.

### Comment ça marche (nouveau module `phospho_gouts.py`, fichier `phospho_gouts.json` hors git)

1. Le chouchou passe côté serveur :
   - au premier chargement, la page envoie son `localStorage` `phospho-chouchou` :
     `POST /api/phospho/gouts/chouchou` (le choix actuel n'est pas perdu) ;
   - ensuite le serveur le choisit avec la même règle (top 2 à 9 du Wrapped, gardé une semaine au moins)
     et la page le lit dans `/api/phospho/companion` (`gouts.chouchou`). `chooseFav()` ne fait plus que l'import ;
   - le bureau, le solo et les phrases savent enfin quel est le chouchou.
2. Artiste du mois :
   - choisi au premier lancement du mois, parmi les artistes classés 2 à 8 sur les 30 derniers jours
     (au moins 5 écoutes), jamais le même que le mois précédent. Pas le n°1 : c'est son goût à lui ;
   - annoncé une fois dans la bulle, par un moment `gout` dans `phospho_llm` (faits : artiste, écoutes de Hedi ce mois-ci) ;
   - quand l'artiste passe : antenne dressée et face `kiffe` (comme le chouchou), et au plus une phrase par jour,
     via l'angle `artiste_du_mois` du chantier 2.
3. « Pas son truc » :
   - un morceau par mois, parmi ceux que Hedi a écoutés au moins 4 fois ;
   - jamais d'un artiste du top 3 de Hedi du mois, jamais l'artiste du mois, jamais le chouchou ;
   - quand il démarre (au plus une fois par jour) : nouvelle pose `bouche_oreilles` (mains sur les côtés de l'écran),
     grimace 2 s, puis il hausse les épaules et danse quand même ;
   - phrase au plus une fois par jour, angle `pas_son_truc`, toujours taquine et jamais méprisante
     (« Encore ce son ? Bon, je danse, mais c'est pour toi. »).
4. Humeur (chantier 3) : artiste du mois ou chouchou = +3.
5. Questions vocales dans le TOML, `donnees = "gouts"` :
   - « c'est quoi ton artiste préféré » → l'artiste du mois ;
   - « c'est quoi ton son préféré » → il garde le secret (« Ça, je le dirai jamais. ») ;
   - « tu aimes ce son » → selon le morceau en cours : artiste du mois (enthousiaste), pas son truc (« Bof, mais je danse »),
     chouchou (il rougit et ne dit rien), sinon une réponse neutre.
6. Le choix change à chaque début de mois ; Hedi peut forcer un nouveau tirage depuis le panneau de contrôle (bouton discret).

### Tests

- `test_phospho_gouts.py` : import du chouchou de la page ; choix de l'artiste du mois (classement 2 à 8, pas deux mois de suite) ;
  « pas son truc » jamais dans le top 3 de Hedi ; une réaction par jour au plus ; changement de mois.
- `test_phospho_reponses.py` : les trois questions, avec et sans musique en cours.

### Fini quand

- Phospho annonce son artiste du mois, le fête quand il passe, et râle gentiment sur un seul morceau.
- Commit : `[ADD] Phospho : goûts à lui (artiste du mois, pas son truc)` puis `[REP] chouchou côté serveur`.

---

## 6. Choix validés avec Hedi

1. La bouche bouge sur la face du moment. Il garde ses yeux, son expression et sa pose.
2. De la sélection d'agent à la fin de la partie, il garde ses réactions de jeu habituelles et sa voix normale.
   Les événements continuent de compter et l'humeur redevient visible après la partie.
3. Le bilan du soir arrive à partir de 22 h.
4. Les défaites peuvent revenir en souvenir avec tendresse ou humour. Une défaite banale passe après les bons souvenirs.
5. Le morceau « pas son truc » est choisi hors des trois artistes les plus écoutés du mois.
6. Les souvenirs et l'artiste du mois restent dans la bulle du dashboard et du bureau.

## 7. Risques connus

- Décalage bouche / voix : le lancement de `--jouer` varie selon la charge du PC. C'est pour ça que le sous-processus
  donne lui-même le signal de départ. Prévoir le réglage `lipsync_ms`.
- Trop de phrases : chantiers 2 à 5 ajoutent des moments. Le délai `GAP` de 120 s reste la règle, et on ajoute
  un plafond global : 12 phrases écrites par jour au plus.
- Historique musique court (depuis le 29 octobre) : les angles `retour` et les souvenirs musique seront rares au début. C'est normal.
- Écritures croisées Windows / VM : vérifier chaque fichier après écriture (règle 3).
