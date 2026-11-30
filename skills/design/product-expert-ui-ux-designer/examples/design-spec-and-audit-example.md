# Example: Staff Product Design Blueprint & Before/After Craft Audit

This reference demonstrates the expected rigor and structure for both `design` and `critique` modes.

---

## Example A — Feature Design Blueprint (`design` mode)
**Prompt:** *"Design a streak recovery banner on the Home dashboard when a user misses yesterday's daily check-in."*

### 1. Strategic Frame (Before Pixels)
- **User Job (JTBD):** When returning after a missed day, the user wants an instant, guilt-free path to preserve momentum so one busy day does not trigger permanent abandonment.
- **Root Problem vs. Surface Symptom:** Surface request was "show a red alert modal saying streak reset to 0." Root cause is **loss-aversion churn**: shaming users at Day 0 of a missed streak kills D7 retention.
- **Target Metric (HEART + Cohort):** Primary = **D7 Retention lift** & **Recovery Completion Rate**; Guardrails = Home Time-to-First-Action (`<3s`), dismiss/rage-tap rate, notification opt-out rate.
- **Scope Restraint:** No blocking fullscreen modal on app launch; use a single dismissible elevated recovery card so the user retains control (NN/g Heuristic #3).

### 2. Information Architecture & User Flow
```mermaid
flowchart TD
    A["App Open (Missed 1 Day)"] --> B{"Streak Freeze Available?"}
    B -->|Yes| C["Elevated Recovery Card (1 Primary CTA: Restore Streak)"]
    B -->|No| D["Warm Restart Card (CTA: Start Today's Check-In)"]
    C -->|Tap Restore| E["Optimistic UI (<150ms) + Haptic Success + Streak Restored"]
    E -->|API Fails| F["Inline Non-Blaming Error + Retry (State Preserved)"]
    C -->|Tap Dismiss| G["Collapse smoothly (220ms) -> Daily Check-In Hero"]
```

### 3. The 5 UI Stack States Matrix
| State | Visual & Interaction Behavior | Microcopy / Recovery Action |
| :--- | :--- | :--- |
| **Ideal** | Elevated dark card (`semantic.surface.elevated` + `1px` `semantic.border.amber`), streak count in `tabular-nums`, single primary CTA (`Restore 14-day streak`), quiet text dismiss. | *"Keep your 14-day rhythm alive."* / CTA: *"Restore Streak"* |
| **Empty** | Not rendered when streak is active (`>= 1` today) or brand-new Day-1 user (prevents zero-state graveyard). | Handled via standard Day-1 welcome card. |
| **Loading (<400ms)** | Optimistic button swap (`120ms`) to subtle inline spinner inside the CTA; card layout remains fixed (zero CLS). | *"Restoring..."* |
| **Error** | Inline amber-red status line below CTA with icon + plain explanation; card stays open so user can retry immediately. | *"Couldn't reach the server. Your freeze wasn't used."* + *"Try Again"* |
| **Partial / Overflow / 3x Copy** | Title allows `2` wrapped lines (`flexShrink: 1`); CTA stacks full-width below copy on `<=375pt` screens or at Dynamic Type `xxLarge`. | Tested with German (`~35%` expansion) with zero ellipsis truncation. |

### 4. Visual Craft, Token & Motion Specification
- **Focal Hierarchy:** While recovery card is visible, demote the lower Daily Check-In button to secondary outline so only **one** primary CTA dominates the viewport.
- **Grid & Typography:** `16px` card padding (`2x8pt`), `12px` internal stack, `20px / 24px` semibold heading (`letterSpacing: -0.3`), `14px / 20px` body, `tabular-nums` on day counter.
- **Color & Elevation:** `semantic.surface.elevated`, `1px` `semantic.border.gold`, primary button `semantic.action.primary` (`>= 4.5:1` label contrast).
- **Motion & Haptics:** Button press `scale(0.97)` (`140ms` ease-out + `Haptics.impactLight`); restore confirmation uses damped spring (`<= 280ms`, interruptible) + `Haptics.notificationSuccess`; `prefers-reduced-motion` switches collapse to `150ms` opacity fade.

---

## Example B — Anti-Pattern vs. Senior Craft Remediation (`critique` mode)

| Dimension | Amateur / AI-Slop Implementation (FAIL) | Senior Craft Remediation (PASS) |
| :--- | :--- | :--- |
| **Visual Hierarchy** | 3 bright pink primary buttons stacked on one mobile screen ("Upgrade", "Invite", "Start Quiz"). | Demote "Upgrade" to a compact top pill and "Invite" to an outlined row; keep "Start Today's Prompt" as the **singular hero CTA**. |
| **Dark Mode Card** | `backgroundColor: '#000000'`, heavy purple `box-shadow`, inline `borderColor: 'rgba(255, 0, 200, 0.7)'`. | Step canvas `L: 0.14` -> card `L: 0.18` using `Colors.surface.card` + `1px` low-chroma `Colors.border.subtle` hairline rim. |
| **Typography & Counters** | 28px heading with `letterSpacing: +0.5`, countdown timer jumping sideways every second. | Apply optical `letterSpacing: -0.35` on 28px heading (`lineHeight: 34`) and `fontVariant: ['tabular-nums']` on the live timer. |
| **Empty & Error States** | Day-1 dashboard renders `0 Quizzes • 0 Memories • 0% Match`; failed form clears all inputs and pops `"Error 500"`. | Show warm Day-1 starter card until earned (`>= 1`); preserve form values on failure and show inline recovery copy with `"Retry"`. |
| **Motion & Touch Targets** | Modal takes `650ms` bounce animation; close `X` icon is `20x20px` with no hit padding; button shrinks to `scale(0.88)`. | Cap modal transition at `240ms` interruptible spring; expand close target via `hitSlop` to `44x44pt`; tune press scale to `0.97`. |
