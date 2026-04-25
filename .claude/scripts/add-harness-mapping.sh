#!/bin/bash
# Add empty harness_mapping block to md files that lack it.
# Usage: add-harness-mapping.sh <templates-dir>
set -e
DIR="${1:-$(pwd)/claude_env_setup/templates}"
COUNT=0
for F in $(find "$DIR/skills" -name "SKILL.md" 2>/dev/null) \
         $(find "$DIR/commands" -name "*.md" 2>/dev/null) \
         $(find "$DIR/agents" -name "*.md" 2>/dev/null); do
  if ! grep -q "^harness_mapping:" "$F"; then
    TARGET="$F" python3 <<'PY'
import os, pathlib, sys
p = pathlib.Path(os.environ["TARGET"])
text = p.read_text()
if not text.startswith("---"):
    sys.exit(0)  # no frontmatter, skip
end_idx = text.find("\n---", 3)
if end_idx == -1:
    sys.exit(0)
fm = text[3:end_idx].lstrip("\n").rstrip() + "\n"
injection = (
    "harness_mapping:\n"
    "  concepts: []  # TODO: map\n"
    "  principles: []\n"
    "  failure_patterns: []\n"
    "  assumptions: []\n"
    "  stale_check: \"TODO: review\"\n"
)
new_fm = fm + injection
rest = text[end_idx + len("\n---"):]
p.write_text("---\n" + new_fm + "---" + rest)
PY
    COUNT=$((COUNT+1))
    echo "Injected: $F"
  fi
done
echo "Total: $COUNT files updated"
