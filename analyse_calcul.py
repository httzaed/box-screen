"""Analyse de la structure sonore d'un morceau entier. Tourne dans l'atelier IA (.phospho-ia, Python 3.12).

Appelé par `align_worker.py` (travail « analyse ») sur l'audio déjà téléchargé. Le reste du projet ne lit
que le résultat, rangé par `analyse_son.py` dans `analyses/`.

Ce que ça trouve :
1. La grille : chaque temps, et chaque début de mesure (4 temps par mesure, supposé).
2. La tonalité (majeur ou mineur).
3. Les parties : intro, couplet, refrain, pont, fin. Les noms sont devinés : deux parties qui se ressemblent
   ont la même lettre (A, B, C...), la lettre la plus forte qui revient est le refrain. Méthode : segmentation
   laplacienne (McFee et Ellis, 2014), limites posées sur les débuts de mesure.
4. Les moments forts : drops, montées avant un drop, coupures.
5. La batterie : kicks, caisses claires, charleys, lus sur la batterie seule (demucs).
6. L'énergie du morceau, seconde par seconde (0 à 1), et quelques mesures du son (basses, voix, brillance).

Toutes les heures sont en secondes depuis le début de l'audio analysé (la version YouTube `source`).
Il faut numpy, librosa et demucs (py -3.12 ia_setup.py analyse). Sans demucs, l'analyse se fait sur le mix
entier (moins précise pour la batterie). Test : python3 -m unittest test_analyse_calcul
"""
import numpy as np

VERSION = 1
SR = 22050              # Hz : fréquence de l'analyse
HOP = 512               # échantillons entre deux images (environ 23 ms)
HOP_GRILLE = 128        # plus fin pour les temps : avec 512, 120 BPM tombe entre deux images et sort à 117,5
NOTES = ["do", "do#", "ré", "mi♭", "mi", "fa", "fa#", "sol", "la♭", "la", "si♭", "si"]
# Profils de Krumhansl (poids de chaque note dans une tonalité majeure ou mineure)
MAJEUR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
MINEUR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])

PARTIE_MIN_MESURES = 4  # une partie dure au moins 4 mesures
DROP_SAUT = 0.2         # hausse d'énergie (échelle 0-1) entre les 4 mesures d'avant et les 4 d'après
COUPURE_NIVEAU = 0.35   # un temps plus faible que 35 % du niveau autour : coupure


# ── Lecture et séparation (demucs) ──────────────────────────────────────────

def charger(path, sr, canaux=1):
    """Décode un fichier audio avec ffmpeg (celui de l'atelier ; pas de ffprobe là-bas). Renvoie
    un tableau float32 (canaux, échantillons)."""
    import subprocess
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    done = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(path), "-f", "f32le",
                           "-ac", str(canaux), "-ar", str(sr), "-"], capture_output=True, creationflags=flags)
    if done.returncode != 0 or not done.stdout:
        raise RuntimeError("ffmpeg : " + (done.stderr.decode("utf-8", "replace").strip()[-200:] or "rien lu"))
    return np.frombuffer(done.stdout, dtype=np.float32).reshape(-1, canaux).T.copy()


def separer_stereo(path, *, device=None):
    import torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model
    if device is None:
        device = "cuda" if torch.cuda.is_available() else "cpu"
    materiel = torch.cuda.get_device_name() if device == "cuda" else "CPU"
    print(f"[Demucs] Séparation sur {materiel} ({device})", flush=True)
    model = get_model("htdemucs")
    model.eval()
    wav = torch.from_numpy(charger(path, model.samplerate, model.audio_channels))
    ref = wav.mean(0)
    centre, echelle = ref.mean(), ref.std() + 1e-8
    with torch.no_grad():
        sources = apply_model(model, ((wav - centre) / echelle)[None], shifts=0, split=True,
                              overlap=0.25, progress=False, device=device)[0]
    sources = sources * echelle + centre
    return wav, sources, list(model.sources), model.samplerate


def separer(path):
    import librosa
    try:
        wav, sources, noms, sr = separer_stereo(path)
    except Exception as exc:
        print(f"[Analyse] demucs indisponible, analyse sur le mix entier : {exc}", flush=True)
        return charger(path, SR)[0], None

    def mono(t):
        x = t.mean(0).cpu().numpy().astype(np.float32)
        return librosa.resample(x, orig_sr=sr, target_sr=SR)

    pistes = {nom: mono(sources[i]) for i, nom in enumerate(noms)}
    mix = mono(wav)
    n = min(len(mix), *(len(v) for v in pistes.values()))
    return mix[:n], {k: v[:n] for k, v in pistes.items()}


# ── Petits outils ───────────────────────────────────────────────────────────

def _db01(x, plancher=-40.0):
    """Niveau en dB ramené entre 0 (plancher) et 1 (le plus fort du morceau)."""
    db = 20 * np.log10(np.maximum(x, 1e-10) / (np.max(x) + 1e-10))
    return np.clip(1 - db / plancher, 0, 1)


def _par_temps(courbe, cadres):
    """Moyenne d'une courbe (une valeur par image) entre deux temps."""
    out = []
    for a, b in zip(cadres[:-1], cadres[1:]):
        seg = courbe[a:max(a + 1, b)]
        out.append(float(seg.mean()) if len(seg) else 0.0)
    return np.array(out)


def temps_distincts(temps, duree, sr=SR, hop=HOP):
    """Les temps qui ont chacun leur image : sans doublon, et aucun sur l'image de la fin du morceau.
    Sinon librosa.util.sync rend une colonne de moins que de temps et l'analyse plante."""
    cadres = np.floor(np.asarray(temps) * sr / hop).astype(int)
    avant = np.r_[-1, np.maximum.accumulate(cadres)[:-1]] if len(cadres) else cadres
    return temps[(cadres > avant) & (cadres < int(duree * sr / hop))]


def _bande(spec, freqs, lo, hi):
    return spec[(freqs >= lo) & (freqs < hi)].sum(axis=0)


def _arrondi(xs, n=3):
    return [round(float(x), n) for x in xs]


# ── Les parties de l'analyse ────────────────────────────────────────────────

def affiner(onset, tempo, sr=SR, hop=HOP_GRILLE):
    """Le tempo précis : pic de l'autocorrélation des attaques autour du tempo trouvé, entre deux images."""
    if not tempo or tempo <= 0:
        return tempo
    o = onset - onset.mean()
    ac = np.correlate(o, o, mode="full")[len(o) - 1:]
    lag = 60.0 * sr / (hop * tempo)
    lo, hi = max(2, int(lag * 0.9)), min(len(ac) - 2, int(np.ceil(lag * 1.1)))
    if hi <= lo:
        return tempo
    k = lo + int(np.argmax(ac[lo:hi + 1]))
    a, b, c = ac[k - 1], ac[k], ac[k + 1]
    pas = 0.5 * (a - c) / (a - 2 * b + c) if (a - 2 * b + c) != 0 else 0.0
    return float(60.0 * sr / (hop * (k + np.clip(pas, -0.5, 0.5))))


def grille(onset, sr=SR, hop=HOP_GRILLE):
    """Tempo et heures des temps, à partir de la courbe d'attaques."""
    import librosa
    # Le tempo d'abord, affiné entre deux pas de calcul (sinon 120 BPM sort à 117,5), puis les temps
    depart = float(np.atleast_1d(librosa.feature.tempo(onset_envelope=onset, sr=sr, hop_length=hop))[0])
    tempo, temps = librosa.beat.beat_track(onset_envelope=onset, sr=sr, hop_length=hop, units="time",
                                           trim=False, bpm=affiner(onset, depart, sr, hop))
    tempo = float(np.atleast_1d(tempo)[0])
    if len(temps) > 2:
        ecarts = np.diff(temps)
        stable = float(np.std(ecarts) / (np.mean(ecarts) + 1e-9))
        # La pente des temps (moindres carrés) : plus juste qu'une moyenne quand un temps est un peu décalé
        bons = np.abs(ecarts - np.median(ecarts)) < 0.25 * np.median(ecarts)
        if bons.sum() >= 4:
            tempo = float(60.0 / np.median(ecarts[bons]))
    else:
        stable = 1.0
    return tempo, np.asarray(temps, dtype=float), stable


def mesures(temps, kick, harmonie):
    """Le premier temps de chaque mesure (4 temps). kick et harmonie : une valeur par temps.
    On garde le décalage (0 à 3) où les kicks et les changements d'accord tombent le plus souvent."""
    if len(temps) < 8:
        return temps[::4], 0.0, 0
    def norm(v):
        v = np.asarray(v, dtype=float)
        return (v - v.mean()) / (v.std() + 1e-9)
    score = norm(kick) + norm(harmonie)
    par_decalage = np.array([score[p::4].mean() for p in range(4)])
    p = int(np.argmax(par_decalage))
    reste = np.delete(par_decalage, p)
    confiance = float(np.clip((par_decalage[p] - reste.max()) / 1.0, 0, 1))
    return temps[p::4], confiance, p


def tonalite(chroma):
    """La tonalité la plus proche du chroma moyen. Renvoie (nom, mode, confiance 0-1)."""
    moyen = chroma.mean(axis=1)
    scores = []
    for mode, profil in (("majeur", MAJEUR), ("mineur", MINEUR)):
        for t in range(12):
            scores.append((float(np.corrcoef(moyen, np.roll(profil, t))[0, 1]), t, mode))
    scores.sort(reverse=True)
    (s1, t, mode), (s2, _, _) = scores[0], scores[1]
    return f"{NOTES[t]} {mode}", mode, round(float(np.clip((s1 - s2) * 5, 0, 1)), 2)


def groupes(C, M, k_max=8):
    """Un groupe par temps (segmentation laplacienne de McFee et Ellis, 2014) : les temps qui se répètent
    ailleurs dans le morceau (même accords, même son) tombent dans le même groupe.
    C : harmonie par temps (CQT en dB), M : timbre par temps (MFCC). Renvoie une liste d'entiers."""
    import librosa
    import scipy.linalg
    import scipy.ndimage
    from scipy.sparse.csgraph import laplacian
    from sklearn.cluster import KMeans
    n = C.shape[1]
    R = librosa.segment.recurrence_matrix(C, width=3, mode="affinity", sym=True)
    Rf = librosa.segment.timelag_filter(scipy.ndimage.median_filter)(R, size=(1, 7))
    dist = np.sum(np.diff(M, axis=1) ** 2, axis=0)
    chemin = np.exp(-dist / (np.median(dist) + 1e-9))
    Rp = np.diag(chemin, k=1) + np.diag(chemin, k=-1)
    dp, dr = Rp.sum(axis=1), Rf.sum(axis=1)
    mu = dp.dot(dp + dr) / (np.sum((dp + dr) ** 2) + 1e-9)
    A = mu * Rf + (1 - mu) * Rp
    vals, vecs = scipy.linalg.eigh(laplacian(A, normed=True))
    vecs = scipy.ndimage.median_filter(vecs, size=(9, 1))
    # Nombre de groupes : le plus grand saut entre deux valeurs propres (entre 3 et k_max)
    k_max = min(k_max, n - 1)
    k = 3 + int(np.argmax(np.diff(vals[2:k_max + 1]))) if k_max > 3 else max(1, k_max)
    norme = np.cumsum(vecs ** 2, axis=1) ** 0.5
    X = vecs[:, :k] / (norme[:, k - 1:k] + 1e-9)
    return KMeans(n_clusters=k, n_init=10, random_state=0).fit_predict(X).tolist()


def decoupe(ids, idx_mesures, min_mesures=PARTIE_MIN_MESURES):
    """Les parties à partir des groupes par temps : une limite là où le groupe change, posée sur le début
    de mesure le plus proche ; une partie de moins de 4 mesures rejoint sa voisine.
    Renvoie [(premier temps, dernier temps + 1, groupe)]."""
    n = len(ids)
    if not n:
        return []
    mesures_ok = np.array(sorted(set(idx_mesures) | {0}))
    limites = [0]
    for i in range(1, n):
        if ids[i] != ids[i - 1]:
            j = int(mesures_ok[np.argmin(np.abs(mesures_ok - i))])
            if j > limites[-1]:
                limites.append(j)
    blocs = []
    for a, b in zip(limites, limites[1:] + [n]):
        g = max(set(ids[a:b]), key=ids[a:b].count)
        blocs.append([a, b, g])
    mini = 4 * min_mesures
    change = True
    while change and len(blocs) > 1:
        change = False
        for i, (a, b, g) in enumerate(blocs):
            if b - a < mini:
                if i == 0:
                    blocs[1][0] = a
                else:
                    blocs[i - 1][1] = b
                del blocs[i]
                change = True
                break
    fusion = [blocs[0]]
    for a, b, g in blocs[1:]:
        if g == fusion[-1][2]:
            fusion[-1][1] = b                   # deux morceaux du même groupe qui se suivent : une partie
        else:
            fusion.append([a, b, g])
    return [tuple(x) for x in fusion]


def etiquettes(blocs):
    """Une lettre par partie, dans l'ordre d'arrivée des groupes (A, B, C...)."""
    ordre = {}
    for _, _, g in blocs:
        ordre.setdefault(g, chr(65 + len(ordre)))
    return [ordre[g] for _, _, g in blocs]


def nommer(lettres, energies):
    """Intro, couplet, refrain, pont, fin, à partir des lettres et de l'énergie de chaque partie."""
    n = len(lettres)
    if n == 0:
        return []
    if n == 1:
        return ["morceau"]                          # une seule partie trouvée : pas de nom à deviner
    compte = {l: lettres.count(l) for l in lettres}
    energie_lettre = {l: float(np.mean([e for x, e in zip(lettres, energies) if x == l])) for l in compte}
    repetees = [l for l in compte if compte[l] >= 2]
    refrain = max(repetees, key=lambda l: energie_lettre[l]) if repetees else None
    mediane = float(np.median(energies))
    noms = []
    for i, (l, e) in enumerate(zip(lettres, energies)):
        if l == refrain:
            nom = "refrain"
        elif i == 0 and n > 1 and (compte[l] == 1 or e < mediane):
            nom = "intro"
        elif i == n - 1 and n > 1 and (compte[l] == 1 or e < mediane):
            nom = "fin"
        elif compte[l] >= 2:
            nom = "couplet"
        else:
            nom = "pont"
        noms.append(nom)
    return noms


def moments(temps, debuts_mesure, energie_temps, basse_temps, debut_utile=5.0):
    """Drops, montées et coupures, à partir de l'énergie par temps (0-1)."""
    n = len(energie_temps)
    drops, montees, coupures = [], [], []
    if n < 32:
        return drops, montees, coupures
    haut = float(np.quantile(energie_temps, 0.7))
    for i in debuts_mesure:
        if i < 16 or i + 16 > n:
            continue
        avant, apres = energie_temps[i - 16:i].mean(), energie_temps[i:i + 16].mean()
        if apres - avant >= DROP_SAUT and apres >= haut:
            force = float(apres - avant)
            if drops and i - drops[-1][0] < 32:
                if force > drops[-1][2]:
                    drops[-1] = (i, apres, force)
                continue
            drops.append((i, apres, force))
    for i, _, force in drops:
        bas_apres = basse_temps[i:i + 16].mean()
        debut = i
        for k in range(1, 9):                       # jusqu'à 8 mesures avant le drop
            j = i - 4 * k
            if j < 0 or basse_temps[j:j + 4].mean() >= 0.75 * bas_apres:
                break
            debut = j
        if i - debut >= 8:                          # au moins 2 mesures
            montees.append([round(float(temps[debut]), 3), round(float(temps[i]), 3)])
    # Coupures : des temps bien plus faibles que les 8 mesures autour (hors intro et fin)
    faible = np.zeros(n, dtype=bool)
    mediane = float(np.median(energie_temps))
    for i in range(n):
        if temps[i] < debut_utile or temps[i] > temps[-1] - debut_utile:
            continue
        if i < 16 or energie_temps[i - 16:i].mean() < mediane:
            continue                                # la musique ne jouait pas vraiment : pas une coupure
        autour = energie_temps[max(0, i - 16):i + 16]
        faible[i] = energie_temps[i] < COUPURE_NIVEAU * float(np.median(autour))
    i = 0
    while i < n:
        if faible[i]:
            j = i
            while j + 1 < n and faible[j + 1]:
                j += 1
            revient = j + 1 < n and energie_temps[j + 1:j + 17].mean() >= 0.6 * energie_temps[max(0, i - 16):i].mean()
            if j - i + 1 <= 16 and revient:         # 4 mesures au plus, et la musique revient après
                fin = temps[j + 1] if j + 1 < n else temps[j]
                coupures.append([round(float(temps[i]), 3), round(float(fin), 3)])
            i = j + 1
        else:
            i += 1
    return ([{"t": round(float(temps[i]), 3), "force": round(f, 2)} for i, _, f in drops], montees, coupures)


# Bandes de chaque élément de la batterie (Hz) et écart minimum entre deux coups (s)
BANDES = {"kicks": (None, 130, 0.09), "caisses": (180, 2500, 0.09), "charleys": (7000, None, 0.05)}
FUITE = 0.7             # une caisse claire en même temps qu'un kick, plus faible que ça : c'est le kick qui déborde
ENV_SR = 1000           # Hz : l'enveloppe est lue à la milliseconde (environ : 22 échantillons à 22 050 Hz)


def enveloppe(y, sr, lo=None, hi=None):
    """Enveloppe d'une bande de fréquences, une valeur par pas de sr // ENV_SR échantillons (filtre aller-retour :
    pas de retard). Renvoie (enveloppe, durée d'un pas en s)."""
    from scipy.signal import butter, sosfiltfilt
    if lo and hi:
        sos = butter(4, [lo, hi], btype="bandpass", fs=sr, output="sos")
    elif hi:
        sos = butter(4, hi, btype="lowpass", fs=sr, output="sos")
    elif lo:
        sos = butter(4, lo, btype="highpass", fs=sr, output="sos")
    else:
        sos = None
    x = np.abs(sosfiltfilt(sos, y) if sos is not None else y)
    pas = max(1, int(sr / ENV_SR))
    n = len(x) // pas
    env = x[:n * pas].reshape(n, pas).max(axis=1)
    lisse = 5                                   # pas (environ 5 ms)
    return np.convolve(env, np.ones(lisse) / lisse, mode="same"), pas / sr


def attaques(env_pas, ecart=0.08, seuil=0.3, plancher_db=-35.0):
    """Heures (s) des attaques d'une enveloppe : la montée la plus raide, puis le moment exact où le son
    atteint la moitié de son pic (précis à quelques ms). Renvoie (heures, forces 0-1)."""
    from scipy.signal import find_peaks
    env, pas = env_pas
    if len(env) < 50 or env.max() <= 0:
        return np.array([]), np.array([])
    db = 20 * np.log10(np.maximum(env, 1e-9) / np.percentile(env, 99.5))
    k = 10                                      # ms : la montée se mesure sur 10 ms
    flux = np.maximum(0, db[k:] - db[:-k])
    flux = np.r_[np.zeros(k), flux]
    pics, props = find_peaks(flux, distance=max(1, int(ecart / pas)), height=1e-3)
    if not len(pics):
        return np.array([]), np.array([])
    hauteurs = props["peak_heights"]
    garde = (hauteurs >= 0.5 * seuil * np.percentile(hauteurs, 95)) & (db[np.minimum(pics + 15, len(db) - 1)] > plancher_db)
    heures, forces = [], []
    for p in pics[garde]:
        a, b = max(0, p - 25), min(len(env), p + 30)
        sommet = a + int(np.argmax(env[a:b]))
        base = env[max(0, p - 25):p - 5].min() if p - 5 > max(0, p - 25) else 0.0
        mi = base + 0.5 * (env[sommet] - base)
        j = max(a, p - 25)
        while j < sommet and env[j] < mi:
            j += 1
        heures.append(j * pas)
        forces.append(env[sommet])
    forces = np.array(forces)
    forces = np.clip(forces / (np.percentile(forces, 95) + 1e-9), 0, 1)
    heures = [h for h, f in zip(heures, forces) if f >= seuil]   # trop faible : une fuite d'un autre élément
    forces = forces[forces >= seuil]
    # Deux attaques trop proches (le clic puis le corps d'un kick) : on garde la première
    garde_h, garde_f = [], []
    for h, f in zip(heures, forces):
        if garde_h and h - garde_h[-1] < ecart:
            garde_f[-1] = max(garde_f[-1], f)
            continue
        garde_h.append(h)
        garde_f.append(f)
    return np.array(garde_h), np.array(garde_f)


def batterie(drums, sr=SR):
    """Heures des kicks, caisses claires et charleys, lues sur la batterie seule (ou la partie percussive du mix)."""
    trouve = {nom: attaques(enveloppe(drums, sr, lo, hi), ecart) for nom, (lo, hi, ecart) in BANDES.items()}
    kicks = trouve["kicks"][0]
    h, f = trouve["caisses"]
    if len(h) and len(kicks):
        pres = np.min(np.abs(h[:, None] - kicks[None, :]), axis=1) < 0.015
        garde = ~pres | (f >= FUITE)
        trouve["caisses"] = (h[garde], f[garde])
    return {nom: _arrondi(h) for nom, (h, _) in trouve.items()}


def caler(temps, reperes, marge=0.04):
    """Recale chaque temps sur l'attaque la plus proche (à 40 ms près) : la grille de librosa a un léger retard."""
    if not len(reperes) or not len(temps):
        return temps
    reperes = np.sort(np.asarray(reperes))
    idx = np.clip(np.searchsorted(reperes, temps), 1, len(reperes) - 1)
    avant, apres = reperes[idx - 1], reperes[idx]
    proche = np.where(np.abs(temps - avant) <= np.abs(apres - temps), avant, apres)
    ecart = proche - temps
    sur = np.abs(ecart) <= marge
    out = temps.copy()
    out[sur] = proche[sur]
    if sur.sum() >= 4:                           # les temps sans attaque prennent le décalage habituel
        out[~sur] = temps[~sur] + float(np.median(ecart[sur]))
    return out


def son(mix, pistes, sr=SR):
    """Quelques mesures du son entier : basses, voix, brillance, dynamique."""
    import librosa
    spec = np.abs(librosa.stft(mix, n_fft=2048, hop_length=HOP)) ** 2
    freqs = librosa.fft_frequencies(sr=sr, n_fft=2048)
    total = spec.sum() + 1e-9
    centroide = librosa.feature.spectral_centroid(S=np.sqrt(spec), sr=sr)[0]
    fen = int(3 * sr / HOP)
    rms = librosa.feature.rms(y=mix, hop_length=HOP)[0]
    court = [20 * np.log10(rms[i:i + fen].mean() + 1e-9) for i in range(0, max(1, len(rms) - fen), fen)]
    out = {"basses": round(float(_bande(spec, freqs, 0, 150).sum() / total), 3),
           "brillance_hz": round(float(np.median(centroide))),
           "dynamique_db": round(float(np.percentile(court, 95) - np.percentile(court, 10)), 1)}
    if pistes:
        energies = {k: float(np.sum(v.astype(np.float64) ** 2)) for k, v in pistes.items()}
        somme = sum(energies.values()) + 1e-9
        out["part"] = {k: round(v / somme, 3) for k, v in energies.items()}
    return out


# ── Tout ensemble ───────────────────────────────────────────────────────────

def analyser_audio(mix, pistes=None, sr=SR):
    """L'analyse complète d'un morceau. mix : mono float à sr Hz ; pistes : {drums, bass, other, vocals} ou None."""
    import librosa
    duree = len(mix) / sr
    if pistes:
        drums, harmonique = pistes["drums"], pistes["bass"] + pistes["other"] + pistes.get("vocals", 0)
        basse = pistes["bass"]
    else:
        harmonique, drums = librosa.effects.hpss(mix)
        basse = librosa.effects.preemphasis(mix, coef=-0.97)   # le grave du mix, à peu près
    # Attaques : la batterie, plus le mix entier pour les passages sans batterie (intro, pont calme)
    onset = librosa.onset.onset_strength(y=mix, sr=sr, hop_length=HOP_GRILLE)
    if pistes:
        o_d = librosa.onset.onset_strength(y=drums, sr=sr, hop_length=HOP_GRILLE)
        n = min(len(onset), len(o_d))
        onset = o_d[:n] / (o_d.max() + 1e-9) + 0.5 * onset[:n] / (onset.max() + 1e-9)
    tempo, temps, stable = grille(onset, sr)
    # La batterie, puis chaque temps recalé sur l'attaque la plus proche
    coups = batterie(drums, sr)
    t_mix, _ = attaques(enveloppe(mix, sr, 30, None), 0.08)
    temps = caler(temps, np.r_[coups["kicks"], coups["caisses"], t_mix])
    temps = temps_distincts(temps[(temps >= 0) & (temps < duree)], duree)
    cadres = librosa.time_to_frames(np.r_[temps, duree], sr=sr, hop_length=HOP)

    chroma = librosa.feature.chroma_cqt(y=harmonique, sr=sr, hop_length=HOP)
    nom_ton, mode, conf_ton = tonalite(chroma)

    rms = librosa.feature.rms(y=mix, hop_length=HOP)[0]
    basse_rms = librosa.feature.rms(y=basse, hop_length=HOP)[0]
    lisse = np.convolve(rms, np.ones(9) / 9, mode="same")
    niveau = _db01(lisse)
    niveau_basse = _db01(np.convolve(basse_rms, np.ones(9) / 9, mode="same"))

    debuts_mesure, conf_mesure, decalage = temps[::4], 0.0, 0
    parties, drops, montees, coupures = [], [], [], []
    if len(temps) >= 8:
        # Un temps par colonne : du temps i au temps i+1 (pad=False : rien avant le premier temps)
        sync = lambda m, agg=np.mean: librosa.util.sync(m, cadres, aggregate=agg, pad=False)[:, :len(temps)]
        kicks = np.array(coups["kicks"])
        kick_temps = (np.min(np.abs(temps[:, None] - kicks[None, :]), axis=1) < 0.04).astype(float) \
            if len(kicks) else np.zeros(len(temps))
        chroma_temps = sync(chroma, np.median)
        change = np.r_[0, np.linalg.norm(np.diff(chroma_temps, axis=1), axis=0)]
        debuts_mesure, conf_mesure, decalage = mesures(temps, kick_temps, change)

        mfcc = librosa.feature.mfcc(y=mix, sr=sr, hop_length=HOP, n_mfcc=13)
        cqt = librosa.amplitude_to_db(np.abs(librosa.cqt(y=mix, sr=sr, hop_length=HOP, bins_per_octave=36,
                                                         n_bins=7 * 36)), ref=np.max)
        e_temps = _par_temps(niveau, cadres)
        b_temps = _par_temps(niveau_basse, cadres)
        idx_mesures = list(range(decalage, len(temps), 4))
        blocs = decoupe(groupes(sync(cqt, np.median), sync(mfcc)), idx_mesures)
        energies = [float(e_temps[a:b].mean()) for a, b, _ in blocs]
        lettres = etiquettes(blocs)
        noms = nommer(lettres, energies)
        bornes = [0.0] + [float(temps[a]) for a, _, _ in blocs[1:]] + [duree]
        for k, (lettre, nom, e) in enumerate(zip(lettres, noms, energies)):
            parties.append({"debut": round(bornes[k], 3), "fin": round(bornes[k + 1], 3),
                            "lettre": lettre, "nom": nom, "energie": round(e, 2)})
        drops, montees, coupures = moments(temps, idx_mesures, e_temps, b_temps)

    secondes = int(np.ceil(duree))
    par_s = [round(float(niveau[librosa.time_to_frames(s, sr=sr, hop_length=HOP):
                                 librosa.time_to_frames(s + 1, sr=sr, hop_length=HOP)].mean()
                           if s + 1 <= duree else niveau[-1]), 2) for s in range(secondes)]
    out = {"version": VERSION, "duree": round(duree, 3), "separation": bool(pistes),
           "tempo": round(tempo, 1), "tempo_stable": round(stable, 3),
           "tonalite": nom_ton, "mode": mode, "tonalite_confiance": conf_ton,
           "temps": _arrondi(temps), "mesures": _arrondi(debuts_mesure),
           "mesures_confiance": round(conf_mesure, 2),
           "parties": parties, "drops": drops, "montees": montees, "coupures": coupures,
           "energie": par_s, "son": son(mix, pistes, sr)}
    out.update(coups)
    out["densite"] = round(len(out["kicks"]) / max(duree, 1) + len(out["caisses"]) / max(duree, 1), 2)
    return out


def analyser(path):
    """Sépare puis analyse le fichier audio. Renvoie le dict d'analyse_audio."""
    mix, pistes = separer(path)
    return analyser_audio(mix, pistes)


def resume(r):
    """Quelques lignes lisibles sur une analyse (pour l'essai à la main)."""
    lignes = [f"Durée {r['duree']:.0f} s · {r['tempo']:.0f} BPM (stable : {r['tempo_stable']:.3f}) · {r['tonalite']}"
              f" (confiance {r['tonalite_confiance']})",
              f"{len(r['temps'])} temps, {len(r['mesures'])} mesures (confiance {r['mesures_confiance']})"
              f" · batterie séparée : {'oui' if r['separation'] else 'non'}",
              f"Kicks {len(r['kicks'])} · caisses {len(r['caisses'])} · charleys {len(r['charleys'])}",
              "Parties :"]
    for p in r["parties"]:
        lignes.append(f"  {_mmss(p['debut'])}-{_mmss(p['fin'])}  {p['lettre']}  {p['nom']:<8} énergie {p['energie']}")
    lignes.append("Drops : " + (", ".join(_mmss(d["t"]) for d in r["drops"]) or "aucun"))
    lignes.append("Montées : " + (", ".join(f"{_mmss(a)}-{_mmss(b)}" for a, b in r["montees"]) or "aucune"))
    lignes.append("Coupures : " + (", ".join(f"{_mmss(a)}-{_mmss(b)}" for a, b in r["coupures"]) or "aucune"))
    return "\n".join(lignes)


def _mmss(t):
    return f"{int(t // 60)}:{t % 60:04.1f}"


if __name__ == "__main__":
    # Essai à la main, dans l'atelier : .phospho-ia/Scripts/python.exe analyse_calcul.py <fichier audio>
    import sys
    import time
    if len(sys.argv) != 2:
        raise SystemExit("Usage : analyse_calcul.py <fichier audio>")
    t0 = time.time()
    print(resume(analyser(sys.argv[1])))
    print(f"Calcul : {time.time() - t0:.0f} s")
