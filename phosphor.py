"""Start Phosphor and its LED driver without requiring the LCD panel."""
import socket
import threading
import os
import subprocess
import webbrowser
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / '.phosphor-deps'))

# Dossier du Chrome à part du dashboard (hors git).
PROFILE_DIR = Path(__file__).resolve().parent / '.phosphor-profile'


def _find_app_browser():
    """Chrome en priorité, sinon Edge (toujours présent sur Windows)."""
    roots = [os.environ.get(k) for k in ('PROGRAMFILES', 'PROGRAMFILES(X86)', 'LOCALAPPDATA')]
    candidates = [
        ('Google', 'Chrome', 'Application', 'chrome.exe'),
        ('Microsoft', 'Edge', 'Application', 'msedge.exe'),
    ]
    for parts in candidates:
        for root in roots:
            if root:
                exe = Path(root, *parts)
                if exe.is_file():
                    return str(exe)
    return None


def _right_monitor():
    """Rectangle (gauche, haut, droite, bas) de l'écran le plus à droite."""
    import ctypes
    from ctypes import wintypes
    try:
        ctypes.windll.user32.SetProcessDPIAware()  # vraies coordonnées même avec la mise à l'échelle Windows
    except Exception:
        pass
    rects = []
    proc_t = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC,
                                ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def _cb(_mon, _hdc, rc, _lp):
        r = rc.contents
        rects.append((r.left, r.top, r.right, r.bottom))
        return 1

    ctypes.windll.user32.EnumDisplayMonitors(None, None, proc_t(_cb), 0)
    return max(rects, key=lambda r: r[0]) if rects else None


def _find_phosphor_window(timeout=20.0):
    import ctypes
    import time
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    found = []
    proc_t = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _cb(hwnd, _lp):
        if not user32.IsWindowVisible(hwnd):
            return True
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(hwnd, cls, 64)
        if cls.value != 'Chrome_WidgetWin_1':
            return True
        title = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, title, 256)
        # Titre exact de la fenêtre app (un onglet normal finit par « - Google Chrome »)
        if title.value == 'Hedji’s Dashboard' or title.value.startswith('127.0.0.1:7420'):
            found.append(hwnd)
            return False
        return True

    end = time.monotonic() + timeout
    while True:
        found.clear()
        user32.EnumWindows(proc_t(_cb), 0)
        if found:
            return found[0]
        if time.monotonic() >= end:
            return None
        time.sleep(0.3)


def _focus_existing_window():
    """Si une fenêtre Phosphor est déjà ouverte, la ramène devant et renvoie True."""
    try:
        import ctypes
        user32 = ctypes.windll.user32
        hwnd = _find_phosphor_window(timeout=0)
        if not hwnd:
            return False
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)  # SW_RESTORE si elle était réduite
        user32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False


def _place_fullscreen(rect):
    """Déplace la fenêtre Phosphor sur l'écran voulu puis la passe en plein écran (F11)."""
    try:
        import ctypes
        import time
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        hwnd = _find_phosphor_window()
        if not hwnd:
            return
        time.sleep(0.5)  # laisse Chrome finir d'ouvrir la fenêtre
        cur = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(cur))
        if (cur.left, cur.top, cur.right, cur.bottom) == tuple(rect):
            return  # déjà en plein écran au bon endroit : F11 l'en sortirait
        left, top, right, bottom = rect
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.SetWindowPos(hwnd, None, left + 50, top + 50,
                            right - left - 100, bottom - top - 100, 0x0004)  # SWP_NOZORDER
        user32.SetForegroundWindow(hwnd)
        time.sleep(0.3)
        if user32.GetForegroundWindow() == hwnd:
            user32.keybd_event(0x7A, 0, 0, 0)  # F11
            user32.keybd_event(0x7A, 0, 2, 0)
        else:
            user32.ShowWindow(hwnd, 3)  # pas le focus : au moins maximisée sur cet écran
    except Exception as e:
        print(f'[Phosphor] placement de la fenêtre impossible : {e}')


def open_ui(url):
    """Ouvre Phosphor dans une fenêtre à part (mode app), en plein écran
    sur l'écran de droite. Sinon, dans un onglet."""
    exe = None if '--browser' in sys.argv else _find_app_browser()
    if exe:
        if _focus_existing_window():
            print('[Phosphor] fenêtre déjà ouverte : je la réutilise')
            return
        rect = None
        try:
            rect = _right_monitor()
        except Exception:
            pass
        # Un Chrome à part, avec son propre dossier de profil : il a son propre processus graphique,
        # donc le dashboard ne fait plus perdre d'images aux vidéos YouTube du Chrome normal.
        # Le son sans clic préalable : Phospho joue son thérémine le matin même si la page vient de s'ouvrir.
        # (Ce Chrome à part n'est jamais déjà lancé, donc ce réglage est toujours pris en compte.)
        args = [exe, f'--app={url}', f'--user-data-dir={PROFILE_DIR}',
                '--no-first-run', '--no-default-browser-check',
                '--autoplay-policy=no-user-gesture-required']
        if rect:
            left, top, right, bottom = rect
            args += [f'--window-position={left + 50},{top + 50}',
                     f'--window-size={right - left - 100},{bottom - top - 100}']
        else:
            args.append('--window-size=1600,1000')
        try:
            subprocess.Popen(args)
        except OSError:
            webbrowser.open(url)
            return
        if rect and '--windowed' not in sys.argv:
            # Thread non-daemon : il finit son travail même si le script s'arrête juste après.
            threading.Thread(target=_place_fullscreen, args=(rect,)).start()
        return
    webbrowser.open(url)

def main():
    url = 'http://127.0.0.1:7420'
    try:
        with socket.create_connection(('127.0.0.1', 7420), timeout=1):
            open_ui(url)
            return
    except OSError:
        pass

    import control_server
    import led_fans
    import lyrics_source

    stop = threading.Event()
    worker = threading.Thread(target=led_fans.run, args=(stop,), daemon=True)
    worker.start()
    lyrics_source.start()
    control_server.start(set_led_fn=lambda key, value: control_server._apply_led(led_fans, key, value))
    if '--no-browser' not in sys.argv:
        open_ui(url)
    print(f'Phosphor: {url} — Ctrl+C pour arrêter')
    try:
        stop.wait()
    except KeyboardInterrupt:
        pass
    finally:
        lyrics_source.stop()
        stop.set()
        worker.join(timeout=5)
        led_fans._flush_config()
        led_fans.shutdown()


if __name__ == '__main__':
    main()
