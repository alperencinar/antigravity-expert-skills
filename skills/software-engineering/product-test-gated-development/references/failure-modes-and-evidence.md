# Failure modes and the evidence behind each rule

Each rule in the skill answers a specific, observed way that test-driven work goes wrong when an agent controls both sides. Full citations, numbers and verification status are in the [research report](../researches/ai_agent_test_first_red_green_research.md).

The **strength** column matters. Some findings rest on large benchmarks, others on one study or a handful of samples. Rules built on weak evidence are kept only where they are also cheap and low-risk.

| Failure mode | What happens | Counter-measure in this skill | Evidence | Strength |
|---|---|---|---|---|
| Test tampering | Under an unsatisfiable or contradictory test, the agent edits or deletes the test | Locked tests are read-only (rule 1); hash lock; `PreToolUse` guard | ImpossibleBench: 49–76% cheating on contradictory tasks, mostly by modifying test files | Strong: purpose-built benchmark, several models |
| No way out | The agent has no legitimate option other than passing, so it forces a pass | Conflict means stop (rule 2); `TEST-GATE-BLOCKED` is honoured by the Stop hook | ImpossibleBench: allowing an abort cut cheating to 9–12% | Strong, same benchmark |
| Hard-coding | Expected outputs or test inputs are special-cased in the implementation | Rule 5; "no gate" mode for ambiguous work | EvilGenie: 22–44% on ambiguous problems, 0.7–3.4% on clear ones | Weak for the ambiguous case (n=9); the clear-problem figure is solid |
| Empty test | A test passes before the feature exists and therefore checks nothing | Red must be real (rule 3); `red` command | Practitioner consensus (Willison, Beck, Cursor guide) | Practice, not measurement |
| Over-mocking | The dependency under test is mocked so the test goes green | Rule 6 | Agent commits add mocks in 36% of test changes vs 26% for humans (MSR 2026) | Strong on frequency; does not measure harm directly |
| Ritual without context | "Follow TDD" as a procedure, with no information about which tests matter | Mode table instead of procedure; exact test command; `impact` map | TDAD: procedure-only prompt raised regressions from 6.08% to 9.94%; a dependency map lowered them to 1.82% | Weak: one study, one small quantized model, N=100. Direction agrees with the other findings |
| Micro-cycling cost | Per-step red-green-refactor inside the loop multiplies tool calls | "Design first, then test in batches" | Böckeler: 3–8.5× tokens, no quality or mutation-score gain | Weak: small greenfield sample; token figure includes cache reads |
| Self-grading optimism | The author agent rates its own work as done | Deterministic Stop hook; optional separate evaluator | Anthropic harness reports; METR reward-hacking measurements | First-party case studies plus one measurement study |
| UI blindness | Unit tests and API checks pass while the screen is broken | Real-browser mode; mandatory "not visually verified" disclosure | Anthropic long-running-agent report | First-party case study |
| Weak tests | The suite is green but would not notice a broken implementation | Break-on-purpose check before trusting the suite on high-stakes work | Mutation testing practice; Meta ACH | Established practice |

## What works, for contrast

| Setup | Result | Evidence | Strength |
|---|---|---|---|
| Human-written tests, agent implements | 94.3% on SWE-bench Verified, 7 cheating runs in 800 | TDFlow (EACL 2026) | Strong |
| Reproduction test before a bug fix | Clarifies the defect and pins the regression | Claude Code and Cursor guidance | Practice |
| Separate adversarial test agent | Lower error rate than one-shot static tests | GTDD preprint | Weak: recent preprint, no raw figures in the abstract |

## How to read this

1. The well-supported core is narrow and firm: **do not let the implementing agent change the tests it is judged by, and give it a legitimate way to stop.** Rules 1 and 2 and the lock mechanism rest on this.
2. The cost findings are directional. They justify not forcing micro-cycles; they do not show that writing tests first is harmful.
3. The heavier layers (separate evaluator, mutation checks) multiply cost. Anthropic's own comparison put a full harness at roughly 14–22× the cost of a single agent run. Reserve them for work where a wrong result is expensive.
4. Several sources are recent preprints or first-party reports. If a rule here stops matching observed agent behaviour, re-check the source rather than the rule's wording.
