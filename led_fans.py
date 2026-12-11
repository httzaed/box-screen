"""
led_fans.py — Contrôleur LED pour Box Screen
  Mapping réel (led_map.json) :
    fans     : indices 0-14   (15 LEDs en parallèle sur tous les fans)
    case     : indices 15-49  (35 LEDs)
    keyboard : device séparé (Logitech G915, 117 LEDs)
    skip     : indices 50-119 (ignorées sur le device principal)

  Modes case     : off | wave | beat
  beat (Rythme)  : flash couleur 1 sur les kicks, couleur 2 sur la caisse claire,
                   scintillement léger sur les charleys, lueur de 6 % entre les coups
  Modes fans     : off | spin_bpm | spin_fixed | static | beat_pulse | beat_pulse_dual
  Modes keyboard : off | static | wave | beat_pulse | beat_pulse_dual | sync_fans

  beat_pulse_dual : mix de fan_color (basses) et fan_color2 (aigus) en temps réel
  sync_fans      : couleur des fans sur le clavier, luminosité fixe sans pulsation
"""
import time
import math
import json
import threading
import subprocess
from pathlib import Path

from openrgb.utils import RGBColor

# ── Mapping (chargé depuis led_map.json, sinon valeurs connues) ───────────────
_HERE = Path(__file__).parent

def _load_map():
    try:
        data = json.loads((_HERE / "led_map.json").read_text())
        groups       = data["groups"]
        zone_idx     = data["zone_idx"]
        zone_offset  = data["zone_offset"]
        fans_idxs    = sorted(groups.get("fans", []))
        case_idxs    = sorted(groups.get("case", []))
        mb_idxs      = sorted(groups.get("mainboard", []))

        # Clavier (device séparé)
        kb_cfg = data.get("keyboard", {})
        kb_device_idx = kb_cfg.get("device_idx", None)
        kb_leds = kb_cfg.get("leds", 117)  # Valeur par défaut pour G915

        return zone_idx, zone_offset, fans_idxs, case_idxs, mb_idxs, kb_device_idx, kb_leds
    except Exception as e:
        print(f"[LED] led_map.json introuvable ou invalide ({e}) — valeurs par défaut")
        return 1, 0, list(range(0, 15)), list(range(15, 50)), [], None, 117

ZONE_IDX, ZONE_OFFSET, FAN_IDXS, CASE_IDXS, MB_IDXS, KEYBOARD_DEVICE_IDX, KEYBOARD_LEDS = _load_map()

def _mapped_indices(device):
    """Validate the saved layout before using it on the connected hardware."""
    total = len(device.leds)
    groups = (FAN_IDXS, CASE_IDXS, MB_IDXS)
    if any(not 0 <= ZONE_OFFSET + idx < total for group in groups for idx in group):
        print(f"[LED] Mapping incompatible avec '{device.name}' ({total} LEDs, "
              f"offset={ZONE_OFFSET}) — fans/case désactivés. "
              "Configurer les zones ARGB dans OpenRGB puis refaire led_map.json avec map_leds.py.")
        return [], []
    return list(FAN_IDXS), list(CASE_IDXS)

FAN_LEDS  = len(FAN_IDXS)   # 15 — position 0-14 = 1 LED sur chaque fan simultanément
FRAME_TIME = 0.020           # ~50 fps
_led_timing = {}

def get_timing():
    return dict(_led_timing)

last_progress = time.monotonic()


def _pulse_envelope(previous, target, dt):
    """Fast kick attack, soft release, and no residual glow in silence."""
    target = min(1.0, max(0.0, target))
    tau = 0.008 if target > previous else 0.075
    level = previous + (target - previous) * (-math.expm1(-max(0.0, dt) / tau))
    return 0.0 if target < 0.003 and level < 0.003 else level


def _send_frame(device, colors, keyboard, keyboard_colors):
    """Stream colors without device-state reads; isolate keyboard failures."""
    if device is not None:
        device.set_colors(colors, fast=True)
    if keyboard is not None:
        try:
            keyboard.set_colors(keyboard_colors, fast=True)
        except Exception as error:
            return error
    return None

# ── Clavier OpenRGB ─────────────────────────────────────────────────────────────
_keyboard_device = None
_keyboard_lock = threading.Lock()

# ── Palette ───────────────────────────────────────────────────────────────────
from led_colors import COLORS, resolve_color
from rhythm_dsp import beat_mix

# ── Couleur partagée pour synchronisation avec visualiseur ───────────────────────
import threading
_fan_color_lock = threading.Lock()
_current_fan_color = (255, 105, 180)  # Couleur actuelle des fans (RGB 0-255)
_fan_mix_ratio = 0.0  # Ratio de mix 0-1 (pour debug)

# ── State intelligent pour beat_pulse_dual ─────────────────────────────────────
class BeatPulseDualState:
    """État partagé pour le beat_pulse_dual intelligent."""
    __slots__ = (
        'beat_count', 'last_beat_seq', 'last_beat_time',
        'last_colors'
    )

    def __init__(self):
        self.beat_count = 0
        self.last_beat_seq = -1
        self.last_beat_time = 0.0
        self.last_colors = None  # Pour détecter les changements de couleurs

    def should_reset(self, col1, col2):
        """Vérifie si les couleurs ont changé et réinitialise si nécessaire."""
        current_colors = (col1, col2)
        if self.last_colors != current_colors:
            self.last_colors = current_colors
            self.beat_count = 0  # Reset pour synchroniser l'alternance
            return True
        return False


_dual_state = BeatPulseDualState()

# Mode Rythme : lueur minimale entre deux coups (évite l'effet stroboscope)
BEAT_FLOOR = 0.06
_beat_mix_state = {}   # zone -> dernier mélange couleur 1 / couleur 2


# ── Rythme prévu (rythme_prevu.py) : quand le morceau a une analyse calée sur ce qui joue, les coups
# viennent de l'analyse (sans retard), et chaque partie a sa lumière. Sinon, tout reste comme avant (le direct).
PARTIE_LUMIERE = {"intro": 0.6, "couplet": 0.75, "pont": 0.85, "refrain": 1.0, "fin": 0.6, "morceau": 1.0}
_drops_vus = [None, None]      # drops déjà passés et morceau : un flash blanc par nouveau drop, pas à l'arrivée en cours de morceau


def _niveaux_rythme(bs, release):
    """Les coups prévus par l'analyse si elle est calée, sinon ceux entendus en direct (bpm_source)."""
    try:
        import rythme_prevu
        prevu = rythme_prevu.niveaux(release)
    except Exception:
        prevu = None
    return prevu if prevu is not None else bs.get_rhythm_levels(release)


def _temps_rythme(bs):
    """Le dernier temps (heure, n°) : prévu si l'analyse est calée, sinon le direct."""
    try:
        import rythme_prevu
        prevu = rythme_prevu.temps()
    except Exception:
        prevu = None
    return prevu if prevu is not None else bs.get_beat_event()


def lumiere_structure(moment, phase):
    """(facteur de luminosité, couleurs inversées ?) selon la partie du morceau.
    moment : rythme_prevu.moment(), phase : rythme_prevu.phase() (ou None).
    Coupure : tout s'éteint. Montée : la lumière monte et clignote de plus en plus vite jusqu'au drop.
    Refrain : les deux couleurs s'échangent (le même refrain revient toujours avec la même lumière)."""
    if not moment:
        return 1.0, False
    if moment.get("coupure"):
        return 0.0, False
    p = moment.get("montee")
    if p is not None:
        base = 0.35 + 0.65 * p
        if phase:
            div = 1 if p < 0.5 else 2 if p < 0.85 else 4            # un flash par temps, puis par demi, puis par quart
            sous = (phase[0] * div) % 1.0
            age = sous * phase[1] / div
            return base * (0.35 + 0.65 * math.exp(-age / 0.06)), False
        return base, False
    nom = moment.get("partie")
    return PARTIE_LUMIERE.get(nom, 1.0), nom == "refrain"


def _get_current_fan_color() -> tuple:
    """Retourne la couleur actuelle des fans pour synchronisation."""
    with _fan_color_lock:
        return _current_fan_color

# ── Config runtime ────────────────────────────────────────────────────────────
_CFG_FILE = _HERE / "led_config.json"

_CFG_DEFAULTS = {
    "rhythm_mode": "impacts",
    "rhythm_sensitivity": 1.0,
    "rhythm_intensity": 1.0,
    "rhythm_release": 0.09,
    "fan_rhythm": "kick",
    "case_rhythm": "snare",
    "keyboard_rhythm": "high",
    "case_mode":     "beat",
    "fan_mode":      "static",
    "keyboard_mode": "sync_fans",  # couleur des fans, sans leur pulsation
    "case_color":    "violet",
    "case_color2":   "cyan",
    "fan_color":     "violet",
    "fan_color2":    "cyan",        # utilisée pour les highs en beat_pulse_dual
    "keyboard_color": "violet",
    "keyboard_color2": "cyan",
    "case_speed":    1.0,
    "fan_speed":     1.0,
    "keyboard_speed": 1.0,
    "case_length":   1.0,
    "brightness":    1.0,
    "case_decay":    0.45,
    "keyboard_enabled": True,
    "keyboard_min_brightness": 0.30,
    "win_flames": True,             # flammes sur les ventilateurs après 3 victoires de suite à Valorant
}

def _load_cfg():
    try:
        saved = json.loads(_CFG_FILE.read_text())
        merged = dict(_CFG_DEFAULTS)
        for k, v in saved.items():
            if k in merged:
                merged[k] = v
        print(f"[LED] config chargée depuis {_CFG_FILE.name}")
        return merged
    except Exception:
        return dict(_CFG_DEFAULTS)

def _save_cfg(cfg):
    try:
        _CFG_FILE.write_text(json.dumps(cfg, indent=2))
    except Exception as e:
        print(f"[LED] save config: {e}")

_cfg_lock = threading.Lock()
_cfg = _load_cfg()

# ── Debounce pour l'écriture de la config ───────────────────────────────────────
_cfg_dirty = False
_cfg_timer = None
_cfg_timer_lock = threading.Lock()
_DEBOUNCE_DELAY = 2.0  # secondes

def _flush_config():
    """Écrit la config sur disque (appelé par le timer)."""
    global _cfg_dirty, _cfg_timer
    with _cfg_lock:
        with _cfg_timer_lock:
            _cfg_timer = None
            if _cfg_dirty:
                _save_cfg(dict(_cfg))
                _cfg_dirty = False

def _schedule_flush():
    """Programme l'écriture de la config avec debounce."""
    global _cfg_timer
    with _cfg_timer_lock:
        # Annuler le timer existant
        if _cfg_timer is not None:
            _cfg_timer.cancel()
        # Programmer un nouveau timer
        _cfg_timer = threading.Timer(_DEBOUNCE_DELAY, _flush_config)
        _cfg_timer.daemon = True  # Ne bloque pas l'arrêt du programme
        _cfg_timer.start()

def get_cfg() -> dict:
    with _cfg_lock:
        return dict(_cfg)

def set_cfg(**kwargs):
    global _cfg_dirty
    with _cfg_lock:
        for k, v in kwargs.items():
            if k in _cfg:
                _cfg[k] = v
        # Marquer dirty et programmer l'écriture
        _cfg_dirty = True
        _schedule_flush()


# ── OpenRGB singleton ─────────────────────────────────────────────────────────
def _connect():
    """Connecte au device principal (case/fans)."""
    try:
        import led_wave as _lw
        if not _lw._ensure_server():
            return False, None
        device = _lw._device
        saved = json.loads((_HERE / "led_map.json").read_text(encoding="utf-8"))
        zones = saved.get("zones", [])
        if zones:
            if saved.get("device") != device.name or [z.name for z in device.zones] != [z["name"] for z in zones]:
                print("[LED] Peripherique different du mapping — refaire map_leds.py")
                # Ne pas rester accroché à cet appareil : le bon peut arriver plus tard.
                _lw.forget_device()
                return False, None
            for index, config in enumerate(zones):
                zone = device.zones[index]
                if len(zone.leds) != config["size"]:
                    if not zone.name.upper().startswith("D_LED"):
                        print("[LED] Zone fixe incompatible avec le mapping")
                        return False, None
                    zone.resize(config["size"])
                    time.sleep(0.1)
                    device.update()
                    if len(device.zones[index].leds) != config["size"]:
                        print("[LED] Taille ARGB refusee par OpenRGB")
                        return False, None
        # Resizing ARGB outputs can reset the hardware effect. Reclaim direct
        # control after restoring all sizes, including on subsequent retries.
        device.set_custom_mode()
        print(f"[LED] Device principal: {device.name}  —  zones: {[z.name for z in device.zones]}")
        return True, device
    except Exception as e:
        print(f"[LED] connexion device principal échouée: {type(e).__name__}: {e}")
        # led_wave garde l'appareil en mémoire : si sa connexion est morte, le
        # réutiliser ferait échouer toutes les tentatives suivantes. On le jette
        # (et le clavier avec) pour que le prochain essai rouvre une connexion.
        global _keyboard_device
        try:
            import led_wave as _stale
            _stale._device = None
        except Exception:
            pass
        _keyboard_device = None
        return False, None


def _select_keyboard(devices, expected_name=None):
    if expected_name:
        match = next((d for d in devices if d.name == expected_name), None)
        if match is not None:
            return match
    candidates = [d for d in devices if "G915" in d.name.upper()]
    if len(candidates) == 1:
        return candidates[0]
    candidates = [d for d in devices if "KEYBOARD" in d.name.upper()]
    return candidates[0] if len(candidates) == 1 else None


def _prepare_keyboard(kb):
    """Select the SDK's per-LED mode and restore its hardware brightness."""
    print(f"[LED] Modes clavier: {[m.name for m in kb.modes]}")
    kb.set_custom_mode()
    time.sleep(0.1)
    mode = kb.modes[kb.active_mode]
    maximum = getattr(mode, "brightness_max", None)
    minimum = getattr(mode, "brightness_min", None)
    if isinstance(maximum, (int, float)) and isinstance(minimum, (int, float)) and maximum > minimum:
        mode.brightness = maximum
    # Re-send even if the SDK already reports Direct; hardware may have reset.
    kb.set_mode(mode, force=True)
    time.sleep(0.1)
    print(f"[LED] Mode clavier: {mode.name}, luminosite={getattr(mode, 'brightness', 'n/a')}")


_keyboard_missing_logged = False
_ghub_last_error = None


def _openrgb_keyboard(expected_name):
    """Clavier vu par OpenRGB, ou None. Ferme toujours la connexion inutilisée."""
    client = None
    try:
        import led_wave as _lw
        if not _lw._ensure_server():
            return None
        from openrgb import OpenRGBClient
        client = OpenRGBClient()
        kb = _select_keyboard(client.devices, expected_name)
        if kb is None:
            return None
        _prepare_keyboard(kb)
        client = None  # le clavier garde cette connexion
        return kb
    except Exception as e:
        print(f"[LED] connexion clavier OpenRGB échouée: {e}")
        return None
    finally:
        if client is not None:
            try:
                client.disconnect()
            except Exception:
                pass


def _ghub_keyboard(n_leds):
    """Clavier piloté via G Hub (quand G Hub le garde), ou None."""
    global _ghub_last_error
    try:
        from ghub_keyboard import GHubKeyboard
        kb = GHubKeyboard(n_leds=n_leds)
        _ghub_last_error = None
        return kb
    except Exception as e:
        if str(e) != _ghub_last_error:
            print(f"[LED] G Hub: {e}")
            _ghub_last_error = str(e)
        return None


def _connect_keyboard():
    """Connecte le clavier RGB : OpenRGB d'abord, sinon via G Hub."""
    global _keyboard_device, _keyboard_missing_logged
    with _keyboard_lock:
        if _keyboard_device is not None:
            return True, _keyboard_device

        # Les indices changent quand OpenRGB détecte de nouveaux périphériques.
        try:
            kb_cfg = json.loads((_HERE / "led_map.json").read_text(encoding="utf-8")).get("keyboard", {})
        except Exception:
            kb_cfg = {}
        expected_name = kb_cfg.get("name")
        kb = _openrgb_keyboard(expected_name) or _ghub_keyboard(kb_cfg.get("leds", 94))
        if kb is None:
            if not _keyboard_missing_logged:
                print(f"[LED] Clavier introuvable ({expected_name}) ni dans OpenRGB ni via G Hub — nouvel essai de plus en plus espacé")
                _keyboard_missing_logged = True
            return False, None
        _keyboard_missing_logged = False
        _keyboard_device = kb
        print(f"[LED] Clavier connecté: {kb.name} ({len(kb.leds)} LEDs)")
        return True, _keyboard_device


def _ensure_keyboard():
    """S'assure que le clavier est connecté (réessaye si nécessaire)."""
    global _keyboard_device
    if _keyboard_device is not None:
        return True, _keyboard_device

    # Tenter de reconnecter
    return _connect_keyboard()


# ── Vitesse rotation ──────────────────────────────────────────────────────────
def _rot_step() -> float:
    try:
        import bpm_source
        bpm = bpm_source.get_bpm()
        if bpm is not None:
            # 1 tour complet par beat = FAN_LEDS positions en 60/bpm secondes
            return FAN_LEDS * (bpm / 60.0) * FRAME_TIME
    except ImportError:
        pass
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=fan.speed", "--format=csv,noheader,nounits"],
            text=True, timeout=1
        ).strip()
        pct = float(out.split("\n")[0])
        return 0.15 + (0.55 - 0.15) * (pct / 100.0)
    except Exception:
        return 0.25


# ── Animation ─────────────────────────────────────────────────────────────────
def _clamp(v): return max(0, min(255, int(v)))

_win32 = None


def _win32_api():
    """user32 et la structure MonitorInfo, préparés une seule fois (appelé toutes les 0,5 s)."""
    global _win32
    if _win32 is None:
        import ctypes
        from ctypes import wintypes

        class MonitorInfo(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.GetForegroundWindow.restype = wintypes.HWND
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
        user32.MonitorFromWindow.restype = wintypes.HANDLE
        user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MonitorInfo)]
        _win32 = (user32, MonitorInfo)
    return _win32


def _valorant_breathe_multiplier(view):
    if not view or view[0] not in ("round", "spike"):
        return 1.0
    mode, data = view
    allies, enemies = data["alive"]
    if not (1 <= allies <= 5 and 1 <= enemies <= 5):
        return 1.0
    pressure = (5 - allies) * 0.14 + max(0, enemies - allies) * 0.08
    if allies == 1:
        pressure += 0.22
    if mode == "spike":
        from render_valorant import SPIKE_S
        elapsed = 1.0 - min(1.0, max(0.0, data["left"] / SPIKE_S))
        pressure += 0.35 + 0.75 * elapsed
    return 1.0 + min(1.8, pressure)


def _fan_rings(fan_idxs):
    """Découpe la liste des LEDs ventilateurs en anneaux (suites d'indices qui se suivent)."""
    rings, cur = [], []
    for idx in fan_idxs:
        if cur and idx != cur[-1] + 1:
            rings.append(cur)
            cur = []
        cur.append(idx)
    if cur:
        rings.append(cur)
    return rings


def _spike_fans(all_colors, fan_idxs, left, now, mk):
    """Compte à rebours de la spike sur les ventilateurs.

    Chaque anneau est rouge en proportion du temps restant et se vide en continu
    (la dernière LED s'éteint progressivement). Les 10 dernières secondes, il
    clignote de plus en plus vite (2 à 8 fois par seconde).
    """
    from render_valorant import SPIKE_S
    left = max(0.0, left)
    frac = min(1.0, left / SPIKE_S)
    dim = 1.0
    if left <= 10.0:
        hz = 2.0 + 6.0 * (1.0 - left / 10.0)
        dim = 1.0 if math.sin(now * 2 * math.pi * hz) > 0 else 0.15
    for ring in _fan_rings(fan_idxs):
        lit = frac * len(ring)
        for i, idx in enumerate(ring):
            level = max(0.0, min(1.0, lit - i))
            all_colors[ZONE_OFFSET + idx] = mk(255, 0, 0, level * dim)


STREAK_WINS = 3                 # victoires de suite pour allumer les flammes
STREAK_FRESH_S = 3 * 3600       # elles s'éteignent 3 h après le début du dernier match gagné
_NO_STREAK_MODES = ("Deathmatch", "Combat à mort")


def _win_streak(matches, now=None):
    """Victoires de suite dans les derniers matchs de Valorant (le plus récent d'abord, comme
    valorant_source._state["matches"]). Les deathmatchs ne comptent pas. 0 si le dernier match est trop vieux."""
    import datetime as _dt
    now = time.time() if now is None else now
    streak, newest = 0, None
    for m in matches or []:
        if not isinstance(m, dict) or m.get("mode") in _NO_STREAK_MODES:
            continue
        if newest is None:
            newest = m
        if m.get("result") != "win":
            break
        streak += 1
    if not streak:
        return 0
    try:
        started = _dt.datetime.fromisoformat(str(newest.get("started_at")).replace("Z", "+00:00")).timestamp()
    except (ValueError, TypeError):
        return 0
    return streak if now - started <= STREAK_FRESH_S else 0


def _flame_fans(all_colors, fan_idxs, now, mk):
    """Flammes sur les ventilateurs : chaque LED vacille à son rythme, du rouge sombre à l'orange vif."""
    for ring in _fan_rings(fan_idxs):
        for i, idx in enumerate(ring):
            slow = 0.5 + 0.5 * math.sin(now * 5.1 + i * 1.9)
            fast = 0.5 + 0.5 * math.sin(now * 13.7 + i * 0.7 + 1.3)
            heat = 0.25 + 0.75 * slow * (0.55 + 0.45 * fast)
            all_colors[ZONE_OFFSET + idx] = mk(255, 30 + 140 * heat * heat, 0, 0.3 + 0.7 * heat)


# ── Effets courts demandés par le dashboard (classement du dimanche : flash à chaque place, or pour le numéro 1) ──
EFFETS = {"place": 0.9, "or": 7.0}      # durée en secondes
_effet = {"kind": None, "start": 0.0}


def effet(kind, now=None):
    """Lance un effet court sur les ventilateurs et le boîtier. kind : "place" ou "or". False si inconnu."""
    if kind not in EFFETS:
        return False
    _effet.update(kind=kind, start=time.monotonic() if now is None else now)
    return True


def effet_couleur(kind, t, i):
    """(r, g, b, intensité) de la LED n° i, t secondes après le début de l'effet, ou None : l'effet est fini."""
    if kind not in EFFETS or not 0 <= t < EFFETS[kind]:
        return None
    if kind == "place":                  # flash blanc qui s'éteint
        return 255, 255, 255, 0.25 + 0.75 * (1 - t / EFFETS["place"])
    wave = 0.5 + 0.5 * math.sin(t * 6.0 + i * 0.55)          # or qui scintille, puis s'éteint la dernière seconde
    fade = min(1.0, (EFFETS["or"] - t) / 1.0)
    return 255, int(150 + 60 * wave), 20, (0.45 + 0.55 * wave) * fade


def _effet_leds(all_colors, idxs, now, mk):
    kind = _effet["kind"]
    if kind is None:
        return
    t = now - _effet["start"]
    if effet_couleur(kind, t, 0) is None:
        _effet["kind"] = None
        return
    for i, idx in enumerate(idxs):
        r, g, b, level = effet_couleur(kind, t, i)
        all_colors[ZONE_OFFSET + idx] = mk(r, g, b, level)


def _keyboard_hud_colors(state, mk):
    colors = {}
    if state is None:
        return colors
    hud, _, left = state
    ult = hud.get("ult")
    if hud.get("spectating") is False and ult and ult[0] == ult[1] and ult[1] > 0:
        colors["X"] = mk(255, 185, 0)
    if left is not None:
        from render_valorant import SPIKE_S
        lit = math.ceil(12 * left / SPIKE_S)
        for i in range(1, 13):
            colors[f"F{i}"] = mk(255 if i <= lit else 0, 0, 0)
    return colors


def _rythme_clavier():
    """Les couleurs du jeu de rythme (rythme.clavier), ou None hors partie. Ne lève jamais."""
    try:
        import rythme
        return rythme.clavier()
    except Exception:
        return None


def _keyboard_hud_indices(keyboard):
    if keyboard is None or hasattr(keyboard, "key_colors"):
        return {}
    return {led.name.upper().removeprefix("KEY: ").strip(): i
            for i, led in enumerate(keyboard.leds)}


def _valorant_fullscreen_active():
    """Only override LEDs while Valorant is foreground and fills its monitor."""
    import ctypes
    from ctypes import wintypes
    import psutil

    user32, MonitorInfo = _win32_api()
    window = user32.GetForegroundWindow()
    if not window:
        return False
    pid = wintypes.DWORD()
    if not user32.GetWindowThreadProcessId(window, ctypes.byref(pid)):
        return False
    try:
        name = psutil.Process(pid.value).name().lower()
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return False
    if name not in {"valorant.exe", "valorant-win64-shipping.exe"}:
        return False
    rect = wintypes.RECT()
    info = MonitorInfo()
    info.cbSize = ctypes.sizeof(info)
    monitor = user32.MonitorFromWindow(window, 2)  # nearest monitor
    if not monitor or not user32.GetWindowRect(window, ctypes.byref(rect)):
        return False
    if not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return False
    bounds = info.rcMonitor
    # Allow invisible window borders; works for exclusive and borderless fullscreen.
    return all(abs(a - b) <= 8 for a, b in zip(
        (rect.left, rect.top, rect.right, rect.bottom),
        (bounds.left, bounds.top, bounds.right, bounds.bottom)))

def run(stop_event: threading.Event, get_colors=None):
    global last_progress, _keyboard_device
    import traceback
    print(f"[LED] run() START: stop_event={stop_event.is_set()}")
    while not stop_event.is_set():
        last_progress = time.monotonic()
        try:
            print(f"[LED] run() calling _run_inner()")
            _run_inner(stop_event)
            # Si _run_inner retourne sans exception (e.g. connexion échouée),
            # attendre avant de réessayer pour éviter une boucle serrée
            stop_event.wait(2)
        except Exception:
            traceback.print_exc()
            # Discard stale devices so the next attempt opens a fresh connection.
            import led_wave
            led_wave._device = None
            _keyboard_device = None
            stop_event.wait(2)
    print(f"[LED] run() END: stop_event={stop_event.is_set()}")


def _run_inner(stop_event):
    global last_progress, _keyboard_device
    print(f"[LED] _run_inner START: stop_event={stop_event.is_set()}")
    ok, device = _connect()
    print(f"[LED] _connect returned: ok={ok}")
    if not ok:
        print(f"[LED] _connect FAILED, returning")
        return

    # Connecter le clavier si enabled
    kb_ok, keyboard = _connect_keyboard() if get_cfg().get("keyboard_enabled", True) else (False, None)

    total_leds  = len(device.leds)
    fan_idxs, case_idxs = _mapped_indices(device)
    main_enabled = bool(fan_idxs or case_idxs)
    if not main_enabled and not keyboard:
        stop_event.wait(2)
        return
    all_colors  = [RGBColor(0, 0, 0)] * total_leds
    kb_leds = len(keyboard.leds) if keyboard else 0
    hud_indices = _keyboard_hud_indices(keyboard)
    kb_colors   = [RGBColor(0, 0, 0)] * kb_leds if keyboard else None

    # BPM source
    try:
        import bpm_source
        bpm_source.start()
        print("[LED] BPM source démarrée")
        import rythme_prevu
        rythme_prevu.demarrer()
    except Exception as e:
        print(f"[LED] BPM source: {e}")

    angle         = 0.0   # shared spin/comet offset
    wave_off      = 0.0
    hue_off       = 0.0
    breathe_t     = 0.0
    breathe_stamp = [None]

    import colorsys

    print(f"[LED] fans={fan_idxs}  case={case_idxs}  total={total_leds}")
    if keyboard:
        print(f"[LED] Clavier actif: {keyboard.name} ({kb_leds} LEDs)")

    # Debug timer (affiche le niveau audio toutes les 5s)
    _debug_last_print = 0.0
    _keyboard_error_t = float('-inf')
    keyboard_retry_delay = 5.0
    keyboard_retry_at = time.monotonic() + keyboard_retry_delay

    pulse_level = 0.0
    pulse_mix = 0.0
    previous_frame = time.monotonic() - FRAME_TIME
    last_sound_at = previous_frame
    valorant_active = False
    valorant_breathe_t = 0.0
    valorant_target = valorant_speed = 1.0
    valorant_in_round = False       # une manche est en cours : les flammes laissent la place à la respiration
    win_streak = 0
    streak_check_at = 0.0
    keyboard_hud = None
    hud_read_at = 0.0
    game_check_at = 0.0

    while not stop_event.is_set():
        now = time.monotonic()
        if now >= game_check_at:
            try:
                valorant_active = _valorant_fullscreen_active()
            except Exception:
                valorant_active = False
            valorant_target = 1.0
            valorant_in_round = False
            keyboard_hud = None
            if valorant_active:
                try:
                    from render_valorant import screen_view, screen_round_hud
                    from valorant_source import panel_snapshot
                    snap = panel_snapshot()
                    read_at = time.time()
                    keyboard_hud = screen_round_hud(snap, read_at)
                    hud_read_at = now
                    view = screen_view(snap, read_at)
                    valorant_in_round = bool(view) and view[0] in ("round", "spike")
                    valorant_target = _valorant_breathe_multiplier(view)
                except Exception:
                    pass  # The baseline breathing also works without the HUD.
            game_check_at = now + 0.5
        if now >= streak_check_at:
            # Série de victoires : relue toutes les 20 s, sans jamais attendre le verrou de Valorant
            streak_check_at = now + 20.0
            try:
                import valorant_source
                if valorant_source._lock.acquire(timeout=0.05):
                    try:
                        recent = list(valorant_source._state.get("matches") or [])
                    finally:
                        valorant_source._lock.release()
                    win_streak = _win_streak(recent)
            except Exception:
                win_streak = 0
        last_progress = now
        dt = max(0.0, now - previous_frame)
        previous_frame = now
        try:
            import bpm_source as _bs
            target_level = min(1.0, max(0.0, _bs.get_level()))
        except Exception:
            target_level = 0.0
        # Time-based smoothing keeps the attack responsive and the tail soft.
        pulse_level = _pulse_envelope(pulse_level, target_level, dt)

        cfg = get_cfg()
        rhythm_levels = {}
        try:
            _bs.configure_rhythm(cfg["rhythm_sensitivity"])
            rhythm_levels = _niveaux_rythme(_bs, max(0.02, min(0.5, cfg["rhythm_release"])))
        except Exception:
            pass
        def rhythm_level(zone):
            source = cfg.get(zone + "_rhythm", "kick") if cfg["rhythm_mode"] == "split" else "kick"
            return min(1.0, rhythm_levels.get(source, 0.0) * max(0.0, cfg["rhythm_intensity"]))

        # A missing keyboard must not restart the motherboard animation.
        if keyboard is None and cfg.get("keyboard_enabled", True) and now >= keyboard_retry_at:
            kb_ok, keyboard = _connect_keyboard()
            hud_indices = _keyboard_hud_indices(keyboard)
            kb_leds = len(keyboard.leds) if keyboard else 0
            kb_colors = [RGBColor(0, 0, 0)] * kb_leds if keyboard else None
            # Espace les essais (5 s, 10 s, 20 s… 2 min) tant que le clavier manque.
            keyboard_retry_delay = 5.0 if keyboard else min(120.0, keyboard_retry_delay * 2)
            keyboard_retry_at = time.monotonic() + keyboard_retry_delay

        bri        = cfg["brightness"]
        # Morceau analysé et calé : lumière de la partie, montée, coupure, et un flash blanc pile au drop
        structure = None
        try:
            import rythme_prevu
            structure = rythme_prevu.moment(now, rythme_prevu.AVANCE_LED)
            if structure is not None:
                drops = structure["drops_passes"]
                if (_drops_vus[0] is not None and structure["cle"] == _drops_vus[1]
                        and drops > _drops_vus[0]):
                    effet("place")
                _drops_vus[:] = [drops, structure["cle"]]
            else:
                _drops_vus[:] = [None, None]
        except Exception:
            structure = None
        audio_zones = (cfg["fan_mode"] in ("beat", "beat_pulse", "beat_pulse_dual")
                       or cfg["case_mode"] == "beat" or cfg["rhythm_mode"] in ("impacts", "split"))
        inverse = False
        if structure is not None and audio_zones:
            facteur, inverse = lumiere_structure(structure, rythme_prevu.phase(now, rythme_prevu.AVANCE_LED))
            bri *= facteur
        case_spd   = cfg["case_speed"]
        fan_spd    = cfg["fan_speed"]
        n_case     = max(1, int(len(case_idxs) * cfg["case_length"]))
        decay      = max(0.05, cfg["case_decay"])

        beat_drums = {}
        if cfg["rhythm_mode"] == "legacy" and "beat" in (cfg["fan_mode"], cfg["case_mode"]):
            # Persistance = traîne visible d'un kick. Caisse claire et charleys
            # retombent plus vite pour laisser passer les doubles croches.
            try:
                # Persistance 5-100 -> traîne de ~70 à 400 ms (avant : 10 à 200 ms, souvent
                # plus court qu'une image LED : les flashs semblaient aléatoires).
                kick_release = 0.05 + decay * 0.35
                beat_drums = {"kick": _niveaux_rythme(_bs, kick_release).get("kick", 0.0)}
                fast = _niveaux_rythme(_bs, kick_release * 0.7)
                beat_drums["snare"] = fast.get("snare", 0.0)
                beat_drums["high"] = _niveaux_rythme(_bs, kick_release * 0.45).get("high", 0.0)
            except Exception:
                beat_drums = {}

        def beat_zone(zone, col1, col2):
            """Couleur et intensité du mode Rythme pour une zone."""
            intensity, mix = beat_mix(beat_drums, _beat_mix_state.get(zone, 0.0), BEAT_FLOOR)
            _beat_mix_state[zone] = mix
            return lerp(col1, col2, mix), intensity

        def c(name):
            return resolve_color(name)
        def lerp(c1, c2, t):
            return (int(c1[0]+(c2[0]-c1[0])*t), int(c1[1]+(c2[1]-c1[1])*t), int(c1[2]+(c2[2]-c1[2])*t))
        def mk(r, g, b, intensity=1.0):
            return RGBColor(_clamp(r*bri*intensity), _clamp(g*bri*intensity), _clamp(b*bri*intensity))

        def animate_zone(mode, idxs, col1, col2, speed, n_lit, beat_b):
            """Apply one mode to a list of LED indices. Returns updated offsets via side-effects on shared state."""
            nonlocal angle, wave_off, hue_off, breathe_t, pulse_mix
            N = len(idxs)
            if not N:
                return
            nl = min(N, max(1, n_lit))
            dark_idxs = idxs[nl:]
            active    = idxs[:nl]

            for idx in dark_idxs:
                all_colors[ZONE_OFFSET + idx] = RGBColor(0,0,0)

            if mode == "off":
                for idx in idxs:
                    all_colors[ZONE_OFFSET + idx] = RGBColor(0,0,0)

            elif mode == "static":
                for idx in active:
                    all_colors[ZONE_OFFSET + idx] = mk(*col1)

            elif mode == "wave":
                wave_off = math.fmod(wave_off + 0.6 * speed, nl * 2)
                cycle = nl * 2
                for pos, idx in enumerate(active):
                    t = ((pos + int(wave_off)) % cycle) / cycle
                    b = 0.3 + 0.7 * abs(math.sin(t * math.pi))
                    all_colors[ZONE_OFFSET + idx] = mk(col1[0]*b, col1[1]*b, col1[2]*b)

            elif mode == "beat":
                for idx in active:
                    all_colors[ZONE_OFFSET + idx] = mk(col1[0], col1[1], col1[2], beat_b)

            elif mode == "beat_pulse":
                # Amplitude/RMS : l'énergie basse normalisée pilote la luminosité en continu
                # (bpm_source.get_level() = envelope follower asymétrique, attack ~12ms / decay ~80ms,
                #  normalisé sur percentile 95 glissant — identique au meilleur algo du visualiseur HTML)
                try:
                    import bpm_source as _bs
                    level = pulse_level
                except Exception:
                    level = 0.0
                for idx in active:
                    all_colors[ZONE_OFFSET + idx] = mk(col1[0], col1[1], col1[2], level)

            elif mode == "beat_pulse_dual":
                # ═══════════════════════════════════════════════════════════════
                # BEAT PULSE DUAL - ALTERNANCE RAPIDE
                # • Beat 1 → col1, Beat 2 → col2, Beat 3 → col1, etc.
                # • Intensité basée sur l'énergie audio
                # • Fondu court entre les couleurs à chaque beat
                # ═══════════════════════════════════════════════════════════════
                try:
                    import bpm_source as _bs
                    level = pulse_level
                    _, new_beat_seq = _temps_rythme(_bs)
                except Exception:
                    level = 0.0
                    new_beat_seq = _dual_state.last_beat_seq

                # Reset si les couleurs ont changé
                _dual_state.should_reset(col1, col2)

                # Détection de nouveau beat
                if new_beat_seq != _dual_state.last_beat_seq:
                    _dual_state.last_beat_seq = new_beat_seq
                    _dual_state.beat_count += 1
                    _dual_state.last_beat_time = now



                # Alternance de couleur sur chaque beat
                # beat_count pair → col1, beat_count impair → col2
                use_col2 = (_dual_state.beat_count % 2) == 1
                target_mix = float(use_col2)
                pulse_mix += (target_mix - pulse_mix) * (-math.expm1(-dt / 0.110))

                # Intensité basée sur le niveau audio
                intensity = level

                # LED éteintes si silence
                if intensity < 0.03:
                    current_color = (0, 0, 0)
                    for idx in active:
                        all_colors[ZONE_OFFSET + idx] = RGBColor(0, 0, 0)
                else:
                    # Couleur actuelle selon alternance
                    current_color = lerp(col1, col2, pulse_mix)
                    for idx in active:
                        all_colors[ZONE_OFFSET + idx] = mk(*current_color, intensity)

                # Partage la couleur avec le visualiseur
                with _fan_color_lock:
                    global _current_fan_color, _fan_mix_ratio
                    _current_fan_color = current_color
                    _fan_mix_ratio = pulse_mix

            elif mode == "gradient":
                wave_off = math.fmod(wave_off + 0.4 * speed, nl)
                for pos, idx in enumerate(active):
                    t = math.fmod((pos + wave_off) / nl, 1.0)
                    col = lerp(col1, col2, t)
                    all_colors[ZONE_OFFSET + idx] = mk(*col)

            elif mode == "rainbow":
                hue_off = math.fmod(hue_off + 0.003 * speed, 1.0)
                for pos, idx in enumerate(active):
                    h = math.fmod(hue_off + pos / nl, 1.0)
                    r, g, b = colorsys.hsv_to_rgb(h, 1.0, 1.0)
                    all_colors[ZONE_OFFSET + idx] = mk(r*255, g*255, b*255)

            elif mode == "comet":
                wave_off = math.fmod(wave_off + 0.8 * speed, nl)
                head = int(wave_off)
                tail = min(nl, 8)
                for pos, idx in enumerate(active):
                    dist = (pos - head) % nl
                    if dist == 0:
                        all_colors[ZONE_OFFSET + idx] = mk(*col1)
                    elif dist < tail:
                        t = 1.0 - dist / tail
                        col = lerp(col2, (0,0,0), 1.0 - t)
                        all_colors[ZONE_OFFSET + idx] = mk(*col)
                    else:
                        all_colors[ZONE_OFFSET + idx] = RGBColor(0,0,0)

            elif mode == "breathe":
                # Une seule avance par image, même si ventilos et boîtier respirent ensemble.
                if breathe_stamp[0] != now:
                    breathe_stamp[0] = now
                    breathe_t += 0.015 * speed
                intensity = 0.15 + 0.85 * (0.5 + 0.5 * math.sin(breathe_t))
                for idx in active:
                    all_colors[ZONE_OFFSET + idx] = mk(*col1, intensity)

            elif mode == "spin":
                rot = _rot_step() * speed
                angle = math.fmod(angle + rot, nl)
                for pos, idx in enumerate(active):
                    dist  = (pos - angle) % nl
                    t     = dist / nl
                    b_led = max(0.0, 1.0 - t * 2.5)
                    dark  = 0.06
                    all_colors[ZONE_OFFSET + idx] = mk(
                        col1[0]*(b_led+dark), col1[1]*(b_led+dark), col1[2]*(b_led+dark))

            elif mode == "dual":
                rot = _rot_step() * speed
                angle = math.fmod(angle + rot, nl)
                for pos, idx in enumerate(active):
                    dist  = (pos - angle) % nl
                    t     = dist / nl
                    col   = col1 if t < 0.5 else col2
                    b_led = max(0.0, 1.0 - (t % 0.5) * 4.0)
                    dark  = 0.06
                    all_colors[ZONE_OFFSET + idx] = mk(
                        col[0]*(b_led+dark), col[1]*(b_led+dark), col[2]*(b_led+dark))

        # ── Fans ─────────────────────────────────────────────────────────
        active_fan_mode = cfg["fan_mode"]
        try:
            if max(_bs.get_stereo_levels()) > 0:
                last_sound_at = now
        except (NameError, AttributeError):
            if target_level > 0.03:
                last_sound_at = now
        impacts_enabled = cfg["rhythm_mode"] in ("impacts", "split")
        fan_audio_driven = active_fan_mode in ("beat", "beat_pulse", "beat_pulse_dual") or impacts_enabled
        fan_idle = active_fan_mode != "off" and fan_audio_driven and now - last_sound_at >= 1.0
        if fan_idle:
            active_fan_mode = "breathe"
        fan_primary = c(cfg["fan_color"])
        fan_secondary = c(cfg["fan_color2"])
        if inverse:
            fan_primary, fan_secondary = fan_secondary, fan_primary
        fan_beat = 0.0
        if active_fan_mode == "beat":
            # Le clavier en « Comme les ventilateurs » suit aussi cette teinte.
            fan_primary, fan_beat = beat_zone("fan", fan_primary, fan_secondary)
        animate_zone(active_fan_mode, fan_idxs,
                     fan_primary, fan_secondary,
                     fan_spd, len(fan_idxs), fan_beat)

        # ── Case ─────────────────────────────────────────────────────────
        active_case_mode = cfg["case_mode"]
        case_primary = c(cfg["case_color"])
        case_secondary = c(cfg["case_color2"])
        if inverse:
            case_primary, case_secondary = case_secondary, case_primary
        case_beat = 0.0
        if active_case_mode == "beat" and not impacts_enabled:
            if now - last_sound_at >= 1.0:
                active_case_mode = "breathe"   # silence : respiration, comme les ventilos
            else:
                case_primary, case_beat = beat_zone("case", case_primary, case_secondary)
        animate_zone(active_case_mode, case_idxs,
                     case_primary, case_secondary,
                     case_spd, n_case, case_beat)

        # ── Clavier ───────────────────────────────────────────────────────────
        if keyboard and cfg.get("keyboard_enabled", True):
            kb_mode = cfg.get("keyboard_mode", "sync_fans")
            kb_spd = cfg.get("keyboard_speed", 1.0)

            if kb_mode == "sync_fans":
                # Follow the fan hue only; never copy the animated brightness.
                col = fan_primary
                if active_fan_mode == "beat_pulse_dual":
                    col = lerp(col, c(cfg["fan_color2"]), pulse_mix)
                for kb_i in range(kb_leds):
                    kb_colors[kb_i] = mk(*col)

            elif kb_mode == "off":
                for kb_i in range(kb_leds):
                    kb_colors[kb_i] = RGBColor(0, 0, 0)

            elif kb_mode == "static":
                col = c(cfg.get("keyboard_color", "violet"))
                for kb_i in range(kb_leds):
                    kb_colors[kb_i] = mk(*col)

            elif kb_mode == "beat_pulse":
                # Beat pulse sur tout le clavier
                try:
                    import bpm_source as _bs
                    level = pulse_level
                except Exception:
                    level = 0.0
                col = c(cfg.get("keyboard_color", "violet"))
                for kb_i in range(kb_leds):
                    kb_colors[kb_i] = mk(col[0] * level, col[1] * level, col[2] * level)

            elif kb_mode == "wave":
                col1 = c(cfg.get("keyboard_color", "violet"))
                col2 = c(cfg.get("keyboard_color2", "cyan"))
                wave_off = math.fmod(wave_off + 0.6 * kb_spd, kb_leds * 2)
                cycle = kb_leds * 2
                for kb_i in range(kb_leds):
                    t = ((kb_i + int(wave_off)) % cycle) / cycle
                    b = 0.3 + 0.7 * abs(math.sin(t * math.pi))
                    kb_colors[kb_i] = mk(col1[0]*b, col1[1]*b, col1[2]*b)

        # Apply causal impacts after legacy rendering; explicit off remains respected.
        if impacts_enabled:
            for zone, indices in (("fan", fan_idxs), ("case", case_idxs)):
                if zone == "fan" and fan_idle:
                    continue
                if cfg[zone + "_mode"] != "off":
                    for idx in indices:
                        all_colors[ZONE_OFFSET + idx] = mk(*c(cfg[zone + "_color"]), rhythm_level(zone))
            if keyboard and cfg["keyboard_mode"] != "off":
                kb_colors = [mk(*c(cfg["keyboard_color"]), rhythm_level("keyboard"))] * kb_leds

        # Independent of global brightness: preserve readable keys even in breaks.
        if keyboard and cfg.get("keyboard_enabled", True) and cfg["keyboard_mode"] != "off":
            floor = min(1.0, max(0.0, float(cfg["keyboard_min_brightness"])))
            base = c(cfg["keyboard_color"])
            kb_colors = [RGBColor(*[_clamp(base[i] * floor + channel * (1 - floor))
                                    for i, channel in enumerate((color.red, color.green, color.blue))])
                         for color in kb_colors]

        # Trois victoires de suite : les ventilateurs passent en flammes (jamais pendant une manche ni en musique)
        flames = bool(fan_idxs) and win_streak >= STREAK_WINS and cfg.get("win_flames", True)
        # Music playback takes priority over the temporary game lighting.
        import music_playback
        if valorant_active and not music_playback.is_playing():
            # UI speed 40/100 maps to 4.0; use elapsed time for a steady cycle.
            valorant_speed += (valorant_target - valorant_speed) * (1.0 - math.exp(-dt / 0.5))
            valorant_breathe_t = math.fmod(valorant_breathe_t + dt * 0.015 * 4.0 * valorant_speed / FRAME_TIME, math.tau)
            intensity = 0.15 + 0.85 * (0.5 + 0.5 * math.sin(valorant_breathe_t))
            for idx in fan_idxs:
                all_colors[ZONE_OFFSET + idx] = mk(255, 0, 0, intensity)
            for idx in case_idxs:
                all_colors[ZONE_OFFSET + idx] = mk(255, 0, 0)
            if flames and not valorant_in_round:
                _flame_fans(all_colors, fan_idxs, now, mk)          # menus et sélection d'agent
        else:
            valorant_breathe_t = 0.0
            valorant_speed = 1.0
            if flames and fan_idle:
                _flame_fans(all_colors, fan_idxs, now, mk)          # hors du jeu, quand rien ne joue

        # Spike posée : les ventilateurs se vident en rouge pendant les 45 s, même en musique
        spike_left = keyboard_hud[2] if (valorant_active and keyboard_hud) else None
        if spike_left is not None and fan_idxs:
            _spike_fans(all_colors, fan_idxs, spike_left - (now - hud_read_at), now, mk)

        # Classement du dimanche : flash à chaque place, or pour le numéro 1 (quelques secondes, puis tout reprend)
        _effet_leds(all_colors, list(fan_idxs) + list(case_idxs), time.monotonic(), mk)

        if keyboard and cfg.get("keyboard_enabled", True):
            overlay = _keyboard_hud_colors(keyboard_hud, mk) if cfg["keyboard_mode"] != "off" else {}
            if hasattr(keyboard, "key_colors"):
                keyboard.key_colors = overlay
            elif overlay:
                kb_colors = kb_colors.copy()
                for key, color in overlay.items():
                    if key in hud_indices:
                        kb_colors[hud_indices[key]] = color

        # Jeu de rythme (touche J) : le clavier passe en mode jeu, prioritaire (fond sombre, W et D qui jouent)
        if keyboard and cfg.get("keyboard_enabled", True):
            jeu = _rythme_clavier()
            if jeu is not None:
                # Pleine lumière, sans le réglage de luminosité : les notes doivent se voir
                kb_colors = [RGBColor(*jeu["fond"])] * kb_leds
                touches = {k: RGBColor(*rgb) for k, rgb in jeu["touches"].items()}
                if hasattr(keyboard, "key_colors"):
                    keyboard.key_colors = touches
                else:
                    for key, color in touches.items():
                        if key in hud_indices:
                            kb_colors[hud_indices[key]] = color

        send_started = time.monotonic()
        error = _send_frame(
            device if main_enabled else None, all_colors,
            keyboard if cfg.get("keyboard_enabled", True) else None, kb_colors)
        _led_timing.update(send_ms=(time.monotonic()-send_started)*1000,
                           frame_ms=(time.monotonic()-now)*1000)
        if error is not None:
            if now - _keyboard_error_t >= 5:
                print(f"[LED] Envoi clavier echoue: {type(error).__name__}: {error}; nouvel essai dans 5s")
                _keyboard_error_t = now
            try:
                close = getattr(keyboard, "close", None)
                if close:
                    close()
            except Exception:
                pass
            keyboard = None
            _keyboard_device = None
            keyboard_retry_delay = 5.0
            keyboard_retry_at = time.monotonic() + keyboard_retry_delay
        stop_event.wait(max(0.0, FRAME_TIME - (time.monotonic() - now)))


def shutdown():
    import led_wave as _lw
    _lw.shutdown()
