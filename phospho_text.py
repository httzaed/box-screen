"""Balises de prononciation partagées entre le serveur et le lecteur vocal."""

import re


TAG = re.compile(r"<\s*/?\s*(?:en|titre)(?![\w-])(?:[^<>\r\n]*>)?|</?[a-z][\w:-]*(?:\s+[^<>\r\n]*)?\s*/?>", re.I)
PHONEME_MARKER = re.compile(r"\[{2,}|\]{2,}")


def strip_tags(text: str) -> str:
    """Retire les balises et les marqueurs de phonèmes bruts de Piper."""
    return PHONEME_MARKER.sub("", TAG.sub("", text))
