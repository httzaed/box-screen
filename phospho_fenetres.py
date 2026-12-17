"""« Phospho, quelles fenêtres sont ouvertes ? » (17 décembre) : les applis qui ont une fenêtre, en local, sans IA.

Seulement le nom des applis, jamais le titre des fenêtres : la réponse est gardée dans la conversation, que Claude relit,
et un titre peut dire un mail ou une page privée. Question « fenetres » de phospho_reponses.toml.
Essai : python3 phospho_fenetres.py    Test : python3 -m unittest test_phospho_internet
"""
from collections import Counter

NOMS = {"chrome.exe": "Chrome", "msedge.exe": "Edge", "firefox.exe": "Firefox", "discord.exe": "Discord",
        "resolve.exe": "DaVinci Resolve", "claude.exe": "Claude", "chatgpt.exe": "ChatGPT", "code.exe": "VS Code",
        "explorer.exe": "l'explorateur de fichiers", "taskmgr.exe": "le gestionnaire des tâches", "mintty.exe": "un terminal",
        "windowsterminal.exe": "un terminal", "cmd.exe": "un terminal", "powershell.exe": "un terminal",
        "notepad.exe": "le bloc-notes", "valorant-win64-shipping.exe": "Valorant", "riotclientux.exe": "le client Riot",
        "riot client.exe": "le client Riot", "lghub.exe": "G Hub", "openrgb.exe": "OpenRGB", "spotify.exe": "Spotify",
        "msiafterburner.exe": "MSI Afterburner", "obs64.exe": "OBS", "steam.exe": "Steam", "vlc.exe": "VLC",
        "systemsettings.exe": "les paramètres", "photos.exe": "Photos", "ollama app.exe": "Ollama"}
IGNORE = {"textinputhost.exe", "shellexperiencehost.exe", "searchhost.exe", "startmenuexperiencehost.exe", "lockapp.exe"}
NOTRES = ("Hedji’s Dashboard", "Phospho")


def lister():
    """[(programme, titre)] des vraies fenêtres : visibles, avec un titre, pas cachées par Windows."""
    import ctypes
    from ctypes import wintypes
    import psutil
    u32, dwm = ctypes.windll.user32, ctypes.windll.dwmapi
    u32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    out = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def voir(hwnd, _):
        if not u32.IsWindowVisible(hwnd) or u32.GetWindowLongW(hwnd, -20) & 0x80:      # 0x80 : petite fenêtre d'outil
            return True
        cachee = ctypes.c_int(0)                                                        # 14 : fenêtre « cloaked »
        dwm.DwmGetWindowAttribute(wintypes.HWND(hwnd), 14, ctypes.byref(cachee), ctypes.sizeof(cachee))
        titre = ctypes.create_unicode_buffer(256)
        u32.GetWindowTextW(wintypes.HWND(hwnd), titre, 256)
        if cachee.value or not titre.value or titre.value == "Program Manager":
            return True
        pid = wintypes.DWORD()
        u32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
        try:
            out.append((psutil.Process(pid.value).name(), titre.value))
        except psutil.Error:
            pass
        return True

    u32.EnumWindows(voir, 0)
    return out


def phrase(fenetres):
    applis = Counter()
    for programme, titre in fenetres:
        p = programme.lower()
        if p in IGNORE:
            continue
        nom = "ton dashboard" if titre in NOTRES else NOMS.get(p) or programme.rsplit(".", 1)[0]
        applis[nom] += 1
    applis.pop("ton dashboard", None)
    if not applis:
        return "Rien du tout, à part ton dashboard."
    dits = [f"{n} fenêtres de {nom}" if n > 1 and not nom.startswith(("un ", "le ", "l'", "les ")) else
            f"{n} terminaux" if n > 1 and nom == "un terminal" else nom for nom, n in applis.most_common()]
    suite = dits[:8]
    if len(dits) > 8:
        suite.append(f"{len(dits) - 8} autres applis")
    return "Tu as " + (suite[0] if len(suite) == 1 else ", ".join(suite[:-1]) + " et " + suite[-1]) + "."


def dire():
    return phrase(lister())


if __name__ == "__main__":
    print(dire())
