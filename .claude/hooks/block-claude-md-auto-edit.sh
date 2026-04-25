#!/bin/bash
# v2 §14: AI cannot directly edit CLAUDE.md or .claude/rules/. Use proposals/ instead.
INPUT=$(cat)
TOOL=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; print(json.load(sys.stdin).get('tool_name',''))" 2>/dev/null)
[[ ! "$TOOL" =~ ^(Edit|Write)$ ]] && exit 0

FILE_PATH=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; print(json.load(sys.stdin).get('tool_input',{}).get('file_path',''))" 2>/dev/null)
if [[ "$FILE_PATH" =~ /CLAUDE\.md$ ]] || [[ "$FILE_PATH" =~ /\.claude/rules/ ]]; then
  cat <<EOF
{"decision":"block","reason":"Direct edit of $FILE_PATH is forbidden (v2 §14). Write proposal to proposals/claude-md-update-\$(date +%Y-%m-%d).md for human review instead. harness-auditor agent should be used for this."}
EOF
  exit 2
fi
exit 0
