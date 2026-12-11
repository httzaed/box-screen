# Valorant sur Box Screen

## Sources

1. **Client local** : quand Valorant tourne sur le PC, `valorant_source.py` lit le lockfile du Riot Client
   (`%LOCALAPPDATA%\Riot Games\Riot Client\Config\lockfile`) et la présence du joueur.
   Donne : menu / sélection d'agent / en partie, map, mode, score de la manche, taille du groupe.
   Lecture seule, aucune clé nécessaire.
2. **HenrikDev API** (non officielle, gratuite) : rang, RR, dernier gain/perte, peak, 5 derniers matchs.
   L'API publique de Tracker.gg ne gère pas Valorant, et Riot ne donne pas l'API Valorant aux clés perso.

## Mise en route

1. Rejoindre le Discord HenrikDev, puis générer une clé "Basic" sur https://api.henrikdev.xyz/dashboard/
2. Copier `valorant_config.example.json` en `valorant_config.json` et coller la clé dans `api_key`
   (ou définir la variable d'environnement `HDEV_API_KEY`).
3. `name` / `tag` sont optionnels : le Riot ID est lu dans le client dès que Valorant est lancé.
4. Redémarrer Phosphor / le launcher. La config est ensuite relue à chaud.

`valorant_config.json`, `valorant_cache.json`, les historiques (`valorant_history*.json`) et les caches
`valorant_agents.json` / `valorant_items.json` / `valorant_recaps.json` sont dans `.gitignore`.

## Panel (cascade)

Réglage `panel` (aussi dans le panneau de contrôle, boutons « Valorant » sous « Visu forcée ») :

- `after_lyrics` (défaut) : paroles, puis Valorant si le jeu est ouvert, puis visu, puis ASCII.
- `priority` : Valorant passe avant les paroles dès que le jeu est ouvert.
- `off` : jamais sur le panel (le dashboard Valorant reste actif).

"Visu forcée" passe aussi devant Valorant en mode `after_lyrics`.

Le boîtier demande jusqu'à 30 images par seconde, mais l'écran Valorant n'est redessiné que toutes
les 0,5 s (0,1 s en sélection d'agent, pour la pulsation du titre) : l'état ne change qu'une fois toutes les 2 s.
Le panel lit une version légère de l'état (`panel_snapshot()`, sans stats ni récaps, avec la lecture d'écran).

En partie, avec une lecture de l'écran de moins de 4 s (`render_valorant.screen_view`), le panel montre
une seule information, en très gros :
- phase d'achat : l'argent des deux équipes (dernier tableau Tab de la manche, « ≥ » si un chiffre est illisible),
  l'achat probable de chaque équipe et deux barres face à face ;
- pendant la manche : les joueurs en vie (« 3 v 2 ») avec 5 pastilles de chaque côté ;
- spike posée : tout passe en rouge, avec le compte à rebours (45 s, compté depuis la première image où la
  spike est vue posée) et le score.
Sans lecture récente, en fin de manche ou si le tableau Tab est d'une autre manche : le score, comme avant.

## Rafraîchissement HenrikDev

Au lancement du jeu, 150 s après chaque fin de partie (dès 45 s si le récap Riot n'a pas marché),
toutes les 3 min jeu ouvert, toutes les 10 min jeu fermé.

Clé Basic = 30 requêtes/min. Un rafraîchissement en utilise 3 (rang, 5 derniers matchs, 5 derniers matchs
compétitifs), plus une toutes les 30 min pour les stats. Toutes les requêtes HenrikDev, rattrapage compris,
passent par un compteur commun limité à 25 par minute : au-delà, elles attendent au lieu d'être refusées.

## Routes

- `GET /api/valorant` : état complet
- `POST /api/valorant/panel/<after_lyrics|priority|off>`
- `POST /api/valorant/refresh`
- `GET /api/valorant/matches` : toutes les games connues (pour choisir un récap)
- `GET /api/valorant/recap/<match_id>` : récap complet d'une game au choix
- `GET /api/valorant/screen` : lecture de l'écran en partie (léger, à interroger souvent)
- `GET /api/valorant/deathmap` : chaque mort placée sur le plan de sa map (écran Deathmap, touche D)
- `GET /maps/<map>.png` : plan d'une map vu de dessus (`maps_icons/`, téléchargé une fois)

## Limites connues

- Le score live vient de la présence du chef de groupe : en groupe, c'est le score de son équipe (la tienne).
- Agent en direct : lu sur les serveurs de partie de Riot (glz) avec le jeton du client local. Ces endpoints ne sont pas officiels (lecture seule, 2 requêtes GET toutes les 2 s en sélection ; en partie, le détail du match une fois, puis une vérification de l'identifiant du match par minute. Si la lecture rate, elle est retentée 2 s plus tard). Pour couper : `"live_agent": false` dans `valorant_config.json`.

Tests : `python test_valorant_source.py`

## Mode jeu (interface rouge + dashboard)

Quand Valorant est lancé, le dashboard (`ui/`) passe en rouge (palette « Rouges vifs et profonds » :
#D0021B, #B5121B, #960018, #5E0B12) avec un balayage plein écran, puis affiche un dashboard
Valorant qui tient sur l'écran (1920 × 1080 et 1920 × 950) :

1. Rang : emblème, RR, dernier gain, prochain rang, peak, écart au peak, Elo, échelle des rangs.
2. En direct : menu / sélection d'agent / en partie, map, mode, groupe, score et manches.
   Dans les menus : ton main en ASCII, tes stats générales et ta courbe de RR (mêmes filtres que Stats, touches A et C).
3. Aujourd'hui : bilan de la journée (de 8 h à 8 h le lendemain), % de victoires, série, K/D, KDA, ACS, kills, manches, HS,
   la note du jour (moyenne des notes de perf des games, sur 1000, avec sa lettre ; les games sans KAST n'ont pas de note,
   le nombre de games notées est au survol ; la note de chaque game est aussi au survol des cases V / D),
   et le récap RR du jour : écart total, rang de départ → rang actuel, promu ou rétrogradé, gain de chaque match classé.
   Seuls les matchs à manches comptent (pas de deathmatch ni d'escarmouche), comme dans Stats. Touche C : compétition uniquement.
   Calculé par `valorant_source.today_report` (clé `today` de `/api/valorant`).
4. Derniers matchs : agent, map, manches, K/D/A, ACS, il y a combien de temps.

- Bouton « Panneau de contrôle » : revient aux réglages (le thème reste rouge tant que le jeu est ouvert).
  Le bouton « ◆ Dashboard Valorant » de la barre du haut y retourne.
- Quand le jeu se ferme (2 relevés d'affilée, environ 6 s), l'interface repasse en vert.
- Tester sans le jeu : `http://127.0.0.1:7420/?valo=demo`. Ne jamais l'activer : `?valo=off`.
- Le thème rouge est généré à partir des couleurs vertes du CSS : si de nouvelles couleurs vertes
  sont ajoutées à la page, il faudra les ajouter au bloc « Mode Valorant » en fin de `<style>`.

## Fausse partie compétitive (Ctrl+Alt+G)

Pour voir tout ce qui réagit à une classée sans lancer le jeu. Second appui : retour à la normale.

- Image figée, sans chrono : rien ne bouge tant que tu ne rappuies pas.
- Données du dernier match classé terminé (le récap) : map, les 10 agents, score final, K/D/A, ton arme, côté de départ, durée.
- Tout au maximum : 5 contre 5 en vie, vie 100, bouclier 50, chargeur plein, 9 000 crédits, ultimes prêts pour les 10, compétences Q, E, C, X prêtes.
- Comme une vraie classée : écran du boîtier en tête, dashboard En partie, micro de Phospho coupé.
- Rien n'est enregistré : pas de récap, alertes non journalisées, pas d'effet sur l'humeur.
- Le client Riot et la lecture d'écran sont mis de côté pendant la fausse partie.
- Sans récap en mémoire, rien ne se lance (message dans la console).
- Code : `valorant_fake.py`, `valorant_source.toggle_fake()`. Test : `python3 -m unittest test_valorant_fake`.

## Artworks des agents

Pendant la sélection d'agent et la partie, le dashboard affiche l'artwork ASCII de l'agent choisi,
à droite du panneau « En direct » : estompé pendant que tu hésites, révélé avec un tampon
« Verrouillé » quand tu valides, puis fixe pendant la partie.

- Dépose un fichier texte par agent dans `agents_ascii/`, nommé d'après l'agent en minuscules :
  `reyna.txt`, `hush.txt`, `miks.txt` (`kay-o.txt` pour KAY/O).
- Les marges vides sont retirées et l'art est mis à l'échelle automatiquement.
- Pas de fichier pour l'agent : le panneau reste comme avant, avec juste le nom de l'agent.
- Un fichier ajouté pendant que la page est ouverte est pris en compte en moins d'une minute.
- Les noms viennent de valorant-api.com (cache dans `valorant_agents.json`, relu une fois par jour).

## En direct : équipe, côté, chrono, 10 agents, groupe

- Sélection d'agent : les 5 agents de ton équipe en temps réel (survolé / verrouillé, niveau),
  ton côté de départ (attaque ou défense), le chrono, le nombre d'adversaires verrouillés, partie classée ou non.
- En partie : les agents des 10 joueurs (alliés / adversaires) avec leur niveau, et ton côté actuel
  (il change à la mi-temps et en prolongation, en compétition, non classé et Premier).
- Dans les menus : ton groupe, avec le rang et le niveau de chaque membre (présences du client local).
- Aucun pseudo de joueur n'est affiché en direct, seulement les agents.
- Les niveaux masqués par un joueur (« cacher mon niveau ») restent masqués.

## Récap de fin de match

Dès la fin du match (en général moins de 15 s), `valorant_source.py` lit le détail complet du match chez Riot
(serveurs « pd », avec le jeton du client local, comme l'agent en direct) et un écran récap plein écran s'ouvre
tout seul dans les menus. Si Riot ne répond pas, HenrikDev prend le relais comme avant (45 s à 2 min 30 après la fin). « Fermer » le ferme,
et il se ferme seul au lancement de la sélection suivante.

### Choisir une game (bouton « Récap »)

En fin de match, le récap s'ouvre directement sur la game qui vient de finir. Le reste du temps, le bouton
« Récap » du dashboard ouvre d'abord la liste de toutes tes games connues (historique local + HenrikDev),
la plus récente en haut, rangées par journée (de 8 h à 8 h) avec le bilan du jour : note de perf moyenne (/1000 et sa lettre),
ACS moyen (score total ÷ manches jouées), games, victoires/défaites, RR. Deathmatch exclu des moyennes, qui suivent le filtre C.
La note de chaque game est recalculée depuis le résumé de l'historique (`row_perf`, même formule que le récap) :
elle peut différer de quelques points de celle du récap complet. Les games sans KAST (vieux format) n'ont pas de note.

- Chaque carte : map, score, agent, mode, heure, K/D/A, ACS, RR gagné ou perdu en compétition.
- Clic ou Entrée : ouvre le récap complet. Flèches : se déplacer. C : compétition uniquement. Échap : fermer.
- Dans un récap, le bouton « Games » ou Échap revient à la liste (Échap ferme d'abord le détail d'une manche).
- L'historique local ne garde qu'un résumé par match : le détail (manches, kills, équipement) est lu au premier clic,
  chez Riot (serveurs « pd », jeton du client local) puis chez HenrikDev si Riot ne l'a pas. Compte 1 à 2 s.
- Les récaps lus sont gardés dans `valorant_recaps.json` (60 au plus, les plus anciens partent) : la 2e ouverture
  est immédiate, même après un redémarrage. Le récap de fin de match y est ajouté tout seul.
- RR d'un ancien match classé : lu dans la courbe Elo de l'historique (`elo`). S'il n'y est pas, le bloc RR est masqué.
- Si ni Riot ni HenrikDev n'ont le match, un message le dit sous la liste.

- Ta partie : K/D/A, ACS, ADR, headshots, first bloods et first deaths, clutchs (1vN), 3K / 4K / Ace,
  meilleure manche, kills par arme, badge MVP du match ou de ton équipe.
- Manches : gagnée ou perdue, comment (E élimination, S spike explosé, D désamorcé, T temps écoulé),
  tes kills, cérémonies (Flawless, Thrifty, Clutch…), et la courbe d'économie des deux équipes.
- Tableau des scores des 10 joueurs : rang, K/D/A, ACS, ADR, headshots, first bloods / first deaths, note.
  ▲ = spike posé, ▼ = spike désamorcé, G1 / G2… = joueurs venus en groupe (ton groupe est toujours G1).
  Au survol d'une ligne : dégâts totaux, KAST, first bloods et first deaths, spikes.
- RR du match en haut (ex. « +21 RR », ton rang après le match, « Promu » ou « Rétrogradé »), en compétition.
  Il arrive quelques secondes après le récap. Le panneau Rang du dashboard passe au nouveau RR tout de suite,
  sans attendre HenrikDev.
- Détail d'une manche : clic sur une manche (ou ← →, Échap pour revenir à la courbe d'économie).
  - Comment elle s'est finie, qui a posé la spike (site, moment), qui l'a désamorcée.
  - Équipement de chaque joueur : arme, bouclier, valeur, dégâts, kills de la manche (joueurs morts en grisé).
  - Fil des kills : moment, qui tue qui, avec quelle arme, les assists. Les morts à la spike ou par chute sont à part.
- Pseudos : seulement le tien et ceux de ton groupe. Les autres joueurs sont désignés par leur agent,
  pour respecter le mode incognito.

### Source Riot (récap immédiat)

- Requêtes : `match-details/v1/matches/<match>` puis, en compétition, `mmr/v1/players/<puuid>/competitiveupdates`.
  Lecture seule, quelques GET juste après la fin du match (essais à 3, 7, 13, 21 s… un peu plus de 2 min en tout).
- Le match est converti au format HenrikDev : les derniers matchs (panneau 04), l'historique local et l'écran Stats
  le prennent en compte tout de suite.
- HenrikDev ne remplace jamais ce match par un plus ancien tant qu'il ne l'a pas encore, et garde le RR lu chez Riot.
- Noms des armes et boucliers : valorant-api.com, cache dans `valorant_items.json` (relu une fois par jour).
- Pour couper : `"riot_recap": false` dans `valorant_config.json` (couper `live_agent` coupe aussi le récap Riot).

### Note de perf (sur 1000)

Dans l'esprit du Tracker Score : 500 = un joueur moyen en classé. Affichée en haut du récap
(avec ta place dans le lobby et le détail par critère), dans le tableau des scores pour les 10 joueurs,
et sur chaque carte des derniers matchs (panneau 04) avec ta place dans le lobby.

- Critères, chacun comparé à un joueur moyen puis pondéré : kills par manche (25 %), dégâts par manche (25 %),
  KAST (15 %), survie (10 %), entrées : first bloods moins first deaths (10 %), impact : 3K / 4K / Ace et clutchs (10 %),
  assists (5 %). Un petit bonus ou malus selon les manches gagnées par l'équipe.
- Lettres : S dès 850, A+ dès 750, A dès 650, B+ dès 560, B dès 470, C dès 380, D en dessous.
- Le détail est sur 100, 50 = dans la moyenne (blanc au-dessus, rouge en dessous).
- Ce n'est pas le vrai Tracker Score (sa formule n'est pas publique) : les chiffres peuvent différer un peu.

### Mort à la spike

Quand tu meurs de la spike (ou d'une chute), Riot te met comme ton propre tueur. Ces morts, et les alliés tués,
ne comptent plus comme des kills (kills par manche, kills par arme, 3K / 4K / Ace, first bloods, KAST).
L'historique local passe au format 3 : le rattrapage se relance une fois pour corriger les anciens matchs.

## Images des agents

Le dashboard peut afficher une image par agent : dans les rangées d'équipe, les cartes des derniers matchs,
le tableau du récap, et pour ton agent quand il n'a pas d'artwork ASCII (grand panneau et flash).

- Dépose un fichier par agent dans `agents_icons/`, nommé en minuscules : `jett.png`, `kay-o.png`…
  (formats .png, .webp ou .jpg).
- Pour ton agent, l'ASCII de `agents_ascii/` passe en priorité ; son image sert quand même ailleurs.
- Un agent sans image s'affiche simplement avec son nom.

## Santé du PC

Panneau 05 du dashboard (en bas à droite), mis à jour toutes les 1,5 s : CPU (charge, fréquence),
GPU (charge, température, puissance), RAM, VRAM, courbe CPU / GPU sur 90 s, disque, réseau,
le processus le plus gourmand, et la conso de Valorant quand il tourne.

- Source : `pc_health.py` (psutil + nvidia-smi), route GET `/api/pc`.
- Température CPU : Windows ne la donne pas directement. Elle s'affiche si LibreHardwareMonitor
  tourne avec son serveur web activé (Options > Remote Web Server > Run, port 8085).

## Option « compétition uniquement » (touche C)

Bouton « Compét. C » en haut du dashboard, ou touche C quand le dashboard est affiché.
Une fois activée, la session (03), les derniers matchs (04), le bandeau défilant et le récap
ne prennent en compte que les matchs compétitifs. Le rang (01) reste toujours compétitif.

- Le serveur récupère à part les 5 derniers matchs compétitifs (une requête HenrikDev de plus par rafraîchissement).
- Le choix est retenu dans le navigateur, même après un rechargement.
- La touche C ne fait rien quand tu écris dans un champ, ni quand le dashboard n'est pas affiché.

## Écran Stats (touche S)

Bouton « Stats S » en haut du dashboard, ou touche S (S de nouveau ou « Fermer » pour revenir).
Tout tient sur une seule page, sans onglet.

- À gauche, sur toute la hauteur : ton main (l'agent que tu joues le plus pour le filtre choisi), en grand.
  Son artwork ASCII s'il est dans `agents_ascii/`, sinon son image de `agents_icons/`, sinon son nom en géant.
  En dessous : son % de victoires, K/D, ACS, headshots, et tes deux autres mains.
- En haut à droite : 5 phrases sur toi (ta map, ta bête noire, ton arme secrète, ton créneau, solo ou groupe),
  puis les chiffres clés (victoires, matchs, K/D, KDA, ACS, ADR, headshots, KAST, DDΔ).
  Dans les cases K/D, ACS et headshots, la tendance de ton tir (voir « Tendance du tir » plus bas).
- Graphiques : courbe du rang (Elo, sinon par palier, avec les noms de rang), maps et agents (% de victoires avec un repère
  à 50 %), duels (premier kill, première mort, clutchs, ratio, 3K / 4K / Ace), armes, économie, côtés,
  moments de la journée, solo ou groupe (avec tes partenaires de groupe).
- En bas : records et faits (kills, ACS, séries, matchs serrés, prolongations, spikes, meilleur combo).
- Code couleur partout : blanc = 50 % ou plus, rouge = moins de 50 %.
- Sur un écran moins haut, les listes perdent leurs dernières lignes plutôt que de déborder.

Pour éviter qu'un agent ou une map joué une seule fois passe en tête, il faut au moins
3 parties (5 dès 60 parties) pour entrer dans « meilleurs » et « pires », et le classement se fait
avec un score prudent : (victoires + 5) ÷ (matchs + 10). Un 6 sur 8 passe devant un 1 sur 1.
Les stats se recalculent toutes les 30 minutes, dès qu'un nouveau match apparaît, et avec le bouton « Actualiser ».

### Ce qui compte, et la marge d'erreur

- Seuls les matchs à manches comptent (compétition, non classée, premier, vélocité, spike rush…).
  Deathmatch, escarmouche 2v2 et Gauntlet sont écartés : un deathmatch n'a qu'une manche (5 kills = un faux Ace),
  le Gauntlet est mal lu par HenrikDev (toujours 0 manche gagnée), et les escarmouches n'ont pas de dégâts.
  Le nombre de matchs écartés s'affiche au survol du nombre de matchs, en haut.
- % de victoires = victoires ÷ (victoires + défaites) : les nuls ne comptent pas.
- Chaque % a une marge d'erreur (« ±13 » = 13 points, à 95 %). Au-delà de ±20, la barre est estompée :
  le chiffre est encore très incertain.
- « Ton créneau » et « Tu gagnes plus en solo / en groupe » n'apparaissent que si l'écart est net :
  10 points ou plus, avec au moins 40 matchs de chaque côté. Sinon, c'est du hasard.
- Les conseils de la sélection d'agent suivent la même idée : créneau et solo / groupe à partir de 30 matchs
  et 10 points d'écart, session à partir de 20 cas comparables.

### Nouveautés de l'écran Stats

- Rang (01) : courbe Elo (100 points par palier, RR compris) dès que l'historique de RR est connu, sinon le palier.
  Sources : chez Riot (`competitiveupdates`, avec le jeton du client local, 20 matchs par requête, 10 pages,
  une fois par jour quand le jeu est ouvert), chez HenrikDev (`/v1/by-puuid/mmr-history`, à chaque recalcul),
  et le RR lu chez Riot après chaque match classé. Gardé dans `valorant_history.json` (clé `elo`).
- Duels (04) : premier kill et première mort en % des manches (un match peut faire 15 ou 26 manches),
  et la première mort de tes 3 agents les plus joués.
- Clutchs : % réussis sur les clutchs tentés (dernier en vie, gagné ou perdu) dès que le format 5 est là,
  sinon le nombre de clutchs gagnés comme avant.
- Économie (06) : classée d'après l'équipement de toute l'équipe (format 4) : éco sous 7 500 crédits,
  force jusqu'à 19 500, full au-delà, plus « Anti-éco » (manches où l'adversaire économise).
  Au survol : force contre full, et full contre full.
- Faits : ta forme (20 derniers matchs comparés à ta moyenne), les prolongations avec leur marge,
  et la manche d'après le pistolet (gagnée ou perdue).

### Tendance du tir (cases K/D, ACS, headshots)

- Une petite courbe dans chacune des trois cases : tes 60 derniers matchs du filtre (A et C comptent),
  chaque point étant ta moyenne sur 10 matchs. Les 20 derniers matchs en clair, ceux d'avant en gris,
  et le pointillé = ta moyenne sur ces matchs d'avant (40 au plus).
- Dessous : « ▲ +0,08 · 20 m. » quand les 20 derniers matchs font mieux que ceux d'avant, « ▼ » (en rouge)
  quand ils font moins bien, « stable » sinon. La flèche n'apparaît que si l'écart dépasse la marge
  d'erreur à 95 % (1,96 fois l'écart type de la différence, calculé match par match) : un écart plus
  petit peut venir du hasard. Au survol : les deux moyennes et l'écart.
- Moins de 40 matchs pour le filtre : la courbe seule, sans comparaison. Moins de 14 : pas de courbe.
- Clic sur une de ces cases (ou Tab jusqu'à elle, puis Entrée) : une fenêtre de détail par-dessus l'écran.
  - La phrase : en hausse, en baisse ou « dans le hasard », avec la marge d'erreur.
  - Le graphique : un point par match (les 20 derniers en blanc, au survol : date, agent, map, résultat,
    valeur et K/D en kills/morts), la moyenne sur 10 matchs (ligne rouge), la moyenne d'avant en
    pointillé et celle des 20 derniers en trait plein. Les matchs hors de l'échelle (5 % des plus hauts
    et des plus bas) sont des ronds vides au bord.
  - Les chiffres : ce filtre, les 20 derniers, ceux d'avant, l'écart et sa marge, le meilleur et le pire
    match (avec agent, map, date) ; pour le K/D, combien de matchs à 1 ou plus.
  - ← → : passer au K/D, à l'ACS ou aux headshots. Échap, la croix ou un clic à côté : fermer. A et C
    changent le filtre, la fenêtre suit.
- Calcul : `valorant_source.trend_stats()` (clé `trend` de chaque vue de `/api/valorant`, avec `matchs` :
  les 60 matchs un par un, et `marge` ; `STATS_VERSION` 6) ; dessin : `trendSpark()`, `trendTile()`, et pour la
  fenêtre `trendOpen()`, `plotTrend()`, `trendVerdict()`, `trendNums()` dans `ui/valorant/courbe_rang.js`
  (fenêtre `#vs-pop` dans `ui/valorant/stats.html`).
  Tests : `python3 test_valorant_source.py`, `node --test test_phosphor_stats_tendance.cjs`.

Touche A (ou le bouton en haut à droite de l'écran Stats) : saison en cours ou tout l'historique.
La saison en cours est l'acte en cours d'après valorant-api.com (ex. « V26 · Act VI »),
à défaut celle de ton match le plus récent. A et C se combinent
(par exemple : saison en cours + compétition uniquement), et les deux choix sont retenus.

## Historique local et rattrapage

HenrikDev ne garde que les matchs qu'il a réussi à enregistrer (« stored matches »), ce qui peut en laisser
beaucoup de côté. Pour compléter :

- `valorant_history.json` : chaque match complet vu par le dashboard y est gardé (une ligne par match).
  Les stats se calculent sur ce fichier fusionné avec ce que HenrikDev a stocké, sans doublon.
- Rattrapage : au démarrage (puis une fois par jour au plus), la liste de matchs est remontée page par page,
  10 matchs par requête : jusqu'à 30 pages en compétition, puis 15 pages tous modes, avec une pause de
  2,5 s entre deux requêtes pour respecter la limite de HenrikDev. Il tourne en arrière-plan.
- Le journal indique « Rattrapage terminé : N matchs ajoutés », et l'écran Stats affiche en haut
  le nombre de matchs connus et leur origine.
- Jusqu'où Riot laisse remonter n'est pas documenté : le premier rattrapage le dira.
- Si HenrikDev refuse une page (trop de requêtes), le rattrapage attend puis redemande la même page (3 fois au plus).
- Supprimer `valorant_history.json` remet l'historique local à zéro (il sera reconstruit au rattrapage suivant).
- Un fichier par compte : `valorant_history.json` reste au compte qui l'occupe déjà, un autre compte va dans
  `valorant_history.<8 premiers caractères du puuid>.json`. Rien n'est écrasé.
- Changer de compte dans le client Riot vide le rang, les matchs, les récaps et les stats affichés,
  puis recharge ceux du nouveau compte.
- Format 4 : chaque match garde aussi la suite de ses manches (gagnée ou perdue, comment elle s'est finie,
  côté de départ, équipement total des deux équipes). Ça servira à régler les chances de victoire
  (manche pistolet, manche d'après, économie). Le rattrapage se relance une fois pour l'ajouter aux anciens matchs.
- Format 5 : chaque match garde aussi les clutchs tentés (pas seulement gagnés). Le rattrapage se relance une fois.
- Format 6 : chaque manche garde sa chronologie (`tl`, en dixièmes de seconde : `k` = un adversaire meurt,
  `d` = un allié meurt, `p` = spike posée, `f` = spike désamorcée, par exemple `k123d200p350`) et les crédits
  restants après achat des deux équipes (`rem_us`, `rem_them`, en centaines). Ça sert à régler la chance de
  gagner la manche en cours (voir « Réglage des chances »). Le rattrapage se relance une fois.
- Format 7 : chaque match garde la position de chacune de tes morts et celle du tueur (`deaths`, voir
  « Deathmap »). Le rattrapage se relance une fois pour l'ajouter aux anciens matchs.

## Écran Stats : d'où viennent les données

- Le détail (duels, KAST, armes, économie, côtés, spike, groupe) n'existe que pour les matchs vus
  en entier, c'est-à-dire ceux de l'historique local (depuis septembre 2024) : la page le précise.
- Le DDΔ et les combos utilisent tout l'historique.
- Après la mise à jour, l'historique local passe au format 2 et le rattrapage se relance une fois
  pour récupérer ce détail.

## Deathmap (touche D)

Où tu meurs, map par map. Pour toi, et pour le coaching.

1. **L'écran**
   - Touche D, depuis le dashboard classique ou le dashboard Valorant. D ou Échap pour fermer.
   - Les 7 maps du pool compétitif côte à côte, chacune avec sa carte de chaleur. Plus c'est clair, plus tu y meurs.
   - La 8e case fait le bilan du pool : nombre de morts, zone la plus mortelle, attaque ou défense,
     premières morts, morts avant 20 secondes. Les maps hors pool déjà jouées sont en dessous.
   - Clic sur une map, ou touches 1 à 7 : la map en grand. ← et → passent à la map voisine.
   - En grand : un point par mort, le nom des zones écrit sur le plan, la liste des zones où tu meurs
     (clic sur une zone pour ne voir qu'elle) et la liste des zones où étaient les tueurs.
   - Souris sur un point : la manche, l'heure dans la manche, le côté, la zone, l'arme, le match.
     Un trait part de l'endroit où était le tueur.
2. **Les filtres** (en haut à droite, gardés d'une fois sur l'autre)
   - Tout, Attaque ou Défense.
   - Compétition : seulement les matchs classés (allumé au départ).
   - Acte en cours : seulement l'acte en cours.
   - Premières morts : seulement les manches où tu meurs en premier.
3. **D'où viennent les positions**
   - Riot donne, pour chaque kill, la position de la victime et celle de tous les joueurs vivants.
     HenrikDev les transmet (`location`, `player_locations`), et le récap lu chez Riot aussi
     (`victimLocation`, `playerLocations`).
   - `detail_from_v4` garde tes morts dans l'historique local, champ `deaths` : une ligne par mort,
     `[manche, dixièmes de seconde, côté, x, y, x du tueur, y du tueur, première mort, arme]`.
     Pas de tueur pour une mort à la spike ou une chute.
   - Les matchs gardés avant le format 7 n'ont pas de position. Le rattrapage les redemande une fois.
     Ceux que HenrikDev ne peut plus donner restent sans position : le bas de l'écran dit combien.
   - Parties à manches seulement (pas de deathmatch ni d'escarmouche).
4. **Les plans des maps** (`valorant_maps.py`)
   - Téléchargés tout seuls sur valorant-api.com, une fois, en arrière-plan, à la première ouverture :
     `valorant_maps.json` (repères et zones) et `maps_icons/<map>.png` (images). Vérifiés une fois par semaine.
   - Position du jeu vers position sur le plan : `u = y × xMultiplier + xScalarToAdd`,
     `v = x × yMultiplier + yScalarToAdd` (x et y sont croisés, c'est voulu).
   - Même sens pour toutes les maps : attaquants en bas, défenseurs en haut. Les images du jeu n'ont pas
     toutes le même sens (attaquants à droite sur Abyss, Corrode et Haven). `turns()` lit les deux spawns
     et tourne la map d'un, deux ou trois quarts de tour. Sur Fracture, rien ne tourne (attaquants des deux côtés).
   - Zone d'une mort : le repère de la map le plus proche (« A Main », « B Site », « Spawn attaquants »).
     Les noms sont ceux du jeu, en anglais. C'est une approximation : un point entre deux zones tombe dans l'une des deux.
   - À la main : `python3 valorant_maps.py` télécharge les plans du pool et dit ce qui est prêt.
5. **Le pool**
   - Par défaut : Abyss, Bind, Corrode, Haven, Lotus, Summit, Sunset (acte 6 de 2026, jusqu'au 6 janvier 2027).
   - Quand le pool change : écrire les 7 maps dans `valorant_config.json`,
     par exemple `"map_pool": ["Abyss", "Ascent", "Bind", "Haven", "Lotus", "Split", "Sunset"]`.
     La liste est relue à chaud.
6. **Le coaching**
   - Chaque fiche de match (`coaching/<session>/<match>.md`) donne la zone de chaque mort et celle du tueur,
     dans la colonne « Ma mort », plus deux lignes « Où je meurs » et « Où sont les tueurs ».
   - `coaching/_deathmap.md` : le bilan de tout l'historique, map par map. Zones les plus mortelles,
     en attaque, en défense, premières morts, zones des tueurs, duels perdus les plus fréquents.
     Réécrit tout seul quand l'historique change. À la main : `python3 valorant_maps.py --bilan`.
   - Sans IA.
7. **Pendant un match**
   - Au chargement (la sélection d'agent laisse place à la partie) : la Deathmap de la map qui arrive s'ouvre
     toute seule, en grand. Elle se ferme 10 secondes après le début de la partie (le HUD du jeu est lu à
     l'écran), ou au bout de 75 secondes. Un clic dedans : elle reste ouverte. D ou Échap : elle se ferme.
   - Le bouton « Au chargement », en haut de l'écran Deathmap, coupe cette ouverture automatique.
   - Pendant la partie : le panneau 07 « Où je meurs » de l'écran En partie montre la map en cours,
     seulement pour le côté que tu joues (attaque ou défense). Il bascule tout seul à la mi-temps et en prolongation.
     Dessous, les trois zones où tu meurs le plus de ce côté. Un clic ouvre la map en grand.
   - Le panneau prend la gauche des deux dernières lignes. Les tableaux des équipes et le fil du match se serrent
     à sa droite, et l'étiquette « TOI » s'efface (ta ligne reste dorée).
   - Pas de panneau s'il n'y a aucune mort localisée sur cette map et ce côté, ou si la fenêtre fait moins
     de 1 500 pixels de large : l'écran En partie reste alors comme avant.
   - Le panneau ne suit pas les filtres de l'écran D : il compte toutes tes parties à manches sur la map.

## Touche V : dashboard Valorant ou dashboard classique

Quand le jeu est ouvert, V passe du dashboard Valorant au dashboard classique (les contrôles du boîtier)
et inversement. Les boutons « Panneau de contrôle » et « ◆ Dashboard Valorant » font la même chose.
Quand le jeu est fermé, il n'y a que le dashboard classique et V ne fait rien.

## Paroles (touche L)

Quand un morceau avec des paroles synchronisées passe, un panneau « Paroles » s'affiche : sous le rang
dans le dashboard, et sous ton agent sur les écrans Stats, sélection d'agent et en partie.
Il montre l'artiste et le titre, la ligne d'avant, la ligne en cours en grand, la ligne d'après et
la progression du morceau. Il disparaît quand il n'y a plus de paroles.

Touche L : automatique → toujours affiché (avec l'état : recherche, pas de paroles, sans synchro…) → masqué.
Le choix est mémorisé.

## Écran en partie (automatique)

Il s'ouvre tout seul pendant un match à manches (compétition, non classée, premier, vélocité, spike rush,
réplication) et se ferme à la fin. Échap (ou « Dashboard ») bascule avec le dashboard. Même style que Stats.

- À gauche : ton agent en grand, avec tes stats avec lui (partout et sur cette map), « Ton HUD » lu à l'écran
  (vie, bouclier, munitions, crédits, ultime en losanges, compétences prêtes Q E C X), puis attaque et défense
  sur la map, ta journée, ta série, ton rang et ta place sur la map.
  - Quand tu regardes un coéquipier, le bloc devient « Spectateur : ses chiffres, pas les tiens » (sans crédits).
  - En phase d'achat, il devient « Ta ligne » : tes crédits et le minimum sûr à la manche suivante.
- En haut : la map, le score en énorme (le chiffre qui change s'anime), la manche, la mi-temps ou la prolongation,
  le chrono du HUD (« Achat » en phase d'achat, « – » quand la spike est posée ; sans lecture : la durée du match),
  et un bandeau de ce qui compte (balle de match, série, remontada, mi-temps, qui mène, ultimes prêts,
  écart d'argent en phase d'achat).
- Bandeau des vivants, sous le score : 5 pastilles par équipe (pleines si en vie, serrées vers le centre),
  « 3 v 2 » en gros, la chance de gagner la manche avec ce qu'elle a gagné ou perdu à la dernière mort
  ou à la pose de spike, et une jauge turquoise contre rouge.
  - Spike posée : le bandeau passe en rouge, avec un compte à rebours de 45 s compté depuis la pose vue à l'écran.
  - Phase d'achat : le bandeau montre l'argent des deux équipes (« 32 300 contre 28 400 »), l'achat probable
    et la chance de la prochaine manche. Sans tableau Tab lu : « Tiens Tab pour voir l'économie ».
  - Sans lecture : les pastilles restent vides, avec la raison (Valorant pas au premier plan, lecture coupée…).
- Économie (dernier tableau Tab de la manche) : argent des deux équipes, écart, achat probable (estimation,
  repères de `TEAM_ECO` : éco sous 7 500, force jusqu'à 19 500), ta ligne (tes crédits et « sûr d'avoir »).
  En phase d'achat : les crédits joueur par joueur, avec un trait à 3 900 (fusil + gros bouclier).
  Crédits ennemis : ceux du début de la manche. « ≥ » quand un chiffre du tableau est illisible.
- Ultimes : prêts de chaque côté (« 1 v 2 ») et un losange par joueur, rempli selon ses points.
  Ta ligne prend ton ultime lu en direct sur le HUD.
- Les deux équipes : le tableau Tab dans l'ordre du jeu, une ligne par agent (icône, nom, K/D/A, ultime,
  crédits ; ta ligne en jaune). L'agent de chaque ligne est reconnu par `valo_hud` d'après son icône.
  Tant qu'une ligne n'est pas reconnue (ou sans tableau lu), la liste des agents et rôles s'affiche
  au-dessus (niveau au survol). Un tableau d'une manche précédente est grisé.
- Règles d'affichage : lecture de plus de 3 s grisée, plus de 10 s cachée ; valeur illisible = « – », jamais 0 ;
  aucun pseudo.
- Chances du match : en pourcentage, ce qu'il vous faut et ce qu'il leur faut, et ce qu'elles deviennent si vous
  gagnez ou perdez la prochaine manche.
- Fil du match (en bas) : chaque manche gagnée (blanc) ou perdue (rouge), et l'écart au score (ligne dorée).
  Les manches jouées avant l'ouverture de la page apparaissent en gris (on ne sait pas qui les a gagnées).
- Calcul des chances : une estimation. La chance de la prochaine manche (dans le bandeau) donne sa raison
  (manche pistol, manche bonus, 3e manche, manche d'avant).
  Calcul (modèle « économie », réglé sur 185 matchs classés, environ 3 900 manches) : une manche dépend surtout
  de la précédente. Pistol 51 %, après un pistol gagné 78 %, après un pistol perdu 20 %, 3e manche après 2 perdues 58 %,
  après une manche gagnée 57 %, après une manche perdue 40 %. L'écart au score, le côté, la map, la prolongation,
  le groupe, l'heure et la forme du jour ont été testés sur des matchs mis de côté : ils n'aidaient pas à prévoir.
  La manche d'avant n'est connue que si la page était ouverte : sinon, le calcul fait sans.
  Coefficients : ceux de `valorant_model.json` s'il existe (voir « Réglage des chances »),
  sinon `IG_W` dans `ui/valorant/en_partie.js`.
- Manche en cours : quand l'écran est lu et que le réglage a un modèle « manche en cours », le bandeau
  affiche « Chances de la manche » : la chance bouge à chaque mort et à la pose de spike
  (« 3 contre 2, spike posée par vous »), et la chance de match bouge avec elle. La page relit
  `/api/valorant/screen` chaque seconde. La lecture n'est utilisée que si elle a moins de 4 s, hors
  menu d'achat, pendant une manche (chrono ou spike visible), et si le score lu est celui du client Riot.

### Réglage des chances (`valorant_calibrate.py`)

- `python valorant_calibrate.py` lit `valorant_history.json` (matchs classés) et écrit `valorant_model.json`.
  `--dry` affiche le rapport sans rien écrire. À relancer tous les 100 nouveaux matchs environ.
- Deux modèles, chacun validé sur des matchs mis de côté (5 groupes de matchs) :
  - « manche suivante » (`next`) : pistol, manche bonus, 3e manche de la mi-temps, manche d'avant ;
  - « manche en cours » (`live`) : chance d'avant-manche, joueurs en vie (écart et rapport), spike posée
    par toi ou par eux, côté. Il demande l'historique au format 6 (au moins 1 000 manches avec chronologie)
    et n'est publié que s'il fait mieux que la chance d'avant-manche sur les matchs mis de côté.
- Règles sûres : plus personne chez toi et pas de spike posée par ton équipe = manche perdue ; plus personne
  chez eux et pas de spike posée par eux = manche gagnée.
- `valorant_source.win_model()` relit le fichier s'il change ; la page le reçoit dans la clé `model` de
  `/api/valorant`. Sans fichier, la page garde ses coefficients intégrés et n'affiche pas la manche en cours.
- L'argent (`eco`, ajouté le 2 décembre) : l'historique HenrikDev garde l'équipement acheté par chaque
  équipe à chaque manche (`eco_us`, `eco_them`, en centaines de crédits), sur tous les matchs classés.
  Un 3e modèle ajoute l'écart d'équipement, log((toi + 500) / (eux + 500)), au modèle « manche suivante ».
  Sur 199 matchs : 5,9 % de mieux qu'un 50/50, contre 4,0 % sans l'argent. Il est écrit dans `eco`
  (avec `eco_table`, quelques repères) seulement s'il fait mieux sur les matchs mis de côté.
  Pas encore utilisé en direct (`"live": false`) : l'écran ne lit pas l'équipement des équipes.
  Le tableau Tab donne les crédits restants après l'achat pour ton équipe et l'argent de début de manche
  en face, ce qui ne correspond pas à l'équipement (comparé sur les 17 matchs du journal
  `valorant_screen_rounds.json`).
- Tests : `test_valorant_calibrate.py` (matchs simulés).
- Les deux équipes : agents, rôles, niveaux visibles, ton groupe, et le compte par rôle.
- En bas : attaque et défense sur la map, ton agent ici, ta journée, ta série, ton rang.

Aucun pseudo n'est affiché. Le suivi manche par manche vient des changements de score du client Riot :
rien n'est lu dans la mémoire du jeu.

## Emblème Or

Quand tu es Or 1, 2 ou 3, le panneau « Rang compétitif » affiche un emblème dessiné exprès (pas celui de Riot) :
un hexagone doré pointe en haut et en bas, biseauté, avec ta division au centre, des rayons et un anneau
qui tournent lentement, un reflet qui passe dessus, et les 3 losanges de division en dessous. Les autres rangs gardent le losange.

## Écran de sélection d'agent (automatique)

Il s'ouvre tout seul quand la sélection d'agent commence, et se ferme quand la partie démarre.
Échap (ou le bouton « Dashboard ») bascule entre cet écran et le dashboard.
Même style que l'écran Stats :

- À gauche, sur toute la hauteur : l'agent que tu survoles ou que tu as verrouillé (artwork ASCII, sinon son image),
  avec ton % de victoires partout et sur cette map, ton K/D et ton ACS sur la map.
- En haut : la map en grand, un repère sur la map (pour les maps classiques), le côté de départ, le chrono,
  le nombre d'adversaires verrouillés, et les infos clés (ta place parmi tes maps, ton meilleur agent ici,
  les rôles qui manquent, ta série).
- Ton bilan sur la map : victoires, matchs, K/D, ACS, classement, attaque, défense, manches, ta moyenne.
- Ton équipe : les 5 agents (verrouillé ou en sélection), leur rôle, et le compte par rôle (en rouge s'il en manque).
- Tes meilleurs agents sur cette map (« conseillé » s'il comble un rôle manquant), tes derniers matchs ici,
  tes rôles sur cette map.
- Conseils tirés de ton historique (5 au plus, les plus utiles d'abord), calculés par
  `valorant_source.pregame_tips` : seulement ce que l'écran ne dit pas déjà, avec quoi en faire.
  - Tant que tu n'as pas verrouillé : le rôle qui manque et ton meilleur agent pour le remplir,
    un autre agent du même rôle s'il fait mieux ici, ton main si tu prends un agent jamais joué en classé,
    ton rôle sur cette map face à tes autres rôles.
  - Toujours : tes premières morts avec cet agent (comparées à ta moyenne), ton côté de départ s'il est
    nettement plus faible ou plus fort ici, tes pistolets s'ils sont bas, tes force-buy s'ils gagnent peu,
    ta session (après 2 défaites de suite, ce qui t'arrive d'habitude au match suivant ; à partir du 4e match,
    si tu gagnes moins tard dans la session), ton créneau horaire s'il est faible, solo ou groupe,
    et la map seulement si elle sort de ta moyenne de 8 points.
  - Une session = des matchs à moins de 2 h d'écart. Les deathmatchs et escarmouches 2v2 ne comptent
    ni dans les conseils ni dans « ta moyenne ».
- En bas : ta journée, ta série, tes 10 derniers matchs, ton rang et les RR qui manquent, solo ou en groupe.

Les stats viennent de la même base que l'écran Stats (HenrikDev + historique local) : compétition si la partie
est classée (tous modes s'il y a moins de 3 matchs classés sur la map). Aucun pseudo de joueur n'est affiché.

## Commentaires (touche M)

De petites alertes apparaissent en haut à gauche du dashboard et disparaissent seules, sans rien bloquer
(2 au plus à l'écran). Touche M pour les couper ou les remettre.

Chaque alerte s'affiche aussi en grand sur l'écran du boîtier, par-dessus ce qui y tourne (paroles,
image, audio…), le temps de l'alerte : `panel_alerts.py`, branché dans `launcher.py` sur l'envoi des frames,
et la route POST `/api/valorant/alert`. Il faut que la page du dashboard soit ouverte (c'est elle qui
décide des alertes). Police : Bahnschrift (Windows 10 et 11), sinon Arial gras.

Catalogue de commentaires (`Q` dans `ui/valorant/alertes_catalogue.js`). Le petit titre dit ce qui se passe
(« ACE », « Clutch 1v3 », « Leur éco »…). Couleurs : blanc (bien), rouge (aïe), orange (PC),
doré (énorme : ace, gros clutch, MVP, note S, remontada, rank up, série de 5 victoires).

### Le moteur : quoi et quand

En escarmouche, un changement de score observé ouvre une fenêtre de 4,5 s pour une carte de 3 s. Les annonces couvrent une série de 3 ou 5 manches, une série adverse interrompue (au moins 3) et une égalisation après au moins 2 manches de retard. Un saut de score réinitialise la série. Le récap du duel utilise le score et les éliminations/morts de la partie terminée, même avec le filtre compétition actif.

Les cartes en attente expirent aussi au changement de score, de match ou de phase du client. Le boîtier affiche directement la carte choisie. En compétition, le passage de 11–12 à 12–12 signale la balle de match sauvée.

- Quoi : chaque alerte a un score. Base selon le type (doré 90, bien ou aïe 60, PC 50, neutre 40),
  -25 pour une alerte mineure, +10 pour une alerte en direct. On retire l'attente (1 point par seconde
  pour une alerte en direct, 0,15 sinon) et la lassitude (8 points par alerte du même type déjà
  montrée, 30 au plus). Quand une place se libère, la meilleure passe. Même type : 90 s d'écart au
  moins, sauf les dorées.
- Quand : pendant une manche, tant que tu es en vie et en pleine action, seules les alertes urgentes
  passent (clutch en cours). Le reste attend un moment calme : phase d'achat (35 s après chaque
  changement de score), menu d'achat ouvert, mort (tu regardes un coéquipier), ou hors partie.
  3 alertes au plus par phase d'achat (sauf dorées). Écart : 5 s quand plusieurs attendent en phase
  d'achat, 7 s sinon, 2 s pour une urgente.
- Péremption : alertes en direct, le délai donné (10 s pour le clutch en cours, 15 à 60 s pour le
  reste) ; sélection d'agent, jetées si la partie démarre avant ; en partie, 90 s ; dans les menus, 4 min.
  File de 8 au plus : la moins bonne laisse sa place.
- Fin de match : toutes les alertes possibles sont rassemblées, seules les 4 plus fortes passent.
- Phrases : tirées sans remise dans chaque liste, jamais deux fois la même à la suite.

### Les alertes

- En partie (score du client Riot) : manche pistolet, manche bonus gagnée ou perdue après un pistolet
  gagné, séries de 3, 5 ou 7 manches, mi-temps, balles de match, prolongation, remontada (4 manches de
  retard ou plus), avance envolée (5 manches d'avance ou plus, puis égalité).
- Début de partie : compo de ton équipe (pas de contrôleur, ou 3 duellistes ou plus).
- En partie (lecture de l'écran) :
  - pendant la manche : « clutch en cours » quand tu es seul en vie contre 2 ou plus ;
  - à la fin de la manche : clutch gagné, perdu (1v1, 1v2) ou gagné par la spike après ta mort,
    avantage gâché (3 joueurs d'avance ou plus, manche perdue), retournement (gagnée après avoir été
    menés de 2 ou plus), retake en défense, spike posée puis manche perdue, défense tenue au chrono,
    manche gagnée avec 20 PV ou moins, manche perdue contre leur éco, manche éclair gagnée ou perdue
    (finie par élimination en moins de 30 s d'action), arme sauvée, manche gagnée après ta mort ;
  - sur plusieurs manches : premier mort 3 ou 5 manches de suite, ultime plein au début de 3 ou 6
    manches de suite ;
  - tableau Tab de la manche : éco en face (moins de 7 500 crédits à cinq, hors pistol et
    prolongation), 2 ultimes prêts ou plus en face, 3 ou plus chez vous, 20 et 30 kills, top frag du
    serveur (à partir de la manche 10), 8 morts de plus que de kills, meilleur joueur du serveur chez
    eux (menace, avec son agent) ou chez vous (carry), à partir de 15 kills et 5 de plus que toi ;
  - menu d'achat : 8 000 crédits ou plus (pense au drop) ;
  - kill feed (voir plus bas, « Kill feed ») : pendant que tu es mort, « Vengé » (un allié tue ton
    tueur dans les 5 s) et « Bête noire » (le même joueur t'a tué 3 ou 5 fois) ; à la fin de la manche,
    ton 3K, 4K ou ace, puis un seul autre moment de tes kills, le plus rare d'abord : couteau, à
    travers un mur, premier sang, trade (tu tues dans les 5 s celui qui vient de tuer un allié), ton
    client (le même joueur tué 4 ou 6 fois), 3 ou 5 headshots de suite. Ton 4e kill de la manche fait
    flasher les LED en blanc, ton 5e (ace) les met en or (`led_fans.effet`, tout de suite).
- Au verrouillage de l'agent : ton main, ton meilleur agent, un agent rare, la combo agent × map, ta
  meilleure ou pire map.
- Après le match : ace, 4K, clutch 1v3 ou plus, MVP du match ou de l'équipe, note de perf S ou D,
  dernier de l'équipe, victoire en prolongation, raclée, partie difficile, manches gagnées en éco,
  3 flawless ou plus, 5 first bloods ou plus, séries de victoires ou de défaites.
- Rang : rank up, derank, +25 RR ou plus, -25 RR ou moins.
- PC : GPU au-dessus de 83 °C, CPU au maximum, RAM presque pleine.
- Dans les menus : un « fun fact » tiré de tes stats toutes les 12 minutes, une pique entre 2 h et 6 h.

Lecture de l'écran pour les alertes : la page relit `/api/valorant/screen` chaque seconde pendant une
partie (même si l'écran En partie est caché). Une lecture des joueurs en vie ne compte que si la
suivante dit la même chose, pour qu'une erreur de lecture ne déclenche rien. La manche se conclut quand
le score du client Riot change ; une manche pas vue à l'écran ne donne aucune alerte.
Dès que le score lu à l'écran change (4 à 8 s avant le client Riot), la manche est marquée finie
(`r.over`) : l'écran de fin de manche ne compte plus. Le retournement demande au moins 1 joueur en vie
chez vous au pire moment (gagner à 0, c'est la spike : alerte à part).

### Vérifier les alertes (`verify_alerts.py`)

- `python verify_alerts.py` compare chaque alerte de `alerts_log.jsonl` à ce que l'écran a lu pendant la
  manche (`valorant_screen_log.jsonl`). `--jours 1` : seulement les dernières 24 h. `--tout` : affiche
  aussi les alertes justes.
- Vérifiées : Retournement (avec le « X contre Y » du texte), Clutch en cours, Clutch, Avantage gâché,
  Retake, Post-plant, Sans toi, Save, Éclair. Une alerte de fin de manche est comparée à la manche de son
  numéro et à celle d'avant (elle part souvent quand la suivante a commencé).
- Signale aussi les doublons : la même alerte affichée plusieurs fois dans une partie.
- Premier passage (1er décembre) : 23 justes, 1 fausse (retournement « 0 contre 2 », corrigé), 45 doublons.
  Les doublons tombent presque tous vers hh:mm:54 : une page du dashboard cachée, que Chrome ne fait
  tourner qu'une fois par minute, renvoie ses alertes en retard.
- Tests : `test_verify_alerts.py`.

## Lecture de l'écran (expérimental)

Ils ne touchent pas au jeu : ils lisent seulement des captures de l'écran, en 1920 × 1080.
Affichage : écran en partie (bandeau des vivants, économie, ultimes, ton HUD) et panel du boîtier,
voir « Écran en partie » et « Panel (cascade) ». Les idées de départ sont dans `VALORANT_ECRAN_DESIGN.md`.

Branchement dans `valorant_source.py` (fil `valorant_screen`) :
- Lit l'écran toutes les 0,5 s, seulement si la partie est en cours (`INGAME` côté client Riot)
  et que la fenêtre active s'appelle « VALORANT ». Sinon il attend 1 s, et libère la capture
  après 15 s sans partie.
- Réglage `screen_read` dans `valorant_config.json` (vrai par défaut) pour le couper.
- Les données vont dans la clé `screen` de `/api/valorant`, et seules dans `/api/valorant/screen` :
  `active`, `fresh` (lecture de moins de 3 s), `error`, `hud` (la dernière lecture, sans le tableau),
  `scoreboard` (dernier tableau Tab vu, avec `round` et `summary` par équipe), `match` et
  `rounds` (par manche du match en cours : argent et ultimes du dernier tableau vu).
- Le numéro de manche vient du score du client Riot, sinon du score lu à l'écran.
  Le score lu à l'écran change dès la fin de manche, 4 à 8 s avant celui du client Riot : c'est lui
  qui découpe les manches. Jusqu'au retour du 5 contre 5 de l'achat suivant (ou 25 s au plus), on est
  en « fin de manche » : les lectures et le tableau Tab comptent pour la manche finie (les crédits
  ennemis ne changent qu'au début de l'achat suivant).
- Stabilisation (`_screen_stabilize`, réglée sur la partie du 29/11 à 19h59) : une lecture isolée ne passe pas.
  - Vivants : une baisse doit être vue 2 fois de suite, une hausse de 1 (réanimation) 3 fois ; le retour
    à 5 n'est accepté qu'au début d'une manche ; toute autre hausse est rejetée (faux portraits).
  - Crédits : un changement doit être vu 2 fois de suite ; hors menu d'achat et hors début de manche,
    ils ne peuvent pas baisser (premier chiffre perdu : 1 500 lu 500 ou 1).
  - Ultime : un changement doit être vu 2 fois ; il ne redescend qu'à 0 (ultime lancé) ; un total qui
    change sans changement de joueur est rejeté (adopté après 6 lectures : autre coéquipier regardé).
  - Case illisible : la dernière valeur sûre est gardée 3 s. Plus de 5 s sans lecture : on repart de zéro.
  - Le journal garde les valeurs écartées dans `ecarte`.
- La lecture ne tourne que dans les parties à manches (`screen_round_mode`) : pas en deathmatch,
  team deathmatch, escarmouche…, ni quand un score dépasse 25 (scores de kills).
- Si `valo_hud` ne se charge pas (numpy ou Pillow absents), la lecture se coupe et `error` le dit.
  Pour la capture rapide, dxcam doit être installé pour le Python qui lance le launcher
  (`python3 -m pip install dxcam`).
- Journal `valorant_screen_rounds.json` : pour chaque match, le premier et le dernier tableau Tab lus à
  chaque manche (argent, ultimes ; ennemis : argent du début de manche). Écrit au plus toutes les 20 s,
  et dès que la partie s'arrête. 400 matchs gardés.
- Journal des événements `valorant_screen_log.jsonl` (réglage `screen_log`, vrai par défaut) : une ligne
  JSON par changement lu à l'écran, jamais par simple lecture, pour vérifier après coup que tout se tient.
  Pas besoin de Tab pour les vivants, la spike ou le score : ils sont lus à chaque image.
  - `match` : nouveau match ;
  - `hud` : quand le score, les vivants, la spike, le menu d'achat, le mode spectateur, tes crédits,
    le minimum à la manche suivante ou ton ultime changent (valeurs stabilisées ; le chrono seul ne
    compte pas), avec `score_riot` pour comparer au score lu à l'écran ;
  - `tab` : chaque tableau Tab différent du précédent, avec le résumé par équipe et la manche du tableau ;
  - `erreur` : quand la lecture échoue (une ligne par nouvelle erreur).
  Chaque ligne porte `t` (heure locale), `match` et `round`. Au-delà de 20 Mo, le fichier passe en
  `.jsonl.1` (un seul ancien gardé).
- Tests : `test_screen_reading_flow`, `test_screen_round_log`, `test_screen_events_log`,
  `test_screen_stabilize_ult_and_mode`,
  `test_panel_screen_view`, `test_screen_agents` et `test_hud_scoreboard_agents` dans `test_valorant_source.py`.

- `valo_hud.py` lit des zones fixes du HUD :
  - bandeau du haut : score, chrono (y compris « 26.34 » à décimales), spike posée (icône
    rouge à la place du chrono), joueurs en vie de chaque côté (les portraits des morts
    disparaissent, les vivants se serrent vers le centre) ;
  - bas de l'écran : vie, bouclier, munitions, crédits, points d'ultime (losanges turquoise
    sous le X, le premier chargé donne le total), compétences dispo (barres turquoise) ;
  - « tu regardes un coéquipier » (texte « SWITCH PLAYER » en bas à gauche) : le HUD montre
    alors la vie, les munitions et l'ultime du joueur regardé, pas les tiens ;
  - menu d'achat (repéré par le texte « MIN NEXT ROUND ») : tes crédits et le minimum à la
    prochaine manche.
  - Les chiffres sont comparés aux modèles de `valo_hud_glyphs.json` (vrais exemples du jeu,
    plus une police proche pour les chiffres jamais vus). Le nombre de trous départage 0 et 8.
    Les chiffres d'un nombre ont le même haut et le même bas : un morceau de décor collé au
    nombre rend la case vide plutôt qu'un faux chiffre. Une valeur douteuse donne `None`.
  - Chaque zone a une hauteur de chiffres connue (`EXPECTED_H`) : un effet visuel plus grand
    (traits blancs, reflets) ne peut pas servir de référence.
  - Vérifié sur 40 captures d'un vrai match (Swiftplay, 29/11) : tous les champs justes sauf
    4 chiffres laissés vides sur 282, aucun faux chiffre. Puis sur 81 captures jamais vues
    (autre agent, autre map) : un seul faux chiffre (score lu 7 à cause d'un effet blanc),
    corrigé depuis ; les 12 menus d'achat justes.
  - `python valo_hud.py --test image.png` lit une capture.
  - `python valo_hud.py --bench 60` mesure 2 lectures par seconde pendant 60 s (à lancer en
    partie) et écrit le résultat dans `valo_hud_bench.txt`.
  - `python valo_hud.py --learn image.png credits 2450` ajoute des modèles à partir d'une capture.
  - Capture : dxcam si installé (`pip install dxcam`, en mode BGRA, donc sans OpenCV), sinon
    mss, sinon Pillow. Une méthode qui plante passe à la suivante. Si l'image sort noire,
    passer Valorant en « Plein écran fenêtré ».
- `valo_capture.py` prend des captures pendant les parties pour régler le lecteur : Tab tenu,
  menu d'achat (B), fin de manche, spike posée, élimination (nombre de vivants qui change),
  toutes les 10 s, et F9 à la main. F10 met en pause. Les images vont dans `captures_valo/`
  (400 images et 2 Go au plus), avec `journal.jsonl` qui garde la lecture de chaque image.
- Tableau Tab (repéré par l'en-tête « ULTIMATE ») : pour les 10 joueurs, points d'ultime
  (« 6 / 8 » ou READY), K/D/A, crédits et agent ; ta ligne est repérée par son cadre jaune.
  - Agent : l'icône au début de chaque ligne (carré de 33 px à x = 572) est comparée aux images de
    `agents_icons/` réduites à la même taille, sur la silhouette de l'agent, luminosité ajustée (l'icône
    d'un joueur mort est assombrie). `valorant_source.screen_agents()` passe les 5 agents de chaque
    équipe d'après le client Riot : `valo_hud` cherche alors la meilleure répartition des 5 icônes.
    Sans cette liste, il garde l'agent le plus proche seulement s'il se détache du 2e (écart 0,01).
    Clé `agent` (slug : `kay-o`…) de chaque ligne, `None` si pas sûr.
  - Vérifié sur 12 tableaux de 2 matchs (29/11) : avec la liste, 120 lignes justes sur 120 ;
    sans la liste, aucune erreur mais 16 lignes laissées vides. Coût : environ 13 ms de plus par
    lecture, seulement quand Tab est ouvert.
  - Pour un nouvel agent : ajouter son image (fond transparent) dans `agents_icons/`, nommée par son slug.
  - Les crédits ennemis sont réels mais figés au début de la manche : ils ne baissent pas
    quand l'ennemi achète. Les crédits alliés bougent en direct.
  - Lecture sur le canal min(rouge, vert) : garde le texte blanc et le jaune de ta ligne,
    élimine les fonds turquoise et rouges. Bande serrée de 12 px par ligne.
  - `team_summary()` donne l'argent total et les ultimes prêts de chaque équipe.
  - Vérifié sur 13 tableaux (663 valeurs) : 3 cases vides, aucun faux chiffre ; sur un
    match jamais vu, 196 justes sur 204, 8 vides, aucun faux.
- Kill feed (en haut à droite) : `valo_killfeed.py`, lu par `valo_hud.read_frame` pendant la
  manche (pas au menu d'achat). Clé `killfeed` : une ligne par élimination affichée, de haut en bas.
  - Lignes : cases fixes de 34 px tous les 39 px à partir de y = 96 (10 cases ; une ligne garde sa case
    jusqu'à disparaître). La pointe entre les deux couleurs pleines (vert allié 102,194,169, rouge
    ennemi 240,92,86) donne la ligne et les équipes : tueur à gauche, victime à droite. Toutes les
    lignes finissent à x = 1899.
  - Formes blanches de la pointe vers la gauche : icônes de 24 x 24 (headshot, à travers un mur,
    comparées à leur dessin dans le fichier), puis l'arme, puis le nom du tueur. Le bord gauche de la
    ligne est 68 px avant le nom ; le portrait du tueur commence 1 px avant ce bord (64 x 34), celui
    de la victime finit à 1899 (retourné). Un nom collé au portrait (cheveux blancs de Jett) est
    recoupé plus finement. Une forme qui touche la pointe (graphique de perf par-dessus) : ligne écartée.
  - Toi : cadre jaune (231,236,119) autour du portrait du tueur (`moi: "tueur"`) ou de la victime
    (`"victime"`) ; petit portrait jaune à gauche de la ligne : tu as aidé (`aide`).
  - Même joueur : son nom s'écrit pareil des deux côtés ; la forme du texte est comparée (70 % de
    recouvrement au moins, même équipe). Marche aussi avec les noms cachés (le jeu écrit l'agent).
  - Agent : le portrait est comparé aux modèles de `killfeed_portraits/` (écart moyen sur le
    personnage, le fond aux couleurs des équipes est ignoré). 23 agents de départ (portraits découpés
    dans le jeu par le projet valoscribe, licence MIT, `LICENSE-valoscribe.txt`), nommés
    `<slug>_<allie|ennemi>.png`. Avec les 5 agents de chaque équipe du client Riot, seuls ceux-là
    sont essayés. Les autres agents s'apprennent en jouant, dans `killfeed_portraits/appris/` (hors
    git) : ton agent sur tes lignes (`valorant_source.screen_my_agent()`), et le seul agent d'une
    équipe sans modèle quand les 4 autres sont trop loin. Un portrait appris ne sert qu'une fois vu
    deux fois pareil (il prend alors `_ok` dans son nom), 3 au plus par agent et par couleur.
  - Arme : la forme est comparée aux icônes de valorant-api.com (armes et compétences), à télécharger
    une fois : `python3 valo_killfeed.py --icones` (dossier `killfeed_icons/`, hors git). Sans elles,
    `arme` reste `None`.
  - Une ligne n'est lue en entier (portraits, arme) qu'à sa première apparition : environ 25 ms par
    ligne avec la liste du client Riot ; ensuite 4 ms par image.
  - Vérifié sur les captures du 29/11 : 75 lignes lues sur 77 (2 cachées par le graphique de perf),
    équipes, toi, aide, headshot, mur et même joueur justes partout ; agents justes pour ceux qui ont
    un modèle de départ.
  - `valorant_source` suit la partie (`valo_killfeed.Suivi`) : une ligne vue deux lectures de suite
    devient une élimination, gardée dans `/api/valorant/screen` (`kills`, 150 au plus, remis à zéro à
    chaque partie ; `killfeed` = les lignes affichées) et notée au journal (`type: "kill"`). Chaque
    élimination dit ce qu'elle veut dire pour toi : `premier`, `serie`, `fois`, `hs_serie`, `venge`,
    `me_venge` (détail dans `Suivi`).
  - `python3 valo_killfeed.py --test image.png` lit une capture ; `--verifie` lit `captures_valo/`
    et fait une planche (`killfeed_verifie.png`, une ligne par élimination lue avec ce qui a été compris).
  - Les fiches de coaching ne changent pas : après le match, Riot donne déjà tous les kills.
- Pas encore lu : armes et boucliers du tableau.
