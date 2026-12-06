# CLAUDE.md : Box Screen

À lire en premier. Ce fichier sert à ne pas relire tout le projet à chaque session.
Le détail utilisateur est dans `README.md`. Les docs par sujet sont listées en bas.

---

## 1. Le projet en 5 lignes

- Box Screen fait réagir le PC de Hedi à la musique, à Valorant et à l'état de la machine.
- Trois sorties : l'écran USB du boîtier (Trofeo Vision 9.16, 1920 × 462), les LED (OpenRGB + clavier G915 via G Hub), le dashboard web Phosphor (http://127.0.0.1:7420).
- Phospho est la mascotte du dashboard (bonhomme avec un écran pour tête). Il parle (voix Piper), écoute (mot de réveil « Phospho »), pense avec Claude (Ollama en secours).
- Windows uniquement, Python 3, pas de framework : `http.server` maison + une page HTML unique.
- Gros fichiers : `phosphor_ui.html` (~1 Mo, ~11 800 lignes), `valorant_source.py` (~190 Ko), `lyrics_source.py` (~160 Ko), `phospho_llm.py` (~90 Ko), `control_server.py` (~73 Ko). Ne jamais les lire en entier : chercher (grep) puis lire la zone.

---

## 2. Environnement de Hedi

- Lancement : `python3 launcher.py`, depuis son shell UCRT64 / Git Bash, dans `~/box-screen` (`C:\Users\tour\box-screen`).
- Les commandes qu'on lui donne : syntaxe **Git Bash**.
- Commandes lourdes (entraînements, gros traitements, téléchargements de modèles) : **les lui donner à lancer**, ne pas les lancer dans la session.
- **G Hub doit rester ouvert.** Le clavier passe par le SDK de G Hub (`ghub_keyboard.py`), jamais en le fermant.
- Il a une carte son dont le **loopback doit rester actif**. Ses enceintes sont sur le Realtek de la carte mère. Il écoute souvent de la musique sur enceintes : Phospho doit s'en sortir avec ça (annuleur d'écho livekit dans `voice_worker.py`).
- La fenêtre Phosphor s'ouvre en mode app (Chrome `--app`, sinon Edge), plein écran sur l'écran de droite, une seule fois (pas de doublon au redémarrage).

---

## 3. Règles de travail (obligatoires)

1. **Sauvegarde avant modif** : copier le fichier en `nom.before-<sujet>.py` (ou `.html`, `.toml`) avant de le changer. Ces copies sont ignorées par git. Ne pas les lire : seule la version sans `.before` compte.
2. **Vérifier l'intégrité après écriture.** Les écritures croisées Windows / VM ont déjà tronqué des fichiers ou ajouté des octets nuls à la fin. Après chaque écriture :
   - pas d'octet `\x00` dans le fichier ;
   - `python -m py_compile` sur les `.py` ;
   - la fin du fichier est la bonne (dernières fonctions présentes, `</html>` pour la page). `py_compile` seul ne suffit pas : un fichier coupé sur une fin de ligne compile.
   - Si une vue semble tronquée mais que mtime et taille n'ont pas bougé, c'est peut-être une vue périmée : ne pas « réparer » par-dessus, revérifier d'abord.
3. **Git** : jamais `git add -A` ni `git add .`. Lister les fichiers un par un. Message : `[ADD] ...`, `[DEL] ...` ou `[REP] ...`. Ne commiter que si Hedi le demande.
4. **Secrets** : `phospho_llm.json` contient la vraie clé Claude, `cookies.txt` des cookies Google. Ne jamais les afficher, les copier dans une réponse ou les commiter. Tout ce qui est perso ou secret est dans `.gitignore` : le garder ainsi pour tout nouveau fichier de données.
5. **Tests** : chaque module a son `test_<module>.py` (unittest). Lancer par nom : `python3 -m unittest test_phospho_llm`. Pas de `discover` (les `*.before-*.py` cassent l'import). Ajouter ou mettre à jour le test avec chaque changement.
6. **Ne pas réécrire ce qui marche.** S'appuyer sur l'existant (cascade de `render.py`, SSE de `control_server.py`, `window.phospho` dans la page). Deux réécritures complètes passées ont cassé le projet.
7. **Écrire simple.** Hedi trouve le vocabulaire de Claude dur à lire : phrases courtes, mots courants, listes numérotées avec titres. Pas de tiret long.

---

## 4. Démarrage : qui lance quoi

```
launcher.py
 └─ launcher_watchdog.py (superviseur, port verrou 7422, relance si crash ou écran figé)
     ├─ ouvre la fenêtre Phosphor (phosphor.py : open_ui)
     └─ launcher.py --launcher-child
         ├─ control_server.py      serveur HTTP + SSE, port 7420
         ├─ render.py              cascade de l'écran du boîtier → panel.py (USB)
         ├─ led_fans.py            LED (OpenRGB) + ghub_keyboard.py (clavier)
         ├─ lyrics_source.py, bpm_source.py, smtc.py, wrapped.py, valorant_source.py ...
         └─ ia_workers.py          surveille les processus IA facultatifs (.phospho-ia/)
              ├─ voice_worker.py   micro, réveil, Whisper, Piper
              └─ align_worker.py   karaoké aligné (demucs + stable-ts)
```

- `launcher_console.py` : mise en forme de la console (bannières `launcher_banner*.txt`).
- `phosphor.py` seul : dashboard + LED sans l'écran du boîtier.
- Deux environnements Python : le principal, et `.phospho-ia/` (Python 3.12, installé par `py -3.12 ia_setup.py voix|karaoke|whisper|maj`). Les workers IA tournent dans `.phospho-ia/Scripts/python.exe`.

---

## 5. Carte des fichiers

### 5.1 Écran du boîtier
| Fichier | Rôle |
|---|---|
| `render.py` | cascade : paroles → Valorant → visu audio → ASCII (`_get_lyrics_cascade_mode`, `build_frame`). Rechargé à chaud. |
| `panel.py` | envoi JPEG en USB bulk à l'écran (protocole LY) |
| `panel_alerts.py` | alertes en grand par-dessus chaque frame (`push(text, label, kind, life_ms)`) |
| `render_audio_viz.py`, `render_ascii.py`, `render_valorant.py` | rendus de chaque état |
| `render_tiles.py`, `render_matrix.py`, `render_multi.py`, `modes.py`, `auto_mode.py`, `video.py`, `dashboard_app.py`, `dashboard_rs/` | anciens modes, peu ou plus utilisés |

Usage réel : plus de choix de mode à la main, seulement la cascade + « Visu forcée » (F) + « Paroles seules » (P).

### 5.2 Musique
| Fichier | Rôle |
|---|---|
| `smtc.py` | morceau en cours lu dans Windows, un seul fil partagé. Les autres modules lisent sa dernière valeur. |
| `youtube_sync/` | extension Chrome : envoie titre et position YouTube au serveur (prioritaire sur SMTC). Reçoit aussi les ordres de Phospho DJ. |
| `lyrics_source.py` | paroles : lrclib d'abord, sous-titres YouTube (yt-dlp + `cookies.txt`) seulement si pas de synchro. Cache SQLite `lyrics_cache.db`. Backoff quota YouTube. |
| `lyrics_special_cases.py`, `lyrics_manager.py` | cas particuliers, gestion du cache |
| `karaoke.py` / `karaoke_align.py` / `align_worker.py` | heure de chaque mot (estimée, ou alignée par stable-ts) |
| `lyrics_calibrator.py` | corrige le décalage en écoutant la voix (`lyrics_calibration.json`) |
| `lyrics_translate.py` | traduction hors ligne vers l'anglais (Argos, ctranslate2) |
| `bpm_source.py`, `rhythm_dsp.py`, `audio_viz_source.py` | capture loopback (PyAudioWPatch), coups kick / snare / hi-hat, spectre. `bpm_memory.json` |
| `music_ambience.py`, `music_playback.py` | ambiance du dashboard, état lecture |
| `wrapped.py`, `wrapped_panel.py` | historique d'écoute (`listening_history.jsonl`, une écoute = 30 s du même morceau) et Wrapped |

### 5.3 LED
| Fichier | Rôle |
|---|---|
| `led_fans.py` | contrôleur principal. Indices : fans 0-14, boîtier 15-49, 50-119 ignorés. Clavier = appareil séparé. Modes : static, wave, beat, beat_pulse, beat_pulse_dual, spin_bpm, sync_fans. Flammes sur les fans après une série de victoires. |
| `led_wave.py` | serveur OpenRGB, attente de la carte mère, reconnexion |
| `ghub_keyboard.py` | couleurs du G915 envoyées à G Hub (SDK LED) |
| `led_config.json`, `led_map.json`, `led_colors.py`, `map_leds.py` | réglages, carte des LED, couleurs nommées |

### 5.4 Valorant
| Fichier | Rôle |
|---|---|
| `valorant_source.py` | état live (lockfile du client Riot, API locale) + HenrikDev (rang, RR, matchs). Historique local, récaps, note de perf sur 1000. |
| `valo_hud.py`, `valo_capture.py` | lecture du HUD par capture d'écran, 2 fois par seconde (dxcam / mss). Valeur illisible = `null`. |
| `valorant_calibrate.py` | calibrage des zones du HUD |
| `verify_alerts.py` | vérifie les alertes de manche (`alerts_log.jsonl`) |
| `coach_fiches.py` | fiches de coaching dans `coaching/<date>_session-N/` : `_session.md` + un `.md` par match. Sans IA ni réseau. Hedi vient ensuite sur Claude desktop pour un coaching à froid à partir de ces fiches. |
| `agents_ascii/`, `agents_icons/`, `valorant_agents.json`, `valorant_items.json` | visuels et données des agents |

### 5.5 Phospho
| Fichier | Rôle |
|---|---|
| `phospho_llm.py` | cerveau : Claude (`claude_model`, `claude_daily` max d'appels par jour) puis Ollama (port 11434) en secours. Moments : `match`, `journee`, `morceau`. Test : `python3 phospho_llm.py --claude` / `--essai journee`. |
| `phospho_outils.py` | outils de Claude : `musique`, `matchs`, `pc` (lecture seule), `jouer` (lance un morceau) |
| `phospho_dj.py` | « mets du X » : morceau déjà écouté, via l'ID YouTube de l'historique |
| `voice_worker.py` | micro, réveil vérifié par Whisper, transcription, réponse orale. Micro coupé en compétitive. |
| `phospho_voice.py` | dialogue serveur ↔ worker vocal, routes `/api/voice/...` |
| `phospho_wake.py`, `train_wakeword.py` | mot de réveil (`models/phospho_wake.npz`) |
| `phospho_conversation.py` | tous les échanges gardés dans `phospho_conversation.jsonl`, rotation numérotée, jamais effacés |
| `phospho_reponses.py` + `phospho_reponses.toml` | réponses sans IA (minuteur, heure, commandes) |
| `phospho_angles.py`, `phospho_humeur.py`, `phospho_gouts.py`, `phospho_souvenirs.py` | variété des phrases, humeur du jour, goûts musicaux (artiste du mois), « ce jour-là » |
| `phospho_memory.py` | texte de sa bulle (`state(read_music)`) |
| `phospho_chambre.py` | données de la chambre : disques, trophée, cadre, aquarium, capsule d'il y a un mois, avis de recherche |
| `phospho_solo.py`, `phospho_mirror.py`, `phospho_kit/` | Phospho sur le boîtier (copie de la page, ou animé en Python quand la page dort) |
| `phospho_desktop.py`, `phospho_bulle.py` | Phospho sur le bureau Windows |
| `phospho_text.py`, `phospho_culture.txt` | nettoyage du texte, culture de Phospho |

Personnalité, choix de Hedi :
- il prononce « Hedi » comme « édi » ;
- ses tics sont voulus : finir souvent par une question, dire souvent « Hedi ». Ne pas les retirer ;
- sa culture et ses goûts politiques sont proches de ceux de Hedi (gauche radicale) ;
- il doit comprendre le français et l'anglais.

### 5.6 Serveur et dashboard
- `control_server.py` : routes dans `do_GET` / `do_POST` (chaîne de `elif p == "/api/..."`). SSE : `_sse_broadcast(type, data)` sur `/api/events`.
  Routes principales : `/api/status`, `/api/events`, `/api/lyrics/state`, `/api/cascade/...`, `/api/led/color`, `/api/ambience`, `/api/pc`, `/api/valorant`, `/api/valorant/screen`, `/api/valorant/recap/`, `/api/valorant/conseil`, `/api/wrapped`, `/api/translation`, `/api/voice/...`, `/api/phospho/llm|humeur|chambre|kit|companion`, `/api/ia/status`, `/api/align/...`.
- `pc_health.py` : CPU, RAM, GPU (nvidia-smi), disques, réseau. Journal `pc_health_log.jsonl`.
- `windows_hotkeys.py`, `windows_input.py` : raccourcis globaux, activité clavier / souris.

### 5.7 `phosphor_ui.html` : où chercher
Ne jamais lire en entier. Chercher ces repères (les commentaires `── ... ──`) :

| Repère à chercher | Contenu |
|---|---|
| `Mode Valorant : thème rouge` | début du CSS Valorant |
| `// ── State` | état JS global du dashboard |
| `// ── API Communication` | appels au serveur, SSE |
| `// ── Keyboard Shortcuts` | touches F et ↑/↓ |
| `// ── Valorant (client local + HenrikDev)` | début du JS Valorant (récap, Stats, sélection, en partie, alertes) |
| `Wrapped (touche W) et Paroles seules (touche P)` | Wrapped, paroles seules, touche T |
| `Phospho, le bonhomme écran` | Phospho : dessin SVG (`<div id="bonhomme"`), poses, humeurs, danse, glisser-déposer |
| `Karaoké (paroles seules P` | karaoké plein écran |
| `La chambre de Phospho (touche R)` | chambre 3D (déco, pixel art du mur du fond, aquarium, inventaire I) |

API JS de Phospho : `window.phospho.react(face, pose, ms)`, `window.phospho.dire(texte, ms)`. Chambre : `window.chambre.show() / hide()`.

Style : système Phosphor (néon, polices Oxanium + JetBrains Mono). Vert en mode classique, rouge en mode Valorant. Ne pas inventer de nouvelles couleurs ou polices.

---

## 6. Touches

- Globales : Ctrl+Maj+←/→ (mode), Ctrl+Maj+↑/↓ (style), Ctrl+Alt+V (simule Valorant), Ctrl+Alt+F1 à F6 (ambiances).
- Dashboard : W Wrapped, P paroles seules, T traduction, R chambre (I inventaire), F visu forcée, ↑/↓ luminosité, B cacher Phospho (Maj+B son), V Valorant / classique, S Stats, A saison, C compétition, L paroles en Valorant, M petites phrases, Échap fermer.
- Lettres déjà prises : A B C F I L M P R S T V W. Vérifier avant d'en attribuer une nouvelle.

---

## 7. Ports et services externes

| Port / service | Usage |
|---|---|
| 7420 | `control_server.py` |
| 7422 | verrou du watchdog |
| 11434 | Ollama (secours de Phospho) |
| 8085 | LibreHardwareMonitor (température CPU, optionnel) |
| OpenRGB SDK | LED fans et boîtier |
| API Anthropic | cerveau de Phospho (texte seulement, jamais le son) |
| HenrikDev | stats Valorant (clé dans `valorant_config.json`) |
| lrclib.net, YouTube | paroles |

---

## 8. Données (hors git, ne pas supprimer)

`listening_history.jsonl`, `valorant_history.json`, `valorant_recaps.json`, `valorant_cache.json`, `valorant_screen_rounds.json`, `coaching/`, `phospho_*.json`, `phospho_*_log.jsonl`, `phospho_conversation.jsonl`, `pc_health_log.jsonl`, `alerts_log.jsonl`, `lyrics_cache.db`, `bpm_memory.json`, `models/`, `.phospho-ia/`.
Les journaux tournent en `.1` : garder ce principe (Hedi veut tout garder, il a de la place).

---

## 9. Docs détaillées

| Doc | Sujet |
|---|---|
| `README.md` | installation, lancement, vue d'ensemble |
| `VALORANT.md` | tout Valorant (sources, écrans, récap, Stats, santé du PC) |
| `VALORANT_ECRAN_DESIGN.md` | ce que la lecture du HUD peut afficher |
| `WRAPPED.md` | Wrapped, paroles seules, karaoké, calibreur |
| `MUSIC_SYNC.md` | synchro LED / musique |
| `PLAN_PHOSPHO_IA.md` | karaoké aligné, phrases écrites, voix |
| `PLAN_PHOSPHO_VIVANT.md` | bouche, angles, humeur, souvenirs, goûts |
| `PLAN_PHOSPHO_CHAMBRE_DESIGN.md` | design de la chambre |
| `REFONTE_UNE_PAGE.md` | refonte du dashboard en une page |

---

## 10. Ce que Hedi attend des nouvelles idées

- Être **surpris** d'abord (Phospho ou la chambre font des choses qu'il n'a pas prévues), puis que ça ait **du sens**.
- Des choses qui donnent envie au quotidien. Les petites idées décoratives, les corrections « évidentes » et ce qui tourne autour de son média ST ne l'intéressent pas.
- Gardé pour plus tard : la « fenêtre de réponse » (Phospho écoute quelques secondes après sa réponse, sans mot de réveil), le blind test, la carte du monde des artistes.
- Choisi pour être construit (6 décembre) : le briefing du matin, Phospho qui demande l'artiste du mois, le générique de fin de journée sur le dashboard, un tableau à palettes de gare pour le morceau en cours dans la chambre (à la place du tableau), et la « chanson oubliée » qu'il ressort.
