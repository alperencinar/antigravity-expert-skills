# Production Review Engine State Machine, Guardrails & 6-Phase QA Gate

This reference specifies the platform-agnostic engineering architecture for a centralized `ReviewPromptEngine`, enumerates every production failure mode observed in real-world mobile audits, and defines the **0–100 Weighted QA Scorecard**.

---

## 1. Platform-Agnostic State Machine Architecture

Centralize all review eligibility, cooldowns, deduplication, and native invocation inside a single service/context (`ReviewPromptEngine` / `ReviewPromptContext`). Feature screens must **never** call `StoreReview.requestReview()` or `AppStore.requestReview` directly—they only emit domain milestone events.

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> EVALUATING: recordAhaMilestone(trigger, entityId, meta)
    EVALUATING --> IDLE: Disqualified (lock active / onboarding / negative signal / deduped / cooldown / cap / paywall active)
    EVALUATING --> DWELLING: Eligible (start 2000-3000ms Peak-End timer)
    DWELLING --> IDLE: cancelPendingReview() (route change / modal open / app background / unmount)
    DWELLING --> REQUESTING_NATIVE: Dwell complete & foreground & no active modal
    REQUESTING_NATIVE --> RECORDED: Atomic storage write (increment 365d window + lastPromptAt + lastPromptVersion)
    RECORDED --> IDLE: Native StoreKit / Play Review invocation settled & lock released
```

### 1.1 Persisted State Schema (Versioned & Clock-Skew Safe)
Store in fast, persistent local storage (`MMKV`, `UserDefaults`, `SharedPreferences`/`DataStore`, or `expo-secure-store` / `SQLite` — avoid slow unindexed writes on hot paths):

```ts
export interface ReviewEngineState {
  schemaVersion: 2;
  /** Timestamps (epoch ms) of native review requests in the rolling 365d window */
  promptTimestamps365d: number[];
  /** App version string at last native review request (e.g., "2.4.0") */
  lastPromptedVersion: string | null;
  /** Epoch ms of most recent silent negative signal (crash, bug report, purchase fail) */
  lastNegativeSignalAt: number | null;
  /** App version string when the negative signal occurred */
  lastNegativeSignalVersion: string | null;
  /** Distinct verified Aha! actions completed post-onboarding */
  verifiedActionCount: number;
  /** Bounded FIFO array (max 200) of deduplicated entity IDs (e.g., "quiz:abc123") */
  countedEntityIds: string[];
  /** Distinct calendar days (YYYY-MM-DD local) with verified core activity */
  activeDays: string[];
  /** Legacy migration flag so upgraded users are never re-prompted immediately */
  migratedLegacyAt?: number | null;
}
```

### 1.2 Mandatory Evaluation Algorithm (Strict Guard Order)
Execute checks in this exact sequence inside `recordAhaMilestone(trigger, options)`:
1. **Synchronous Re-Entrancy Lock (BEFORE any `await`):**
   - If `isEvaluatingOrActiveRef.current === true`, return immediately (`suppressed: 'lock_active'`).
   - Set `isEvaluatingOrActiveRef.current = true` synchronously, with a guaranteed `try / finally` release.
2. **Precondition & Context Gates:**
   - Reject if app is backgrounded (`AppState !== 'active'`), onboarding is incomplete, a paywall / blocking modal / alert / OS permission sheet is open, or the trigger payload indicates an empty / unpaired / failed / waiting state.
   - Reject if a Paywall or OS Permission dialog closed `< 120s` ago.
3. **Persisted Entity-ID Deduplication:**
   - If `entityId` is provided and exists in `state.countedEntityIds`, do **not** increment `verifiedActionCount` and return (`suppressed: 'duplicate_entity'`).
   - Otherwise append `entityId` (trimming FIFO to max `200` entries), increment `verifiedActionCount`, record today's `YYYY-MM-DD` into `activeDays` (bounded to max `30`), and persist.
4. **Negative-Signal Suppression Check:**
   - If `lastNegativeSignalAt` is set:
     - Compute `elapsed = Math.max(0, now - lastNegativeSignalAt)` (guards against backwards device clock skew).
     - If `elapsed < NEGATIVE_COOLDOWN_MS` (60–90d iOS / 45–60d Android) OR (`REQUIRE_VERSION_BUMP_AFTER_NEGATIVE && compareSemver(currentVersion, lastNegativeSignalVersion) <= 0`), suppress (`suppressed: 'negative_signal'`).
     - When expired AND version upgraded, clear stale `lastNegativeSignalAt = null` so state stays clean.
5. **Rolling 365-Day OS Quota & Cooldown Gate:**
   - Prune `promptTimestamps365d` to entries where `Math.max(0, now - ts) < 365 * DAY_MS`.
   - If iOS and `promptTimestamps365d.length >= 3`, suppress (`suppressed: 'ios_annual_cap'`).
   - If `lastPromptAt` exists and `Math.max(0, now - lastPromptAt) < PLATFORM_COOLDOWN_MS` (90–120d iOS / 45–60d Android), suppress (`suppressed: 'cooldown_active'`).
   - If `lastPromptedVersion === currentVersion` (and single-prompt-per-version policy is enabled), suppress (`suppressed: 'same_version'`).
6. **Minimum Engagement Threshold:**
   - Tier-1 high-confidence payoff: requires `verifiedActionCount >= 1` (post-onboarding).
   - Tier-2 secondary action: requires `verifiedActionCount >= 2` (or `activeDays.length >= 2`).
7. **Peak-End Dwell Timer (`2,000–3,000ms`):**
   - Schedule cancellable timer; keep `pendingTimerRef` registered for `cancelPendingReview()`.
   - When timer fires, re-verify foreground state, active route matches origin screen, and no modal/paywall opened during dwell.
8. **Atomic Pre-Write + Native Invocation:**
   - Check platform availability (`StoreReview.hasAction()` / `ReviewManager` ready).
   - **Persist** updated `promptTimestamps365d` and `lastPromptedVersion` **before** calling native API so even if the OS silently no-ops or the user kills the app mid-sheet, local quota mirrors reality.
   - Invoke native `requestReview()` inside `try / catch`; emit telemetry event `review_native_requested`.

---

## 2. Production Anti-Bug Guardrails (Learned from Forensic Mobile Audits)

Every mobile review implementation must be audited against these 10 recurring failure modes:

| # | Failure Mode | Root Cause | Required Engineering Fix |
| :--- | :--- | :--- | :--- |
| 1 | **Async Race / Double Trigger** | Lock flag set *after* `await storage.get()` instead of synchronously before the first `await` | Set `inFlightRef.current = true` synchronously at function entry; release in `finally` |
| 2 | **Orphaned Dwell Timer Firing on Wrong Screen** | `setTimeout(..., 2500)` fires after user navigated away, opened paywall, or tapped a tab | Wire `cancelPendingReview()` into navigation `state` listener, `AppState` blur/background, and paywall open events |
| 3 | **iOS Double-`<Modal>` Deadlock** | Calling StoreKit or opening a second modal while a RN/UIKit `<Modal>` is mid-dismiss animation | Wait for modal `onDismiss` callback (iOS) + `>= 500ms` settle timer before native StoreKit call; never call `onFinished()` navigation if destination mounts another modal |
| 4 | **Re-View Counter Inflation** | Counting screen mount (`useEffect`) instead of distinct persisted entity IDs | Require stable `entityId` (e.g., `quiz:${quizId}`, `order:${orderId}`) persisted in bounded FIFO set |
| 5 | **Phantom Share Trigger** | Triggering review when user taps "Share" or dismisses native share sheet | Check `result.action === Share.sharedAction` (and platform equivalent) before recording milestone |
| 6 | **Empty / Unpaired / Error False Peaks** | Triggering on screen completion even when canvas is blank, result is `0%`, partner hasn't answered, or API failed | Gate every trigger call with explicit domain success predicates (`hasContent && isComplete && !hasError`) |
| 7 | **Broken `mailto:` on iOS / Android 11+** | Missing `LSApplicationQueriesSchemes: ["mailto"]` or `<queries><intent>SENDTO mailto` + no fallback | Declare both native manifest entries AND provide in-app feedback form or copy-email fallback alert |
| 8 | **Broken Settings "Rate App" Row** | Calling `StoreReview.requestReview()` from Settings button -> silent no-op after OS quota | Wire manual Settings CTA strictly to Store write-review URL (`?action=write-review` / `market://details?id=...`) |
| 9 | **Hardcoded Non-Localized or "5-Star" Copy** | Copy in Settings/Support or legacy modals asks for "5 stars" or leaks raw English strings | Neutral wording (*"Rate [App]"*, *"Send Feedback"*); zero emoji clutter in UI chrome; full i18n parity & `3x` text stress test |
| 10 | **Clock Skew & Legacy Migration Leaks** | Device clock jumps backward producing negative elapsed ms, or legacy `hasRated` users get re-prompted after refactor | Clamp `Math.max(0, now - ts)` everywhere and migrate legacy storage keys (`hasRated`, `lastPromptDate`) on first read |

---

## 3. UX, Copy, Accessibility & Localization Craft (Decoupled Surfaces)

Even with a 1-step native review flow, Settings/Profile ("Rate App", "Send Feedback") and any in-app Support Sheet must meet Staff UI/UX standards:
- **Neutral, Non-Coercive Copy:** Use *"Rate [App]"* / *"Write a Review"* and *"Send Feedback"* / *"Report an Issue"*. Never say *"Give us 5 stars"*.
- **Zero Decorative Emoji Abuse:** Use crisp vector icons (`SF Symbols` / `Lucide` / `Material Symbols`), not raw unicode emojis in buttons or headers.
- **Accessibility (WCAG 2.2):** Touch targets `>= 44x44pt` (iOS) / `48x48dp` (Android), contrast `>= 4.5:1`, clear `accessibilityRole` / `accessibilityLabel`, and Dynamic Type / `maxFontSizeMultiplier` resilience.
- **Localization Resilience:** Stress-test every UI label for `3x` expansion (German, Turkish, Russian, French) and RTL layouts (Arabic, Hebrew) without truncation.

---

## 4. The 6-Phase Production QA Gate & 0–100 Weighted Scorecard

Score every audited or newly designed architecture objectively out of **100 points**:

| Dimension | Max Weight | Evaluation Criteria |
| :--- | :---: | :--- |
| **1. Store Policy & Legal Compliance** | **30** | Zero sentiment gating (Apple 5.6.1 / Play Core / FTC § 465.7); zero onboarding rating prompt (Apple 5.6.3); zero "5-star" or incentivized solicitation (FTC § 465.4); official iOS 18+ / Play Core APIs; manual Settings uses Store URL |
| **2. Aha! Moment Quality & Timing** | **25** | Triggers fire exclusively on verified post-onboarding value payoffs (Tier 1/2); zero Tier-3 anti-moments; `2–3s` Peak-End dwell; viral shares & paywalls protected; no stacked OS dialogs |
| **3. Native Resilience & Edge Cases** | **20** | Synchronous re-entrancy lock; `cancelPendingReview()` on route/modal/background; iOS modal-dismiss settle safety; `mailto:` native manifests + in-app fallback; verified `Share.sharedAction` |
| **4. State Machine, Quotas & Telemetry** | **15** | Rolling 365d iOS cap (`<= 3`); 60–120d iOS / 45–60d Android cooldowns; negative-signal suppression + version bump; persisted entity-ID dedupe; clock-skew & legacy key migration; full funnel telemetry |
| **5. UX, Copy, i18n & Accessibility** | **10** | Neutral non-coercive Settings/Support copy; clean iconography; WCAG 2.2 touch targets & contrast; complete locale parity & `3x` expansion safety; automated unit/integration test coverage |

### Scoring Bands & Release Verdicts
- **90–100 (Exemplary — Ship Ready):** Zero P0s, zero P1s. Best-in-class velocity, compliance, and native stability.
- **80–89 (Strong — Minor Polish):** Zero P0s; minor P2 observability or copy improvements optional post-release.
- **65–79 (At Risk — Remediate Before Release):** Contains P1 UX/quota/edge-case flaws likely to waste OS quota or cause quiet bugs.
- **< 65 or ANY P0 Blocker (NO-GO — Rejection / Legal / Crash Risk):** Must remediate all P0 blockers before store submission.

### Mandatory 6-Phase QA Verification Checklist
- [ ] **Phase 1 (Policy Gate):** Run `scripts/audit_review_architecture.py` -> zero P0 policy violations (no sentiment gate, no onboarding prompt, no "5-star" copy, no button-bound `requestReview`).
- [ ] **Phase 2 (Manifest & Deep-Link Gate):** Verify iOS `LSApplicationQueriesSchemes: ["mailto"]`, Android `<queries>` `SENDTO` `mailto`, App Store `?action=write-review` ID accuracy, and Play Store `market://` + HTTPS fallback.
- [ ] **Phase 3 (Concurrency & Lifecycle Gate):** Simulate rapid double-tap completion, immediate back-navigation during 2.5s dwell, app backgrounding during dwell, and paywall opening during dwell -> zero unintended prompts.
- [ ] **Phase 4 (State Machine & Quota Gate):** Unit-test entity-ID deduplication across re-mounts, rolling 365d cap (`3` on iOS), cooldown expiration, negative-signal suppression, backwards clock skew, and legacy storage migration.
- [ ] **Phase 5 (Physical Device & Platform Gate):** Test iOS Debug build (sheet appears), TestFlight expectation (silent no-op), Android Internal Testing track (Play sheet appears), and no-mail-client device (Support fallback works cleanly).
- [ ] **Phase 6 (Post-Release Telemetry Gate):** Verify dashboards track `review_native_requested`, suppression reasons, rolling 30d rating velocity, average star rating, and prompt-to-uninstall guardrail (`< 2%`).
