"""Non-blocking media playback check for the temporary game lighting override."""


def is_playing():
    """True si une session média hors jeu est en lecture.

    Lit la valeur partagée de smtc.py. Si Windows ne répond pas, on garde
    les effets musique (True), comme avant.
    """
    try:
        import smtc
        playing = smtc.music_playing()
    except Exception:
        return True
    return True if playing is None else playing
