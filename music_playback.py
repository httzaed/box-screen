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


def music_on():
    """True / False si on sait qu'une musique joue ou non, None si on ne sait pas.

    Même lecture que la cascade de render.py : Windows (smtc.py) ou l'extension
    YouTube. None quand Windows ne répond pas et que YouTube ne joue pas.
    Sert à la veille du panneau Paroles du dashboard (champ « music_on » de /api/status).
    """
    try:
        import smtc
        windows = smtc.music_playing()
    except Exception:
        windows = None
    try:
        import lyrics_source
        youtube = bool(lyrics_source.youtube_playing())
    except Exception:
        youtube = False
    if windows or youtube:
        return True
    return None if windows is None else False
