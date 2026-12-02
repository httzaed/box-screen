"""Tests de valorant_calibrate.py (réglage des chances de victoire), sur des matchs simulés."""
import json
import random
import tempfile
from pathlib import Path

import numpy as np

import valorant_calibrate as vc


def _sim_round(rng):
    """Une manche simulée : chaque mort tombe plutôt du côté le moins nombreux, spike posée parfois."""
    a = b = 5
    t, tl, planted = 0, [], False
    while a and b:
        t += rng.randint(20, 120)
        if not planted and rng.random() < 0.15:
            tl.append(f"p{t}")
            planted = True
            continue
        if rng.random() < a / (a + b):
            b -= 1
            tl.append(f"k{t}")
        else:
            a -= 1
            tl.append(f"d{t}")
    return ("V" if a else "D"), "".join(tl)


def _sim_history(n_matches=60, seed=1):
    rng = random.Random(seed)
    rows = {}
    for m in range(n_matches):
        seq, tls = "", []
        while seq.count("V") < 13 and seq.count("D") < 13:
            r, tl = _sim_round(rng)
            seq += r
            tls.append(tl)
        rows[f"m{m}"] = {"id": f"m{m}", "at": f"2026-01-{m % 28 + 1:02d}", "mode": "competitive",
                         "detail": {"seq": seq, "tl": tls, "start": "atk" if m % 2 else "def"}}
    return {"v": 6, "rows": rows}


def test_side_and_features():
    assert vc.side_at("atk", 0) == "atk" and vc.side_at("atk", 12) == "def" and vc.side_at("atk", 24) == "atk"
    assert vc.side_at("atk", 25) == "def"
    assert vc.next_features(0, None, None)[1] == 1                        # pistol
    assert vc.next_features(1, True, "V")[2] == 1                         # manche bonus gagnée
    assert vc.next_features(14, False, "DD")[5] == 1 and vc.next_features(14, False, "DD")[6] == -1
    assert vc.parse_timeline("k123d200p350") == [(12.3, "k"), (20.0, "d"), (35.0, "p")]
    assert vc.decided(0, 3, False, True) == 0.0 and vc.decided(0, 3, True, True) is None
    assert vc.decided(2, 0, False, True) == 1.0 and vc.decided(2, 0, True, False) is None


def test_calibrate_simulated():
    hist = _sim_history()
    with tempfile.TemporaryDirectory() as d:
        hp, op = Path(d) / "h.json", Path(d) / "m.json"
        hp.write_text(json.dumps(hist), encoding="utf-8")
        old = vc.MIN_LIVE_ROUNDS
        vc.MIN_LIVE_ROUNDS = 500
        try:
            assert vc.main(["--history", str(hp), "--out", str(op)]) == 0
        finally:
            vc.MIN_LIVE_ROUNDS = old
        model = json.loads(op.read_text(encoding="utf-8"))
    assert set(model["next"]) == set(vc.NEXT_FEATS)
    live = model["live"]
    assert live is not None, model["report"]
    assert live["diff"] + live["ratio"] > 0                                # plus de vivants = plus de chances
    assert model["report"]["live"]["gain_pct"] > 5
    t = model["live_table"]
    assert t["5v4"] > 0.5 > t["4v5"] and t["2v1"] > t["1v2"]


def test_live_not_published_without_timeline():
    hist = _sim_history(40)
    for r in hist["rows"].values():
        r["detail"].pop("tl")
    model = vc.calibrate(sorted(hist["rows"].values(), key=lambda r: r["at"]))
    assert model["live"] is None and model["report"]["live"]["rounds"] == 0


def test_eco_model_with_money():
    """L'équipement décide en partie de la manche : le modèle avec l'argent doit le voir et être publié."""
    rng = random.Random(3)
    hist = _sim_history(70)
    for r in hist["rows"].values():
        seq = r["detail"]["seq"]
        eu, et = [], []
        for c in seq:
            rich = rng.random() < (0.75 if c == "V" else 0.25)       # l'équipe la mieux équipée gagne plus souvent
            eu.append(39 if rich else 12)
            et.append(12 if rich else 39)
        r["detail"]["eco_us"], r["detail"]["eco_them"] = eu, et
    old = vc.MIN_LIVE_ROUNDS
    vc.MIN_LIVE_ROUNDS = 500
    try:
        model = vc.calibrate(sorted(hist["rows"].values(), key=lambda r: r["at"]))
    finally:
        vc.MIN_LIVE_ROUNDS = old
    assert model.get("eco"), model["report"]["eco"]
    assert model["eco"]["w"]["loadout"] > 0 and model["eco"]["live"] is False
    rep = model["report"]["eco"]
    assert rep["gain_pct"] > rep["gain_pct_sans_argent"]
    t = model["eco_table"]
    assert t["full buy contre leur éco"] > 0.5 > t["ton éco contre leur full buy"]
    assert "Avec l'argent" in vc.report_text(model)


def test_eco_skipped_without_money():
    model = vc.calibrate(sorted(_sim_history(40)["rows"].values(), key=lambda r: r["at"]))
    assert "eco" not in model and model["report"]["eco"]["rounds"] == 0


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
