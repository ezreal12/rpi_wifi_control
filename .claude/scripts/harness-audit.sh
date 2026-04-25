#!/bin/bash
# v2 Appendix T.2: Weekly harness compliance audit.
#
# Dependency: measure-tokens.py must be installed in the same directory as this
# script (i.e. .claude/scripts/measure-tokens.py). Task 8.1 handles the install
# step that places both files side-by-side.
set -e
PROJECT_DIR="${CLAUDE_PROJECT_DIR:-$(pwd)}"
FAIL_COUNT=0
report() { echo "[$1] $2"; [ "$1" = "FAIL" ] && FAIL_COUNT=$((FAIL_COUNT+1)); return 0; }

# 1. CLAUDE.md size
LINES=$(wc -l < "$PROJECT_DIR/CLAUDE.md" 2>/dev/null || echo "999")
[ "$LINES" -le 100 ] && report PASS "CLAUDE.md $LINES lines <=100" \
                     || report FAIL "CLAUDE.md $LINES lines >100"

# 2. Token budget
TOKENS=$(python3 "$(dirname "$0")/measure-tokens.py" "$PROJECT_DIR/CLAUDE.md" 2>/dev/null | grep TOTAL | awk '{print $2}' | sed 's/tokens=//')
[ "${TOKENS:-999}" -le 450 ] && report PASS "Tier 2 tokens=$TOKENS <=450" \
                              || report FAIL "Tier 2 tokens=$TOKENS >450"

# 3. Required agents (v1.1: 8 agents — planner + generator + harness-auditor + 5 evaluators)
for A in planner generator harness-auditor \
         evaluator-aggregator evaluator-design-quality \
         evaluator-originality evaluator-craft evaluator-functionality; do
  [ -f "$PROJECT_DIR/.claude/agents/$A.md" ] && report PASS "agent $A exists" \
                                              || report FAIL "agent $A missing"
done

# 4. State tree (8 directories + schemas)
for D in specs contracts observations eval-logs eval-results sessions proposals; do
  [ -d "$PROJECT_DIR/.claude/state/$D" ] && report PASS "state/$D" \
                                         || report FAIL "state/$D missing"
done
[ -d "$PROJECT_DIR/.claude/state/schemas" ] && report PASS "state/schemas" \
                                            || report FAIL "state/schemas missing"

# 5. 11 enforcement hooks (v1.1: original 9 + validate-contract-transition + append-negotiation-history)
for H in block-claude-md-over-limit enforce-evaluator-no-source-read stop-if-no-contract \
         block-claude-md-auto-edit block-style-rules-in-claude-md block-init-direct-commit \
         warn-external-knowledge update-progress-json taste-invariants-lint \
         validate-contract-transition append-negotiation-history; do
  [ -x "$PROJECT_DIR/.claude/hooks/$H.sh" ] && report PASS "hook $H" \
                                             || report FAIL "hook $H missing"
done

# 6. harness_mapping frontmatter
MISSING=0
for F in "$PROJECT_DIR"/.claude/skills/*/SKILL.md "$PROJECT_DIR"/.claude/agents/*.md "$PROJECT_DIR"/.claude/commands/*.md; do
  grep -q "harness_mapping:" "$F" 2>/dev/null || MISSING=$((MISSING+1))
done
[ "$MISSING" -eq 0 ] && report PASS "all files have harness_mapping" \
                     || report FAIL "$MISSING files missing harness_mapping"

# 7. Stale observations (older than 6 months ~= 180 days)
STALE=$(find "$PROJECT_DIR/.claude/state/observations/" -type f -mtime +180 2>/dev/null | wc -l)
[ "$STALE" -eq 0 ] && report PASS "no stale observations" \
                   || report WARN "$STALE observations older than 6 months"

echo ""
echo "=== Audit summary: $FAIL_COUNT failures ==="
exit "$FAIL_COUNT"
