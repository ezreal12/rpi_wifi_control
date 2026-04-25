#!/bin/bash
# v2 §6 init.sh contract + Appendix M.4: block init.sh from committing/pushing directly.
# Rationale (Principle 8): /init output is a scaffold; human review must precede any
# commit to avoid persisting auto-generated CLAUDE.md noise (ETH Zurich study: -3% success,
# +20% cost). init.sh should bootstrap the environment, not ship it.
INPUT=$(cat)
TOOL=$(echo "$INPUT"    | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; d=json.load(sys.stdin); print(d.get('tool_name',''))" 2>/dev/null)
COMMAND=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; d=json.load(sys.stdin); print(d.get('tool_input',{}).get('command',''))" 2>/dev/null)

[ "$TOOL" != "Bash" ] && exit 0
[ -z "$COMMAND" ]    && exit 0

# Only fire when both conditions hold: init.sh is invoked AND git commit/push appears
# in the same command. This is the pragmatic signal for "init is shipping code itself".
if echo "$COMMAND" | grep -qE 'init\.sh' && echo "$COMMAND" | grep -qE 'git[[:space:]]+(commit|push)'; then
  cat <<'EOF'
{"decision":"block","reason":"init.sh must not run git commit/push directly (v2 §6 init.sh contract, Principle 8). Let the human review the scaffold before committing. Split bootstrap from publish."}
EOF
  exit 2
fi
exit 0
