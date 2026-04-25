#!/bin/bash
# Cross-platform Python 3 shim for Claude Code hooks.
#
# Forwards all arguments to the first working Python 3 interpreter found.
# Used because hooks on Windows may not have `python3` on PATH — only the
# Microsoft Store stub (which prints "Python was not found" and exits 0)
# or the `py` launcher.
#
# Resolution order:
#   1. python3   — standard on Linux / macOS
#   2. py -3     — Python Launcher on Windows (invokes newest Python 3)
#   3. python    — generic fallback (must be verified as real Python 3)
#
# Microsoft Store stubs are rejected via a round-trip "print ok" probe.
#
# Exit semantics:
#   - If Python 3 found: exec it with all our arguments (inherits its exit code)
#   - If none found: exit 0 with empty stdout, so callers treat the value as
#     "missing" and pass through (do not block tool calls on setup problems)

for _py in python3 py python; do
    command -v "$_py" >/dev/null 2>&1 || continue
    # Reject Microsoft Store stubs and Python 2
    _probe=$("$_py" -c "import sys; print('py3' if sys.version_info[0] >= 3 else 'py2')" 2>/dev/null)
    [ "$_probe" = "py3" ] || continue
    if [ "$_py" = "py" ]; then
        exec py -3 "$@"
    fi
    exec "$_py" "$@"
done

# No usable Python 3 interpreter — silent failure so hooks exit 0.
exit 0
