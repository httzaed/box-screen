"""Presentation of Box Screen logs in an interactive terminal."""

from collections import OrderedDict
from functools import lru_cache
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import textwrap
import threading
import time
from unicodedata import east_asian_width, combining


_RESET = "\x1b[0m"
_CLEAR_ROW = "\r\x1b[2K"
_ENTER_SCREEN = "\x1b[?1049h\x1b[?25l\x1b[?7l"
_LEAVE_SCREEN = "\x1b[?7h\x1b[?25h\x1b[?1049l"
_SGR = re.compile(r"\x1b\[[\d;]*m")
_COMPACT_TITLE = "BOX SCREEN"
_MAX_ROWS = 18
_VHS_INTERVAL = 0.18
_BANNER_HOLD_TICKS = 8
# Border, dashboard accent and bright tracking line for each dashboard mode.
_BANNER_PALETTES = {
    False: ("\x1b[38;2;24;143;80m", "\x1b[38;2;43;255;136m", "\x1b[38;2;190;255;217m"),
    True: ("\x1b[38;2;168;24;43m", "\x1b[38;2;255;43;63m", "\x1b[38;2;255;160;169m"),
}
_ALERT_TAGS = {"WARN", "WARNING", "ERROR", "ALERTE", "ALERTES", "ALERT"}
_DEVICE_LIST = re.compile(r"\d+ devices détectés\b")
# Les accents comptent : « [Karaoké] » est un tag comme les autres.
_TAG = re.compile(r"^\[([^\W\d_][\w -]{0,20}?)(?: (\d{2}:\d{2}:\d{2}))?\][ \t]*")
_ERROR = re.compile(r"^(?:\[X\]|(?:erreur|error|fatal|échec|failed)\b)", re.IGNORECASE)
_WARNING = re.compile(r"^(?:\[WARN\]|(?:warning|attention|avertissement)\b)", re.IGNORECASE)
_PANEL_REPORT = re.compile(r"^(\d+) s : (\d+) images\b")
_MISSING_PANEL_RESPONSES = re.compile(r"\b(\d+) sans\b")
_YT_TIMECODE = re.compile(r" @ \d+(?:\.\d+)?s$")
_ROUTINE_MESSAGES = {
    "RENDER": ("lyrics: pos=",),
    "DASHBOARD": ("Starting HTTPServer", "http://localhost:"),
    "SSE": ("Client connected", "Client disconnected", "Broadcaster started", "Real-time events available"),
    "SYSTEM": ("-> Reset device", "-> Configuration", "-> Claim interface", "-> Endpoints OK",
               "-> Handshake...", "-> Handshake OK"),
}
_CATEGORY_GROUPS = (("OK",), ("SYSTEM",))             # l'ordre dans OVERFLOW, pour ce qui n'a vraiment pas de cadre
_GROUP_ORDER = {category: index for index, group in enumerate(_CATEGORY_GROUPS) for category in group}
# Une bande = une ou deux boîtes. Une boîte seule prend toute la largeur.
# CLAUDE (debug du cerveau de Phospho, lignes écrites par phospho_llm.py) : état et coût du jour, dernier appel,
# dernière phrase écrite, dernière réponse à une question.
# IPHONE (lignes écrites par phospho_https.py et phospho_page.py) : l'adresse de la page /phospho à ouvrir,
# le certificat à installer une fois, et si un écran regarde Phospho en direct.
# YEUX (lignes écrites par phospho_vue.py et vue_worker.py) : la caméra (allumée ou non, Hedi vu ou non),
# la dernière photo, l'atelier qui filme, et ton pouls (VUE POULS, écrit par pouls.py, avec l'heure de la mesure).
# MÉNAGE (lignes écrites par menage.py) : le dernier relevé de la caméra du salon, ce qui a été vu, le prochain
# relevé (ou pourquoi il attend), la dernière phrase de Phospho sur le ménage.
# SKIP (lignes écrites par skip_garde.py et skip_voix.py) : Windows Defender, ce que Skip vient de répondre et la
# traduction de Phospho, ses phrases en préparation. Seulement quand il se passe quelque chose : ses lignes
# s'effacent toutes seules (_vie), et le cadre disparaît avec la dernière.
# PHOSPHO AGIT : ce qu'il fait de lui-même ou à ta demande. ATELIER IA : align_worker.py. SERVEUR + PC : control_server.py.
# Un nouveau tag se range ici, sinon il tombe dans OVERFLOW (test_every_tag_of_the_code_has_a_box le vérifie).
_BOX_GROUPS = (
    (("LAUNCHER", ("HOTKEYS", "LAUNCHER", "CASCADE", "MODE", "MODES", "AUTO", "AUTO OVERRIDE", "LABO", "WATCHDOG")),
     ("PHOSPHO + VOIX", ("PHOSPHO", "VOIX", "SOURDINE"))),
    (("IPHONE", ("IPHONE", "IPHONE CERT", "IPHONE VU", "HTTPS")),),
    (("YEUX", ("VUE", "VUE PHOTO", "VUE ATELIER", "VUE POULS", "POULS")),),
    (("MÉNAGE", ("MENAGE", "MENAGE DETAIL", "MENAGE PROCHAIN", "MENAGE DIT", "MENAGE CARTE")),),
    (("SKIP", ("SKIP GARDE", "SKIP VOIX", "SKIP DIT", "SKIP ATELIER", "SKIP")),),
    (("CLAUDE + LOCAL", ("CLAUDE", "CLAUDE APPEL", "CLAUDE OUTIL", "CLAUDE PHRASE", "CLAUDE REPONSE", "LOCAL",
                         "LOCAL PHRASE")),),
    (("PHOSPHO AGIT", ("MISSION", "INTERNET", "METEO", "ECRAN", "ORDRES", "SURVEILLE", "CARNET", "JOURNAL", "POTES",
                       "ETAPE", "RADIO", "DJ", "CLASSEMENT", "BLIND TEST", "RYTHME", "VILLE", "HABITANTS")),),
    (("ATELIER IA", ("EXTRAITS", "ANALYSE", "KARAOKÉ", "MIXAGE", "DEMUCS")),),
    (("LED", ("LED", "LED API", "LG", "GPU")),
     ("BPM + LYRICS", ("BPM", "LYRICS", "LYRICS API", "LYRICS MANAGER", "LYRICS-JP", "CALIB", "TRAD", "MUSIC", "SMTC",
                       "YT", "YT API", "AUDIO VIZ", "VIZ", "WRAPPED"))),
    (("ÉCRAN", ("PANEL", "SEND", "RENDER", "ALERTES")),
     ("VALORANT", ("VALORANT", "MATCH", "VALO_HUD", "CAPTURE", "COACH", "ZAPPING"))),
    (("SERVEUR + PC", ("DASHBOARD", "API", "HTTP", "SSE", "PC")),),
)
_BOX_OF = {tag: title for pair in _BOX_GROUPS for title, tags in pair for tag in tags}
_BOX_TAGS = set(_BOX_OF)
_STACK_ORDER = ("LAUNCHER", "IPHONE", "YEUX", "MÉNAGE", "SKIP", "LED", "PHOSPHO + VOIX", "CLAUDE + LOCAL", "PHOSPHO AGIT",
                "ATELIER IA", "BPM + LYRICS", "ÉCRAN", "VALORANT", "SERVEUR + PC")
# Beaucoup de tags pour peu de place : les plus récents d'abord. Ailleurs, l'ordre des tags ci-dessus.
_RECENT_FIRST = {"PHOSPHO AGIT", "ATELIER IA", "BPM + LYRICS", "VALORANT", "SERVEUR + PC", "CLAUDE + LOCAL"}
# Une erreur s'affiche dans le cadre de sa catégorie, à côté de la dernière ligne normale (clé « TAG! »), 10 minutes.
_ALERT_LIFE = 600
# Cadres où il ne se passe rien la plupart du temps : leurs lignes s'effacent, et le cadre avec.
_BOX_LIFE = {"PHOSPHO AGIT": 600, "ATELIER IA": 300, "SERVEUR + PC": 300}

# Lignes sans tag : à qui elles sont, d'après leur début.
_UNTAGGED = ((re.compile(r"^\s*(?:>  |[\d-]+ [\d:]+ Demarrage launcher|Demarrage launcher|Arrêt$)"), "LAUNCHER"),
             (re.compile(r"^\s*-> |^(?:Panel connecté|Démarrage du panel|Écran injoignable|render\.py rechargé)"), "PANEL"))
# Bavardage de bibliothèques (MediaPipe, TensorFlow, librosa) : rien à en faire. Tout reste dans launcher-watchdog.log.
_NOISE = re.compile(r"^(?:INFO|WARNING|[IWE]\d{4}\b).*(?:\[[\w./]+\.(?:cc|h):\d+\]|InitGoogle|TensorFlow|XNNPACK|engine_factory|\.(?:cc|h):\d+\])"
                    r"|^\.?/?third_party/|^-{10,}$|^=== Source Location Trace|^The above exception was|^Exception occurred during processing of request")
# Deux programmes qui écrivent en même temps collent leurs lignes : « ... @ 2.4s[LYRICS] YouTube: ... »
_GLUED = re.compile(r"(?<=\S)(?=\[(?:" + "|".join(sorted(map(re.escape, _BOX_TAGS), key=len, reverse=True)) + r")\] )", re.IGNORECASE)
_LIB_WARNING = re.compile(r"^\S.*\.py:\d+: \w*Warning: ")
# La page qui se ferme ou se recharge coupe ses connexions : pas une erreur.
_CLOSED_CONNECTION = re.compile(r"^Connection(?:Aborted|Reset)Error: \[WinError 1005[34]\]|^BrokenPipeError")
_TRACE = "Traceback (most recent call last):"
_TRACE_FILE = re.compile(r'^\s+File ".*?([^\\/"]+)\.py", line \d+')
_TRACE_OF = (("led_", "LED"), ("gpu_led", "LED"), ("ghub", "LED"), ("lyrics", "LYRICS"), ("bpm_", "BPM"), ("smtc", "SMTC"),
             ("wrapped", "WRAPPED"), ("valo", "VALORANT"), ("panel", "PANEL"), ("render", "PANEL"), ("menage", "MENAGE"),
             ("skip_", "SKIP"), ("vue_", "VUE ATELIER"), ("phospho_vue", "VUE ATELIER"), ("voice_", "VOIX"), ("voix_", "VOIX"),
             ("phospho_voice", "VOIX"), ("phospho_llm", "CLAUDE"), ("phospho", "PHOSPHO"), ("align_", "KARAOKÉ"),
             ("karaoke", "KARAOKÉ"), ("analyse", "ANALYSE"), ("extraits", "EXTRAITS"), ("pc_health", "PC"),
             ("control_server", "API"), ("launcher", "LAUNCHER"))


def _is_closed_connection(message):
    return bool(_CLOSED_CONNECTION.match(message))


_ROOMY_BOXES = ("LAUNCHER", "CLAUDE + LOCAL", "IPHONE", "YEUX", "MÉNAGE", "SKIP", "PHOSPHO AGIT",
                "ATELIER IA")     # une ligne trop longue peut y prendre 2 lignes


def _vie(category, message):
    """Secondes pendant lesquelles une ligne de SKIP reste affichée ; None : jusqu'à la suivante de la même sorte."""
    if category == "SKIP GARDE":                     # une analyse ou une menace reste tant que Skip n'est pas au calme
        return 60 if message.startswith("Calme") else None
    if category == "SKIP ATELIER":
        return 120 if message.startswith("Vocabulaire prêt") else 600
    if category in ("SKIP", "SKIP VOIX", "SKIP DIT"):
        return 120
    return _BOX_LIFE.get(_BOX_OF.get(category))


def _load_banner(name):
    try:
        return Path(__file__).with_name(name).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return []


_BANNER = _load_banner("launcher_banner.txt")
# Dessins plus petits, du plus large au plus étroit.
_SMALLER_BANNERS = [banner for banner in map(_load_banner, ("launcher_banner_wide.txt",
                                                           "launcher_banner_medium.txt",
                                                           "launcher_banner_small.txt")) if banner]
_BANNER_WIDTH = max(map(len, _BANNER), default=0)
_DIAGONALS = str.maketrans("/\\", "╱╲")
_BANNER_VARIANTS = (_BANNER, [line.translate(_DIAGONALS) for line in _BANNER])
_MIN_LOG_ROWS = 5       # lignes de logs gardées sous la bannière réduite
_MIN_SCALE = 0.4        # en dessous (pixels par colonne d'origine), les lettres sont illisibles
_ONE_LINE_SCALE = 0.55  # à partir de là, BOX SCREEN reste sur une ligne pour laisser la place aux logs


def _letter_faces():
    """La face des lettres de la bannière (les suites de « \\ »), redressée, sans les ombres."""
    rows = []
    for index, line in enumerate(_BANNER[:-1]):
        solid = re.sub(r"\\{2,}|.", lambda m: "#" * len(m[0]) if len(m[0]) > 1 else " ", line)
        rows.append(solid[index:].ljust(_BANNER_WIDTH))
    used = [x for x in range(_BANNER_WIDTH) if any(row[x] == "#" for row in rows)]
    if not used:
        return []
    return [row[used[0]:used[-1] + 1] for row in rows]


def _split_words(rows):
    """Coupe au plus grand vide vertical : BOX au-dessus de SCREEN."""
    if not rows:
        return []
    used = [x for x in range(len(rows[0])) if any(row[x] == "#" for row in rows)]
    left, right = max(zip(used, used[1:]), key=lambda pair: pair[1] - pair[0])
    return [[row[:left + 1] for row in rows], [row[right:] for row in rows]]


_FACES = _letter_faces()
_LAYOUTS = ([_FACES], _split_words(_FACES)) if _FACES else ()


def _resample(rows, scale):
    """Réduit un mot en pixels carrés (une ligne d'origine vaut deux colonnes de haut)."""
    width, height = len(rows[0]), len(rows)
    out_width = max(1, int(width * scale))
    out_height = max(1, round(height * 2 * scale))

    def coverage(start, end, cells):
        return [(i, min(end, i + 1) - max(start, i)) for i in range(int(start), min(cells, int(end - 1e-9) + 1))]

    pixels = []
    for y in range(out_height):
        ys = coverage(y * height / out_height, (y + 1) * height / out_height, height)
        line = []
        for x in range(out_width):
            xs = coverage(x * width / out_width, (x + 1) * width / out_width, width)
            area = sum(wx * wy for _, wx in xs for _, wy in ys)
            filled = sum(wx * wy for i, wx in xs for j, wy in ys if rows[j][i] == "#")
            line.append(filled >= area * 0.45)
        pixels.append(line)
    return pixels


@lru_cache(maxsize=32)
def _block_art(max_width, max_rows):
    """La bannière redessinée en demi-blocs, aussi grande que la place le permet (sinon vide)."""
    best_scale, best_words = 0, None
    for words in _LAYOUTS:
        if best_scale >= _ONE_LINE_SCALE:
            break
        widest = max(len(word[0]) for word in words)
        source_height = sum(len(word) * 2 for word in words)
        gaps = len(words) - 1
        scale = min(1, max_width / widest, (max_rows * 2 - gaps * 2) / source_height)
        if scale > best_scale:
            best_scale, best_words = scale, words
    if best_scale < _MIN_SCALE:
        return ()

    width = max(int(len(word[0]) * best_scale) for word in best_words)
    pixels = []
    for word in best_words:
        if pixels:
            pixels.append([False] * width)
        pixels += [line + [False] * (width - len(line)) for line in _resample(word, best_scale)]
    if len(pixels) % 2:
        pixels.append([False] * width)
    blocks = {(False, False): " ", (True, False): "▀", (False, True): "▄", (True, True): "█"}
    return tuple("".join(blocks[pair] for pair in zip(top, bottom))
                 for top, bottom in zip(pixels[::2], pixels[1::2]))


def enable_style(stream):
    if stream is None or os.environ.get("NO_COLOR") or os.environ.get("TERM") == "dumb":
        return False
    if os.name != "nt":
        return stream.isatty()

    import ctypes
    import msvcrt
    from ctypes import wintypes

    try:
        handle = wintypes.HANDLE(msvcrt.get_osfhandle(stream.fileno()))
    except (AttributeError, OSError, ValueError):
        return False

    kernel = ctypes.windll.kernel32
    if stream.isatty():
        mode = wintypes.DWORD()
        enable_virtual_terminal_processing = 0x0004
        return bool(kernel.GetConsoleMode(handle, ctypes.byref(mode)) and
                    kernel.SetConsoleMode(handle, mode.value | enable_virtual_terminal_processing))

    # Mintty (Git Bash) exposes its terminal as a named pipe to native Windows Python.
    file_type_pipe = 3
    if kernel.GetFileType(handle) != file_type_pipe:
        return False

    class FileNameInfo(ctypes.Structure):
        _fields_ = [("length", wintypes.DWORD), ("name", wintypes.WCHAR * 512)]

    info = FileNameInfo()
    file_name_info = 2
    if not kernel.GetFileInformationByHandleEx(handle, file_name_info, ctypes.byref(info), ctypes.sizeof(info)):
        return False
    name = info.name[:info.length // ctypes.sizeof(wintypes.WCHAR)]
    if not re.search(r"\\(?:msys|cygwin)-[0-9a-f]+-pty\d+-to-master$", name, re.IGNORECASE):
        return False
    stream.reconfigure(encoding="utf-8", errors="replace")
    return True


def format_line(line, *, columns=None, styled=True):
    """Render the log message without its timestamp or category prefix."""
    tag = _TAG.match(line)
    category = tag[1].upper() if tag else None
    message = line[tag.end():] if tag else line
    message, newline = (message[:-1], "\n") if message.endswith("\n") else (message, "")
    report = _PANEL_REPORT.match(message) if category == "PANEL" else None
    if report:
        seconds, images = report.groups()
        missing = _MISSING_PANEL_RESPONSES.search(message.partition(" | ")[0])
        message = f"{images} images / {seconds} s"
        if missing:
            message += f" · {missing[1]} sans réponse"
    if columns is not None:
        message = _fit(message, columns)
    if styled:
        if category == "ERROR" or _ERROR.match(message) or message.startswith("Traceback (most recent call last):"):
            message = f"\x1b[91m{message}{_RESET}"
        elif category in _ALERT_TAGS or _WARNING.match(message) or message.startswith("Écran injoignable"):
            message = f"\x1b[93m{message}{_RESET}"
    return message + newline


def _is_alert(line):
    tag = _TAG.match(line)
    if tag:
        if tag[1].upper() in _ALERT_TAGS:
            return True
        line = line[tag.end():]
    return bool(_ERROR.match(line) or _WARNING.match(line) or line.startswith("Écran injoignable"))


def _is_routine_message(category, message):
    if category == "YT":
        return bool(_YT_TIMECODE.search(message))
    if category == "HTTP":
        return message.startswith("Error sending response:") and ("[WinError 10053]" in message or "[WinError 10054]" in message)
    return message.lstrip().startswith(_ROUTINE_MESSAGES.get(category, ()))


def _fit(text, width):
    if width <= 0:
        return ""
    return text if len(text) <= width else text[:width - 1] + "…"


def _scanline(width, phase, palette):
    track = width - 2
    noise = "==>"
    stops = track - len(noise) + 1
    offset = (phase * 2) % stops
    border, base, tracking = palette
    accent = base if phase % 4 else tracking
    return (f"{border}+{'-' * offset}{accent}{noise}{border}"
            f"{'-' * (track - offset - len(noise))}+{_RESET}")


def _framed(art, art_width, phase, palette):
    border, base, tracking = palette
    tracking_row = phase % len(art)
    rows = [f"{border}| {tracking if index == tracking_row else base}{line:<{art_width}}{border} |{_RESET}"
            for index, line in enumerate(art)]
    return (_scanline(art_width + 4, phase, palette), *rows, f"{border}+{'-' * (art_width + 2)}+{_RESET}")


def _header(columns, height, phase, valorant=False):
    palette = _BANNER_PALETTES[valorant]
    border, base, tracking = palette
    if _BANNER and columns > _BANNER_WIDTH + 4 and height >= len(_BANNER) + 8:
        banner = _BANNER_VARIANTS[(phase // _BANNER_HOLD_TICKS) % len(_BANNER_VARIANTS)]
        return _framed(banner, _BANNER_WIDTH, phase, palette)

    for banner in _SMALLER_BANNERS:
        width = max(map(len, banner))
        if columns > width + 4 and height >= len(banner) + 2 + _MIN_LOG_ROWS:
            if (phase // _BANNER_HOLD_TICKS) % 2:
                banner = [line.translate(_DIAGONALS) for line in banner]
            return _framed(banner, width, phase, palette)

    # Fenêtre encore plus petite : on redessine les lettres à la taille disponible.
    art = _block_art(columns - 5, min(height - 2 - _MIN_LOG_ROWS, max(4, height // 2)))
    if art:
        return _framed(art, len(art[0]), phase, palette)

    width = min(48, columns - 1)
    title = f"\x1b[1m{base}BOX {tracking}SCREEN"
    if height < 7 or width < 24:
        return (f"\x1b[1m{base}{_fit(_COMPACT_TITLE, width)}{_RESET}",)
    return (
        _scanline(width, phase, palette),
        f"{border}|  {title}{border}{' ' * (width - 18)}[>] |{_RESET}",
        f"{border}+{'-' * (width - 2)}+{_RESET}",
    )


def _paint_rows(rows):
    return "".join(f"\x1b[{index};1H{_CLEAR_ROW}{row}" for index, row in enumerate(rows, start=1))


def _pad_cells(text, width):
    sizes = [0 if combining(char) else 2 if east_asian_width(char) in {"W", "F"} else 1 for char in text]
    used = sum(sizes)
    if used > width:
        used = 0
        end = 0
        for size in sizes:
            if used + size >= width:
                break
            used += size
            end += 1
        text = text[:end] + "…"
        used += 1
    return text + ' ' * (width - used)


def _framed_box(title, lines, width, valorant, colors=None):
    border, accent, _ = _BANNER_PALETTES[valorant]
    label = f" {title} "
    colors = colors or [""] * len(lines)
    return (
        f"{border}┌─{accent}{label}{border}{'─' * (width + 1 - len(label))}┐{_RESET}",
        *(f"{border}│ {_RESET}{color}{_pad_cells(line, width)}{_RESET} {border}│{_RESET}"
          for line, color in zip(lines, colors)),
        f"{border}└{'─' * (width + 2)}┘{_RESET}",
    )


def _line_color(line):
    """Rouge pour une erreur, jaune pour un avertissement (comme format_line), sinon rien."""
    styled = format_line(line)
    return styled[:styled.index("m") + 1] if styled.startswith("\x1b[") else ""


def _overflow_box(lines, width, valorant):
    """Les lignes qui n'ont pas de boîte à elles, rangées dans une boîte OVERFLOW."""
    messages = [format_line(line, styled=False) for line in lines]
    return _framed_box("OVERFLOW", messages, width, valorant, [_line_color(line) for line in lines])


class ConsoleOutput:
    """Show the latest message per category, grouped by subsystem."""

    def __init__(self, stream, valorant_flag=None, *, now_playing_path=None):
        self.stream = stream
        self.styled = enable_style(stream)
        self._valorant_flag = valorant_flag
        self._now_playing_path = now_playing_path
        self._track = None
        self._valorant = False
        self._categories = OrderedDict()
        self._hidden = []                # cadres qui ne tiennent pas dans la fenêtre
        self._trace = None               # pendant une trace Python : les fichiers de Box Screen traversés
        self._after_warning = False
        self._expires = {}               # ligne de SKIP -> heure où elle s'efface
        self._devices = []
        self._alert = None
        self._active = False
        self._phase = 0
        self._size = None
        self._reserved_box_height = 0
        self._msys_size = (120, 24)
        self._next_size_probe = 0.0
        self._animation = None
        self._stop = threading.Event()
        self._lock = threading.Lock()

    def _write(self, text):
        try:
            self.stream.write(text)
            self.stream.flush()
        except (OSError, UnicodeError):
            pass

    def write(self, line):
        parts = _GLUED.split(line) if self.styled else [line]
        for part in parts:
            self._write_line(part)

    def _write_line(self, line):
        if self.stream is None:
            return
        with self._lock:
            if not self.styled:
                self._write(format_line(line, styled=False))
                return
            # Child output can contain control characters. Keep cursor movement
            # confined to the terminal renderer, with the original text on disk.
            # L'espace insécable reste : une ligne trop longue n'est jamais coupée à cet endroit.
            line = "".join(c if c.isprintable() or c == "\u00a0" else " " for c in line.rstrip("\r\n"))
            if not line.strip():
                return
            tag = _TAG.match(line)
            category = tag[1].upper() if tag else "SYSTEM"
            message = line[tag.end():] if tag else line
            if tag is None:
                line, category = self._untagged(line)
                if line is None:
                    return
                message = line
            if _is_routine_message(category, message):
                return
            alert = _is_alert(line) or category == "SYSTEM!"
            if alert and category.rstrip("!") in _BOX_TAGS:
                category = category.rstrip("!") + "!"        # dans son cadre, sans effacer la dernière ligne normale
                self._remember(category, line, _ALERT_LIFE)
            elif alert:
                self._alert = line
                self._expires["ALERT"] = time.monotonic() + _ALERT_LIFE
            elif category == "LED" and _DEVICE_LIST.match(message):
                self._devices = [line]
            elif category == "LED" and self._devices and message.startswith("• "):
                if len(self._devices) < _MAX_ROWS:
                    self._devices.append(line)
            else:
                self._remember(category, line, _vie(category, message))
                other_tags = [key for key in self._categories if key.rstrip("!") not in _BOX_TAGS]
                if len(other_tags) > _MAX_ROWS:
                    del self._categories[other_tags[0]]
            self._redraw()

    def _remember(self, category, line, life):
        self._categories[category] = line
        self._categories.move_to_end(category)
        if life is None:
            self._expires.pop(category, None)
        else:
            self._expires[category] = time.monotonic() + life

    def _untagged(self, line):
        """(ligne, catégorie) d'une ligne sans tag, ou (None, None) si elle n'apprend rien.
        Une trace Python devient une seule ligne, « fichier.py : l'erreur », dans le cadre de ce fichier."""
        if line.startswith(_TRACE):
            self._trace, self._after_warning = [], False
            return None, None
        if self._trace is not None:
            file = _TRACE_FILE.match(line)
            if file and any(file[1].startswith(start) for start, _ in _TRACE_OF):
                self._trace.append(file[1])
            if line[0] == " " or line.startswith(("During handling", "The above exception")):
                return None, None
            files, self._trace = self._trace, None
            if _is_closed_connection(line):
                return None, None
            if not files:
                return "Erreur Python : " + line, "SYSTEM!"
            tag = next(tag for start, tag in _TRACE_OF if files[-1].startswith(start))
            return f"Erreur dans {files[-1]}.py : {line}", tag + "!"
        if _LIB_WARNING.match(line):
            self._after_warning = True                       # la ligne de code citée juste après ne dit rien non plus
            return None, None
        quoted, self._after_warning = self._after_warning and line[0] == " ", False
        if quoted or _NOISE.match(line) or _is_closed_connection(line):
            return None, None
        return line, next((tag for start, tag in _UNTAGGED if start.match(line)), "SYSTEM")

    def _forget_expired(self):
        """Efface les lignes arrivées à leur fin (_vie, erreurs). Vrai s'il y en avait."""
        now = time.monotonic()
        over = [category for category, end in self._expires.items() if now >= end]
        for category in over:
            del self._expires[category]
            if category == "ALERT":
                self._alert = None
            self._categories.pop(category, None)
        return bool(over)

    def _redraw(self):
        self._size = self._terminal_size()
        columns, height = self._size
        self._valorant = self._read_valorant_flag()
        # Choose the banner using the available height before fitting the boxes to its width.
        provisional_boxes, _ = self._boxes(columns, height, columns - 1)
        self._reserved_box_height = len(provisional_boxes)
        banner = self._banner(columns, height)
        # Des lignes sans boîte : garder la place de la boîte OVERFLOW (cadre + une ligne au moins).
        loose_lines = self._alert or self._hidden or any(key not in _BOX_TAGS for key in map(self._plain, self._categories))
        boxes, boxed_tags = self._aligned_boxes(columns, height, banner, reserve=3 if loose_lines else 1)
        budget = min(_MAX_ROWS, max(0, height - len(banner) - len(boxes)))
        # Les lignes sans boîte vont dans la boîte OVERFLOW (2 lignes de cadre), s'il y a la place.
        box_width = self._box_width(columns, banner) - 4
        framed = budget >= 3 and box_width >= 16
        inner = budget - 2 if framed else budget
        alert = [self._alert] if self._alert else []
        if self._hidden and framed:
            alert.append("Fenêtre trop petite, cadres cachés : " + ", ".join(self._hidden))
        devices = []
        available = inner - len(devices) - len(alert)
        # Select by recency when space is limited, then keep related rows together.
        # Une catégorie qui a son cadre n'atterrit jamais ici, même si la fenêtre est trop petite pour le cadre.
        categories = [key for key in self._categories if self._plain(key) not in _BOX_TAGS][-available:] if available > 0 else []
        categories.sort(key=lambda category: (_GROUP_ORDER.get(category, _GROUP_ORDER["SYSTEM"]), category))
        entries = ([self._categories[key] for key in categories] + devices + alert)[:max(0, inner)]
        if framed and entries:
            loose = _overflow_box(entries, box_width, self._valorant)
        else:
            loose = [format_line(line, columns=columns - 1) for line in entries]
        rows = [*banner, *boxes, *loose]

        prefix = "" if self._active else _ENTER_SCREEN
        self._active = True
        self._write(prefix + "\x1b[H" + _paint_rows(rows) + "\x1b[J")
        if self._animation is None:
            self._animation = threading.Thread(target=self._animate, name="launcher-vhs", daemon=True)
            self._animation.start()

    @staticmethod
    def _plain(key):
        return key.rstrip("!")

    def _show_now_playing(self, columns, height):
        return self._now_playing_path is not None and columns >= 24 and height >= _MIN_LOG_ROWS + 4

    def _banner(self, columns, height):
        return _header(columns, height - self._reserved_box_height, self._phase, self._valorant)

    @staticmethod
    def _box_width(columns, banner):
        """Largeur des boîtes : celle de la bannière, ou tout l'écran si la bannière est réduite."""
        if not banner:
            return columns - 1
        visible_title = _SGR.sub("", banner[min(1, len(banner) - 1)])
        compact = len(banner) == 1 or _COMPACT_TITLE in visible_title
        return columns - 1 if compact else len(_SGR.sub("", banner[0]))

    def _aligned_boxes(self, columns, height, banner, reserve=1):
        width = self._box_width(columns, banner)
        return self._boxes(columns, height, width, max_rows=height - len(banner) - reserve)

    def _boxes(self, columns, height, width, *, max_rows=None):
        rows = ()
        if width >= 20 and (max_rows is None or max_rows >= 3) and self._show_now_playing(columns, height):
            track = " · ".join(part for part in self._track if part) if self._track else "Aucune lecture"
            track = "".join(char if char.isprintable() else " " for char in track)
            rows = _framed_box("NOW PLAYING", [track], width - 4, self._valorant)

        room = height - len(rows) - _MIN_LOG_ROWS - 1
        if columns < 40 or width < 20 or room < 3:
            return rows, set()

        wide = columns >= 100 and width >= 43
        left_width = (width - 9) // 2 if wide else width - 4
        right_width = width - left_width - 9 if wide else left_width
        full_width = width - 4
        groups = []
        for pair in _BOX_GROUPS:
            boxes = []
            for title, tags in pair:
                entries = [(key, self._categories[key]) for tag in tags for key in (tag, tag + "!") if key in self._categories]
                if title == "LED":
                    entries.extend(("LED", line) for line in self._devices[:6])
                if entries:
                    boxes.append((title, entries))
            if boxes:
                groups.append(boxes)

        def height_of(band):
            return 2 + max(min(len(entries), 3 if title in _ROOMY_BOXES else 2) for title, entries in band)

        if wide:
            bands = groups
            limit = room if max_rows is None else min(room, max_rows - len(rows))
            if sum(map(height_of, bands)) > limit:           # pas assez haut : les cadres seuls se mettent deux par deux
                pairs = [band for band in groups if len(band) > 1]
                alone = [band[0] for band in groups if len(band) == 1 and band[0][0] != "CLAUDE + LOCAL"]
                pairs += [band for band in groups if band[0][0] == "CLAUDE + LOCAL"]     # ses phrases sont longues
                order = [title for pair in _BOX_GROUPS for title, _ in pair]
                bands = sorted(pairs + [alone[i:i + 2] for i in range(0, len(alone), 2)],
                               key=lambda band: order.index(band[0][0]))
        else:
            bands = sorted(([box] for band in groups for box in band), key=lambda band: _STACK_ORDER.index(band[0][0]))

        minimum_heights = [height_of(band) for band in bands]
        if sum(minimum_heights) > (room if max_rows is None else min(room, max_rows - len(rows))):
            minimum_heights = [3] * len(bands)               # une ligne par cadre plutôt que des cadres cachés
        # Give the boxes room for their main lines, while always leaving an alert row.
        room = min(room + _MIN_LOG_ROWS - 1, max(room, sum(minimum_heights)))
        if max_rows is not None:
            room = min(room, max_rows - len(rows))
        boxed_tags = set()
        self._hidden = []
        for index, band in enumerate(bands):
            if room < 3:
                self._hidden += [title for title, _ in band]
                continue
            reserve = sum(minimum_heights[index + 1:])
            limit = max(min(room, minimum_heights[index]), room - reserve) - 2
            widths = (left_width, right_width) if len(band) > 1 else (full_width,)
            panels = []
            for (title, entries), width in zip(band, widths):
                selected = self._select(title, entries, limit)
                lines, colors = [], []
                for position, (key, line) in enumerate(selected):
                    message = format_line(line, styled=False)
                    spare = limit - len(lines) - (len(selected) - position)
                    # Ligne trop longue : sur 2 lignes s'il reste de la place (IPHONE : l'adresse reste entière).
                    if title in _ROOMY_BOXES and spare > 0:
                        lines.extend(textwrap.wrap(message, width, max_lines=2, placeholder="…") or [""])
                    else:
                        lines.append(message)
                    urgent = key == "SKIP GARDE" and message.startswith(("MENACE", "PROTECTION"))
                    color = "\x1b[91m" if urgent else (_line_color(line) or "\x1b[91m") if key.endswith("!") else ""
                    colors += [color] * (len(lines) - len(colors))
                    boxed_tags.add(key)
                panels.append((title, width, lines, colors))
            panel_height = max(len(lines) for _, _, lines, _ in panels)
            frames = [_framed_box(title, lines + [""] * (panel_height - len(lines)), width, self._valorant,
                                  colors + [""] * (panel_height - len(lines)))
                      for title, width, lines, colors in panels]
            band_rows = tuple(left + ' ' + right for left, right in zip(*frames)) if len(frames) > 1 else frames[0]
            rows += band_rows
            room -= len(band_rows)
        return rows, boxed_tags

    def _select(self, title, entries, limit):
        """Les lignes montrées quand il n'y a pas la place pour toutes : les erreurs, puis les plus récentes ou les premières."""
        if len(entries) <= limit:
            return entries
        order = list(self._categories)
        recent = title in _RECENT_FIRST
        ranked = sorted(range(len(entries)), key=lambda i: (
            not entries[i][0].endswith("!"), -order.index(entries[i][0]) if recent and entries[i][0] in order else i))
        return [entries[i] for i in sorted(ranked[:limit])]

    def _terminal_size(self):
        columns, lines = shutil.get_terminal_size(fallback=(0, 0))
        if (not columns or not lines) and os.name == "nt" and os.environ.get("MSYSTEM"):
            # Native Python cannot query the dimensions of a Mintty pipe.
            now = time.monotonic()
            if now >= self._next_size_probe:
                self._next_size_probe = now + 2.0
                try:
                    result = subprocess.run(["stty", "size"], capture_output=True, text=True, timeout=0.25,
                                            creationflags=subprocess.CREATE_NO_WINDOW, check=True)
                    tty_lines, tty_columns = map(int, result.stdout.split())
                    if tty_columns > 0 and tty_lines > 0:
                        self._msys_size = tty_columns, tty_lines
                except (OSError, ValueError, subprocess.SubprocessError):
                    pass
        return columns or self._msys_size[0], lines or self._msys_size[1]

    def _animate(self):
        while not self._stop.wait(_VHS_INTERVAL):
            with self._lock:
                if self._stop.is_set():
                    return
                self._phase += 1
                size = self._terminal_size()
                track = self._read_now_playing() if self._phase % 3 == 0 else self._track
                if self._forget_expired() or size != self._size or track != self._track:
                    self._track = track
                    self._redraw()
                    continue
                valorant = self._read_valorant_flag()
                if valorant != self._valorant:
                    self._valorant = valorant
                    banner = self._banner(*size)
                    boxes, _ = self._aligned_boxes(*size, banner)
                    self._write(_paint_rows(banner + boxes))
                elif size[1] >= 7 and size[0] >= 25:
                    banner = self._banner(*size)
                    self._write(_paint_rows(banner if len(banner) > 3 else banner[:1]))

    def _read_now_playing(self):
        if self._now_playing_path is not None:
            try:
                return json.loads(self._now_playing_path.read_text(encoding="utf-8"))
            except FileNotFoundError:
                return None
            except (OSError, ValueError):
                return self._track

    def clear_now_playing(self):
        with self._lock:
            if self._now_playing_path is not None:
                self._now_playing_path.unlink(missing_ok=True)

    def _read_valorant_flag(self):
        return self._valorant_flag is not None and self._valorant_flag.is_file()

    def finish(self):
        self._stop.set()
        with self._lock:
            if self._active:
                self._write(_LEAVE_SCREEN)
                self._active = False
        if self._animation is not None:
            self._animation.join()
