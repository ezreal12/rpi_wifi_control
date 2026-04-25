#!/bin/bash
# v2 §11: Block Generator writes without agreed Sprint Contract.
INPUT=$(cat)
AGENT=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; print(json.load(sys.stdin).get('agent_name',''))" 2>/dev/null)
TOOL=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; print(json.load(sys.stdin).get('tool_name',''))" 2>/dev/null)

[ "$AGENT" != "generator" ] && exit 0
[[ ! "$TOOL" =~ ^(Write|Edit)$ ]] && exit 0

PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$(pwd)}"
CONTRACTS="$PROJECT_DIR/.claude/state/contracts"
[ ! -d "$CONTRACTS" ] && { cat <<EOF
{"decision":"block","reason":"No .claude/state/contracts/ directory. Run /plan to create Sprint Contract first (v2 §11)."}
EOF
exit 2; }

AGREED=$(grep -l 'status:.*"agreed"' "$CONTRACTS"/*.yaml 2>/dev/null | head -1)
[ -z "$AGREED" ] && { cat <<EOF
{"decision":"block","reason":"No Sprint Contract with status='agreed' found. Complete Planner→Generator→Evaluator negotiation protocol (v2 §11.3) before generating."}
EOF
exit 2; }
exit 0
