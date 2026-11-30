# Behavioral Psychology, Cross-Vertical Aha! Taxonomy & Cooldown Science

This reference provides the psychological foundations, quantitative retention trade-offs, vertical-specific Aha! Moment patterns, and quota-safe cooldown parameters needed to architect high-velocity, high-rating mobile review systems.

---

## 1. Foundational Behavioral Psychology Models

### 1.1 Peak-End Rule & Duration Neglect (Fredrickson & Kahneman, 1993)
- Users judge an experience disproportionately by its **emotional peak** and its **ending**, not the average of every screen.
- **Architectural Rule:** Trigger review prompts **only after** a verified emotional peak has *resolved* and landed cleanly.
- **Mandatory Post-Peak Dwell (`2,000–3,000ms`):** If a screen displays confetti, a compatibility score, an AI result, a completed workout ring, or an order confirmation, let the animation finish and allow **2–3 seconds of uninterrupted reading/enjoyment** before invoking the OS review sheet. Firing at `0–500ms` steals attention from the very moment creating delight.

### 1.2 The IKEA Effect vs. Earned Advocacy (Norton, Mochon & Ariely, 2012)
- Users place disproportionately higher value on artifacts they co-created (custom avatars, personalized plans, paired profiles, widget layouts).
- **Critical Distinction:**
  - Onboarding co-creation builds **investment and commitment** — ideal for **onboarding completion, notification opt-in, or trial/paywall conversion**.
  - Onboarding co-creation is **NOT** a finished product payoff for a public store rating. Asking for a rating before the user experiences what their setup *actually produces* creates hollow impressions, violates Apple's 2026 onboarding crackdown, and produces lower-quality ratings.
  - **Pattern:** Let onboarding build the IKEA artifact -> transition into the app -> deliver the **first real-world output of that artifact** -> trigger the native review sheet after that payoff lands.

### 1.3 Reciprocity (Cialdini)
- People naturally reciprocate after receiving tangible, unexpected, or effortless value (an accurate insight, saved time, a heartwarming partner message, a streak milestone, a clean export).
- **Anti-Pattern:** Asking for a rating *before* giving value (cold launch, empty dashboard, behind a hard paywall) triggers friction because the reciprocity balance is zero or negative.

### 1.4 Psychological Reactance (Brehm, 1966)
- When users perceive repeated pressure restricting their autonomy (e.g., nagging modals every 2 actions or every 24 hours), reactance flips neutral users into hostile detractors.
- **Observable Failure Modes of Nagging Loops:**
  - Spite **1-star reviews** explicitly citing *"stops asking me to rate!"*
  - Elevated **same-session uninstalls** (hurts Google Play discovery ranking)
  - Exhaustion of Apple's **3 prompts / 365 days** quota inside a single week — leaving zero OS budget for the remaining 51 weeks of the year when the user actually becomes a loyal power user.

---

## 2. The Retention Cliff & 1-Step vs. 2-Step "Tap Tax"

### 2.1 Understanding the First-Session Window Without Violating Policy
Mobile retention curves drop steeply after Day 0 (median consumer app D1 retention is ~20–30%, D7 ~8–15%). Capturing early advocacy matters — **but** speed must come from **accelerating Time-to-Value (TTV)**, not from asking for ratings before value occurs.

| Strategy | Rating Velocity | Avg Star Rating | Policy Risk | Retention Impact |
| :--- | :--- | :--- | :--- | :--- |
| **Onboarding / Pre-Value Prompt** | High short-term (discounted by Apple) | Low–Medium (uninformed users) | **CRITICAL** (Apple 5.6/5.6.3 rejection) | High drop-off / reactance |
| **2-Step Custom Sentiment Gate** (*"Enjoying App?" -> StoreKit*) | **−15% to −50% lower** ("tap tax" drop-off between custom modal & native sheet) | Artificially skewed | **HIGH** (Apple 5.6.1, Play API ban, FTC § 465.7) | Medium modal fatigue |
| **1-Step Native Sheet at Fast Post-Onboarding Aha! Moment** | **Highest sustainable velocity** (zero tap tax, single native interaction) | **Highest authentic rating** (4.7–4.9★ among top apps) | **COMPLIANT** (Apple + Play + FTC safe) | Neutral-to-positive |

### 2.2 Why 1-Step Behavioral Qualification Beats 2-Step Modals
1. **Zero Tap Tax:** Every extra dialog before the native OS star sheet loses 15%–50% of willing raters who dismiss the intermediate modal out of muscle memory.
2. **Higher Conversion Inside OS Chrome:** Users trust Apple's StoreKit sheet and Google Play's bottom sheet because submitting takes **1 tap (stars) + 1 tap (Submit)** without leaving the app.
3. **Full Compliance Across All Jurisdictions:** Filtering *when* to trigger via silent telemetry (e.g., completed value action + zero crashes + active session depth) keeps the app 100% compliant with Apple 5.6.1, Play Core guidelines, and FTC 16 CFR Part 465.

---

## 3. Cross-Vertical Aha! Moment Taxonomy

Select the vertical archetype matching the product. Never copy triggers blindly across categories—a solo utility app's Day-0 payoff is fundamentally different from a dyadic two-player app's payoff.

| App Vertical | Exemplars | True Tier-1 Aha! Moments (Eligible) | Tier-2 Habit Confirmations (Eligible) | Tier-3 Anti-Moments (Strictly Blocked) |
| :--- | :--- | :--- | :--- | :--- |
| **Couples / Dyadic / Two-Player** | Paired, SumOne, Locket, Cozy Couples | First **bilateral reveal** (both partners answered a question/quiz and answers unlocked), first shared photo/widget **received** by partner, first mutual match/insight | 2nd–3rd active day with partner interaction; completed weekly streak; 3rd distinct shared activity | Unpaired solo state; "Waiting for partner" screen; immediately after pairing code entry; onboarding finish; empty canvas |
| **Solo Social / Viral Q&A / Creator** | NGL, Locket Solo, BeReal, CapCut | First **incoming response/reaction** received; first exported/shared artifact **confirmed** (`Share.sharedAction`) | 2nd created & shared post/card; 3rd distinct friend engagement | Tapping "Share" before OS share sheet completes (or cancelling share); empty inbox; profile setup |
| **Health / Fitness / AI Utility** | Cal AI, Strava, Flo, Quittr, Opal | First **accurate personalized output** delivered & viewed (e.g., first meal scanned & macros logged, first completed workout summary, first focus session completed) | 3-day logging/focus streak; 2nd completed session on a distinct calendar day | Completing 12-step onboarding quiz; viewing "Generating your plan..." fake progress bar; dismissing paywall |
| **EdTech / Habit / Self-Care** | Duolingo, Finch, Headway, Headspace | Completion of **first real lesson / meditation / chapter** (post-celebration dwell, never mid-lesson) | 3-day streak milestone; completing Unit 1 / first badge unlock | Placement test start; onboarding goal selection; streak freeze / missed-day recovery |
| **Productivity / Commerce / FinTech / SaaS** | Notion, Todoist, Airbnb, Shopify, Stripe | First **completed high-value outcome** (first invoice/export sent, first booked trip confirmation, first delivered order marked received, first automated workflow run succeeded) | 3rd completed project/task across >= 2 distinct days; second successful transaction | Account KYC/verification screen; empty workspace; checkout error or payment retry; support chat exit |

---

## 4. Viral Loop & System-Prompt Sequencing Rules

Mobile apps commonly ask for up to 4 system commitments in the first 48 hours: **Paywall**, **Push Notifications**, **App Tracking Transparency (ATT)**, and **Store Rating**. Stacking them destroys conversion on all four.

### Golden Separation Hierarchy
1. **Onboarding:** Core Value Demo / Personalization -> **Paywall** (if freemium) -> **Contextual Push Primer** (only if push is essential to the core loop; otherwise defer to first post-onboarding trigger).
2. **First Core Value Payoff (Session 1, post-onboarding):** Let the user finish their first real action -> **celebration + 2–3s dwell** -> if the payoff is high-confidence Tier-1 (and no paywall/push modal appeared in this screen flow), eligible for **Native Review Prompt #1** (only if user has already completed meaningful non-onboarding usage, or on Action #2 / Day 2 for apps requiring multi-step trust).
3. **Never Two System Dialogs Back-to-Back:** Enforce a **session-level prompt budget** (`max 1` interruption — Paywall OR Permission OR Review — per screen transition, and minimum **120 seconds** between any OS permission prompt and a review prompt).
4. **Never Block a Viral Share:** If a screen's primary CTA is *Share to Instagram / Messages / Partner*, the viral loop always wins priority over the review prompt. Trigger review *only* in the post-share callback when `result.action === Share.sharedAction`.

---

## 5. Platform-Safe Cooldown & Quota Matrix

Design cooldowns around **Apple's 3/365 hard cap** and **Google Play's ~30–60d opaque throttle**:

| Parameter | Recommended iOS Value | Recommended Android Value | Rationale |
| :--- | :--- | :--- | :--- |
| **Minimum Post-Onboarding Usage Gate** | `>= 1` verified Tier-1 payoff (or `>= 2` Tier-2 actions across `>= 1` active post-onboarding session) | Same as iOS | Satisfies Apple 2026 onboarding policy while keeping fast TTV capture |
| **Post-Peak Animation Dwell** | `2,000–3,000 ms` | `2,000–3,000 ms` | Peak-End Rule; avoids interrupting celebration/reveal animations |
| **Standard Cooldown Between Prompts** | **90–120 days** (minimum floor: **60 days**) | **45–60 days** | Preserves Apple's 3/365 quota across the full year & respects Play Core throttle |
| **Max Prompts per Rolling 365 Days** | **3** (hard OS mirror in local storage) | **4–6** (soft app guard) | Prevents futile calls and aligns local telemetry with OS quota reality |
| **Max Prompts per App Version** | **1** (optional `2` only if `>= 90d` elapsed on unchanged version) | **1** per minor/major release | Prevents asking the same user repeatedly on an unchanged build |
| **Negative-Signal Suppression Window** | **60–90 days** AND ideally **`currentVersion > negativeVersion`** | **45–60 days** AND **`currentVersion > negativeVersion`** | Never prompt a user who hit a crash, failed purchase, cancellation, or support ticket recently |
| **Session Interruption Cooldown** | `>= 120s` after any Paywall or OS Permission dialog | `>= 120s` after any Paywall or OS Permission dialog | Eliminates modal fatigue and reactance |

### What Constitutes a Silent Negative Signal?
Record a `lastNegativeSignalAt` + `lastNegativeSignalVersion` silently whenever the user experiences:
- Unhandled JS/native crash or ErrorBoundary fallback in the last **7–14 days**
- Critical API `5xx` failure or failed upload/sync in the current session
- Failed IAP purchase, billing error, or subscription cancellation
- Explicit Support / Bug Report submission (suppress review prompts for **60–90 days** or until next app version)
- Onboarding or core-flow abandonment with error toast
