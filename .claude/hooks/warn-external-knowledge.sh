#!/bin/bash
# v2 §7 repo-first + Appendix M.6: warn when user prompts reference off-repo sources.
# Rationale (Principle 10): if the agent cannot access knowledge in-context, it
# effectively does not exist. Slack threads, Notion pages, Jira tickets, Google Docs
# are invisible to the agent — push relevant info into the repo first, then retry.
# Non-blocking (exit 1): this is guidance, not enforcement. The user may have a valid
# reason (e.g., already pasted the content inline) and can proceed.
INPUT=$(cat)
PROMPT=$(echo "$INPUT" | bash "$(dirname "$0")/_lib/python3.sh" -c "import sys,json; d=json.load(sys.stdin); print(d.get('prompt',''))" 2>/dev/null)

[ -z "$PROMPT" ] && exit 0

# Keyword set covers common off-repo knowledge surfaces (EN + KO).
if echo "$PROMPT" | grep -qiE 'slack|notion|노션|jira|linear|confluence|gdocs|google[[:space:]]+docs'; then
  cat <<'EOF'
{"decision":"allow","reason":"External knowledge reference detected (Slack / Notion / Jira / Linear / Confluence / Google Docs). v2 §7 Principle 10: the agent can only use information available in the repo or via tools. Paste the relevant content into the repo (docs/, README, or the prompt) before proceeding."}
EOF
  exit 1
fi
exit 0
