#!/usr/bin/env python3
"""
Static Mobile Aha! Moment & In-App Review Architecture Auditor.

Scans any mobile codebase (React Native / Expo, iOS Swift / Obj-C, Android Kotlin / Java,
Flutter / Dart, native manifests, and locale files) for Store Policy, Legal (FTC), Quota,
and Native Resilience violations defined by `product-aha-moment-architecture`.

Usage:
    python3 audit_review_architecture.py <repo_path> [--json] [--strict]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

SKIP_DIRS = {
    ".git",
    "node_modules",
    "Pods",
    ".expo",
    ".next",
    "dist",
    "build",
    "coverage",
    ".gradle",
    "DerivedData",
    ".dart_tool",
    ".venv",
    "venv",
    "__pycache__",
    "docs",
    "__tests__",
    "__mocks__",
    "e2e",
}

CODE_EXTS = {
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    ".swift",
    ".m",
    ".mm",
    ".kt",
    ".kts",
    ".java",
    ".dart",
}

LOCALE_EXTS = {".json", ".strings", ".arb", ".xml"}

REVIEW_API_RE = re.compile(
    r"\b("
    r"requestReview|launchReviewFlow|SKStoreReviewController|StoreReview|"
    r"InAppReview|in_app_review|ReviewManagerFactory|AppStore\.requestReview|"
    r"recordAhaMilestone|recordPositiveAction|maybeRequestReview|triggerReview|"
    r"requestOnboardingReview|triggerOnboardingReview|promptReview|requestRating|"
    r"showReviewModal|openRateModal|requestInAppReview|showRatingModal"
    r")\b"
)

NATIVE_REVIEW_CALL_RE = re.compile(
    r"\b(requestReview|launchReviewFlow|SKStoreReviewController|inAppReview\.requestReview)\b"
)

FIVE_STAR_RE = re.compile(
    r"(?:"
    r"\b5[\s-]*stars?\b|"
    r"\bfive[\s-]*stars?\b|"
    r"\b5\s*y[ıiİI]ld[ıiİI]z|"
    r"\b5\s*sterne?\b|"
    r"\b5\s*[eé]toiles?\b|"
    r"\b5\s*estrellas?\b|"
    r"\b5\s*estrelas?\b|"
    r"\brate\s+(?:us\s+)?5\b|"
    r"\bgive\s+us\s+5\b|"
    r"RateFiveStar|rateFiveStar"
    r")",
    re.IGNORECASE,
)

SENTIMENT_GATE_RE = re.compile(
    r"(?:"
    r"enjoying\s+(?:the\s+app|using)|"
    r"loving\s+(?:the\s+app|using)|"
    r"do\s+you\s+like\s+(?:the\s+app|our\s+app)|"
    r"are\s+you\s+happy\s+with|"
    r"not\s+really|"
    r"needs?\s+improvement|"
    r"be[ğg]endin\s+mi|"
    r"be[ğg]enmedim|"
    r"\b(?:onNegative|handleNegative|handleDislike|onNotReally|onThumbsDown|"
    r"recordNegativeFeedback|sendNegativeFeedback)\b"
    r")",
    re.IGNORECASE,
)

ONBOARDING_PATH_RE = re.compile(
    r"(?:^|/|\\)(?:onboarding|welcome|intro|signup|walkthrough)(?:/|\\|[_.-])|"
    r"(?:onboarding|walkthrough)[A-Za-z0-9_-]*\.(?:tsx?|jsx?|swift|kt|java|dart)$",
    re.IGNORECASE,
)

SETTINGS_PATH_RE = re.compile(
    r"(?:^|/)(?:settings?|profile|account|preferences|about)(?:[A-Z_.-]|/|$)",
    re.IGNORECASE,
)

REVIEW_FILE_RE = re.compile(
    r"(?:review|rating|rate|aha|storeReview)",
    re.IGNORECASE,
)

SHORT_COOLDOWN_RE = re.compile(
    r"(?:"
    r"(?:COOLDOWN|INTERVAL|RETRY|DELAY).*?(?:24\s*\*\s*60\s*\*\s*60|86_?400_?000|86400\b)|"
    r"COOLDOWN_DAYS\s*[:=]\s*(?:[1-9]|1[0-4])\b|"
    r"(?:ACTIONS?_?(?:BETWEEN|PER|INTERVAL|EVERY|STEP)|LOOP_INTERVAL)\s*[:=]\s*[1-3]\b|"
    r"%\s*[23]\s*===?\s*0"
    r")",
    re.IGNORECASE,
)

DEPRECATED_SK_RE = re.compile(r"\bSKStoreReviewController\b")
NATIVE_MAILTO_RE = re.compile(
    r"(?:Linking\.(?:openURL|canOpenURL)|openURL|launchUrl|ACTION_SENDTO|mailto:)[^\n]{0,120}mailto:|"
    r"mailto:[^\n\"'`]{0,120}",
    re.IGNORECASE,
)
HTML_MAILTO_RE = re.compile(r"\bhref\s*=\s*[\"']mailto:", re.IGNORECASE)
STORE_URL_RE = re.compile(
    r"(?:action=write-review|market://details|play\.google\.com/store/apps/details|apps\.apple\.com/app/)",
    re.IGNORECASE,
)
SHARE_CALL_RE = re.compile(r"\bShare\.share\s*\(")
SHARE_RESULT_CHECK_RE = re.compile(r"\b(?:sharedAction|dismissedAction)\b")


@dataclass
class Finding:
    severity: str  # P0, P1, P2
    rule_id: str
    title: str
    file: str
    line: int
    snippet: str
    recommendation: str


def is_test_file(path: Path) -> bool:
    name = path.name.lower()
    return (
        ".test." in name
        or ".spec." in name
        or name.endswith("test.swift")
        or name.endswith("test.kt")
        or name.endswith("test.java")
        or name.endswith("_test.dart")
        or "tests" in {p.lower() for p in path.parts}
    )


def iter_files(root: Path) -> Iterable[Path]:
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [
            d
            for d in dirnames
            if d not in SKIP_DIRS and not d.startswith(".") or d in {".expo"}
        ]
        # Explicitly exclude .expo too
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fname in filenames:
            yield Path(dirpath) / fname


def safe_read(path: Path, max_bytes: int = 1_500_000) -> str | None:
    try:
        if path.stat().st_size > max_bytes:
            return None
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return None


def find_line_number(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def line_snippet(lines: list[str], line_no: int) -> str:
    if 1 <= line_no <= len(lines):
        return lines[line_no - 1].strip()[:140]
    return ""


def audit_repo(root: Path) -> dict:
    findings: list[Finding] = []
    scanned_files = 0
    uses_mailto_files: list[tuple[str, int, str]] = []
    has_ios_mailto_query = False
    has_android_mailto_query = False
    has_ios_project = False
    has_android_project = False

    for path in iter_files(root):
        rel = str(path.relative_to(root))
        ext = path.suffix.lower()
        name_lower = path.name.lower()

        if name_lower in {"info.plist", "app.json", "app.config.js", "app.config.ts"}:
            text = safe_read(path)
            if text:
                if name_lower == "info.plist" or '"ios"' in text or "ios:" in text:
                    has_ios_project = True
                if "lsapplicationqueriesschemes" in text.lower() and "mailto" in text.lower():
                    has_ios_mailto_query = True
                if "android.intent.action.sendto" in text.lower() and "mailto" in text.lower():
                    has_android_mailto_query = True
            continue

        if name_lower == "androidmanifest.xml" or ("plugin" in rel.lower() and ext in {".js", ".ts"}):
            text = safe_read(path)
            if text:
                if name_lower == "androidmanifest.xml":
                    has_android_project = True
                if "sendto" in text.lower() and "mailto" in text.lower():
                    has_android_mailto_query = True
            if name_lower == "androidmanifest.xml":
                continue

        if is_test_file(path):
            continue

        if ext not in CODE_EXTS and ext not in LOCALE_EXTS:
            continue

        # Ignore huge lockfiles or package manifests
        if name_lower in {"package.json", "package-lock.json", "tsconfig.json", "composer.json"}:
            continue

        text = safe_read(path)
        if text is None:
            continue

        scanned_files += 1
        lines = text.splitlines()
        is_code = ext in CODE_EXTS
        is_locale_file = ext in LOCALE_EXTS or bool(
            re.search(r"(?:^|/)(?:i18n|locales?|translations?)/", rel, re.IGNORECASE)
        )
        is_review_context = bool(REVIEW_FILE_RE.search(rel) or REVIEW_API_RE.search(text))

        # Track native mobile mailto: usage (ignore static marketing HTML <a href="mailto:">)
        if is_code:
            for m_mail in NATIVE_MAILTO_RE.finditer(text):
                ln = find_line_number(text, m_mail.start())
                snip = line_snippet(lines, ln)
                if HTML_MAILTO_RE.search(snip) or snip.startswith(("//", "*", "/*")):
                    continue
                uses_mailto_files.append((rel, ln, snip))
                break

        # Rule 1 (P0): Explicit "5-Star" solicitation in code or locale files
        if is_review_context or is_locale_file:
            for match in FIVE_STAR_RE.finditer(text):
                ln = find_line_number(text, match.start())
                snippet = line_snippet(lines, ln)
                # Skip comments referencing policy/review history
                if snippet.startswith(("//", "*", "/*", "#")):
                    continue
                if "policy" in snippet.lower() or "never ask" in snippet.lower():
                    continue
                findings.append(
                    Finding(
                        severity="P0",
                        rule_id="POLICY_FIVE_STAR_SOLICITATION",
                        title='Explicit "5-Star" solicitation detected',
                        file=rel,
                        line=ln,
                        snippet=snippet,
                        recommendation=(
                            "Remove explicit '5-star' solicitation copy/component naming "
                            "(FTC 16 CFR Part 465 § 465.4 & Apple Guideline 5.6.1). Use neutral "
                            "phrasing such as 'Rate [App]' in Settings and invoke native OS sheets directly."
                        ),
                    )
                )
                break  # 1 representative hit per file to avoid noise

        if not is_code:
            continue

        # Rule 2 (P0): Deprecated SKStoreReviewController (iOS 18+)
        m_sk = DEPRECATED_SK_RE.search(text)
        if m_sk:
            ln = find_line_number(text, m_sk.start())
            findings.append(
                Finding(
                    severity="P0",
                    rule_id="IOS_DEPRECATED_STOREKIT_API",
                    title="Deprecated SKStoreReviewController detected",
                    file=rel,
                    line=ln,
                    snippet=line_snippet(lines, ln),
                    recommendation=(
                        "Migrate from SKStoreReviewController (deprecated in iOS 18) to "
                        "AppStore.requestReview(in:) or SwiftUI @Environment(\\.requestReview)."
                    ),
                )
            )

        # Rule 3 (P0): Review trigger inside onboarding / welcome flow
        if ONBOARDING_PATH_RE.search(rel):
            m_ob = REVIEW_API_RE.search(text)
            if m_ob:
                ln = find_line_number(text, m_ob.start())
                findings.append(
                    Finding(
                        severity="P0",
                        rule_id="POLICY_ONBOARDING_REVIEW_PROMPT",
                        title="In-app review trigger inside onboarding/welcome flow",
                        file=rel,
                        line=ln,
                        snippet=line_snippet(lines, ln),
                        recommendation=(
                            "Remove review triggers from onboarding (Apple 2026 Guideline 5.6/5.6.3 "
                            "Discovery Fraud enforcement & Apple HIG). Defer until first verified "
                            "post-onboarding Tier-1 Aha! Moment."
                        ),
                    )
                )

        # Rule 4 (P0): Potential 2-step sentiment gating modal/flow
        m_gate = SENTIMENT_GATE_RE.search(text)
        if m_gate and (REVIEW_API_RE.search(text) or REVIEW_FILE_RE.search(rel)):
            ln = find_line_number(text, m_gate.start())
            findings.append(
                Finding(
                    severity="P0",
                    rule_id="POLICY_SENTIMENT_GATING",
                    title="Potential 2-step sentiment gating pre-prompt detected",
                    file=rel,
                    line=ln,
                    snippet=line_snippet(lines, ln),
                    recommendation=(
                        "Eliminate opinion-filtering modals that route positive users to StoreKit/Play "
                        "and negative users to private feedback (Apple 5.6.1, Google Play In-App Review "
                        "API policy, FTC 16 CFR § 465.7). Use silent behavioral qualification + decoupled Settings support."
                    ),
                )
            )

        # Rule 5 (P1): Settings/Profile button invoking native requestReview() directly
        if SETTINGS_PATH_RE.search(rel):
            m_set = NATIVE_REVIEW_CALL_RE.search(text)
            if m_set and not STORE_URL_RE.search(text):
                ln = find_line_number(text, m_set.start())
                findings.append(
                    Finding(
                        severity="P1",
                        rule_id="HIG_BUTTON_BOUND_REQUEST_REVIEW",
                        title="Settings/Profile screen invokes requestReview() without Store URL",
                        file=rel,
                        line=ln,
                        snippet=line_snippet(lines, ln),
                        recommendation=(
                            "Apple HIG & Play Core prohibit binding requestReview() to manual buttons "
                            "because OS quotas cause silent no-ops. Deep-link to "
                            "'https://apps.apple.com/app/id<ID>?action=write-review' (iOS) and "
                            "'market://details?id=<PKG>' (Android)."
                        ),
                    )
                )

        # Rule 6 (P1): Aggressive cooldown or action-loop cadence in review engine
        if REVIEW_FILE_RE.search(rel):
            m_cool = SHORT_COOLDOWN_RE.search(text)
            if m_cool:
                ln = find_line_number(text, m_cool.start())
                findings.append(
                    Finding(
                        severity="P1",
                        rule_id="QUOTA_AGGRESSIVE_COOLDOWN_OR_LOOP",
                        title="Aggressive review cooldown or high-frequency retry loop detected",
                        file=rel,
                        line=ln,
                        snippet=line_snippet(lines, ln),
                        recommendation=(
                            "Short cooldowns (<=14d) or every-2-action loops exhaust Apple's 3/365 "
                            "hard cap and elevate Play uninstall rates. Use 60-120d iOS / 45-60d Android cooldowns."
                        ),
                    )
                )

        # Rule 7 (P1): Share.share coupled with review trigger without Share.sharedAction guard
        if SHARE_CALL_RE.search(text) and REVIEW_API_RE.search(text):
            if not SHARE_RESULT_CHECK_RE.search(text):
                m_sh = SHARE_CALL_RE.search(text)
                ln = find_line_number(text, m_sh.start()) if m_sh else 1
                findings.append(
                    Finding(
                        severity="P1",
                        rule_id="EDGE_UNVERIFIED_SHARE_TRIGGER",
                        title="Review trigger near Share.share() without checking Share.sharedAction",
                        file=rel,
                        line=ln,
                        snippet=line_snippet(lines, ln),
                        recommendation=(
                            "Check `result.action === Share.sharedAction` before recording an Aha! "
                            "milestone so cancelled share sheets never trigger a review prompt."
                        ),
                    )
                )

        # Rule 8 (P2): Play Store redirect in same non-Settings file as native requestReview
        if not SETTINGS_PATH_RE.search(rel):
            if NATIVE_REVIEW_CALL_RE.search(text) and STORE_URL_RE.search(text):
                m_rd = STORE_URL_RE.search(text)
                ln = find_line_number(text, m_rd.start()) if m_rd else 1
                findings.append(
                    Finding(
                        severity="P2",
                        rule_id="PLAY_POST_FLOW_REDIRECT_CHECK",
                        title="Store URL found alongside native review call in non-Settings file",
                        file=rel,
                        line=ln,
                        snippet=line_snippet(lines, ln),
                        recommendation=(
                            "Verify the app never automatically redirects to Play Store / App Store "
                            "URLs as a fallback after launchReviewFlow() / requestReview() completes "
                            "(prohibited by Google Play In-App Review guidelines)."
                        ),
                    )
                )

    # Rule 9 (P1): Native mailto: manifest declarations when mailto: is used
    if uses_mailto_files:
        first_file, first_ln, first_snip = uses_mailto_files[0]
        if has_ios_project and not has_ios_mailto_query:
            findings.append(
                Finding(
                    severity="P1",
                    rule_id="NATIVE_IOS_MISSING_MAILTO_SCHEME",
                    title="mailto: used without LSApplicationQueriesSchemes in iOS config",
                    file=first_file,
                    line=first_ln,
                    snippet=first_snip,
                    recommendation=(
                        "Add `LSApplicationQueriesSchemes: ['mailto']` to Info.plist / app.json "
                        "AND add an in-app fallback (copy email alert or feedback form) when no mail client exists."
                    ),
                )
            )
        if has_android_project and not has_android_mailto_query:
            findings.append(
                Finding(
                    severity="P1",
                    rule_id="NATIVE_ANDROID_MISSING_MAILTO_QUERY",
                    title="mailto: used without <queries> SENDTO intent in AndroidManifest",
                    file=first_file,
                    line=first_ln,
                    snippet=first_snip,
                    recommendation=(
                        "Declare `<queries><intent><action android:name='android.intent.action.SENDTO'/>"
                        "<data android:scheme='mailto'/></intent></queries>` for Android 11+ (API 30+) "
                        "and include a no-mail-client fallback."
                    ),
                )
            )

    severity_order = {"P0": 0, "P1": 1, "P2": 2}
    findings.sort(key=lambda f: (severity_order.get(f.severity, 9), f.file, f.line))

    counts = {
        "P0": sum(1 for f in findings if f.severity == "P0"),
        "P1": sum(1 for f in findings if f.severity == "P1"),
        "P2": sum(1 for f in findings if f.severity == "P2"),
    }

    return {
        "repo": str(root.resolve()),
        "scanned_files": scanned_files,
        "summary": counts,
        "status": "NO_GO_BLOCKERS" if counts["P0"] > 0 else ("NEEDS_REMEDIATION" if counts["P1"] > 0 else "CLEAN_STATIC_SCAN"),
        "findings": [asdict(f) for f in findings],
    }


def print_human_report(report: dict) -> None:
    s = report["summary"]
    print("=" * 72)
    print("Mobile Aha! Moment & In-App Review Static Audit")
    print("=" * 72)
    print(f"Target Repo   : {report['repo']}")
    print(f"Files Scanned : {report['scanned_files']}")
    print(f"Verdict       : {report['status']}")
    print(f"Findings      : P0={s['P0']} | P1={s['P1']} | P2={s['P2']}")
    print("-" * 72)

    if not report["findings"]:
        print("No static review-policy or native-manifest issues detected.")
        print("Note: Complete manual 6-Phase QA for timing, dwell, state machine & UX.")
        return

    for idx, f in enumerate(report["findings"], start=1):
        print(f"\n[{idx}] [{f['severity']}] {f['rule_id']} — {f['title']}")
        print(f"    Location : {f['file']}:{f['line']}")
        if f["snippet"]:
            print(f"    Snippet  : {f['snippet']}")
        print(f"    Fix      : {f['recommendation']}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Static auditor for mobile Aha! Moment & In-App Review architectures."
    )
    parser.add_argument("repo_path", help="Path to mobile application repository")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 if any P0 blocker is detected",
    )
    args = parser.parse_args()

    target = Path(args.repo_path)
    if not target.exists() or not target.is_dir():
        print(f"Error: repository directory not found: {target}", file=sys.stderr)
        return 2

    report = audit_repo(target)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print_human_report(report)

    if args.strict and report["summary"]["P0"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
