# CLAUDE.md : Box Screen

À lire en premier. Ce fichier sert à ne pas relire tout le projet à chaque session.
Le détail utilisateur est dans `README.md`. Les docs par sujet sont listées en bas.

---

## 1. Le projet en 5 lignes

- Box Screen fait réagir le PC de Hedi à la musique, à Valorant et à l'état de la machine.
- Trois sorties : l'écran USB du boîtier (Trofeo Vision 9.16, 1920 × 462), les LED (OpenRGB + clavier G915 via G Hub), le dashboard web Phosphor (http://127.0.0.1:7420).
- Phospho est la mascotte du dashboard (bonhomme avec un écran pour tête). Il parle (voix Piper), écoute (mot de réveil « Phospho »), pense avec Claude (Ollama en secours).
- Windows uniquement, Python 3, pas de framework : `http.server` maison + une seule page HTML, assemblée à chaque demande à partir du dossier `ui/` (voir 5.7).
- Gros fichiers : `valorant_source.py` (~200 Ko), `lyrics_source.py` (~160 Ko), `phospho_llm.py` (~95 Ko), `control_server.py` (~80 Ko). Ne jamais les lire en entier : chercher (grep) puis lire la zone.
- La page du dashboard est le dossier `ui/` (108 morceaux, 36 Ko au plus hors polices, découpés le 9 décembre, voir `PLAN_REFACTOR.md`). Lire `ui/page.html` d'abord : c'est la carte. `phosphor_ui.html` n'existe plus.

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

1. **Sauvegarde avant modif** : copier le fichier en `nom.before-<sujet>.py` (ou `.html`, `.toml`, `.css`, `.js`) avant de le changer. Pour un morceau de la page : à côté de lui, `ui/labo/mobilier.before-<sujet>.js`. Ces copies sont ignorées par git. Ne pas les lire : seule la version sans `.before` compte.
2. **Vérifier l'intégrité après écriture.** Les écritures croisées Windows / VM ont déjà tronqué des fichiers ou ajouté des octets nuls à la fin. Après chaque écriture :
   - pas d'octet `\x00` dans le fichier ;
   - `python -m py_compile` sur les `.py` ;
   - la fin du fichier est la bonne (dernières fonctions présentes). `py_compile` seul ne suffit pas : un fichier coupé sur une fin de ligne compile.
   - pour la page : `python3 ui_assemble.py --verifie && node ui_assemble.cjs --verifie` (fichiers sains, page entière, chaque `<script>` valide).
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
              └─ align_worker.py   karaoké aligné (demucs + stable-ts), et les extraits de 15 s (extraits.py)
```

- `launcher_console.py` : mise en forme de la console (bannières `launcher_banner*.txt`). Cadre IPHONE : adresse de la page /phospho, certificat, écrans qui regardent (lignes `[IPHONE]`, `[IPHONE CERT]`, `[IPHONE VU]`).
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
| `smtc.py` | morceau en cours lu dans Windows, un seul fil partagé. Les autres modules lisent sa dernière valeur. Une session d'artiste « Box Screen » (les clips du Zapping) est ignorée. |
| `youtube_sync/` | extension Chrome : envoie titre et position YouTube au serveur (prioritaire sur SMTC). Reçoit aussi les ordres de Phospho DJ, et `pause` / `reprise` pendant les extraits (version 1.2 : la recharger dans Chrome après un changement). |
| `lyrics_source.py` | paroles : lrclib d'abord, sous-titres YouTube (yt-dlp + `cookies.txt`) seulement si pas de synchro. Cache SQLite `lyrics_cache.db`. Backoff quota YouTube. |
| `lyrics_special_cases.py`, `lyrics_manager.py` | cas particuliers, gestion du cache |
| `karaoke.py` / `karaoke_align.py` / `align_worker.py` | heure de chaque mot (estimée, ou alignée par stable-ts) |
| `lyrics_calibrator.py` | corrige le décalage en écoutant la voix (`lyrics_calibration.json`) |
| `lyrics_translate.py` | traduction hors ligne vers l'anglais (Argos, ctranslate2) |
| `bpm_source.py`, `rhythm_dsp.py`, `audio_viz_source.py` | capture loopback (PyAudioWPatch), coups kick / snare / hi-hat, spectre. `bpm_memory.json` |
| `music_ambience.py`, `music_playback.py` | ambiance du dashboard, état lecture. `music_playback.music_on()` : une musique joue-t-elle (True / False, None si on ne sait pas), envoyé au dashboard dans `/api/status` (`music_on`) |
| `wrapped.py`, `wrapped_panel.py` | historique d'écoute (`listening_history.jsonl`, une écoute = 30 s du même morceau) et Wrapped |
| `extraits.py` | extraits de 15 s pour le blind test, le classement et la radio (`PLAN_SANS_TOKENS.md`, idée 0). Le **début** du morceau (choix de Hedi), silence du départ sauté, même volume pour tous (`loudnorm`), dans la version YouTube qu'il a écoutée. Morceaux voulus : top 10 de la semaine, 60 plus écoutés, 20 oubliés (beaucoup écoutés, plus depuis 60 jours). Fabriqués par `align_worker.py` (atelier IA), avant le karaoké, même quand Hedi utilise le PC (il ne veut pas attendre), jamais en partie ; même bail de 30 s que le karaoké. Rangés dans `extraits/<numéro>.ogg` (numéro au hasard : le nom ne dit jamais le titre) avec `extraits/index.json` (clé `wrapped` « artiste\|titre »). Échec pas retenté avant 7 jours. `numero(cle)` donne l'extrait d'un morceau. Pause et reprise de YouTube : `pause_youtube()`, `reprise_youtube()` (seulement si c'est nous qui l'avons arrêté). Test : `python3 -m unittest test_extraits` |
| `blindtest.py` + `phospho_blindtest.toml` | blind test (touche Q, ou « Phospho, blind test » : action `blindtest` de `phospho_reponses`, puis `phospho_memory.show("blindtest")`). 10 extraits : jusqu'à 3 ratés d'avant (un raté revient jusqu'à ce que Hedi trouve le titre, plus souvent s'il est récent), 3 oubliés, le reste au hasard. Artiste 1 point, titre 2, +1 en moins de 5 s. Réponse tapée, ou dite : pendant une manche, `phospho_voice` envoie ce qu'il entend à `blindtest.entendu()` (faux : il se tait) et réécoute tout seul jusqu'à la fin de la manche, sans le mot « Phospho ». Un micro ouvert par le jeu (`listen(blindtest=True)`) ne part jamais chez Claude ni vers « J'ai rien entendu », même si la manche finit pendant qu'il écoute ; les phrases que Whisper invente sur la musique (« Merci à tous », « C'est parti », « Sous-titrage ») sont ignorées (`SUITE_GHOSTS` de `phospho_voice`). Les lettres répétées comptent pour une (« amen » = « AAAHH MEN! »). Reconnaissance tolérante (`correspond` : fautes de la voix, espaces ; un nom de moins de 4 lettres doit être dit tel quel). La page ne reçoit jamais un titre avant la fin de la manche. Phrases sans IA dans le `.toml` (relu s'il change). Données `blindtest.json` (parties, record, ratés). Le carnet est le buzzer de la chambre (`carnet()`, via `phospho_chambre.snapshot`). Test : `python3 -m unittest test_blindtest` |
| `phospho_classement.py` + `phospho_classement.toml` | le classement du dimanche soir : ton top 10 de la semaine en émission, du 10 au 1. Le dimanche à partir de 19 h, la semaine qui se finit ; sinon la dernière semaine finie. Mouvements (monte, descend, stable, nouvelle entrée, retour), numéro 1 qui tient (« pour la deuxième semaine ») ou détrôné. Phrases sans IA dans le `.toml`, dites par Piper (`phospho_voice.announce`, une par une à la demande de la page). Proposé une fois le dimanche après 19 h quand rien ne joue (`a_proposer`, appelé par `phospho_memory.autonomous` : bulle, puis clic sur Phospho ou « Phospho, vas-y »). « Phospho, le classement » marche toute la semaine. Proposé et jamais regardé : Phospho le fait remarquer une fois. À la fin, le numéro 1 devient un disque d'or dans la chambre (`vu()`, `disques_or()`). Données `phospho_classement.json`. Test : `python3 -m unittest test_phospho_classement` |

### 5.3 LED
| Fichier | Rôle |
|---|---|
| `led_fans.py` | contrôleur principal. Effets courts commandés par le dashboard : `effet("place")` (flash blanc) et `effet("or")` (or qui scintille 7 s), pour le classement du dimanche. Indices : fans 0-14, boîtier 15-49, 50-119 ignorés. Clavier = appareil séparé. Modes : static, wave, beat, beat_pulse, beat_pulse_dual, spin_bpm, sync_fans. Flammes sur les fans après une série de victoires. |
| `led_wave.py` | serveur OpenRGB, attente de la carte mère, reconnexion |
| `ghub_keyboard.py` | couleurs du G915 envoyées à G Hub (SDK LED) |
| `led_config.json`, `led_map.json`, `led_colors.py`, `map_leds.py` | réglages, carte des LED, couleurs nommées |

### 5.4 Valorant
| Fichier | Rôle |
|---|---|
| `valorant_source.py` | état live (lockfile du client Riot, API locale) + HenrikDev (rang, RR, matchs). Historique local, récaps, note de perf sur 1000. |
| `valo_hud.py`, `valo_capture.py` | lecture du HUD par capture d'écran, 2 fois par seconde (dxcam / mss). Valeur illisible = `null`. Sorts : cases dans l'ordre du jeu (sort 1, sort 2, signature, ulti), nommées Q E C X dans le code quelles que soient les touches de Hedi ; `charges` = segments verts sous chaque case. |
| `valorant_calibrate.py` | calibrage des zones du HUD |
| `valorant_fake.py` | fausse partie compétitive (Ctrl+Alt+G) : image figée du dernier match classé terminé (récap), tout au maximum (vie, crédits, ultimes, sorts et charges), sans chrono. `valorant_source.toggle_fake()` l'écrit dans `live` et `screen` ; rien n'est enregistré (récap, alertes, humeur). |
| `verify_alerts.py` | vérifie les alertes de manche (`alerts_log.jsonl`) |
| `zapping.py` | Zapping (touche Z) : Hedi fait Alt+F10 (Instant Replay NVIDIA) après une belle action ; le module retrouve le clip dans `Videos\NVIDIA\` (tous les sous-dossiers), lit son heure de fin (nom du fichier) et sa durée (boîte mvhd du mp4), le relie au match et aux manches par `valorant_screen_log.jsonl`, puis lui donne un titre avec le récap (`valorant_recaps.json` : mes kills, mes clutchs) : « Clutch 1v2 · 3 kills ». Sans récap : « attente », récap demandé à `valorant_source.recap_for` 5 min après la fin du match. Hors Valorant : « hors_jeu », pas montré. Les clips ne sont jamais déplacés ni effacés. Mémoire `zapping.json` (clé `dossier` pour changer de dossier). Essai : `python3 zapping.py`. Test : `python3 -m unittest test_zapping` |
| `coach_fiches.py` | fiches de coaching dans `coaching/<date>_session-N/` : `_session.md` + un `.md` par match. Sans IA ni réseau. Section « Mes sorts » : sorts prêts (avec charges), lancés, à la pose et à ma mort, lus dans `valorant_screen_log.jsonl` (lecture de l'écran, Riot ne donne pas ces moments). Noms des sorts par agent : `KITS`. Hedi vient ensuite sur Claude desktop pour un coaching à froid à partir de ces fiches. |
| `valorant_maps.py` | Deathmap (touche D) : plans des maps lus une fois sur valorant-api.com (`valorant_maps.json`, `maps_icons/`), position du jeu → position sur le plan, zone la plus proche (« A Main »), données de l'écran (`build`), bilan `coaching/_deathmap.md` (`report_md`). Les positions des morts sont dans l'historique (`detail.deaths`, écrit par `valorant_source.detail_from_v4`). Pool : `map_pool` dans `valorant_config.json`, sinon `POOL_DEFAULT`. |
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
| `phospho_vie.py` | sa vie quand Hedi n'est pas là (6 h d'absence) : journal, puis un livre, une affiche ou un fanzine, et un post-it. Écrit par son cerveau, révélé au retour de Hedi. |
| `phospho_theremine.py` | son thérémine : une leçon par nuit en secret (notée au retour de Hedi), le spectacle du matin, le cahier de leçons. Sans IA. Le programme des leçons et les notes sont dans le fichier (`PROGRAMME`). Essai : `python3 phospho_theremine.py --lecon`. |
| `phospho_dressing.py` | son dressing : la garde-robe (16 tenues dans `CATALOGUE` : 6 de base dont la fourrure panthère, le costume trois pièces et la salopette demandés par Hedi ; 4 qui arrivent avec le temps : pull de Noël en décembre, sweat de l'artiste du mois, maillot après 3 victoires le même jour, couronne après une montée de rang ; 6 qu'il coud la nuit en secret, programme `COUTURE` de 18 nuits, les premières ratées). Chaque matin (sa journée commence à 6 h) il choisit sa tenue selon humeur, jour, mois, matchs ; pyjama tout seul de 23 h à 6 h. Hedi peut imposer une tenue jusqu'au lendemain matin (`imposer`). En bas (`BAS`, `bas_du_jour`, `imposer_bas`) : le pantalon ou un des trois kilts (tartan noir à lignes vertes, rouges, ou les deux) ; il met un kilt à peu près un jour sur trois (`KILT_JOURS`), jamais avec le pyjama ni la salopette ; Hedi change avec K dans le dressing. Les tenues à venir et la couture en cours ne sont jamais nommées dans `view()` (surprise). Une nuit de couture au retour de Hedi (`phospho_vie.observe` → `nuit`). Sans IA. Fichier `phospho_dressing.json`. Essai : `python3 phospho_dressing.py --nuit`. Test : `python3 -m unittest test_phospho_dressing`. Détail : `PLAN_PHOSPHO_DRESSING.md` |
| `phospho_solo.py`, `phospho_mirror.py`, `phospho_kit/` | Phospho sur le boîtier (copie de la page, ou animé en Python quand la page dort) |
| `phospho_desktop.py`, `phospho_bulle.py` | Phospho sur le bureau Windows |
| `phospho_text.py`, `phospho_culture.txt` | nettoyage du texte, culture de Phospho |
| `phospho_page.py` + `phospho_page.html` | page `/phospho` : Phospho seul en plein écran, faite pour le téléphone (http://<adresse du PC>:7420/phospho). Bouton « Ses trucs » : humeur, musique, nuits, thérémine, chambre, journée. Elle ne fait que lire (aucun envoi). Le dessin vient du dashboard : `exportKit` envoie aussi `phospho_kit/normal.svg` et `valo.svg` (tous les visages dedans), sinon la page prend les PNG du kit. Polices reprises du dashboard. En direct, c'est le vrai Phospho du dashboard : la copie vers le boîtier (`mirror()` dans la page) envoie aussi le dessin entier une fois puis seulement ce qui bouge à POST `/api/phospho/live` (surtout quand une page /phospho écoute), la page le reçoit en flux par GET `/api/phospho/live`. Dashboard caché ou fermé : la page anime Phospho elle-même. Bouton ☀ : garde l'écran allumé (wakeLock), seulement en https. Mode vitre, pour la vitre du prompteur Elgato (vu par Windows comme un écran) : `/phospho?vitre=1` donne un fond noir pur, Phospho seul, sans bouton ni bulle, en plus clair (filtre `#vitre-clair`, seulement dans ce mode) ; `?vitre=2` ou `3` : encore plus clair ; `&taille=70` : sa hauteur en % de l'écran (85 sans rien dire, de 40 à 100). Réglages dans `vitre()` (page). Sans `?vitre`, rien ne change. Tests : `python3 -m unittest test_phospho_page`, `node --test test_phospho_page.cjs` |
| `phospho_https.py` | le même serveur en https sur le port 7443, pour la page /phospho sur l'iPhone. Autorité locale dans `https/` (hors git, `ca.key` secret), certificat du serveur refait si l'adresse du PC change. L'iPhone installe une fois http://<adresse du PC>:7420/phospho/certificat. Il faut `cryptography`. Test : `python3 -m unittest test_phospho_https` |

Personnalité, choix de Hedi :
- il prononce « Hedi » comme « édi » ;
- ses tics sont voulus : finir souvent par une question, dire souvent « Hedi ». Ne pas les retirer ;
- sa culture et ses goûts politiques sont proches de ceux de Hedi (gauche radicale) ;
- il doit comprendre le français et l'anglais.

### 5.6 Serveur et dashboard
- `control_server.py` : sert `/` avec `ui_assemble.page()` (la page recollée, gardée en mémoire tant qu'aucun fichier de `ui/` ne change). Routes dans `do_GET` / `do_POST` (chaîne de `elif p == "/api/..."`). SSE : `_sse_broadcast(type, data)` sur `/api/events`.
  Routes principales : `/api/status`, `/api/events`, `/api/lyrics/state`, `/api/cascade/...`, `/api/led/color`, `/api/ambience`, `/api/pc`, `/api/valorant`, `/api/valorant/screen`, `/api/valorant/recap/`, `/api/valorant/conseil`, `/api/valorant/deathmap`, `/maps/<map>.png`, `/api/zapping` (`?force=1`), `/zapping/<n>.mp4` (Range), `/api/wrapped`, `/api/translation`, `/api/voice/...`, `/api/phospho/llm|humeur|chambre|kit|companion|theremine|dressing`, `/api/ia/status`, `/api/align/...`, `/api/extraits/job|heartbeat|result` (atelier IA), `/api/extraits/status`, `/api/extraits/youtube` (pause / reprise), `/extraits/<numéro>.ogg`, `/api/blindtest/nouvelle|manche|reponse|fin|terminer|abandon` (POST), `/api/blindtest/etat|carnet` (GET), `/api/classement/emission` (GET), `/api/classement/dire`, `/vu`, `/led` (POST), `/phospho` (page téléphone), `/phospho/kit/<tenue>.svg`, `/phospho/certificat`, `/api/phospho/live`, `/jeu`.
- `pc_health.py` : CPU, RAM, GPU (nvidia-smi), disques, réseau. Journal `pc_health_log.jsonl`.
- `windows_hotkeys.py`, `windows_input.py` : raccourcis globaux, activité clavier / souris.

### 5.7 La page du dashboard : le dossier `ui/`
La page est coupée en morceaux. `ui_assemble.py` les recolle à chaque demande de `/` : le navigateur reçoit une seule page, comme avant (vérifié à l'octet près le 9 décembre). Les tests Node la lisent avec `require('./ui_assemble.cjs').page()`.

- `ui/page.html` : le squelette. Balises, commentaires de bloc, et une ligne par morceau : `/*@inclure ui/labo/mobilier.js*/` (style ou script) ou `<!--@inclure ui/chambre/chambre.html-->` (HTML).
- Les dossiers : `tableau/` (le dashboard classique), `valorant/`, `deathmap/`, `wrapped/`, `phospho/`, `paroles/` (karaoké, calibreur, traduction, décalage), `dressing/`, `labo/`, `chambre/`, `autres/` (générique, veille).
- `ui/tableau/polices.css` : les deux polices en base64 (61 Ko, deux lignes). Ne jamais le lire. `phospho_page.py` y prend les polices de la page /phospho.

Règles de travail sur la page :

1. **Lire `ui/page.html` d'abord**, puis seulement le morceau utile.
2. **Fermetures.** Valorant (`valorant/coeur.js` à `valorant/sante_pc.js`), Phospho (`phospho/visages.js` à `phospho/kit.js`), le labo (`labo/piece.js` à `labo/commandes.js`) et la chambre (`chambre/decor.js` à `chambre/ouverture.js`) sont chacun **une seule fermeture** `(function () { ... })();`, coupée en plusieurs fichiers. Un morceau partage les variables des autres morceaux de sa fermeture : il ne tourne pas seul, `node --check` sur lui ne veut rien dire. La ville de la chambre est même une seule fonction, `villePixels`, de `chambre/ville_calcul.js` à `chambre/ville_rue.js`. Le script du tableau (`tableau/etat.js` à `tableau/sante_pc.js`) n'est pas une fermeture : ses variables sont globales.
3. **L'ordre des lignes `@inclure` compte.** Les morceaux d'une fermeture se suivent. L'ordre des blocs décide quel écran prend les touches en premier (Deathmap avant Wrapped, labo avant chambre). Ne pas déplacer une ligne sans raison.
4. **Nouveau bloc** : un nouveau fichier dans le bon dossier et sa ligne `@inclure` dans `ui/page.html`. `--verifie` signale un fichier de `ui/` cité nulle part.
5. **Erreur du navigateur** : elle donne une ligne de la page entière. `python3 ui_assemble.py --ou 8123` répond le morceau et la ligne dedans.
6. **Un morceau qui dépasse 40 Ko se coupe en deux**, entre deux instructions, sur un repère `// ── ... ──`. Couper ne change pas la page : `python3 ui_assemble.py --compare <copie>` le prouve.
7. Les morceaux sont en CRLF, comme l'ancienne page : garder leurs fins de ligne. Il n'y a pas de route `/ui/...` : ne pas les charger par `<script src>`.

Où chercher (les repères `── ... ──` sont toujours dans les morceaux) :

| Où | Contenu |
|---|---|
| `valorant/theme_rouge.css` et les autres `valorant/*.css` | début du CSS Valorant |
| `tableau/etat.js` | état JS global du dashboard |
| `tableau/api.js`, `tableau/sse.js` | appels au serveur ; SSE (`connectSSE`) |
| `tableau/clavier.js` | touches F et ↑/↓ |
| `tableau/valorant_apercu.js` ; `valorant/*.js` | état Valorant du tableau ; puis le JS Valorant : `recap*.js`, `stats.js`, `courbe_rang.js`, `selection.js`, `en_partie.js`, `hud.js`, alertes (`alertes_moteur.js`, `alertes_catalogue.js` = `Q`, `alertes_declencheurs.js`, `alertes_direct.js`) |
| `zapping/` | écran Zapping (touche Z) : la liste des clips par jour, la vidéo, lecture à la suite du plus récent au plus ancien, YouTube en pause (`window.extraits`). Étiquette `mediaSession` « Box Screen » pour que `smtc.py` ignore la vidéo. Placé avant la Deathmap. `window.zapping.show() / hide() / toggle()`. Test : `node --test test_phosphor_zapping.cjs` |
| `deathmap/` | écran Deathmap : un bloc à part (style, HTML, script), placé juste avant Wrapped pour que ses touches passent en premier. Il gère aussi l'ouverture automatique au chargement d'un match et le panneau 07 « Où je meurs » de l'écran En partie (`#vi-p-dm`, classe `dm` sur `.vi-board`) |
| `wrapped/` | Wrapped, paroles seules, touche T |
| `phospho/` | Phospho : dessin SVG (`<div id="bonhomme"`), poses, humeurs, danse, glisser-déposer |
| `phospho/theremine.js` | le son du thérémine (Web Audio) et le déroulé du spectacle : annonce, morceau, salut |
| `paroles/karaoke.html` | karaoké plein écran |
| `labo/` | le labo : une deuxième pièce, copie de la coquille de la chambre (murs, sol, plafond, quadrillage, plinthes, rubans de LED qui battent avec les basses). 3 fois plus long que la chambre (`--len` : 3600 px), avec un voile qui assombrit le fond (`.lb-fog`). Éclairage, touche E ou bouton E : le thème du dashboard, ou le labo blanc à lumière bleue (classe `lb-blanc` sur `#labo`, choix gardé dans localStorage `labo-blanc`, `window.labo.setBlanc(true)`). Le bleu `#2b8cff` et les blancs sont réservés au labo. Cabines de création : 8 le long de chaque mur de côté (`rangees()` : `PAR_MUR`, `PREMIERE`, `ECART`), chacune à une étape différente. Une cabine est un tube sur son socle avec un Phospho en cours de création dedans (construit des pieds vers la tête en 48 s, fini 12 s, puis ça recommence). Celles du fond sont estompées comme les murs (`brume(z)`, `voiler()`). Deux styles pour toute la pièce, touche X ou bouton X (classe `lb-pixels` sur `#labo`, choix gardé dans localStorage `labo-pixels`, `window.labo.setPixels(true)`). Style normal : la pièce en 3D et des cabines lisses (`cabineLisse(n)` : deux SVG fixes et une toile, sur un plan debout `.lb-cab`), avec une photo du vrai dessin de Phospho (`photoPhospho()`). La photo fige la page environ un dixième de seconde : elle est prise au calme, labo fermé (`photoAuCalme()` : après le chargement, puis à chaque changement de thème), jamais pendant l'ouverture, sinon Phospho se fige et saute. Le labo blanc ne reprend pas de photo : `developper()` tourne la teinte de celle qu'on a. Style pixels : tout le labo sur une seule image de 306 lignes (`#lb-px`), agrandie sans lissage ; le quadrillage y est **fixe** (demande de Hedi) : la pièce est calculée une fois par taille de fenêtre (`fondPixels()`), peinte par niveau de lumière (`peindrePixels()`, palette de `couleursPixels()`), puis les cabines en pixels sont posées dessus (repère `// ── Cabine de création : fonctions de calcul`, 64 x 275 cases, 13 teintes : `cabine(p, t)`, `teintes()`, réduites par `reduire()`). Le dessin tourne 8 fois par seconde, seulement labo ouvert (`drawCabines()`). Fonctions de calcul : `window.labo.cabine`. Mobilier (`labo/mobilier.js`, repère `// ── Mobilier (7 décembre)`, choisi par Hedi) : console et porte de sas au fond, tuyaux, chemins de câbles, bouches d'aération et rail au plafond avec un bras qui va de cabine en cabine (`bras(t)`), table de montage (centrée, assez loin), tableau transparent (à mi-chemin, à droite), chariot, bandes de sécurité et câbles au sol, un pupitre par cabine, bouteilles de gaz et arrêts d'urgence entre les cabines, établi au premier plan (à 70 % de son dessin, réglage `echelle` dans `mobilier()`). Non retenus : tapis roulant, portant de sweats, étagère de têtes. **Un meuble se dessine une seule fois**, en formes simples avec des teintes nommées (`MEUBLES`, outil `formes()`) : le style normal en fait un SVG (`meubleSVG()`, classes `lt-` et `ls-`), le style pixels le trame à sa taille (`tramer()`). Les places sont dans `mobilier()`. Ce qui est à plat au plafond et au sol est décrit par `plafond()` et `sol()` (style pixels) et par les classes `.lb-dc` (style normal) : garder les deux d'accord. Fonctions de calcul : `window.labo.mobilier`. **Clignotement, style normal** (invisible dans un navigateur de test sans carte graphique) : sur la carte graphique de Hedi, chaque modification du dessin d'une cabine la faisait disparaître un instant. Règle : une fois posé, le dessin d'une cabine ou d'un meuble ne change plus jamais (ni attribut, ni texte, ni classe). Tout ce qui bouge dans une cabine (Phospho, ligne de balayage, cadran, voyants) est tracé sur une petite toile `.lb-cv` par `majLisse()`, glissée entre deux SVG fixes. Ce qui se déplace (bras, bulles, lumières) ne passe que par `transform` et `opacity`. Pas de filtre CSS non plus (`filter: brightness`, `drop-shadow`, `hue-rotate`). Phospho (le vrai, en bas à droite) passe au-dessus du labo dès l'ouverture, avec la classe `labo-ici` posée tout de suite sur `body` ; `labo-open`, qui cache le dashboard, n'arrive qu'après l'allumage de l'écran (sinon Phospho disparaissait un instant au début). Le voile du fond passe par les couleurs : couleurs de base `--b-*` sur `#labo`, couleurs voilées `--c-*` recalculées sur chaque `.lb-cab` et `.lb-mb` avec `--kp` (posé par `voiles()`). Mémoire graphique (réglé le 8 décembre) : chaque mur, chaque cabine, chaque meuble est une image gardée par la carte graphique, et Chrome s'arrête à 512 Mo. Le style normal en demandait 461 Mo en 1080p et plus de 512 en 1440p : tout était redessiné sans arrêt et Phospho ne s'affichait presque plus. Les faces de la pièce sont donc dessinées à moitié taille puis regrossies (`zoom:var(--zf)` + `scale`, mur du fond encore 2 fois plus petit ; `--zf` passe à .25 sur un écran 4K, `tailleFaces()`), les cabines et les meubles du fond à leur taille à l'écran (`echelleDessin(z)`). Résultat : 183 Mo en 1080p, 254 Mo en 1440p (la chambre : 230 et 286). Avec `zoom`, les longueurs écrites dans l'élément sont réduites d'elles-mêmes ; seuls les % et le recul (`translateZ`) de l'élément réduit sont à écrire divisés. Avant d'ajouter de grands éléments au style normal : rester sous la mémoire de la chambre. Ne pas retirer ces `zoom`. Un bloc à part (style, HTML, script), classes `lb-`, rien de partagé avec la chambre. Placé juste avant la chambre pour que ses touches passent en premier. Une seule pièce à la fois : ouvrir le labo ferme la chambre, R dans le labo passe dans la chambre. Le raccourci global vient de `launcher.py` (`_toggle_labo`, évènement SSE `labo_toggle`) ; sans le launcher, la page écoute Ctrl+Alt+L elle-même. Test : `node --test test_phosphor_labo.cjs` |
| `chambre/` | chambre 3D (déco, pixel art du mur du fond, aquarium, inventaire I). La ville du mur est dessinée par `drawArt()` (`chambre/murs.js`), à partir de `villePixels` (`chambre/ville_*.js`) : 4 plans de 384 x 216 pixels (le double d'avant), 3 moments (jour, couchant, nuit), utopie en vert et dystopie en rouge. Les petits objets ajoutés le 7 décembre sont sous le repère `// ── Détails (7 décembre)` (enceintes, bac à disques, banc, pouf, bûches, guirlande, peluche...). `drawDetails()` pose la classe `ch-music` sur la chambre quand un morceau joue : le disque tourne, les haut-parleurs s'allument. Tableau de gare au-dessus de la cheminée (`chambre/gare.js`) : 4 rangées de 20 cases (`FCOLS`, `FROWS`, et la grille de `.ch-flap` dans le style, à changer ensemble), 2 rangées pour le titre et 2 pour l'artiste. Test : `node --test test_phosphor_gare.cjs`. Buzzer du blind test sur l'étagère, à droite du trophée (`#ch-buzzer`, clic : le carnet des 10 dernières parties dans le lecteur `#ch-read`). Mur de disques d'or au-dessus du lit, sur le mur de gauche (`#ch-or`, un par numéro 1 du classement du dimanche). |
| `chambre/decor.js` (repère `Thérémine de Phospho, sur le tapis`) | le thérémine et le pupitre dans la chambre (clic : rejouer, lire le cahier) |
| `phospho/tenues.js` + `phospho/tenues_pose.js` (la suite : motifs, pose des pièces, `habiller`, aperçus, tenue du jour) | les 16 tenues de Phospho (garde-robe toute noire, touches de la couleur du thème `--bx-s` : vert, rouge en Valorant ; demande de Hedi), dessinées une fois dans son SVG (`TENUES`, mêmes identifiants que `phospho_dressing.py`, vérifié par les tests). Une tenue = des couleurs posées sur le `<svg>` (`--bx-l/m/d`, pantalon `--bx-p1..3`, `--bx-c1..2`) et des pièces `<g data-tenue="id" display="none">` : `dos` (premier enfant de `#bxm-body`), `torse` (juste avant `#bxm-tback` : la vue de dos le recouvre pendant le tour), `tete` (fin de `#bxm-head`), manches et poignets (copies des bras). Le bas : `KILTS` (tartans `bxm-tt-*`, couleurs fixes), le kilt est le premier enfant de `#bxm-upper` (il suit les hanches ; `data-bas`), avec sa physique (`kiltPhysique` dans `tenues_pose.js` : la jupe en pendule amorti qui traîne derrière les hanches, s'évase quand il écarte ou lève les jambes, se soulève au saut, raccourcit assis ; le sporran a son propre pendule ; de dos, le tablier et le sporran disparaissent ; elle ne touche qu'aux `transform` de `.kilt-swing` et `.kilt-sporran`), les bas de kilt sur chaque tibia. `habiller(svg, id, artiste, bas)` sert au vrai Phospho, au kit du boîtier (`kit.js`) et aux aperçus (`apercu(id, 'phospho'|'cintre')`, une image : aucun conflit d'identifiants). En partie de Valorant (PREGAME, INGAME, lu dans `valState`) : sa tenue rouge de match, sauf si Hedi a choisi la tenue (il la garde même en match). Thème Valorant hors match : il garde sa tenue (sweat vert dessous si elle n'a pas de couleurs à elle). Tenue du serveur toutes les 60 s ; une tenue neuve est annoncée une fois (bulle, puis POST `{"dit": id}`). API : `window.phospho.tenue`, `.tenues`, `.dressing`, `.apercu()`, `.porter(id|null)`, `.essayer(id)` (à la main, sans le serveur) |
| `dressing/` | le dressing (touche H) : troisième pièce, coquille du labo, longueur de la chambre (`--len` 1200 px), classes `dr-`. 8 cintres par mur (`PAR_MUR`, `PREMIERE`, `ECART`), les tenues puis des housses « ? » pour celles à venir ; le cintre de la tenue portée est vide (« Il la porte ») ; le cintre choisi sort du portant (seulement `transform`). Au fond : miroir avec sa tenue du jour, table de couture avec le carnet, mannequin (sous un drap tant qu'il coud). Panneaux : « Aujourd'hui » (tenue, raison, qui a choisi), la fiche du cintre choisi, le carnet de couture (N, seulement les projets finis). Mêmes règles que le labo (pas de filtre CSS, faces à moitié taille). Une seule pièce à la fois avec la chambre et le labo. Placé avant le labo. Test : `node --test test_phosphor_dressing.cjs` |
| `blindtest/` | blind test (touche Q) : un bloc à part (style, HTML, script, une fermeture), placé juste avant la Deathmap pour que ses touches passent en premier quand il est ouvert. La page mène la partie (manche de 20 s : 15 s d'extrait puis 5 s), le serveur juge ; les réponses dites arrivent en lisant `/api/blindtest/etat` toutes les 0,3 s. Phospho passe au-dessus (`bt-ici` sur `body`). Morceau dévoilé avec sa pochette YouTube. Échap : quitter, Entrée vide : passer, Entrée sur l'écran de fin : rejouer. `window.blindtest.show() / hide()`. Test : `node --test test_phosphor_blindtest.cjs` |
| `classement/` | le classement du dimanche soir : un bloc à part (style, HTML, script), placé après le blind test et avant la Deathmap. Pas de touche pour l'ouvrir (la voix, ou oui à sa proposition) ; ouvert, Échap ferme et les autres touches attendent. Une place à la fois, du 10 au 1 : carte (rang, mouvement, pochette), phrase de Phospho, 12 s de l'extrait, flash des LED (`led_fans.effet`, or pour le numéro 1). `window.classement.show() / hide()`. Test : `node --test test_phosphor_classement.cjs` |
| `extraits/extraits.html` | joue les extraits de 15 s par Web Audio (jamais de balise `<audio>` : Windows en ferait une session média, que `smtc.py` prendrait pour un morceau). Sans touche ni style. `window.extraits.charger(n)`, `.jouer(n, {volume})` (donne `{fin, arreter(), duree}`), `.arreter()`, `.pauseMusique()` et `.reprendreMusique()` (YouTube en pause pendant une série, relancé à la fin, même si la page se ferme), `.etat()`. Test : `node --test test_phosphor_extraits.cjs` |
| `autres/veille.html` | dernier bloc de la page (style + script, il crée ses éléments lui-même). Panneau 01 Paroles et mur gauche de la chambre (`.ch-lyr`) : un champ de caractères animé remplace les paroles quand il n'y en a pas à montrer, ou après 15 s de pause (`music_on`). Cheminée de la chambre : flamme en caractères aux couleurs du thème, les neuf barres `.ch-fl` restent en secours. Le bruit est dessiné dans un `<canvas>` (une planche de caractères, chacun à sa luminosité) ; la taille des caractères se règle dans le style (`font` de `#lyrics-idle` : 8 px, de `.ch-idle` : 11 px). Flamme : cases de 4 x 6 (`CW`, `CH`, `FINE`), étincelles en caractères. Fonctions de calcul : `window.veille`. Test : `node --test test_phosphor_veille.cjs` |

API JS de Phospho : `window.phospho.react(face, pose, ms)`, `window.phospho.dire(texte, ms)`. Chambre : `window.chambre.show() / hide()`. Labo : `window.labo.show() / hide() / toggle()`. Thérémine : `window.theremine.show()` (rejoue la dernière leçon). Deathmap : `window.deathmap.show() / hide()`. Dressing : `window.dressing.show() / hide() / toggle()`.

Style : système Phosphor (néon, polices Oxanium + JetBrains Mono). Vert en mode classique, rouge en mode Valorant. Ne pas inventer de nouvelles couleurs ou polices.

---

## 6. Touches

- Globales : Ctrl+Maj+←/→ (mode), Ctrl+Maj+↑/↓ (style), Ctrl+Alt+V (simule Valorant), Ctrl+Alt+G (fausse partie compétitive), Ctrl+Alt+L (le labo, pièce vide copiée de la chambre), Ctrl+Alt+F1 à F6 (ambiances).
- Labo (ouvert) : E éclairage (thème, ou blanc à lumière bleue), X style (normal, ou tout en pixels), R passer dans la chambre, Échap fermer.
- Dressing (ouvert) : ← → choisir un cintre, Entrée la porter, Retour arrière lui rendre le choix, K le bas (pantalon, kilt vert, kilt rouge, kilt vert et rouge), N carnet de couture, R passer dans la chambre, Échap fermer.
- Dashboard : Z zapping (↑ ↓ choisir, Espace pause, ← → 5 s), Q blind test, W Wrapped, P paroles seules, T traduction, R chambre (I inventaire), H dressing, G générique, F visu forcée, ↑/↓ luminosité, B cacher Phospho (Maj+B son), V Valorant / classique, S Stats, D Deathmap (1 à 7 une map, ←/→ map voisine), A saison, C compétition, L paroles en Valorant, M petites phrases, Échap fermer.
- Lettres déjà prises : A B C D E F G H I K L M N P Q R S T V W X Z (E et X seulement dans le labo, K et N seulement dans le dressing). Vérifier avant d'en attribuer une nouvelle.
- Lettres libres : J O U Y. Réservée par `PLAN_SANS_TOKENS.md` : J (jeu de rythme). Il reste O U Y.

---

## 7. Ports et services externes

| Port / service | Usage |
|---|---|
| 7420 | `control_server.py` |
| 7443 | le même serveur en https (`phospho_https.py`, page /phospho sur l'iPhone) |
| 7422 | verrou du watchdog |
| 11434 | Ollama (secours de Phospho) |
| 8085 | LibreHardwareMonitor (température CPU, optionnel) |
| OpenRGB SDK | LED fans et boîtier |
| API Anthropic | cerveau de Phospho (texte seulement, jamais le son) |
| HenrikDev | stats Valorant (clé dans `valorant_config.json`) |
| lrclib.net, YouTube | paroles |

---

## 8. Données (hors git, ne pas supprimer)

`listening_history.jsonl`, `valorant_history.json`, `valorant_recaps.json`, `valorant_cache.json`, `valorant_screen_rounds.json`, `valorant_maps.json`, `maps_icons/`, `coaching/`, `phospho_*.json` (dont `phospho_dressing.json`), `phospho_*_log.jsonl`, `phospho_conversation.jsonl`, `pc_health_log.jsonl`, `alerts_log.jsonl`, `lyrics_cache.db`, `bpm_memory.json`, `extraits/`, `blindtest.json`, `zapping.json`, `phospho_classement.json`, `models/`, `.phospho-ia/`.
Les journaux tournent en `.1` : garder ce principe (Hedi veut tout garder, il a de la place).

---

## 9. Docs détaillées

| Doc | Sujet |
|---|---|
| `README.md` | installation, lancement, vue d'ensemble |
| `VALORANT.md` | tout Valorant (sources, écrans, récap, Stats, Deathmap, santé du PC) |
| `VALORANT_ECRAN_DESIGN.md` | ce que la lecture du HUD peut afficher |
| `WRAPPED.md` | Wrapped, paroles seules, karaoké, calibreur |
| `MUSIC_SYNC.md` | synchro LED / musique |
| `PLAN_REFACTOR.md` | découpe de la page en `ui/` (fait), découpe des gros fichiers Python (partie B, pas commencée) |
| `PLAN_SANS_TOKENS.md` | cinq idées sans tokens, choisies le 9 décembre. Faits : les extraits (idée 0), le blind test (idée 1), le classement du dimanche (idée 2). À faire : jeu de rythme (J), radio pas chère, thérémine avec les morceaux de Hedi (après les 21 leçons) |
| `PLAN_PHOSPHO_IA.md` | karaoké aligné, phrases écrites, voix |
| `PLAN_PHOSPHO_VIVANT.md` | bouche, angles, humeur, souvenirs, goûts |
| `PLAN_PHOSPHO_CHAMBRE_DESIGN.md` | design de la chambre |
| `PLAN_PHOSPHO_DRESSING.md` | dressing de Phospho : choix de Hedi, garde-robe, dessin des tenues, la pièce |
| `REFONTE_UNE_PAGE.md` | refonte du dashboard en une page |

---

## 10. Ce que Hedi attend des nouvelles idées

- Être **surpris** d'abord (Phospho ou la chambre font des choses qu'il n'a pas prévues), puis que ça ait **du sens**.
- Des choses qui donnent envie au quotidien. Les petites idées décoratives, les corrections « évidentes » et ce qui tourne autour de son média ST ne l'intéressent pas.
- Gardé pour plus tard : la « fenêtre de réponse » (Phospho écoute quelques secondes après sa réponse, sans mot de réveil), le blind test, la carte du monde des artistes.
- Choisi pour être construit (6 décembre) : le briefing du matin, Phospho qui demande l'artiste du mois, le générique de fin de journée sur le dashboard, un tableau à palettes de gare pour le morceau en cours dans la chambre (à la place du tableau), et la « chanson oubliée » qu'il ressort.
- Construit à la demande de Hedi (6 décembre) : un thérémine dans la chambre. Phospho prend des leçons la nuit en secret et montre chaque matin ce qu'il a appris. Il doit jouer faux au début et progresser : ne pas le rendre bon tout de suite.
- Construit à la demande de Hedi (9 décembre) : le dressing de Phospho (touche H). Une troisième pièce ; Phospho s'habille seul chaque matin, Hedi peut imposer une tenue ; tenues de base (dont fourrure panthère, costume trois pièces, salopette), tenues qui arrivent avec le temps, tenues qu'il coud la nuit (il rate les premières).
- Choisi le 9 décembre, plan écrit dans `PLAN_SANS_TOKENS.md`. Le socle (les extraits de 15 s, `extraits.py`) le blind test (touche Q, carnet dans la chambre) et le classement du dimanche soir sont faits le 9 décembre. Pas encore construit : le jeu de rythme sur le clavier, la radio pas chère, et Phospho qui joue les morceaux de Hedi au thérémine (seulement après ses 21 leçons de base). Hedi surveille le coût en tokens : préférer le local (Whisper, Piper, Ollama, phrases écrites à l'avance).
