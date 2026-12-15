"""Presentation of Box Screen logs in an interactive terminal."""

from collections import OrderedDict
from functools import lru_cache
from itertools import zip_longest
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
_TAG = re.compile(r"^\[([a-z][a-z0-9 _-]{0,20}?)(?: (\d{2}:\d{2}:\d{2}))?\][ \t]*", re.IGNORECASE | re.ASCII)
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
_CATEGORY_GROUPS = (
    ("LAUNCHER", "WATCHDOG", "HOTKEYS", "AUTO", "AUTO OVERRIDE", "MODE", "MODES"),
    ("PANEL", "SEND", "RENDER", "CASCADE"),
    ("MUSIC", "SMTC", "BPM", "AUDIO VIZ", "VIZ", "WRAPPED", "YT", "YT API",
     "LYRICS", "LYRICS API", "LYRICS MANAGER", "LYRICS-JP", "CALIB", "TRAD"),
    ("PHOSPHO", "VOIX", "CLAUDE", "CLAUDE APPEL", "CLAUDE PHRASE", "CLAUDE REPONSE"),
    ("VALORANT", "VALO_HUD", "MATCH", "CAPTURE"),
    ("DASHBOARD", "API", "HTTP", "SSE"),
    ("SYSTEM", "OK", "PC"),
    ("LED", "LED API", "LG"),
)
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
_BOX_GROUPS = (
    (("LAUNCHER", ("HOTKEYS", "LAUNCHER", "CASCADE")), ("PHOSPHO + VOIX", ("PHOSPHO", "VOIX"))),
    (("IPHONE", ("IPHONE", "IPHONE CERT", "IPHONE VU")),),
    (("YEUX", ("VUE", "VUE PHOTO", "VUE ATELIER", "VUE POULS")),),
    (("MÉNAGE", ("MENAGE", "MENAGE DETAIL", "MENAGE PROCHAIN", "MENAGE DIT")),),
    (("CLAUDE", ("CLAUDE", "CLAUDE APPEL", "CLAUDE PHRASE", "CLAUDE REPONSE")),),
    (("LED", ("LED", "LED API", "LG")),
     ("BPM + LYRICS", ("BPM", "LYRICS", "LYRICS API", "LYRICS MANAGER", "LYRICS-JP", "CALIB", "TRAD"))),
    (("ÉCRAN", ("PANEL", "SEND")), ("VALORANT", ("VALORANT", "MATCH", "VALO_HUD", "CAPTURE"))),
)
_BOX_TAGS = {tag for pair in _BOX_GROUPS for _, tags in pair for tag in tags}
_STACK_ORDER = ("LAUNCHER", "IPHONE", "YEUX", "MÉNAGE", "LED", "PHOSPHO + VOIX", "CLAUDE", "BPM + LYRICS", "ÉCRAN",
                "VALORANT")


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
        return message.startswith("Error sending response:") and "[WinError 10054]" in message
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
            if _is_routine_message(category, message):
                return
            if category == "SYSTEM" and message.startswith(("Panel connecté", "Démarrage du panel")):
                category = "PANEL"
            if _is_alert(line):
                self._alert = line
            elif category == "LED" and _DEVICE_LIST.match(message):
                self._devices = [line]
            elif category == "LED" and self._devices and message.startswith("• "):
                if len(self._devices) < _MAX_ROWS:
                    self._devices.append(line)
            else:
                self._categories[category] = line
                self._categories.move_to_end(category)
                if len(self._categories) > _MAX_ROWS:
                    other_tags = [key for key in self._categories if key not in _BOX_TAGS]
                    if len(other_tags) > _MAX_ROWS:
                        del self._categories[other_tags[0]]
            self._redraw()

    def _redraw(self):
        self._size = self._terminal_size()
        columns, height = self._size
        self._valorant = self._read_valorant_flag()
        # Choose the banner using the available height before fitting the boxes to its width.
        provisional_boxes, _ = self._boxes(columns, height, columns - 1)
        self._reserved_box_height = len(provisional_boxes)
        banner = self._banner(columns, height)
        # Des lignes sans boîte : garder la place de la boîte OVERFLOW (cadre + une ligne au moins).
        loose_lines = self._alert or any(key not in _BOX_TAGS for key in self._categories)
        boxes, boxed_tags = self._aligned_boxes(columns, height, banner, reserve=3 if loose_lines else 1)
        budget = min(_MAX_ROWS, max(0, height - len(banner) - len(boxes)))
        # Les lignes sans boîte vont dans la boîte OVERFLOW (2 lignes de cadre), s'il y a la place.
        box_width = self._box_width(columns, banner) - 4
        framed = budget >= 3 and box_width >= 16
        inner = budget - 2 if framed else budget
        alert = [self._alert] if self._alert else []
        devices = [] if "LED" in boxed_tags else self._devices[:min(6, max(0, inner - len(alert) - 2))]
        available = inner - len(devices) - len(alert)
        # Select by recency when space is limited, then keep related rows together.
        categories = [key for key in self._categories if key not in boxed_tags][-available:] if available > 0 else []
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
        full_width = width - 4 if wide else left_width
        bands = []
        for pair in _BOX_GROUPS:
            band = []
            for (title, tags), width in zip(pair, (left_width, right_width) if len(pair) > 1 else (full_width,)):
                entries = [(tag, self._categories[tag]) for tag in tags if tag in self._categories]
                if title == "LED":
                    entries.extend(("LED", line) for line in self._devices[:6])
                band.append((title, width, entries))
            if wide and any(entries for _, _, entries in band):
                bands.append(band)
            elif not wide:
                bands.extend([box] for box in band if box[2])
        if not wide:
            bands.sort(key=lambda band: _STACK_ORDER.index(band[0][0]))

        minimum_heights = [2 + max(min(len(entries), 3 if title in ("LAUNCHER", "CLAUDE", "IPHONE", "YEUX", "MÉNAGE")
                                       else 2)
                                   for title, _, entries in band) for band in bands]
        # Give the boxes room for their main lines, while always leaving an alert row.
        room = min(room + _MIN_LOG_ROWS - 1, max(room, sum(minimum_heights)))
        if max_rows is not None:
            room = min(room, max_rows - len(rows))
        boxed_tags = set()
        for index, band in enumerate(bands):
            if room < 3:
                break
            reserve = sum(minimum_heights[index + 1:])
            limit = max(min(room, minimum_heights[index]), room - reserve) - 2
            panels = []
            for title, width, entries in band:
                selected = entries[:limit]
                lines = []
                for position, (tag, line) in enumerate(selected):
                    message = format_line(line, styled=False)
                    spare = limit - len(lines) - (len(selected) - position)
                    # Ligne trop longue : sur 2 lignes s'il reste de la place (IPHONE : l'adresse reste entière).
                    if title in ("LAUNCHER", "CLAUDE", "IPHONE", "YEUX", "MÉNAGE") and spare > 0:
                        lines.extend(textwrap.wrap(message, width, max_lines=2, placeholder="…") or [""])
                    else:
                        lines.append(message)
                    boxed_tags.add(tag)
                panels.append((title, width, lines))
            panel_height = max(len(lines) for _, _, lines in panels)
            frames = [_framed_box(title, lines + [""] * (panel_height - len(lines)), width, self._valorant)
                      if lines else () for title, width, lines in panels]
            if wide and len(frames) > 1:
                blank_left = ' ' * (left_width + 4)
                band_rows = tuple((left or blank_left) + ' ' + right if right else left
                                  for left, right in zip_longest(*frames, fillvalue=''))
            else:
                band_rows = frames[0]
            rows += band_rows
            room -= len(band_rows)
        return rows, boxed_tags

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
                if size != self._size or track != self._track:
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
