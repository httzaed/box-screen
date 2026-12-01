"""Restart launcher after a crash or a stalled LCD transfer."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parent
STARTUP_GRACE = 60
FRAME_TIMEOUT = 30
WATCHDOG_PORT = 7422   # verrou : un seul launcher surveille a la fois
DASHBOARD_PORT = 7420  # control_server (page Phosphor + /api)


def announce(message):
    if sys.stdout is not None:
        print(message, flush=True)


def mirror_output(stream, log):
    """Keep the terminal visible while retaining restart diagnostics on disk."""
    try:
        for line in stream:
            log.write(line)
            log.flush()
            if sys.stdout is not None:
                try:
                    sys.stdout.write(line)
                    sys.stdout.flush()
                except (OSError, UnicodeError):
                    pass
    finally:
        stream.close()


def stalled(heartbeat, started, now):
    if now - started < STARTUP_GRACE:
        return False
    try:
        return now - heartbeat.stat().st_mtime > FRAME_TIMEOUT
    except FileNotFoundError:
        return True


def stop_child(child):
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
    child = None
    delay = 1
    try:
        with tempfile.TemporaryDirectory(prefix='.launcher-', dir=ROOT) as tmp:
            heartbeat = Path(tmp) / 'frame-heartbeat'
            env = dict(os.environ, BOX_SCREEN_HEARTBEAT=str(heartbeat),
                       PYTHONIOENCODING='utf-8')
            while True:
                heartbeat.unlink(missing_ok=True)
                started = time.time()
                with (ROOT / 'launcher-watchdog.log').open('a', encoding='utf-8') as log:
                    log.write(time.strftime('\n%Y-%m-%d %H:%M:%S') + ' Demarrage launcher\n')
                    log.flush()
                    announce('Demarrage launcher — surveillance active. Ctrl+C pour arreter.')
                    child = subprocess.Popen(
                        [sys.executable, '-u', str(ROOT / 'launcher.py'),
                         '--launcher-child', *(args or [])],
                        cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        text=True, encoding='utf-8', errors='replace')
                    reader = threading.Thread(target=mirror_output, args=(child.stdout, log), daemon=True)
                    reader.start()
                    try:
                        while child.poll() is None:
                            time.sleep(2)
                            if stalled(heartbeat, started, time.time()):
                                announce('Connexion ecran bloquee : redemarrage launcher.')
                                log.write(time.strftime('%Y-%m-%d %H:%M:%S')
                                          + f' Ecran sans image depuis {FRAME_TIMEOUT}s : arret force du launcher\n')
                                log.flush()
                                stop_child(child)
                                break
                    finally:
                        if child.poll() is None:
                            stop_child(child)
                        reader.join()
                    code = child.wait()
                    # Normal shutdown, including Ctrl+C delivered to the child.
                    if code in (0, 130, -1073741510, 3221225786):
                        return 0
                    log.write(f'Processus termine ({code}), relance dans {delay}s\n')
                    announce(f'Launcher arrete ({code}). Nouvelle tentative dans {delay}s.')
                if time.time() - started >= 120:
                    delay = 1
                time.sleep(delay)
                delay = min(10, delay * 2)
    except KeyboardInterrupt:
        return 0
    finally:
        if child is not None:
            stop_child(child)
        mutex.close()

