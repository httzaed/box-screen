# Box Screen

Box Screen fait vivre le PC autour de ce qui s'y passe : la musique, Valorant, l'état de la machine.

Il pilote trois choses :

1. **L'écran du boîtier** (Trofeo Vision 9.16, 1920 × 462) : paroles synchronisées, visualiseur audio, écran Valorant, fond ASCII.
2. **Les LED** : ventilateurs et boîtier via OpenRGB, clavier Logitech G915 via G Hub. Elles suivent le rythme de la musique.
3. **Le dashboard Phosphor** : une page web locale (http://127.0.0.1:7420) ouverte en plein écran sur l'écran de droite. C'est là que vit **Phospho**, la mascotte (le bonhomme avec un écran à la place de la tête).

Tout tourne sous Windows, en local. Seuls Claude (cerveau de Phospho), HenrikDev (stats Valorant) et les sources de paroles passent par internet.

---

## 1. Lancer

Depuis un shell Git Bash ou UCRT64, dans le dossier du projet :

```bash
python3 launcher.py
```

Ce que ça fait :

1. `launcher_watchdog.py` démarre d'abord. Il surveille le launcher et le relance s'il plante ou si l'écran du boîtier se fige.
2. Le serveur `control_server.py` démarre sur le port 7420.
3. La fenêtre Phosphor s'ouvre une seule fois, en mode application (Chrome, sinon Edge), plein écran sur le moniteur de droite.

Options utiles :

| Option | Effet |
|---|---|
| `--no-browser` | ne pas ouvrir la fenêtre Phosphor |
| `--auto` | mode automatique (choisit l'affichage selon le contexte) |
| `--gui` | ancienne app native Dear PyGui |

Autres façons de lancer :

- `start.bat` : relance en administrateur puis lance `launcher.py`.
- `add_startup.ps1` : ajoute Box Screen au démarrage de Windows (raccourci Git Bash).
- `python3 phosphor.py` : le dashboard et les LED seuls, sans l'écran du boîtier.

---

## 2. Installation

### 2.1 Python principal

Python 3 sous Windows. Paquets utilisés par le launcher et le serveur :

```bash
python3 -m pip install pillow numpy psutil pyusb libusb-package openrgb-python \
  pyaudiowpatch sounddevice librosa requests watchdog \
  winrt-Windows.Media.Control winrt-Windows.Storage.Streams winrt-Windows.Foundation \
  opencv-python pynvml dxcam mss yt-dlp youtube-transcript-api \
  google-auth-oauthlib
```

Il n'y a pas encore de `requirements.txt` : cette liste vient des imports du code.

Certains modules ne sont qu'optionnels (traduction, lecture du HUD Valorant, GPU). S'ils manquent, la fonction concernée se coupe et le reste continue.

### 2.2 L'atelier IA (`.phospho-ia/`)

Les gros modèles (voix, karaoké aligné) vivent dans un environnement à part, en **Python 3.12** :

```bash
py -3.12 ia_setup.py voix       # micro, mot de réveil, Whisper, voix Piper
py -3.12 ia_setup.py karaoke    # demucs + stable-ts pour aligner les paroles au mot près
py -3.12 ia_setup.py whisper    # gros modèle Whisper des demandes (environ 1,6 Go)
py -3.12 ia_setup.py maj        # met yt-dlp à jour (YouTube change souvent)
```

Le mot de réveil « Phospho » s'entraîne ensuite avec :

```bash
.phospho-ia/Scripts/python.exe train_wakeword.py
```

### 2.3 Logiciels à côté

| Logiciel | Pourquoi |
|---|---|
| **OpenRGB** (serveur SDK actif) | LED des ventilateurs et du boîtier |
| **Logitech G Hub** (doit rester ouvert) | clavier G915. Dans G Hub, activer « Autoriser les jeux et les applications à contrôler l'éclairage » |
| **Ollama** (optionnel, port 11434) | cerveau de secours de Phospho, sans réseau |
| **LibreHardwareMonitor** (optionnel, port 8085) | température du processeur |
| **Extension `youtube_sync/`** | envoie la position des vidéos YouTube pour caler les paroles. Voir `youtube_sync/README.md` |
| **ffmpeg / deno** | utilisés par yt-dlp pour les sous-titres YouTube |

### 2.4 Fichiers de config (hors git)

Ces fichiers sont dans `.gitignore`. Ne jamais les commiter.

| Fichier | Contenu |
|---|---|
| `phospho_llm.json` | clé Claude (`claude_key`), modèle, limite d'appels par jour |
| `valorant_config.json` | clé HenrikDev. Copier `valorant_config.example.json` |
| `cookies.txt` | cookies YouTube (`.google.com` et `.youtube.com`) pour yt-dlp. Chemin lu dans `YTDLP_COOKIES_FILE` |
| `spotify_config.py` | identifiants Spotify |
| `led_config.json` | réglages LED (modes, couleurs, vitesses) |
| `phospho_voice.json` | réglages de la voix et du micro |

Vérifier la clé Claude : `python3 phospho_llm.py --claude`

---

## 3. Ce que fait chaque partie

### 3.1 L'écran du boîtier

L'écran suit une cascade automatique :

1. **Paroles** si le morceau en a.
2. **Valorant** si le jeu est ouvert (selon le réglage `panel` : après les paroles, en priorité, ou jamais).
3. **Visualiseur audio** s'il y a de la musique sans paroles.
4. **Fond ASCII** quand c'est calme.

« Visu forcée » impose le visualiseur même avec des paroles.

Fichiers : `render.py` (cascade et dessin), `panel.py` (envoi USB à l'écran), `panel_alerts.py` (alertes en grand par-dessus).

### 3.2 La musique

| Fichier | Rôle |
|---|---|
| `smtc.py` | morceau en cours lu dans Windows (un seul fil partagé) |
| `lyrics_source.py` | paroles synchronisées : lrclib d'abord, puis sous-titres YouTube. Cache SQLite `lyrics_cache.db` |
| `karaoke.py`, `align_worker.py`, `karaoke_align.py` | paroles calées au mot près |
| `lyrics_calibrator.py` | corrige tout seul le décalage des paroles en écoutant la voix |
| `lyrics_translate.py` | traduit en anglais, hors ligne (espagnol, coréen, etc.) |
| `bpm_source.py`, `rhythm_dsp.py` | capture du son du PC, détection des coups (kick, caisse claire) |
| `wrapped.py` | historique d'écoute et Wrapped (semaine, mois, année) |

Détails : `MUSIC_SYNC.md`, `WRAPPED.md`.

### 3.3 Les LED

| Fichier | Rôle |
|---|---|
| `led_fans.py` | contrôleur principal : ventilateurs, boîtier, clavier |
| `led_wave.py` | serveur OpenRGB et effet vague (secours) |
| `ghub_keyboard.py` | couleurs du clavier envoyées à G Hub (sans le fermer) |
| `led_map.json`, `map_leds.py` | quelle LED est où |

Modes possibles : fixe, vague, pulsation au rythme (simple ou double), rotation au BPM.

### 3.4 Valorant

| Fichier | Rôle |
|---|---|
| `valorant_source.py` | état live (client Riot local) + rang et matchs (HenrikDev) |
| `valo_hud.py`, `valo_capture.py` | lecture du HUD par capture d'écran : vie, crédits, ultime, joueurs en vie |
| `render_valorant.py` | écran Valorant sur le boîtier |
| `coach_fiches.py` | fiches de coaching : un dossier par session dans `coaching/`, un fichier par match |
| `valorant_maps.py` | Deathmap : plans des maps, zone de chaque mort, bilan `coaching/_deathmap.md` |
| `verify_alerts.py` | vérifie les alertes de manche |

Détails : `VALORANT.md`, `VALORANT_ECRAN_DESIGN.md`.

### 3.5 Phospho

Phospho parle, commente ce qui se passe sur le PC et répond aux questions.

| Fichier | Rôle |
|---|---|
| `phospho_llm.py` | son cerveau : Claude, avec Ollama en secours |
| `phospho_outils.py` | outils de Claude : chercher dans l'historique d'écoute, les matchs, la santé du PC, lancer un morceau |
| `voice_worker.py`, `phospho_voice.py`, `phospho_wake.py` | micro, mot de réveil « Phospho », Whisper, voix Piper. Après une réponse, il reste à l'écoute 6 s sans le mot « Phospho » (fenêtre de réponse) ; `"suite": false` dans `phospho_voice.json` la coupe, `"suite_s"` règle sa durée |
| `phospho_conversation.py` | garde tous les échanges dans `phospho_conversation.jsonl` |
| `phospho_reponses.py` + `.toml` | réponses aux demandes simples (minuteur, heure, etc.) |
| `phospho_humeur.py`, `phospho_gouts.py`, `phospho_souvenirs.py`, `phospho_angles.py` | humeur du jour, goûts musicaux, souvenirs, variété des phrases |
| `phospho_dj.py` | « mets du… » : relance un morceau déjà écouté ; retrouve sur YouTube un morceau proposé par Phospho |
| `phospho_journee.py` | la journée de Phospho (de 5 h à 5 h) : briefing du premier lancement du jour, générique de fin |
| `phospho_chambre.py` | la chambre de Phospho (disques, trophées, aquarium, avis de recherche, tableau de gare du morceau en cours) |
| `phospho_vie.py` | sa vie quand tu n'es pas là : après 6 h d'absence il écrit son journal (une page toutes les 16 h au plus) et fait quelque chose de sa nuit (un livre, une affiche ou un fanzine, plus un post-it). À ton retour, les traces sont dans la chambre, il le dit en une phrase, et ses dernières pages sont relues dans ses réponses. Une page tout de suite : `python3 phospho_llm.py --nuit` |
| `phospho_theremine.py` | son thérémine : chaque nuit (même absence de 6 h) il prend une leçon en secret avec sa prof, Mme Ondine. À ton retour, au calme, il te montre ce qu'il a appris (s'il y a de la musique, il propose d'abord : un clic sur lui pour dire oui). 21 leçons au programme, puis une révision par nuit. Il joue faux au début et de mieux en mieux ensuite. Sans IA ni réseau, le son est fabriqué par la page. Dans la chambre : clic sur le thérémine pour réentendre la dernière leçon, clic sur le pupitre pour lire le cahier. Une leçon tout de suite : `python3 phospho_theremine.py --lecon` |
| `phospho_solo.py`, `phospho_mirror.py`, `phospho_desktop.py`, `phospho_bulle.py` | Phospho hors de la page : sur le boîtier et sur le bureau Windows |
| `phospho_memory.py` | ce qu'il dit dans sa bulle, et ce qu'il propose pendant une pause de musique (son artiste du mois, un son oublié) : un clic sur lui ou « Phospho, vas-y » pour dire oui |

Détails : `PLAN_PHOSPHO_IA.md`, `PLAN_PHOSPHO_VIVANT.md`, `PLAN_PHOSPHO_CHAMBRE_DESIGN.md`.

### 3.6 Le dashboard

- `ui/` : toute la page (HTML, CSS, JS), en 108 morceaux. `ui_assemble.py` les recolle : le navigateur reçoit une seule page. `ui/page.html` donne l'ordre des morceaux.
- `control_server.py` : routes `/api/...` et évènements en direct (`/api/events`).
- `pc_health.py` : CPU, RAM, GPU, disques, réseau (route `/api/pc`).

---

## 4. Raccourcis

### 4.1 Partout dans Windows

| Touches | Action |
|---|---|
| Ctrl + Maj + ← / → | mode précédent / suivant |
| Ctrl + Maj + ↑ / ↓ | style d'affichage précédent / suivant |
| Ctrl + Alt + V | simule Valorant ouvert (re-appuyer pour revenir) |
| Ctrl + Alt + G | fausse partie compétitive figée : dernier match terminé, tout au max (re-appuyer pour arrêter) |
| Ctrl + Alt + L | le labo : une deuxième pièce, longue, bordée de cabines où des Phospho sont en cours de création, avec son mobilier (console, bras au plafond, établi...) (re-appuyer ou Échap pour fermer, R pour passer dans la chambre). Dans le labo, E : murs blancs et lumière bleue, ou retour au thème. X : tout le labo en pixels, ou retour au style normal |
| Ctrl + Alt + F1 à F6 | ambiances : Défaut, Tournage, Montage, ST, Soirée, Autre |

### 4.2 Dans le dashboard

| Touche | Action |
|---|---|
| W | Wrapped (← / → période, 1 à 4 semaine / mois / année / tout) |
| P | paroles seules (dashboard et boîtier) |
| T | traduction des paroles |
| R | chambre de Phospho (I : inventaire) |
| G | générique de fin de la journée (aussi : « Phospho, bonne nuit ») |
| F | visu forcée |
| ↑ / ↓ | luminosité |
| B | cacher ou montrer Phospho (Maj + B : couper ses sons) |
| V | dashboard Valorant ou classique |
| S | écran Stats Valorant |
| D | Deathmap : où je meurs, map par map (1 à 7 : une map en grand, ← / → : map voisine) |
| A | saison en cours ou tout l'historique |
| C | compétition uniquement |
| L | paroles sur l'écran Valorant : auto, toujours, jamais |
| M | petites phrases pendant les matchs |
| Échap | fermer la vue ouverte |

---

## 5. Ports

| Port | Service |
|---|---|
| 7420 | `control_server.py` (dashboard et API) |
| 7422 | verrou du watchdog (un seul launcher à la fois) |
| 11434 | Ollama (optionnel) |
| 8085 | LibreHardwareMonitor (optionnel) |

---

## 6. Données perso (hors git)

Ces fichiers grossissent avec le temps et restent sur le PC :

- `listening_history.jsonl` : chaque écoute
- `valorant_history.json`, `valorant_recaps.json`, `valorant_cache.json` : matchs
- `coaching/` : fiches de coaching
- `phospho_conversation.jsonl`, `phospho_memory.json`, `phospho_humeur.json`, `phospho_gouts.json`, `phospho_journal.jsonl`, `phospho_vie.json`, `phospho_theremine.json` : Phospho
- `pc_health_log.jsonl`, `alerts_log.jsonl`, `*.log` : journaux (avec rotation `.1`)

---

## 7. Tests

Les tests sont des fichiers `test_*.py`, à lancer avec unittest, par nom :

```bash
python3 -m unittest test_phospho_llm test_phospho_voice test_valorant_source
```

Éviter `discover` : les anciennes versions `*.before-*.py` ont des noms que Python ne peut pas importer.

Les tests de l'atelier IA (`test_voice_worker.py`, `test_ia_setup.py`) passent par `.phospho-ia/Scripts/python.exe`.

---

## 8. Règles du projet

1. **Commits** : jamais `git add -A` ni `git add .`. Toujours lister les fichiers. Message au format `[ADD]`, `[DEL]` ou `[REP]` suivi d'un commentaire.
2. **Avant de modifier un fichier** : en garder une copie `nom.before-<sujet>.py` (ignorée par git).
3. **Après une modification** : vérifier que le fichier n'est ni tronqué ni rempli d'octets nuls (les écritures croisées Windows / VM l'ont déjà fait). `python3 -m py_compile fichier.py` ne suffit pas : vérifier aussi que la fin du fichier est bien là (`</html>` pour la page).
4. **Pas de secrets dans git** : clés, cookies et données perso restent dans les fichiers listés dans `.gitignore`.
