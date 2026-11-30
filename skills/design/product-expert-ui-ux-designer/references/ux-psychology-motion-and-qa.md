# UX Psychology, 5 UI Stack States, Motion Craft, Accessibility & QA Reference

Use this reference to ground interaction design, critique findings, QA gates, and measurement plans in empirical UX science.

---

## 1. Laws of UX & NN/g Heuristics Operational Table

| Law / Heuristic | Exact Threshold / Principle | Practical Application |
| :--- | :--- | :--- |
| **Hick's Law** | Decision time increases logarithmically with option count and complexity. | Cap primary actions to 1 per viewport; split multi-field forms into focused steps; use progressive disclosure for secondary settings. |
| **Fitts's Law** | Target acquisition time depends on target size and travel distance. | Anchor frequent/primary CTAs inside the natural mobile thumb arc; enlarge hit areas via invisible padding / `hitSlop`. |
| **Jakob's Law** | Users expect your interface to work like the products they use daily. | Follow native iOS/Android navigation, back gestures, sheet dismissal, and familiar iconography; innovate on value, not basic controls. |
| **Miller's Law** | Working memory holds roughly `7 ± 2` chunks simultaneously. | Chunk menus, dashboards, and forms into scannable 3–5 item visual groups. |
| **Doherty Threshold** | Keep perceived system response **`< 400 ms`** to preserve flow state. | Combine instant tactile feedback, Optimistic UI updates, and `<400ms` skeleton screens for async requests. |
| **Peak-End Rule** | Users judge experiences primarily by the emotional peak and the final moment. | Craft rewarding completion/reveal moments; never end a flow on a dead-end error or abrupt blank redirect. |
| **Zeigarnik Effect** | Unfinished tasks stay active in memory longer than completed ones. | Use clear step indicators, progress bars, and lightweight checklists to sustain completion momentum. |
| **Tesler's Law** | Irreducible complexity shifts between system and user—never vanishes. | Absorb complexity via smart defaults, auto-detection, and background sync instead of burdening the user with setup controls. |
| **Friction Design** | Remove bad friction; engineer **protective friction** where errors are costly. | Eliminate redundant steps on onboarding/checkout; require explicit confirmation or name entry before destructive deletion. |
| **NN/g 10 Heuristics** | (1) System status visibility, (2) Real-world match, (3) User control/undo, (4) Consistency, (5) Error prevention, (6) Recognition over recall, (7) Flexibility/efficiency, (8) Minimalist aesthetics, (9) Clear error recovery, (10) Contextual help. | Audit every critical journey against all 10 heuristics before implementation sign-off. |

---

## 2. Scott Hurff's 5 UI Stack States (Mandatory Coverage)

Never ship a specification or component covering only the Ideal state.

1. **Ideal State:** Realistic names, variable content lengths, real avatars/data density, crisp hierarchy.
2. **Empty State (Design All 3 Sub-Types):**
   - *First-Use Onboarding:* Explains value clearly and provides one unmistakable CTA to create the first item.
   - *User-Cleared (Inbox Zero):* Celebrates completion calmly and suggests the next meaningful action.
   - *Zero Search / Filter Results:* Explains why nothing matched and offers a 1-tap reset or query suggestion.
3. **Loading State:** Triggers within `<400ms` using layout-matched **skeleton screens**, scoped inline loaders, or optimistic state updates. Never block the whole viewport with a generic spinner or trigger layout shift (CLS) upon resolution.
4. **Error State:** Plain, non-blaming language stating what failed and how to recover (NN/g Heuristic #9); inline field validation; explicit Retry / Offline recovery; **strict preservation of all user-entered form data**.
5. **Partial, Overflow & Long-Copy State:** Resilient handling of sparse data (e.g., 1-point chart, missing avatar, 1 list item) AND extreme expansion (`3x` localized strings like German/Russian, long user names, iOS Dynamic Type `xxxLarge`) via safe wrapping, `flexShrink: 1`, and non-destructive truncation.

---

## 3. Motion Craft & Tactile Physics (Emil Kowalski, Rauno Freiberg & Apple Fluid)

> *"Sometimes the best animation is no animation. Every millisecond of motion must orient the user, provide feedback, or reinforce spatial hierarchy."*

- **Strict Timing Ceilings:**
  - **`0 ms`:** High-frequency keyboard shortcuts, command palettes (`Cmd+K`), rapid power-user toggles (motion here feels like input lag).
  - **`100 – 150 ms`:** Micro-interactions (button press scale, toggle switches, checkboxes, chip selections).
  - **`150 – 250 ms`:** Popovers, tooltips, dropdown menus (originating from the trigger's exact anchor geometry).
  - **`200 – 300 ms` (Hard Ceiling):** Modals, bottom sheets, and screen/drawer transitions.
- **The Scale Sweet Spot:** Tactile active press feedback uses **`scale(0.97)`** paired with snappy ease-out (`~150ms`) or damped spring physics. Never scale to `0.90` (looks cartoonish and unstable).
- **Interruptibility & 1:1 Gesture Tracking:** Animations must NEVER lock user input. Use spring physics (`stiffness`, `damping`, `mass`) that read current position and gesture velocity on release (*velocity handoff*) and smoothly retarget mid-flight if interrupted.
- **Intentional Staggering:** Keep stagger intervals to **`30 – 80 ms`**, prioritize hierarchy (primary content before metadata), and enforce the **First Contact Rule** (stagger only on initial arrival/context switch, not on repetitive tab switches).
- **Reduced Motion & Haptics:** Always respect `prefers-reduced-motion` / `AccessibilityInfo.isReduceMotionEnabled()` by falling back to gentle opacity fades or instant transitions. Pair discrete physical confirmations with contextual haptics (`selection`, `impactLight`, `notificationSuccess/Warning/Error`).

---

## 4. Mobile Ergonomics & WCAG 2.2 Compliance

- **Thumb Zone:** Over 75% of one-handed mobile interactions happen in the lower half of the screen. Place primary CTAs, tab bars, and frequent inputs in the lower-center arc; place destructive or low-frequency actions in the upper corners.
- **Touch & Pointer Targets:**
  - iOS (Apple HIG): minimum **`44 x 44 pt`**
  - Android (Material 3): minimum **`48 x 48 dp`**
  - Web / Cross-Platform Baseline (WCAG 2.2 SC 2.5.8 AA): minimum **`24 x 24 CSS px`**
  - Expand compact visual icons with transparent padding or `hitSlop`.
- **WCAG 2.2 Core Gates:**
  - Contrast: `4.5:1` normal text, `3:1` large text & interactive UI boundaries/icons.
  - Focus Visibility (`SC 2.4.11` / `2.4.13`): Keyboard/switch focus is never hidden behind sticky headers/footers and renders a clear high-contrast indicator (`>= 2px`, `>= 3:1` delta).
  - Non-Color Indicators: Never rely solely on color to signal error, success, or selection—pair with icons, text labels, or structural shape changes.
  - Screen Readers & Dynamic Type: Provide explicit semantic roles/labels, logical focus order, and responsive containers that scale cleanly through accessibility font sizes.

---

## 5. The 6-Phase Production Design QA Gate

Perform QA on live preview builds / simulators directly alongside engineering—patch defects in the active PR rather than dumping "design debt" into a backlog.

1. **Token Integrity:** Zero hardcoded `#hex`, `rgba()`, or raw spacing values; verify Light/Dark/High-Contrast inversion.
2. **Spatial & Localization Stress Test:** Verify `8pt` rhythm, optical alignment, smallest target viewport (e.g., iPhone SE 375pt), and `3x` copy length expansion without clipping.
3. **Interactive & UI Stack Completeness:** Verify all 5 interactive states (`default`, `hover`, `active/pressed`, `focus`, `disabled`) + all 5 UI Stack states + `prefers-reduced-motion`.
4. **Typography & Numeric Stability:** Confirm zero CLS font swaps, `tabular-nums` on dynamic figures, clean wrapping, and safe truncation.
5. **Accessibility Verification:** Contrast check (`4.5:1` / `3:1`), VoiceOver/TalkBack semantics, focus order, and touch target sizing.
6. **Runtime Performance & Network Resilience:** Smooth `60–120fps` scroll/motion, Core Web Vitals (`INP`, `LCP`, `CLS`), and graceful behavior under throttled 3G / offline drop.

---

## 6. Measuring Product Design Impact (HEART, Usability & Guardrails)

### Google HEART + Goals-Signals-Metrics (GSM)
Select **2–3 relevant dimensions** per initiative (avoid vanity tracking of all 5):
- **Happiness:** Perceived ease & satisfaction (**SUS** 10-item benchmark, **UMUX-Lite** 2-item in-app pulse, CSAT/NPS).
- **Engagement:** Depth & cadence of core rituals (sessions/week, meaningful feature completion).
- **Adoption:** New users trying a feature or completing first setup.
- **Retention:** Returning cohorts (**D1, D7, D30**), subscription renewal, churn reduction.
- **Task Success:** **Task Completion Rate (%)**, **Time-on-Task**, and **Error Rate**.

### Cohort Drop-Off Diagnostic by UX Layer
- **D1 / Activation Drop-Off:** Usually driven by high onboarding cognitive load, slow Time-to-Value (TTV), broken layouts/CLS, or unclear first action.
- **D7 Retention Drop-Off:** Usually driven by repetitive workflow friction, poor mobile ergonomics, weak habit cues, or slow perceived response (`>400ms`).
- **D30+ Retention Drop-Off:** Usually driven by UI patchwork across scaling features, visual fatigue, or degraded performance.

### A/B Experimentation Discipline
- Define **1 Primary Decision Metric** + **Guardrail Metrics** (API/client error rates, latency, rage-clicks, uninstall/cancel spikes, support tickets).
- Wait for pre-calculated sample power and statistical significance before shipping globally; never ship a primary conversion win that breaches a guardrail.
