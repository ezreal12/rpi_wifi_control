#!/bin/bash
# v2 §11.3: Auto-append negotiation_history on Sprint Contract Edit/Write.
# PostToolUse hook. Never blocks the tool call.
#
# Purpose: Whenever planner/generator/evaluator-aggregator edits a Sprint
# Contract (.claude/state/contracts/*.yaml), automatically append a
# {round, agent, action, timestamp} entry to negotiation_history so that
# agents cannot bypass the audit trail by skipping manual updates.
#
# stdin JSON (PostToolUse event):
#   {
#     "tool_name": "Edit" | "Write" | ...,
#     "tool_input": { "file_path": "<abs path>", ... },
#     "tool_response": { "success": true | false, ... },
#     "agent_name": "<name>"   # optional
#   }
#
# Behavior:
#   - Only Edit/Write on .claude/state/contracts/*.yaml files trigger append.
#   - Failure (bad JSON, YAML parse error, missing python/yaml, etc.) is
#     swallowed silently; the hook never breaks the calling tool.
INPUT=$(cat)

TOOL=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; print(json.load(sys.stdin).get('tool_name',''))" 2>/dev/null)
[[ ! "$TOOL" =~ ^(Edit|Write)$ ]] && exit 0

FILE=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; print(json.load(sys.stdin).get('tool_input',{}).get('file_path',''))" 2>/dev/null)
[[ ! "$FILE" =~ /\.claude/state/contracts/.*\.yaml$ ]] && exit 0
[ ! -f "$FILE" ] && exit 0

# tool_response.success === false means the tool actually failed; skip append.
SUCCESS=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; r=json.load(sys.stdin).get('tool_response',{}); print('false' if r.get('success') is False else 'true')" 2>/dev/null)
[ "$SUCCESS" = "false" ] && exit 0

AGENT=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; print(json.load(sys.stdin).get('agent_name','unknown') or 'unknown')" 2>/dev/null)
[ -z "$AGENT" ] && AGENT="unknown"

FILE_PATH="$FILE" AGENT_NAME="$AGENT" bash "$(dirname "$0")/_lib/python3.sh" <<'PY' 2>/dev/null || exit 0
import os, sys, datetime, pathlib
try:
    import yaml
except ImportError:
    sys.exit(0)

p = pathlib.Path(os.environ["FILE_PATH"])
agent = os.environ.get("AGENT_NAME", "unknown") or "unknown"
try:
    data = yaml.safe_load(p.read_text()) or {}
except yaml.YAMLError:
    sys.exit(0)
except OSError:
    sys.exit(0)

if not isinstance(data, dict):
    sys.exit(0)

history = data.setdefault("negotiation_history", [])
if not isinstance(history, list):
    sys.exit(0)

history.append({
    "round": len(history) + 1,
    "agent": agent,
    "action": "edit",
    "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
})

try:
    p.write_text(yaml.safe_dump(data, default_flow_style=False, sort_keys=False))
except OSError:
    sys.exit(0)
PY
exit 0
