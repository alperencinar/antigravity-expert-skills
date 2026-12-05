# product-test-gated-development

Puts coding work behind a verification gate the agent cannot move, instead of asking it to "do TDD".

## What it does

- **Chooses the verification mode per task:** a failing reproduction test for bug fixes, user-approved and locked acceptance tests for well-specified features, the existing suite for refactors, a real-browser check for UI work, and no gate for prototypes.
- **Fixes who may change the tests:** locked tests are read-only for the agent; when a test and the spec conflict, the agent stops and asks.
- **Installs enforcement:** a hash lock on acceptance tests, Claude Code hooks that block edits to locked files and refuse to finish while the gate is red, plus pre-commit and CI checks that work with any agent.

## How to use it

Ask the agent, for example:

> "Set up a test gate for this project."
> "Fix this bug with a failing test first."
> "Build this feature against locked acceptance tests."

The one step that is always yours: after reviewing the acceptance tests, run this in your own terminal.

```bash
python3 scripts/test_gate.py lock "tests/acceptance/**"
```

The agent cannot run `lock` or `unlock`; the script refuses without an interactive terminal.

## Contents

| Path | What it is |
|---|---|
| [SKILL.md](SKILL.md) | Mode table, rules, workflows, setup steps, report format |
| [scripts/test_gate.py](scripts/test_gate.py) | The gate: `init`, `lock`, `unlock`, `status`, `verify`, `red`, `impact`, and the two hook entry points. Standard library only |
| [examples/claude-code-settings.json](examples/claude-code-settings.json) | Hook configuration to merge into `.claude/settings.json` |
| [examples/walkthrough.md](examples/walkthrough.md) | A bug fix and a UI feature, end to end |
| [references/enforcement-setup.md](references/enforcement-setup.md) | Config reference, each enforcement layer, slow suites, limits |
| [references/failure-modes-and-evidence.md](references/failure-modes-and-evidence.md) | Why each rule exists and how strong the evidence is |
| [researches/](researches/ai_agent_test_first_red_green_research.md) | The underlying research report (Turkish) |

## Limits

The gate is tamper-evident, not tamper-proof. Hooks are verified for Claude Code only; for Antigravity and other agents, rely on the pre-commit and CI layers. `impact` is a text heuristic, not a dependency graph.
