# Store Policies, Legal Rules, Quotas & Native Manifest Requirements (2025–2026)

This reference defines the hard legal, platform-policy, API-quota, and native-manifest constraints governing in-app rating prompts and support feedback across Apple App Store, Google Play Store, and US FTC consumer-protection enforcement.

---

## 1. Apple App Store Rules & StoreKit Architecture

### 1.1 App Review Guidelines
- **Guideline 5.6.1 (App Store Reviews — Official API Only, No Custom Review Gating):**
  - Developers **must** use the official StoreKit review API (`AppStore.requestReview(in:)` / `@Environment(\.requestReview)` / `expo-store-review`) to ask users to rate an app.
  - Custom review prompts are disallowed: *"We will disallow custom review prompts."*
  - Sentiment-gating pre-prompts (*"Are you enjoying [App]? Yes -> StoreKit / No -> Support Email"*) that selectively filter out negative reviewers violate the spirit and enforcement of Guideline 5.6.1 and carry rejection risk during human review.
- **Guideline 5.6 & 5.6.3 (2026 Onboarding Crackdown & Discovery Fraud):**
  - Asking for ratings inside onboarding, during first-launch setup, or immediately after account creation is increasingly rejected under **Guideline 5.6 / 5.6.3 (*Discovery Fraud* / review manipulation)** because the user has not yet meaningfully experienced the app.
  - Even when not manually rejected, Apple's rating-integrity systems algorithmically discount or purge high volumes of ratings submitted seconds after installation with minimal session depth.
- **Guideline 3.1.1 / 5.6 (Zero Incentivization or Coercion):**
  - Never unlock features, grant credits/coins, remove ads, extend free trials, or dismiss paywalls in exchange for submitting a rating or review.
  - Never solicit a specific star score (e.g., *"Give us 5 stars!"*, *"Tap 5 stars to help us grow"*).

### 1.2 Apple Human Interface Guidelines (Ratings & Reviews)
- **Never ask on first launch or onboarding.** Wait until the user has demonstrated sustained or meaningful engagement with the app's core functionality.
- **Never call `requestReview` in response to a button tap or Settings row.** Because StoreKit may silently suppress the prompt when the OS quota is exhausted or when the user disabled *In-App Ratings & Reviews* in iOS Settings, a button bound to `requestReview()` appears broken (tap produces zero UI).
- **Manual Settings / Profile "Rate App" Row:** Must deep-link directly to the App Store write-review page:
  ```text
  https://apps.apple.com/app/id<APP_STORE_ID>?action=write-review
  ```
- **Never interrupt active tasks** (typing, camera capture, checkout, active quiz, modal transition, or share flow).

### 1.3 StoreKit API & Hard OS Quotas (iOS 18+)
| Attribute | Platform Specification |
| :--- | :--- |
| **Current API** | SwiftUI: `@Environment(\.requestReview)` · UIKit (iOS 16+): `AppStore.requestReview(in: windowScene)` · Expo: `StoreReview.requestReview()` |
| **Deprecated API** | `SKStoreReviewController.requestReview(in:)` (deprecated in iOS 18 — migrate off legacy Objective-C/UIKit calls) |
| **Hard OS Cap** | **Maximum 3 prompt displays per rolling 365-day window** per app (enforced strictly by iOS; cannot be overridden) |
| **Visibility of Result** | **Opaque (`void`):** iOS does not disclose whether the sheet was displayed, dismissed, or rated |
| **TestFlight Behavior** | **Silent No-Op:** `requestReview` intentionally does nothing in TestFlight builds; use Debug builds (where sheet always appears) and production telemetry to validate |
| **User Global Opt-Out** | Users can toggle off *Settings -> App Store -> In-App Ratings & Reviews*; calls become silent no-ops |
| **Rating Persistence** | Once a user rates the current version via StoreKit, iOS suppresses further requests for that version |

---

## 2. Google Play Store Rules & Play In-App Review API

### 2.1 Google Play In-App Review Integration Guidelines (Verbatim Rules)
Google explicitly enumerates UX constraints for the Play Core In-App Review API:
1. **No Pre-Prompt Opinion Question:**
   - **Prohibited:** *"Do NOT ask the user any question before or while presenting the rating button or card, including questions about their opinion (such as 'Do you like the app?') or predictive questions (such as 'Would you rate this app 5 stars?')."*
2. **Surface Unmodified Native Sheet:**
   - Do not overlay custom chrome, banners, tooltips, or copy around the Play In-App Review bottom sheet.
3. **Never Redirect to Play Store URL After Calling `launchReviewFlow()`:**
   - Because `launchReviewFlow()` resolves silently whether or not the user saw the card (e.g., quota exhausted or already rated), apps must **never** follow `launchReviewFlow()` with an automatic redirect to `market://` or `play.google.com`.
4. **No Call-to-Action Button Triggering `launchReviewFlow()`:**
   - Just like iOS, calling `launchReviewFlow()` from a Settings button produces a broken no-op when quota is active. Manual Settings buttons must open the Play Store listing:
     ```text
     Primary:  market://details?id=<ANDROID_PACKAGE_NAME>
     Fallback: https://play.google.com/store/apps/details?id=<ANDROID_PACKAGE_NAME>
     ```

### 2.2 Play Core Quotas, Ranking Signals & Technical Notes
| Attribute | Platform Specification |
| :--- | :--- |
| **Current API** | `com.google.android.play:review-ktx` (`ReviewManagerFactory.create(context)` -> `requestReviewFlow()` -> `launchReviewFlow()`) · Expo: `StoreReview.requestReview()` |
| **OS Quota** | **Opaque, server-controlled** (empirically ~1 display per **30–60 days**; strict anti-spam throttling) |
| **Visibility of Result** | **Opaque:** `launchReviewFlow()` `OnCompleteListener` fires immediately even if Google suppressed the dialog; never assume the user rated |
| **Pre-Caching Requirement** | On native Android, request `ReviewInfo` slightly ahead of the Aha! Moment (do not cache across long lifecycle pauses) to eliminate network latency at the peak moment |
| **Uninstall Penalty Signal** | Google Play ranking and Android Vitals heavily weigh **same-session uninstalls** and **rating velocity anomalies**; nagging loops that push prompt-to-uninstall rates above ~3–5% actively harm organic store discoverability |
| **Testing** | Use **Internal App Sharing** or **Internal Testing Track** (and `FakeReviewManager` in automated tests); Play API silently no-ops on sideloaded debug APKs not installed via Play Store |

---

## 3. Regulatory & Legal Compliance (FTC 16 CFR Part 465)

The **US Federal Trade Commission (FTC) Final Rule on the Use of Consumer Reviews and Testimonials (16 CFR Part 465, effective October 21, 2024)** applies to apps distributed to US consumers (with parallel enforcement under EU Omnibus Directive / Unfair Commercial Practices Directive and UK DMCC Act):

- **§ 465.7 (Prohibition on Review Suppression):**
  - Prohibits using unfounded legal threats, intimidation, or **deceptive suppression mechanisms** to prevent negative reviews from being published on public review platforms.
  - Selective sentiment gating (*routing positive users to public App Store / Google Play reviews while diverting unhappy users exclusively into a private inbox*) creates direct regulatory exposure as deceptive suppression.
- **§ 465.4 (Prohibition on Incentivized Sentiment):**
  - Prohibits offering compensation, in-app currency, premium trials, or feature unlocks conditioned on expressing a **particular sentiment** (e.g., *"Rate us 5 stars to unlock Pro for 7 days"*).
- **Enforcement Penalties:** Civil penalties exceeding **\$50,000 per violation** (adjusted annually for inflation).

### Compliant Alternative to Sentiment Gating
- **Silent Behavioral Qualification (Allowed):** Deciding *when* to invoke the native OS review sheet based on objective in-app engagement signals (completed milestones, active days, absence of recent crashes/errors) is compliant because the app never asks an opinion gatekeeper question and never blocks any user from rating publicly.
- **Always-Visible Decoupled Support (Required):** Place *"Send Feedback / Report a Bug"* permanently in Settings/Help and surface contextual *"Something went wrong? Contact support"* recovery links after genuine app errors — completely independent of the review trigger pipeline.

---

## 4. Native `mailto:` & Support Channel Manifest Requirements

When a decoupled Support/Feedback action opens the user's email client via `mailto:`, mobile OS package-visibility rules will **silently fail** unless explicitly declared in native manifests AND paired with an in-app fallback.

### 4.1 iOS (`Info.plist` / Expo `app.json`)
Without `LSApplicationQueriesSchemes`, `UIApplication.shared.canOpenURL("mailto:...")` / React Native `Linking.canOpenURL("mailto:...")` returns **`false`** on iOS 9+ even when Apple Mail is installed.
```json
// Expo app.json -> expo.ios.infoPlist
{
  "ios": {
    "infoPlist": {
      "LSApplicationQueriesSchemes": ["mailto"]
    }
  }
}
```
```xml
<!-- Native Info.plist -->
<key>LSApplicationQueriesSchemes</key>
<array>
  <string>mailto</string>
</array>
```

### 4.2 Android 11+ / API 30+ (`AndroidManifest.xml`)
Under Android Package Visibility filtering (API 30+), `Intent.resolveActivity()` and React Native `Linking.canOpenURL("mailto:...")` return `null` / `false` unless `<queries>` declares the `SENDTO` intent for `mailto`:
```xml
<!-- AndroidManifest.xml (or via Expo Config Plugin withAndroidManifest) -->
<queries>
  <intent>
    <action android:name="android.intent.action.SENDTO" />
    <data android:scheme="mailto" />
  </intent>
</queries>
```

### 4.3 Mandatory No-Mail-Client Fallback
Even with correct manifests, many users uninstall Apple Mail or have no configured email account on Android. **Every `mailto:` support action MUST implement a fallback:**
1. Prefer an **in-app feedback form** (backed by API / Zendesk / Intercom / Sentry User Feedback / Firestore / Supabase) so zero users drop out due to email setup.
2. If using `mailto:`, catch `canOpenURL === false` or rejected `openURL` and present a non-blocking alert or sheet with a **one-tap "Copy Support Email"** button (e.g., `support@example.com`).

---

## 5. Authoritative References
- Apple App Review Guidelines (§ 5.6, § 5.6.1, § 5.6.3): https://developer.apple.com/app-store/review/guidelines/#developer-code-of-conduct
- Apple Human Interface Guidelines — Ratings and Reviews: https://developer.apple.com/design/human-interface-guidelines/ratings-and-reviews
- Apple StoreKit `AppStore.requestReview(in:)`: https://developer.apple.com/documentation/storekit/appstore/requestreview(in:)
- Google Play In-App Review API Guidelines: https://developer.android.com/guide/playcore/in-app-review
- US FTC Final Rule on Consumer Reviews & Testimonials (16 CFR Part 465): https://www.ftc.gov/legal-library/browse/rules/consumer-reviews-testimonials-rule
- Expo `expo-store-review` Documentation: https://docs.expo.dev/versions/latest/sdk/storereview/
