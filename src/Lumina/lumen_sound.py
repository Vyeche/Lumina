"""lumen_sound.py -- Lumen's small, soft sounds, made in code.

Krita's bundled PyQt has no QtMultimedia, so the sounds are synthesised
once with the standard library (``wave`` + sines with soft decays), cached as
tiny WAV files, and played without blocking by the platform's own player:

* Linux (also inside the Krita flatpak): ``paplay`` or ``pw-play``
* Windows: ``winsound`` (standard library)
* macOS: ``afplay``

With none of those it stays silent. Nothing is downloaded and no sound files
ship with the plugin. Every sound is short and quiet; the docker never plays
one while a stroke is on the canvas.
"""

import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import wave
from typing import Callable, Dict, List, Optional, Tuple

RATE = 22050
VOLUME = 0.12          # peak amplitude, 0..1: soft enough not to pull you
                       # out of a drawing (0.22 cut in, 2026-12-10)
MIN_GAP_S = 0.12       # two sounds closer than this: the second is dropped


def _env_adsr(t: float, dur: float, attack: float = 0.015) -> float:
    # (a slower start: at 8 ms each note began with a little click)
    if t < attack:
        return t / attack
    return math.exp(-5.0 * (t - attack) / max(1e-6, dur - attack))


def _bell(freq: float, dur: float, t: float) -> float:
    """A soft glassy bell: the note plus a quiet, quickly fading partial."""
    e = _env_adsr(t, dur)
    return e * (math.sin(2 * math.pi * freq * t)
                + 0.15 * math.exp(-9 * t) * math.sin(2 * math.pi * freq * 2.76 * t))


def _notes(seq: List[Tuple[float, float, float]], total: float) -> List[float]:
    """Mix (start, freq, dur) bell notes into one buffer."""
    n = int(RATE * total)
    buf = [0.0] * n
    for start, freq, dur in seq:
        i0 = int(start * RATE)
        for i in range(int(dur * RATE)):
            j = i0 + i
            if j >= n:
                break
            buf[j] += _bell(freq, dur, i / RATE)
    return buf


def _sweep(f0: float, f1: float, dur: float, shimmer: float = 0.0) -> List[float]:
    n = int(RATE * dur)
    buf, phase = [], 0.0
    for i in range(n):
        t = i / RATE
        k = t / dur
        f = f0 * (f1 / f0) ** k
        phase += 2 * math.pi * f / RATE
        s = math.sin(phase) + shimmer * math.sin(phase * 3.01)
        e = min(1.0, t / 0.01) * (1.0 - k) ** 1.6
        buf.append(s * e)
    return buf


def _sweat() -> List[float]:
    """'Eep' with a fast nervous vibrato, then a falling 'plip'."""
    buf = []
    dur = 0.2
    phase = 0.0
    for i in range(int(RATE * dur)):
        t = i / RATE
        f = 1250.0 + 90.0 * math.sin(2 * math.pi * 17.0 * t) + 300.0 * t
        phase += 2 * math.pi * f / RATE
        buf.append(math.sin(phase) * min(1.0, t / 0.01) * (1.0 - t / dur) ** 1.2)
    buf += [0.0] * int(RATE * 0.04)
    buf += [0.8 * v for v in _sweep(2300.0, 900.0, 0.07)]
    return buf


def _purr(dur: float = 0.58) -> List[float]:
    """A soft purr: a low hum pulsing ~24 times a second, breathing in and
    out (louder on the out-breath)."""
    buf, phase = [], 0.0
    for i in range(int(RATE * dur)):
        t = i / RATE
        f = 150.0 + 6.0 * math.sin(2 * math.pi * 0.9 * t)
        phase += 2 * math.pi * f / RATE
        pulse = 0.5 + 0.5 * math.sin(2 * math.pi * 24.0 * t) ** 3
        breath = 0.65 + 0.35 * math.sin(2 * math.pi * t / dur * 2 - 1.2)
        tone = math.sin(phase) + 0.45 * math.sin(2 * phase) + 0.2 * math.sin(3 * phase)
        e = min(1.0, t / 0.12) * min(1.0, (dur - t) / 0.25)
        buf.append(0.7 * tone * pulse * breath * e)
    return buf


def _mrrp(f0: float, f1: float, f2: float, dur: float) -> List[float]:
    """A little cat chirp: up from f0 to f1 and settling at f2, a soft
    vowel (a few harmonics) with a light vibrato."""
    buf, phase = [], 0.0
    for i in range(int(RATE * dur)):
        t = i / RATE
        k = t / dur
        f = (f0 + (f1 - f0) * min(1.0, k / 0.35)) if k < 0.35 else \
            (f1 + (f2 - f1) * (k - 0.35) / 0.65)
        f *= 1.0 + 0.02 * math.sin(2 * math.pi * 7.0 * t)
        phase += 2 * math.pi * f / RATE
        s = math.sin(phase) + 0.5 * math.sin(2 * phase) + 0.25 * math.sin(3 * phase)
        e = min(1.0, t / 0.02) * (1.0 - k) ** 0.8
        buf.append(0.6 * s * e)
    return buf


def _render() -> Dict[str, List[float]]:
    """Every sound Lumen makes. Keep them short, soft and in one key."""
    return {
        # "I have something": a two-note glassy chime, up a fifth.
        "chime": _notes([(0.0, 1318.5, 0.28), (0.09, 1975.5, 0.34)], 0.45),
        # The zap at a control: a quick bright upward flick.
        "zap": _sweep(900.0, 2600.0, 0.16, shimmer=0.25),
        # Petted: a tiny happy trill.
        "pet": _notes([(0.0, 1046.5, 0.12), (0.06, 1318.5, 0.12),
                       (0.12, 1568.0, 0.2)], 0.34),
        # Falling asleep: a slow, soft glide down.
        "doze": _sweep(760.0, 380.0, 0.5),
        # Waking up: a little rising blip.
        "wake": _sweep(520.0, 1040.0, 0.14),
        # A joke's punchline: a quick giggly trill, up and back.
        "giggle": _notes([(0.0, 1568.0, 0.07), (0.05, 1975.5, 0.07),
                          (0.10, 1568.0, 0.07), (0.15, 2349.3, 0.16)], 0.32),
        # Chatting to itself: a burble of soft notes, like a hum.
        "chatter": _notes([(0.0, 1174.7, 0.08), (0.07, 1318.5, 0.08),
                           (0.14, 1046.5, 0.08), (0.21, 1396.9, 0.14)], 0.36),
        # A sneeze: a rising breath in, a beat, then a bright little "tchoo".
        "achoo": _sweep(600.0, 1400.0, 0.2) + [0.0] * int(RATE * 0.05)
        + _sweep(2400.0, 700.0, 0.09, shimmer=0.35),
        # Self-destruct's *poof*: a soft fizzing drop (quiet; it's a joke).
        "boom": _sweep(1400.0, 90.0, 0.4, shimmer=0.7),
        # Carried about too long and sad: two small falling sniffles.
        "sniff": _sweep(900.0, 650.0, 0.08) + [0.0] * int(RATE * 0.06)
        + _sweep(850.0, 560.0, 0.12),
        # Luna purring (petted, kneading): a soft pulsing rumble.
        "purr": _purr(),
        # A yawn: a long, sleepy "mrraaow", sliding down.
        "yawn": _mrrp(520.0, 640.0, 330.0, 0.55),
        # A jump: a bright little "mrrp!" as she pushes off.
        "mrrp": _mrrp(620.0, 980.0, 820.0, 0.16),
        # An idea: three sparkly notes.
        "idea": _notes([(0.0, 1568.0, 0.18), (0.07, 2093.0, 0.18),
                        (0.14, 2637.0, 0.3)], 0.46),

        # -- the panel's own controls (quieter still; see UI_GAIN) --------
        # Shade / Base / Light selected: the sparkle burst's two glints.
        "sparkle": _notes([(0.0, 2093.0, 0.09), (0.045, 2637.0, 0.14)], 0.2),
        # A lamp chosen: a tiny soft tick.
        "tick": _notes([(0.0, 1760.0, 0.05)], 0.07),
        # A preset switched on: a warm rising arpeggio, like light blooming.
        "bloom": _notes([(0.0, 784.0, 0.22), (0.05, 987.8, 0.22),
                         (0.10, 1174.7, 0.3)], 0.42),
        # ...and switched off: two notes stepping down.
        "unbloom": _notes([(0.0, 1174.7, 0.16), (0.06, 784.0, 0.22)], 0.3),
        # A slider let go, as the ripple spreads: a soft water drop.
        "drop": _sweep(1500.0, 620.0, 0.09),
        # A colour picked (sphere, recent pick, canvas eyedropper): a pluck.
        "pick": _notes([(0.0, 1568.0, 0.11)], 0.13),
        # A colour given to Shade / Base / Light: pluck, up a fourth.
        "set": _notes([(0.0, 1174.7, 0.1), (0.05, 1568.0, 0.14)], 0.2),
        # Undo / redo: a soft swish down / up.
        "undo": _sweep(1250.0, 700.0, 0.1),
        "redo": _sweep(700.0, 1250.0, 0.1),
        # The lemon (or a slider knob) starts to sweat: a nervous little
        # wobble, then a drip.
        "sweat": _sweat(),
        # Settings opening / closing: a soft swish up into a note, and back.
        "open": _sweep(620.0, 1150.0, 0.11) + _notes([(0.0, 1318.5, 0.2)], 0.22),
        "close": _sweep(1150.0, 620.0, 0.11),
        # A switch ticked on / off: two tiny notes up / down.
        "toggle_on": _notes([(0.0, 1568.0, 0.05), (0.035, 2093.0, 0.08)], 0.12),
        "toggle_off": _notes([(0.0, 1318.5, 0.05), (0.035, 987.8, 0.08)], 0.12),
        # The eyedropper armed: a little rising slurp into a pluck.
        "dropper": _sweep(480.0, 1300.0, 0.09) + _notes([(0.0, 1760.0, 0.1)], 0.12),
        # A hex copied: two quick bright ticks, like a camera shutter.
        "copy": _notes([(0.0, 2637.0, 0.04), (0.05, 3136.0, 0.07)], 0.13),
        # Settings saved: a small, sure major third.
        "save": _notes([(0.0, 1046.5, 0.14), (0.07, 1318.5, 0.24)], 0.32),
        # Reset all: three notes falling home.
        "reset": _notes([(0.0, 1568.0, 0.14), (0.07, 1174.7, 0.14),
                         (0.14, 784.0, 0.26)], 0.42),
    }


_RENDERED: Optional[Dict[str, List[float]]] = None


def _render_cached() -> Dict[str, List[float]]:
    global _RENDERED
    if _RENDERED is None:
        _RENDERED = _render()
    return _RENDERED


# The panel's click sounds sit under Lumen's voice.
UI_GAIN = 0.6
UI_SOUNDS = ("sparkle", "tick", "bloom", "unbloom", "drop", "pick", "set",
             "undo", "redo", "reset", "sweat", "open", "close", "toggle_on",
             "toggle_off", "save", "dropper", "copy")


def _write_wav(path, samples: List[float], gain: float = 1.0) -> None:
    """Write to ``path`` (a file name or an open binary file)."""
    peak = max(1e-6, max(abs(s) for s in samples))
    scale = VOLUME * gain * 32767 / peak
    frames = b"".join(struct.pack("<h", int(s * scale)) for s in samples)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(frames)


def _player() -> Optional[Callable[[str], None]]:
    """A non-blocking 'play this WAV' for this platform, or None."""
    if sys.platform.startswith("win"):
        try:
            import winsound

            def play_win(path):
                winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC
                                   | winsound.SND_NODEFAULT)
            return play_win
        except Exception:  # pragma: no cover - Windows only
            return None
    for tool in ("paplay", "pw-play", "afplay"):
        exe = shutil.which(tool)
        if exe:
            def play_cmd(path, exe=exe):
                subprocess.Popen([exe, path], stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                 close_fds=True)
            return play_cmd
    return None


def _cache_folder() -> str:
    """This user's own cache folder (inside the flatpak, the app's): never
    a shared, fixed name in the system temp folder."""
    if sys.platform.startswith("win"):
        base = os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()
    elif sys.platform == "darwin":
        base = os.path.join(os.path.expanduser("~"), "Library", "Caches")
    else:
        base = os.environ.get("XDG_CACHE_HOME") or \
            os.path.join(os.path.expanduser("~"), ".cache")
    return os.path.join(base, "lumina", "sounds")


class Sounds:
    """Lumen's voice. ``play(name)`` never blocks and never raises."""

    def __init__(self, folder: Optional[str] = None,
                 player: Optional[Callable[[str], None]] = None,
                 clock: Callable[[], float] = time.monotonic):
        self.enabled = True
        self._folder = folder or _cache_folder()
        self._player = player if player is not None else _player()
        self._clock = clock
        self._last = -1e9
        self._paths: Dict[str, str] = {}

    @property
    def available(self) -> bool:
        return self._player is not None

    def _path(self, name: str) -> Optional[str]:
        if name in self._paths:
            return self._paths[name]
        try:
            os.makedirs(self._folder, exist_ok=True)
            path = os.path.join(self._folder, "lumen-%s-v5.wav" % name)
            if not os.path.exists(path):
                rendered = _render_cached()
                if name not in rendered:
                    return None
                # A fresh, exclusive temp file (never a fixed name that
                # could already be a link), then an atomic rename.
                fd, tmp = tempfile.mkstemp(prefix=".lumen-", suffix=".wav",
                                           dir=self._folder)
                try:
                    with os.fdopen(fd, "wb") as fh:
                        _write_wav(fh, rendered[name],
                                   UI_GAIN if name in UI_SOUNDS else 1.0)
                    os.replace(tmp, path)
                except BaseException:
                    try:
                        os.unlink(tmp)
                    except OSError:
                        pass
                    raise
            self._paths[name] = path
            return path
        except Exception:
            return None

    def play(self, name: str) -> bool:
        if not self.enabled or self._player is None:
            return False
        now = self._clock()
        if now - self._last < MIN_GAP_S:
            return False
        path = self._path(name)
        if path is None:
            return False
        self._last = now
        try:
            self._player(path)
            return True
        except Exception:
            return False


SOUND_NAMES = ("chime", "zap", "pet", "doze", "wake", "idea", "giggle",
               "chatter", "achoo", "boom", "sniff", "purr", "yawn", "mrrp") + UI_SOUNDS
