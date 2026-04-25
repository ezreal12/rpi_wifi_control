#!/bin/bash
# v2 §9: Enforce shared-todos.json lock ownership.
# PreToolUse(Edit|Write). Block when session tries to modify todo owned by another session.
INPUT=$(cat)
TOOL=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; print(json.load(sys.stdin).get('tool_name',''))" 2>/dev/null)
[[ ! "$TOOL" =~ ^(Edit|Write)$ ]] && exit 0

FILE=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; print(json.load(sys.stdin).get('tool_input',{}).get('file_path',''))" 2>/dev/null)
[[ ! "$FILE" =~ /\.claude/state/shared-todos\.json$ ]] && exit 0
[ ! -f "$FILE" ] && exit 0  # initial Write allowed

SESSION=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; print(json.load(sys.stdin).get('session_id',''))" 2>/dev/null)
[ -z "$SESSION" ] && exit 0  # no session info, skip

NEW_CONTENT=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "
import sys, json
d = json.load(sys.stdin).get('tool_input',{})
print(d.get('content') or d.get('new_string') or '')
" 2>/dev/null)
[ -z "$NEW_CONTENT" ] && exit 0

# Check: does new content modify a locked todo owned by another session?
bash "$(dirname "$0")/_lib/python3.sh" <<PY 2>/dev/null
import json, sys, pathlib
try:
    cur = json.loads(pathlib.Path("$FILE").read_text())
    new = json.loads("""$NEW_CONTENT""")
except Exception:
    sys.exit(0)
if not isinstance(cur, dict) or not isinstance(new, dict):
    sys.exit(0)

cur_todos = {t['id']: t for t in cur.get('todos',[])}
new_todos = {t['id']: t for t in new.get('todos',[])}

violations = []
for tid, nt in new_todos.items():
    ct = cur_todos.get(tid)
    if ct is None:
        continue  # new todo — allowed
    # Existing todo: check ownership transitions
    cur_status = ct.get('status')
    cur_owner = ct.get('owner_session')
    new_owner = nt.get('owner_session')
    # Allowed: pending → locked (new claim) when owner was null
    if cur_status == 'pending' and cur_owner is None:
        continue
    # Allowed: same owner continuing to work
    if cur_owner == "$SESSION":
        continue
    # Disallowed: different session modifies a locked todo
    if cur_owner is not None and cur_owner != "$SESSION":
        if ct != nt:
            violations.append(tid)

if violations:
    import json as _j
    print(_j.dumps({
        "decision": "block",
        "reason": f"shared-todos lock violation: session $SESSION cannot modify todo(s) {violations} owned by other sessions. Wait for owner to complete or release."
    }))
    sys.exit(2)
PY
RC=$?
[ "$RC" = "2" ] && exit 2
exit 0
