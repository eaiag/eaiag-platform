"""The voice of EAIAG Shorts: a free computer voice that runs on our own machine.

Kokoro (Apache 2.0 licence) reads the words on screen and nothing else. No account, no fee, and no
text leaves the machine. The two model files are downloaded once and checked against a fingerprint,
so a changed file is refused. When a voice is chosen and cannot be used, rendering stops: a silent
video must never go out by accident.
"""

from __future__ import annotations

import hashlib
import re
import wave
from pathlib import Path

from .plan import DAILY_SLOTS, Scene, ShortPlan

RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
FILES = {
    "kokoro-v1.0.fp16.onnx": "c1610a859f3bdea01107e73e50100685af38fff88f5cd8e5c56df109ec880204",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}
VOICES = {"bf_emma": "British woman", "bm_george": "British man"}
LEAD, PAUSE = 0.35, 0.65  # seconds of quiet before and after the words of each scene

_CURRENCY = {"US$": "US dollars", "USD": "US dollars", "$": "dollars", "€": "euros", "£": "pounds", "₦": "naira",
             "KES": "Kenyan shillings", "UGX": "Ugandan shillings", "RWF": "Rwandan francs", "TZS": "Tanzanian shillings",
             "KSh": "Kenyan shillings", "USh": "Ugandan shillings", "TSh": "Tanzanian shillings", "Sh": "shillings",
             "CAD": "Canadian dollars", "GH¢": "Ghanaian cedis", "GHS": "Ghanaian cedis", "GH₵": "Ghanaian cedis"}
_SCALE = {"m": "million", "bn": "billion", "tn": "trillion"}
_MONEY = re.compile(r"(US\$|GH[¢₵]|\b(?:USD|KES|UGX|RWF|TZS|CAD|GHS|[KTU]?Sh)|[$€£₦]) ?(\d[\d,.]*\d|\d)(?: ?(million|billion|trillion|bn|tn|m)\b)?")
_UNITS = {"GW": "gigawatts", "MW": "megawatts", "kW": "kilowatts", "GWh": "gigawatt hours", "MWh": "megawatt hours", "km": "kilometres"}
_ZONES = {"EAT": "East Africa Time", "EST": "Eastern Time", "GMT": "G M T", "UTC": "U T C", "CAT": "Central Africa Time",
          "WAT": "West Africa Time"}

_DATE = re.compile(r"(?<![\d–—-])\b([12]?\d|3[01]) (January|February|March|April|May|June|July|August|September|October|November|December)\b")


def _said_date(m: re.Match) -> str:
    day = int(m[1])
    ending = "th" if 10 < day < 14 else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
    return f"{m[2]} {day}{ending}"


class VoiceError(RuntimeError):
    pass


def spoken(text: str) -> str:
    """The same words, written the way they are said. Amounts and names are never changed."""
    text = _DATE.sub(_said_date, text)  # "1 January" was being read as "one January"
    text = _MONEY.sub(lambda m: " ".join(filter(None, [m[2], _SCALE.get(m[3], m[3]), _CURRENCY[m[1]]])), text)
    text = re.sub(r"(?<=\d) ?(" + "|".join(sorted(_UNITS, key=len, reverse=True)) + r")\b", lambda m: " " + _UNITS[m[1]], text)
    text = re.sub(r"\b(" + "|".join(_ZONES) + r")\b", lambda m: _ZONES[m[1]], text)
    text = re.sub(r"\beaiag\.com\b", "E, A, I, A, G, dot com", text, flags=re.IGNORECASE)
    text = re.sub(r"\bEAIAG\b", "E, A, I, A, G", text)  # the commas stop "A" being said as "uh"
    text = re.sub(r"(?<=\d)\s*[–—-]\s*(?=\d)", " to ", text)
    text = text.replace("…", ".").replace("%", " percent").replace(" & ", " and ")
    return re.sub(r"\s+", " ", text).strip()


def line_for(scene: Scene) -> str:
    text = scene.text.rstrip(".") + "."
    return spoken(f"{text} {scene.sub}" if scene.kind == "deadline" else text)


def _fingerprint(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def download(folder: Path) -> list[Path]:
    """Fetch the voice files that are missing or damaged. Safe to run every time."""
    import httpx
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, expected in FILES.items():
        path = folder / name
        if not (path.is_file() and _fingerprint(path) == expected):
            part = path.with_suffix(".part")
            with httpx.stream("GET", RELEASE + name, follow_redirects=True, timeout=120) as r:
                r.raise_for_status()
                with part.open("wb") as fh:
                    for block in r.iter_bytes():
                        fh.write(block)
            if _fingerprint(part) != expected:
                part.unlink()
                raise VoiceError(f"{name} is not the file we checked, so it was not used")
            part.replace(path)
        paths.append(path)
    return paths


class Narrator:
    def __init__(self, voices: str, folder: Path):
        """One voice, or several separated by commas that take turns through the day."""
        self.voices = [v.strip() for v in voices.split(",") if v.strip()]
        for v in self.voices or [voices]:
            if v not in VOICES:
                raise VoiceError(f"Unknown voice {v!r}. Choose from: {', '.join(VOICES)}")
        missing = [n for n in FILES if not (folder / n).is_file()]
        if missing:
            raise VoiceError(f"The voice files are not in {folder}. Run: eaiag shorts voice")
        try:
            from kokoro_onnx import Kokoro
        except ImportError as exc:
            raise VoiceError('The voice needs: pip install -e ".[voice]"') from exc
        self.voice = self.voices[0]
        self._model = Kokoro(*(str(folder / n) for n in FILES))

    def say(self, text: str):
        """Mono samples between -1 and 1, and how many there are in a second."""
        return self._model.create(text, voice=self.voice, speed=1.0, lang="en-gb")

    def narrate(self, plan: ShortPlan, out: Path) -> None:
        """Speak every scene into one sound file, and give each scene the time its words need."""
        import numpy as np
        turn = DAILY_SLOTS.index(plan.slot) if plan.slot in DAILY_SLOTS else 0  # by slot, so a rerun gives the same voice
        self.voice = self.voices[turn % len(self.voices)]
        parts = []
        for scene in plan.scenes:
            samples, rate = self.say(line_for(scene))
            peak = float(np.abs(samples).max()) if len(samples) else 0.0
            if peak < 0.01:
                raise VoiceError(f"No sound came out for: {scene.text}")
            scene.seconds = round(LEAD + len(samples) / rate + PAUSE, 2)
            block = np.zeros(round(scene.seconds * rate), dtype=np.float32)
            start = round(LEAD * rate)
            block[start:start + len(samples)] = samples[:len(block) - start]
            parts.append(block)
        sound = np.concatenate(parts)
        with wave.open(str(out), "wb") as fh:
            fh.setnchannels(1)
            fh.setsampwidth(2)
            fh.setframerate(rate)
            fh.writeframes((np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes())
