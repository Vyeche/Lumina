#!/usr/bin/env python3
"""Odd things a pull request shouldn't slip in (adapted from Terminal Launcher's
scripts/check.sh). Reads what git has staged, not the working copy, so a file
that differs on disk can't hide anything.

    python3 tools/checks/odd_things.py        (from anywhere in the repository)

Each check prints "ok" or "FAIL" with the files and the fix; the exit code is
the number of failed checks. Outside a git checkout it skips and exits 0.
"""
import ast
import re
import shlex
import subprocess
import sys
from pathlib import Path

repo = Path(__file__).resolve().parents[2]
if subprocess.run(["git", "-C", str(repo), "rev-parse", "--git-dir"],
                  capture_output=True).returncode != 0:
    print("odd things: not a git checkout, skipped")
    sys.exit(0)

print("Odd things (a pull request shouldn't slip these in)")
files, blob = [], {}  # [(mode, path)], path -> staged sha
for entry in subprocess.run(["git", "-C", str(repo), "ls-files", "-s", "-z"],
                            capture_output=True).stdout.split(b"\0"):
    if entry:
        meta, path = entry.decode("utf-8", "surrogateescape").split("\t", 1)
        mode, sha = meta.split()[:2]
        files.append((mode, path))
        blob[path] = sha

fails = 0


def report(name, hits, fix):
    global fails
    if not hits:
        print(f"  ok    {name}")
        return
    fails += 1
    print(f"  FAIL  {name} ({fix}):")
    for h in hits[:20]:
        print(f"          {h}")


_cache = {}


def data(path):
    if path not in _cache:
        r = subprocess.run(["git", "-C", str(repo), "cat-file", "blob", blob.get(path, "")],
                           capture_output=True)
        _cache[path] = r.stdout if r.returncode == 0 else b""
    return _cache[path]


def is_binary(b):
    return b"\0" in b[:8192]


# Invisible and right-to-left control characters can make code read
# differently than it runs.
hidden = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff]")
hits = []
for mode, f in files:
    b = data(f)
    if mode == "120000" or is_binary(b):
        continue
    for n, line in enumerate(b.decode("utf-8", "replace").splitlines(), 1):
        m = hidden.search(line)
        if m:
            hits.append(f"{f}:{n}: U+{ord(m.group()):04X}")
report("no invisible or right-to-left control characters", hits,
       "delete them; type the text plainly")
report("no symlinks", [f for mode, f in files if mode == "120000"],
       "commit the real file instead")

# Pictures, clips and the feature painting under images/ are the only binary
# files, nothing is huge, and only scripts are executable.
pictures = re.compile(r"^images/[^/]+\.(png|gif|jpe?g|webp|mp4|kra)$")
report("binary files are only pictures and clips in images/",
       [f for mode, f in files
        if mode != "120000" and is_binary(data(f)) and not pictures.match(f)],
       "keep other binaries out of the repo")
report("no file over 2 MB",
       [f"{f} ({len(data(f)) // 1024} KB)" for mode, f in files
        if mode != "120000" and len(data(f)) > 2 * 1024 * 1024],
       "shrink it or leave it out")
noexec = [f for mode, f in files if mode == "100644" and data(f).startswith(b"#!")]
report("scripts (#!) keep their run permission", noexec,
       "git update-index --chmod=+x " + " ".join(shlex.quote(f) for f in noexec))
exec_other = [f for mode, f in files if mode == "100755" and not data(f).startswith(b"#!")]
report("only scripts (#!) are executable", exec_other,
       "git update-index --chmod=-x " + " ".join(shlex.quote(f) for f in exec_other))

# The plugin runs inside Krita on the standard library, PyQt5 and Krita's own
# module, and never goes online.
online = {"urllib", "http", "socket", "socketserver", "ssl", "ftplib", "smtplib", "poplib",
          "imaplib", "nntplib", "telnetlib", "xmlrpc", "webbrowser", "asyncio", "requests",
          "httpx", "aiohttp", "urllib3"}
# The plugin's own modules count too: a few import a sibling by bare name as a
# fallback for running outside the package.
own = {Path(f).stem for mode, f in files if re.match(r"^src/Lumina/[^/]+\.py$", f)}
allowed = (set(sys.stdlib_module_names) | {"PyQt5", "krita", "sip"} | own) - online
hits = []
for mode, f in files:
    if not re.match(r"^src/Lumina/[^/]+\.py$", f) or Path(f).name.startswith(("test_", "conftest")):
        continue
    try:
        tree = ast.parse(data(f).decode("utf-8", "replace"))
    except SyntaxError as exc:
        hits.append(f"{f}: does not parse ({exc.msg}, line {exc.lineno})")
        continue
    for node in ast.walk(tree):
        names = ([a.name for a in node.names] if isinstance(node, ast.Import)
                 else [node.module or ""] if isinstance(node, ast.ImportFrom) and not node.level
                 else [])
        hits += [f"{f}:{node.lineno}: import {n}" for n in names if n.split(".")[0] not in allowed]
        if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) \
                in ("__import__", "import_module"):
            hits.append(f"{f}:{node.lineno}: a dynamic import")
report("the plugin imports only the standard library, PyQt5 and Krita, nothing that goes online",
       hits, "no new dependencies; the plugin never goes online")

# Shell scripts stay per user: no sudo, nothing piped from the internet into
# a shell, no system folders.
bad = [(re.compile(r"(^\s*|[;&|(`]\s*|\$\(\s*)sudo\s"), "sudo"),
       (re.compile(r"\b(curl|wget)\b[^#\n]*\|\s*(sudo\s+)?(ba|z|da)?sh\b"), "a download piped into a shell"),
       (re.compile(r"(>>?\s*|\b(cp|mv|install|tee|ln|rm|mkdir|touch|chmod|chown)\b[^#\n]*\s+)[\"']?/(etc|usr|opt|var|boot)/"),
        "a system folder")]
hits = []
for mode, f in files:
    if f.endswith(".sh"):
        for n, line in enumerate(data(f).decode("utf-8", "replace").splitlines(), 1):
            if line.lstrip().startswith("#"):
                continue
            hits += [f"{f}:{n}: {what}" for rx, what in bad if rx.search(line)]
report("shell scripts stay per user (no sudo, no download piped into a shell, no system folders)",
       hits, "keep everything under the user's own folders")

# Workflows: every action pinned to a full commit, and pull_request_target
# only in the tripwire and the welcome bot, which never check out a pull
# request's code (the welcome bot needs it to comment on forks' pull requests).
PRT_ALLOWED = {".github/workflows/tripwire.yml", ".github/workflows/welcome.yml"}
hits = []
for mode, f in files:
    if re.match(r"^\.(github|gitea)/workflows/.+\.ya?ml$", f):
        text = data(f).decode("utf-8", "replace")
        for n, line in enumerate(text.splitlines(), 1):
            m = re.match(r"^\s*(?:-\s+)?['\"]?uses['\"]?\s*:\s*['\"]?([^'\"\s#]+)", line)
            if m and not m.group(1).startswith("./") and not re.search(r"@[0-9a-f]{40}$", m.group(1)):
                hits.append(f"{f}:{n}: {m.group(1)} isn't pinned to a full commit SHA")
        code = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#"))
        if "pull_request_target" in code and (f not in PRT_ALLOWED or "actions/checkout" in code):
            hits.append(f"{f}: pull_request_target (only tripwire.yml and welcome.yml may use it, without a checkout)")
report("workflows pin every action and keep pull request code away from secrets", hits,
       "pin actions to a commit SHA; use pull_request")
sys.exit(fails)
