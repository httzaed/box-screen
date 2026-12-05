"""Temps écoulé depuis la dernière activité clavier ou souris."""
import ctypes
from ctypes import wintypes


class _LastInput(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def user_idle():
    """Secondes depuis la dernière action sous Windows, ou None si inconnu."""
    try:
        info = _LastInput(cbSize=ctypes.sizeof(_LastInput))
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return None
        return ((ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000
    except (AttributeError, OSError):
        return None
