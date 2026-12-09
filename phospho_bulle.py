"""Bulle de Phospho sur le bureau Windows, dessinée comme celle du dashboard (#phospho-bulle).

Mêmes mesures que le CSS du dashboard (ui/phospho/phospho.css) : 220 px de large au plus, marges 9 / 13 px,
bord 1 px (1,5 px arrondi par Chrome) couleur du thème (vert, rouge pendant Valorant), coins de 14 px, fond #11141b,
texte #e8ebf0 en JetBrains Mono 13 px graisse 600, interligne 1,35, ombre portée, lueur,
petite pointe en bas à gauche, apparition en fondu avec une montée de 6 px en 0,25 s.

La bulle est une fenêtre Windows à part, avec une vraie transparence par pixel
(UpdateLayeredWindow) : l'ombre, la lueur et les coins arrondis restent doux, ce que la
couleur transparente de la fenêtre de Phospho ne permet pas. Elle laisse passer les clics.
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

BG = (0x11, 0x14, 0x1b)
FG = (0xe8, 0xeb, 0xf0)
MAX_W, PAD_X, PAD_Y, RADIUS = 220, 13, 9, 14
BORDER = 1                  # le CSS dit 1,5 px, mais Chrome l'arrondit à 1 px à l'écran
FONT_PX, LINE = 13, 13 * 1.35
TEXT_MAX = MAX_W - 2 * PAD_X - 2 * BORDER        # 192 px ; box-sizing: border-box sur tout le dashboard
MARGIN = 40                                       # place autour de la bulle pour l'ombre et la lueur
SCALE = 4                                         # dessin en x4 puis réduit : bords lisses
FADE = 0.25

_font = None


def font():
    global _font
    if _font is None:
        here = Path(__file__).with_name("phospho_bulle.ttf")   # la police du dashboard, en graisse 600
        for f in (here, "JetBrainsMono-SemiBold.ttf", "consolab.ttf"):
            try:
                _font = ImageFont.truetype(str(f), FONT_PX)
                break
            except OSError:
                continue
        else:
            _font = ImageFont.load_default(FONT_PX)
    return _font


def _wrap(text, f):
    """Retour à la ligne comme le navigateur : entre les mots, largeur de texte 192 px."""
    lines = []
    for para in text.split("\n"):
        line = ""
        for word in para.split(" "):
            test = word if not line else line + " " + word
            if f.getlength(test) <= TEXT_MAX or not line:
                line = test
            else:
                lines.append(line)
                line = word
            while f.getlength(line) > TEXT_MAX and len(line) > 1:   # mot trop long : on le coupe
                cut = len(line)
                while cut > 1 and f.getlength(line[:cut]) > TEXT_MAX:
                    cut -= 1
                lines.append(line[:cut])
                line = line[cut:]
        lines.append(line)
    return lines


def _rgb(accent):
    try:
        h = accent.lstrip("#")
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    except (AttributeError, ValueError):
        return (0x2b, 0xff, 0x88)


def render(text, accent="#2bff88", label=None):
    """Image RGBA de la bulle avec MARGIN px de marge tout autour, et taille de la bulle seule."""
    f = font()
    lines = _wrap(text, f)
    if len(lines) > 1:
        bw = MAX_W                                   # texte sur plusieurs lignes : largeur maximale
    else:
        bw = round(max(f.getlength(lines[0]), f.getlength(label or "")) + 2 * PAD_X + 2 * BORDER)
    label_height = 16 if label else 0
    bh = round(len(lines) * LINE + label_height + 2 * PAD_Y + 2 * BORDER)
    acc = _rgb(accent)
    S, M = SCALE, MARGIN
    W, H = (bw + 2 * M) * S, (bh + 2 * M) * S
    box = [M * S, M * S, (M + bw) * S - 1, (M + bh) * S - 1]

    def rounded(color, offset_y=0, blur=0):
        layer = Image.new("RGBA", (W, H), color[:3] + (0,))
        ImageDraw.Draw(layer).rounded_rectangle([box[0], box[1] + offset_y * S, box[2], box[3] + offset_y * S],
                                                RADIUS * S, fill=color)
        return layer.filter(ImageFilter.GaussianBlur(blur * S)) if blur else layer

    # box-shadow: 0 8px 24px rgba(0,0,0,.5), 0 0 14px <thème à 25 %> (le flou CSS vaut 2 écarts-types)
    img = rounded(acc + (64,), blur=7)
    img = Image.alpha_composite(img, rounded((0, 0, 0, 128), offset_y=8, blur=12))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(box, RADIUS * S, fill=acc + (255,))
    b = BORDER * S
    d.rounded_rectangle([box[0] + b, box[1] + b, box[2] - b, box[3] - b], (RADIUS - BORDER) * S, fill=BG + (255,))

    # Pointe (::after) : carré de 12 px tourné de 45°, bord à droite et en bas, left 22 px, bottom -7 px
    cx, cy = (M + BORDER + 22 + 6) * S, (M + bh - 0.5) * S

    def diamond(x0, y0, x1, y1):
        pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        return [(cx + (u - v) / math.sqrt(2) * S, cy + (u + v) / math.sqrt(2) * S) for u, v in pts]
    d.polygon(diamond(-6, -6, 6, 6), fill=acc + (255,))
    d.polygon(diamond(-6, -6, 6 - BORDER, 6 - BORDER), fill=BG + (255,))

    img = img.resize((bw + 2 * M, bh + 2 * M), Image.Resampling.LANCZOS)

    # Texte dessiné à la taille réelle : plus net que réduit depuis x4
    d = ImageDraw.Draw(img)
    ascent, descent = f.getmetrics()
    x = M + BORDER + PAD_X
    top = M + BORDER + PAD_Y
    if label:
        d.text((x, top), label, font=f.font_variant(size=11), fill=acc + (255,), anchor="lt")
        top += label_height
    for i, line in enumerate(lines):
        base = top + i * LINE + (LINE - ascent - descent) / 2 + ascent
        d.text((x, round(base)), line, font=f, fill=FG + (255,), anchor="ls")
    return img, (bw, bh)


def _ease(t):
    """Courbe « ease » des transitions CSS : cubic-bezier(.25, .1, .25, 1)."""
    if t <= 0:
        return 0.0
    if t >= 1:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(20):
        s = (lo + hi) / 2
        bx = 3 * s * (1 - s) ** 2 * .25 + 3 * s * s * (1 - s) * .25 + s ** 3
        lo, hi = (s, hi) if bx < t else (lo, s)
    s = (lo + hi) / 2
    return 3 * s * (1 - s) ** 2 * .1 + 3 * s * s * (1 - s) + s ** 3


class Bubble:
    """Fenêtre Windows de la bulle. show() / place() à chaque image, step() fait le reste."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes as wt
        self.ct, self.wt = ctypes, wt
        u, g = ctypes.windll.user32, ctypes.windll.gdi32
        self.u, self.g = u, g
        H = wt.HANDLE
        u.CreateWindowExW.restype = wt.HWND
        u.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
                                      ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
        u.GetDC.restype, u.GetDC.argtypes = wt.HDC, [wt.HWND]
        u.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
        u.UpdateLayeredWindow.argtypes = [wt.HWND, wt.HDC, ctypes.c_void_p, ctypes.c_void_p, wt.HDC,
                                          ctypes.c_void_p, wt.COLORREF, ctypes.c_void_p, wt.DWORD]
        u.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
        u.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT]
        u.MonitorFromPoint.restype, u.MonitorFromPoint.argtypes = H, [wt.POINT, wt.DWORD]
        u.GetMonitorInfoW.argtypes = [H, ctypes.c_void_p]
        u.DestroyWindow.argtypes = [wt.HWND]
        g.CreateCompatibleDC.restype, g.CreateCompatibleDC.argtypes = wt.HDC, [wt.HDC]
        g.CreateDIBSection.restype = wt.HBITMAP
        g.CreateDIBSection.argtypes = [wt.HDC, ctypes.c_void_p, wt.UINT, ctypes.POINTER(ctypes.c_void_p),
                                       wt.HANDLE, wt.DWORD]
        g.SelectObject.restype, g.SelectObject.argtypes = H, [wt.HDC, H]
        g.DeleteObject.argtypes = [H]
        g.DeleteDC.argtypes = [wt.HDC]
        ctypes.windll.kernel32.GetModuleHandleW.restype = wt.HMODULE

        class BLEND(ctypes.Structure):
            _fields_ = [("op", ctypes.c_ubyte), ("flags", ctypes.c_ubyte),
                        ("alpha", ctypes.c_ubyte), ("format", ctypes.c_ubyte)]

        class BMIH(ctypes.Structure):
            _fields_ = [("size", wt.DWORD), ("w", wt.LONG), ("h", wt.LONG), ("planes", wt.WORD),
                        ("bits", wt.WORD), ("comp", wt.DWORD), ("img", wt.DWORD), ("xppm", wt.LONG),
                        ("yppm", wt.LONG), ("used", wt.DWORD), ("imp", wt.DWORD)]

        class MONINFO(ctypes.Structure):
            _fields_ = [("size", wt.DWORD), ("monitor", wt.RECT), ("work", wt.RECT), ("flags", wt.DWORD)]
        self.BLEND, self.BMIH, self.MONINFO = BLEND, BMIH, MONINFO

        # Fenêtre « STATIC » sans cadre : posée par-dessus tout, sans prendre le focus, clics traversants
        ex = 0x80000 | 0x20 | 0x80 | 0x8 | 0x08000000    # LAYERED, TRANSPARENT, TOOLWINDOW, TOPMOST, NOACTIVATE
        self.hwnd = u.CreateWindowExW(ex, "STATIC", None, 0x80000000, 0, 0, 1, 1, None, None,
                                      ctypes.windll.kernel32.GetModuleHandleW(None), None)
        if not self.hwnd:
            raise OSError("fenêtre de la bulle impossible à créer")
        self.dc = None
        self.key = None            # (texte, couleur) de l'image actuelle
        self.size = (0, 0)         # taille de la bulle seule
        self.wish = ("", None, None)     # ce qu'on veut afficher
        self.anchor = None         # (x, y) : bas-gauche visé pour la bulle, comme placeBulle() du dashboard
        self.on = False
        self.t = 0.0               # 0 = cachée, 1 = visible
        self.last = None
        self.shown = None          # (x, y, alpha) envoyé à Windows

    def show(self, text, accent, label=None):
        self.wish = (text, accent, label)

    def place(self, x, y):
        """x = bord gauche de la bulle, y = haut de Phospho (la bulle se met 8 px au-dessus)."""
        self.anchor = (x, y)

    def _upload(self, img):
        ct, u, g = self.ct, self.u, self.g
        self._free()
        w, h = img.size
        r, gr, b, a = img.convert("RGBa").split()                 # Windows veut du prémultiplié, en BGRA
        data = Image.merge("RGBA", (b, gr, r, a)).tobytes()
        bmi = self.BMIH(ct.sizeof(self.BMIH), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        bits = ct.c_void_p()
        screen = u.GetDC(None)
        dc = g.CreateCompatibleDC(screen)
        bmp = g.CreateDIBSection(dc, ct.byref(bmi), 0, ct.byref(bits), None, 0)
        u.ReleaseDC(None, screen)
        if not bmp or not bits:
            g.DeleteDC(dc)
            raise OSError("image de la bulle impossible à créer")
        ct.memmove(bits, data, len(data))
        self.dc, self.bmp, self.old, self.px = dc, bmp, g.SelectObject(dc, bmp), (w, h)

    def _free(self):
        if self.dc:
            self.g.SelectObject(self.dc, self.old)
            self.g.DeleteObject(self.bmp)
            self.g.DeleteDC(self.dc)
            self.dc = None

    def _work(self, x, y):
        info = self.MONINFO()
        info.size = self.ct.sizeof(info)
        mon = self.u.MonitorFromPoint(self.wt.POINT(int(x), int(y)), 2)   # écran le plus proche
        self.u.GetMonitorInfoW(mon, self.ct.byref(info))
        return info.work

    def step(self, now):
        text, accent, label = self.wish
        if text and self.wish != self.key:
            img, self.size = render(text, accent, label)                # texte changé : nouvelle image tout de suite
            self._upload(img)
            self.key = self.wish
        if text and not self.on:
            self.u.SetWindowPos(self.hwnd, self.wt.HWND(-1), 0, 0, 0, 0, 0x1 | 0x2 | 0x10)   # tout devant
        self.on = bool(text)
        dt = 0 if self.last is None else now - self.last
        self.last = now
        self.t = min(1.0, self.t + dt / FADE) if self.on else max(0.0, self.t - dt / FADE)
        if not self.dc or self.anchor is None:
            return
        if self.t <= 0:
            if self.shown is not None:
                self.u.ShowWindow(self.hwnd, 0)
                self.shown = None
            return
        e = _ease(self.t)
        bw, bh = self.size
        work = self._work(*self.anchor)
        left = max(work.left + 8, min(self.anchor[0], work.right - bw - 8))
        top = max(work.top + 8, min(self.anchor[1] - bh - 8, work.bottom - bh - 8))
        state = (round(left) - MARGIN, round(top + 6 * (1 - e)) - MARGIN, round(255 * e), self.key)
        if state == self.shown:
            return
        pos, size, src = self.wt.POINT(state[0], state[1]), self.wt.SIZE(*self.px), self.wt.POINT(0, 0)
        blend = self.BLEND(0, 0, state[2], 1)                       # AC_SRC_OVER, alpha global, AC_SRC_ALPHA
        screen = self.u.GetDC(None)
        self.u.UpdateLayeredWindow(self.hwnd, screen, self.ct.byref(pos), self.ct.byref(size), self.dc,
                                   self.ct.byref(src), 0, self.ct.byref(blend), 2)      # ULW_ALPHA
        self.u.ReleaseDC(None, screen)
        if self.shown is None:
            self.u.ShowWindow(self.hwnd, 4)                         # SW_SHOWNOACTIVATE
        self.shown = state

    def close(self):
        self._free()
        if self.hwnd:
            self.u.DestroyWindow(self.hwnd)
            self.hwnd = None
