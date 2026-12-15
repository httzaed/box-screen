"""Tests des fonctions pures de pc_health.py (python3 test_pc_health.py)."""
import pc_health as ph


def test_parse_smi():
    g = ph.parse_smi("NVIDIA GeForce RTX 3070, 87, 71, 6123, 8192, 182.35, 220.00, 1905, 64")
    assert g["name"].startswith("NVIDIA") and g["util"] == 87 and g["temp"] == 71
    assert g["vram_used_mb"] == 6123 and g["power_w"] == 182.35 and g["fan_pct"] == 64
    g = ph.parse_smi("GPU, 12, 40, 500, 4096, [N/A], [N/A], 300, [N/A]")
    assert g["power_w"] is None and g["fan_pct"] is None and g["clock_mhz"] == 300
    assert ph.parse_smi("") is None


def test_parse_lhm():
    data = {"Text": "Sensor", "Children": [{"Text": "PC", "Children": [{"Text": "AMD Ryzen 7", "Children": [
        {"Text": "Temperatures", "Children": [{"Text": "Core (Tctl/Tdie)", "Value": "68,5 °C"}]},
        {"Text": "Load", "Children": [{"Text": "CPU Total", "Value": "40 %"}]}]}]}]}
    assert ph.parse_lhm_cpu_temp(data) == 68.5
    assert ph.parse_lhm_cpu_temp({"Text": "x"}) is None


def test_top_processes():
    rows = [("chrome.exe", 3.0, 100 * 1048576), ("chrome.exe", 2.0, 50 * 1048576),
            ("VALORANT-Win64-Shipping.exe", 22.5, 3000 * 1048576), ("python.exe", 1.0, 80 * 1048576)]
    top = ph.top_processes(rows, 2)
    assert [t["name"] for t in top] == ["VALORANT-Win64-Shipping", "chrome"]
    assert top[1]["cpu"] == 5.0 and top[1]["ram_mb"] == 150 and top[1]["count"] == 2


def test_parse_smi_limite_d_origine():
    g = ph.parse_smi("NVIDIA GeForce RTX 4090, 98, 66, 20000, 24564, 455.20, 480.00, 2700, 40, 480.00")
    assert g["power_limit_w"] == 480 and g["power_default_w"] == 480
    assert ph.conseil_w(g) == 384 and ph.conseil_w(None) == round(ph.DEFAUT_W * 0.8)


def carte(watts, limite=480.0, defaut=480.0):
    return {"power_w": watts, "power_limit_w": limite, "power_default_w": defaut}


T0 = 1_800_000_000.0           # un jour à 12 h passées (journée de Phospho : à partir de 6 h)


def test_garde_limite_trop_haute_une_fois_par_jour():
    g = ph.Garde()
    g.voir(T0, carte(120.0))
    texte = g.a_dire(T0)
    assert "480 watts" in texte and "384" in texte and "750" in texte and "—" not in texte
    g.dite(T0)
    assert g.a_dire(T0 + 3600) is None
    assert g.a_dire(T0 + 86400) is not None                     # le lendemain
    g = ph.Garde()
    g.voir(T0, carte(120.0, limite=384.0))                       # limite déjà baissée : rien à dire
    assert g.a_dire(T0) is None


def test_garde_un_pic_de_10_s_puis_dit_apres_la_partie():
    g = ph.Garde()
    for i in range(6):                                           # 12 s au-dessus de 394 W
        assert not g.voir(T0 + 2 * i, carte(420.0 + i, limite=384.0), en_partie=True)
    assert g.a_dire(T0) is None                                  # le pic n'est pas fini
    assert g.voir(T0 + 12, carte(200.0, limite=384.0))
    texte = g.a_dire(T0 + 20)
    assert "425 watts" in texte and "12 secondes" in texte and "pendant ta partie" in texte
    assert "bloquerais" not in texte                             # sa limite est déjà bonne
    assert len(texte) <= 200                                     # announce coupe au-delà
    g.dite(T0 + 20)
    assert g.a_dire(T0 + 60) is None
    etat = g.etat()
    assert ph.Garde(etat).pic_dit == T0 + 20


def test_garde_un_pic_court_ne_compte_pas_et_limite_haute_dans_la_meme_phrase():
    g = ph.Garde()
    g.voir(T0, carte(450.0))
    assert not g.voir(T0 + 4, carte(100.0))                      # 4 s : pas un pic
    assert g.pic is None
    for i in range(7):
        g.voir(T0 + 10 + 2 * i, carte(470.0))
    g.voir(T0 + 30, carte(100.0))
    texte = g.a_dire(T0 + 31)
    assert "tout à l'heure" in texte and "bloquerais sa limite à 384" in texte and len(texte) <= 200
    g.dite(T0 + 31)
    assert g.a_dire(T0 + 40) is None                             # la limite compte comme dite aussi


def test_resume_pour_la_page_de_reglages():
    g = ph.Garde()
    assert g.resume(T0) is None                                  # pas encore de mesure
    g.voir(T0, carte(150.0))
    g.voir(T0 + 2, carte(199.0))
    g.voir(T0 + 4, carte(120.0))
    r = g.resume(T0 + 5)
    assert (r["limite"], r["conseil"], r["limite_ok"], r["max_w"], r["max_t"]) == (480.0, 384, False, 199, T0 + 2)
    g.voir(T0 + 6, carte(120.0, limite=384.0))
    assert g.resume(T0 + 7)["limite_ok"]
    assert g.resume(T0 + 120) is None                            # mesure trop vieille
    g.voir(T0 + 86400, carte(90.0, limite=384.0))                # le lendemain : le plus haut repart
    assert g.resume(T0 + 86401)["max_w"] == 90


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("OK", n)
