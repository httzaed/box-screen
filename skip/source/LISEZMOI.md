# Skip : refaire les images de la chambre

Les planches `skip/corps.webp`, `skip/tete.webp` et `skip/geste.webp` viennent de ces scripts (Blender sans fenetre). Ils ne servent pas au
dashboard : il lit seulement les `.webp`. **C'est Hedi qui lance les rendus, sur sa 4090** (choix du 17 decembre) : lui donner la commande.

Tout se lance depuis ce dossier (`skip/source`), avec un environnement a part qui a `bpy opencv-python OpenEXR scikit-image scipy`.
`bpy` n'existe que pour une version precise de Python (3.13 pour bpy 5.3). `scene.py` prend la carte graphique (OptiX) si elle est la,
sinon le processeur ; la voie OptiX n'a pas encore ete essayee. Un rendu coupe reprend la ou il en etait.

1. `piece.py` : le point de vue (l'oeil de la page, perspective 900 px), la place de Skip dans la piece (`PX`, `PZ`), les lampes de chaque couche.
2. `piece_fin.py` : le corps, l'aureole, puis la tete sous 14 angles x 4 hauteurs. Environ 25 minutes sur un processeur.
3. `piece_oeil.py` : les yeux seuls (pour qu'il cligne). Environ 5 minutes.
4. `planche.py` : range tout dans les deux planches et ecrit les reperes de l'aureole (`SKIP_ANNEAU` dans `ui/chambre/skip.js`).
5. Le geste (il balaie sa main devant lui) : `geste_lib.py` (les poses du bras), `geste_rendu.py` (26 images, environ 20 minutes sur un
   processeur), puis `geste_planche.py` (ecrit `skip/geste.webp`). `SKB` dans `ui/chambre/skip_geste.js` a les memes mesures.

6. Il bouge et il danse (17 decembre) : `danse_lib.py` (la danse, 64 images en boucle sur 8 temps et 6 pour y entrer ; GESTES et PAS : un geste par temps), `mouv_lib.py` (pied,
   doigts, main sur le coeur, coucou), `mouv_rendu.py` (les petits mouvements, la danse `pas`, la tete qui hoche `hoche` ; `brouillon` pour aller vite, ou le nom d un mouvement), puis
   `mouv_planche.py` (tout en une fois et bien plus vite : `mouv_vite.py`, 3 rendus a la fois ; ecrit `skip/pied.webp`, `main.webp`, `coeur.webp`, `salut.webp` et `skip/pasaa.webp` a `pascr.webp`, `hoche.webp`, et les images d entre-deux de la danse, `pasaai.webp` a `pascli.webp`).
   Le pied a 13 images : 7 poses et 6 d entre-deux (`PIED_I`, fichiers `pied_0i`...). Regarder une pose sans rien casser : `mouv_essai.py danse:8 salut:7` (dans `o/piece/e_...exr`). Les zones sont aussi dans `SKM`
   (`ui/chambre/skip_mouv.js`), et `SKD.TETE` et `SKD_ENTRE` (`skip_danse.js`) gardent la place de la tete a chaque image de la danse : a refaire
   si la danse change.

7. Sans le col (17 decembre, demande de Hedi) : `refaire_cou.py` refait tout ce qui montre son cou, en une commande (`--retour` : les images d avant).
   Le cou n est plus dans l image du corps : il vient avec la tete. Ne pas le remettre dans `monter()` (piece_lib.py), sinon il y en a deux. La largeur de sa tete : `LARGE` a la fin de `tete.py` (1.18 ; changer aussi `VT` dans `refaire_cou.py`).

8. Skip de pres (17 decembre) : son visage plein ecran quand on garde le clic appuye sur lui (`ui/skip_pres/`). `pres_lib.py` (l oeil de trois quarts, les lampes, les pieces qui bougent),
   `pres_rendu.py` (le visage en 5 couches, l aureole, puis une suite de petites images par piece : la turbine de l oreille, la bague, les lames et la paupiere de chaque oeil ;
   `brouillon` : petit et vite, dans `o/pres_brouillon` ; `mesures` : ecrit seulement `o/pres/geo.json`), puis `pres_planche.py` (ecrit `skip/pres.webp`, `presa.webp`, `presm.webp`,
   et verifie les mesures `SKP` de `ui/skip_pres/skip_pres.js` ; il les y ecrit si elles ont change). La tete y est plus fine (`FIN` .0009 au lieu de .0013) : son maillage est calcule
   une fois (quelques minutes), puis garde dans `cache/`. Regarder le cadrage sans tout rendre : `pres_essai.py brouillon`, puis `pres_voir.py`. Un coin en vraie taille : `pres_coin.py x0 y0 x1 y1`.

L environnement de Hedi pour ces rendus : `~/skip-rendu` (Python 3.13). Depuis ce dossier : `~/skip-rendu/Scripts/python.exe mouv_rendu.py`.
`planche.py` et `geste_planche.py` ont besoin des images des etapes 2 a 5 ; `mouv_planche.py` seulement des siennes.

Les images calculees vont dans `o/` et `cache/` (hors git). Le robot lui-meme est dans `tete.py` et `corps.py`.
