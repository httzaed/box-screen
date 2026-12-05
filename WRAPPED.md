# Wrapped (touche W) et Paroles seules (touche P)

La logique et la mise en page sont finies (style du dashboard : néon, Oxanium + JetBrains Mono, vert en mode classique, rouge en mode Valorant).

## Où est quoi

| Fichier | Rôle |
|---|---|
| `wrapped.py` | Suivi des écoutes, historique, calcul des stats, import de l'ancien journal |
| `listening_history.jsonl` | Historique brut : une ligne JSON par écoute (pas dans git) |
| `wrapped_exclude.json` | Artistes ou chaînes à ne pas compter (créé au premier clic « pas de la musique ») |
| `control_server.py` | Routes `/api/wrapped…` et `/api/cascade/lyrics-only…` |
| `render.py` | Mode paroles seules sur l'écran du boîtier |
| `phosphor_ui.html` | Fin du fichier : bloc « Wrapped (touche W) et Paroles seules (touche P) » |

## Touches (dashboard)

- **W** : ouvre ou ferme le Wrapped, depuis n'importe quel écran (classique ou Valorant).
  - ← / → : période précédente / suivante
  - 1 / 2 / 3 / 4 : semaine / mois / année / depuis le début
  - **Voir le récap** : cartes de la période sélectionnée. ← / → changent de carte et Échap revient aux stats.
  - Échap : fermer
  - Tant que le Wrapped est ouvert, les autres raccourcis (S, V, L, F…) attendent.
- **P** : paroles seules, sur le dashboard ET sur l'écran du boîtier. P ou Échap pour quitter.
  - Sur le boîtier : plus de Valorant, de visu ni d'ASCII. Sans paroles, l'écran garde son fond animé.
  - « Visu forcée » (F) et P s'annulent l'un l'autre.
  - L'état est gardé par le serveur : recharger la page remet la vue paroles seules si elle est active.

## Pour le design : quoi remplacer

Dans le bloc à la fin de `phosphor_ui.html` :

- `window.renderWrapped(data, root)` : dessine le Wrapped. `root` = `#wrapped`. Le reste
  (chargement, touches, navigation, bouton fermer) est déjà branché.
  Mise en page : à gauche le temps d'écoute, les chiffres clés, le profil et le n°1 ; à droite
  les tops, les colonnes par jour (ou par mois) et par heure, puis les faits marquants.
  Sans miniature YouTube, chaque morceau a une pochette générée à partir de son titre.
- `window.renderLyricsOnly(data, root)` : dessine la vue paroles seules. `root` = `#lyrics-only`.
  Appelée à chaque mise à jour des paroles (environ chaque seconde, plus à chaque changement de ligne).
- Aussi disponibles : `window.wrappedData` (dernières données), l'évènement `wrapped:data`,
  `window.wrappedOpen()`, `window.wrappedClose()`, `window.wrappedExclude(artiste)`,
  `window.lyricsOnlySet(true|false)`.
- Classes ajoutées sur `body` : `wrapped-open`, `lyrics-only-open`.

## Données du Wrapped : `GET /api/wrapped?period=week&offset=0`

`period` : `week` (lundi → dimanche), `month`, `year`, `all`. `offset` : 0 = en cours, -1 = précédente…

```jsonc
{
  "period": { "kind": "week", "offset": 0, "label": "Semaine du 23 au 29 novembre 2026",
              "start": "2026-11-23", "end": "2026-11-29", "is_current": true,
              "has_previous": true, "has_next": false },
  "empty": false,                       // rien écouté : les listes sont vides
  "totals": { "minutes": 1153, "hours": 19.2, "plays": 420, "tracks": 78, "artists": 34,
              "days_active": 6, "first_play": "2026-11-24T14:59", "last_play": "…",
              "approx_share": 0.86 },     // part dont l'heure est estimée (ancien journal)
  "top_tracks": [ { "rank": 1, "artist": "Rambo Goyard", "title": "B.M.S (by my side)",
                    "featuring": [], "plays": 79, "minutes": 149.2,
                    "new": false,          // première écoute de tous les temps dans cette période
                    "video_id": "…", "thumbnail": "https://i.ytimg.com/vi/…/hqdefault.jpg" } ],  // 5 max, video_id et thumbnail peuvent être null
  "top_artists": [ { "rank": 1, "artist": "KAYTRANADA", "minutes": 123.8, "plays": 39,
                     "tracks": 10, "top_track": "Snap My Finger", "share": 0.108, "new": false } ],
  "discoveries": [ { "artist": "LinLin", "minutes": 5.9, "first_heard": "2026-11-26" } ],
  "discovery_count": 1,                 // total, même si la liste est limitée aux cinq plus écoutés
  "comeback": null,                     // ou { artist, title, gap_days, date, thumbnail }, après 14 jours d'écart
  "on_repeat": { "artist": "…", "title": "…", "plays": 34, "date": "2026-11-26", "weekday": "jeudi" },  // ou null
  "peak": { "bucket": "mer 25", "date": "2026-11-25", "minutes": 294.7, "hour": 16 },
  "longest_session": { "start": "2026-11-25T10:36", "end": "…", "minutes": 145.7, "tracks": 50 },
  "tempo": { "avg_bpm": 118, "fastest": { "artist": "…", "title": "…", "bpm": 128 },
             "slowest": { … }, "measured_share": 0.9 },          // ou null (BPM pas mesuré)
  "night_share": 0.115,                 // part entre minuit et 5 h
  "streak_days": 6,                     // plus longue série de jours avec musique
  "profile": { "key": "loyal", "label": "Fidèle", "detail": "78 morceaux, réécoutés…" },
             // key : night_owl | on_repeat | explorer | loyal
  "timeline": [ { "label": "lun 23", "date": "2026-11-23", "minutes": 0 } ],  // par jour (semaine, mois) ou par mois (année, tout)
  "by_hour": [ 73.7, 34.0, … ],         // 24 valeurs en minutes
  "vs_previous": { "label": "Semaine du 16 au 22 novembre 2026", "minutes": 704, "plays": 233,
                   "minutes_delta_pct": 64, "top_artist": "Little Simz" }   // null pour « all »
}
```

Autres routes :

- `GET /api/wrapped/now` : l'écoute en cours de suivi (titre, secondes écoutées).
- `POST /api/wrapped/exclude` avec `{"artist": "BFMTV", "excluded": true}` : ne plus compter
  un artiste ou une chaîne (`false` pour le recompter).
- `GET /api/cascade/lyrics-only` et `POST /api/cascade/lyrics-only/on|off` : mode paroles seules.

## Ce qui compte comme une écoute

- Au moins 30 s du même morceau (la moitié pour un morceau de moins d'une minute).
- Une pause de moins de 5 min ne coupe pas l'écoute. Revenir au début du morceau = nouvelle écoute.
- Source : l'extension YouTube d'abord, sinon la session média Windows (Spotify, etc.).
  Valorant, Riot et Twitch sont ignorés.

## Ce qui compte comme de la musique

Les vidéos d'info et de débat sont écartées :

1. Chaînes exclues (liste dans `wrapped.py`, plus `wrapped_exclude.json`) : franceinfo, BFM,
   Blast, Mediapart, LCI, HugoDécrypte, etc.
2. Un artiste compte s'il a au moins un indice fort (paroles trouvées sur LRCLIB ou Genius,
   paroles de taille « chanson » dans le cache, ou un mot comme « Official Video », « Clip officiel »,
   « ft. », « Remix ») ou au moins 2 morceaux différents de moins de 8 min.
3. Plus de 12 min : ce n'est pas un morceau, sauf DJ set, Boiler Room, Tiny Desk, mix, live, concert.

Le nettoyage est refait à chaque calcul : changer une règle corrige aussi le passé.

## Historique importé

Le mois passé vient du journal du launcher (`python3 wrapped.py --import-log`, ne réimporte pas
deux fois). Avant le 25 novembre, le journal n'avait l'heure exacte qu'au démarrage : l'heure
de ces écoutes est estimée (champ `approx`). Les totaux et les tops sont justes, les heures et
les jours peuvent être décalés. `totals.approx_share` dit quelle part de la période est concernée.

## Karaoké (paroles seules et écran du boîtier)

- La ligne en cours se remplit mot par mot : `karaoke.py` donne l'heure de chaque mot.
  - Paroles enrichies (heure par mot, rare sur LRCLIB) : heures exactes.
  - Sinon, estimation : environ 0,1 s par caractère à partir du début de la ligne, sans déborder
    sur la ligne suivante, partagé entre les mots selon leurs syllabes.
- `/api/lyrics/state` et l'évènement SSE des paroles ont 3 champs de plus :
  `karaoke` (`{text, start, end, words: [[car_début, car_fin, t_début, t_fin]], exact}` ou null),
  `playing` (la lecture avance) et `position_age` (âge de `position` en secondes).
- Dashboard : bloc « Karaoké » à la fin de `phosphor_ui.html`. Il découpe `#lo-cur` et `.tv-cur`
  en `<span class="kw">` (classes `sung` / `singing` + variable `--k` en %) une fois que la ligne
  affichée correspond, sans changer leur rendu. Le style est dans les règles `.kara .kw`.

## Calibreur automatique du décalage

- `lyrics_calibrator.py` écoute le son capté (copie horodatée fournie par `bpm_source.tap_audio()`),
  repère quand une voix est présente et cherche le décalage (de -60 à +60 s) qui superpose le
  mieux la voix et les mots attendus. Première mesure après 25 s d'écoute, puis toutes les 5 s ;
  un résultat n'est appliqué que s'il est net et identique deux fois de suite.
- Le réglage manuel garde le dernier mot :
  - morceau réglé à la main : le calibreur mesure sans rien changer ;
  - l'écart « manuel - mesure » est noté par sortie audio dans `lyrics_calibration.json`
    (pas dans git), et sa médiane (dès 3 exemples) corrige les mesures suivantes ;
  - bouton « Auto » à côté de « Remettre à 0 » (visible seulement après un réglage manuel) :
    `POST /api/lyrics-offset/auto` rend la main au calibreur.
- Cache des paroles : `offset_source` vaut `manual` ou `auto` ; `auto_offset_raw` et `auto_score`
  gardent la dernière mesure.
- `/api/lyrics/state` : champs `offset_source` et `calibration`
  (`{status, mode, measured, score, applied, coverage, bias}`) ; l'état s'affiche sous le réglage
  « Décalage » du dashboard.

## Ajouts du 1er décembre

- Karaoké calé sur la voix : après chaque ligne entendue, `lyrics_calibrator` repère le début et la fin
  du chant et cale les limites des mots sur les creux de la voix (cache : `karaoke_learned`). Dès
  3 lignes, le rythme de chant appris sert aux lignes suivantes ; aux écoutes suivantes, chaque ligne
  apprise est calée. `karaoke.for_line(..., learned)` renvoie alors `"learned": true`.
- Versions accélérées / ralenties : le calibreur essaie aussi des vitesses de x0,77 à x1,3 quand la
  vitesse normale ne colle pas (cache : `speed`, position = (brute - décalage) / vitesse).
- Traduction en anglais, seulement pour les paroles ni en anglais ni en français :
  `lyrics_translate.py` (modèles Argos hors ligne, voir l'en-tête du fichier pour l'installation). Champ `translation` dans `/api/lyrics/state` ; `GET /api/translation`,
  `POST /api/translation/on|off` ; touche T. Éléments `.ly-tr` (#lo-tr, .tv-tr, #lyrics-tr).
- Wrapped du dimanche sur le boîtier : `wrapped_panel.py`, `POST /api/wrapped/panel`, bouton
  « Sur le boîtier » dans le Wrapped.
- BPM mémorisé par morceau : `bpm_memory.json` (médiane des 30 dernières mesures).
- Spike Valorant : les ventilateurs se vident en rouge pendant 45 s (`led_fans._spike_fans`).
- Écran du boîtier : envoi USB dans un fil à part (`launcher._audio_loop`), ~28 images/s.

## Ajouts du 2 décembre

- Phospho chante sur la voix : `window.karaokeVoice()` (bloc Karaoké de `phosphor_ui.html`) dit si un mot
  est chanté en ce moment et à quel point la bouche s'ouvre (environ une ouverture par syllabe). La face
  `chante` l'utilise ; sans mots minutés, la bouche reste sur le beat. Pendant un passage instrumental
  (plus de 0,6 s avant la ligne ou 0,8 s après), il danse sans chanter (`kiffe`).
- Phospho et les alertes : alerte dorée, il saute (`alertJump`) ; alerte rouge, il s'effondre (KO 1,3 s)
  puis fait sa réaction habituelle.
- Phospho autonome (`phospho_solo.py`) : la page exporte une fois ses visages (2 tenues × 18 visages,
  `POST /api/phospho/kit/<tenue>-<visage>`, gardés dans `phospho_kit/`, hors git). Quand la page dort
  (jeu en plein écran, onglet caché ou fermé), `phospho_mirror.current()` passe la main au serveur, qui
  l'anime : respiration, rebond sur le beat, bouche sur les mots, saut et effondrement sur les alertes du
  boîtier, et en partie : concentré, stressé (spike), KO puis supporter (mort), pièces (achat).
  Ré-export seulement si le dessin, la couleur ou la capuche changent (`GET /api/phospho/kit`).
  Caché avec B : retenu sur le disque (`phospho_kit/hidden`), il ne revient pas tout seul.
- Écran du boîtier : une erreur USB ne coupe plus l'affichage. `launcher._run_mode` rouvre l'écran
  (3 essais rapprochés, puis toutes les 10 s) et relance le mode ; pendant ce temps, le programme dit au
  watchdog qu'il est vivant. Écran absent au démarrage : le reste tourne quand même. À l'arrêt, le
  launcher attend la fin de l'image en cours avant de fermer l'écran. Le watchdog demande un arrêt propre
  (fichier `stop-request`, 5 s) avant de forcer, et après 3 blocages de suite il arrête de tout relancer.
  `GET /api/panel` donne l'état de l'écran ; le dashboard affiche « Écran du boîtier injoignable » après
  8 s sans écran. Tests : `test_panel_recover.py`, `test_launcher_watchdog.py`, `test_phospho_solo.py`.

## Karaoké aligné : règles v4 (2 décembre, 4 h)

Premier passage : 34 morceaux alignés, 68 rejetés. Corrections :

- La vidéo réellement écoutée (`vid` de `listening_history.jsonl`) est alignée en priorité, au lieu d'une
  version cherchée sur YouTube. Si elle n'est plus disponible : recherche sur 3 requêtes (titre nettoyé
  des « clip officiel », « lyrics », « visualizer »…), 6 résultats chacune, durée à 2 s près.
- Recalage (`karaoke_align._fit`) : quand toutes les lignes sont décalées d'autant (intro plus longue,
  LRC décalé), les heures sont ramenées sur celles du LRC au lieu de rejeter le morceau. Une petite
  différence de vitesse (±5 %) est aussi corrigée. Stocké dans `karaoke_aligned.recalage` (`lrc = a × audio + b`).
  Il faut au moins 4 lignes pour mesurer un décalage ; au-delà de 30 s, ce n'est pas la même version.
- Un mot mal placé (hors de l'audio, à l'envers) n'écarte plus que sa ligne, qui garde le minutage estimé.
  Petits chevauchements (0,15 s) et léger dépassement de la fin (0,5 s) corrigés.
- Découpage des mots (`align_worker.word_times`) : les morceaux renvoyés par l'alignement sont retrouvés
  caractère par caractère dans la ligne (« j'ai » coupé en « j' » + « ai », ponctuation collée).
- Il faut au moins la moitié des lignes alignées pour garder le morceau.
- Retentatives : tout rejet d'avant les règles v4 est retenté une fois ; une erreur réseau (403…)
  est retentée le lendemain. `py -3.12 ia_setup.py maj` met yt-dlp à jour (YouTube refuse les vieilles versions).

### Règles v5 (2 décembre, 4 h 40)

Au relancement, les rejets restants étaient presque tous « lignes décalées » : l'alignement sur tout le
morceau d'un coup se perdait (refrains répétés, longs instrumentaux), et la vérification ignorait le
décalage et la vitesse déjà réglés pour le morceau (Stardust : 52 s et 0,984).

- Alignement ligne par ligne (`align_worker.align`) : la voix est isolée une fois (demucs), puis chaque
  ligne est alignée seule dans une fenêtre autour de l'endroit où elle tombe dans l'audio,
  `lrc × speed + offset`, avec 1,5 s de marge (4 s si le morceau n'a pas encore été calé).
- La vérification part de ces mêmes réglages (`lrc = audio / speed - offset / speed`), puis essaie un
  décalage ou une vitesse légèrement différents s'ils expliquent mieux les lignes. Tolérance 1,25 s par ligne.
- Tout rejet d'avant v5 est retenté une fois.

### Règles v6 (2 décembre, 4 h 45)

- Premiers essais en v5 : Doechii passe de 24/74 lignes perdues (jusqu'à 33 s) à 15/74 (au plus 4,7 s),
  mais restait rejeté par la règle des 20 %. Chaque ligne ayant sa propre fenêtre, une ligne ratée
  (chœurs, ad-libs) ne dit plus rien des autres : le morceau n'est rejeté que si moins de 60 % des lignes
  collent (autre version, remix : Toxic « DJibouti Dub »).
- Une ligne dont les mots sont improbables (mots non trouvés, entassés en fin de fenêtre : « Failed to align
  the last N words ») garde son minutage estimé au lieu de faire rejeter le morceau.
- Fenêtre allongée d'1 s après la ligne (une ligne chantée déborde souvent sur la suivante).
- Plus de barres de progression dans `launcher-watchdog.log` (stable-ts `verbose=None`, yt-dlp `noprogress`).

