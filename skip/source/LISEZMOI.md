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

Les images calculees vont dans `o/` et `cache/` (hors git). Le robot lui-meme est dans `tete.py` et `corps.py`.
