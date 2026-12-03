"""Restart launcher after a crash or a stalled LCD transfer."""
from contextlib import closing
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time

from launcher_console import ConsoleOutput, enable_style, format_line

ROOT = Path(__file__).resolve().parent
LOG_MAX = 5 * 1024 * 1024
STARTUP_GRACE = 60
FRAME_TIMEOUT = 30
MAX_STALL_KILLS = 3    # après 3 redémarrages de suite pour écran bloqué, on arrête de tuer le launcher
STABLE_RUN = 300       # un launcher qui a tenu 5 min remet le compteur à zéro
GRACEFUL_WAIT = 5      # secondes laissées au launcher pour finir son image et fermer l'écran
WATCHDOG_PORT = 7422   # verrou : un seul launcher surveille a la fois
DASHBOARD_PORT = 7420  # control_server (page Phosphor + /api)


def announce(message, category="WATCHDOG", *, console=None):
    if console is not None:
        console.write(f"[{category}] {message}\n" if console.styled else f"{message}\n")
    elif sys.stdout is not None:
        message = format_line(f"[{category}] {message}", styled=enable_style(sys.stdout))
        print(message, flush=True)


class WatchdogLog(RotatingFileHandler):
    """Journal compatible avec write()/flush(), sans ajouter de retour à la ligne."""
    terminator = ""

    def write(self, text):
        self.handle(logging.makeLogRecord({"msg": text, "args": ()}))


def mirror_output(stream, log, console=None):
    """Keep the terminal visible while retaining restart diagnostics on disk."""
    output = console if console is not None else ConsoleOutput(sys.stdout)
    try:
        for line in stream:
            log.write(line)
            log.flush()
            output.write(line)
    finally:
        stream.close()
        if console is None:
            output.finish()


def stalled(heartbeat, started, now):
    if now - started < STARTUP_GRACE:
        return False
    try:
        return now - heartbeat.stat().st_mtime > FRAME_TIMEOUT
    except FileNotFoundError:
        return True


def stop_child(child, stop_request=None):
    """Arrête le launcher : d'abord en lui demandant (il finit l'image en cours et ferme l'écran),
    puis de force s'il ne répond pas. Une image coupée en plein envoi bloque l'écran."""
    if child.poll() is None and stop_request is not None:
        try:
            Path(stop_request).touch()
            child.wait(timeout=GRACEFUL_WAIT)
        except (OSError, subprocess.TimeoutExpired):
            pass
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()


def listening_pids(netstat_out, ports):
    """Sortie de `netstat -ano -p TCP` -> PID qui ecoutent sur ces ports.

    On reconnait l'ecoute a l'adresse distante vide (0.0.0.0:0), pas au mot LISTENING,
    qui change selon la langue de Windows.
    """
    pids = set()
    for line in netstat_out.splitlines():
        parts = line.split()
        if len(parts) < 4 or parts[0].upper() != 'TCP':
            continue
        local, remote, pid = parts[1], parts[2], parts[-1]
        if remote in ('0.0.0.0:0', '[::]:0', '*:*') and local.rsplit(':', 1)[-1] in {str(p) for p in ports}:
            if pid.isdigit() and int(pid) > 0:
                pids.add(int(pid))
    return pids


def _run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, errors='replace', timeout=10).stdout or ''
    except (OSError, subprocess.SubprocessError):
        return ''


def _port_busy(port):
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(('127.0.0.1', port)) == 0


def take_over(ports=(WATCHDOG_PORT, DASHBOARD_PORT), wait=10):
    """Relancer `python launcher.py` remplace le launcher deja lance.

    Sans ca, l'ancien processus garde les ports et l'ancien code en memoire :
    la relance s'arretait (« deja surveille ») ou le dashboard restait sur l'ancienne version.
    Seuls des processus Python sont arretes, avec leurs enfants (l'ecran).
    """
    if os.name != 'nt':
        return
    pids = listening_pids(_run(['netstat', '-ano', '-p', 'TCP']), ports) - {os.getpid()}
    for pid in sorted(pids):
        image = _run(['tasklist', '/FI', f'PID eq {pid}', '/FO', 'CSV', '/NH']).lower()
        if 'python' not in image:
            announce(f'Port occupe par un autre programme (PID {pid}) : laisse tel quel.')
            continue
        announce(f'Ancien launcher trouve (PID {pid}) : arret pour charger le nouveau code.')
        _run(['taskkill', '/F', '/T', '/PID', str(pid)])
    if pids:
        end = time.time() + wait
        while time.time() < end and any(_port_busy(p) for p in ports):
            time.sleep(0.3)


def remove_stale_tmp_dirs():
    """Supprime les dossiers .launcher-* laisses par d'anciens watchdogs arretes de force.

    Appele une fois le verrou pris : aucun autre watchdog ne tourne, donc
    aucun de ces dossiers n'est utilise.
    """
    import shutil
    for path in ROOT.glob('.launcher-*'):
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)


def main(args=None):
    take_over()
    # Prevent two supervised launchers from accessing the same USB panel.
    mutex = socket.socket()
    if os.name == 'nt':
        mutex.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        mutex.bind(('127.0.0.1', WATCHDOG_PORT))
    except OSError:
        mutex.close()
        announce(f'Launcher est deja surveille (port {WATCHDOG_PORT} occupe).')
        return 0
    remove_stale_tmp_dirs()
    console = None
    child = None
    stop_request = None
    delay = 1
    stall_kills = 0
    try:
        with tempfile.TemporaryDirectory(prefix='.launcher-', dir=ROOT) as tmp:
            heartbeat = Path(tmp) / 'frame-heartbeat'
            stop_request = Path(tmp) / 'stop-request'
            valorant_flag = Path(tmp) / 'valorant-theme'
            now_playing = Path(tmp) / 'now-playing.json'
            console = ConsoleOutput(sys.stdout, valorant_flag, now_playing_path=now_playing)
            env = dict(os.environ, BOX_SCREEN_HEARTBEAT=str(heartbeat),
                       PYTHONIOENCODING='utf-8')
            if console.styled:
                env['BOX_SCREEN_VALORANT_FLAG'] = str(valorant_flag)
                env['BOX_SCREEN_NOW_PLAYING'] = str(now_playing)
            while True:
                heartbeat.unlink(missing_ok=True)
                stop_request.unlink(missing_ok=True)
                valorant_flag.unlink(missing_ok=True)
                started = time.time()
                # Écran bloqué plusieurs fois de suite : on laisse tourner le reste (paroles, dashboard,
                # LEDs) au lieu de tout relancer en boucle, et le dashboard demande de rebrancher l'écran.
                watch_stall = stall_kills < MAX_STALL_KILLS
                env.pop('BOX_SCREEN_PANEL_NOTE', None)
                if not watch_stall:
                    env['BOX_SCREEN_PANEL_NOTE'] = ("L'écran s'est bloqué plusieurs fois de suite. "
                                                    "Débranche son câble USB, attends 5 s et rebranche-le.")
                with closing(WatchdogLog(ROOT / 'launcher-watchdog.log', maxBytes=LOG_MAX,
                                         backupCount=1, encoding='utf-8')) as log:
                    log.write(time.strftime('\n%Y-%m-%d %H:%M:%S') + ' Demarrage launcher\n')
                    log.flush()
                    announce('BOX SCREEN  /  Surveillance active · Ctrl+C pour arrêter', 'LAUNCHER', console=console)
                    child = subprocess.Popen(
                        [sys.executable, '-u', str(ROOT / 'launcher.py'),
                         '--launcher-child', *(args or [])],
                        cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        text=True, encoding='utf-8', errors='replace')
                    reader = threading.Thread(target=mirror_output, args=(child.stdout, log, console), daemon=True)
                    reader.start()
                    if not watch_stall:
                        log.write(f'Ecran bloque {stall_kills} fois de suite : plus de redemarrage pour ca, '
                                  'le reste tourne (rebrancher l ecran)\n')
                        announce("Écran bloqué plusieurs fois : rebranche son câble USB. Le reste continue de tourner.",
                                 'WARN', console=console)
                    try:
                        while child.poll() is None:
                            time.sleep(2)
                            now = time.time()
                            if not watch_stall and not stalled(heartbeat, started, now) and now - started >= STARTUP_GRACE:
                                watch_stall, stall_kills = True, 0      # l'écran envoie de nouveau des images
                            if watch_stall and stalled(heartbeat, started, now):
                                announce('Connexion écran bloquée : redémarrage du launcher.', 'WARN', console=console)
                                log.write(time.strftime('%Y-%m-%d %H:%M:%S')
                                          + f' Ecran sans image depuis {FRAME_TIMEOUT}s : arret du launcher\n')
                                log.flush()
                                stall_kills = stall_kills + 1 if now - started < STABLE_RUN + STARTUP_GRACE else 1
                                stop_child(child, stop_request)
                                break
                    finally:
                        if child.poll() is None:
                            stop_child(child, stop_request)
                        reader.join()
                    code = child.wait()
                    console.clear_now_playing()
                    # Normal shutdown, including Ctrl+C delivered to the child.
                    if code in (0, 130, -1073741510, 3221225786):
                        return 0
                    log.write(f'Processus termine ({code}), relance dans {delay}s\n')
                    announce(f'Launcher arrêté ({code}). Nouvelle tentative dans {delay}s.', 'WARN', console=console)
                if time.time() - started >= 120:
                    delay = 1
                if time.time() - started >= STABLE_RUN + STARTUP_GRACE and watch_stall:
                    stall_kills = 0
                time.sleep(delay)
                delay = min(10, delay * 2)
    except KeyboardInterrupt:
        return 0
    finally:
        if child is not None:
            stop_child(child, stop_request)
        mutex.close()
        if console is not None:
            console.finish()

