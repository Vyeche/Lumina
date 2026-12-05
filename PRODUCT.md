# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Digital painters and illustrators working in Krita 5.x (flatpak) — both flat/cel-shaded illustrators and smooth/rendered-shading painters equally. Situation: mid-painting lighting study. Job: answer "what does this surface look like under this light" for a chosen shadow/base/light set, then sample resulting highlight, midtone, and shadow values directly into the Krita brush (foreground color).

## Product Purpose

Lumina (Krita docker) provides an interactive lighting-study sphere shaded from three user-controlled colors — shadow, base, and light — so artists can read how key light, ambient bounce, and local color interact, then drag across the sphere to sample live values into the brush. Success means the artist finds a correct lit/shaded color faster and with more confidence than with built-in pickers, for both banded (cel) and smooth falloff workflows.

## Positioning

An interactive Phong lighting-study sphere with three linked shadow/base/light targets and six fully-defining lighting presets (Artistic, Real, Nocturne, Gloss, Matte, Neon), rendered by a dependency-free pure-Python engine (`color_engine.py` imports only `math` + `typing`, no numpy, no third-party packages). A neighboring picker could not truthfully copy the three-target study workflow plus the fully self-contained engine without matching this implementation.

## Operating Context

Host is a desktop Krita docker (Settings → Dockers → Lumina), not a website — `web` above is only the Impeccable schema placeholder; true host is Krita 5.x desktop (PyQt5, Python 3.13 via flatpak). Workflow: pick a target (glyph or swatch) → adjust Hue/Saturation/Light → drag on sphere to sample into Krita foreground; gear panel holds light direction, render quality, sampler toggle, and Save settings. Settings persist across Krita sessions and are restored on open. Environments: Krita flatpak on Linux (tested); pure engine unit-testable on any machine with bare Python.

## Capabilities and Constraints

Confirmed functionality: Phong shading (ambient, diffuse, specular, Fresnel rim, mixer mode, glow/contrast/saturation/mixer post); three linked targets each with swatch + glyph; six presets that fully define the look; direct drag sampling with live Krita foreground updates (sphere unchanged by picking); headless color sampler ring following pointer; adjustable light direction and render quality; settings persistence.

Technical constraints: Krita 5.x only (not Krita 6/Qt6 — PyQt5 plugin will not load there); PyQt5 only via Krita bundle; `color_engine.py` must stay free of Qt/Krita/non-stdlib imports; no numpy or third-party deps — keep import surface minimal per README; single-threaded synchronous rendering.

Terminology: target (shadow/base/light), glyph, swatch, Light (base-target-only slider), preset, sampler ring.

Explicitly undecided: Krita 6/PyQt6 port timing; any additional platform support.

## Brand Commitments

Name: Lumina (repository history as LightingSphere). Free and MIT licensed, stays MIT. Plugin itself contains no AI and makes no network calls. Voice: practical, artist-directed; provenance disclosed as AI-assisted implementation directed and reviewed by a human. No binding visual identity beyond existing docker UI.

## Evidence on Hand

Real content: `README.md` (features, install, usage, shading formula); `src/Lumina/MANUAL.md` (user-facing manual shown in Krita Help); `documentation/GettingStarted.md`, `documentation/ARCHITECTURE.md`, `documentation/KritaFlatpak.md`, `documentation/TestingGuide.md`, `documentation/Bugs.md`, `documentation/CommonIssues.md`; feature image `images/Lumina_feature.png` (flat sunset beach + derived palette strip + shaded sphere panel). Absences future work must not fabricate: no testimonials, customers, benchmarks, pricing, or deployment claims beyond the above.

## Product Principles

1. Study first, pick second — the sphere teaches light interaction; sampling is the payoff.
2. One engine, zero baggage — purity and testability of the shading core outrank clever dependencies.
3. Presets tell the whole truth — switching looks never leaks the previous setup.
4. Serve both banding and blending — cel and rendered workflows are first-class, never a mode split.
5. Live in Krita's hand — immediate foreground updates, persistence, and no surprises outside the docker.
