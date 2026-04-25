#!/bin/bash
# v2 §10 + Appendix M: Enforce 3-way information asymmetry for evaluator.
# Layer 3 of 3 (tools whitelist + permissions.deny + this hook).
INPUT=$(cat)
AGENT=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; d=json.load(sys.stdin); print(d.get('agent_name',''))" 2>/dev/null)
FILE_PATH=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; d=json.load(sys.stdin); print(d.get('tool_input',{}).get('file_path',''))" 2>/dev/null)
TOOL=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; d=json.load(sys.stdin); print(d.get('tool_name',''))" 2>/dev/null)

[ "$AGENT" != "evaluator" ] && exit 0
[ "$TOOL" != "Read" ] && exit 0
[[ "$FILE_PATH" =~ /src/ ]] || exit 0

cat <<EOF
{"decision":"block","reason":"Evaluator cannot Read src/ (v2 §10 information asymmetry). Evaluator is a defect detector operating the running app via Playwright MCP only."}
EOF
exit 2
