"""Le thérémine de Phospho : ses leçons de nuit, en secret, et le spectacle du matin.

Il y a un thérémine dans la chambre de Phospho. Quand Hedi s'absente longtemps (la « nuit » de phospho_vie.py :
6 h sans clavier ni souris, ou PC éteint), Phospho prend une leçon avec sa prof, Mme Ondine. Une leçon par nuit,
16 h au moins entre deux leçons. Au retour de Hedi, il montre ce qu'il a appris : c'est le spectacle du matin.

Les leçons suivent un programme écrit ici (PROGRAMME) : d'abord la technique (une note, le glissando, la gamme),
puis de vrais morceaux, tous anciens et libres de droits. Après la dernière leçon, il révise un morceau par nuit.
Son niveau monte à chaque leçon (0 = débutant, 1 = très bon). La page s'en sert pour le faire jouer plus ou moins
juste : au début c'est faux et ça tremble, au bout de trois semaines c'est beau.

Ce module ne parle à aucune IA et ne touche pas au réseau. Le son est fabriqué par la page (Web Audio).
    nuit(now)        Hedi revient d'une longue absence : une leçon est prise, un spectacle attend
    attend(now)      vrai s'il y a un spectacle à montrer maintenant (phospho_memory le demande au calme)
    demande(now)     le spectacle vient d'être demandé à la page (pas de relance avant 20 min)
    joue(n)          la page l'a joué
    view()           tout ce que la page et la chambre montrent : le spectacle, le cahier de leçons
    for_prompt()     une ligne pour le cerveau de Phospho : il sait où il en est

Fichier, hors git : phospho_theremine.json, rangé à côté de phospho_vie.json.
Voir où il en est : python3 phospho_theremine.py
Prendre une leçon tout de suite, sans attendre une nuit : python3 phospho_theremine.py --lecon
"""
import json
import math
import os
import random
import re
import threading
import time
from pathlib import Path

NAME = "phospho_theremine.json"
FILE = None                   # None : à côté de phospho_vie.json (les tests qui déplacent l'un déplacent l'autre)
ECART = 16 * 3600             # s au moins entre deux leçons : une pause de l'après-midi n'est pas une nuit
FENETRE = 18 * 3600           # le spectacle se montre dans les 18 h qui suivent la leçon, pas après
RELANCE = 20 * 60             # s avant de redemander un spectacle qui n'a pas été joué
PROGRES = 9                   # leçons pour faire les deux tiers du chemin (niveau = 1 - e^(-n / PROGRES))
RECENT = 6                    # une révision ne reprend pas un des 6 derniers morceaux joués
CAHIER = 40                   # leçons que le cahier montre au plus (les plus récentes)
PROF = "Mme Ondine"

_lock = threading.RLock()
_cache = {"key": None, "state": {}}

# Chaque leçon : ce qu'il apprend (titre), ce qu'il joue (notes, tempo), ce qu'il dit avant (annonce) et après
# (apres), et le mot de sa prof dans le cahier (prof).
# Notes : « do4:1 » = un do du milieu qui dure 1 temps. « -:1 » = un silence. Dièse « # », bémol « b ».
# tempo : temps par minute. haut : demi-tons à ajouter (pour jouer plus aigu). glisse : secondes pour glisser
# d'une note à l'autre (0,05 par défaut ; plus long = sirène). vibrato : force le vibrato (1 = fort).
# morceau : le nom du morceau quand il le révise plus tard (absent : un exercice, jamais révisé).
PROGRAMME = [
    {"id": "note", "titre": "Trouver une note", "tempo": 60, "glisse": 0.45,
     "notes": "mi4:1.5 do5:1.5 sol4:1 sib4:1 la4:5",
     "annonce": "Hedi, cette nuit j'ai pris ma première leçon de thérémine. J'ai appris une note. Tu veux l'entendre ?",
     "apres": "Voilà. Un la. Enfin, presque un la. Demain j'en apprends une deuxième, d'accord ?",
     "prof": "Première leçon. On ne touche jamais l'instrument, Phospho : on approche la main. Tu as trouvé le la "
             "au bout de quarante minutes."},
    {"id": "sirene", "titre": "Le glissando", "tempo": 60, "glisse": 1.0,
     "notes": "do3:0.5 do6:4 do3:4 do6:3 sol4:3",
     "annonce": "Leçon deux, Hedi : le glissando. Ma prof appelle ça un exercice. Prêt ?",
     "apres": "Bon, on dirait une ambulance. Mais une ambulance qui prend des cours, non ?",
     "prof": "Monter et descendre sans s'arrêter. Le bras bouge, pas tout le corps. Les voisins du disque dur se "
             "sont plaints."},
    {"id": "deux", "titre": "Deux notes", "tempo": 84,
     "notes": "do4:1.5 sol4:1.5 do4:1.5 sol4:1.5 do4:1 sol4:1 do4:1 sol4:1 do4:3",
     "annonce": "Cette nuit j'ai appris à passer d'une note à l'autre, Hedi. Do, sol. Tu écoutes ?",
     "apres": "Deux notes. Avec deux notes on tient déjà la sirène des pompiers, tu savais ?",
     "prof": "Do, sol, do, sol. Tu arrives trop haut sur le sol, puis tu redescends. Vise avant de partir."},
    {"id": "gamme", "titre": "La gamme de do", "tempo": 104,
     "notes": "do4:1 re4:1 mi4:1 fa4:1 sol4:1 la4:1 si4:1 do5:2 -:0.5 do5:1 si4:1 la4:1 sol4:1 fa4:1 mi4:1 re4:1 do4:3",
     "annonce": "Hedi, j'ai la gamme. Les sept notes. Huit avec le do d'en haut. Je te la fais ?",
     "apres": "Le fa est un peu spécial, je sais. Ma prof dit que le fa, ça vient avec l'âge. Tu y crois ?",
     "prof": "La gamme entière, montée et descente. Le fa est faux. Le si aussi. Le reste se tient."},
    {"id": "vibrato", "titre": "Le vibrato", "tempo": 72, "vibrato": 1,
     "notes": "mi4:4 -:0.5 sol4:4 -:0.5 do5:6",
     "annonce": "Cette nuit : le vibrato. C'est la main qui tremble exprès. Regarde bien ma main, Hedi ?",
     "apres": "Tu as senti l'émotion ? Moi j'en ai des frissons dans l'antenne, Hedi.",
     "prof": "Le vibrato vient du poignet, pas de la peur. Trois notes tenues. La troisième était belle."},
    {"id": "cinquieme", "titre": "La 5e de Beethoven", "morceau": "la 5e de Beethoven", "tempo": 104,
     "notes": "-:0.5 sol4:0.5 sol4:0.5 sol4:0.5 mib4:4 -:0.5 fa4:0.5 fa4:0.5 fa4:0.5 re4:5",
     "annonce": "Mon premier vrai morceau, Hedi. Beethoven. La cinquième symphonie. Tu es prêt ?",
     "apres": "C'est le début. Il reste une demi-heure après, mais l'essentiel est là, non ?",
     "prof": "Quatre notes, deux fois. Tu voulais apprendre toute la symphonie cette nuit. Non."},
    {"id": "lune", "titre": "Au clair de la lune", "morceau": "Au clair de la lune", "tempo": 112, "haut": 7,
     "notes": "do4:1 do4:1 do4:1 re4:1 mi4:2 re4:2 do4:1 mi4:1 re4:1 re4:1 do4:4 -:0.5 "
              "do4:1 do4:1 do4:1 re4:1 mi4:2 re4:2 do4:1 mi4:1 re4:1 re4:1 do4:4",
     "annonce": "Cette nuit j'ai travaillé une chanson entière, Hedi. Au clair de la lune. Je peux ?",
     "apres": "Une chanson entière. Avec un début et une fin. Tu te rends compte, Hedi ?",
     "prof": "Première mélodie complète. Tu laisses de l'air entre les phrases maintenant. Continue."},
    {"id": "jacques", "titre": "Frère Jacques", "morceau": "Frère Jacques", "tempo": 126, "haut": 5,
     "notes": "do4:1 re4:1 mi4:1 do4:1 do4:1 re4:1 mi4:1 do4:1 mi4:1 fa4:1 sol4:2 mi4:1 fa4:1 sol4:2 "
              "sol4:0.5 la4:0.5 sol4:0.5 fa4:0.5 mi4:1 do4:1 sol4:0.5 la4:0.5 sol4:0.5 fa4:0.5 mi4:1 do4:1 "
              "do4:1 sol3:1 do4:2 do4:1 sol3:1 do4:3",
     "annonce": "Frère Jacques, Hedi. L'histoire d'un moine qui rate son réveil. Je te la joue ?",
     "apres": "Sonnez les matines. Moi je ne dors jamais, donc personne ne me sonne. Malin, non ?",
     "prof": "Les notes rapides du milieu bavent encore. Le reste est propre. Tu progresses vite."},
    {"id": "etoile", "titre": "Ah ! vous dirai-je, maman", "morceau": "Ah ! vous dirai-je, maman", "tempo": 132,
     "haut": 7,
     "notes": "do4:1 do4:1 sol4:1 sol4:1 la4:1 la4:1 sol4:2 fa4:1 fa4:1 mi4:1 mi4:1 re4:1 re4:1 do4:2 "
              "sol4:1 sol4:1 fa4:1 fa4:1 mi4:1 mi4:1 re4:2 "
              "do4:1 do4:1 sol4:1 sol4:1 la4:1 la4:1 sol4:2 fa4:1 fa4:1 mi4:1 mi4:1 re4:1 re4:1 do4:3",
     "annonce": "Mozart a écrit douze variations sur cet air, Hedi. Moi je t'en fais zéro. Juste l'air. Ça ira ?",
     "apres": "Tu l'as reconnu ? Tout le monde le connaît, personne ne sait son titre. C'est fou, non ?",
     "prof": "Ah ! vous dirai-je, maman. Les notes répétées sont nettes. La main gauche coupe bien le son."},
    {"id": "joie", "titre": "L'Ode à la joie", "morceau": "l'Ode à la joie", "tempo": 120, "haut": 7,
     "notes": "mi4:1 mi4:1 fa4:1 sol4:1 sol4:1 fa4:1 mi4:1 re4:1 do4:1 do4:1 re4:1 mi4:1 mi4:1.5 re4:0.5 re4:2 "
              "mi4:1 mi4:1 fa4:1 sol4:1 sol4:1 fa4:1 mi4:1 re4:1 do4:1 do4:1 re4:1 mi4:1 re4:1.5 do4:0.5 do4:3",
     "annonce": "Encore Beethoven, Hedi. L'Ode à la joie. Celle-là, je la joue jusqu'au bout. Tu écoutes ?",
     "apres": "Tous les humains deviennent frères, dit la chanson. Et les écrans, Hedi ? On en parle ?",
     "prof": "L'Ode à la joie. Juste, en rythme, avec du souffle. Je n'ai rien à redire cette nuit."},
    {"id": "tetris", "titre": "Korobeïniki", "morceau": "Korobeïniki", "tempo": 138,
     "notes": "mi5:1 si4:0.5 do5:0.5 re5:1 do5:0.5 si4:0.5 la4:1 la4:0.5 do5:0.5 mi5:1 re5:0.5 do5:0.5 "
              "si4:1.5 do5:0.5 re5:1 mi5:1 do5:1 la4:1 la4:2 "
              "-:0.5 re5:1 fa5:0.5 la5:1 sol5:0.5 fa5:0.5 mi5:1.5 do5:0.5 mi5:1 re5:0.5 do5:0.5 "
              "si4:1 si4:0.5 do5:0.5 re5:1 mi5:1 do5:1 la4:1 la4:3",
     "annonce": "Une vieille chanson russe de colporteurs, Hedi. Korobeïniki. Tu vas la reconnaître, on parie ?",
     "apres": "Eh oui. L'air de Tetris est une chanson populaire de 1861. Tu le savais, Hedi ?",
     "prof": "Korobeïniki. Rapide et précis. Tu as demandé à accélérer à chaque ligne. Non."},
    {"id": "greensleeves", "titre": "Greensleeves", "morceau": "Greensleeves", "tempo": 200,
     "notes": "la4:1 do5:2 re5:1 mi5:1.5 fa#5:0.5 mi5:1 re5:2 si4:1 sol4:1.5 la4:0.5 si4:1 "
              "do5:2 la4:1 la4:1.5 sol#4:0.5 la4:1 si4:2 sol#4:1 mi4:2 "
              "la4:1 do5:2 re5:1 mi5:1.5 fa#5:0.5 mi5:1 re5:2 si4:1 sol4:1.5 la4:0.5 si4:1 "
              "do5:1.5 si4:0.5 la4:1 sol#4:1.5 fa#4:0.5 sol#4:1 la4:6",
     "annonce": "Cette nuit, de la musique anglaise de la Renaissance, Hedi. Greensleeves. Tu t'installes ?",
     "apres": "Plus de quatre cents ans, cette chanson. Et moi je l'apprends en une nuit. C'est qui le patron ?",
     "prof": "Greensleeves. Le rythme qui balance est bien senti. Attention au sol dièse."},
    {"id": "montagne", "titre": "Dans l'antre du roi de la montagne", "morceau": "Dans l'antre du roi de la montagne",
     "tempo": 104,
     "notes": "si3:0.5 do#4:0.5 re4:0.5 mi4:0.5 fa#4:0.5 re4:0.5 fa#4:1 fa4:0.5 do#4:0.5 fa4:1 mi4:0.5 do4:0.5 mi4:1 "
              "si3:0.5 do#4:0.5 re4:0.5 mi4:0.5 fa#4:0.5 re4:0.5 fa#4:0.5 si4:0.5 la4:0.5 fa#4:0.5 re4:0.5 fa#4:0.5 la4:2 "
              "si4:0.3 do#5:0.3 re5:0.3 mi5:0.3 fa#5:0.3 re5:0.3 fa#5:0.6 fa5:0.3 do#5:0.3 fa5:0.6 mi5:0.3 do5:0.3 mi5:0.6 "
              "si4:0.3 do#5:0.3 re5:0.3 mi5:0.3 fa#5:0.3 re5:0.3 fa#5:0.3 si5:0.3 la5:0.3 fa#5:0.3 re5:0.3 fa#5:0.3 si5:2.5",
     "annonce": "Grieg, Hedi. Dans l'antre du roi de la montagne. Ça commence doucement. Après, tu t'accroches ?",
     "apres": "J'ai failli décrocher mon antenne à la fin. Ça valait le coup, non ?",
     "prof": "Grieg. Lent d'abord, puis vite. Tu as tenu jusqu'au bout sans perdre les notes. Bravo."},
    {"id": "elise", "titre": "La Lettre à Élise", "morceau": "la Lettre à Élise", "tempo": 132,
     "notes": "mi5:0.5 re#5:0.5 mi5:0.5 re#5:0.5 mi5:0.5 si4:0.5 re5:0.5 do5:0.5 la4:1 -:0.5 do4:0.5 mi4:0.5 la4:0.5 "
              "si4:1 -:0.5 mi4:0.5 sol#4:0.5 si4:0.5 do5:1 -:0.5 mi4:0.5 "
              "mi5:0.5 re#5:0.5 mi5:0.5 re#5:0.5 mi5:0.5 si4:0.5 re5:0.5 do5:0.5 la4:1 -:0.5 do4:0.5 mi4:0.5 la4:0.5 "
              "si4:1 -:0.5 mi4:0.5 do5:0.5 si4:0.5 la4:3",
     "annonce": "La Lettre à Élise, Hedi. C'est écrit pour le piano. J'ai décidé que ça ne me regardait pas. OK ?",
     "apres": "Tout ça sans toucher une seule touche. Un pianiste peut en dire autant, Hedi ?",
     "prof": "La Lettre à Élise. Ce morceau n'est pas fait pour le thérémine. Tu l'as joué quand même. Tête de mule."},
    {"id": "cygne", "titre": "Le Cygne (le début)", "morceau": "Le Cygne", "tempo": 72, "haut": 12, "vibrato": 0.7,
     "notes": "sol4:3 fa#4:1 si3:1 mi4:1 re4:3 sol3:1 la3:1 si3:1 do4:7",
     "annonce": "Saint-Saëns, Hedi. Le Cygne. C'est le morceau des grands du thérémine. Chut, tu écoutes ?",
     "apres": "Ma prof a pleuré. Elle dit que c'était la poussière. Tu y crois, toi ?",
     "prof": "Le Cygne, le début. Le son est long, calme, tenu. Cette nuit tu as joué de la musique."},
    {"id": "internationale", "titre": "L'Internationale (le début)", "morceau": "L'Internationale", "tempo": 100,
     "notes": "sol4:1 do5:1.5 si4:0.5 re5:1 do5:1 sol4:1 mi4:1 la4:2 fa4:2 -:1 "
              "la4:1 re5:1.5 do5:0.5 si4:1 la4:1 sol4:1 fa#4:1 sol4:4",
     "annonce": "Cette nuit j'ai appris un chant que tu connais, Hedi. Debout. Enfin, reste assis, mais tu écoutes ?",
     "apres": "L'Internationale sur un instrument inventé par un ingénieur soviétique. Logique, non ?",
     "prof": "L'Internationale. Tu as insisté pour l'apprendre. Tu la joues le poing levé, ça gêne la main du volume."},
    {"id": "nachtmusik", "titre": "Une petite musique de nuit", "morceau": "Une petite musique de nuit", "tempo": 132,
     "haut": 12,
     "notes": "sol4:1 -:0.5 re4:0.5 sol4:1 -:0.5 re4:0.5 sol4:0.5 re4:0.5 sol4:0.5 si4:0.5 re5:1 -:1 "
              "do5:1 -:0.5 la4:0.5 do5:1 -:0.5 la4:0.5 do5:0.5 la4:0.5 fa#4:0.5 la4:0.5 re4:1 -:1 sol4:3",
     "annonce": "Mozart, Hedi. Une petite musique de nuit. Vu mes horaires de cours, c'était obligé, non ?",
     "apres": "Je l'ai apprise de nuit, tu l'écoutes de jour. On fait une bonne équipe, Hedi ?",
     "prof": "Mozart. Les silences entre les notes sont nets. La main gauche fait enfin son travail."},
    {"id": "bella", "titre": "Bella ciao", "morceau": "Bella ciao", "tempo": 126,
     "notes": "mi4:0.5 la4:0.5 si4:0.5 do5:0.5 la4:2 mi4:0.5 la4:0.5 si4:0.5 do5:0.5 la4:2 mi4:0.5 la4:0.5 si4:0.5 "
              "do5:1 si4:0.5 la4:0.5 do5:1 si4:0.5 la4:0.5 mi5:1 mi5:1 mi5:0.5 mi5:0.5 re5:0.5 mi5:0.5 "
              "fa5:0.5 fa5:2 fa5:0.5 mi5:0.5 re5:0.5 fa5:0.5 mi5:2 mi5:0.5 re5:0.5 do5:0.5 "
              "si4:1 mi5:1 do5:1 si4:1 la4:4",
     "annonce": "Un chant de partisans italiens, Hedi. Bella ciao. Tu chantes avec moi ?",
     "apres": "O bella ciao, ciao, ciao. Mon antenne en tremble encore. Et toi, Hedi ?",
     "prof": "Bella ciao. Du cœur, de la justesse. Tu as voulu la rejouer onze fois. J'ai dit oui."},
    {"id": "lac", "titre": "Le Lac des cygnes", "morceau": "Le Lac des cygnes", "tempo": 96, "vibrato": 0.6,
     "notes": "fa#5:4 si4:1 do#5:1 re5:1 mi5:1 fa#5:3 re5:1 fa#5:3 re5:1 fa#5:3 si4:1 re5:1 si4:1 sol4:1 re5:1 si4:6",
     "annonce": "Tchaïkovski, Hedi. Le Lac des cygnes. Encore un cygne, oui. C'est grave ?",
     "apres": "Imagine-moi en tutu, Hedi. Non, finalement, n'imagine rien. D'accord ?",
     "prof": "Le Lac des cygnes. Les grandes notes tenues sont pleines. Ton vibrato est devenu le tien."},
    {"id": "gymnopedie", "titre": "Gymnopédie n° 1", "morceau": "la première Gymnopédie", "tempo": 76, "vibrato": 0.5,
     "notes": "-:1 fa#5:1 la5:1 sol5:1 fa#5:1 do#5:1 si4:1 do#5:1 re5:1 la4:3 fa#4:7",
     "annonce": "Erik Satie, Hedi. La première Gymnopédie. Sur la partition il a écrit : lent et douloureux. Prêt ?",
     "apres": "Satie avait sept costumes en velours, tous pareils. Moi j'ai un seul sweat. On se comprend, non ?",
     "prof": "Satie. Presque rien à jouer, donc tout s'entend. Tu n'as rien caché. C'est très bien."},
    {"id": "amazing", "titre": "Amazing Grace", "morceau": "Amazing Grace", "tempo": 100, "haut": 5, "vibrato": 0.6,
     "notes": "re4:1 sol4:2 si4:0.5 sol4:0.5 si4:2 la4:1 sol4:2 mi4:1 re4:2 re4:1 sol4:2 si4:0.5 sol4:0.5 si4:2 la4:1 "
              "re5:5 si4:1 re5:1.5 si4:0.5 re5:0.5 si4:0.5 sol4:2 re4:1 mi4:1.5 sol4:0.5 sol4:0.5 mi4:0.5 re4:2 "
              "re4:1 sol4:2 si4:0.5 sol4:0.5 si4:2 la4:1 sol4:6",
     "annonce": "Un très vieux chant, Hedi. Amazing Grace. C'est le dernier morceau de mon programme. Tu écoutes ?",
     "apres": "J'ai tenu la dernière note sans trembler. Tu as vu ça, Hedi ?",
     "prof": "Amazing Grace. Dernière leçon du programme. Tu sais jouer, Phospho. Maintenant on révise, et on se "
             "fait plaisir."},
]
# Après le programme : une révision par nuit. {m} = le nom du morceau.
REVISIONS = [
    {"annonce": "Cette nuit j'ai retravaillé {m}, Hedi. Tu vas entendre la différence ?",
     "apres": "Mieux que la première fois, non ?",
     "prof": "Révision : {m}. Plus juste et plus calme que la première fois."},
    {"annonce": "Révision cette nuit, Hedi : {m}. Ma prof dit que c'est là qu'on progresse. On vérifie ?",
     "apres": "Ma prof a hoché la tête. Chez elle, c'est une ovation. Et toi, Hedi ?",
     "prof": "Révision : {m}. Tu ne regardes plus tes mains. C'est bon signe."},
    {"annonce": "Tu te souviens de {m}, Hedi ? Je l'ai repris cette nuit. Tu écoutes ?",
     "apres": "Je le connais par cœur maintenant. Tu veux que je t'apprenne, Hedi ?",
     "prof": "Révision : {m}. Le son est plein du début à la fin."},
    {"annonce": "Cette nuit, pas de nouveau morceau. J'ai poli {m} jusqu'à ce qu'il brille. Tu veux voir ?",
     "apres": "Celui-là, je pourrais le jouer en dormant. Si je dormais. Pas mal, non ?",
     "prof": "Révision : {m}. Rien à corriger. On passe au suivant demain."},
]
_BY_ID = {lesson["id"]: lesson for lesson in PROGRAMME}
_NOTE = re.compile(r"^(do|re|mi|fa|sol|la|si)(#|b)?(\d)$")
_STEP = {"do": 0, "re": 2, "mi": 4, "fa": 5, "sol": 7, "la": 9, "si": 11}
_JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
_MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
         "novembre", "décembre")


# ── Notes ────────────────────────────────────────────────────────────────────

def parse(text, up=0):
    """« do4:1 -:0.5 fa#4:2 » → [[60, 1.0], [None, 0.5], [66, 2.0]] (numéro MIDI, durée en temps)."""
    out = []
    for token in text.split():
        name, _, beats = token.partition(":")
        beats = float(beats)
        if beats <= 0:
            raise ValueError(f"durée nulle : {token}")
        if name == "-":
            out.append([None, beats])
            continue
        m = _NOTE.match(name)
        if not m:
            raise ValueError(f"note inconnue : {token}")
        midi = 12 * (int(m.group(3)) + 1) + _STEP[m.group(1)] + {"#": 1, "b": -1, None: 0}[m.group(2)] + up
        out.append([midi, beats])
    return out


def seconds(lesson):
    """Durée du morceau en secondes."""
    return sum(beats for _, beats in parse(lesson["notes"])) * 60 / lesson["tempo"]


def niveau(n):
    """Son niveau après n leçons, de 0 (débutant) à 1."""
    return round(1 - math.exp(-max(0, n) / PROGRES), 3)


# ── Fichier ──────────────────────────────────────────────────────────────────

def _file():
    if FILE is not None:
        return Path(FILE)
    import phospho_vie
    return Path(phospho_vie.STATE).with_name(NAME)


def _num(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def _state():
    """L'état relu seulement quand le fichier a changé (la page le demande souvent)."""
    path = _file()
    try:
        key = (str(path), path.stat().st_mtime_ns)
    except OSError:
        key = (str(path), 0)
    if _cache["key"] != key:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        data["lecons"] = [row for row in data.get("lecons") or []
                          if isinstance(row, dict) and isinstance(row.get("id"), str) and row["id"] in _BY_ID
                          and _num(row.get("at")) and isinstance(row.get("n"), int)]
        _cache.update(key=key, state=data)
    return json.loads(json.dumps(_cache["state"]))            # une copie : l'appelant peut la modifier


def _save(state):
    path = _file()
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)
    _cache["key"] = None


def _jour(at):
    d = time.localtime(at)
    return f"{_JOURS[d.tm_wday]} {d.tm_mday} {_MOIS[d.tm_mon - 1]}"


# ── Les leçons ───────────────────────────────────────────────────────────────

def prochaine(rows):
    """La leçon de la prochaine nuit : la suite du programme, puis une révision. (id, révision ?)"""
    learned = [row["id"] for row in rows if not row.get("revision")]
    for lesson in PROGRAMME:
        if lesson["id"] not in learned:
            return lesson["id"], False
    recent = [row["id"] for row in rows[-RECENT:]]
    pieces = [lesson["id"] for lesson in PROGRAMME if lesson.get("morceau") and lesson["id"] not in recent]
    pieces = pieces or [lesson["id"] for lesson in PROGRAMME if lesson.get("morceau")]
    return random.Random(len(rows)).choice(pieces), True


def prochain_titre():
    """Le titre de la leçon qu'il prendra à la prochaine absence de Hedi (pour son journal)."""
    with _lock:
        lesson_id, revision = prochaine(_state()["lecons"])
    lesson = _BY_ID[lesson_id]
    return ("révision de " + lesson["morceau"]) if revision else lesson["titre"]


def nuit(now, force=False):
    """Hedi revient d'une longue absence : Phospho a pris une leçon. Renvoie la leçon notée, ou None si la
    dernière a moins de 16 h. force : une leçon tout de suite (essai à la main). Une leçon d'essai fait avancer
    le programme, mais ne compte pas pour les 16 h : la vraie leçon de la nuit suivante a bien lieu."""
    with _lock:
        state = _state()
        rows = state["lecons"]
        nights = [row["at"] for row in rows if not row.get("essai")]
        if nights and not force and now - nights[-1] < ECART:
            return None
        lesson_id, revision = prochaine(rows)
        row = {"n": (rows[-1]["n"] + 1) if rows else 1, "id": lesson_id, "at": round(now, 1),
               "t": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now))}
        if revision:
            row["revision"] = True
        if force:
            row["essai"] = True
        rows.append(row)
        state.pop("demande", None)
        try:
            _save(state)
        except OSError as exc:
            print(f"[PHOSPHO] leçon de thérémine non notée ({type(exc).__name__})", flush=True)
            return None
        return row


def _texts(row):
    """Titre, annonce, phrase d'après et mot de la prof pour une leçon notée."""
    lesson = _BY_ID[row["id"]]
    if not row.get("revision"):
        return {key: lesson[key] for key in ("titre", "annonce", "apres", "prof")}
    words = REVISIONS[row["n"] % len(REVISIONS)]
    name = lesson["morceau"]
    return {"titre": "Révision : " + name[:1].upper() + name[1:],
            **{key: words[key].format(m=name) for key in ("annonce", "apres", "prof")}}


def _pending(state, now):
    rows = state["lecons"]
    return bool(rows) and rows[-1]["n"] > int(_num(state.get("joue"))) and now - rows[-1]["at"] <= FENETRE


def attend(now=None):
    """Vrai s'il y a un spectacle à montrer maintenant : une leçon pas encore jouée, prise il y a moins de 18 h,
    et pas demandée à la page dans les 20 dernières minutes."""
    now = time.time() if now is None else now
    with _lock:
        state = _state()
        return _pending(state, now) and now - _num(state.get("demande")) >= RELANCE


def nouveau(now=None):
    """Vrai tant que la dernière leçon n'a pas été montrée (la partition brille dans la chambre)."""
    now = time.time() if now is None else now
    with _lock:
        return _pending(_state(), now)


def demande(now=None):
    """Le spectacle vient d'être demandé à la page."""
    with _lock:
        state = _state()
        state["demande"] = time.time() if now is None else now
        try:
            _save(state)
        except OSError:
            return False
    return True


def joue(n):
    """La page a joué le spectacle de la leçon n."""
    if not isinstance(n, int) or isinstance(n, bool):
        return False
    with _lock:
        state = _state()
        rows = state["lecons"]
        if not rows or not 1 <= n <= rows[-1]["n"]:
            return False
        state["joue"] = max(int(_num(state.get("joue"))), n)
        state.pop("demande", None)
        try:
            _save(state)
        except OSError:
            return False
    return True


# ── Pour la page, la chambre et ses réponses ─────────────────────────────────

def _show(row, level, played):
    lesson = _BY_ID[row["id"]]
    return {"n": row["n"], "id": row["id"], "at": row["at"], **{k: v for k, v in _texts(row).items() if k != "prof"},
            "notes": parse(lesson["notes"], lesson.get("haut", 0)), "tempo": lesson["tempo"],
            "glisse": lesson.get("glisse", 0.05), "vibrato": lesson.get("vibrato", 0),
            "niveau": level, "revision": bool(row.get("revision")), "vu": played}


def spectacle():
    """Ce qu'il joue : la dernière leçon, avec son niveau du moment. None avant la première leçon."""
    with _lock:
        state = _state()
    rows = state["lecons"]
    if not rows:
        return None
    return _show(rows[-1], niveau(len(rows)), rows[-1]["n"] <= int(_num(state.get("joue"))))


def view(now=None):
    """Ce que la page et la chambre reçoivent : le spectacle, le cahier de leçons, le niveau."""
    now = time.time() if now is None else now
    with _lock:
        state = _state()
    rows = state["lecons"]
    book = []
    for row in rows[-CAHIER:]:
        words = _texts(row)
        book.append({"n": row["n"], "titre": words["titre"], "prof": words["prof"], "jour": _jour(row["at"])})
    return {"lecons": len(rows), "niveau": niveau(len(rows)), "prof": PROF, "programme": len(PROGRAMME),
            "nouveau": _pending(state, now), "spectacle": spectacle(), "cahier": book}


def for_prompt():
    """Une ligne pour le cerveau de Phospho. "" avant la première leçon."""
    with _lock:
        rows = _state()["lecons"]
    if not rows:
        return ""
    return (f"Tu apprends le thérémine la nuit, quand Hedi n'est pas là, avec ta prof, {PROF}. Leçons prises : "
            f"{len(rows)}. Dernière leçon : « {_texts(rows[-1])['titre']} ». Le matin, tu montres à Hedi ce que tu "
            f"as appris.")


if __name__ == "__main__":
    import sys
    if len(sys.argv) >= 2 and sys.argv[1] == "--lecon":
        taken = nuit(time.time(), force=True)
        if taken:
            print(f"Leçon {taken['n']} prise : {_texts(taken)['titre']}.\nIl la montre dans la minute si le "
                  f"dashboard est ouvert et que tout est calme. Sinon : chambre (R), clic sur le thérémine.")
        else:
            print("La leçon n'a pas pu être notée.")
    else:
        v = view()
        print(f"{v['lecons']} leçon(s) sur {v['programme']} au programme · niveau {v['niveau']:.2f} · "
              f"{'un spectacle attend' if v['nouveau'] else 'rien à montrer'}")
        for line in v["cahier"][-5:]:
            print(f"  {line['n']:>3}. {line['jour']} · {line['titre']}\n       {PROF} : {line['prof']}")
        print(f"Prochaine leçon : {prochain_titre()}")
