# Skip : refaire les images de la chambre

Les deux planches `skip/corps.webp` et `skip/tete.webp` viennent de ces scripts (Blender sans fenêtre : `pip install bpy opencv-python OpenEXR scikit-image`).
Ils ne servent pas au dashboard : il lit seulement les deux `.webp`.

1. `piece.py` : le point de vue (l'œil de la page, perspective 900 px), la place de Skip dans la pièce (`PX`, `PZ`), les lampes de chaque couche.
2. `piece_fin.py` : le corps, l'auréole, puis la tête sous 14 angles x 4 hauteurs. Environ 25 minutes.
3. `piece_oeil.py` : les yeux seuls (pour qu'il cligne). Environ 5 minutes.
4. `planche.py` : range tout dans les deux planches et écrit les repères de l'auréole (`SKIP_ANNEAU` dans `ui/chambre/skip.js`).

Les chemins `/home/claude/skip` et `/root/bs/skip` sont à changer en haut des scripts. Le robot lui-même est dans `tete.py` et `corps.py`.
