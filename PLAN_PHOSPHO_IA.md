# Plan : Phospho IA (karaoké aligné, phrases écrites, voix)

Plan pour Codex ou ChatGPT. Trois chantiers, à faire dans cet ordre :

1. Karaoké aligné au mot près (demucs + stable-ts)
2. Phospho écrit ses propres phrases (Ollama)
3. Phospho t'entend et te répond (openWakeWord + faster-whisper + Piper)

L'ordre compte : le chantier 3 réutilise le modèle local du chantier 2 pour comprendre les demandes libres.
Chaque chantier se livre seul, testé et commité, avant de passer au suivant.

---

## 0. À lire avant de coder

### Le projet en bref

- Lancement : `python3 launcher.py` depuis le shell UCRT64, dans `~/box-screen`.
  `launcher_watchdog.py` surveille le launcher et le relance s'il plante.
- Serveur local : `control_server.py` sur `127.0.0.1:7420`. Les routes sont dans `do_GET` et `do_POST`
  (chaîne de `elif p == "/api/..."`). Tout nouveau service parle à Box Screen par ces routes.
- Dashboard : à l'époque un seul fichier, `phosphor_ui.html` (HTML + CSS + JS). Depuis le 9 décembre : le dossier `ui/` (voir `CLAUDE.md`, 5.7). Phospho y est dessiné en SVG
  (bloc qui commence par `<div id="bonhomme"`). API JS : `window.phospho.react(face, pose, ms)`,
  `window.phospho.dire(texte, ms)`.
- Phospho hors de la page :
  - `phospho_mirror.py` : image envoyée par la page, collée sur le boîtier ;
  - `phospho_solo.py` : Phospho animé par Python quand la page dort (visages dans `phospho_kit/`) ;
  - `phospho_desktop.py` + `phospho_bulle.py` : Phospho sur le bureau Windows, avec sa bulle ;
  - `phospho_memory.py` : ce qu'il dit dans sa bulle (`state(read_music)` renvoie `{"id", "text"}`).
- Alertes sur le boîtier : `panel_alerts.push(text, label, kind, life_ms)`.
- Musique et paroles :
  - `smtc.py` : morceau en cours (titre, artiste, position) lu dans Windows ;
  - `lyrics_source.py` : paroles synchronisées, cache `lyrics_cache.json`, `get_state()` ;
  - `karaoke.py` : heure de chaque mot (`for_line(...)`), mots au format `[car_début, car_fin, t_début, t_fin]` ;
  - `lyrics_calibrator.py` : mesure le décalage paroles / son ;
  - `lyrics_translate.py` : traduction hors ligne (ctranslate2, déjà installé).
- Valorant : `valorant_source.py` (`snapshot()`, `screen_snapshot()`, historique `valorant_history.json`).
- Docs à lire : `WRAPPED.md` (musique, karaoké, calibreur), `VALORANT.md`, `MUSIC_SYNC.md`.

### Règles du projet

1. Git : jamais `git add -A` ni `git add .`. Toujours lister les fichiers.
   Message : `[ADD] ...` (ajout), `[REP] ...` (modification), `[DEL] ...` (suppression).
2. Fins de ligne : `phosphor_ui.html`, `panel.py`, `control_server.py` et `.gitignore` sont en CRLF.
   Les garder en CRLF (lire et écrire en binaire, ou `newline=""`). Les autres fichiers sont en LF.
3. Intégrité : des écritures entre Windows et une VM ont déjà tronqué ou rempli d'octets NUL des fichiers.
   Après chaque écriture, vérifier : aucun octet NUL, taille attendue, fin de fichier attendue
   (`</body></html>` pour la page, dernière fonction présente pour un `.py`).
4. Tests : un fichier `test_<module>.py` par module (pytest ou unittest), sans matériel ni réseau
   (faux serveurs, faux modules). Lancer aussi les tests existants touchés.
5. Langue : commentaires, logs et docs en français simple. Pas de tiret long (—).
6. Ne pas réécrire ce qui marche. Petites modifications ciblées, sauvegarde `<fichier>.before-<sujet>.py`
   avant toute grosse modification.
7. Données perso (historique d'écoute, cache, modèles) : jamais dans git. Ajouter au `.gitignore`.

### Le socle commun : un « atelier IA » à part

Les bibliothèques d'IA (torch, onnxruntime, faster-whisper…) ont souvent du retard sur les nouvelles
versions de Python, et Windows (contrôle intelligent des applications) a déjà bloqué des DLL
(librosa). Pour ne jamais casser Box Screen :

- Un environnement Python séparé, en Python 3.12 : dossier `.phospho-ia/` (venv, hors git).
- Les chantiers 1 et 3 tournent dans des processus à part (« workers »), lancés avec ce Python :
  `align_worker.py` et `voice_worker.py`. Ils parlent au serveur par HTTP sur `127.0.0.1:7420`.
- Le chantier 2 n'a besoin d'aucune bibliothèque : Ollama est une appli Windows à part, avec une API HTTP
  sur `127.0.0.1:11434`. Il tourne dans le processus principal, avec `urllib`.
- `launcher.py` démarre les workers seulement si `.phospho-ia/` existe, les relance s'ils plantent
  (au plus 3 fois par heure), et les arrête proprement à la fermeture. Sans l'atelier, tout marche comme avant.
- Script d'installation `ia_setup.py` : crée le venv, installe les paquets du chantier demandé
  (`python ia_setup.py karaoke`, `python ia_setup.py voix`), télécharge les modèles, puis lance un petit
  test de chaque bibliothèque et dit clairement ce qui a échoué (et pourquoi : DLL bloquée, pas de GPU…).
- Route `GET /api/ia/status` : état de chaque worker (absent, en marche, erreur) pour le dashboard.

Livrable de la phase 0 : `ia_setup.py`, démarrage des workers dans `launcher.py`, `/api/ia/status`,
une petite ligne d'état dans le panneau de contrôle du dashboard, tests.
Commit : `[ADD] atelier IA : venv séparé, workers, état`.

---

## 1. Karaoké aligné au mot près

### Le but

Aujourd'hui, l'heure de chaque mot est estimée (environ 0,1 s par caractère, puis affinée par le calibreur).
Avec l'audio du morceau, on isole la voix (demucs) et on cale chaque mot des paroles déjà connues dessus
(stable-ts). Le karaoké devient exact, comme dans Apple Music.

### Dépendances (dans `.phospho-ia/`)

- `stable-ts` (alignement de paroles connues sur l'audio, mot par mot : `model.align(audio, texte, language=...)`).
- `demucs` (séparation de la voix). stable-ts sait l'appeler lui-même (`denoiser="demucs"`, selon la version).
- `faster-whisper` comme moteur si stable-ts l'accepte pour `align` dans la version installée
  (`stable_whisper.load_faster_whisper(...)`). Sinon, le moteur Whisper d'origine. À vérifier à l'installation.
- `yt-dlp` est déjà utilisé par `lyrics_source.py` pour les sous-titres YouTube : réutiliser la même façon de l'appeler.
- GPU NVIDIA si disponible (torch CUDA), sinon CPU (plus lent, acceptable en arrière-plan).

### Comment ça marche

1. File d'attente côté serveur (`karaoke_align.py`, processus principal) :
   - un morceau entre dans la file quand il passe avec des paroles synchronisées et sans alignement en cache ;
   - priorité au morceau en cours, puis aux morceaux les plus écoutés (historique du Wrapped) ;
   - rien ne tourne pendant une partie de Valorant (la carte graphique sert au jeu) : vérifier
     `valorant_source.snapshot()["live"]` (partie en cours) ;
   - routes : `GET /api/align/job` (le worker demande du travail), `POST /api/align/result`,
     `GET /api/align/status` (file, morceau en cours, réussites, échecs).
2. Worker `align_worker.py` (venv IA) :
   - récupère l'audio avec yt-dlp (recherche « artiste titre », version audio de préférence) ;
   - refuse la version si sa durée s'écarte de plus de 2 s de la durée du morceau joué
     (`lyrics_source.get_duration()`) : clip, version live et version longue n'ont pas les mêmes temps ;
   - isole la voix, aligne le texte des paroles déjà en cache, ligne par ligne ;
   - renvoie pour chaque ligne la liste des mots `[car_début, car_fin, t_début, t_fin]`, plus une note de confiance ;
   - supprime l'audio téléchargé et la voix isolée après usage (rien ne reste sur le disque).
3. Contrôle qualité avant de garder un alignement :
   - au moins 80 % des mots avec une durée réaliste (entre 0,05 s et 3 s) ;
   - les débuts de lignes alignés restent proches (moins de 1,5 s) des heures LRC d'origine,
     sinon la version de l'audio n'est pas la bonne ;
   - en cas d'échec : on note la raison, on ne réessaie pas avant 7 jours.
4. Stockage : dans l'entrée du morceau de `lyrics_cache.json`, clé `karaoke_aligned` :
   `{"v": 1, "at": ..., "source": "url ou id", "duration": ..., "score": ..., "lines": {"<index de ligne>": [[cs, ce, t0, t1], ...]}}`.
   Les heures sont en temps du fichier audio, avant décalage.
5. Utilisation (`karaoke.py`) : ordre de priorité `karaoke_aligned` > `karaoke_learned` > estimation.
   Les heures alignées passent par le même décalage que les paroles (décalage manuel ou du calibreur).
   `for_line(...)` renvoie `"aligned": true` et `"exact": true`.
6. Le calibreur continue de mesurer le décalage global (la position Spotify peut différer de quelques
   dixièmes de seconde de l'audio YouTube), mais n'apprend plus le rythme mot par mot pour un morceau aligné.
7. Dashboard : dans le panneau Paroles, une petite mention « Karaoké : aligné » / « estimé » /
   « en file » / « échec : raison ». Rien d'autre à changer : le karaoké lit déjà les mots minutés.

### Tests

- `test_karaoke_align.py` : file (priorités, pause pendant Valorant, pas de retry avant 7 jours),
  contrôle qualité (faux alignements bons et mauvais), stockage dans un faux cache, priorité dans `karaoke.py`.
- Le worker se teste avec un faux `stable_whisper` (aucun modèle téléchargé dans les tests).
- Test manuel : 3 morceaux (un rap rapide, une K-pop, un morceau lent), comparaison avant / après en paroles seules (touche P).

### Fini quand

- Un morceau joué deux fois a un karaoké aligné à la 2e écoute, sans rien faire.
- Aucun ralentissement visible pendant une partie, aucun fichier audio qui traîne.
- Commit : `[ADD] karaoké aligné au mot près (demucs + stable-ts)` puis `[REP] karaoke.py, lyrics : priorité à l'alignement`.

---

## 2. Phospho écrit ses propres phrases

### Le but

Aujourd'hui, Phospho et les alertes tirent leurs phrases de listes écrites à la main. Avec un petit modèle
local, il écrit des phrases à partir des vraies données : ton dernier match, ta journée, le morceau en cours.
Il ne remplace pas les alertes : il ajoute des commentaires entre les parties et dans sa bulle.

### Dépendances

- Ollama installé sur Windows (`winget install Ollama.Ollama`), qui tourne en tâche de fond.
- Un modèle de 3 à 4 milliards de paramètres, bon en français (famille Gemma ou Qwen récente par exemple).
  Le choix se fait avec Hedi après un test de 10 phrases. Nom du modèle dans `phospho_llm.json` (hors git).
- Aucune bibliothèque Python : `urllib` suffit. Sorties structurées d'Ollama : passer un schéma JSON
  dans le champ `format` de `/api/chat`, avec `"stream": false`.

### Comment ça marche

1. Module `phospho_llm.py` (processus principal) :
   - `available()` : Ollama répond et le modèle est installé ;
   - `write(context_kind, facts)` : renvoie une liste de phrases validées, ou `[]` ;
   - jamais bloquant : tout passe par un fil en arrière-plan et un cache.
2. Quand écrire :
   - jamais pendant une partie (carte graphique) ni quand le jeu est ouvert en compétition ;
   - après un match (dès le récap disponible), en début de journée, au lancement d'un morceau très écouté ;
   - au plus une génération toutes les 2 minutes.
3. Les faits : un petit dictionnaire construit à partir des données existantes, rien d'autre.
   Exemples : `{"map": "Abyss", "score": "11-13", "resultat": "défaite", "note": 362, "clutch_rate_manche": 21,
   "serie": "3 défaites", "agent": "Hush", "heure": "01:10"}`. Pour la musique : titre, artiste,
   nombre d'écoutes, première écoute.
4. Le prompt (système) :
   - Phospho est un petit bonhomme dont la tête est un écran. Il tutoie, il est drôle, taquin, jamais méchant.
   - Une phrase de 90 caractères au plus. Français familier. Pas d'emoji.
   - Il n'utilise que les faits donnés : aucun chiffre, nom ou événement inventé.
   - Pas de vulgarité, pas d'insulte, pas de commentaire sur le physique ou la vie privée.
5. Sortie demandée (schéma JSON) : `{"phrases": [{"texte": "...", "humeur": "content|taquin|encourage|fatigue"}]}`,
   5 phrases par appel. L'humeur choisit le visage de Phospho.
6. Validation avant de garder une phrase :
   - longueur, pas d'emoji, pas de mot de la liste noire ;
   - chaque nombre présent dans la phrase existe dans les faits (sinon : rejetée) ;
   - chaque nom propre (map, agent, artiste, titre) existe dans les faits ;
   - pas deux fois la même phrase sur 30 jours (`phospho_lines.json`, hors git).
7. Où ça apparaît :
   - dans la bulle de Phospho (dashboard et bureau) via `phospho_memory.py` ;
   - après le match, comme un « Fun fact » à part (label « Phospho ») ;
   - si Ollama est absent : les listes actuelles, comme aujourd'hui. Rien ne casse.
8. Réglages : interrupteur dans le panneau de contrôle (« Phrases écrites par Phospho »), modèle, langue.

### Tests

- `test_phospho_llm.py` avec un faux serveur Ollama (http.server local) :
  phrases valides gardées, chiffre inventé rejeté, nom inventé rejeté, JSON cassé ignoré, Ollama absent = `[]`,
  rien pendant une partie, cadence respectée.

### Fini quand

- Après une partie, Phospho dit une phrase qui parle vraiment de cette partie, sans erreur de chiffre.
- Ollama éteint : aucune différence avec aujourd'hui, aucune erreur en boucle dans le log.
- Commit : `[ADD] Phospho écrit ses phrases (Ollama local)`.

---

## 3. Phospho t'entend et te répond

### Le but

Tu dis « Phospho », il lève la tête, tu lui parles, il répond dans sa bulle et à voix haute.

### Dépendances (dans `.phospho-ia/`)

- `sounddevice` (micro et haut-parleurs), `numpy`.
- `faster-whisper` (reconnaissance vocale), modèle `small` en français, int8 sur CPU pour démarrer
  (GPU possible ensuite).
- `openwakeword` (mot de réveil). Sous Windows, il tourne avec onnxruntime (pas de tflite).
- `piper-tts` (voix). Voix françaises de rhasspy/piper-voices : `fr_FR-siwis-medium` (féminine),
  `fr_FR-tom-medium` (masculine). À faire écouter à Hedi avant de choisir.

### Étape A : appuyer pour parler (sans mot de réveil)

Pour valider toute la chaîne avant le mot de réveil :

1. Raccourci `Ctrl + Maj + Espace`, enregistré dans `launcher.py` avec `windows_hotkeys.register`
   (comme les autres raccourcis). Il appelle `POST /api/voice/listen`.
2. Le worker `voice_worker.py` attend les ordres (`GET /api/voice/cmd`, appel long de 25 s),
   écoute le micro jusqu'à 0,8 s de silence (8 s au plus), transcrit, puis envoie le texte à
   `POST /api/voice/heard`.
3. Pendant l'écoute, Phospho prend la face `ecoute` ; pendant la réflexion, `chargement`.

### Étape B : comprendre la demande

Module `phospho_intents.py` (processus principal) :

1. D'abord des règles simples (expressions régulières), sans IA. Une demande = une action existante :
   - « paroles », « mets les paroles » → mode paroles seules (comme la touche P) ;
   - « cache-toi », « reviens » → comme la touche B ;
   - « traduction » → comme la touche T ;
   - « c'est quoi ce son » → titre et artiste depuis `smtc.py` ;
   - « combien de RR », « ma note du jour », « mon dernier match » → `valorant_source.snapshot()` ;
   - « heure », « température du GPU » → `pc_health.snapshot()`.
2. Sinon, si le chantier 2 est en place : Ollama choisit une action parmi la même liste
   (schéma JSON `{"action": "...", "arguments": {...}}`, liste fermée), ou répond en une phrase.
3. Sinon : « J'ai pas compris. Essaie “c'est quoi ce son ?” ».
4. Toute action qui change quelque chose (mode, LED…) passe par les fonctions déjà utilisées par le dashboard.
   Aucune action système, aucun fichier, aucun envoi de message.

### Étape C : la voix de Phospho

1. Piper produit le son, puis un petit filtre « radio » (passe-bande 300–3 400 Hz, un peu de grain)
   pour coller à un bonhomme écran. Réglable, et désactivable.
2. Le texte s'affiche toujours dans la bulle (dashboard, bureau). La voix est en option, avec son volume.
3. Pendant qu'il parle, le mot de réveil est coupé (sinon il s'entend lui-même).
4. Pas de voix pendant une partie compétitive (comms), seulement la bulle.

### Étape D : le mot de réveil « Phospho »

1. D'abord un modèle prêt à l'emploi d'openWakeWord (par exemple « hey jarvis ») pour régler le seuil
   et vérifier le taux de faux réveils.
2. Puis un modèle « Phospho » entraîné avec l'outil d'entraînement d'openWakeWord (données de synthèse,
   notebook Colab ou WSL2). Fichier `models/phospho.onnx` (hors git). Ajouter des phrases proches
   (« photo », « phosphore ») comme exemples négatifs.
3. Seuil réglable, et un petit compteur de faux réveils par jour dans le log.

### Vie privée (à respecter à la lettre)

- Le micro n'est lu que pour détecter le mot de réveil, en mémoire. Rien n'est enregistré sur le disque.
- La transcription n'est gardée que le temps de répondre (pas de journal du texte dit, sauf réglage explicite).
- Le micro est coupé pendant les parties compétitives (réglable), et quand Phospho est caché (B).
- Une icône « micro actif » visible sur le dashboard, et un interrupteur pour tout couper.

### Tests

- `test_phospho_intents.py` : chaque phrase type donne la bonne action ; une demande inconnue sans Ollama
  donne la phrase d'aide ; Ollama qui propose une action hors liste est refusé.
- `test_voice_worker.py` : avec de faux modules (`sounddevice`, `faster_whisper`, `openwakeword`, `piper`),
  la chaîne écoute → texte → réponse → son, la coupure pendant la parole et pendant une partie.
- Test manuel : 20 demandes dites à voix haute, et une heure de micro ouvert pour compter les faux réveils.

### Fini quand

- « Phospho, c'est quoi ce son ? » donne le bon titre en moins de 3 s.
- Moins d'un faux réveil par heure en conditions normales.
- Commits : `[ADD] voix de Phospho : écoute (appuyer pour parler)`, `[ADD] Phospho répond à voix haute (Piper)`,
  `[ADD] mot de réveil « Phospho »`.

---

## 4. Questions à trancher avec Hedi avant de commencer

1. Carte graphique NVIDIA : quel modèle et combien de mémoire ? (choix des modèles, vitesse de l'alignement)
2. Quelle voix pour Phospho : féminine, masculine, ou très robotisée ?
3. Pour la voix pendant les parties non compétitives (non classées, deathmatch) : bulle seule, ou voix aussi ?
4. Phrases écrites : jusqu'où dans la taquinerie après une défaite ?
5. Mot de réveil : « Phospho » seul, ou « Hé Phospho » (plus fiable, moins de faux réveils) ?

## 5. Risques connus

- Contrôle intelligent des applications de Windows : il peut bloquer les DLL de torch ou d'onnxruntime.
  `ia_setup.py` doit le détecter et le dire clairement.
- Versions audio différentes (clip, remaster, version live) : le contrôle de durée et des débuts de ligne
  doit refuser plutôt qu'afficher un karaoké faux.
- Espace disque : modèles demucs et whisper (quelques centaines de Mo à quelques Go). Tout dans `.phospho-ia/`
  et `models/`, hors git.
- Charge pendant le jeu : aucun calcul lourd quand une partie est en cours. À vérifier dans chaque chantier.
