#!/bin/bash
# v2 §11.3: Enforce 7-step Sprint Contract negotiation protocol.
# Valid transitions: draft → draft_v2 → agreed (each requires history entries)
INPUT=$(cat)
TOOL=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; print(json.load(sys.stdin).get('tool_name',''))" 2>/dev/null)
[[ ! "$TOOL" =~ ^(Edit|Write)$ ]] && exit 0

FILE=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; print(json.load(sys.stdin).get('tool_input',{}).get('file_path',''))" 2>/dev/null)
[[ ! "$FILE" =~ /contracts/.*\.yaml$ ]] && exit 0

# 새로 쓰려는 status 값 추출
NEW_STATUS=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "
import sys, json, re
d = json.load(sys.stdin)
ns = d.get('tool_input',{}).get('new_string','') or d.get('tool_input',{}).get('content','')
m = re.search(r'status:\s*[\"\\'](\\w+)[\"\\']', ns)
print(m.group(1) if m else '')
" 2>/dev/null)

[ -z "$NEW_STATUS" ] && exit 0
[ ! -f "$FILE" ] && exit 0  # 파일이 없으면 초기 Write — 허용

CURRENT_STATUS=$(bash "$(dirname "$0")/_lib/python3.sh" -c "
import yaml
d = yaml.safe_load(open('$FILE'))
print(d.get('status',''))
" 2>/dev/null)

HISTORY_COUNT=$(bash "$(dirname "$0")/_lib/python3.sh" -c "
import yaml
d = yaml.safe_load(open('$FILE'))
print(len(d.get('negotiation_history',[])))
" 2>/dev/null)

# 금지 전이: 모든 draft → agreed 직접 점프
if [ "$CURRENT_STATUS" = "draft" ] && [ "$NEW_STATUS" = "agreed" ]; then
  cat <<EOF
{"decision":"block","reason":"Sprint Contract status cannot jump draft→agreed (v2 §11.3). Must go draft → draft_v2 (with ≥2 review rounds in negotiation_history) → agreed. Current history: $HISTORY_COUNT entries."}
EOF
  exit 2
fi

# draft_v2 → agreed 는 협상 이력 ≥4 항목 필수 (draft + generator review + evaluator review + merge_v2)
if [ "$CURRENT_STATUS" = "draft_v2" ] && [ "$NEW_STATUS" = "agreed" ] && [ "$HISTORY_COUNT" -lt 4 ]; then
  cat <<EOF
{"decision":"block","reason":"Insufficient negotiation rounds: $HISTORY_COUNT < 4 (draft + generator review + evaluator review + planner merge_v2). See v2 §11.3."}
EOF
  exit 2
fi

exit 0
