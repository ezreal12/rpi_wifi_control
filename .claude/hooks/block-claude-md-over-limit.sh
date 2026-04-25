#!/bin/bash
# v2 §17 + Appendix M: Block CLAUDE.md edits that push over 100 lines.
INPUT=$(cat)
FILE_PATH=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; d=json.load(sys.stdin); print(d.get('tool_input',{}).get('file_path',''))" 2>/dev/null)

[ -z "$FILE_PATH" ] && exit 0
[[ ! "$FILE_PATH" =~ /CLAUDE\.md$ ]] && exit 0
[ ! -f "$FILE_PATH" ] && exit 0

LINES=$(wc -l < "$FILE_PATH")
if [ "$LINES" -gt 100 ]; then
  cat <<EOF
{"decision":"block","reason":"CLAUDE.md has $LINES lines (v2 §5.1 limit: 100). Promote rules to .claude/rules/ or delete obsolete content. See HARNESS-V2-COMPARISON.md §6.1."}
EOF
  exit 2
fi
exit 0
