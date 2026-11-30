# Visual Craft, Platform Standards, Design Tokens & Anti-AI-Slop Reference

Use this reference during `design`, `critique`, and `tokens` workflows to enforce exact numerical craft rules rather than subjective guesses.

---

## 1. Spatial Grid, Hierarchy & Layout Rhythm

- **8pt Primary Spatial Grid:** Lock layout margins, card paddings, section gaps, and component heights to multiples of `8px` (`8, 16, 24, 32, 40, 48, 64`).
- **4pt Sub-Grid:** Reserve `4px` increments strictly for micro-spacing (badge padding, icon-to-label gaps, tight caption stacks). Eliminate arbitrary values (`13px`, `19px`, `22px`).
- **Baseline & Line-Height Lock:** Snap line heights to `4pt`/`8pt` increments (`16px / 24px`, `24px / 32px`, `32px / 40px`) so side-by-side labels, inputs, and cards align predictably.
- **NN/g Eye-Tracking Patterns:** Structure screens for **F-pattern** and **Layer-Cake** scanning (clear headings, scannable lead-ins, clean spatial clusters) so primary intent registers in under 2 seconds.
- **Proximity Over Borders (*Refactoring UI*):** Group related elements tightly (`8–12px`) and separate distinct clusters with generous whitespace (`24–32px`) instead of drawing boxes around every item.
- **Singular Hero Focus (The Squint Test):** Exactly **one** primary CTA holds full accent dominance per viewport. Demote secondary actions to ghost buttons, subtle outline pills, or quiet chevrons.

---

## 2. Typography Craft & Optical Alignment

| Parameter | Professional Standard | Anti-Pattern |
| :--- | :--- | :--- |
| **Modular Scale** | Base `16px` body scaled by Major Third (`1.25x`) or Perfect Fourth (`1.333x`): e.g. `16, 20, 25, 31, 39px`. | Random font sizes (`15, 17, 21, 27`) with weak contrast between levels. |
| **Display Line-Height** | `1.1 – 1.2x` for large headlines (`>= 24px`). | Loose `1.5x+` on wrapped headlines causing split lines. |
| **Body Line-Height** | `1.4 – 1.5x` for standard paragraphs; `1.6 – 1.8x` for dense captions/legal text. | Cramped `1.1x` body blocks that cause line-skipping. |
| **Tracking (Letter-Spacing)** | Slightly **negative** (`-0.25` to `-0.5px`) on large display titles (`>= 24px`); **positive** (`+0.5` to `+1.2px`) on small uppercase eyebrows (`10–12px`). | Positive tracking on large display headings or negative tracking on tiny captions. |
| **Measure (Line Length)** | `45 – 75` characters per line (`max-width: 65ch` / `~20–35em`). | Full-viewport-width prose lines (`> 90` chars) or tiny narrow columns (`< 35` chars). |
| **Numerals** | `font-variant-numeric: tabular-nums` (React Native: `fontVariant: ['tabular-nums']`) on all counters, timers, metrics, prices, and tables. | Proportional numerals causing horizontal jitter during live updates. |
| **Optical Alignment** | Apply `1–2px` optical nudges where geometric center looks off (play triangles, chevron/label pairing, asymmetric button padding). | Blind mathematical centering of optically unbalanced shapes. |

---

## 3. Color Science, OKLCH & True Dark Mode Elevation

- **60–30–10 Allocation:**
  - **60% Dominant Neutral Base / Canvas:** Calm backdrop minimizing eye strain.
  - **30% Structural Surfaces:** Elevated cards, sidebars, sheets, hairline borders.
  - **10% Intentional Accent:** Exclusively reserved for primary CTAs, active navigation state, and high-priority alerts.
- **OKLCH Perceptual Uniformity:** Author palettes in **OKLCH** (or map semantic tokens with perceptual lightness parity) rather than HSL/RGB so equal Lightness (`L`) steps produce identical perceived brightness across hues.
- **True Dark Mode Elevation (No Pure Black Canvas):**
  - Avoid pure `#000000` (`oklch(0 0 0)`) paired with `#FFFFFF` text (causes OLED halation and eye fatigue; drop shadows vanish on pure black).
  - Communicate depth via **Elevation through Lightness**:
    - Level 0 Canvas: deeply tinted dark base (e.g., `oklch(0.14 0.01 H)`)
    - Level 1 Standard Surface / Card: stepped upward (e.g., `oklch(0.18 0.012 H)`)
    - Level 2 Elevated Interactive / Sheet / Popover: stepped further (e.g., `oklch(0.23 0.015 H)`)
  - Pair dark surfaces with subtle **`1px` low-chroma hairline borders** (`C: 0.01–0.02`); avoid bright high-chroma neon borders.
- **WCAG 2.2 Minimum Contrast:**
  - Normal body text: **`>= 4.5:1`** (AAA target `7:1`)
  - Large text (`>= 24px` regular or `>= 18.66px` bold) & interactive UI boundaries (input borders, active controls, focus outlines): **`>= 3:1`**.

---

## 4. Platform Design Languages (2025–2026)

### Apple HIG — Liquid Glass (iOS 26 / Unified OS)
- **3 Pillars:** *Hierarchy* (controls elevate cleanly over content), *Harmony* (adapts to surrounding light/color), *Consistency* (scales across iOS, iPadOS, macOS, visionOS).
- **The Golden Layer Rule:** Apply Liquid Glass **strictly to the navigation and floating control layer** (floating tab bars, toolbars, sheets, action pills). **Never apply Liquid Glass to core reading content** (lists, tables, data cards, text blocks).
- **Variants:** `.regular` for standard floating controls; `.clear` strictly over rich media/photos/maps with a subtle dimming scrim for text contrast.
- **Accessibility Fallback:** Always honor `Reduce Transparency` and `Increase Contrast` with solid/frosted fallbacks.

### Google Material 3 Expressive
- Emphasizes bold **tonal color blocking**, expressive variable typography scales, modular adaptive layouts, and elastic spring physics while avoiding heavy real-time GPU refraction so performance remains smooth across all Android hardware tiers.

---

## 5. W3C DTCG 2025.10 — 3-Tier Design Token Architecture

Never reference Tier 1 primitives directly inside production UI components.

| Tier | Responsibility | Example (`$value`, `$type`, `{alias}`) |
| :--- | :--- | :--- |
| **1. Primitive / Reference** | Context-free raw scale values (OKLCH / Display P3 colors, spacing scale, type ramps). | `primitive.rose.500 = { "$value": "#FF4D79", "$type": "color" }` |
| **2. Semantic / Alias** | Functional intent; aliased via `{token.path}`. Theme modes (Light / Dark / High Contrast) switch here. | `semantic.action.primary = { "$value": "{primitive.rose.500}", "$type": "color" }` |
| **3. Component (Optional at scale)** | Scopes overrides to specific component slots without mutating global semantic roles. | `component.button.primary.bg = { "$value": "{semantic.action.primary}", "$type": "color" }` |

- **Figma-to-Code Parity:** Mirror CSS Flexbox/Grid in Figma Auto Layout, bind Figma Variables directly to Semantic tokens, map component variants 1:1 via **Figma Code Connect v2** (`.figma.tsx` with `figma.enum`, `figma.boolean`, `figma.slot`), and keep Storybook as the live interactive state reference.

---

## 6. Anti-AI-Slop Diagnostic Matrix

| AI Slop Symptom | Why It Signals Generic Generation | Senior Craft Fix |
| :--- | :--- | :--- |
| **Purple-Cyan Gradients & Glowing Orbs** | Distributional convergence to generic SaaS templates; destroys brand distinction and legibility. | Lock deterministic 60–30–10 semantic tokens before UI layout; use one disciplined accent. |
| **Cardocalypse (Uniform 3–6 Column Icon Grids)** | Identical rounded boxes + Lucide icon + bold title + 2-line muted blurb flatten hierarchy and waste density. | Use intentional layout asymmetry, editorial typography, visible grid lines, or structured lists without redundant card wrappers. |
| **Inter / Roboto Monoculture** | Single geometric sans across hero, body, data, and badges removes voice and scannability. | Enforce modular scale ratios, optical tracking contrast, `tabular-nums`, and purposeful weight/editorial pairing. |
| **Indiscriminate Glassmorphism & `transition: all`** | Blurry cards over busy backgrounds crush contrast; blanket CSS transitions feel sluggish. | Restrict translucency to floating control layers; specify exact `150–250ms` ease-out or spring physics per interaction. |
| **Zero-State Graveyards & Robotic Copy** | Greeting Day-1 users with `0/0 (0%)` metrics and verbose literal machine translations breaks trust. | Use progressive disclosure welcome states and concise (`~30–45` char), idiomatic native human copy. |
