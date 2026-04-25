#!/bin/bash
# v2 Appendix R (taste invariants) + Appendix M.9: 5-lint sweep on PostToolUse(Write|Edit).
# Non-blocking: warn (exit 1) when any invariant is violated, exit 0 otherwise.
# The goal is to surface smells without derailing the session — users can proceed.
#
# Invariants covered:
#   (a) file size <= 600 lines (v2 §8.3)
#   (b) structured logging: excessive print() calls (>5) suggest logger is missing
#   (c) bare except: clauses mask errors; require named exceptions
#   (d) network/subprocess timeout missing on requests.get / subprocess.run
#   (e) error message language: Korean strings inside raise ... ("...") prefer English
#       so stack traces are greppable across tooling / i18n boundaries
INPUT=$(cat)
TOOL=$(echo "$INPUT"      | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; d=json.load(sys.stdin); print(d.get('tool_name',''))"                         2>/dev/null)
FILE_PATH=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; d=json.load(sys.stdin); print(d.get('tool_input',{}).get('file_path',''))"    2>/dev/null)

[ -z "$FILE_PATH" ] && exit 0
[ -f "$FILE_PATH" ] || exit 0

# Only lint code files (keep the set narrow; the JS/TS family shares lint logic)
case "$FILE_PATH" in
  *.py|*.js|*.jsx|*.ts|*.tsx) ;;
  *) exit 0 ;;
esac

# Defer to Python for multi-line regex and Korean detection; stdout collects warnings.
WARNINGS=$(bash "$(dirname "$0")/_lib/python3.sh" - "$FILE_PATH" <<'PYEOF'
import re, sys, pathlib

path = pathlib.Path(sys.argv[1])
text = path.read_text(errors="replace")
lines = text.splitlines()
warnings = []

# (a) file size
if len(lines) > 600:
    warnings.append(
        f"[taste/size] {path.name} has {len(lines)} lines > 600 limit. "
        "Split into modules. (v2 §8.3)"
    )

# (b) structured logging: too many raw print() calls
if path.suffix == ".py":
    prints = len(re.findall(r'^\s*print\(', text, flags=re.M))
    if prints > 5:
        warnings.append(
            f"[taste/logging] {prints} print() calls in {path.name}. "
            "Prefer structured logging (logging.getLogger + JSON extras)."
        )

# (c) bare except (Python)
if path.suffix == ".py":
    if re.search(r'^\s*except\s*:', text, flags=re.M):
        warnings.append(
            f"[taste/errors] bare `except:` clause in {path.name}. "
            "Catch named exceptions so failures surface."
        )

# (d) timeout missing on requests.get / subprocess.run (Python).
# Be conservative: only flag single-line calls that clearly lack `timeout=`.
if path.suffix == ".py":
    for m in re.finditer(r'(requests\.(get|post|put|delete|patch)|subprocess\.(run|call|check_output))\s*\(([^\)]*)\)', text):
        call, args = m.group(0), m.group(4)
        if "timeout=" not in args:
            warnings.append(
                f"[taste/timeout] {m.group(1)}(...) without timeout= in {path.name}. "
                "All I/O must be bounded."
            )
            break  # one warning per file is enough

# (e) Korean error message inside raise
if re.search(r'raise\s+\w+\s*\(\s*["\'][^"\']*[\uac00-\ud7a3]', text):
    warnings.append(
        f"[taste/i18n] Korean string inside raise(...) in {path.name}. "
        "Prefer English + fix-instruction: "
        "`raise ValueError('<what failed>. Fix: <how>')`"
    )

for w in warnings:
    print(w)
PYEOF
)

if [ -n "$WARNINGS" ]; then
  echo "taste-invariants-lint: violations found in $FILE_PATH"
  echo "$WARNINGS"
  exit 1
fi
exit 0
