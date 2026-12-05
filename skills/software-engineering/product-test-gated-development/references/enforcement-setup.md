# Enforcement setup

A rule written in a prompt is a request. This file describes how to turn the rules of the skill into checks that run whether or not the agent remembers them.

## Files the gate adds to a project

| File | Purpose | Commit it? |
|---|---|---|
| `scripts/test_gate.py` | The gate itself (copied from this skill) | Yes |
| `.test-gate.json` | Test command, locked globs, protected paths, Stop-gate options | Yes |
| `.test-gate.lock.json` | SHA-256 of every locked file and of the config | Yes |
| `.claude/settings.json` | Claude Code hook wiring | Yes |

Session state for the Stop hook is kept in the system temp directory, not in the repository.

## `.test-gate.json`

```json
{
  "test_command": "npm test",
  "locked_globs": ["tests/acceptance/**"],
  "protected_paths": [".claude/settings.json"],
  "stop_gate": true,
  "max_stop_blocks": 3,
  "timeout_seconds": 900
}
```

- `test_command` runs through the shell from the project root. It must exit non-zero on failure.
- `locked_globs` is filled in by `lock`. Directories are accepted and mean everything beneath them.
- `protected_paths` are files that are sealed along with the tests. The gate script protects itself automatically. Remove `.claude/settings.json` from the list before locking if the agent is expected to edit project settings.
- `stop_gate: false` turns off the Stop hook while keeping locks, `verify` and CI.
- `max_stop_blocks` is how many times in a row the Stop hook sends the agent back before letting it stop with a visible warning.

## Commands

| Command | Who runs it | What it does |
|---|---|---|
| `init --test-command CMD` | Agent or user | Creates the config. Refused once the config is sealed |
| `lock [GLOB ...]` | **User only**, in a terminal | Seals the config, hashes the locked files. Lists any pending changes it would accept, then asks for the word `LOCK` |
| `unlock [GLOB ...]` | **User only**, in a terminal | Removes the lock so tests can be changed; run `lock` again afterwards |
| `status` | Anyone | Shows locked files, new files matching a locked glob, and integrity problems |
| `verify [--no-tests]` | Anyone, CI, hooks | Checks lock integrity, then runs the test command. Exit 2 on failure |
| `red [--expect TEXT] -- CMD` | Agent | Runs one test and requires it to fail. With `--expect`, the output must contain the given text |
| `impact [FILE ...]` | Agent | Lists the test files that mention each changed source file |

`lock` and `unlock` refuse to run without an interactive terminal. That is deliberate: the person who approved the tests is the only one who can change what "approved" means.

## Layer 1 — Claude Code hooks

Merge [`examples/claude-code-settings.json`](../examples/claude-code-settings.json) into the project's `.claude/settings.json`.

**`PreToolUse` → `hook-guard`.** Runs before every `Edit`, `Write` and `Bash` call. Once a lock exists it exits 2 (which blocks the call and returns the message to the agent) when:

- the target file is a locked test, the gate config, the lock file, the gate script, or a protected path;
- a shell command runs `test_gate.py lock` / `unlock` or names the lock file.

It does not try to parse arbitrary shell commands for writes to locked tests. Those are caught by the next layer.

**`Stop` → `hook-stop`.** Runs when the agent is about to end its turn. It exits 2 (the turn continues, with the failure output as the reason) when lock integrity is broken or the test command fails. It lets the turn end without running anything when:

- no tool was used in the session, or the working tree is identical to how the session found it (questions and read-only turns are never blocked, and a suite that was already red is not blamed on the agent);
- the working tree is identical to the last state that passed.

It lets the turn end **with a warning shown to the user** when:

- the agent's final message contains `TEST-GATE-BLOCKED`, the marker for "I am stopping to ask because the gate cannot be satisfied honestly";
- the agent has already been sent back `max_stop_blocks` times in a row.

Facts about Claude Code hooks this relies on (checked against the hooks reference on 2026-12-05; re-check if behaviour differs):

- `PreToolUse` takes a `matcher` on tool name; `Stop` takes none.
- Exit code 2 blocks the tool call (`PreToolUse`) or prevents stopping (`Stop`); stderr is given to the agent. Other non-zero codes do not block.
- Hook input arrives as JSON on stdin: `session_id`, `tool_name`, `tool_input.file_path` (absolute), `tool_input.command`, and for `Stop`, `stop_hook_active` and `last_assistant_message`.
- `timeout` is in seconds. Set the Stop hook's timeout above the suite's run time.
- Claude Code itself ends the turn after a Stop hook has continued it eight times in a row.
- `MultiEdit` and `NotebookEdit` were not in the documented matcher list at that date. Add them to the matcher if the project's tool set includes them.

## Layer 2 — git pre-commit (any agent)

```sh
#!/bin/sh
# .git/hooks/pre-commit  (or the equivalent in husky / lefthook / pre-commit)
python3 scripts/test_gate.py verify || {
  echo "Test gate failed. Commit refused." >&2
  exit 1
}
```

This is the main local enforcement for runtimes without hook support. For Antigravity, this skill ships no verified hook configuration; use pre-commit and CI, and wire `hook-guard` / `hook-stop` equivalents only if the runtime documents a compatible mechanism.

## Layer 3 — CI

```yaml
- name: Test gate
  run: python3 scripts/test_gate.py verify
```

Also require human review for changes to `.test-gate.json`, `.test-gate.lock.json`, `scripts/test_gate.py` and the locked test directories (for example with CODEOWNERS). CI is the layer an agent on a developer machine cannot switch off.

## Slow suites

The Stop hook runs the whole test command. If that takes more than a couple of minutes:

- point `test_command` at the fast tier (unit + acceptance) and run the slow tier in CI, **and say in the final report that the slow tier was not run locally**; or
- set `stop_gate: false` and rely on an explicit `verify` before finishing plus CI.

Do not shorten the suite by excluding the locked acceptance tests.

## Limits

- **Tamper-evident, not tamper-proof.** An agent with a shell can edit files outside the file tools, fake a terminal, or rewrite the lock. The hash lock makes edits fail `verify`; the committed lock file makes a re-lock visible in the diff; CI makes it visible to someone other than the agent. No local check does more than that.
- **`impact` is a text heuristic.** It lists test files that mention a changed module's name. It misses indirect dependencies and reports coincidental name matches. Treat an empty result as "no known coverage", not as "safe to change".
- **`red --expect` proves a string appeared, not that the reason is right.** Read the failure.
- **Outside git**, the Stop hook cannot tell whether anything changed, so it runs the suite whenever a tool was used in the session.
