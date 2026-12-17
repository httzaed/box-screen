"""Refait les images de Skip sans son col et avec la tete plus large (17 decembre) : le corps, les tetes, les yeux, la main sur le coeur, le coucou, la danse, la tete qui hoche.
python refaire_cou.py            tout ; Ctrl+C arrete, la meme commande reprend ou elle en etait
python refaire_cou.py --retour   remet les images d avant dans skip/"""
import os,sys,glob,shutil,subprocess
O='o/piece/'; AV='o/avec_col/'; NOMS=('corps','tete','hoche','coeur','salut'); IMAGES=[f'../{n}.webp' for n in NOMS]+sorted(glob.glob('../pas??.webp'))
if '--retour' in sys.argv:
    L=glob.glob(AV+'webp/*.webp')
    if not L: sys.exit('rien a remettre')
    for f in L: shutil.copy2(f,'../'+os.path.basename(f))
    for f in glob.glob('../pas??i.webp'): os.remove(f)                          # les images d entre-deux n existent qu avec la tete large ; mouv_planche.py les remet
    print(len(L),'images remises dans skip/'); sys.exit()
os.makedirs(O,exist_ok=True)
if not os.path.exists(AV+'fait'):                                                # une seule fois : met de cote les images avec le col
    os.makedirs(AV+'webp',exist_ok=True)
    for f in IMAGES:
        if not os.path.exists(AV+'webp/'+os.path.basename(f)): shutil.copy2(f,AV+'webp/')
    for f in glob.glob(O+'*'):
        if os.path.basename(f).split('_')[0] in('c','a','h','hoche','pas','coeur','salut'): os.replace(f,AV+os.path.basename(f))
    open(AV+'fait','w').write('ok')
VT='18'; f=O+'largeur_tete.txt'                                                 # la largeur de tete des images deja calculees (LARGE dans tete.py)
if (open(f).read() if os.path.exists(f) else '')!=VT:
    L=[g for g in glob.glob(O+'*.exr') if os.path.basename(g).split('_')[0] in('c','h','hoche','pas','coeur','salut')]; os.makedirs('o/tete_fine',exist_ok=True)
    for g in L: os.replace(g,'o/tete_fine/'+os.path.basename(g))
    if L: print(len(L),'images avec la tete fine mises de cote, je les refais')
    open(f,'w').write(VT)
def lance(titre,*a):
    print('\n---',titre,flush=True)
    if subprocess.run([sys.executable,*a]).returncode: sys.exit('arrete ici. Relance la meme commande pour reprendre ; si ca recommence, envoie les dernieres lignes.')
lance('1/4 le corps et les 56 tetes','piece_fin.py')
lance('2/4 les yeux','piece_oeil.py')
lance('3/4 les gestes, la danse, la tete qui hoche','mouv_vite.py','3','coeur','salut','pas','hoche')
lance('4/4 je range le corps et les tetes','planche.py')
print('\nFINI. Recharge le dashboard.')
