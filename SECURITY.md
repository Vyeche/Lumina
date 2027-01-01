# Security Policy

Lumina is a local-only Krita plugin: it renders a sphere, reads the brush
color, and stores its own settings. It makes no network connections, runs
no services, and sends nothing anywhere — so its attack surface is small.
The realistic risks are a malicious settings file or a crafted input
crashing/freezing Krita, and those reports are welcome.

## Supported Versions

| Version | Supported             |
| ------- | --------------------- |
| 2.10.x  | :white_check_mark:    |
| < 2.10  | :x: (please upgrade)  |

Only the latest release receives fixes. If you are on an older version,
reproduce the issue on the latest release first.

## Reporting a Vulnerability

Report it privately through GitHub's private vulnerability reporting:
<https://github.com/Vyeche/Lumina/security/advisories/new>. Only the
maintainer sees the report until a fix is out.

Please don't open a public issue, pull request or discussion for a
vulnerability.

**What to include:** your Lumina and Krita versions, your OS and install
type (a Flatpak matters), the steps to reproduce, and the log (Settings →
**Logs...** → **Copy for a GitHub issue**).

## How disclosure works

1. We acknowledge your report within 7 days.
2. Within 14 days we confirm the issue (or explain why it isn't one) and
   agree a plan with you.
3. We aim to release a fix within 90 days of the report.
4. Then we publish a GitHub Security Advisory, with a CVE when one applies,
   crediting you unless you'd rather not be named.

Until the advisory is out, the disclosure is coordinated: please keep the
details private, and we will too.

## What already guards the code

- **CodeQL** code scanning on every pull request.
- **OpenSSF Scorecard**, weekly and on every push to main.
- **Dependabot security updates**, plus Renovate for the pinned actions.
- **Secret scanning with push protection.**
- **The checks workflow** (`.github/workflows/checks.yml`): actionlint;
  a hygiene lane (no secrets, internal files or big files, and
  `tools/checks/odd_things.py`: hidden characters, symlinks, stray binaries,
  run permissions, the plugin's imports, actions pinned to a commit); the
  plugin's test suite; and **HOL Guard**'s repository scan and attestation
  on main.
- **The Tripwire**: an outside pull request that changes the files guarding
  these checks waits for a maintainer's look.

## Out of scope

Krita itself (report those to the Krita project), and anything that needs
the attacker to already run code on your machine. At that point a plugin is
the least of your problems.
