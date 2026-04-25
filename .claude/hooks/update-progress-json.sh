#!/bin/bash
# v2 §4 state sync + Appendix M.7: keep .claude/state/progress.json current.
# PostToolUse(Write|Edit): refresh last_commit (HEAD SHA) and last_session_end (UTC ISO).
# Non-blocking: state sync must never interrupt the session — always exit 0.
INPUT=$(cat)  # consume stdin even if unused, to avoid SIGPIPE upstream

PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$(pwd)}"
PROGRESS="$PROJECT_DIR/.claude/state/progress.json"

[ -f "$PROGRESS" ] || exit 0

bash "$(dirname "$0")/_lib/python3.sh" - "$PROJECT_DIR" "$PROGRESS" <<'PYEOF' 2>/dev/null || true
import json, subprocess, sys, datetime

project_dir, progress_path = sys.argv[1], sys.argv[2]

try:
    with open(progress_path) as f:
        state = json.load(f)
    if not isinstance(state, dict):
        raise ValueError("progress.json root is not an object")
except Exception:
    # Corrupt or unexpected shape: leave the file untouched, let the user fix it.
    sys.exit(0)

try:
    sha = subprocess.check_output(
        ["git", "-C", project_dir, "rev-parse", "HEAD"],
        stderr=subprocess.DEVNULL,
    ).decode().strip()
    state["last_commit"] = sha
except Exception:
    # Not a git repo yet, or HEAD unreachable: preserve prior value.
    pass

state["last_session_end"] = datetime.datetime.utcnow().isoformat(timespec="seconds") + "Z"

with open(progress_path, "w") as f:
    json.dump(state, f, indent=2)
PYEOF

exit 0
