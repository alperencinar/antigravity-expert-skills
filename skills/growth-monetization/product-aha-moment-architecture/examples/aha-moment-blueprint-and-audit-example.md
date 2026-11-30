# Worked Example: Aha! Moment Blueprint, Compliant Implementation & Scored Audit

This generic example illustrates how to apply `product-aha-moment-architecture` to a consumer mobile app (**PulseHabit**, a fictional cross-platform AI Fitness & Habit Tracker built with React Native / Expo, with native SwiftUI & Kotlin equivalents).

---

## Part 1: Compliant `architect` Blueprint (PulseHabit)

### 1.1 Vertical Diagnosis & Core Value Loop
- **Vertical:** Health / Fitness / AI Utility (solo high-frequency utility).
- **IKEA Setup Artifact (Onboarding — NOT eligible for store rating):** User selects fitness goal, training schedule, and generates a personalized 4-week workout plan.
  - *Purpose:* Drives **Paywall / Free Trial conversion** and contextual **Push Notification opt-in** (workout reminder).
- **True Tier-1 Aha! Moment (Eligible):** User completes their **first real workout session** and views the post-workout summary card showing calories burned, streak `Day 1`, and AI form/pace feedback.

```mermaid
flowchart LR
    OB["Onboarding Quiz\n(IKEA Ownership)"] --> PW["Paywall / Trial"]
    PW --> HOME["Home Dashboard"]
    HOME --> W1["First Real Workout\nCompleted"]
    W1 --> SUM["Workout Summary\n(Celebration + 2.5s Dwell)"]
    SUM --> ENGINE{"Silent Review Engine\n(Zero Errors · Cooldown OK\nCap < 3/365d · No Modal)"}
    ENGINE -->|Eligible| NATIVE["Native StoreKit /\nPlay Review Sheet"]
    ENGINE -->|Suppressed| DONE["Continue Seamlessly"]
```

### 1.2 Tiered Trigger Matrix
| Tier | Event Trigger | Precondition Predicate | Dwell Delay | Deduplication Key |
| :--- | :--- | :--- | :---: | :--- |
| **Tier 1 (Primary)** | `workout_completed` | `durationSec >= 180 && !hasSyncError && isPostOnboarding` | `2,500 ms` | `workout:${workoutId}` |
| **Tier 1 (Primary)** | `meal_ai_scan_saved` | `macrosParsed && userSavedEntry && isPostOnboarding` | `2,500 ms` | `meal:${mealId}` |
| **Tier 2 (Secondary)** | `streak_milestone_reached` | `streakDays >= 3 && activeDays >= 2` | `2,500 ms` | `streak:${streakDays}` |
| **Tier 2 (Secondary)** | `progress_card_shared` | `shareResult.action === Share.sharedAction` | `1,500 ms` | `share:${cardId}` |
| **Tier 3 (Blocked)** | Onboarding finished, plan generated, paywall dismissed, workout abandoned, share cancelled, API timeout | **Never eligible** | N/A | N/A |

---

## Part 2: Anti-Pattern vs. Compliant Production Code

### 2.1 Anti-Pattern (Non-Compliant — Triggers Rejection & Quota Burn)
```tsx
// ❌ VIOLATIONS:
// 1. Triggered at end of onboarding (Apple 5.6.3 Discovery Fraud)
// 2. 2-step sentiment gating modal (Apple 5.6.1, Play Core ban, FTC § 465.7)
// 3. Explicit "5 stars" copy (FTC § 465.4)
// 4. Async race condition & no navigation cancellation
function OnboardingCompleteScreen() {
  const [showRateModal, setShowRateModal] = useState(true);

  const onPositiveTap = async () => {
    setShowRateModal(false);
    await StoreReview.requestReview(); // Fires mid-modal-dismiss -> iOS deadlock risk
  };

  const onNegativeTap = () => {
    setShowRateModal(false);
    Linking.openURL('mailto:support@pulsehabit.app'); // No manifest check, no fallback
  };

  return (
    <Modal visible={showRateModal}>
      <Text>Loving PulseHabit? Give us 5 stars!</Text>
      <Button title="Yes, 5 Stars!" onPress={onPositiveTap} />
      <Button title="Not really" onPress={onNegativeTap} />
    </Modal>
  );
}
```

### 2.2 Compliant Implementation (React Native / Expo — 1-Step Behavioral Engine)
```tsx
// ✅ COMPLIANT: Centralized engine with sync lock, persisted entity dedupe,
// Peak-End dwell, route cancellation, rolling 365d cap, and silent negative suppression.
const IOS_COOLDOWN_MS = 90 * 24 * 60 * 60 * 1000;     // 90 days
const ANDROID_COOLDOWN_MS = 60 * 24 * 60 * 60 * 1000; // 60 days
const ROLLING_YEAR_MS = 365 * 24 * 60 * 60 * 1000;
const DWELL_MS = 2500;

export function createReviewEngine(deps: ReviewDeps) {
  let inFlight = false;
  let pendingTimer: ReturnType<typeof setTimeout> | null = null;

  const cancelPendingReview = (reason: string) => {
    if (pendingTimer) {
      clearTimeout(pendingTimer);
      pendingTimer = null;
      deps.track('review_suppressed', { reason: `cancelled_${reason}` });
    }
  };

  const recordAhaMilestone = async (milestone: {
    trigger: string;
    tier: 1 | 2;
    entityId: string;
    originRoute: string;
  }) => {
    // 1. Synchronous re-entrancy lock BEFORE any await
    if (inFlight) return;
    inFlight = true;

    try {
      if (deps.getAppState() !== 'active' || deps.isBlockingModalOpen()) return;
      if (!deps.isOnboardingComplete()) return;
      if (Date.now() - deps.getLastSystemDialogAt() < 120_000) return;

      const now = Date.now();
      const state = await deps.storage.load();

      // 2. Persisted entity-ID deduplication
      if (state.countedEntityIds.includes(milestone.entityId)) return;
      state.countedEntityIds = [...state.countedEntityIds, milestone.entityId].slice(-200);
      state.verifiedActionCount += 1;

      const today = new Date(now).toISOString().slice(0, 10);
      if (!state.activeDays.includes(today)) {
        state.activeDays = [...state.activeDays, today].slice(-30);
      }
      await deps.storage.save(state);

      // 3. Silent negative-signal suppression (clock-skew safe)
      if (state.lastNegativeSignalAt) {
        const negElapsed = Math.max(0, now - state.lastNegativeSignalAt);
        const negWindow = deps.platform === 'ios' ? IOS_COOLDOWN_MS : ANDROID_COOLDOWN_MS;
        const upgraded = deps.compareVersion(deps.appVersion, state.lastNegativeSignalVersion) > 0;
        if (negElapsed < negWindow || !upgraded) return;
        state.lastNegativeSignalAt = null;
        state.lastNegativeSignalVersion = null;
      }

      // 4. Rolling 365d OS quota & cooldown guard
      const recentPrompts = state.promptTimestamps365d.filter(
        (ts) => Math.max(0, now - ts) < ROLLING_YEAR_MS
      );
      if (deps.platform === 'ios' && recentPrompts.length >= 3) return;

      const lastPrompt = recentPrompts[recentPrompts.length - 1];
      const cooldownMs = deps.platform === 'ios' ? IOS_COOLDOWN_MS : ANDROID_COOLDOWN_MS;
      if (lastPrompt && Math.max(0, now - lastPrompt) < cooldownMs) return;
      if (state.lastPromptedVersion === deps.appVersion) return;

      // 5. Tier threshold
      if (milestone.tier === 2 && state.verifiedActionCount < 2) return;

      // 6. Peak-End dwell with re-verification
      cancelPendingReview('rescheduled');
      pendingTimer = setTimeout(async () => {
        pendingTimer = null;
        if (
          deps.getAppState() !== 'active' ||
          deps.isBlockingModalOpen() ||
          deps.getCurrentRoute() !== milestone.originRoute
        ) {
          return;
        }
        if (!(await deps.storeReview.hasAction())) return;

        // Atomic write BEFORE native OS invocation
        const updated = await deps.storage.load();
        const tsNow = Date.now();
        updated.promptTimestamps365d = [
          ...updated.promptTimestamps365d.filter((t) => Math.max(0, tsNow - t) < ROLLING_YEAR_MS),
          tsNow,
        ];
        updated.lastPromptedVersion = deps.appVersion;
        await deps.storage.save(updated);

        deps.track('review_native_requested', { trigger: milestone.trigger });
        await deps.storeReview.requestReview();
      }, DWELL_MS);
    } finally {
      inFlight = false;
    }
  };

  return { recordAhaMilestone, cancelPendingReview };
}
```

### 2.3 Manual Settings Deep-Link & Native Equivalents

- **React Native / Expo (Settings Row — NEVER calls `requestReview()`):**
  ```ts
  const openStoreWriteReview = async () => {
    const url = Platform.select({
      ios: `https://apps.apple.com/app/id${APP_STORE_ID}?action=write-review`,
      android: `market://details?id=${ANDROID_PACKAGE_NAME}`,
    });
    const fallback = `https://play.google.com/store/apps/details?id=${ANDROID_PACKAGE_NAME}`;
    if (url && (await Linking.canOpenURL(url))) {
      await Linking.openURL(url);
    } else {
      await Linking.openURL(fallback);
    }
  };
  ```
- **iOS SwiftUI (iOS 16+/18+ — replaces deprecated `SKStoreReviewController`):**
  ```swift
  @Environment(\.requestReview) private var requestReview
  // Inside dwell completion after silent eligibility checks pass:
  requestReview()
  ```
- **Android Kotlin (Play Core `review-ktx`):**
  ```kotlin
  val manager = ReviewManagerFactory.create(activity)
  manager.requestReviewFlow().addOnCompleteListener { task ->
      if (task.isSuccessful) {
          manager.launchReviewFlow(activity, task.result)
          // Never redirect to Play Store URL in OnCompleteListener
      }
  }
  ```

---

## Part 3: Sample Scored Audit Report (`audit` Mode)

### Executive Verdict
- **Overall Score:** **41 / 100** — **NO-GO (Store Rejection & Quota-Burn Blockers Present)**
  - Store Policy & Legal Compliance: `8 / 30`
  - Aha! Moment Quality & Timing: `11 / 25`
  - Native Resilience & Edge Cases: `9 / 20`
  - State Machine, Quotas & Telemetry: `7 / 15`
  - UX, Copy, i18n & Accessibility: `6 / 10`

### Prioritized Findings Table
| Priority | Category | Location | Root Cause | Concrete Remediation |
| :--- | :--- | :--- | :--- | :--- |
| **P0** | Store Policy | `OnboardingComplete.tsx:44` | Review prompt fires at end of onboarding before any real workout is completed (Apple 5.6.3 Discovery Fraud). | Remove onboarding trigger completely; move first eligible trigger to `WorkoutSummaryScreen` (`durationSec >= 180`). |
| **P0** | Store Policy & FTC | `RateFiveStarModal.tsx:18-62` | 2-step sentiment gating modal asks *"Loving the app? Give us 5 stars!"* and diverts negative taps to `mailto:` (violates Apple 5.6.1, Play Core API ban, FTC § 465.4 & § 465.7). | Delete 2-step gating modal; invoke native OS review sheet directly after silent behavioral qualification; move "Send Feedback" to Settings & error states. |
| **P0** | Quota Burn | `reviewStorage.ts:14` | Cooldown set to `24h` + every `2` actions; burns Apple's 3/365 OS quota in 3 days and triggers Play uninstall penalties. | Enforce `90d` iOS / `60d` Android cooldowns and rolling 365-day cap (`<= 3` on iOS). |
| **P1** | Native Manifest | `app.json` & `AndroidManifest.xml` | `mailto:` feedback link lacks `LSApplicationQueriesSchemes: ["mailto"]` and Android `<queries>` `SENDTO` intent + has no no-mail-client fallback. | Add both manifest entries and present a copy-email fallback alert (or in-app feedback form) when `canOpenURL` fails. |
| **P1** | Concurrency | `ReviewContext.tsx:72` | Lock ref set after `await AsyncStorage.getItem`, and `2500ms` timer is not cancelled on navigation route change. | Acquire synchronous ref lock before first `await`; call `cancelPendingReview()` in navigation state listener and `AppState` blur. |
| **P2** | Deduplication | `WorkoutSummary.tsx:29` | Re-opening a past workout from History increments `completedWorkouts` again. | Pass persistent `entityId: "workout:" + workout.id` into bounded FIFO dedupe array. |
