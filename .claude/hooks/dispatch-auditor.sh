#!/bin/bash
# Stop Hook (2nd in chain): reflection 완료 + observations 3개 이상일 때
# harness-auditor 실행 힌트를 additionalContext 로 주입. 차단하지 않음.
#
# 실행 조건:
#   - .claude/state/sessions/.reflection-done-<session_id> 존재
#   - .claude/state/observations/*.md 개수 >= 3
#
# 조건 불충족 시 조용히 종료 (exit 0, 출력 없음).

INPUT=$(cat)
SESSION=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json
try:
    print(json.load(sys.stdin).get('session_id',''))
except Exception:
    pass" 2>/dev/null)

PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$(pwd)}"
FLAG="$PROJECT_DIR/.claude/state/sessions/.reflection-done-$SESSION"
OBS_DIR="$PROJECT_DIR/.claude/state/observations"

# reflection 미완료 → no-op
[ -z "$SESSION" ] && exit 0
[ ! -f "$FLAG" ] && exit 0
[ ! -d "$OBS_DIR" ] && exit 0

OBS_COUNT=$(find "$OBS_DIR" -maxdepth 1 -name "*.md" -type f 2>/dev/null | wc -l | tr -d ' ')
[ -z "$OBS_COUNT" ] && OBS_COUNT=0
[ "$OBS_COUNT" -lt 3 ] && exit 0

# additionalContext 힌트만 주입 (실제 auditor 디스패치는 다음 세션 /propose-rule)
cat <<EOF
{"additionalContext":"Observations accumulated: $OBS_COUNT. Run /propose-rule in next session for harness-auditor analysis."}
EOF
exit 0
