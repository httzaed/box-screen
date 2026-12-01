"""Traduction des paroles en anglais, hors ligne (modèles Argos Translate).

Seuls les morceaux qui ne sont ni en anglais ni en français sont traduits
(espagnol, portugais, italien, allemand, coréen, japonais), et toujours vers
l'anglais. Argos a un modèle direct vers l'anglais pour chacune de ces langues.

Rien ne sort du PC : les modèles tournent en local avec ctranslate2 et
sentencepiece (pas besoin du paquet argostranslate complet, qui installerait
PyTorch, plusieurs centaines de Mo).

Installation (une fois, depuis le dossier box-screen) :
    python3 -m pip install ctranslate2 sentencepiece
    python3 lyrics_translate.py --install            # espagnol et coréen
    python3 lyrics_translate.py --install es ko pt   # au choix : es pt it de ko ja

Fonctionnement : quand un morceau a des paroles, on devine leur langue. Si ce
n'est ni de l'anglais ni du français et que le modèle est là, toutes les lignes
sont traduites en arrière-plan (quelques secondes) et gardées dans le cache des
paroles. L'écran du boîtier et le dashboard affichent la traduction de la ligne
en cours, en petit dessous. Touche T du dashboard : afficher / masquer.
"""
import json
import re
import shutil
import sys
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODELS_DIR = ROOT / "translate_models"
SETTINGS_FILE = ROOT / "translate_settings.json"
INDEX_URL = "https://raw.githubusercontent.com/argosopentech/argospm-index/main/index.json"
TARGET = "en"
SKIP = {"en", "fr"}            # langues comprises : jamais traduites

# ── Langue des paroles ───────────────────────────────────────────────────────

_STOP = {
    "en": "the you and i to my me it is in that your of a on we be i'm don't oh what with for can just like know",
    "es": "que de el la y me no te en lo mi tu un una yo es se por con pa' para quiero eres como más",
    "pt": "que de não eu você o a e me do da meu minha um uma tu te com pra é isso mais",
    "it": "che di e il la non mi ti io tu un una per con sono è ma sei della amore",
    "de": "ich du und die der das nicht ist mir dich mich ein eine zu es wir sie auf mit",
    "fr": "je tu et le la les de des que qui pas ne mon ma moi toi est un une dans pour avec c'est j'ai on suis",
}
_STOP = {k: set(v.split()) for k, v in _STOP.items()}
_WORD = re.compile(r"[\w']+", re.UNICODE)


def detect_language(lines):
    """Langue principale des paroles : code (en, es, pt, it, de, fr, ko, ja) ou None."""
    text = " ".join(str(t) for t in lines if t)
    if not text.strip():
        return None
    hangul = sum(1 for c in text if "가" <= c <= "힣")
    kana = sum(1 for c in text if "぀" <= c <= "ヿ")
    letters = sum(1 for c in text if c.isalpha()) or 1
    if hangul / letters > 0.2:
        return "ko"
    if kana / letters > 0.1:
        return "ja"
    words = [w.lower() for w in _WORD.findall(text)]
    if not words:
        return None
    scores = {lang: sum(1 for w in words if w in stop) for lang, stop in _STOP.items()}
    # Accents typiques pour départager
    low = text.lower()
    scores["es"] += 2 * sum(low.count(c) for c in "ñ¿¡")
    scores["pt"] += 2 * sum(low.count(c) for c in "ãõç")
    scores["fr"] += sum(low.count(c) for c in "èêàùœ")
    scores["de"] += 2 * sum(low.count(c) for c in "äöüß")
    lang = max(scores, key=scores.get)
    return lang if scores[lang] >= max(3, len(words) * 0.05) else None


# ── Modèles ──────────────────────────────────────────────────────────────────

class _Model:
    def __init__(self, path):
        import ctranslate2
        import sentencepiece as spm
        meta = json.loads((path / "metadata.json").read_text(encoding="utf-8"))
        self.src, self.dst = meta["from_code"], meta["to_code"]
        self.prefix = meta.get("target_prefix", "") or ""
        sp_path = path / "sentencepiece.model"
        if not sp_path.exists():
            raise RuntimeError(f"{path.name} : modèle sans sentencepiece, non pris en charge")
        self.sp = spm.SentencePieceProcessor(model_file=str(sp_path))
        self.tr = ctranslate2.Translator(str(path / "model"), device="cpu", compute_type="int8",
                                         inter_threads=1, intra_threads=2)

    def translate(self, texts):
        toks = [self.sp.encode(t, out_type=str) for t in texts]
        prefix = [[self.prefix]] * len(toks) if self.prefix else None
        res = self.tr.translate_batch(toks, target_prefix=prefix, beam_size=2,
                                      replace_unknowns=True, max_batch_size=32)
        out = []
        for r in res:
            v = self.sp.decode_pieces(r.hypotheses[0]).replace("▁", " ").strip()
            if self.prefix and v.startswith(self.prefix):
                v = v[len(self.prefix):].strip()
            out.append(v)
        return out


_models = {}
_models_lock = threading.Lock()


def _installed():
    found = {}
    if MODELS_DIR.exists():
        for meta in MODELS_DIR.glob("*/metadata.json"):
            try:
                m = json.loads(meta.read_text(encoding="utf-8"))
                found[(m["from_code"], m["to_code"])] = meta.parent
            except Exception:
                continue
    return found


def _model(src, dst):
    with _models_lock:
        if (src, dst) not in _models:
            path = _installed().get((src, dst))
            _models[(src, dst)] = _Model(path) if path else None
        return _models[(src, dst)]


def can_translate(src):
    return src not in SKIP and (src, TARGET) in _installed()


def _needs_translation(line, src):
    """Les morceaux mélangent souvent les langues (K-pop avec des refrains en anglais) :
    on ne traduit que les lignes vraiment dans la langue du morceau."""
    if not line or not line.strip() or line.strip() == "♪":
        return False
    if src == "ko":
        return any("\uac00" <= c <= "\ud7a3" for c in line)
    if src == "ja":
        return any("\u3040" <= c <= "\u30ff" or "\u4e00" <= c <= "\u9fff" for c in line)
    words = [w.lower() for w in _WORD.findall(line)]
    scores = {lang: sum(1 for w in words if w in _STOP[lang]) for lang in _STOP}
    best = max(scores, key=scores.get)
    return not (best in SKIP and scores[best] >= 2 and scores[best] > scores.get(src, 0))


def translate_lines(texts, src):
    """Traduit vers l'anglais les lignes qui sont dans la langue du morceau (les autres restent vides)."""
    idx = [i for i, t in enumerate(texts) if _needs_translation(t, src)]
    if not idx:
        return [""] * len(texts)
    batch = [texts[i] for i in idx]
    out = _model(src, TARGET).translate(batch)
    result = [""] * len(texts)
    for i, v in zip(idx, out):
        result[i] = v
    return result


# ── Réglage (touche T) ───────────────────────────────────────────────────────

_enabled = {"at": float("-inf"), "value": True}


def enabled():
    """Traduction affichée ? (relu au plus une fois par seconde)"""
    now = time.monotonic()
    if now - _enabled["at"] > 1.0:
        try:
            _enabled["value"] = bool(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")).get("enabled", True))
        except (FileNotFoundError, ValueError):
            _enabled["value"] = True
        _enabled["at"] = now
    return _enabled["value"]


def set_enabled(value):
    SETTINGS_FILE.write_text(json.dumps({"enabled": bool(value)}), encoding="utf-8")
    _enabled.update(at=time.monotonic(), value=bool(value))
    return bool(value)


# ── Travail en arrière-plan ──────────────────────────────────────────────────

class Translator:
    def __init__(self):
        self._thread = None
        self._done = set()
        self.status = "en attente"

    def tick(self):
        import lyrics_source as ls
        st = ls.get_state()
        if not st or not st.get("lines"):
            return
        artist, title = st.get("artist", ""), st.get("title", "")
        lines = st["lines"]
        sig = ls.lyrics_sig(lines)
        key = (ls._cache_key(artist, title), sig)
        if key in self._done:
            return
        self._done.add(key)
        entry = ls._get_disk_cache().get(key[0], {})
        if (entry.get("translation") or {}).get("sig") == sig:
            self.status = "prête (cache)"
            return
        texts = [t for _, t in lines]
        src = detect_language(texts)
        if not src or src in SKIP:
            self.status = {"en": "paroles en anglais : pas de traduction",
                           "fr": "paroles en français : pas de traduction"}.get(src, "langue inconnue")
            return
        if not can_translate(src):
            self.status = f"pas de modèle pour « {src} » (python3 lyrics_translate.py --install {src})"
            print(f"[TRAD] {artist} - {title} : langue {src}, modèle absent")
            return
        try:
            t0 = time.monotonic()
            self.status = f"traduction ({src} -> en)…"
            out = translate_lines(texts, src)
        except ImportError as e:
            self.status = f"modules manquants : {e}"
            print(f"[TRAD] {e} (python3 -m pip install ctranslate2 sentencepiece)")
            return
        except Exception as e:
            self.status = f"erreur : {type(e).__name__}"
            print(f"[TRAD] erreur : {type(e).__name__}: {e}")
            return
        ls.set_translation(artist, title, sig, src, out)
        self.status = f"prête ({src} -> en)"
        print(f"[TRAD] {artist} - {title} : {len(out)} lignes traduites ({src} -> en) en {time.monotonic() - t0:.1f} s")

    def run(self):
        while True:
            try:
                self.tick()
            except Exception as e:
                print(f"[TRAD] erreur : {type(e).__name__}: {e}")
            time.sleep(1.0)

    def start(self):
        if self._thread is None and _installed():
            self._thread = threading.Thread(target=self.run, daemon=True, name="lyrics-translate")
            self._thread.start()


translator = Translator()


def start():
    translator.start()


# ── Installation des modèles ─────────────────────────────────────────────────

def install(langs):
    MODELS_DIR.mkdir(exist_ok=True)
    print("Liste des modèles Argos…")
    with urllib.request.urlopen(INDEX_URL, timeout=30) as r:
        index = json.loads(r.read().decode("utf-8"))
    pairs = {(p["from_code"], p["to_code"]): p for p in index}
    wanted = []
    for lang in langs:
        if lang in SKIP:
            print(f"  {lang} : jamais traduit (langue comprise)")
        elif (lang, TARGET) in pairs:
            wanted.append((lang, TARGET))
        else:
            print(f"  {lang} : aucun modèle Argos vers l'anglais")
    have = _installed()
    for pair in dict.fromkeys(wanted):
        if pair in have:
            print(f"  {pair[0]} -> {pair[1]} : déjà installé")
            continue
        pkg = pairs[pair]
        url = pkg["links"][0]
        dest = MODELS_DIR / Path(url).name
        print(f"  {pair[0]} -> {pair[1]} : téléchargement ({url})…")
        with urllib.request.urlopen(url, timeout=120) as r, open(dest, "wb") as f:
            shutil.copyfileobj(r, f)
        with zipfile.ZipFile(dest) as z:
            z.extractall(MODELS_DIR)
        dest.unlink()
        print(f"  {pair[0]} -> {pair[1]} : installé")
    print("Fini. Relance le launcher.")


if __name__ == "__main__":
    if "--install" in sys.argv:
        langs = [a for a in sys.argv[sys.argv.index("--install") + 1:] if not a.startswith("-")] or ["es", "ko"]
        install(langs)
    elif "--test" in sys.argv:
        src = sys.argv[sys.argv.index("--test") + 1]
        print(translate_lines([" ".join(sys.argv[sys.argv.index("--test") + 2:])], src))
    else:
        print(__doc__)
