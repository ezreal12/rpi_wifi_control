#!/bin/bash
# Portable JSON field extractor for Claude Code hooks.
#
# Usage:  echo '{"a":{"b":"x"}}' | bash json-get.sh a.b   ->  "x"
#         echo '{"k":1}'         | bash json-get.sh a.b   ->  ""  (missing key)
#         echo 'not-json'        | bash json-get.sh a.b   ->  ""  (parse error)
#
# Resolution order (first working wins):
#   1. node       — guaranteed present (MCP servers require npx)
#   2. python3    — standard on Linux/macOS
#   3. py         — Python Launcher on Windows
#   4. python     — generic fallback
#
# Why this exists:
#   Hooks historically used `python3 -c ...` which fails on default Windows
#   where `python3` is a Microsoft Store stub (prints "Python was not found").
#   Node.js is a hard dependency of Claude Code's MCP ecosystem, so it is
#   the most reliable cross-platform JSON parser.
#
# Empty output on any error is intentional — hooks treat missing value as
# "no match" and exit 0 (do not block the tool call on parser failure).

set -u

KEY="${1:-}"
[ -z "$KEY" ] && exit 0

if command -v node >/dev/null 2>&1; then
    node -e '
      const chunks = [];
      process.stdin.on("data", c => chunks.push(c));
      process.stdin.on("end", () => {
        try {
          const data = JSON.parse(Buffer.concat(chunks).toString("utf8"));
          const path = process.argv[1].split(".");
          let v = data;
          for (const k of path) { if (v == null) break; v = v[k]; }
          process.stdout.write(v == null ? "" : (typeof v === "object" ? JSON.stringify(v) : String(v)));
        } catch (e) { /* empty output on any error */ }
      });
    ' "$KEY"
    exit 0
fi

# Python fallback. Reject Microsoft Store stubs (print "ok" round-trip test).
for _py in python3 py python; do
    command -v "$_py" >/dev/null 2>&1 || continue
    if ! "$_py" -c "print('ok')" 2>/dev/null | grep -qx 'ok'; then
        continue
    fi
    "$_py" -c "
import sys, json
try:
    data = json.load(sys.stdin)
    v = data
    for k in '$KEY'.split('.'):
        if v is None: break
        if isinstance(v, dict): v = v.get(k)
        else: v = None
    if v is None:
        pass
    elif isinstance(v, (dict, list)):
        sys.stdout.write(json.dumps(v))
    else:
        sys.stdout.write(str(v))
except Exception:
    pass
"
    exit 0
done

# No parser available — silently succeed with empty output.
exit 0
