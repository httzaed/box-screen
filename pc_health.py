"""Santé du PC pour le dashboard : CPU, RAM, GPU, disques, réseau, processus.

Échantillonnage en tâche de fond toutes les secondes, démarré au premier appel de snapshot().

    snapshot()  dict prêt à servir sur GET /api/pc

Sources :
    psutil                      CPU (total et par cœur), fréquence, RAM, swap, disques, réseau, processus
    nvidia-smi                  GPU NVIDIA : charge, température, VRAM, puissance, fréquence, ventilateur
    LibreHardwareMonitor        (optionnel) température CPU, si son serveur web est activé
                                (Options > Remote Web Server > Run, port 8085)

Garde de la carte graphique (14 décembre) : l'alimentation fait 750 W, la RTX 4090 doit rester sous 80 % de sa
limite d'origine (`Garde`). Deux cas, dits une fois par Phospho, au calme (phospho_memory.autonomous) :
    - sa limite réglée est au-dessus (« elle a le droit de tirer 480 W ») : une fois par jour ;
    - elle a tiré plus que ça pendant 10 s ou plus (`PIC_DUREE`) : après la partie, une fois toutes les 6 h.
État dans pc_health_alertes.json (hors git). `alerte_carte(now)` : la phrase à dire ou None ;
`alerte_carte_dite(now)` : elle a été dite. `resume_carte(now)` : pour la page de réglages.

Journal : pc_health_log.jsonl (hors git), une ligne toutes les 10 s (processeur, mémoire, carte graphique,
températures, les 5 processus les plus gourmands). Les processus Python portent le nom de leur script
(« python (align_worker.py calcul) ») pour savoir lequel consomme. Au-delà de 5 Mo : l'ancien passe en .1.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
import urllib.request
from collections import deque
from pathlib import Path

try:
    import psutil
except ImportError:          # psutil est déjà utilisé par render.py, mais on reste robuste
    psutil = None

HIST = 90                    # secondes d'historique pour les courbes
GAME_EXE = "valorant-win64-shipping.exe"
LHM_URL = "http://127.0.0.1:8085/data.json"
LOG = Path(__file__).resolve().with_name("pc_health_log.jsonl")
LOG_EVERY = 10               # secondes entre deux lignes du journal
LOG_MAX = 5 * 1024 * 1024

# Garde de la carte graphique
ALIM_W = 750                 # l'alimentation de Hedi
PART_CONSEILLEE = 0.80       # la carte reste sous 80 % de sa limite d'origine
DEFAUT_W = 480               # limite d'origine si nvidia-smi ne la donne pas (RTX 4090 Suprim Liquid X)
MARGE_W = 10                 # au-dessus du conseil de plus de 10 W : ça compte
PIC_DUREE = 10               # secondes au-dessus du conseil, d'affilée, pour un pic
PIC_ECART = 6 * 3600         # pas deux phrases sur un pic à moins de 6 h
ALERTES = Path(__file__).resolve().with_name("pc_health_alertes.json")

_lock = threading.Lock()
_started = False
_hist = {"cpu": deque(maxlen=HIST), "gpu": deque(maxlen=HIST), "ram": deque(maxlen=HIST)}
_state: dict = {"ok": False, "error": None, "updated": 0.0}
_proc_cache: dict = {}
_slow_pids: set = set()         # processus protégés, trop coûteux à mesurer
_labels: dict = {}              # pid → nom affiché (les Python avec leur script)
_SLOW_PROC_S = 0.005             # au-delà de 5 ms pour un processus : on arrête de le mesurer


def _find_smi() -> str | None:
    p = shutil.which("nvidia-smi")
    if p:
        return p
    for c in (r"C:\Windows\System32\nvidia-smi.exe", r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe"):
        if os.path.exists(c):
            return c
    return None


_SMI = _find_smi()


# ── Parsing (fonctions pures, testées dans test_pc_health.py) ───────────────

def _num(x):
    try:
        return float(str(x).strip())
    except (TypeError, ValueError):
        return None


def parse_smi(line: str) -> dict | None:
    """Une ligne CSV de nvidia-smi (voir _gpu) → dict. '[N/A]' devient None."""
    if not line or not line.strip():
        return None
    parts = [p.strip() for p in line.split(",")]
    parts += [None] * (10 - len(parts))
    name, util, temp, mu, mt, pw, pl, clk, fan, pd = parts[:10]
    return {"name": name or "GPU", "util": _num(util), "temp": _num(temp),
            "vram_used_mb": _num(mu), "vram_total_mb": _num(mt),
            "power_w": _num(pw), "power_limit_w": _num(pl),
            "clock_mhz": _num(clk), "fan_pct": _num(fan), "power_default_w": _num(pd)}


def parse_lhm_cpu_temp(data) -> float | None:
    """JSON de LibreHardwareMonitor → température CPU (« CPU Package » ou « Core (Tctl/Tdie) »)."""
    best = None

    def walk(node, in_temps=False):
        nonlocal best
        if not isinstance(node, dict):
            return
        text = str(node.get("Text") or "")
        temps = in_temps or text.lower() == "temperatures"
        if temps and any(k in text for k in ("CPU Package", "Tctl/Tdie", "Core (Tctl")):
            v = str(node.get("Value") or "").replace(",", ".").replace("°C", "").strip()
            try:
                best = float(v)
            except ValueError:
                pass
        for ch in node.get("Children") or []:
            walk(ch, temps)

    walk(data)
    return best


def top_processes(rows: list[tuple[str, float, int]], n: int = 5) -> list[dict]:
    """[(nom, cpu %, ram octets)] → regroupé par nom (Chrome = un seul), trié par CPU puis RAM."""
    agg: dict = {}
    for name, cpu, mem in rows:
        key = (name or "?").lower()
        a = agg.setdefault(key, {"name": name or "?", "cpu": 0.0, "ram_mb": 0.0, "count": 0})
        a["cpu"] += cpu or 0.0
        a["ram_mb"] += (mem or 0) / 1048576
        a["count"] += 1
    out = sorted(agg.values(), key=lambda a: (-a["cpu"], -a["ram_mb"]))[:n]
    for a in out:
        a["cpu"] = round(a["cpu"], 1)
        a["ram_mb"] = round(a["ram_mb"])
        a["name"] = a["name"][:-4] if a["name"].lower().endswith(".exe") else a["name"]
    return out


# ── Garde de la carte graphique ─────────────────────────────────────────────

def conseil_w(gpu: dict | None) -> int:
    """La puissance que la carte ne doit pas dépasser : 80 % de sa limite d'origine."""
    defaut = (gpu or {}).get("power_default_w") or DEFAUT_W
    return round(defaut * PART_CONSEILLEE)


def journee(now: float) -> str:
    """La journée de Phospho (elle commence à 6 h) : « 2026-12-14 »."""
    return time.strftime("%Y-%m-%d", time.localtime(now - 6 * 3600))


class Garde:
    """Surveille la puissance de la carte. Sans réseau ni IA : seulement ce que nvidia-smi a mesuré."""

    def __init__(self, etat: dict | None = None):
        etat = etat or {}
        self.limite_dite = etat.get("limite_dite", "")         # journée où la limite trop haute a été dite
        self.pic_dit = float(etat.get("pic_dit", 0) or 0)      # heure de la dernière phrase sur un pic
        self.pic = etat.get("pic")                             # pic pas encore dit : {max, duree, partie, fin}
        self.limite = None                                     # limite réglée trop haute (W), ou None
        self.conseil = conseil_w(None)
        self._debut = self._max = None
        self._partie = False
        self.vu = None                                         # dernière mesure : {limite, defaut, conseil, t}
        self.jour = ""                                         # le plus haut de la journée (pas gardé sur disque)
        self.max_jour = None                                   # (watts, heure)

    def etat(self) -> dict:
        return {"limite_dite": self.limite_dite, "pic_dit": self.pic_dit, "pic": self.pic}

    def voir(self, now: float, gpu: dict | None, en_partie: bool = False) -> bool:
        """Une mesure. Vrai si un pic vient d'être noté (l'état est à enregistrer)."""
        if not gpu:
            return False
        self.conseil = conseil_w(gpu)
        limite = gpu.get("power_limit_w")
        if limite is not None:
            self.limite = limite if limite > self.conseil + MARGE_W else None
        watts = gpu.get("power_w")
        self.vu = {"limite": limite, "defaut": gpu.get("power_default_w") or DEFAUT_W, "conseil": self.conseil,
                   "t": now}
        if watts is not None:
            jour = journee(now)
            if jour != self.jour or self.max_jour is None or watts > self.max_jour[0]:
                if jour != self.jour:
                    self.jour = jour
                self.max_jour = (watts, now)
        if watts is not None and watts > self.conseil + MARGE_W:
            if self._debut is None:
                self._debut, self._max, self._partie = now, watts, False
            self._max = max(self._max, watts)
            self._partie = self._partie or en_partie
            return False
        if watts is None or self._debut is None:
            return False
        debut, self._debut = self._debut, None
        duree = now - debut
        if duree < PIC_DUREE:
            return False
        if not self.pic or self._max > self.pic["max"]:
            self.pic = {"max": round(self._max), "duree": round(duree), "partie": self._partie, "fin": now}
        return True

    def resume(self, now: float) -> dict | None:
        """Pour la page de réglages : la limite, le conseil, le plus haut du jour. None sans mesure récente."""
        if not self.vu or now - self.vu["t"] > 60:
            return None
        haut = self.max_jour if self.jour == journee(now) else None
        return {**{k: self.vu[k] for k in ("limite", "defaut", "conseil")},
                "limite_ok": self.vu["limite"] is not None and self.vu["limite"] <= self.conseil + MARGE_W,
                "max_w": round(haut[0]) if haut else None, "max_t": haut[1] if haut else None}

    def a_dire(self, now: float) -> str | None:
        """La phrase de Phospho, ou None."""
        jour = journee(now)
        pic = self.pic if self.pic and now - self.pic_dit >= PIC_ECART else None
        limite = self.limite if self.limite and self.limite_dite != jour else None
        conseil, alim = self.conseil, ALIM_W
        if pic:
            quand = "pendant ta partie" if pic["partie"] else "tout à l'heure"
            texte = (f"Hedi, la carte graphique a tiré jusqu'à {pic['max']} watts pendant {pic['duree']} secondes, "
                     f"{quand}. C'est beaucoup pour ton alim de {alim}.")
            if self.limite:
                texte += f" Je bloquerais sa limite à {conseil} watts. Tu t'en occupes ?"
            return texte
        if limite:
            return (f"Hedi, ta carte graphique a le droit de tirer jusqu'à {round(limite)} watts. Avec ton alim de "
                    f"{alim}, je la bloquerais à {conseil}. Tu t'en occupes ?")
        return None

    def dite(self, now: float) -> None:
        """La phrase a été dite : plus rien avant demain (limite) ou 6 h (pic)."""
        if self.pic and now - self.pic_dit >= PIC_ECART:
            self.pic, self.pic_dit = None, now
        if self.limite:
            self.limite_dite = journee(now)


def _lire_alertes() -> dict:
    try:
        data = json.loads(ALERTES.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _ecrire_alertes(etat: dict) -> None:
    try:
        tmp = ALERTES.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(etat, ensure_ascii=False), encoding="utf-8")
        tmp.replace(ALERTES)
    except OSError:
        pass


_garde = Garde(_lire_alertes())


def alerte_carte(now: float | None = None) -> str | None:
    """Ce que Phospho doit dire sur la puissance de la carte graphique, ou None."""
    with _lock:
        return _garde.a_dire(time.time() if now is None else now)


def resume_carte(now: float | None = None) -> dict | None:
    """La limite de la carte, le conseil et le plus haut du jour (page de réglages, touche U)."""
    with _lock:
        return _garde.resume(time.time() if now is None else now)


def alerte_carte_dite(now: float | None = None) -> None:
    now = time.time() if now is None else now
    with _lock:
        _garde.dite(now)
        etat = _garde.etat()
    _ecrire_alertes(etat)


# ── Mesures ─────────────────────────────────────────────────────────────────

def _gpu() -> dict | None:
    if not _SMI:
        return None
    try:
        out = subprocess.run(
            [_SMI, "--query-gpu=name,utilization.gpu,temperature.gpu,memory.used,memory.total,"
                   "power.draw,power.limit,clocks.gr,fan.speed,power.default_limit",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=3,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        lines = out.stdout.strip().splitlines()
        return parse_smi(lines[0]) if lines else None
    except Exception:
        return None


def _cpu_temp() -> float | None:
    try:
        with urllib.request.urlopen(LHM_URL, timeout=0.8) as r:
            return parse_lhm_cpu_temp(json.loads(r.read().decode("utf-8", "replace")))
    except Exception:
        return None


def _procs() -> tuple[list[dict], dict | None]:
    n = psutil.cpu_count() or 1
    rows, seen, game = [], set(), None
    for p in psutil.process_iter(["name"]):
        pid = p.pid
        if pid == 0:
            continue
        seen.add(pid)
        cached = _proc_cache.get(pid)
        if cached is None:
            _proc_cache[pid] = p
            try:
                p.cpu_percent(None)          # premier relevé : la mesure arrive au tour suivant
            except Exception:
                pass
            continue
        name = _label(cached, (cached.info or {}).get("name") or "")
        # Les programmes protégés (services Windows, anti-triche…) obligent psutil à relire
        # la liste de tous les processus à chaque mesure, en bloquant le reste du programme
        # (images du boîtier, LEDs). On les repère une fois, puis on ne les mesure plus.
        if pid in _slow_pids and name.lower() != GAME_EXE:
            continue
        t_proc = time.perf_counter()
        try:
            with cached.oneshot():
                cpu = cached.cpu_percent(None) / n
                mem = cached.memory_info().rss
        except Exception:
            continue
        finally:
            if time.perf_counter() - t_proc > _SLOW_PROC_S:
                _slow_pids.add(pid)
        if name.lower() in ("system idle process", "idle", "memory compression"):
            continue
        rows.append((name, cpu, mem))
        if name.lower() == GAME_EXE:
            game = {"cpu": round(cpu, 1), "ram_mb": round(mem / 1048576)}
    for pid in list(_proc_cache):
        if pid not in seen:
            _proc_cache.pop(pid, None)
            _labels.pop(pid, None)
    _slow_pids.intersection_update(seen)
    return top_processes(rows), game


def _label(proc, name: str) -> str:
    """python.exe → « python (align_worker.py calcul) » : plusieurs scripts tournent sous le même nom."""
    if not name.lower().startswith("python"):
        return name
    pid = proc.pid
    if pid not in _labels:
        try:
            args = proc.cmdline()
            script = next((os.path.basename(a) for a in args[1:] if a.lower().endswith(".py")), None)
            extra = " calcul" if "--calcul" in args else " voix" if "--jouer" in args else ""
            _labels[pid] = f"python ({script}{extra}).exe" if script else name
        except Exception:
            _labels[pid] = name
    return _labels[pid]


def _log(entry: dict) -> None:
    try:
        if LOG.exists() and LOG.stat().st_size > LOG_MAX:
            LOG.replace(LOG.with_name(LOG.name + ".1"))
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _disks() -> list[dict]:
    out = []
    for part in psutil.disk_partitions(all=False):
        if "cdrom" in part.opts or not part.fstype:
            continue
        try:
            u = psutil.disk_usage(part.mountpoint)
        except Exception:
            continue
        out.append({"mount": part.mountpoint.rstrip("\\/") or part.mountpoint, "pct": round(u.percent),
                    "used_gb": round(u.used / 1e9), "total_gb": round(u.total / 1e9)})
    return out[:4]


def _loop() -> None:
    psutil.cpu_percent(None)
    psutil.cpu_percent(None, percpu=True)
    last_net = last_disk = None
    gpu, procs, game, disks, cpu_temp = None, [], None, [], None
    tick = 0
    while True:
        t0 = time.time()
        try:
            cpu = psutil.cpu_percent(None)
            cores = psutil.cpu_percent(None, percpu=True)
            freq = psutil.cpu_freq()
            vm, sw = psutil.virtual_memory(), psutil.swap_memory()
            net, dio = psutil.net_io_counters(), psutil.disk_io_counters()
            net_rate = disk_rate = None
            if last_net:
                dt = max(0.2, t0 - last_net[0])
                net_rate = {"down_bps": (net.bytes_recv - last_net[1].bytes_recv) / dt,
                            "up_bps": (net.bytes_sent - last_net[1].bytes_sent) / dt}
            if last_disk and dio:
                dt = max(0.2, t0 - last_disk[0])
                disk_rate = {"read_bps": (dio.read_bytes - last_disk[1].read_bytes) / dt,
                             "write_bps": (dio.write_bytes - last_disk[1].write_bytes) / dt}
            last_net, last_disk = (t0, net), ((t0, dio) if dio else None)
            if tick % 10 == 0:
                procs, game = _procs()
            if tick % 2 == 0:
                gpu = _gpu()
                with _lock:
                    note = _garde.voir(t0, gpu, game is not None)
                    etat = _garde.etat() if note else None
                if etat:
                    _ecrire_alertes(etat)
                    print(f"[PC] la carte graphique a tiré {etat['pic']['max']} W pendant "
                          f"{etat['pic']['duree']} s (conseil : {_garde.conseil} W)", flush=True)
            if tick % 5 == 0:
                cpu_temp = _cpu_temp()
            if tick % 30 == 0:
                disks = _disks()
            with _lock:
                _hist["cpu"].append(round(cpu, 1))
                _hist["ram"].append(round(vm.percent, 1))
                _hist["gpu"].append(gpu["util"] if gpu and gpu.get("util") is not None else None)
                _state.update({
                    "ok": True, "error": None, "updated": t0,
                    "cpu": {"pct": round(cpu, 1), "cores": [round(c) for c in cores],
                            "freq_mhz": round(freq.current) if freq else None,
                            "count": psutil.cpu_count(), "temp": cpu_temp},
                    "ram": {"pct": round(vm.percent, 1), "used_gb": round(vm.used / 1073741824, 1),
                            "total_gb": round(vm.total / 1073741824, 1)},
                    "swap": {"pct": round(sw.percent, 1)},
                    "gpu": gpu, "disks": disks, "net": net_rate, "disk_io": disk_rate,
                    "procs": procs, "game": game,
                    "uptime_s": round(t0 - psutil.boot_time()),
                })
            if tick % LOG_EVERY == 0:
                g = gpu or {}
                _log({"t": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t0)),
                      "cpu": round(cpu, 1), "cpu_max_coeur": round(max(cores)) if cores else None,
                      "cpu_temp": cpu_temp, "ram": round(vm.percent, 1),
                      "gpu": g.get("util"), "gpu_temp": g.get("temp"), "vram_mo": g.get("vram_used_mb"),
                      "gpu_w": g.get("power_w"), "gpu_limite_w": g.get("power_limit_w"), "jeu": game,
                      "top": [[p["name"], p["cpu"], p["ram_mb"]] for p in procs]})
        except Exception as e:
            with _lock:
                _state.update({"ok": False, "error": str(e)[:200]})
        tick += 1
        time.sleep(max(0.1, 1.0 - (time.time() - t0)))


def start() -> None:
    """Lance la mesure en fond (une fois). Appelé au démarrage du serveur, pour que le journal tourne
    même sans dashboard ouvert."""
    global _started
    if psutil is None or _started:
        return
    _started = True
    threading.Thread(target=_loop, name="pc-health", daemon=True).start()


def mood_heat(now: float) -> bool:
    """Température déjà mesurée, sans recopier l'historique du dashboard."""
    with _lock:
        if not _state.get("ok") or not 0 <= now - (_state.get("updated") or 0) <= 15:
            return False
        gpu = (_state.get("gpu") or {}).get("temp")
        cpu = (_state.get("cpu") or {}).get("temp")
    return (gpu is not None and gpu >= 83) or (cpu is not None and cpu >= 90)


def snapshot() -> dict:
    if psutil is None:
        return {"ok": False, "error": "psutil absent : python3 -m pip install psutil"}
    start()
    with _lock:
        out = dict(_state)
        out["hist"] = {k: list(v) for k, v in _hist.items()}
        out["gpu_source"] = "nvidia-smi" if _SMI else None
    return out
