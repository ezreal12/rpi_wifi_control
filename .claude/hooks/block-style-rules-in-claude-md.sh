#!/bin/bash
# v2 §5.2 + Appendix M.2: Block style-rule keywords in CLAUDE.md edits.
# Rationale (Principle 9): code style is a linter concern (prettier/eslint/ruff/editorconfig),
# not a CLAUDE.md concern. CLAUDE.md captures architecture/intent, not formatting.
INPUT=$(cat)
TOOL=$(echo "$INPUT"   | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; d=json.load(sys.stdin); print(d.get('tool_name',''))" 2>/dev/null)
FILE_PATH=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; d=json.load(sys.stdin); print(d.get('tool_input',{}).get('file_path',''))" 2>/dev/null)

[ -z "$FILE_PATH" ] && exit 0
[[ ! "$FILE_PATH" =~ /CLAUDE\.md$ && "$FILE_PATH" != "CLAUDE.md" ]] && exit 0

# Grab payload from either Write.content or Edit.new_string (whichever is present).
PAYLOAD=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "
import sys, json
d = json.load(sys.stdin)
ti = d.get('tool_input', {})
print(ti.get('content','') + '\n' + ti.get('new_string',''))
" 2>/dev/null)

[ -z "$PAYLOAD" ] && exit 0

# Style-rule keyword set (case-insensitive).
# Keep the list tight and load-bearing; avoid over-triggering on architecture language.
if echo "$PAYLOAD" | grep -qiE 'camelCase|snake_case|kebab-case|PascalCase|Hungarian notation|Brace style|(2|4)[- ]space indent|tab indent|single quotes|double quotes'; then
  cat <<'EOF'
{"decision":"block","reason":"Style rules belong in linter config (.editorconfig / prettier / eslint / ruff), not CLAUDE.md. v2 §5.2 + Principle 9: CLAUDE.md captures intent and architecture; delegate formatting to linters."}
EOF
  exit 2
fi
exit 0
