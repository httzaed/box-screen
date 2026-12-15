"""QR code fait maison : une adresse devient un carré de points, sans paquet à installer.

Sert au salon des potes (salon.py) : le dashboard montre un QR code, les potes le scannent avec leur
téléphone et arrivent sur la page /salon.

Mode octets (UTF-8), correction M (environ 15 % du code peut être abîmé), versions 1 à 10
(jusqu'à 213 octets : une adresse en fait 40). Le masque est choisi comme le veut la norme (la plus
petite pénalité).

  matrice(texte)  → liste de lignes de 0 et 1 (1 = point noir), sans la marge
  svg(texte)      → le dessin SVG, avec la marge blanche de 4 cases

Essai : python3 qr_code.py "http://192.168.1.20:7420/salon"   (le QR code en caractères)
Test : python3 -m unittest test_qr_code
"""

# Correction M : version → (codes de correction par bloc, [(nombre de blocs, octets de données par bloc), ...])
_BLOCS = {
    1: (10, [(1, 16)]),
    2: (16, [(1, 28)]),
    3: (26, [(1, 44)]),
    4: (18, [(2, 32)]),
    5: (24, [(2, 43)]),
    6: (16, [(4, 27)]),
    7: (18, [(4, 31)]),
    8: (22, [(2, 38), (2, 39)]),
    9: (22, [(3, 36), (2, 37)]),
    10: (26, [(4, 43), (1, 44)]),
}
_ALIGNEMENT = {
    1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34],
    7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50],
}
_NIVEAU_M = 0b00


# ── Reed-Solomon sur GF(256) ────────────────────────────────────────────────

_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _mul(a, b):
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _generateur(n):
    g = [1]
    for i in range(n):
        suivant = [0] * (len(g) + 1)
        for j, c in enumerate(g):
            suivant[j] ^= c
            suivant[j + 1] ^= _mul(c, _EXP[i])
        g = suivant
    return g


def _correction(donnees, n):
    g = _generateur(n)
    reste = list(donnees) + [0] * n
    for i in range(len(donnees)):
        c = reste[i]
        if c:
            for j in range(1, len(g)):
                reste[i + j] ^= _mul(g[j], c)
    return reste[len(donnees):]


# ── Les octets du code ──────────────────────────────────────────────────────

def _capacite(version):
    _, blocs = _BLOCS[version]
    return sum(n * k for n, k in blocs)


def _choisir_version(taille):
    for v in sorted(_BLOCS):
        bits_compte = 8 if v < 10 else 16
        if 4 + bits_compte + 8 * taille <= 8 * _capacite(v):
            return v
    raise ValueError("Texte trop long pour le QR code (213 octets au plus).")


def _octets(texte, version):
    data = texte.encode("utf-8")
    bits = []

    def ajouter(valeur, n):
        for k in range(n - 1, -1, -1):
            bits.append((valeur >> k) & 1)

    ajouter(0b0100, 4)                                  # mode octets
    ajouter(len(data), 8 if version < 10 else 16)
    for b in data:
        ajouter(b, 8)
    total = 8 * _capacite(version)
    ajouter(0, min(4, total - len(bits)))               # fin
    while len(bits) % 8:
        bits.append(0)
    octets = [int("".join(map(str, bits[k:k + 8])), 2) for k in range(0, len(bits), 8)]
    bourrage = (0xEC, 0x11)
    k = 0
    while len(octets) < total // 8:
        octets.append(bourrage[k % 2])
        k += 1
    return octets


def _entrelacer(octets, version):
    n_corr, blocs = _BLOCS[version]
    morceaux, pos = [], 0
    for nombre, taille in blocs:
        for _ in range(nombre):
            morceaux.append(octets[pos:pos + taille])
            pos += taille
    corrections = [_correction(m, n_corr) for m in morceaux]
    sortie = []
    for k in range(max(len(m) for m in morceaux)):
        for m in morceaux:
            if k < len(m):
                sortie.append(m[k])
    for k in range(n_corr):
        for c in corrections:
            sortie.append(c[k])
    return sortie


# ── La grille ───────────────────────────────────────────────────────────────

def _bch(valeur, generateur, decalage):
    v = valeur << decalage
    longueur = generateur.bit_length()
    while v.bit_length() >= longueur:
        v ^= generateur << (v.bit_length() - longueur)
    return (valeur << decalage) | v


def _grille_vide(version):
    n = 17 + 4 * version
    case = [[None] * n for _ in range(n)]           # None = libre pour les données

    def poser(r, c, v):
        if 0 <= r < n and 0 <= c < n:
            case[r][c] = v

    for r0, c0 in ((0, 0), (0, n - 7), (n - 7, 0)):  # les trois grands carrés et leur bord blanc
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                dedans = 0 <= dr <= 6 and 0 <= dc <= 6
                noir = dedans and (dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4))
                poser(r0 + dr, c0 + dc, 1 if noir else 0)
    for k in range(8, n - 8):                        # lignes pointillées
        case[6][k] = case[k][6] = 1 if k % 2 == 0 else 0
    pos = _ALIGNEMENT[version]
    dernier = len(pos) - 1
    for i, r in enumerate(pos):
        for j, c in enumerate(pos):
            if (i, j) in ((0, 0), (0, dernier), (dernier, 0)):     # sur un grand carré
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    case[r + dr][c + dc] = 1 if max(abs(dr), abs(dc)) != 1 else 0
    case[n - 8][8] = 1                               # le point noir obligatoire
    for k in range(9):                               # places du format (remplies plus tard)
        if case[8][k] is None:
            case[8][k] = 0
        if case[k][8] is None:
            case[k][8] = 0
    for k in range(8):
        case[8][n - 1 - k] = 0
    for k in range(7):
        case[n - 1 - k][8] = 0
    if version >= 7:
        info = _bch(version, 0x1F25, 12)
        for k in range(18):
            bit = (info >> k) & 1
            case[n - 11 + k % 3][k // 3] = bit
            case[k // 3][n - 11 + k % 3] = bit
    return case


def _placer(case, octets):
    n = len(case)
    bits = [(b >> k) & 1 for b in octets for k in range(7, -1, -1)]
    libres = []
    c = n - 1
    vers_le_haut = True
    while c > 0:
        if c == 6:
            c -= 1
        lignes = range(n - 1, -1, -1) if vers_le_haut else range(n)
        for r in lignes:
            for cc in (c, c - 1):
                if case[r][cc] is None:
                    libres.append((r, cc))
        vers_le_haut = not vers_le_haut
        c -= 2
    for k, (r, cc) in enumerate(libres):
        case[r][cc] = bits[k] if k < len(bits) else 0
    return libres


_MASQUES = [
    lambda r, c: (r + c) % 2 == 0,
    lambda r, c: r % 2 == 0,
    lambda r, c: c % 3 == 0,
    lambda r, c: (r + c) % 3 == 0,
    lambda r, c: (r // 2 + c // 3) % 2 == 0,
    lambda r, c: (r * c) % 2 + (r * c) % 3 == 0,
    lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0,
    lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0,
]


def _format(case, masque):
    """Les 15 bits du format (niveau de correction et masque), en deux copies."""
    n = len(case)
    info = _bch((_NIVEAU_M << 3) | masque, 0x537, 10) ^ 0x5412
    bit = lambda k: (info >> k) & 1
    for k in range(6):
        case[k][8] = bit(k)
    case[7][8] = bit(6)
    case[8][8] = bit(7)
    case[8][7] = bit(8)
    for k in range(9, 15):
        case[8][14 - k] = bit(k)
    for k in range(8):
        case[8][n - 1 - k] = bit(k)
    for k in range(8, 15):
        case[n - 15 + k][8] = bit(k)


def _penalite(m):
    n = len(m)
    total = 0
    for lignes in (m, [list(col) for col in zip(*m)]):
        for ligne in lignes:
            suite, avant = 0, None
            for v in ligne:
                if v == avant:
                    suite += 1
                else:
                    if suite >= 5:
                        total += suite - 2
                    suite, avant = 1, v
            if suite >= 5:
                total += suite - 2
            texte = "".join(map(str, ligne))
            for motif in ("10111010000", "00001011101"):
                start = texte.find(motif)
                while start != -1:
                    total += 40
                    start = texte.find(motif, start + 1)
    for r in range(n - 1):
        for c in range(n - 1):
            if m[r][c] == m[r][c + 1] == m[r + 1][c] == m[r + 1][c + 1]:
                total += 3
    noirs = sum(map(sum, m))
    total += abs(noirs * 100 // (n * n) - 50) // 5 * 10
    return total


def matrice(texte, masque=None):
    """Le QR code de `texte` : liste de lignes de 0 et 1 (1 = noir), sans la marge.
    masque : forcer un des 8 masques (pour les tests) ; sinon celui qui a la plus petite pénalité."""
    texte = str(texte)
    version = _choisir_version(len(texte.encode("utf-8")))
    octets = _entrelacer(_octets(texte, version), version)
    meilleure, score = None, None
    for essai in (range(8) if masque is None else [masque]):
        case = _grille_vide(version)
        libres = _placer(case, octets)
        f = _MASQUES[essai]
        for r, c in libres:
            if f(r, c):
                case[r][c] ^= 1
        _format(case, essai)
        p = _penalite(case)
        if score is None or p < score:
            meilleure, score = case, p
    return meilleure


def svg(texte, marge=4, clair="#ffffff", fonce="#000000"):
    """Le QR code en SVG (une seule forme, cases d'une unité, marge blanche autour)."""
    m = matrice(texte)
    n = len(m) + 2 * marge
    morceaux = []
    for r, ligne in enumerate(m):
        c = 0
        while c < len(ligne):
            if ligne[c]:
                debut = c
                while c < len(ligne) and ligne[c]:
                    c += 1
                morceaux.append(f"M{debut + marge} {r + marge}h{c - debut}v1h-{c - debut}z")
            else:
                c += 1
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" shape-rendering="crispEdges">'
            f'<rect width="{n}" height="{n}" fill="{clair}"/><path fill="{fonce}" d="{"".join(morceaux)}"/></svg>')


def texte_console(texte):
    """Le QR code en caractères (deux lignes par caractère), pour l'essai dans un terminal."""
    m = matrice(texte)
    n = len(m)
    vide = [0] * (n + 8)
    lignes = [vide] * 4 + [[0] * 4 + l + [0] * 4 for l in m] + [vide] * 5
    sortie = []
    for r in range(0, len(lignes) - 1, 2):
        haut, bas = lignes[r], lignes[r + 1]
        sortie.append("".join(" " if not h and not b else "▀" if h and not b else "▄" if b and not h else "█"
                              for h, b in zip(haut, bas)))
    return "\n".join(sortie)


if __name__ == "__main__":
    import sys
    print(texte_console(sys.argv[1] if len(sys.argv) > 1 else "http://192.168.1.20:7420/salon"))
