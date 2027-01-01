"""Shared logging setup: file logging that never locks the log file.

Windows locks open files, so a permanently-open ``FileHandler`` breaks
Krita's plugin importer: reinstalling deletes the old plugin directory and
``shutil.rmtree`` raises ``PermissionError: [WinError 32]`` on the held
``lumina_log.txt``. The handler here opens/appends/closes on every record,
so the file is never locked between writes. Slightly more per-write work,
but log volume is tens of lines per second at most.

The file is also kept small: past ``MAX_BYTES`` its oldest lines go and the
newest ``KEEP_BYTES`` stay, so it never grows without end.

What is written: errors, always; what the user does (colours picked, slider
values, timings) only once they switch it on under Settings > Logs. Folder
paths and picture names are taken out before anything is written. Nothing is
ever sent anywhere.
"""
import logging
import os
import re

_LOG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                         "lumina_log.txt")
_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"

MAX_BYTES = 2_000_000   # roughly 25,000 lines
KEEP_BYTES = 1_000_000

ACTIVITY_KEY = "log_activity"     # the switch, in Lumina's settings; off unless set

# A path starts at a drive, a slash, ~ or file:, never in the middle of a word
# ("KritaShape/KisToolBrush" is not one). Without quotes around it nobody can
# tell where a path or a picture's name ends, as both may hold spaces, commas
# and brackets, so the rest of the line goes with a path, and the words before
# a picture's name with it: better too much than half a name.
_ROOT = r"(?:file:/*|[A-Za-z]:[\\/]|~[\\/]|[\\/]{1,2})"
_TYPES = r"\.(?:kra|krz|ora|psd|png|jpe?g|webp|gif|tiff?|exr|svg|bmp)"
_IN_QUOTES = r"(?:\\(?P=q)|(?!(?P=q))[^\n])"        # \" inside "..." too
_QUOTED_PATH = re.compile(r"(?P<q>['\"])" + _ROOT + r"(?P<rest>" + _IN_QUOTES + r"+)(?P=q)")
_BARE_PATH = re.compile(r"(?<![\w/\\.<])" + _ROOT
                        + r"(?P<rest>[^\s'\"<>|:][^\n]*)")
_QUOTED_PICTURE = re.compile(r"(?P<q>['\"])" + _IN_QUOTES + r"{1,300}?" + _TYPES + r"(?P=q)",
                             re.IGNORECASE)
_BARE_PICTURE = re.compile(r"(?:^|(?<=[\"<>|:]))([^\S\n]*)[^\"<>|:\n]*" + _TYPES + r"\b",
                           re.IGNORECASE | re.MULTILINE)


def _short(match):
    """Code files keep their own name (a traceback needs it); the rest go."""
    name = re.split(r"[\\/]", match.group("rest"))[-1].strip()
    quote = match.groupdict().get("q") or ""
    return quote + (name if re.fullmatch(r"\w+\.py", name) else "<path>") + quote


def scrub(text):
    """``text`` without folder paths or picture names."""
    text = _QUOTED_PATH.sub(_short, text)
    text = _BARE_PATH.sub(_short, text)
    text = _QUOTED_PICTURE.sub(r"\g<q><file>\g<q>", text)
    return _BARE_PICTURE.sub(r"\1<file>", text)


class ScrubFormatter(logging.Formatter):
    def format(self, record):
        return scrub(super().format(record))


class ReopenFileHandler(logging.Handler):
    """Append one record at a time; the file is never held open."""

    def __init__(self, path, max_bytes=MAX_BYTES, keep_bytes=KEEP_BYTES):
        super().__init__()
        self.baseFilename = os.path.abspath(path)
        self._keep_bytes = keep_bytes
        self._trim_at = self._max_bytes = max_bytes
        self.about = ""            # versions, written above a session's first line

    def emit(self, record):
        try:
            with open(self.baseFilename, "a", encoding="utf-8") as f:
                if self.about:
                    f.write(self.about + "\n")
                    self.about = ""
                f.write(self.format(record) + "\n")
                size = f.tell()
        except Exception:  # pragma: no cover - disk/IO only
            self.handleError(record)
            return
        if size > self._trim_at:
            self._trim(size)

    def _trim(self, size):
        """Drop the oldest lines, keeping whole lines only."""
        try:
            with open(self.baseFilename, "rb") as f:
                f.seek(-self._keep_bytes, os.SEEK_END)
                f.readline()   # the cut lands mid-line: skip to the next one
                tail = f.read()
            with open(self.baseFilename, "wb") as f:
                f.write(tail)
            self._trim_at = self._max_bytes
        except OSError:
            # Locked or read-only: try again after more has been written, not
            # on every record, which would read a megabyte each time.
            self._trim_at = size + self._keep_bytes


def get_logger():
    """Return the ``Lumina`` logger, attaching the file handler once."""
    LOG = logging.getLogger("Lumina")
    if LOG.level == logging.NOTSET:
        LOG.setLevel(logging.WARNING)      # errors only, until set_activity(True)
    want = os.path.abspath(_LOG_PATH)
    for h in LOG.handlers:
        if isinstance(h, ReopenFileHandler) and \
                os.path.abspath(getattr(h, "baseFilename", "") or "") == want:
            break
    else:
        handler = ReopenFileHandler(_LOG_PATH)
        handler.setLevel(logging.DEBUG)
        handler.setFormatter(ScrubFormatter(_FORMAT))
        LOG.addHandler(handler)
    return LOG


def set_activity(on):
    """Log what the user does too (Settings > Logs), or errors alone."""
    LOG.setLevel(logging.DEBUG if on else logging.WARNING)


def activity():
    return LOG.level <= logging.INFO


def set_about(text):
    for h in LOG.handlers:
        if isinstance(h, ReopenFileHandler):
            h.about = scrub(text)


def log_folder():
    return os.path.dirname(_LOG_PATH)


SHARE_CHARS = 50_000       # a GitHub issue holds 65,536


def share_text():
    """The newest part of the log as it may be shared, or "" with nothing in it.

    Cleaned again, since an older Lumina wrote paths. With the switch off,
    lines about what the user did (also an older Lumina's) are left out.
    """
    try:
        with open(_LOG_PATH, "rb") as f:
            size = f.seek(0, os.SEEK_END)
            f.seek(max(0, size - 4 * SHARE_CHARS))
            if size > 4 * SHARE_CHARS:
                f.readline()
            text = f.read().decode("utf-8", "replace")
    except OSError:
        return ""
    text = text.replace("\r\n", "\n")
    if not activity():
        text = re.sub(r"(?m)^\d{4}-\d\d-\d\d \S+ (?:INFO|DEBUG) .*\n?", "", text)
    text = scrub(text).strip()
    if len(text) > SHARE_CHARS:
        text = text[-SHARE_CHARS:].split("\n", 1)[-1]
    return text


def delete_logs():
    """True once no log is left. The next error starts a new one."""
    try:
        os.remove(_LOG_PATH)
    except FileNotFoundError:
        pass
    except OSError:
        return False
    return True


try:
    LOG = get_logger()
except Exception as exc:  # pragma: no cover - logging must never break the plugin
    print(f"Lumina: logging setup failed - {exc}")
    LOG = logging.getLogger("Lumina")
