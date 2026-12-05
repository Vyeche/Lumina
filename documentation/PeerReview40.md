<!-- AGENT INSTRUCTION: DO NOT SYNC TO GITHUB. Private mirror only (TrueNAS).
     This peer-review decision record stays on the private remote. The public
     half of this work is the sphere rename only. -->
# Peer review follow-up post-2.6.0 (issue #40)

Follow-up to #39 (closed, verified). This document locks in the six
decisions from the review handoff and records what the code actually does
today, so future work does not tune defaults to compensate for uncertain
reference data or an unresolved rendering artifact.

Scope of this document: decisions and verification only. No behavior or
default changes are made here. Current defaults are held.

Terminology: the word `sphere` is used everywhere (issue #41). Code
identifiers were renamed mechanically (`SPHERE_SIZE`, `_rebuild_sphere`,
`_sphere_render_size`, …); `documentation/Bugs.md` keeps its original
historical entries.

## 1. Release-final freeze: shrink first, thread second, skip only on exact cache hit

Decision: (b) first, with one limited use of (c).

- The drag-release full render blocks the UI thread (~140–170 ms measured;
  `RENDER_DONE reason=slider_release size=200` in `src/Lumina/sphere_docker.py`
  around `_rebuild_sphere_now`). This affects every slider that requests a
  full-quality final, not just rim.
- Order: (1) reduce full-render cost via §3; (2) if still noticeable, move the
  final render off the UI thread — keep image creation and widget updates on
  the GUI thread with a latest-wins result so a stale render cannot overwrite a
  newer setting; (3) skip the final only when a valid full-quality result for
  the exact current settings already exists.
- Do NOT skip the final merely because the release value equals the last
  preview value: a 96 px preview with smoothing suspended
  (`DRAG_RENDER = 96`, `sphere_docker.py:89`; drag suspends blur in
  `_on_slider_drag_begin`) is not equivalent to a 200 px full-quality result
  (`SPHERE_RENDER = 200`, `sphere_docker.py:84`).

Current render path (verified):

- Sizes: `SPHERE_SIZE = 200`, `SPHERE_RENDER = 200`, `DRAG_RENDER = 96`,
  `DRAG_THROTTLE_MS = 30.0` (`sphere_docker.py:83-90`). Quality options
  Low/Med/High = 128/200/288 (`color_controls.py:459`); 128 is a quality
  option, not the drag preview.
- Drag end restores smoothing and schedules one coalesced rebuild
  (`_on_slider_drag_end` → `_rebuild_sphere(reason="slider_release")`,
  `sphere_docker.py:2970-3009`); `_rebuild_sphere_now` renders synchronously
  on the calling (UI) thread and logs `RENDER_DONE` with reason/size/ms
  (`sphere_docker.py:3069-3098`). No `QThread`/worker exists in
  `sphere_docker.py` / `color_engine.py`.
- Historical note: `documentation/Bugs.md` entries from 2026-09-29 describe a
  128 px drag preview and per-update costs 15.6 ms @128 / 35.6 ms @200 /
  76.0 ms @288. The current drag preview is 96 px; the Bugs.md numbers are
  history, not current claims.

Open questions for the implementation step:

1. What exactly keys "the exact current settings" for the limited skip —
   every engine parameter plus size, smoothing, and geometry? How is the
   cache invalidated, and what is its memory budget at 200 px?
2. Which stage moves off-thread given `QImage`/widget updates must stay on
   the GUI thread — engine `render()` only? What carries latest-wins
   (sequence number on `_pending_reason`)?

## 2. Derivation: provenance first, then fit

Decision: label every reference value as target swatch, rendered pixel, or
unconfirmed before fitting. Keep green-white and blue-deep values out of
target-fitting until provenance is confirmed.

- The magenta-zone derivation is hue-conditioned, not global
  (`MAGENTA_ZONE_CENTER`, `_magenta_weight` cosine-squared falloff,
  `sphere_docker.py:247-268,1481-1497`). Purple reference triple
  `#743356 → #2b0850 / #c25f42` is covered by
  `test_magenta_zone_hits_reference_triple` (`test_ui_defaults.py:597-619`).
  That test is a regression anchor; it does not prove the magenta-zone
  formula generalizes.
- What exists today: the purple triple above; synthetic primaries in
  `test_derivation_zone_leaves_primaries_sane` (`#d93636`, `#36d936`,
  `#3636d9`, gray `140,140,140`, `test_ui_defaults.py:623-685`); Q9 swatches
  red/green/blue at equal sat/value + neutral gray (`tools/tuning_gate.py:35-41`);
  fit-vs-generalization harness `tools/calibrate_derivation.py` (purple fit,
  red/green/blue/gray generalization with suspicion flags).
- What does NOT exist today: provenance labels (no `provenance` field
  anywhere in `src/` or `tools/`), and no green-white / blue-deep reference
  values were found in the tree. Do not fit them as targets until their
  source is confirmed.
- If the four triples are confirmed target swatches: test circular anchor
  interpolation with independent shadow and highlight transforms, plus
  orange, yellow, cyan, and neutral-gray validation cases so the model is not
  memorizing four anchors. If they are rendered-image samples: compare
  rendered outputs instead and calibrate the pipeline as a whole.

Open questions:

1. Where are the green-white and blue-deep values sourced? File, tool, and
   scene for each reference hex?
2. What is the anchor-interpolation spec — anchor count (4 hues + gray?),
   exact cosine-blend formula on the hue circle, and are shadow/highlight
   transforms linear in HSV? What are the pass thresholds for the four new
   validation hues?

## 3. Render-cost pass: benchmark, do not assume

Decision: benchmark radius 1 vs 2 and LUT vs byte-buffer approaches at
200 px with identical scene settings; report median and maximum over
repeated renders and compare the final image against baseline as well as
timing it.

Current code reality (verified):

- Smoothing: `_soften_linear` is separable 2-pass, radius clamped to 0–2
  (`color_engine.py:1301-1372`); radius 1 = 3-tap kernel, radius 2 = 5-tap
  kernel. `smooth` defaults to 2.0 (`color_engine.py:132`). Expect less work
  at radius 1, but no 4× speedup is implied — measure both and keep radius 2
  only if its visual difference is worthwhile.
- sRGB: a 4096-entry linear→sRGB LUT already exists and is built once
  (`SRGB_LUT_SIZE`, `_srgb_lut`, `color_engine.py:77-80,262-271`); per-pixel
  `pow()` runs only at LUT build time. The output loop is float→LUT-index→
  byte (`color_engine.py:1277-1291`). There is no `bytes.translate()` in the
  tree. Translating a byte buffer happens in C, but converting float data
  into that buffer still costs work — the direct experiment is a precomputed
  LUT indexed through a quantized linear value, profiled against the current
  loop.
- The `~41 ms smooth / ~50–70 ms sRGB / ~15 ms material` breakdown was not
  found verbatim in the tree. Per-stage timing exists via `_record_timing`
  (`color_engine.py:1271-1275`, `1118-1119`); rerun and quote the measured
  table before optimizing material computation (smallest share).

Benchmark protocol (locked): 200 px, identical scene, repeated renders,
median + max, image diff vs baseline alongside timing.

## 4. Presets and light types: regression gate for any shared-default or derivation change

Decision: after any such change, rerender all six presets and Point/Spot/Area
against their own canonical references (not Sun targets). Keep purple
exactness, gray neutrality, and smooth hue transitions as separate criteria.

- Six presets and their values (`sphere_docker.py:181-224`): Artistic, Real,
  Nocturne, Gloss, Matte, Neon — each sets highlight/ambient/intensity/
  contrast/specular/diffuse/glow/tone/mixer/spec-max/rim/rim-mix/sky/ground.
- Light types (`color_engine.py:31,671-756`; UI tips
  `sphere_docker.py:826-842`): Point (nearby + falloff), Sun (distant
  parallel, no falloff, the default), Spot (cone + soft edge), Area (broad
  panel, soft wrap). A different light type is supposed to change falloff
  and spatial distribution — the gate must catch unintended changes, not
  demand identical images.
- Scope correction: the Q9 gate (`tools/tuning_gate.py`) is Sun-only over
  four swatches with five metrics (terminator, shadow luma, highlight
  diameter, range, crease). It does not cover presets or Point/Spot/Area.
  The release gate is therefore Q9 **plus** preset rerenders **plus**
  per-light-type canonical rerenders (`tools/render_lumina_reference.py`
  renders all four types today but asserts nothing — canonical expectations
  still need to be defined).

Baseline measured on this branch (for A/B diffs):

```text
swatch     terminator  shadow_luma highlight_dia    range   crease
red              84.0       0.1144          80.1   0.5574  0.00478
green            51.0       0.1287          94.8   0.5915  0.00616
blue             84.0       0.1104          76.5   0.5469  0.00589
gray             64.0       0.1211          86.8   0.5847  0.00673
```

(`python3 tools/tuning_gate.py`; suite: `pytest src/Lumina/` 68 passed.)

Open questions:

1. What are the canonical Point/Spot/Area setups (angle, intensity, colors,
   size) and their pass criteria — exact pixels or metric thresholds?
2. What are the numeric gates for purple exactness, gray neutrality, and hue
   smoothness (currently only `test_magenta_zone_hits_reference_triple`
   tolerances ±3/±4/±2 and the Q9 "better when" rule in
   `tools/tuning_gate.py:18-21`)?

## 5. Schema v6: hybrid migration, customized values preserved

Decision: hybrid — define immutable v5 defaults for every rebalanced
setting, compare saved values with a float tolerance, migrate only values
still equal to the old defaults, preserve customized values. One-time,
idempotent. Test upgraded settings and fresh installs.

Current reality: `SETTINGS_VERSION = 5` (`sphere_docker.py:114`); no v6
exists anywhere. The v5 load path (`sphere_docker.py:2642-2684`) already
follows this pattern for rim/tint/sky/ground baselines, and the immutable
pattern exists (`RIM_LIGHT_DEFAULT`, `SPEC_MAX_DEFAULT` with
`getattr(..., DEFAULT)` fallbacks). No float tolerance exists today (no
`isclose`/approx; only exact `int(round(x*100))` and test pixel tolerances).

Open questions:

1. Which settings rebalance in v6 — only rim/tint/sky/ground/ambient, or
   also preset contents?
2. What tolerance (UI stores ints 0–100, engine holds floats), and where does
   the immutable v5 table live (one central table vs scattered constants)?

Note: a user who deliberately chose exactly the old default will migrate;
document that case rather than resetting every user.

## 6. Rim, sky, ground, ambient: held — measure before raising energy

Decision: hold. Measure comparable regions in reference and Lumina renders
before changing anything.

```text
| Control       | Held default (verified)                  |
|---------------|------------------------------------------|
| Rim strength  | 0.14 (`RIM_LIGHT_DEFAULT`, `color_engine.py:85`) |
| Rim tint      | 0.60 (`RIM_SKY_MIX`, `color_engine.py:88`)       |
| Sky bounce    | 0.05 (`SKY_BOUNCE`, `color_engine.py:91`)        |
| Ground bounce | 0.02 (`GROUND_BOUNCE`, `color_engine.py:92`)     |
| Ambient       | 0.10 (`self.ambient`, `color_engine.py:110`)     |
```

UI rows mirror these (`Ambient 10`, `Rim 14`, `Rim Tint 60`, `Sky 5`,
`Ground 2`; `sphere_docker.py:1129-1151,3315-3334`); reset and pre-v5 load
restore the same values (`sphere_docker.py:2675-2684,2774-2817`).

Measurement rules (locked): for sky-vs-ground, use upper/lower samples with
matched direct-light contribution — mirrored pixels do not automatically
share equal N·L for every light direction, so prefer a controlled Sun setup
with no light-vector component along the mirrored axis. Record rim color and
brightness relative to body and highlight, and the upper/lower difference
independently, to separate "ambient too low" from "hemispheric tint wrong"
from "separation comes from the rim".

Open questions:

1. Exact controlled Sun setup (azimuth/elevation) and pixel regions?
2. Measurement tool and output format — `tools/calibration_grid.py`,
   `tools/render_lumina_reference.py`, or a new script?

## Execution order (locked)

1. Render-cost benchmark and optimization (§3), then threading only if needed (§1).
2. Reference-color provenance labeling (§2), then anchor-interpolation validation.
3. Environmental measurement (§6) before any default rebalance.
4. Preset/light-type regression suite (§4) after those changes.
5. Schema v6 migration (§5) as part of the release.

## Addendum: answers received (2026-10-09)

The eight open questions above were answered. Figures from the earlier
discussion are provisional (no benchmark artifact in-tree); stage timings
and benchmark JSON/CSV must be captured in the repo before optimizing.
Engineering work (cache, profiling) can proceed now; anchor fitting and
default rebalancing stay gated on traceable reference data.

1. Exact-cache skip: one-entry cache of the most recent full-quality render
   (160 KB at 200×200 BGRA, no nested pixel lists/masks in the output
   cache). Key = algorithm version + base color + dimensions + full render
   settings signature (every output-affecting setting: light type/geometry,
   az/el, intensity, shadow/base/highlight/env colors, ambient/sky/ground/
   rim, specular, contrast/brightness/saturation, glow, grain, mixer,
   smoothing incl. blur params) + geometry signature (dims + algorithm
   revision, explicit, no float rounding) + output format. Previews never
   populate it; a full render is skipped only on complete key match. Pass:
   same-key repeat reuses pixels, any output-affecting change misses, one
   test per parameter family.
2. Threading: profile/optimize first; background render only if the freeze
   persists. GIL caveat noted. Worker returns immutable pixels + key from a
   settings snapshot (never the live engine); GUI thread presents. Request
   sequence numbers separate from `_pending_reason`; one running + one
   replaceable pending request; stale results discarded.
3. Provenance: green-white/blue-deep stay unverified observations, never
   golden tests. Proposed fixture `tests/fixtures/
   color_calibration_anchors.json` with `id/status/kind/base_hex/shadow_hex/
   highlight_hex/source/...` — NOTE: no `tests/` dir exists in this repo
   layout (suites live in `src/Lumina/`); fixture path needs confirming
   (see residual questions). Rendered samples must record scene, image,
   profile, coordinates, method; `render_lumina_reference.py` = single-scene
   renders, `calibration_grid.py` = multi-color grids, using existing CLI
   interfaces only.
4. Anchors: no new hue-conditioned formula ships from four observations.
   Calibration minimum: 12 chromatic anchors every 30° + gray/neutral.
   Candidate interpolation: cyclic cosine easing
   `w(t) = (1−cos(πt))/2` over signed shortest-arc ΔH plus ΔS/ΔV offsets
   between adjacent anchors; grayscale handled separately. Provisional
   gates: verified anchors ΔE₀₀ ≤ 2.0, 1° sweep steps ΔE₀₀ ≤ 3.0 (incl. the
   359°/0° seam), gray channel spread ≤ 3/255 if neutral derivation is
   intended, magenta zone exactly zero outside its boundaries. NOTE: no
   ΔE₀₀/Lab code exists in-tree — implementation dependency (see residual
   questions). Full 0–359° sweeps at several S/V combos required.
5. Timings: earlier 41/50–70/15 ms figures are reported observations, not
   benchmarks. Protocol: stage timings (shading, smoothing, RGB conversion/
   quantization, packing, QImage create/copy), 30 warm trials at 200×200
   fixed settings (median/p95/max, cold run separate), verify the existing
   4096 LUT is on the hot path before duplicating it, radius-1 vs 2 as a
   visual-quality experiment (not behavior-preserving). Pixel-equality for
   perf-only changes, else documented tolerance (candidate: mean abs RGB
   error ≤ 1, p99 ≤ 3, alpha unchanged). Output: benchmark JSON/CSV with
   settings, repeats, distributions, image diffs.
6. Gate: Sun 287°/45°/1.0 stays the anchor; Point/Spot/Area get frozen
   fixtures at the same nominal direction with live-model constants
   (Point: `LIGHT_DISTANCE = 3.0`, flux-normalized; Spot: `SPOT_OUTER_DEG =
   35.0`, `SPOT_BLEND = 0.25`; Area: `AREA_SIZE = 2.0` — all verified in
   `color_engine.py`). Every preset × light type gets its own approved
   baseline; perf-only changes require exact pixels, shading changes use
   scalar targets + reviewed images. Derivation gates per §4 above.
7. Schema v6: deferred — no bump without an approved default change. When
   needed: explicit old/new list, immutable v5 table recovered from the
   shipped v5 tag/artifact (never reconstructed) in
   `src/Lumina/settings_migrations.py`, migration limited to changed
   settings, exact equality for int UI settings, `1e-6` abs tolerance for
   stored floats (per-setting tolerance if quantized). Documented
   limitation: old-default values are indistinguishable from explicit user
   choices.
8. Env measurement: neutral-gray Sun scene, paired 11×11 patches at
   n=(0,±0.35,√(1−0.35²)) with sky/ground individually suppressed; rim ring
   0.90 ≤ r ≤ 0.96 lit/shadow-split, antialiased pixels excluded, rim-on vs
   rim-off medians + ΔE₀₀. PNG + JSON sidecar per render; `tuning_gate.py`
   consumes records into pass/fail + metrics. ⚠️ CORRECTION NEEDED: the
   proposed sky/ground scene (az 287°, el 0°) does not isolate N·L under the
   engine's convention — light Y = cos(el)·sin(az)
   (`color_engine.py:612-618`), screen rows map to normal Y
   (`color_engine.py:519-538`), so y-mirrored pairs need sin(az) = 0
   (az 0°/180°). At az 287° the pair's N·L differs by ~0.67, swamping the
   sky/ground term. Sent back as residual question 1.

Revised immediate order: (1) one-entry exact cache, (2) reproducible stage
timings, both unblocked. Color interpolation, default changes, v6 stay
gated on evidence.

## Addendum 2: reference measurements (2026-10-09, live via KritaPilot)

Tester: `KritaPlugins/Lumina/images/Sphere UI and Color Rim Shadow
Highlight Ref Tester.kra` (1000×1000, 12 swatch layers). Each layer is a
reference-app screenshot (sphere top-left + UI chrome). Measured with a
stdlib PNG decoder + the §6 ring protocol.

### Provenance: RESOLVED — explicit target swatches

The UI swatch dots under each reference sphere match the layer-name hexes
(JPEG-shifted): purple `#733155`/`#280c4c`/`#b46349` (base #743356, shadow
#2b0850, light #c25f42), blue `#0101b2`/`#01002a`/`#9832ac`, green
`#07e107`/`#1a9182` (base 00e700, shadow 00a793; white ffffff dot too
unsaturated for the blob finder but named in the layer), red `#eb0106`/
`#900212`/`#fc8b70`. Green-white and blue-deep are confirmed intentional
targets, not rendered samples. The four triples can anchor fitting; eight
more anchors (orange/yellow/cyan/…) still needed for the 12-anchor minimum.

### Rim and body: CORRECTED after a measurement bug

The first rim pass measured the 0.90–0.96 ring **without excluding the card
background**, and the reference spheres have a hard silhouette: inside pixels
are the sphere, and within ~4 px of the edge alpha falls to 0 over the white
card. That band therefore read 220–240 for *every* reference — a background,
not a rim. An alpha ≥ 250 filter plus interior bands (≤ 0.82) gives the real
profile. Corrected numbers (luma medians):

| Sphere | center (0–0.1r) | mid (0.3–0.5r) | inner edge (0.72–0.82r) |
|---|---|---|---|
| purple base | 98 | 71 | 79 |
| blue base | 15 | 11 | 49 |
| green base | 166 | 164 | 162 |
| red base | 52 | 45 | 60 |

There is no bright rim in the reference at all: the inner edge is roughly
level with, or 10–40 luma above, the mid-sphere. Lumina's live panel
(base #0102b5, sampled from the screen capture, same bands) reads 123 /
108 / 58 — the mid-sphere is ~10× too bright for blue and ~2× for red,
while purple (98/90/64) and green (166/152/127) are close. So the earlier
"rim term caps 3× below reference" conclusion is **withdrawn**: it was the
card, not the rim. Defaults (rim 0.14) are not the blocker.

What remains, per base, is the **shadow-side/tint derivation**: a
headless sweep over rim/ambient/sky/contrast at the reference targets
gets purple and green within ~60 luma total error but cannot pull blue's
mid-sphere from ~90 down to 11 or red's from ~105 to 45 at any setting —
that gap is the derived shadow/highlight color, not a lighting slider.

### Reference slider positions (from captures)

Each capture shows the reference app's own bars. The active target is
whichever dot is ringed; bar 1 is that target's hue, bar 2 saturation, bar 3
value (two bars when the highlight target has no value bar). Knob fractions
(map 0–1 = 0–360° hue):

- blue base: hue 0.77 (277°), sat 0.22, val 0.77 → #0102b5-ish (base set
  to #0102b5, hue 239°, sat 99%, val 74% as Lumina shows)
- green base: hue 0.97 (349°?? — knob reads at the far end of a hue ramp
  whose left edge is not 0°; treat as uncertain), sat 0.86, val 0.93
- red base: hue 0.99, sat 0.50, val 0.54
- purple base: hue 0.97, sat 0.96, val 0.44
- black #242225 reference: hue 0.99, sat 0.50, val 0.54

So the reference app runs high saturation (~90–100%) and mid-to-low value
(44–74%), with hue near the top of its ramp for red/purple/black. Hue mapping
from knob fraction is unresolved (bar end = 0° or 360°?) — see questions.

### Addendum 3: ablations with N·L sector split (2026-10-09)

Radial bands mix lit and shadow, so the earlier numbers were re-taken with an
N·L split at az 287 / el 45, band 0.55–0.85r, alpha ≥ 250. Rim-on/rim-off
paired diff at 0.88–0.96r (lit sector) is only **+1.9 luma** for blue and
**+1.3** for purple at rim 0.14 — the rim term is nearly invisible at default,
so rim strength is not what separates the two renders.

Reference (lit / shadow, 0.55–0.85r): blue 108/5.3, purple 221/29.6,
green 216/68.5, red 136/20.7.

Lumina, ambient ablation (spec on, rim 0.14 unless noted):

| Scene | amb .10 sky .05 gr .02 | amb 0 sky 0 gr 0 |
|---|---|---|
| blue | 120.3 / 28.7 | 114.8 / **5.0** |
| red | 150.3 / 41.5 | 147.3 / **20.6** |
| green | 187.5 / 78.2 | 187.4 / 68.7 |

**Finding.** For blue and red the entire shadow-side excess is ambient +
sky/ground fill: with fill off, shadow lands on the reference (5.0 vs 5.3,
20.6 vs 20.7) while the lit side barely moves. Green matches almost exactly
at amb 0 (216/68.5 vs 187.4/68.7). This is the "same reading, same cause"
diagnosis: the reference attenuates the dark side far harder than Lumina's
flat ambient floor, and the flat floor is visible only on dark, saturated
bases. Specular off only moves the lit side (blue 120→83, purple 133→107).

Purple is the exception: lit 133 vs ref 221, and no fill/spec/mixer
combination closes it (spec_max 1.0 → 172, Additive → 141, contrast 1.3 →
no help). Purple's lit side may reflect a different reference light
direction rather than a model gap — the luminance centroid of each capture
sits at 16–72° across the six references, not a consistent 287/45, so the
reference app's light angle per capture is unknown.

Note the reference light direction is **not** established: centroid angles
per capture are blue 32°, purple 72°, green 63°, red 42°, orange 17°,
black 54°. They are not consistent with one fixed light, so lit/shadow
comparisons at az 287 are approximate.

### Addendum 4: reference app identified; light marker absent (2026-10-09)

The reference is **Infinite Painter's Lighting Orb** (docs.infinitestudio.art).
Per its docs the UI exposes Hue + Saturation for the active base/light/shadow
color, with a separate **Contrast** slider governing light/shadow brightness;
ambient and reflected light contribute to shadow color. There is no
rim-strength control and no published numeric light angles.

Practical consequence: a reference capture **cannot** isolate a rim term, and
the capture set carries no light-angle metadata.

**No light-source marker exists in any capture** — searched every reference
layer for a bright blob inside r < 0.75r: orange, blue, green, red and black
have none; purple has a single stray pixel at 0.75r (not a marker). So the
recommended marker-position method is unavailable, and hue-ramp direction
stays unverified (dropping that inference, per the answer).

**Purple lit side cannot be reached by light direction.** Full sweep
az 0–355° × el 10–75° at ambient 0, scored against ref lit 221 / shadow 29.6:

| az | el | lit | shadow |
|---|---|---|---|
| any | 60 | 120.2 | 33.8 |
| 287 (default) | 45 | 128.3 | 15.1 |

Lit plateaus at ~120 for every direction and every elevation tested, while
the shadow side varies with direction (15–34). So purple's 133-vs-221 lit gap
is **not** a light-direction mismatch: at matched fill the lit side tops out
near half the reference regardless of where the light points. The candidate
levers are Contrast (which the docs tie directly to light/shadow brightness)
and the mixer's shadow→base→light weighting, neither of which is recorded in
the captures.

Consequently the "capture one neutral-gray with Contrast + marker" step
cannot be executed from the existing file: there is no gray capture (the
closest is black #242225, neutral but very dark), no marker, and no Contrast
reading in any layer name. New captures must record: base/light/shadow hex,
Contrast value, light type, and the light marker position.

### Addendum 5: purple plateau localized — it is the light swatch, not the pipeline (2026-10-09)

Stage-by-stage probe of purple lit pixels (az 287 / el 45, ambient 0,
N·L ≥ 0.75, median of the sampled pixels), linear luminance:

| Stage | spec_max 0.24 | spec_max 1.0 |
|---|---|---|
| tonal mix (shadow→base→light) | 0.191 | 0.191 |
| + direct factor + ambient | 0.259 | 0.259 |
| + specular | 0.259 | 0.499 |
| + contrast | 0.259 | 0.499 |
| + saturation/brightness | 0.259 | 0.499 |
| + Reinhard | 0.195 | 0.326 |
| sRGB (0–255) | **119** | **154** |

Reading:

- The tonal mix saturates: `base_to_light` reaches 1.000 at N·L 1.00, so
  above N·L ≈ 0.95 the body **is** the light swatch and cannot rise further
  from the lighting path.
- At that ceiling the body equals the supplied light target
  `#c25f42` → linear (0.540, 0.114, 0.055), **linear luma 0.2005**. Reinhard
  + sRGB of that alone is **sRGB 114**.
- Reference purple lit side is **221** (linear 0.719 needed). No light
  direction can supply it: the pipeline tops out at the swatch's own
  luminance, which is 3.6× below the reference in linear terms.

So the "effective plateau" is **not** a clamp, not the display stage, and not
the mixer — it is the **light target swatch supplied as input**. Lumina
faithfully renders `#c25f42`; the reference capture's lit side is far brighter
than the light color that capture claims, which is only possible if the
reference's Contrast slider is raising the light/shadow brightness
independently of hue/saturation (exactly as its docs describe).

Consistent with green/blue/red needing no such fix: their swatches are
brighter (green light `#ffffff` → linear 1.0), so no gap appears.

This also explains the earlier direction sweep: lit stayed ~120 because the
tonal LUT, not the light vector, sets the ceiling.

### Addendum 6: full-resolution re-read — two earlier findings are WRONG (2026-10-09)

Re-exported the purple reference at native 1000×1000 (earlier numbers came
from a 400 px downscale) and read the UI directly instead of inferring it.

**Corrected measurements (this supersedes Addenda 3–5):**

1. Reference swatch dots read `#260b4e` shadow, `#743256` base, `#b16649`
   highlight (JPEG-shifted from the layer names' `#2b0850 / #743356 / #c25f42`).
   HSV: base H 327.7° S 56.0 V 45.5; shadow H 269.2 S 90.0 V 31.4;
   light H 13.6 S 66.0 V 76.1.
2. Reference sliders (accent-filled knobs, detected by deviation from the
   gradient): hue **0.891** (≈321°, matches base H 327.7 → ramp is forward,
   0° at left), saturation **0.438**, **contrast 0.336**. Bottom dial **0.489**
   ≈ centre. The reference's light-direction marker is the dial, and it sits
   at centre — so the reference captures are **head-on lit**, not 287°/45°.
3. **Reference lit side is NOT 221.** Whole-ring bands on the native image:

| band | ref med | ref max |
|---|---|---|
| 0.0–0.2 | 67 | 111 |
| 0.3–0.5 | 66 | 178 |
| 0.5–0.7 | 60 | 189 |
| 0.7–0.8 | 55 | 185 |
| 0.85–0.93 | 45 | 172 |

The 221 figure was **JPEG edge-halo contamination** on the downscaled
capture, and the earlier N·L split used an assumed az 287 direction that the
reference does not use. Both must be discarded.

**Corrected apples-to-apples (purple, whole-ring bands, Lumina default
targets):**

| band | Lumina amb .10 | amb 0 | ref |
|---|---|---|---|
| 0.0–0.2 | 114 | 112 | 67 |
| 0.3–0.5 | 99 | 96 | 66 |
| 0.5–0.7 | 79 | 75 | 60 |
| 0.7–0.8 | 63 | 58 | 55 |
| 0.85–0.93 | 48 | 39 | 45 |

So purple is **too bright at the centre and correct at the edge** — the
opposite of the earlier "lit side too dark" reading. Ambient is not the
purple lever either (only ~2–9 luma). The gap is a **centre-weighted
brightness excess**, largest at the core and vanishing by 0.85r.

**Retracted:** the "purple plateau / light swatch ceiling" conclusion in
Addendum 5 was built on the contaminated 221 number. The stage probe stands
as a description of the pipeline, but it was answering the wrong target.

### Addendum 7: native multi-colour run + reproducible tools (2026-10-09)

New tools (this repo, private branch only):

- `tools/measure_references.py` — fits the sphere on a native-resolution
  capture and reports whole-ring radial-band medians (0–0.2, 0.3–0.5,
  0.5–0.7, 0.7–0.8, 0.85–0.93), the hotspot, the light dial, and the UI
  knobs where the layout is detectable.
- `tools/compare_profiles.py` — renders Lumina at each reference's own three
  target hexes, at ambient 0.0/0.10 and contrast 0.7/1.0/1.3, under both a
  head-on (el 90) and 3/4 (el 45) light, and reports per-band deltas and
  total absolute error.

**The decisive result: no single light direction + ambient + contrast
setting fits all five colours.** Best-fitting variant per colour:

| colour | best variant | total abs err |
|---|---|---|
| purple | el45 amb .10 contrast 0.7 | 55 |
| blue | el45 amb .10 contrast 0.7 | 232 |
| green | **el90** amb .10 contrast 1.3 | 56 |
| red | el45 amb .10 contrast 0.7 | 169 |
| orange | **el90** amb .10 contrast 1.3 | 85 |

Purple/red prefer el45; green/orange prefer el90 (head-on); contrast 0.7 wins
twice, 1.3 wins twice, none wins three. The light dial reads **centred**
(0.44–0.50) on every capture, which says head-on — yet the captures are
visibly lit from the upper right and their hotspots sit off-centre. So either
the dial is not the light control, or Lumina's el convention maps centred
dial differently. **This is the blocking unknown.**

Note the ambient-0 baseline is no longer favoured: at ambient .10 every
colour beats its ambient-0 variant on total error (green 61 vs 68, red 344
vs 349, orange 107 vs 112, purple 167 vs 166 ~tie, blue 392 vs 365). The
earlier "ambient is the culprit" reading does not survive native resolution.

**UI read-out reliability.** The hue/sat/contrast knob fractions are **not
trustworthy from these captures** and the tool now flags them. Verified by
hand on the native purple layer: hue ≈ 0.891 (matches base H 327.7 → forward
ramp, first validated mapping), sat ≈ 0.438, contrast ≈ 0.336. But automated
detection returns purple hue 0.237 (wrong vs the hand value) and flags green
and red as "hue knob disagrees with base hue". Panel layouts differ per
capture (blue and orange: rows not found). The dial ≈ 0.49 is the only UI
value that is consistent across every capture.

**Therefore: radial-band medians + hotspot are solid (kept); knob fractions
are provisional (flagged); no defaults changed. The dial-vs-directional-
light contradiction must be resolved before tuning anything.**

### Addendum 8: dial investigation, native-layer survey (2026-10-09)

All 19 reference layers exported at their **true native bounds** via
`run_python` (libkis `projectionPixelData`), not through the padded 1000x1000
canvas. Verified there is no higher-resolution source: the `.kra` tiles are
stored at exactly the imported size (purple base = 256x576 tiles = 314x600
layer), so the JPEG-origin captures are the best available.

Method fixes made first:

- Sphere must be fitted from its **widest horizontal chord**, not a bounding
  box. The bounding box is polluted by the coloured slider bars below the
  sphere, which inflated the radius and produced 255-luma "hotspots" that
  were actually slider pixels.
- Hotspot metric is now the centroid of pixels at >=90% of peak inside
  0.85r, applied identically to the reference captures and to Lumina.

New tools: `tools/survey_dial.py`, `tools/fit_light_geometry.py`,
`tools/fit_global.py`; `tools/compare_profiles.py` updated.

**Dial result.** 15 of 19 captures contain the settings panel; 4 do not
(`orange_reference`, `orange_EA6218`, `black_242225`, and one more — these are
bare sphere crops with no UI, so their earlier "dial" readings of 0.27/0.39/
0.44 were artifacts). Across the panel-bearing captures the dial reads
**0.4972 - 0.5152** — a spread of 0.018, i.e. dead centre in every one.
**The dial never moves, so its effect cannot be identified from these static
captures.** It is not an azimuth/elevation control tied to the render: the
hotspot is at a constant ~57 deg screen angle in every capture regardless.

**Hotspot result (the offset hotspots are explained).** Reference hotspot is
stable across every capture: screen angle **54.3-58.6 deg** and rr
**0.64-0.72** (17/19; two orange outliers). Sweeping Lumina's own renderer
against that target reproduces it at **az ~302, el ~27**. Lumina ships
az 287 / el 45 — the azimuth is close, the **elevation is far too high**.
So the reference is a fixed, low, directional light from the upper right, and
the earlier "N.L split at az 287 / el 45" was doubly wrong.

**Radial band medians are azimuth-invariant by construction** (whole-ring
averages). Proved numerically: total error 597.5 at az 0, 90, 180 and 270.
Bands therefore constrain elevation and tonal response only; azimuth comes
from the hotspot alone.

**Global fit over the four verified colours** (orange excluded: its capture
has no panel and no swatch dots, so its shadow/highlight are unknown and
would mean fitting invented targets): best is el 50, ambient 0.10,
contrast 0.30-0.50, total error 598, worst 214 (blue). Ambient 0.10 wins
globally here too.

**The dominant, dial-independent mismatch: the reference profile brightens
toward the silhouette; Lumina's darkens.** Per-band at the global best
(reference / Lumina):

| colour | 0.0-0.2 | 0.3-0.5 | 0.5-0.7 | 0.7-0.8 | 0.85-0.93 |
|---|---|---|---|---|---|
| purple | 104/100 | 89/82 | 67/62 | 63/47 | **80/35** |
| green | 183/181 | 176/171 | 165/139 | 149/111 | **155/90** |
| red | 52/119 | 47/97 | 43/69 | 38/50 | **55/40** |
| blue | 15/91 | 13/75 | 12/52 | 11/33 | 9/24 |

The reference *rises* from the 0.7-0.8 band to the 0.85-0.93 band
(purple 63 -> 80, ratio 1.27): a real Fresnel edge light. Lumina *falls*
(47 -> 35, ratio 0.75). Raising Lumina's rim cannot close this: at rim 1.0
and tint 1.0 — seven times the shipped 0.14 — the outer band only reaches
55 (ratio 0.86), still ~25 luma short of the reference's 80. **The rim term
is structurally too weak**, which is a model finding independent of the dial.

### Addendum 9: controlled tonal/geometry experiments (2026-10-09)

Four experiment families, all against native-bounds reference exports. New
tools: `tools/ref_native.py`, `tools/centre_base_check.py`,
`tools/stage_probe.py`, `tools/variant_matrix.py`. New module
`src/Lumina/diagnostic_tonal.py` (variants live in a subclass; production
`color_engine.py` is untouched). New tests: `src/Lumina/test_diagnostic_tonal.py`.

**Method note.** `stage_probe.py` replicates the pipeline formula by formula
from a live engine and **asserts its final encoded pixel equals the real
`render()` output** (max diff 0). Any drift fails the tool rather than
producing a plausible-but-wrong diagnosis. An earlier version of the probe
reported a wrong specular term because it re-derived the lobe from the
analytic normal instead of the engine's smoothed normal grid; the probe now
differences against the engine's own `_material_body` instead of re-deriving.

#### B. The reference centre *is* the base swatch

| | sampled | nominal | dRGB | dE00 |
|---|---|---|---|---|
| shadow dot | `#280c4f` | `#2b0850` | (-3, 4, -1) | 1.13 |
| base dot | `#743256` | `#743356` | (0, -1, 0) | 0.30 |
| light dot | `#b46449` | `#c25f42` | (-14, 5, 7) | 3.30 |

Sphere centre patch = `#743256`, and versus the **sampled base dot** dRGB is
(0,0,0) and dE00 is **0.00**. So the centre is the base swatch exactly, not
merely equal in luma -- the equal-luma reading was not a coincidence, but the
stronger claim is now measured rather than assumed. The light dot is the one
JPEG visibly shifted (-14 R, dE00 3.30), so it is not usable as an exact
target.

At that pixel Lumina's weights are `shadow->base = 0.9960`,
`base->light = 0.0000`, and `tonal_mixed` differs from `base_linear` by
**0.0006**. Per the decision rule, the blend is nominally between endpoints
(0.996, not 1.000), so both spaces were tested; but the deviation is 0.4% and
the endpoints are exact in both variants.

#### C. Interpolation space is not the cause

`linear` vs `srgb_ramp`, four verified colours, aggregate band error:

| geometry | ambient | linear | srgb_ramp |
|---|---|---|---|
| 302/27 | 0.00 | **1216.3** | 1222.1 |
| 302/27 | 0.10 | **1216.6** | 1221.4 |
| 287/45 | 0.10 | 1574.6 | 1542.9 |
| 287/45 | 0.00 | 1583.3 | 1553.7 |

sRGB interpolation is **not** better -- it is marginally worse at the candidate
geometry and only marginally better at the current one. Per-colour it is
mixed (helps red and blue slightly, hurts green by ~10 aggregate). The
hypothesis is **not supported**. Note the `linear` variant is asserted
byte-identical to the stock engine, so this is a like-for-like result.

#### A. Geometry is the real lever, and it is not clean either

302/27 beats 287/45 on aggregate for all four colours (1216 vs 1575, a 23%
reduction) and matches the reference's peak position (r=0.70) for purple,
blue and red where 287/45 peaks at r=0.55. But **green gets worse** under the
candidate (280.5 vs 232.9), and green is the one colour where the reference
plateau (229) is unreachable in Lumina at all. So the candidate is a real
improvement on three references and a regression on the fourth -- not a
verified global win. Per-colour numbers are in the tool output, not averaged
away.

#### D. The responsible stage: display clamp, not tonal mapping

Stage-by-stage probe at 302/27, purple, centre pixel:

| stage | value |
|---|---|
| N.L | 0.5436 |
| direct response `2E/(1+E)` | 0.7044 |
| tonal position / weights | 0.5957 / **0.9960 / 0.0000** |
| tonal mixed (linear) | (0.1740, 0.0330, 0.0930) |
| deviation from base_linear | **(-0.0006, -0.0001, -0.0001)** |
| ambient/env add | (0.0024, 0.0029, 0.0041) |
| specular add | (0.0868, 0.0868, 0.0868) |
| final linear | (0.1781, 0.1052, 0.1395) |

The tonal stage is essentially correct. Forcing `direct_mode="unity"` (no
compression) moved aggregate error by <1% -- the response curve is not the
cause either.

The cause is in the **display stage**: the contrast lookup clamps its index
with `cl = min(luma, 1.0)`, so `body * lut[cl]/luma` forces body luma to
`<= 1.0`. Reinhard then maps 1.0 to 0.5 and the sRGB encode maps 0.5 to
**sRGB 188**. That is a hard ceiling.

Verified directly: a pure white sphere at intensity 1/5/50/**500** peaks at
output **189/191/191/191** -- material linear climbs to 5.996 and the output
still cannot exceed 191. Lumina cannot display a white highlight.

Reference peaks versus that ceiling:

| colour | reference peak | required body luma | reachable? |
|---|---|---|---|
| blue | 173 | 0.72 | yes |
| purple | 188 | 1.01 | no (just over) |
| red | 190 | 1.06 | no |
| green | 229 | **3.62** | no |

This also explains green's behaviour: it plateaus at exactly 188 for every
elevation (20/27/35/45/60), every ambient and every specular setting tested,
because it is pinned by the clamp, not by the lighting model.

**Conclusion: the compressed lit-side range is a display-range defect, not a
tonal-interpolation defect.** Fixing it means changing how the contrast stage
treats luma > 1.0 -- an architectural change to the output stage, explicitly
out of scope until reviewed. Per-colour, the sRGB ramp must not be adopted on
the strength of purple's centre.

#### Unknowns, not calibration data

- **Orange** excluded from every comparison: `orange_EA6218_reference` has no
  settings panel and no swatch dots, so its shadow/highlight are unknown.
- **No neutral-grey case.** No trustworthy grey reference target exists among
  the captures, so the requested neutral case was **not run** rather than run
  against invented values.
- Slider/dial detections remain unreliable (dial dead centre in all 15
  panel-bearing captures) and are reported, not fitted.

Test suite: **127 passed** (123 pre-existing + 4 new).

### Addendum 10: isolated HDR display-clamp diagnostic (2026-10-09)

New: `src/Lumina/diagnostic_hdr.py` (`HDRRenderEngine`, `hdr_mode` in
`stock`/`extended`), `src/Lumina/test_diagnostic_hdr.py`,
`tools/verify_clamp.py`, `tools/hdr_transfer.py`,
`tools/hdr_blast_radius.py`. `color_engine.py` is unmodified.

#### 1. Clamp location and verified processing order

`tools/verify_clamp.py` reads the deployed source and confirms:

| step | domain | notes |
|---|---|---|
| material | per channel, linear | `_build_material_stage` |
| **contrast** | **luminance** | `cl = luma if luma < 1.0 else 1.0`; rescales RGB by `lut[cl]/luma` |
| saturation | luma + per channel | |
| brightness | per channel | |
| grain | per channel | |
| rim | per channel | **after** contrast -- already unclamped |
| glow | per channel | **after** contrast -- already unclamped |
| Reinhard `c/(1+c)` | per channel | separate later step |
| sRGB encode | per channel | |

`_build_contrast_lut` samples only luma in [0,1] and stores **1.0 at every
index >= 1.0** for every contrast setting (verified 0.5/1.0/2.0), because
`_contrast_luma` returns 1.0 for `luma >= 1.0`. So `scale = 1.0/luma` and
body luminance is pinned to exactly 1.0. The contrast LUT encodes **only the
endpoint-preserving power curve**; Reinhard is a separate later per-channel
step, so the extension extends the power curve rather than substituting a
tone mapper.

**Correction to Addendum 9:** the ceiling is sRGB 188 for a **neutral** colour
only. The clamp caps *luminance*, so a saturated channel still reads higher
(it carries luma more cheaply: 1.0/0.2126 = 4.70 in red). Observed stock
maximum is 193, not 188. "Hard ceiling 188" was true for neutrals and
overstated as a general limit.

#### 2-3. Transfer function

Scalar probe at the brief's inputs (contrast 1.0, neutral so luma == channel):

| in luma | stock | extended | plain Reinhard ref |
|---|---|---|---|
| 0.010 | 25 | 25 | - |
| 0.180 | 109 | 109 | - |
| 0.500 | 156 | 156 | - |
| 0.990 | 187 | 187 | - |
| **1.000** | **188** | **188** | 188 |
| 1.001 | 188 | 188 | - |
| 1.010 | 188 | 188 | - |
| 1.060 | 188 | **190** | 190 |
| 2.000 | 188 | **213** | - |
| 3.620 | 188 | **229** | 228 |
| 6.000 | 188 | **238** | 239 |

Every input <= 1.0 is **byte-identical** (delta 0 at all seven points). No
step at the boundary (0.990 -> 187, 1.000 -> 188). Monotonic non-decreasing.
Plain-Reinhard reference values match within 1 count (8-bit rounding). The
extension is the natural continuation of the shipped power curve:
`f(l) = 0.5 + 0.5*(2l-1)^contrast`, which is C1-continuous at l=1.0 (both
sides have slope `contrast`) and is the identity at contrast 1.0.

#### 4. Blast radius

Peak material luminance decides whether the clamp engages at all:

| colour | peak material luma (all terms) | clamp engages? | stock err | extended err |
|---|---|---|---|---|
| purple | 0.422 | no | 244 | **244** |
| blue | 0.353 | no | 284 | **284** |
| red | 0.607 | no | 223 | **223** |
| green | 1.205 | **yes** | 252 | **225** |

Incremental peak-RGB by term (green): diffuse 187 -> +ambient 188 ->
+sky/ground 188 -> **+specular 190** -> +rim 190 -> +glow 191, while extended
goes 187 -> 188 -> 189 -> **195** -> 195 -> 195. Rim and glow add **+0** to
the peak in both paths because they are display-stage additions that already
bypass the contrast clamp -- they lift `meanLum` only.

White-sphere series (all terms) confirms the range is genuinely restored:

| intensity | peak material luma | stock peak | extended peak | ext saturated px |
|---|---|---|---|---|
| 1 | 1.218 | 191 | 196 | 0 |
| 5 | 2.740 | 192 | 222 | 0 |
| 50 | 6.004 | 192 | **238** | 858 |
| 500 | 6.043 | 192 | **239** | 23213 |

Stock is flat at ~192 across a 500x range; extended tracks the material.

**Artifacts: none found.** Hue and saturation are **identical** to stock
everywhere the clamp does not engage, and on green the only change is
desaturation toward white at the highlight (sat 0.005 -> 0.000), where hue is
numerically meaningless. A 1px radial scan finds max single-pixel step 2 and
zero local extrema in both paths -- monotone, no banding, no harsh transition.

#### 5-6. Verdict: correct fix, wrong target

The extended path is **technically sound and correctly scoped**, but it only
helps one of four references, and only partially:

- green 252 -> 225 (-11%). Still short: the ray reaches 195 at r=0.70 against
  a reference 229. Recovering the rest needs body luma ~3.62; green's material
  stage only produces **1.205**, so ~two thirds of green's deficit is a
  **material-energy shortfall, not a display-range shortfall**.
- purple, blue and red are **bit-for-bit unchanged**. Their material luma
  never reaches 1.0, so the clamp was never the cause.

So the clamp explains green's plateau and nothing else. The dominant residual
across all four colours is still the **centre-too-bright / peak-too-dim**
compression (purple centre 98 vs 67, peak 145 vs 188), which Addendum 9
already excluded from `_power_response`, interpolation space and specular.
For purple specifically, raising light intensity to 3 drops its error from
211 to 131 in an earlier sweep -- an exposure question, explicitly out of
scope here.

**Recommendation: keep the extended path isolated, do not promote.** It is a
correct, artifact-free, byte-identical-below-1.0 restoration of display range
and should be kept as a diagnostic. Promoting it now would change exactly one
reference colour by ~11% and nothing else, which is not a global improvement.
Two things are needed first: (a) the material-energy question -- why a white
highlight yields body luma 1.2 rather than ~3.6 -- must be answered
separately; (b) `ext_max=6.0` saturates at high intensity (858 px at 50,
23213 px at 500) and needs a larger domain if the path is ever adopted.

Test suite: **243 passed** (127 + 116 new; 108 of those are byte-identity
cases asserting the duplicated display stage still matches production).

### Live state and lag (installed 2.6.0 build, via run_python)

- Live engine reads defaults (rim 0.14 / tint 0.60 / sky 0.05 / ground
  0.02 / ambient 0.10), not the 100/100/0/74 exploration values.
- Simulated drag: executed previews ~25–30 ms each (30 ms throttle
  coalesces the rest — later ticks render 0 ms because they reschedule),
  release final **144.3 ms** on the UI thread. Matches the provisional
  140–170 ms freeze. Installed build predates the §1 cache; first releases
  still cost ~144 ms even with it.

## Verification log

- `python3 -m pytest src/Lumina/ -q`: 68 passed (pre- and post-rename).
- `python3 tools/tuning_gate.py`: baseline table in §4.
- `python3 tools/calibrate_derivation.py`: purple fit vs red/green/blue/gray
  generalization runs; current product rule misses the purple reference
  (light `#b34f7d` vs ref `#c26042`, shadow `#3a1a39` vs ref `#2b0850`),
  candidates A/B close the gap at the cost of large hue moves on other
  swatches — consistent with the provenance-first decision in §2.
