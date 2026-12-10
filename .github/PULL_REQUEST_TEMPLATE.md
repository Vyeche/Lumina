<!--
Title: say the outcome in plain words after the usual prefix, for example
"fix: the helper no longer freezes when Krita is minimised", not
"fix(helper): debounce QTimer in _on_state".
Fill this in from the top. Keep the first parts in everyday words, with no
code names, file names or abbreviations. Technical details go at the bottom.
-->

## In plain words

<!-- One or two sentences anyone could follow: what changes for someone
using Lumina, or what went wrong before? -->

## Type

<!-- Keep one. -->
- Bug fix
- New feature
- Improvement
- Docs
- Maintenance (dependencies, CI, tooling)
- Security

## Who notices

<!-- Pick one: people painting with Lumina · contributors · nobody (internal only) -->

## Why

<!-- The problem or need, in everyday terms. -->

## What changed

- 

## How it was checked

- [ ] `python3 -m pytest src/Lumina/ -q`: all tests pass
- [ ] `python3 tools/checks/odd_things.py` passes
- [ ] Tried in Krita (copy to `pykrita/Lumina/`, clear `__pycache__`, full restart)
- [ ] Screenshot attached (for anything you can see)
- [ ] N/A (docs, templates or media only)

## Technical details

<!-- Files, functions, logs, links. "Fixes #NN" if there is an issue.
Anything non-obvious for the reviewer: tradeoffs, alternatives, follow-ups. -->
