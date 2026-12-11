"""Vérifie que le clavier allume les bonnes touches pour le jeu de rythme : W en vert, D en rouge, 10 secondes.

À lancer une fois, launcher fermé (sinon led_fans.py repeint le clavier par-dessus), G Hub ouvert :
    python3 rythme_touches.py
Si ce ne sont pas W et D qui s'allument, la place des touches est dans ghub_keyboard._HUD_PIXELS.
"""
import time


def main():
    from ghub_keyboard import GHubKeyboard

    class Couleur:
        def __init__(self, r, g, b):
            self.red, self.green, self.blue = r, g, b

    kb = GHubKeyboard()
    print("W doit être vert, D rouge, le reste éteint. 10 secondes...")
    kb.key_colors = {"W": Couleur(0, 255, 70), "D": Couleur(255, 15, 35)}
    fin = time.monotonic() + 10
    while time.monotonic() < fin:
        kb.set_colors([Couleur(0, 0, 0)] * len(kb.leds))
        time.sleep(0.05)
    kb.close()
    print("Fini. G Hub reprend son éclairage.")


if __name__ == "__main__":
    main()
