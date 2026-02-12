#!/usr/bin/env bash
# pre-push code review — enforces the 6 mandatory rules from CODING-STANDARDS.md
# runs on staged changes vs main. exit 1 = block push.
set -euo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
BOLD='\033[1m'
NC='\033[0m'

PASS=0
FAIL=0
WARNINGS=""

# get changed .ts files vs main (only in packages/*/src)
CHANGED_FILES=$(git diff --name-only origin/main...HEAD -- 'packages/*/src/**/*.ts' 2>/dev/null || git diff --name-only HEAD~1 -- 'packages/*/src/**/*.ts' 2>/dev/null || echo "")

if [ -z "$CHANGED_FILES" ]; then
  echo -e "${GREEN}no changed .ts files to review${NC}"
  exit 0
fi

echo -e "${BOLD}code review: checking $(echo "$CHANGED_FILES" | wc -l | tr -d ' ') files${NC}"
echo ""

# helper: report a violation
report() {
  local check="$1" file="$2" line="$3" msg="$4"
  WARNINGS="${WARNINGS}  ${RED}FAIL${NC} [${check}] ${file}:${line} — ${msg}\n"
  FAIL=$((FAIL + 1))
}

# 1. LOGGING — no console.* (except cli/output.ts and logger/src/*)
echo -n "  LOGGING .......... "
while IFS= read -r file; do
  [[ "$file" == packages/cli/src/output.ts ]] && continue
  [[ "$file" == packages/logger/src/* ]] && continue
  while IFS=: read -r lineno line; do
    # skip eslint-disable comments
    echo "$line" | grep -q "eslint-disable" && continue
    report "LOGGING" "$file" "$lineno" "console.* usage — use structured logger"
  done < <(grep -n 'console\.\(log\|error\|warn\|info\|debug\)' "$file" 2>/dev/null || true)
done <<< "$CHANGED_FILES"
if [ $FAIL -eq 0 ]; then echo -e "${GREEN}PASS${NC}"; PASS=$((PASS + 1))
else echo -e "${RED}FAIL${NC}"; fi
LOGGING_FAIL=$FAIL
FAIL=0

# 2. SENTRY — HTTP errors should have sentry tracking
echo -n "  SENTRY ........... "
while IFS= read -r file; do
  # only check files that have HTTP error patterns
  while IFS=: read -r lineno line; do
    # look ahead ~10 lines for Sentry reference
    total=$(wc -l < "$file")
    end=$((lineno + 10))
    [ $end -gt "$total" ] && end=$total
    if ! sed -n "${lineno},${end}p" "$file" | grep -q "Sentry\.\(capture\|withScope\)"; then
      report "SENTRY" "$file" "$lineno" "HTTP error without Sentry tracking"
    fi
  done < <(grep -n 'response\.\(ok\|status\).*[45][0-9][0-9]\|statusCode.*[>=].*400\|!response\.ok' "$file" 2>/dev/null || true)
done <<< "$CHANGED_FILES"
if [ $FAIL -eq 0 ]; then echo -e "${GREEN}PASS${NC}"; PASS=$((PASS + 1))
else echo -e "${RED}FAIL${NC}"; fi
SENTRY_FAIL=$FAIL
FAIL=0

# 3. PHONE_NORM — phone comparisons must use normalizePhone()
echo -n "  PHONE_NORM ....... "
while IFS= read -r file; do
  while IFS=: read -r lineno line; do
    # skip if normalizePhone is on the same line
    echo "$line" | grep -q "normalizePhone" && continue
    report "PHONE_NORM" "$file" "$lineno" "phone comparison without normalizePhone()"
  done < <(grep -n '\.phone\s*===\|\.phone\s*!==\|\.phoneNumber\s*===\|\.phoneNumber\s*!==' "$file" 2>/dev/null || true)
done <<< "$CHANGED_FILES"
if [ $FAIL -eq 0 ]; then echo -e "${GREEN}PASS${NC}"; PASS=$((PASS + 1))
else echo -e "${RED}FAIL${NC}"; fi
PHONE_FAIL=$FAIL
FAIL=0

# 4. SQL_PARAM — no template literals in .query() calls
echo -n "  SQL_PARAM ........ "
while IFS= read -r file; do
  while IFS=: read -r lineno _; do
    report "SQL_PARAM" "$file" "$lineno" "template literal in SQL query — use parameterized ($1, $2)"
  done < <(grep -n '\.query\s*(`' "$file" 2>/dev/null || true)
done <<< "$CHANGED_FILES"
if [ $FAIL -eq 0 ]; then echo -e "${GREEN}PASS${NC}"; PASS=$((PASS + 1))
else echo -e "${RED}FAIL${NC}"; fi
SQL_FAIL=$FAIL
FAIL=0

# 5. ERROR_HANDLING — async functions should have try/catch
echo -n "  ERROR_HANDLING ... "
while IFS= read -r file; do
  # find async functions, check if they contain try
  while IFS=: read -r lineno _; do
    # look ahead ~30 lines for try block
    total=$(wc -l < "$file")
    end=$((lineno + 30))
    [ $end -gt "$total" ] && end=$total
    if ! sed -n "${lineno},${end}p" "$file" | grep -q "try\s*{"; then
      report "ERROR_HANDLING" "$file" "$lineno" "async function without try/catch"
    fi
  done < <(grep -n 'async.*=>\s*{$\|async function\|async\s\+\w\+(.*)\s*{' "$file" 2>/dev/null || true)
done <<< "$CHANGED_FILES"
if [ $FAIL -eq 0 ]; then echo -e "${GREEN}PASS${NC}"; PASS=$((PASS + 1))
else echo -e "${RED}FAIL${NC}"; fi
ERROR_FAIL=$FAIL
FAIL=0

# 6. TYPE_SAFETY — no explicit any without HACK comment
echo -n "  TYPE_SAFETY ...... "
while IFS= read -r file; do
  while IFS=: read -r lineno line; do
    # check if previous line or same line has HACK comment
    prev=$((lineno - 1))
    [ $prev -lt 1 ] && prev=1
    context=$(sed -n "${prev},${lineno}p" "$file")
    echo "$context" | grep -q "HACK" && continue
    report "TYPE_SAFETY" "$file" "$lineno" "explicit 'any' without // HACK: comment"
  done < <(grep -n ': any\b\|as any\b\|<any>' "$file" 2>/dev/null || true)
done <<< "$CHANGED_FILES"
if [ $FAIL -eq 0 ]; then echo -e "${GREEN}PASS${NC}"; PASS=$((PASS + 1))
else echo -e "${RED}FAIL${NC}"; fi
TYPE_FAIL=$FAIL

# summary
TOTAL_FAIL=$((LOGGING_FAIL + SENTRY_FAIL + PHONE_FAIL + SQL_FAIL + ERROR_FAIL + TYPE_FAIL))
echo ""
if [ $TOTAL_FAIL -gt 0 ]; then
  echo -e "${BOLD}violations:${NC}"
  echo -e "$WARNINGS"
  echo -e "${RED}${BOLD}BLOCKED${NC} — ${TOTAL_FAIL} violation(s) found. fix before pushing."
  echo -e "see CODING-STANDARDS.md for details."
  exit 1
else
  echo -e "${GREEN}${BOLD}ALL CHECKS PASSED${NC} (${PASS}/6)"
  exit 0
fi
