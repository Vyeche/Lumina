# Contributing to Lumina

Thanks for stopping by. Lumina is a Krita plugin (Python + PyQt5): an
interactive 3D color sphere used as a lighting reference while painting.

## Setup

No build step and no third-party dependencies — just Python 3 and PyQt5
(for the widget tests; the logic and engine suites are stdlib-only).

```bash
git clone https://github.com/Vyeche/Lumina.git
cd Lumina
python3 -m pytest src/Lumina/ -q
```

Every test should pass: the stdlib suite (parser, engine, calibration)
plus the offscreen-Qt suite (readouts, sliders, docker state machine). The
Qt tests run offscreen by default; `LUMINA_TEST_DISPLAY=1` shows them.

## Trying changes in Krita (flatpak)

Automated tests don't cover running inside Krita. To test there:

1. Copy `src/Lumina/*` to
   `~/.var/app/org.kde.krita/data/krita/pykrita/Lumina/`
2. Delete `__pycache__` in that directory.
3. **Fully restart Krita** (it caches the plugin list; reloading is not enough).

Runtime diagnostics land in `lumina_log.txt` next to the plugin —
useful, but never commit it. Only errors are written until you tick **Log what
I use** under Settings → **Logs...**; tick it while developing. It keeps itself under 2 MB by dropping its
oldest lines.

## Conventions

- **Keep pure logic importable without Qt.** Parsing (`typed_entry.py`),
  the engine (`color_engine.py`), and calibration stay stdlib-only with
  stdlib tests. Qt lives in the docker, widget, and control layers.
- **`typed_entry.py` is ASCII-only.** The degree mark must stay escaped
  (`"\u00b0"`); some toolchains truncate the file otherwise.
- **Every fix ships with a regression test.** Offscreen Qt is fine
  (`QT_QPA_PLATFORM=offscreen`); see `test_ui_defaults.py` for the pattern.
- **Log through the `Lumina` logger** (`logging.getLogger("Lumina")`),
  which owns the file handler. Never call `logging.basicConfig` — it is a
  no-op under flatpak and silently eats the log.
- **`MANUAL.md` and `MANUAL.html` are edited together.** There is no
  generator; keep both copies in sync.
- **Release zips** contain `Lumina/` + `Lumina.desktop` from `src/`,
  excluding logs and caches (see the `v2.4.0`/`v2.5.0` assets for the layout).

## Adding a lighting preset

A preset is one entry in `_PRESETS` in `src/Lumina/sphere_docker.py`; the
panel builds its button, caption and tooltip from it and splits the presets
across the two columns beside the sphere. Keep the total at eight or fewer
(four a side) so the columns stay within the sphere's height.

1. **Find the look in Krita.** Tune Contrast in the main panel, then open
   **Advanced** at the bottom and tune Intensity, Ambient, Specular,
   Diffuse, Glow, Tone, Rim, Rim Tint, Sky, Ground and the mixer until a few
   different base colours all read well. Note the numbers the rows show:
   the table uses the same units. The highlight colour and `spec_max` have
   no slider; start from the preset you copy and adjust them in the table.
2. **Add the entry.** Copy an existing preset and change `key` (lower case,
   unique), `label` (one short word, it sits under the button), `tip`
   (`"Name: what it looks like"`), `accent` (an `Accent` colour from
   `color_controls.py`) and `glyph` (an existing icon: `sparkle`, `layers`,
   `moon`, `gloss`, `disc`, `bolt`, `sun`, `target`, `grid`; a new icon
   needs a `_draw_<name>` method in `ToolButton`). `values` holds the
   lighting only: `highlight` is an RGB triple from 0 to 1, and a preset
   never sets the Shade, Base or Light colours.
3. **Test it.** `python3 -m pytest src/Lumina/ -q` covers every preset
   (it applies, it stays lit through colour changes, its button shows up).
   If your look has a clear character (darker, glossier, more saturated),
   add an assertion for it to `test_presets_look_like_their_names` in
   `test_ui_defaults.py`.
4. **Document it.** Add it to the preset lists in `README.md`,
   `documentation/GettingStarted.md` and `src/Lumina/MANUAL.md` +
   `MANUAL.html`.
5. **Show it.** Put a screenshot of the sphere with your preset lit (on a
   base colour or two) in the pull request.

## Adding a helper or an accessory

Helpers are drawn in code, no image files needed.

- **A new helper** is a `Skin` subclass in `src/Lumina/mascot_skins.py`:
  set `key`, `name`, `blurb`, `flies` (False walks and pounces), `gender`,
  and the anchors accessories sit on (`head_top`, `head_w`, `eye_y`,
  `eye_dx`, `neck_y`); then write `draw(p, pose)` and `register()` it. The
  module docstring explains the drawing space and every `Pose` field. It
  appears in **Settings → Helper** by itself. Keep it cute and soft.
- **A new accessory** is one function in `src/Lumina/mascot_props.py`,
  placed by the skin's anchors, added with `register("key", "Name", draw)`.
- **Test it.** `python3 -m pytest src/Lumina/test_mascot.py -q` checks that
  every helper draws every pose inside its frame and that every accessory
  fits every helper. Put a screenshot in the pull request.

## Pull requests

Run `python3 tools/checks/odd_things.py` before pushing (CI does too); an outside pull request that changes the checks themselves waits for a maintainer's `gauntlet-ok` label (the Tripwire), given again after any new push.

Small, focused PRs against `main`, with tests for behavior changes and a
note in the PR description about how it was verified (suite + in-Krita if
it touches the UI). Issues are equally welcome — a screenshot plus the
relevant `lumina_log.txt` lines is the fastest way to a fix.

Issues and pull requests start in plain words and get more technical
further down, so anyone can tell what is being fixed or added. The
templates set this out; if you write the body yourself (with `gh`, `tea`
or the API, as AI agents and bots do), follow the same order:

1. **In plain words**: one or two sentences anyone could follow, with no
   code names, file names or abbreviations. What changes for someone using
   Lumina, or what goes wrong today.
2. **Type**: one of Bug fix, New feature, Improvement, Docs, Maintenance
   (dependencies, CI, tooling) or Security.
3. **Who notices**: people painting with Lumina, contributors, or nobody
   (internal only).
4. **Why**: the problem or need, in everyday terms.
5. **What changed** (pull request), **What you'd like** (feature) or
   **Steps to see it** (bug): a short list.
6. **How it was checked**: tests, a check in Krita, screenshots.
7. **Technical details**: files, functions, logs, links, issue numbers.
   Jargon belongs here, and only here.

Titles say the outcome in plain words. Keep the Conventional Commits
prefix, but make the words after it plain: "fix: the helper no longer
freezes when Krita is minimised", not "fix(helper): debounce QTimer in
_on_state".

Contributors are credited in the README's Contributors section. A maintainer
adds you by commenting `@all-contributors please add @name for code, doc` on
your pull request or issue.
