#!/bin/bash
#
# Kiro Specs Watcher Configuration
#
# This file configures the specs-watcher.sh script that polls Linear for
# kiro-tagged tasks and spawns Kiro sessions to code them.
#

# =============================================================================
# PATHS
# =============================================================================

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILLS_ROOT="$(dirname "$SCRIPT_DIR")"
WORKFLOW_ROOT="$(dirname "$SKILLS_ROOT")"

KIRO_AGENT="$SCRIPT_DIR/kiro_agent.py"
GITHUB_DEV="$SKILLS_ROOT/github-dev/dev"
LINEAR_API="$SCRIPT_DIR/linear-api-kiro.sh"
STATE_FILE="$SCRIPT_DIR/.specs-watcher-state.json"

# =============================================================================
# LINEAR SETTINGS
# =============================================================================

# Linear API key (set via environment variable)
LINEAR_API_KEY="${LINEAR_API_KEY:-}"

# OAuth app credentials (for agent activities)
LINEAR_OAUTH_CLIENT_ID="${LINEAR_OAUTH_CLIENT_ID:-35ca7ab95f78ee3630e3d71aef2d7dc4}"
LINEAR_OAUTH_CLIENT_SECRET="${LINEAR_OAUTH_CLIENT_SECRET:-65d189586c30932bcb96dc370150477d}"
LINEAR_OAUTH_CALLBACK_URL="${LINEAR_OAUTH_CALLBACK_URL:-https://picassos-mac-mini.tail38ed59.ts.net:10000/oauth/callback}"

# Team: development
LINEAR_TEAM_ID="${LINEAR_TEAM_ID:-29f5c661-da6c-4bfb-bd48-815a006ccaac}"

# Label name to filter issues
LINEAR_LABEL_NAME="kiro (automated)"
LINEAR_LABEL_KIRO_ID="04de73b2-9801-4690-8e9d-5890e5e14d6a"
LINEAR_LABEL_KIRO_AUTOMATED_ID="04de73b2-9801-4690-8e9d-5890e5e14d6a"

# Task type labels (bracketed)
LABEL_SPIKE_ID="78660073-718c-407b-ae0a-db741c36886c"      # [spike] - research/spec mode
LABEL_TASK_ID="756f365d-b523-4ebb-9827-fed6e64309ce"       # [task] - normal implementation
LABEL_SKILL_ID="7091f9ba-b5c8-43b4-bbe1-e9626067c121"      # [skill] - skill creation
LABEL_GTM_ID="5165dbcd-f8e9-4769-81ba-6f1d4dbc2de6"        # [gtm] - go-to-market
LABEL_BUG_ID="5676a5f9-e064-48eb-b04d-6813d7aa96b0"        # [bug]
LABEL_FEATURE_ID="888d99f4-f3e1-491e-ae65-8ef20d456f4f"    # [feature]
LABEL_DOC_ID="2d4c1f4a-adfd-472c-a84a-8c366b9a1c87"        # [doc]
LABEL_TEST_ID="b89ec107-7019-4ce9-90cc-770067a892cd"       # [test]

# =============================================================================
# TASK TYPE PROMPTS
# =============================================================================

PROMPT_SPIKE="read /Users/kokayi/Dev/claude-agent-workflow/skills/powers/research-power/POWER.md and follow it. research and create a spec. do NOT implement."
PROMPT_TASK="implement this task fully, commit, and create a PR."
PROMPT_SKILL="create a new skill in skills/ with SKILL.md and implementation."
PROMPT_GTM="read /Users/kokayi/Dev/claude-agent-workflow/skills/powers/mercury-gtm/POWER.md and follow it."
PROMPT_BUG="fix this bug, commit, and create a PR."
PROMPT_FEATURE="implement this feature, commit, and create a PR."
PROMPT_DOC="write or update documentation for this."
PROMPT_TEST="write tests for this, commit, and create a PR."

# Agent labels
LABEL_OPENCODE_ID="7f3df9c7-32d2-4c9b-8572-c4039db7f029"   # opencode
LABEL_CLAUDE_ID="b3c52ecf-d35a-4ccd-a305-c288f033c01f"     # claude

# Workflow state names + IDs
LINEAR_STATE_OPEN="Open"
LINEAR_STATE_OPEN_ID="1160621c-7a00-4945-9093-47ba33862b7e"

LINEAR_STATE_IN_PROGRESS="In Progress"
LINEAR_STATE_IN_PROGRESS_ID="d8f29981-a8ce-451d-8910-ca8c04af01b2"

LINEAR_STATE_IN_REVIEW="In Review"
LINEAR_STATE_IN_REVIEW_ID="9646d767-0fa0-4163-8315-1c2a4fa9fad0"

LINEAR_STATE_STAGING="staging"
LINEAR_STATE_STAGING_ID="b2159f55-fdd9-42d1-bf28-3a71fb0e56f7"

LINEAR_STATE_DONE="Done"
LINEAR_STATE_DONE_ID="3dce5724-2643-4151-a66b-7f7b8d152bd2"

# =============================================================================
# GITHUB SETTINGS — MULTI-REPO
# =============================================================================

# Default repo (fallback when task doesn't specify)
DEFAULT_REPO="kokayicobb/consuelo_on_call_coaching"
DEFAULT_CWD="/Users/kokayi/Dev/consuelo_on_call_coaching"

# Repo map: shortname -> github_repo + local_cwd
# Repo is determined by linear labels (web, opensaas, openclaw).
# If none of those labels are present, defaults to mercury.
resolve_repo() {
    local shortname="$1"
    case "$shortname" in
        web)
            RESOLVED_REPO="kokayicobb/consuelo_web"
            RESOLVED_CWD="/Users/kokayi/Dev/consuelo_web"
            return 0 ;;
        opensaas)
            RESOLVED_REPO="consuelohq/opensaas"
            RESOLVED_CWD="/Users/kokayi/Dev/consuelo-sdk"
            return 0 ;;
        sweettree)
            RESOLVED_REPO="kokayicobb/sweet-tree-honeybee"
            RESOLVED_CWD="/Users/kokayi/Dev/sweet-tree-honeybee"
            return 0 ;;
        *)
            RESOLVED_REPO="$DEFAULT_REPO"
            RESOLVED_CWD="$DEFAULT_CWD"
            return 1 ;;
    esac
}

# Repo label IDs (for querying issues by repo tag)
LABEL_WEB_ID="341245ac-397b-422c-b4b7-ea63b7f683fc"
LABEL_OPENSAAS_ID="aed5a241-2c72-44ca-a56a-9e5eabb0644a"
LABEL_SWEETTREE_ID="c3f33a87-4e0e-4e0a-8e0a-000000000000"

# Extract repo from issue labels (called with jq label array)
# Returns shortname: web, opensaas, sweettree, or empty (= default to mercury)
extract_repo_from_labels() {
    local labels_json="$1"
    if echo "$labels_json" | grep -q '"web"'; then echo "web"; return 0; fi
    if echo "$labels_json" | grep -q '"opensaas"'; then echo "opensaas"; return 0; fi
    if echo "$labels_json" | grep -q '"sweettree"'; then echo "sweettree"; return 0; fi
    echo ""
    return 1
}

# Branch settings
BASE_BRANCH="main"
BRANCH_PREFIX="kiro"

# Legacy compat (scripts that still reference these)
GITHUB_REPO="$DEFAULT_REPO"
KIRO_CWD="$DEFAULT_CWD"

# =============================================================================
# SLACK NOTIFICATIONS
# =============================================================================

SLACK_WEBHOOK_URL="${SLACK_WEBHOOK_URL:-}"

# =============================================================================
# POLLING SETTINGS
# =============================================================================

# How often to poll (in seconds) - typically 1800 (30 min) for cron
POLL_INTERVAL="${POLL_INTERVAL:-1800}"

# Maximum tasks per run (0 = unlimited)
MAX_TASKS_PER_RUN="${MAX_TASKS_PER_RUN:-0}"

# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

get_github_repo() {
    if [ -n "$GITHUB_REPO" ]; then
        echo "$GITHUB_REPO"
    else
        cd "$KIRO_CWD" && gh repo view --json nameWithOwner -q '.nameWithOwner' 2>/dev/null
    fi
}

send_slack() {
    local message="$1"
    local color="${2:-#36a64f}"  # green by default

    if [ -z "$SLACK_WEBHOOK_URL" ]; then
        echo "[SLACK] $message"
        return
    fi

    curl -s -X POST -H 'Content-type: application/json' \
        --data "{\"text\":\"$message\", \"attachments\":[{\"color\":\"$color\"}]}" \
        "$SLACK_WEBHOOK_URL" 2>/dev/null || echo "[SLACK ERROR] Failed to send"
}
