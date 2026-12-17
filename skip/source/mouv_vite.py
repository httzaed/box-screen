"""Lance plusieurs mouv_rendu.py en meme temps (la carte attend moins le processeur), montre l avancement, puis range les images.
python mouv_vite.py          3 rendus a la fois
python mouv_vite.py 6 pas    6 rendus a la fois, seulement la danse
Ctrl+C arrete tout ; relancer reprend ou il en etait."""
import subprocess,sys,time,os,glob
N=next((int(a) for a in sys.argv[1:] if a.isdigit()),3); RESTE=[a for a in sys.argv[1:] if not a.isdigit()]
D='o/brouillon' if 'brouillon' in RESTE else 'o/piece'; VOULUS=[a for a in RESTE if a!='brouillon']
COMBIEN=dict(pied=13,main=8,coeur=10,salut=13,pas=134,hoche=84); COMBIEN={k:v for k,v in COMBIEN.items() if not VOULUS or k in VOULUS}; TOTAL=sum(COMBIEN.values())
def faites(): return sum(len(glob.glob(f'{D}/{n}_*_'+('oeil' if n=='hoche' else 'cape')+'.exr')) for n in COMBIEN)
def lancer(lots):
    os.makedirs('o',exist_ok=True); P=[]
    for i in lots:
        f=open(f'o/rendu_{i}.log','w'); P.append((i,subprocess.Popen([sys.executable,'mouv_rendu.py',f'{i}/{N}',*RESTE],stdout=f,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'BELOW_NORMAL_PRIORITY_CLASS',0))))
        time.sleep(8)                                                  # pas tous au meme instant : ils lisent les memes pieces
    return P
if D=='o/piece' and 'pas' in COMBIEN and not os.path.exists(D+'/paume.txt'):     # 17 decembre, une seule fois : la main droite sortait du cadre sur ces images
    os.makedirs('o/avant_paume',exist_ok=True); os.makedirs(D,exist_ok=True)
    for i in range(20,41):
        for f in glob.glob(f'{D}/pas_{i}_*.exr'): os.replace(f,'o/avant_paume/'+os.path.basename(f))
    open(D+'/paume.txt','w').write('ok')
t0=time.time(); d0=faites(); P=[]
print(d0,'/',TOTAL,'deja faites,',N,'rendus a la fois',flush=True)
try:
    lots=list(range(1,N+1))
    for essai in range(3):
        if not lots or faites()>=TOTAL: break
        avant=-1; P=lancer(lots)
        while any(p.poll() is None for _,p in P):
            time.sleep(3); d=faites()
            if d!=avant:
                avant=d; v=(d-d0)/(time.time()-t0); print(f'{d} / {TOTAL}'+(f'   reste environ {max(1,round((TOTAL-d)/v/60))} min' if d-d0>=N else '   mise en route...'),flush=True)
        lots=[i for i,p in P if p.returncode]                          # un rendu plante : on relance sa part
        if lots: print('je relance la part',lots,'(details : o/rendu_N.log)',flush=True)
except KeyboardInterrupt:
    for _,p in P: p.kill()
    print('arrete. Relance la meme commande pour reprendre.'); sys.exit(1)
if faites()<TOTAL:
    print('il manque',TOTAL-faites(),'images. Relance la meme commande ; si ca recommence, envoie la fin de o/rendu_1.log'); sys.exit(1)
print('rendu fini, je range les images',flush=True); subprocess.run([sys.executable,'mouv_planche.py',*(['brouillon'] if 'brouillon' in RESTE else [])])
