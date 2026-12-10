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

# Fenêtre du prompteur : Phospho seul, en hologramme, plein écran sur l'écran le plus à gauche.
# Pas ouverte s'il n'y a qu'un écran ou si l'écran de gauche est l'écran principal (prompteur débranché).
# Pour ne pas l'ouvrir : python3 launcher.py --sans-prompteur
PROMPTEUR_ADRESSE = '/phospho?vitre=1&holo=1'
DASHBOARD_TITRE = 'Hedji’s Dashboard'
PROMPTEUR_TITRE = 'Phospho'   # <title> de phospho_page.html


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


def _monitors():
    """Rectangles (gauche, haut, droite, bas) de tous les écrans."""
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
    return rects


def _right_monitor():
    """Rectangle (gauche, haut, droite, bas) de l'écran le plus à droite."""
    rects = _monitors()
    return max(rects, key=lambda r: r[0]) if rects else None


def ecran_prompteur(rects):
    """L'écran le plus à gauche, ou None : un seul écran, ou l'écran de gauche est l'écran principal
    (il contient le point 0,0), ce qui veut dire que le prompteur est débranché."""
    if len(rects) < 2:
        return None
    r = min(rects, key=lambda r: r[0])
    if r[0] <= 0 < r[2] and r[1] <= 0 < r[3]:
        return None
    return r


def titre_va(titre, quoi='dashboard'):
    """Le titre d'une fenêtre Chrome est-il celui du dashboard, ou celui du prompteur ?
    Pendant le chargement, le titre est l'adresse : on les sépare par « /phospho »."""
    adresse = titre.startswith('127.0.0.1:7420')
    if quoi == 'prompteur':
        return titre == PROMPTEUR_TITRE or (adresse and '/phospho' in titre)
    return titre == DASHBOARD_TITRE or (adresse and '/phospho' not in titre)


def _find_phosphor_window(timeout=20.0, quoi='dashboard'):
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
        if titre_va(title.value, quoi):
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


def _place_fullscreen(rect, quoi='dashboard'):
    """Déplace la fenêtre Phosphor (ou celle du prompteur) sur l'écran voulu puis la passe en plein écran (F11)."""
    try:
        import ctypes
        import time
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        hwnd = _find_phosphor_window(quoi=quoi)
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
            threading.Thread(target=open_prompteur, args=(url,)).start()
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
        place = rect if rect and '--windowed' not in sys.argv else None
        # Thread non-daemon : il finit son travail même si le script s'arrête juste après.
        # Le dashboard d'abord, puis le prompteur : deux F11 en même temps se marcheraient dessus.
        threading.Thread(target=_dashboard_puis_prompteur, args=(url, place)).start()
        return
    webbrowser.open(url)


def _dashboard_puis_prompteur(url, rect):
    if rect:
        _place_fullscreen(rect)
    open_prompteur(url)


def open_prompteur(url):
    """Ouvre Phospho en hologramme (PROMPTEUR_ADRESSE) en plein écran sur l'écran de gauche, une seule fois."""
    if '--sans-prompteur' in sys.argv:
        return
    exe = _find_app_browser()
    if not exe:
        return
    try:
        rect = ecran_prompteur(_monitors())
        if not rect:
            print('[Phosphor] pas d\'écran du prompteur à gauche : pas de fenêtre hologramme')
            return
        if _find_phosphor_window(timeout=0, quoi='prompteur'):
            print('[Phosphor] fenêtre du prompteur déjà ouverte : je la garde')
            return
        left, top, right, bottom = rect
        subprocess.Popen([exe, f'--app={url}{PROMPTEUR_ADRESSE}', f'--user-data-dir={PROFILE_DIR}',
                          '--no-first-run', '--no-default-browser-check',
                          f'--window-position={left + 50},{top + 50}',
                          f'--window-size={right - left - 100},{bottom - top - 100}'])
        _place_fullscreen(rect, 'prompteur')
    except Exception as e:
        print(f'[Phosphor] fenêtre du prompteur impossible : {e}')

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
