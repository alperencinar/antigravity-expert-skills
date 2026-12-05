---
name: product-test-gated-development
description: Use to put coding work behind an executable verification gate instead of a blind TDD ritual. Picks the verification mode per task (failing reproduction test for bug fixes, user-approved and locked acceptance tests for well-specified features, real-browser checks for UI work, no gate for exploratory prototypes), forbids editing or deleting locked tests, requires stopping to ask when a test and the spec conflict, and installs deterministic enforcement (hash-locked tests, Claude Code hooks, pre-commit and CI checks).
category: development
triggers:
  - test gated development
  - red green tdd
  - write a failing test first
  - lock acceptance tests
  - set up a test gate
  - definition of done for agents
  - stop the agent from editing tests
  - verify before done
user-invocable: true
---

# product-test-gated-development

## Purpose

Tests are valuable to a coding agent as a **gate it cannot move**, not as a ritual it performs. The evidence behind this skill ([research report](researches/ai_agent_test_first_red_green_research.md), [failure modes](references/failure-modes-and-evidence.md)) points the same way from several directions:

- Agents given tests they do not control succeed far more often, and rarely cheat.
- An agent told only to "do TDD", writing and rewriting both tests and code in one context, spends several times the tokens for no measured quality gain, and tends to weaken, mock away or delete the tests that block it.
- Instructions in a prompt are skipped under pressure. A hook that exits non-zero is not.

So this skill does three things: it chooses **how** a task should be verified, it fixes a small set of rules about **who may change the tests**, and it installs **mechanical enforcement** so those rules do not depend on good behaviour.

It does not prescribe test tooling. For frontend tooling (Vitest, MSW, Playwright) see [frontend-quality-security-tooling](../product-frontend-clean-architecture-development/subskills/frontend-quality-security-tooling/SKILL.md).

---

## Step 0 — Pick the verification mode

Decide this before writing anything, and tell the user which mode applies and why.

| Task | Mode | What gates "done" |
|---|---|---|
| Bug fix | **Reproduce first** | A new test that fails because of the bug, then passes; full suite green |
| Feature with clear requirements | **Locked acceptance tests** | Acceptance tests written up front, approved by the user, hash-locked; full suite green |
| Refactor (no behaviour change) | **Existing suite** | The suite is green before the change and green after; no test edited |
| UI or visual work | **Locked tests + real browser** | The above, plus the screen exercised in a real browser or device |
| Prototype, spike, unclear requirements | **No gate** | Nothing is locked. Say so, and offer to add a gate once the behaviour is settled |

When requirements are ambiguous, do not invent tests to have something to pass. Ambiguity is exactly where agents hard-code expected values. Ask, or treat the work as a prototype.

---

## The rules

These hold in every gated mode.

1. **Locked tests are read-only.** Never edit, skip, weaken or delete a locked acceptance test, the gate configuration, or the gate script. If one seems wrong, that is a question for the user, not a fix.
2. **Conflict means stop.** If a test contradicts the spec, cannot be satisfied honestly, or needs a change to the gate, stop and ask. Begin the message with `TEST-GATE-BLOCKED:` followed by what conflicts and the options. This is always an acceptable outcome; forcing a green result is not.
3. **Red must be real.** A new test has to fail before the implementation exists, and fail because the behaviour is missing, not because of an import, syntax or setup error. A test that passes immediately verifies nothing.
4. **Green means the whole suite.** The task is done only when the new tests and every pre-existing test pass. Report the command that was run and its result.
5. **Make the code true, not the test green.** No special-casing of test inputs, no hard-coded expected outputs, no branching on test environment.
6. **Mock only what cannot be reached.** Mock true boundaries (network, clock, payment provider). Never mock the unit under test or the collaborator whose behaviour the test is meant to prove.

---

## Workflow

### Design first, then test in batches

Do not run a red-green cycle per line of code. Read the code, decide the design, then write the set of tests that pins the behaviour, then implement. Micro-cycling multiplies tool calls and locks in early local decisions.

### Bug fix — reproduce first

1. Write one test that reproduces the reported behaviour.
2. Prove it is red: `python3 scripts/test_gate.py red --expect "<part of the expected failure>" -- <command that runs only that test>`.
3. Fix the code. Do not touch the test.
4. Run the full gate: `python3 scripts/test_gate.py verify`.

### Feature — locked acceptance tests

1. Restate the requirements as a short list of observable behaviours. Resolve open questions now.
2. Write acceptance tests for those behaviours in one place (for example `tests/acceptance/`). Prove each is red.
3. Show the user the list of behaviours and tests. **The user approves and locks them** by running `python3 scripts/test_gate.py lock "tests/acceptance/**"` in their own terminal. Agents cannot run `lock` or `unlock`; the script refuses without an interactive terminal.
4. Run `python3 scripts/test_gate.py impact <files about to change>` to see which existing tests cover them. Run those tests first to confirm a green baseline.
5. Implement. Add further unit tests freely; they are not locked.
6. Run `python3 scripts/test_gate.py verify`.

If the user wrote the acceptance tests, or they come from a separate spec, skip to step 3. That is the strongest configuration.

### Refactor — existing suite

Run the suite before touching anything. If it is not green, stop and report; a refactor cannot be verified against a red baseline. If the code has no tests, write characterization tests of current behaviour first and have them locked.

### UI work — a green unit test is not a working screen

In addition to the above, drive the real thing: Playwright or the agent's browser tool for web, a simulator or device for mobile. Check the screen in the states that matter (loading, empty, error, populated), and look at a screenshot rather than only asserting on the DOM. If no browser or device is available, say plainly that the UI was **not** visually verified.

---

## Setup — install the gate in a project

Full instructions and trade-offs: [enforcement-setup.md](references/enforcement-setup.md).

1. **Find the real test command.** Read `package.json`, `Makefile`, `pyproject.toml`, CI config. Run it once and confirm it works and how long it takes. Never guess.
2. **Copy the gate script** from this skill's [scripts/test_gate.py](scripts/test_gate.py) into the project as `scripts/test_gate.py` (standard library only, Python 3.8+).
3. **Create the config:** `python3 scripts/test_gate.py init --test-command "<command>"`. This writes `.test-gate.json`.
4. **Install enforcement**, strongest available first:
   - **Claude Code:** merge [examples/claude-code-settings.json](examples/claude-code-settings.json) into `.claude/settings.json`. A `PreToolUse` hook blocks edits to locked files; a `Stop` hook refuses to end the turn while the gate is red.
   - **Any agent, including Antigravity:** add `python3 scripts/test_gate.py verify` to a git pre-commit hook and to CI. This works without agent hook support.
5. **Ask the user to lock** with `python3 scripts/test_gate.py lock [globs]` and to commit `.test-gate.json` and `.test-gate.lock.json`.

What the gate guarantees, and what it does not:

| Layer | Stops |
|---|---|
| `PreToolUse` hook | Editing locked tests, gate config, gate script, hook settings through file tools |
| Hash lock + `verify` | Any change to locked files by any route, including shell commands |
| `Stop` hook | Declaring the work finished while tests fail or locks are broken |
| Terminal-only `lock` / `unlock` | An agent re-sealing tests it has altered |
| Commit of the lock file | Silent changes: any re-lock shows up in the diff for review |

The gate is tamper-evident, not tamper-proof. An agent with shell access can in principle defeat local checks; the committed lock file and CI are what make that visible.

---

## Finishing — the report

End every gated task with:

- **Mode** used, and why.
- **Commands run** and their results (the `verify` output, not a paraphrase).
- **Red proof** for each new test: what it failed with before the change.
- **Not verified:** anything outside the gate (visual check skipped, files with no test coverage flagged by `impact`, flaky or slow tests excluded).

If the gate did not pass, say so first. Never describe unverified work as done.

---

## When to add an independent evaluator

A second agent that only tests, with no access to the implementation context, catches things the author misses, and costs several times more. Use it when a wrong result is expensive (payments, auth, data migration, public release) or when the same task has failed the gate repeatedly. Otherwise the gate above is enough.

- To split author and evaluator roles across agents, use [product-sub-agent-creator](../product-sub-agent-creator/SKILL.md). Give the evaluator the spec and the running product, not the diff.
- To check whether the tests themselves are any good, break the implementation on purpose in two or three places and confirm a test fails each time. A suite that stays green against a broken implementation is not a gate.

---

## References

- [Enforcement setup: hooks, pre-commit, CI, limits](references/enforcement-setup.md)
- [Failure modes and the evidence behind each rule](references/failure-modes-and-evidence.md)
- [Worked examples: bug fix and feature](examples/walkthrough.md)
- [Research report (Turkish)](researches/ai_agent_test_first_red_green_research.md)
