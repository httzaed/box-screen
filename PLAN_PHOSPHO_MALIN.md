# Phospho plus malin

Choisi par Hedi le 17 décembre : les 10 idées, dans l'ordre le plus simple et logique. Une étape à la fois, Hedi teste et commite entre deux.

## Fait

1. **Il réfléchit** (17 décembre). Une vraie question (« pourquoi », « tu penses quoi de ») va chez Claude, qui réfléchit et répond en 3 à 5 phrases. Il peut contredire Hedi.
2. **Il se souvient de toi** (17 décembre). Le carnet, `phospho_carnet.py`.
3. **Il surveille pour toi** (17 décembre). Rendu, téléchargement, température, appli : `phospho_surveille.py`. À vérifier avec un vrai rendu DaVinci (20 s sans grossir, est-ce assez ?).
4. **Tu lui apprends des ordres** (17 décembre). `phospho_ordres.py`, et les LED à la voix (`phospho_leds.py`). Ils partent aussi tout seuls : un pote reconnu, une heure, la fin d'un match. À vérifier avec Casse devant la caméra.
5. **Il voit ton écran** (17 décembre). `phospho_ecran.py`. Avec `qwen3-vl:8b-instruct`. À mesurer sur le PC : le temps de réponse, et si le 8b lit assez bien.
6. **Il a internet** (17 décembre). `phospho_internet.py`, 1 centime de dollar par recherche, 20 par jour au plus. Et « quelles fenêtres sont ouvertes ? » (`phospho_fenetres.py`).
7. **Il part en mission** (17 décembre). `phospho_missions.py`, 15 centimes de dollar et 3 par jour au plus, dossier dans sa chambre. Et la météo gratuite (`phospho_meteo.py`). À vérifier sur le PC : le prix et le temps d'une vraie mission.
9. **Il entend mieux** (17 décembre). Le début des phrases enchaînées n'est plus coupé, et les noms sont corrigés (`phospho_noms.py`). Reste à mesurer sur le PC : la liste des noms donnée à Whisper (`essai_oreilles.py`), éteinte en attendant.
10. **Il reconnaît les voix** (17 décembre). `phospho_qui.py`, `voix_empreinte.py`. À vérifier sur le PC : les scores de Hedi, et la voix de Cass.

## À faire, dans cet ordre

8. **Il fait des liens.** Matchs, musique, heures, pouls. Le code calcule, une remarque par semaine au plus, seulement si l'écart est net et sur assez de parties. Attendre d'avoir assez de mesures de pouls.

## À ne pas oublier

- Le local n'appelle pas d'outils (essai du 14 décembre) : il reçoit les données toutes prêtes, ou la question part chez Claude.
- Une transcription de 8,5 s de son a pris 31 s le 14 décembre à 21 h 26. À surveiller : sans doute la carte pleine.
