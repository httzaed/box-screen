"""Réglage des chances de victoire Valorant (Box Screen).

Lit l'historique local (valorant_history.json, matchs classés) et calcule deux modèles :

1. « Manche suivante » : chance de gagner une manche avant qu'elle commence, d'après
   la manche pistol, la manche bonus, la 3e manche de la mi-temps et la manche d'avant.
2. « Manche en cours » : chance de gagner la manche en cours d'après les joueurs en vie
   de chaque côté et la spike (posée par toi ou par eux). Il demande l'historique au
   format 6 (chronologie des manches) : au moins MIN_LIVE_ROUNDS manches.
3. « Manche suivante avec l'argent » : le modèle 1 plus l'équipement acheté par chaque équipe
   (eco_us / eco_them de l'historique, en centaines de crédits). Publié dans "eco" s'il fait
   mieux que le modèle 1 sur des matchs mis de côté. Pas encore utilisé en direct : l'écran
   ne lit pas l'équipement des équipes (Tab montre les crédits restants après l'achat).

Chaque modèle est validé sur des matchs mis de côté (validation croisée par match).
Le résultat va dans valorant_model.json, lu par valorant_source et la page.

Utilisation :
    python valorant_calibrate.py                    règle et écrit valorant_model.json
    python valorant_calibrate.py --dry              affiche le rapport sans rien écrire
    python valorant_calibrate.py --history autre.json --out autre_modele.json

À relancer tous les 100 nouveaux matchs environ.
"""
from __future__ import annotations

import json
import math
import re
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
HISTORY = HERE / "valorant_history.json"
OUT = HERE / "valorant_model.json"
HALF = 12                      # classé : 12 manches par mi-temps
SPIKE_S = 45.0                 # durée de la spike posée
MIN_LIVE_ROUNDS = 1000         # en dessous, le modèle « manche en cours » n'est pas publié
FOLDS = 5
NEXT_FEATS = ["bias", "pistol", "bonusW", "bonusL", "r3WW", "r3LL", "prev"]
LIVE_FEATS = ["bias", "pre", "diff", "ratio", "plantUs", "plantThem", "def"]
ECO_FEATS = NEXT_FEATS + ["loadout"]
ECO_SMOOTH = 5                 # +500 crédits de chaque côté : une manche à 0 reste lisible
_EV = re.compile(r"([kdpf])(\d+)")


# ── Outils ───────────────────────────────────────────────────────────────────
def fit_logistic(X: np.ndarray, y: np.ndarray, w: np.ndarray | None = None, l2: float = 1.0,
                 iters: int = 50) -> np.ndarray:
    """Régression logistique (Newton), avec un léger rappel vers 0 sauf pour la 1re colonne."""
    n, k = X.shape
    w = np.ones(n) if w is None else w
    beta = np.zeros(k)
    reg = np.full(k, l2)
    reg[0] = 0.0
    for _ in range(iters):
        p = 1 / (1 + np.exp(-np.clip(X @ beta, -30, 30)))
        g = X.T @ (w * (p - y)) + reg * beta
        H = (X * (w * p * (1 - p))[:, None]).T @ X + np.diag(reg)
        step = np.linalg.solve(H + 1e-9 * np.eye(k), g)
        beta -= step
        if np.abs(step).max() < 1e-8:
            break
    return beta


def logloss(p: np.ndarray, y: np.ndarray, w: np.ndarray | None = None) -> float:
    p = np.clip(p, 1e-4, 1 - 1e-4)
    w = np.ones(len(y)) if w is None else w
    return float(np.sum(w * -(y * np.log(p) + (1 - y) * np.log(1 - p))) / np.sum(w))


def sig(z):
    return 1 / (1 + np.exp(-np.clip(z, -30, 30)))


def side_at(start: str, i: int, half: int = HALF) -> str:
    """Côté (atk / def) à la manche i (0 = première). En prolongation, on revient au côté
    de départ à la 1re manche, puis on alterne."""
    other = "def" if start == "atk" else "atk"
    if i < half:
        return start
    if i < 2 * half:
        return other
    return start if (i - 2 * half) % 2 == 0 else other


# ── Manche suivante ──────────────────────────────────────────────────────────
def next_features(i: int, prev, f2: str | None, half: int = HALF) -> list[float]:
    """Variables connues avant la manche i. prev : manche d'avant gagnée (True / False / None).
    f2 : début de la mi-temps en cours ('V', 'VD'…), None si inconnu. Même calcul que igRoundP (page)."""
    j = i if i < half else i - half if i < 2 * half else -1
    v = [1.0, 0, 0, 0, 0, 0, 0]
    if j == 0:
        v[1] = 1
    elif j == 1:
        if prev is True:
            v[2] = 1
        elif prev is False:
            v[3] = 1
    else:
        if j == 2 and f2 and len(f2) >= 2:
            if f2[:2] == "VV":
                v[4] = 1
            elif f2[:2] == "DD":
                v[5] = 1
        if prev is not None:
            v[6] = 1.0 if prev else -1.0
    return v


def next_rows(matches: list[dict]):
    X, Y, G = [], [], []
    for g, m in enumerate(matches):
        seq = m["detail"]["seq"]
        for i, c in enumerate(seq):
            prev = None if i == 0 else seq[i - 1] == "V"
            h0 = 0 if i < HALF else HALF if i < 2 * HALF else None
            f2 = seq[h0:i][:2] if h0 is not None else None
            X.append(next_features(i, prev, f2))
            Y.append(1.0 if c == "V" else 0.0)
            G.append(g)
    return np.array(X), np.array(Y), np.array(G)


# ── Manche suivante avec l'argent ────────────────────────────────────────────
def loadout_feature(eco_us: float, eco_them: float) -> float:
    """Écart d'équipement : log((chez toi + 500) / (chez eux + 500)), valeurs en centaines de crédits."""
    return math.log((eco_us + ECO_SMOOTH) / (eco_them + ECO_SMOOTH))


def eco_rows(matches: list[dict]):
    """Manches dont on connaît l'équipement des deux équipes. Renvoie (X sans argent, X avec, Y, G)."""
    XB, XE, Y, G = [], [], [], []
    for g, m in enumerate(matches):
        det = m["detail"]
        seq, eu, et = det["seq"], det.get("eco_us"), det.get("eco_them")
        if not eu or not et or len(eu) != len(seq) or len(et) != len(seq):
            continue
        for i, c in enumerate(seq):
            if eu[i] is None or et[i] is None:
                continue
            prev = None if i == 0 else seq[i - 1] == "V"
            h0 = 0 if i < HALF else HALF if i < 2 * HALF else None
            f2 = seq[h0:i][:2] if h0 is not None else None
            base = next_features(i, prev, f2)
            XB.append(base)
            XE.append(base + [loadout_feature(float(eu[i]), float(et[i]))])
            Y.append(1.0 if c == "V" else 0.0)
            G.append(g)
    return np.array(XB), np.array(XE), np.array(Y), np.array(G)


# ── Manche en cours ──────────────────────────────────────────────────────────
def parse_timeline(tl: str) -> list[tuple[float, str]]:
    return [(int(t) / 10.0, c) for c, t in _EV.findall(tl or "")]


def decided(a: int, b: int, planted: bool, we_attack: bool):
    """Issue certaine de la manche, ou None. a / b : vivants chez toi / chez eux."""
    if a == 0 and not (planted and we_attack):
        return 0.0
    if b == 0 and not (planted and not we_attack):
        return 1.0
    return None


def live_features(pre_z: float, a: int, b: int, planted: bool, we_attack: bool, side: str) -> list[float]:
    """Même calcul que igLiveP (page)."""
    return [1.0, pre_z, float(a - b), math.log((a + 0.5) / (b + 0.5)),
            1.0 if planted and we_attack else 0.0, 1.0 if planted and not we_attack else 0.0,
            1.0 if side == "def" else -1.0]


def live_states(m: dict, next_beta: np.ndarray):
    """États d'une manche (début puis après chaque mort ou pose de spike), avec le résultat de la manche."""
    det = m["detail"]
    seq, tls, start = det["seq"], det.get("tl"), det.get("start") or "atk"
    out = []
    if not tls or len(tls) != len(seq):
        return out
    for i, c in enumerate(seq):
        y = 1.0 if c == "V" else 0.0
        side = side_at(start, i)
        we_attack = side == "atk"
        prev = None if i == 0 else seq[i - 1] == "V"
        h0 = 0 if i < HALF else HALF if i < 2 * HALF else None
        f2 = seq[h0:i][:2] if h0 is not None else None
        pre_z = float(np.dot(next_features(i, prev, f2), next_beta))
        a = b = 5
        planted, t_plant = False, None
        states = [live_features(pre_z, a, b, planted, we_attack, side)]
        for t, e in parse_timeline(tls[i]):
            if t_plant is not None and t > t_plant + SPIKE_S + 1:
                break                                           # spike déjà explosée
            if e == "f":
                break                                           # désamorcée : manche finie
            if e == "p":
                planted, t_plant = True, t
            elif e == "k":
                b -= 1
            elif e == "d":
                a -= 1
            a, b = max(a, 0), max(b, 0)
            if decided(a, b, planted, we_attack) is not None:
                break
            states.append(live_features(pre_z, a, b, planted, we_attack, side))
        for s in states:
            out.append((s, y, 1.0 / len(states)))               # chaque manche pèse autant
    return out


# ── Réglage ──────────────────────────────────────────────────────────────────
def load_matches(path: Path) -> list[dict]:
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = d.get("rows") or {}
    rows = rows.values() if isinstance(rows, dict) else rows
    ms = [r for r in rows if r.get("mode") == "competitive" and isinstance(r.get("detail"), dict)
          and r["detail"].get("seq")]
    return sorted(ms, key=lambda r: r.get("at") or "")


def calibrate(matches: list[dict]) -> dict:
    n = len(matches)
    folds = np.arange(n) % FOLDS
    rep = {"matches": n}

    # 1. Manche suivante
    X, Y, G = next_rows(matches)
    P = np.zeros(len(Y))
    for f in range(FOLDS):
        tr, te = folds[G] != f, folds[G] == f
        P[te] = sig(X[te] @ fit_logistic(X[tr], Y[tr]))
    beta_next = fit_logistic(X, Y)
    ll_next, ll_flat = logloss(P, Y), math.log(2)
    rep["next"] = {"rounds": int(len(Y)), "logloss": round(ll_next, 4), "logloss_50": round(ll_flat, 4),
                   "gain_pct": round(100 * (1 - ll_next / ll_flat), 1)}
    model = {"v": 1, "built": time.strftime("%Y-%m-%dT%H:%M:%S"), "half": HALF,
             "next": dict(zip(NEXT_FEATS, [round(float(b), 4) for b in beta_next])), "live": None}

    # 2. Manche en cours
    per_match = [live_states(m, beta_next) for m in matches]
    live_rounds = sum(len(m["detail"]["seq"]) for m in matches
                      if m["detail"].get("tl") and len(m["detail"]["tl"]) == len(m["detail"]["seq"]))
    rep["live"] = {"rounds": live_rounds, "needed": MIN_LIVE_ROUNDS}
    if live_rounds >= MIN_LIVE_ROUNDS:
        LX, LY, LW, LG = [], [], [], []
        for g, st in enumerate(per_match):
            for s, y, w in st:
                LX.append(s), LY.append(y), LW.append(w), LG.append(g)
        LX, LY, LW, LG = np.array(LX), np.array(LY), np.array(LW), np.array(LG)
        LP = np.zeros(len(LY))
        for f in range(FOLDS):
            tr, te = folds[LG] != f, folds[LG] == f
            LP[te] = sig(LX[te] @ fit_logistic(LX[tr], LY[tr], LW[tr]))
        beta_live = fit_logistic(LX, LY, LW)
        pre_only = sig(LX[:, 1])
        ll_live, ll_pre = logloss(LP, LY, LW), logloss(pre_only, LY, LW)
        rep["live"].update({"states": int(len(LY)), "logloss": round(ll_live, 4),
                            "logloss_sans_direct": round(ll_pre, 4),
                            "gain_pct": round(100 * (1 - ll_live / ll_pre), 1)})
        # Publié seulement s'il fait mieux que la chance d'avant-manche sur les matchs mis de côté
        if ll_live < ll_pre:
            model["live"] = dict(zip(LIVE_FEATS, [round(float(b), 4) for b in beta_live]))
            model["live_table"] = live_table(beta_live)
    # 3. Manche suivante avec l'argent (équipement des deux équipes)
    XB, XE, EY, EG = eco_rows(matches)
    rep["eco"] = {"rounds": int(len(EY)), "needed": MIN_LIVE_ROUNDS}
    if len(EY) >= MIN_LIVE_ROUNDS:
        PB, PE = np.zeros(len(EY)), np.zeros(len(EY))
        for f in range(FOLDS):
            tr, te = folds[EG] != f, folds[EG] == f
            PB[te] = sig(XB[te] @ fit_logistic(XB[tr], EY[tr]))
            PE[te] = sig(XE[te] @ fit_logistic(XE[tr], EY[tr]))
        ll_b, ll_e = logloss(PB, EY), logloss(PE, EY)
        rep["eco"].update({"logloss": round(ll_e, 4), "logloss_sans_argent": round(ll_b, 4),
                           "gain_pct": round(100 * (1 - ll_e / ll_flat), 1),
                           "gain_pct_sans_argent": round(100 * (1 - ll_b / ll_flat), 1)})
        if ll_e < ll_b:
            beta_eco = fit_logistic(XE, EY)
            model["eco"] = {"w": dict(zip(ECO_FEATS, [round(float(b), 4) for b in beta_eco])),
                            "loadout": f"log((équipement chez toi + {ECO_SMOOTH * 100}) / (équipement chez eux + "
                                       f"{ECO_SMOOTH * 100})), équipement en centaines de crédits",
                            "live": False}
            model["eco_table"] = eco_table(beta_eco)
    model["report"] = rep
    return model


def eco_table(beta: np.ndarray) -> dict:
    """Repères lisibles : une manche au milieu de la mi-temps, manche d'avant inconnue."""
    out = {}
    for us, them, name in ((39, 39, "full buy des deux côtés"), (39, 12, "full buy contre leur éco"),
                           (12, 39, "ton éco contre leur full buy"), (25, 39, "force buy contre full buy")):
        x = next_features(6, None, None) + [loadout_feature(us, them)]
        out[name] = round(float(sig(np.dot(x, beta))), 3)
    return out


def live_table(beta: np.ndarray) -> dict:
    """Quelques repères lisibles (manche neutre, côté attaque, sans spike), pour le rapport."""
    out = {}
    for a, b in ((5, 4), (4, 5), (4, 3), (3, 3), (2, 1), (1, 2), (1, 1)):
        out[f"{a}v{b}"] = round(float(sig(np.dot(live_features(0.0, a, b, False, True, "atk"), beta))), 3)
    for a, b in ((3, 3), (2, 2), (1, 2), (2, 1)):
        out[f"{a}v{b} spike posée par toi"] = round(float(sig(np.dot(live_features(0.0, a, b, True, True, "atk"), beta))), 3)
        out[f"{a}v{b} spike posée par eux"] = round(float(sig(np.dot(live_features(0.0, a, b, True, False, "def"), beta))), 3)
    return out


def report_text(model: dict) -> str:
    r = model["report"]
    lines = [f"Matchs classés lus : {r['matches']}",
             f"Manche suivante : {r['next']['rounds']} manches, {r['next']['gain_pct']} % de mieux qu'un 50/50 "
             f"(sur des matchs mis de côté)"]
    lv = r["live"]
    if "gain_pct" in lv:
        etat = "publié" if model.get("live") else "pas publié (ne fait pas mieux)"
        lines.append(f"Manche en cours : {lv['rounds']} manches, {lv['states']} moments, "
                     f"{lv['gain_pct']} % de mieux que la chance d'avant-manche : {etat}")
        for k, v in (model.get("live_table") or {}).items():
            lines.append(f"  {k} : {round(100 * v)} %")
    else:
        lines.append(f"Manche en cours : pas assez de manches avec chronologie ({lv['rounds']} sur {lv['needed']}). "
                     f"Relance Box Screen pour que le rattrapage passe l'historique au format 6.")
    ec = r.get("eco") or {}
    if "gain_pct" in ec:
        etat = ("publié (pas encore utilisé en direct : l'écran ne lit pas l'équipement)" if model.get("eco")
                else "pas publié (ne fait pas mieux)")
        lines.append(f"Avec l'argent (équipement des deux équipes) : {ec['rounds']} manches, {ec['gain_pct']} % de mieux "
                     f"qu'un 50/50, contre {ec['gain_pct_sans_argent']} % sans l'argent : {etat}")
        for k, v in (model.get("eco_table") or {}).items():
            lines.append(f"  {k} : {round(100 * v)} %")
    elif ec:
        lines.append(f"Avec l'argent : pas assez de manches où l'équipement est connu ({ec['rounds']} sur {ec['needed']}).")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    hist, out, dry = HISTORY, OUT, "--dry" in argv
    if "--history" in argv:
        hist = Path(argv[argv.index("--history") + 1])
    if "--out" in argv:
        out = Path(argv[argv.index("--out") + 1])
    matches = load_matches(hist)
    if len(matches) < 30:
        print(f"Pas assez de matchs classés avec l'ordre des manches ({len(matches)}).")
        return 1
    model = calibrate(matches)
    print(report_text(model))
    if not dry:
        tmp = out.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(model, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(out)
        print(f"Écrit : {out.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
