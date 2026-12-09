"""Lecture partagée de la session média Windows (SMTC).

Avant : lyrics_source, bpm_source, music_playback et music_ambience
interrogeaient Windows chacun de leur côté, en créant un nouveau thread à
chaque appel. Quand Windows ne répondait pas, ces threads restaient bloqués
et s'empilaient (« WinRT timeout - thread still running »), et l'écran
finissait par se figer.

Maintenant : un seul thread « smtc » garde une boucle asyncio ouverte et
relit la session toutes les 0,5 s. Les autres modules lisent la dernière
valeur connue sans jamais attendre Windows. Si Windows bloque, on attend
qu'il se débloque au lieu de lancer d'autres threads. Après 60 s de blocage,
on ouvre une seule nouvelle boucle (au plus une par minute).
"""
import asyncio
import threading
import time

POLL_EVERY = 0.5        # secondes entre deux lectures
CALL_TIMEOUT = 3.0      # une lecture qui dépasse ce délai est abandonnée
STALE_AFTER = 4.0       # au-delà, la dernière valeur est considérée périmée
RESTART_AFTER = 60.0    # boucle bloquée depuis plus longtemps : on en ouvre une autre

# Sessions qui ne comptent pas comme « musique » (jeu, stream).
GAME_SOURCES = ("valorant", "riot", "twitch", "electron")

_lock = threading.Lock()
_snapshot = {
    "ok": False,          # dernière lecture réussie
    "updated": float("-inf"),
    "artist": "",
    "title": "",
    "source": "",
    "position": None,     # position brute donnée par Windows (s)
    "position_changed_at": None,  # monotonic de la lecture où cette position est apparue
    "duration": None,
    "current_playing": False,  # la session « courante » est en lecture
    "music_playing": False,    # au moins une session hors jeu est en lecture
}
_loop = None
_thread = None
_generation = 0
_busy_since = None       # début de la lecture en cours (pour repérer un blocage)
_last_restart = float("-inf")
_warned = False
_started = False


def _log(msg):
    print(f"[SMTC] {msg}", flush=True)


def _secs(value):
    if value is None:
        return None
    if hasattr(value, "total_seconds"):
        return value.total_seconds()
    return value.duration / 1e7


async def _read(manager):
    from winrt.windows.media.control import \
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status

    music_playing = False
    try:
        for session in manager.get_sessions():
            source = (session.source_app_user_model_id or "").lower()
            if any(name in source for name in GAME_SOURCES):
                continue
            info = session.get_playback_info()
            if info and info.playback_status == Status.PLAYING:
                music_playing = True
                break
    except Exception:
        pass

    snap = {"artist": "", "title": "", "source": "", "position": None,
            "duration": None, "current_playing": False,
            "music_playing": music_playing}
    session = manager.get_current_session()
    if session is None:
        return snap
    snap["source"] = (session.source_app_user_model_id or "").lower()
    try:
        info = session.get_playback_info()
        snap["current_playing"] = bool(info and info.playback_status == Status.PLAYING)
    except Exception:
        pass
    props = await session.try_get_media_properties_async()
    if props is not None:
        snap["artist"] = (props.artist or "").strip()
        snap["title"] = (props.title or "").strip()
        if snap["artist"].lower() == "box screen":
            # Un clip du Zapping (ui/zapping) joué par le dashboard : pas un morceau (ni paroles, ni écoute comptée)
            snap.update({"artist": "", "title": "", "current_playing": False})
            return snap
    try:
        tl = session.get_timeline_properties()
        snap["position"] = _secs(tl.position)
        snap["duration"] = _secs(tl.end_time) - _secs(tl.start_time)
    except Exception:
        pass
    return snap


async def _get_manager(state):
    if state.get("manager") is None:
        from winrt.windows.media.control import \
            GlobalSystemMediaTransportControlsSessionManager as SMTC
        state["manager"] = await SMTC.request_async()
    return state["manager"]


async def _poll_forever(generation):
    global _busy_since, _warned
    state = {"manager": None}
    while generation == _generation:
        _busy_since = time.monotonic()
        try:
            manager = await asyncio.wait_for(_get_manager(state), CALL_TIMEOUT)
            snap = await asyncio.wait_for(_read(manager), CALL_TIMEOUT)
            snap["ok"] = True
            snap["updated"] = time.monotonic()
            with _lock:
                if (snap["position"] != _snapshot["position"]
                        or snap["title"] != _snapshot["title"]):
                    snap["position_changed_at"] = snap["updated"]
                else:
                    snap["position_changed_at"] = _snapshot["position_changed_at"]
                _snapshot.update(snap)
            if _warned:
                _log("Windows répond de nouveau")
                _warned = False
        except ImportError:
            _log("module winrt absent : lecture média désactivée")
            return
        except Exception as e:  # timeout ou erreur WinRT : on repart d'un manager neuf
            state["manager"] = None
            with _lock:
                _snapshot["ok"] = False
            if not _warned:
                _log(f"lecture impossible ({type(e).__name__}), nouvel essai en continu")
                _warned = True
        finally:
            _busy_since = None
        await asyncio.sleep(POLL_EVERY)


def _run_loop(loop, generation):
    asyncio.set_event_loop(loop)
    loop.create_task(_poll_forever(generation))
    loop.run_forever()


def _open_loop():
    global _loop, _thread, _generation, _last_restart
    _generation += 1
    _last_restart = time.monotonic()
    _loop = asyncio.new_event_loop()
    _thread = threading.Thread(target=_run_loop, args=(_loop, _generation),
                               daemon=True, name=f"smtc-{_generation}")
    _thread.start()


def _check_alive():
    """Démarre la boucle au premier appel, et la remplace si elle est bloquée."""
    global _started
    with _lock:
        if not _started:
            _started = True
            _open_loop()
            return
    busy = _busy_since
    now = time.monotonic()
    if busy is not None and now - busy > RESTART_AFTER and now - _last_restart > RESTART_AFTER:
        _log(f"Windows bloqué depuis {now - busy:.0f} s : nouvelle boucle")
        _open_loop()


def snapshot():
    """Dernier état connu (copie). `fresh` indique s'il date de moins de 4 s."""
    _check_alive()
    with _lock:
        snap = dict(_snapshot)
    snap["fresh"] = snap["ok"] and time.monotonic() - snap["updated"] < STALE_AFTER
    return snap


def live_position(snap=None):
    """Position estimée maintenant : la valeur de Windows plus le temps écoulé
    depuis qu'elle est apparue (seulement si la lecture est en cours)."""
    snap = snap or snapshot()
    pos = snap["position"]
    if pos is None:
        return None
    if snap["current_playing"] and snap["position_changed_at"] is not None:
        pos += time.monotonic() - snap["position_changed_at"]
    return pos


def music_playing():
    """True / False si on sait, None si Windows ne répond pas."""
    snap = snapshot()
    return snap["music_playing"] if snap["fresh"] else None


def run(make_coro, timeout=5.0):
    """Exécute `make_coro(manager)` sur la boucle partagée, avec un délai max.

    Sert aux lectures ponctuelles (pochette d'album). Lève TimeoutError sans
    rien lancer de plus si Windows est déjà bloqué.
    """
    _check_alive()
    if _busy_since is not None and time.monotonic() - _busy_since > CALL_TIMEOUT:
        raise TimeoutError("SMTC bloqué")
    loop = _loop

    async def _call():
        from winrt.windows.media.control import \
            GlobalSystemMediaTransportControlsSessionManager as SMTC
        manager = await SMTC.request_async()
        return await asyncio.wait_for(make_coro(manager), timeout)

    future = asyncio.run_coroutine_threadsafe(_call(), loop)
    try:
        return future.result(timeout + 1.0)
    except Exception:
        future.cancel()
        raise
