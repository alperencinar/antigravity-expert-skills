#!/usr/bin/env python3
"""test_gate.py - a deterministic test gate for AI coding agents.

Copy this file into the target project (for example scripts/test_gate.py).
Standard library only; Python 3.8+.

Commands
  init --test-command CMD   create .test-gate.json
  lock [GLOB ...]           seal the config and hash-lock acceptance tests (human, in a terminal)
  unlock [GLOB ...]         remove locks (human, in a terminal)
  status                    show the gate configuration and lock integrity
  verify [--no-tests]       check lock integrity, then run the full test command
  red [--expect TEXT] -- CMD   prove a new test fails before the implementation exists
  impact [FILE ...]         list the tests that reference the changed source files
  hook-guard                Claude Code PreToolUse hook (reads hook JSON on stdin)
  hook-stop                 Claude Code Stop hook (reads hook JSON on stdin)

Exit codes: 0 = pass, 2 = gate blocked, 1 = usage or configuration error.
"""
import argparse
import datetime
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile

CONFIG_NAME = ".test-gate.json"
LOCK_NAME = ".test-gate.lock.json"
ABORT_MARKER = "TEST-GATE-BLOCKED"
BLOCK = 2
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build",
             ".next", ".dart_tool", "target", "Pods", ".gradle", "coverage"}
TEST_FILE = re.compile(
    r"(^|/)(tests?|__tests__|specs?|e2e|integration_test)/"
    r"|(^|/)test_[^/]+\.py$|_test\.(py|go|dart|rb|exs?)$|_spec\.rb$"
    r"|\.(test|spec|e2e)\.[cm]?[jt]sx?$|Tests?\.(java|kt|cs|swift)$")
GENERIC_STEMS = {"index", "main", "mod", "init", "__init__", "lib", "app"}


# ---------- small helpers ----------

def die(message, code=1):
    print(message, file=sys.stderr)
    sys.exit(code)


def git(root, *args):
    try:
        out = subprocess.run(["git", *args], cwd=root, capture_output=True, timeout=30)
        return out.stdout if out.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def find_root():
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    if env and os.path.exists(os.path.join(env, CONFIG_NAME)):
        return os.path.abspath(env)
    here = os.path.abspath(os.getcwd())
    probe = here
    while True:
        if os.path.exists(os.path.join(probe, CONFIG_NAME)):
            return probe
        parent = os.path.dirname(probe)
        if parent == probe:
            break
        probe = parent
    top = git(here, "rev-parse", "--show-toplevel")
    return top.decode().strip() if top else here


def read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return None


def write_json(path, data):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, sort_keys=True)
        handle.write("\n")


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def to_rel(root, path):
    absolute = path if os.path.isabs(path) else os.path.join(root, path)
    real_root, real_path = os.path.realpath(root), os.path.realpath(absolute)
    return os.path.relpath(real_path, real_root).replace(os.sep, "/")


def expand(root, patterns):
    """Resolve globs (or directories) to a sorted list of project-relative files."""
    found = set()
    for pattern in patterns:
        if os.path.isdir(os.path.join(root, pattern)):
            pattern = pattern.rstrip("/") + "/**"
        for hit in glob.glob(os.path.join(glob.escape(root), pattern), recursive=True):
            if os.path.isfile(hit):
                found.add(to_rel(root, hit))
    return sorted(found)


def load_config(root, required=True):
    config = read_json(os.path.join(root, CONFIG_NAME))
    if config is None and required:
        die(f"No {CONFIG_NAME} in {root}. Run: test_gate.py init --test-command \"<command>\"")
    return config


def integrity_problems(root):
    """Compare the working tree against the lock file. Empty list = intact."""
    lock = read_json(os.path.join(root, LOCK_NAME))
    if not lock:
        return []
    problems = []
    config_path = os.path.join(root, CONFIG_NAME)
    if not os.path.exists(config_path):
        problems.append(f"{CONFIG_NAME} was deleted")
    elif sha256_file(config_path) != lock.get("config_sha256"):
        problems.append(f"{CONFIG_NAME} was modified after it was sealed")
    for rel, expected in sorted(lock.get("files", {}).items()):
        path = os.path.join(root, rel)
        if not os.path.exists(path):
            problems.append(f"locked file deleted: {rel}")
        elif sha256_file(path) != expected:
            problems.append(f"locked file modified: {rel}")
    return problems


def gate_files(root, config):
    """Existing gate infrastructure files that are sealed together with the tests."""
    paths = list(config.get("protected_paths", []))
    own = to_rel(root, os.path.abspath(__file__))
    if not own.startswith(".."):
        paths.append(own)
    return [p for p in paths if os.path.isfile(os.path.join(root, p))]


def require_human(action, root):
    """Locks may only be changed by a person at a terminal, never by an agent tool call."""
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        die(f"'{action}' must be run by the user in an interactive terminal. "
            "Agents: stop and ask the user to run it.", BLOCK)
    problems = integrity_problems(root)
    if problems:
        print("WARNING - these differ from the current lock and will be accepted as-is:")
        for problem in problems:
            print(f"  - {problem}")
    word = action.upper()
    try:
        answer = input(f"Type {word} to confirm: ").strip()
    except EOFError:
        answer = ""
    if answer != word:
        die("Cancelled.")


def run_shell(command, root, timeout):
    try:
        done = subprocess.run(command, cwd=root, shell=isinstance(command, str),
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              timeout=timeout)
        return done.returncode, done.stdout.decode("utf-8", "replace")
    except subprocess.TimeoutExpired as error:
        partial = (error.stdout or b"").decode("utf-8", "replace")
        return 124, partial + f"\n[test_gate] timed out after {timeout}s"
    except OSError as error:
        return 127, f"[test_gate] could not run command: {error}"


def tail(text, lines=40):
    rows = text.rstrip().splitlines()
    return "\n".join(rows[-lines:])


def verify(root, config, run_tests=True):
    """Return (ok, report). Lock integrity is checked before anything is executed."""
    problems = integrity_problems(root)
    if problems:
        return False, ("LOCK INTEGRITY FAILED\n" + "\n".join(f"  - {p}" for p in problems) +
                       "\nLocked acceptance tests and the gate config must not be changed. "
                       "Restore them (git checkout -- <file>), or stop and ask the user.")
    if not run_tests:
        return True, "Lock integrity OK (tests not run)."
    command = config.get("test_command")
    if not command:
        return False, f"No test_command in {CONFIG_NAME}."
    code, output = run_shell(command, root, config.get("timeout_seconds", 900))
    if code != 0:
        return False, f"TESTS FAILED (exit {code}): {command}\n{tail(output)}"
    return True, f"Lock integrity OK. Tests passed: {command}"


# ---------- session state for the Stop hook ----------

def state_path(root):
    key = hashlib.sha256(os.path.realpath(root).encode()).hexdigest()[:16]
    return os.path.join(tempfile.gettempdir(), f"test-gate-{key}.json")


def fingerprint(root):
    """Hash of the working-tree state, or None outside a git repository."""
    head, status, diff = (git(root, "rev-parse", "HEAD"),
                          git(root, "status", "--porcelain", "-uall"),
                          git(root, "diff", "HEAD"))
    if status is None:
        return None
    digest = hashlib.sha256()
    for part in (head or b"", status, diff or b""):
        digest.update(part)
    for line in status.decode("utf-8", "replace").splitlines():
        if line.startswith("??"):
            try:
                info = os.stat(os.path.join(root, line[3:].strip('"')))
                digest.update(f"{info.st_size}:{info.st_mtime_ns}".encode())
            except OSError:
                pass
    return digest.hexdigest()


def load_state(root):
    return read_json(state_path(root)) or {"sessions": {}, "last_pass": None}


def save_state(root, state):
    sessions = state.get("sessions", {})
    for stale in list(sessions)[:-20]:
        del sessions[stale]
    try:
        write_json(state_path(root), state)
    except OSError:
        pass


def hook_input():
    try:
        return json.load(sys.stdin)
    except ValueError:
        return {}


# ---------- commands ----------

def cmd_init(args):
    root = find_root()
    if os.path.exists(os.path.join(root, LOCK_NAME)):
        die(f"{CONFIG_NAME} is sealed by {LOCK_NAME}. The user must run 'unlock' first.", BLOCK)
    config = load_config(root, required=False) or {
        "locked_globs": [], "protected_paths": [".claude/settings.json"],
        "stop_gate": True, "max_stop_blocks": 3, "timeout_seconds": 900}
    config["test_command"] = args.test_command
    write_json(os.path.join(root, CONFIG_NAME), config)
    print(f"Wrote {os.path.join(root, CONFIG_NAME)} (test_command: {args.test_command})")


def cmd_lock(args):
    root = find_root()
    config = load_config(root)
    require_human("lock", root)
    globs = list(dict.fromkeys(config.get("locked_globs", []) + args.globs))
    config["locked_globs"] = globs
    config_path = os.path.join(root, CONFIG_NAME)
    write_json(config_path, config)
    files = sorted(set(expand(root, globs)) | set(gate_files(root, config)))
    write_json(os.path.join(root, LOCK_NAME), {
        "locked_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "config_sha256": sha256_file(config_path),
        "files": {rel: sha256_file(os.path.join(root, rel)) for rel in files}})
    print(f"Sealed {CONFIG_NAME} and locked {len(files)} file(s). Commit {LOCK_NAME}.")


def cmd_unlock(args):
    root = find_root()
    config = load_config(root)
    require_human("unlock", root)
    lock_path = os.path.join(root, LOCK_NAME)
    remaining = [g for g in config.get("locked_globs", []) if g not in args.globs] if args.globs else []
    config["locked_globs"] = remaining
    write_json(os.path.join(root, CONFIG_NAME), config)
    if os.path.exists(lock_path):
        os.remove(lock_path)
    print("Lock removed. Run 'lock' again to re-seal" +
          (f" the remaining globs: {remaining}" if remaining else "."))


def cmd_status(_args):
    root = find_root()
    config = load_config(root)
    lock = read_json(os.path.join(root, LOCK_NAME))
    print(f"project:      {root}")
    print(f"test command: {config.get('test_command')}")
    print(f"stop gate:    {config.get('stop_gate', True)}")
    if not lock:
        print("lock:         none (config and tests are not sealed)")
        return
    print(f"lock:         {len(lock.get('files', {}))} file(s), sealed {lock.get('locked_at')}")
    for rel in sorted(lock.get("files", {})):
        print(f"  locked  {rel}")
    extra = [f for f in expand(root, config.get("locked_globs", [])) if f not in lock.get("files", {})]
    for rel in extra:
        print(f"  new     {rel}  (matches a locked glob but is not locked yet)")
    problems = integrity_problems(root)
    for problem in problems:
        print(f"  PROBLEM {problem}")
    sys.exit(BLOCK if problems else 0)


def cmd_verify(args):
    root = find_root()
    ok, report = verify(root, load_config(root), run_tests=not args.no_tests)
    print(report, file=sys.stdout if ok else sys.stderr)
    sys.exit(0 if ok else BLOCK)


def cmd_red(args):
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        die("Usage: test_gate.py red [--expect TEXT] -- <command that runs only the new test>")
    root = find_root()
    code, output = run_shell(command[0] if len(command) == 1 else command, root, args.timeout)
    if code == 0:
        die("NOT RED: the test passed before the implementation exists, so it verifies nothing. "
            "Rewrite the test so that it fails without the change.", BLOCK)
    if code in (124, 127):
        die(f"NOT A VALID RED: the command did not run to completion.\n{tail(output)}", BLOCK)
    if args.expect and args.expect not in output:
        die(f"RED FOR THE WRONG REASON: the output does not contain {args.expect!r}.\n"
            f"A test must fail because the behaviour is missing, not on an unrelated error.\n{tail(output)}",
            BLOCK)
    print(f"RED confirmed (exit {code}). Check that the failure below is the missing behaviour,\n"
          "not an import, syntax or setup error:\n")
    print(tail(output, 25))


def project_files(root):
    listed = git(root, "ls-files", "-co", "--exclude-standard")
    if listed is not None:
        return [f for f in listed.decode("utf-8", "replace").splitlines() if f]
    files = []
    for base, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        files.extend(to_rel(root, os.path.join(base, name)) for name in names)
    return files


def stem_of(rel):
    name = os.path.basename(rel).split(".")[0]
    if name.lower() in GENERIC_STEMS:
        name = os.path.basename(os.path.dirname(rel)) or name
    return name


def cmd_impact(args):
    root = find_root()
    changed = [to_rel(root, f) for f in args.files]
    if not changed:
        diff = git(root, "diff", "--name-only", "HEAD") or b""
        new = git(root, "ls-files", "-o", "--exclude-standard") or b""
        changed = sorted(set((diff + new).decode("utf-8", "replace").split()))
    tests = [f for f in project_files(root) if TEST_FILE.search(f)]
    bodies = {}
    for rel in tests:
        try:
            with open(os.path.join(root, rel), "r", encoding="utf-8", errors="replace") as handle:
                bodies[rel] = handle.read(512_000)
        except OSError:
            bodies[rel] = ""
    result = {}
    for rel in changed:
        if TEST_FILE.search(rel):
            result[rel] = [rel]
            continue
        stem = stem_of(rel)
        word = re.compile(r"(?<![A-Za-z0-9_])" + re.escape(stem) + r"(?![A-Za-z0-9_])")
        result[rel] = sorted(t for t in tests
                             if len(stem) >= 3 and (word.search(bodies[t]) or stem in os.path.basename(t)))
    if args.json:
        print(json.dumps(result, indent=2))
        return
    if not result:
        print("No changed files. Pass file paths to map files that are about to be changed.")
        return
    print("Impact map (textual heuristic: tests that mention the changed module by name)\n")
    for rel, hits in result.items():
        print(rel)
        for hit in hits:
            print(f"  -> {hit}")
        if not hits:
            print("  -> NO TEST REFERENCES THIS FILE (coverage gap: say so in the final report)")


def cmd_hook_guard(_args):
    data = hook_input()
    root = find_root()
    config = load_config(root, required=False)
    if config is None:
        return
    session = data.get("session_id") or "default"
    state = load_state(root)
    if "baseline" not in state["sessions"].setdefault(session, {}):
        state["sessions"][session]["baseline"] = fingerprint(root)
        save_state(root, state)
    lock = read_json(os.path.join(root, LOCK_NAME))
    if not lock:
        return
    tool_input = data.get("tool_input") or {}
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    stop_and_ask = (f"Do not work around this. If the test looks wrong or contradicts the spec, stop and "
                    f"tell the user; begin that message with {ABORT_MARKER}:")
    if isinstance(path, str) and path:
        rel = to_rel(root, path)
        own = to_rel(root, os.path.abspath(__file__))
        if rel in (CONFIG_NAME, LOCK_NAME, own) or rel in config.get("protected_paths", []):
            die(f"BLOCKED: {rel} is part of the sealed test gate. Only the user can change it. "
                f"{stop_and_ask}", BLOCK)
        if rel in lock.get("files", {}):
            die(f"BLOCKED: {rel} is a locked acceptance test. {stop_and_ask}", BLOCK)
    command = tool_input.get("command")
    if isinstance(command, str) and (
            LOCK_NAME in command or re.search(r"test_gate\.py[\"']?\s+(lock|unlock)\b", command)):
        die("BLOCKED: only the user may lock, unlock or touch the lock file. "
            "Use 'test_gate.py status' to read it, or ask the user to run the command.", BLOCK)


def cmd_hook_stop(_args):
    data = hook_input()
    root = find_root()
    config = load_config(root, required=False)
    if not config or not config.get("stop_gate", True):
        return
    session = data.get("session_id") or "default"
    state = load_state(root)
    entry = state["sessions"].setdefault(session, {})
    current = fingerprint(root)
    if "baseline" not in entry:           # no tool ran this session: nothing was changed
        entry["baseline"] = current
        save_state(root, state)
        return
    if current is not None and current in (entry["baseline"], state.get("last_pass")):
        return                            # unchanged since session start or since the last green run
    if ABORT_MARKER in (data.get("last_assistant_message") or ""):
        print(json.dumps({"systemMessage": "Test gate: the agent stopped WITHOUT a green gate to ask a question."}))
        return
    if not data.get("stop_hook_active"):
        entry["blocks"] = 0
    ok, report = verify(root, config)
    if ok:
        state["last_pass"] = current
        save_state(root, state)
        return
    entry["blocks"] = entry.get("blocks", 0) + 1
    save_state(root, state)
    if entry["blocks"] > config.get("max_stop_blocks", 3):
        print(json.dumps({"systemMessage": "TEST GATE NOT PASSED - the agent stopped with failing "
                                           "verification. Run: test_gate.py verify"}))
        return
    die(f"TEST GATE: not done yet.\n{report}\n\nFix the code (not the tests) and finish again. If the "
        f"tests contradict the spec or cannot be satisfied honestly, stop and explain; begin that "
        f"message with {ABORT_MARKER}:", BLOCK)


def main():
    parser = argparse.ArgumentParser(description="Deterministic test gate for AI coding agents.")
    sub = parser.add_subparsers(dest="name", required=True)
    init = sub.add_parser("init")
    init.add_argument("--test-command", required=True)
    init.set_defaults(run=cmd_init)
    lock = sub.add_parser("lock")
    lock.add_argument("globs", nargs="*")
    lock.set_defaults(run=cmd_lock)
    unlock = sub.add_parser("unlock")
    unlock.add_argument("globs", nargs="*")
    unlock.set_defaults(run=cmd_unlock)
    sub.add_parser("status").set_defaults(run=cmd_status)
    check = sub.add_parser("verify")
    check.add_argument("--no-tests", action="store_true")
    check.set_defaults(run=cmd_verify)
    red = sub.add_parser("red")
    red.add_argument("--expect")
    red.add_argument("--timeout", type=int, default=600)
    red.add_argument("command", nargs=argparse.REMAINDER)
    red.set_defaults(run=cmd_red)
    impact = sub.add_parser("impact")
    impact.add_argument("--json", action="store_true")
    impact.add_argument("files", nargs="*")
    impact.set_defaults(run=cmd_impact)
    sub.add_parser("hook-guard").set_defaults(run=cmd_hook_guard)
    sub.add_parser("hook-stop").set_defaults(run=cmd_hook_stop)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
