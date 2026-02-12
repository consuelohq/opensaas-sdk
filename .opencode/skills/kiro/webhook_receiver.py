#!/usr/bin/env python3
"""
Linear Agent Webhook Receiver — Multi-Agent

Handles both kiro and opencode agents.
Routes based on which agent was mentioned/assigned.

POST /webhook/linear  — AgentSessionEvent (created/prompted/stopped)
GET  /oauth/callback   — OAuth code exchange (detects app from state param)
GET  /health           — health check
"""

import hashlib
import hmac
import json
import os
import re
import subprocess
import sys
import threading
import urllib.parse
import urllib.request
from http.server import HTTPServer, BaseHTTPRequestHandler

SKILL_DIR = os.path.dirname(os.path.abspath(__file__))
SKILLS_ROOT = os.path.dirname(SKILL_DIR)
sys.path.insert(0, SKILL_DIR)
sys.path.insert(0, os.path.join(SKILLS_ROOT, "kiro-acp"))
sys.path.insert(0, os.path.join(SKILLS_ROOT, "github-dev"))

# ── config ───────────────────────────────────────────────────────────────────

def _load_config():
    result = subprocess.run(
        ["bash", "-c", f"set -a && source {SKILL_DIR}/config.sh && env"],
        capture_output=True, text=True,
    )
    env = {}
    for line in result.stdout.splitlines():
        if "=" in line:
            k, _, v = line.partition("=")
            env[k] = v
    return env

_cfg = _load_config()
def _c(key): return os.getenv(key, _cfg.get(key, ""))

PORT = int(_c("WEBHOOK_PORT") or "8847")
WEBHOOK_SECRET = _c("LINEAR_WEBHOOK_SECRET")

# agent configs
AGENTS = {
    "kiro": {
        "client_id": _c("LINEAR_OAUTH_CLIENT_ID"),
        "client_secret": _c("LINEAR_OAUTH_CLIENT_SECRET"),
        "token_file": os.path.join(SKILL_DIR, ".oauth-token.json"),
    },
    "opencode": {
        "client_id": _c("OPENCODE_OAUTH_CLIENT_ID") or "9b2b83a4ca6cebc0ce9df6a2ad4ed834",
        "client_secret": _c("OPENCODE_OAUTH_CLIENT_SECRET") or "8aeff8f8d4360b80bd8a8bff690fc45f",
        "token_file": os.path.join(SKILL_DIR, ".opencode-oauth-token.json"),
    },
}
OAUTH_CALLBACK_URL = _c("LINEAR_OAUTH_CALLBACK_URL") or "https://picassos-mac-mini.tail38ed59.ts.net:10000/oauth/callback"

# map oauth client_id -> agent name for callback routing
CLIENT_TO_AGENT = {v["client_id"]: k for k, v in AGENTS.items()}

# active sessions: session_id -> {"agent": str, "thread": Thread}
_sessions: dict = {}

# soul/memory files to inject into prompts
SOUL_FILE = "/Users/kokayi/Dev/claude-agent-workflow/.kiro/steering/SOUL.md"
MEMORY_FILE = "/Users/kokayi/.kiro/steering/MEMORY.md"

# task type label IDs -> prompt keys
TASK_TYPE_LABELS = {
    "78660073-718c-407b-ae0a-db741c36886c": "PROMPT_SPIKE",
    "756f365d-b523-4ebb-9827-fed6e64309ce": "PROMPT_TASK",
    "7091f9ba-b5c8-43b4-bbe1-e9626067c121": "PROMPT_SKILL",
    "5165dbcd-f8e9-4769-81ba-6f1d4dbc2de6": "PROMPT_GTM",
    "5676a5f9-e064-48eb-b04d-6813d7aa96b0": "PROMPT_BUG",
    "888d99f4-f3e1-491e-ae65-8ef20d456f4f": "PROMPT_FEATURE",
    "2d4c1f4a-adfd-472c-a84a-8c366b9a1c87": "PROMPT_DOC",
    "b89ec107-7019-4ce9-90cc-770067a892cd": "PROMPT_TEST",
}

def _load_soul_memory() -> str:
    """load soul and memory files for prompt injection"""
    parts = []
    for path, name in [(SOUL_FILE, "SOUL"), (MEMORY_FILE, "MEMORY")]:
        try:
            with open(path) as f:
                content = f.read()
                parts.append(f"## {name}.md\n\n{content}")
        except Exception:
            pass
    return "\n\n---\n\n".join(parts) if parts else ""

def _get_task_prompt(issue: dict) -> str:
    """get task type prompt based on issue labels"""
    labels = issue.get("labels", {}).get("nodes", [])
    for label in labels:
        lid = label.get("id", "")
        if lid in TASK_TYPE_LABELS:
            return _c(TASK_TYPE_LABELS[lid]) or ""
    return _c("PROMPT_TASK") or "implement this task fully, commit, and create a PR."

# ── linear API helpers ───────────────────────────────────────────────────────

def _refresh_token(agent: str):
    """refresh an expired oauth token"""
    cfg = AGENTS.get(agent, AGENTS["kiro"])
    if not os.path.exists(cfg["token_file"]):
        return None
    
    with open(cfg["token_file"]) as f:
        token_data = json.load(f)
    
    refresh_token = token_data.get("refresh_token")
    if not refresh_token:
        return None
    
    try:
        data = urllib.parse.urlencode({
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"],
        }).encode()
        req = urllib.request.Request(
            "https://api.linear.app/oauth/token", data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        with urllib.request.urlopen(req) as resp:
            new_token = json.loads(resp.read())
        
        # save new token
        with open(cfg["token_file"], "w") as f:
            json.dump(new_token, f, indent=2)
        
        print(f"[{agent}] token refreshed", flush=True)
        return new_token.get("access_token")
    except Exception as e:
        print(f"[{agent}] token refresh failed: {e}", flush=True)
        return None


def _get_token(agent: str) -> str:
    cfg = AGENTS.get(agent, AGENTS["kiro"])
    if os.path.exists(cfg["token_file"]):
        with open(cfg["token_file"]) as f:
            t = json.load(f).get("access_token")
            if t: return t
    return _c("LINEAR_API_KEY")


def _gql(query: str, variables: dict = None, agent: str = "kiro", _retried: bool = False) -> dict:
    token = _get_token(agent)
    if not token:
        raise RuntimeError(f"no linear token for {agent}")
    payload = json.dumps({"query": query, "variables": variables or {}}).encode()
    auth = f"Bearer {token}" if "oauth" in token else token
    req = urllib.request.Request(
        "https://api.linear.app/graphql", data=payload,
        headers={"Authorization": auth, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        if e.code == 401 and not _retried:
            # token expired, try refresh
            new_token = _refresh_token(agent)
            if new_token:
                return _gql(query, variables, agent, _retried=True)
        raise


def send_thought(sid, body, agent="kiro", ephemeral=False):
    _send_activity(sid, {"type": "thought", "body": body}, agent, ephemeral)

def send_action(sid, action, parameter, result=None, agent="kiro", ephemeral=False):
    c = {"type": "action", "action": action, "parameter": parameter}
    if result: c["result"] = result
    _send_activity(sid, c, agent, ephemeral)

def send_elicitation(sid, body, agent="kiro"):
    _send_activity(sid, {"type": "elicitation", "body": body}, agent)

def send_response(sid, body, agent="kiro"):
    _send_activity(sid, {"type": "response", "body": body}, agent)

def send_error(sid, body, agent="kiro"):
    _send_activity(sid, {"type": "error", "body": body}, agent)

def update_plan(sid, steps, agent="kiro"):
    m = """mutation($id: String!, $input: AgentSessionUpdateInput!) {
        agentSessionUpdate(id: $id, input: $input) { success }
    }"""
    _gql(m, {"id": sid, "input": {"plan": steps}}, agent)

def _send_activity(sid, content, agent="kiro", ephemeral=False):
    m = """mutation($input: AgentActivityCreateInput!) {
        agentActivityCreate(input: $input) { success agentActivity { id } }
    }"""
    inp = {"agentSessionId": sid, "content": content}
    if ephemeral: inp["ephemeral"] = True
    try:
        r = _gql(m, {"input": inp}, agent)
        if r.get("errors"):
            print(f"[{agent}] activity-err: {r['errors']}", flush=True)
    except Exception as e:
        print(f"[{agent}] activity-err: {e}", flush=True)


def _fetch_issue_with_labels(identifier: str, agent: str = "kiro") -> dict:
    """fetch full issue data including labels and attachments from Linear API"""
    query = """
    query($id: String!) {
        issue(id: $id) {
            id
            identifier
            title
            description
            labels {
                nodes {
                    id
                    name
                }
            }
            attachments {
                nodes {
                    url
                    sourceType
                }
            }
        }
    }
    """
    try:
        result = _gql(query, {"id": identifier}, agent)
        return result.get("issue", {})
    except Exception as e:
        print(f"[{agent}] fetch issue failed: {e}", flush=True)
        return {"identifier": identifier}


def _get_linked_pr(issue: dict):
    """extract linked PR info from issue attachments. returns dict or None."""
    attachments = issue.get("attachments", {}).get("nodes", [])
    for att in attachments:
        url = att.get("url", "")
        # match github PR URLs: https://github.com/{owner}/{repo}/pull/{number}
        if "github.com" in url and "/pull/" in url:
            parts = url.rstrip("/").split("/")
            try:
                pr_num = int(parts[-1])
                repo = f"{parts[-4]}/{parts[-3]}"
                return {"url": url, "number": pr_num, "repo": repo}
            except (ValueError, IndexError):
                pass
    return None


# ── signature verification ───────────────────────────────────────────────────

def verify_sig(body: bytes, sig: str) -> bool:
    if not WEBHOOK_SECRET: return True
    expected = hmac.new(WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)


# ── detect which agent from payload ──────────────────────────────────────────

def detect_agent(payload: dict) -> str:
    """detect which agent was mentioned/assigned from webhook payload"""
    oauth_client_id = payload.get("oauthClientId", "")
    if oauth_client_id:
        return CLIENT_TO_AGENT.get(oauth_client_id, "kiro")
    # fallback: check app user name in session
    app_user = (payload.get("agentSession") or {}).get("appUser") or {}
    name = app_user.get("name", "").lower()
    if "opencode" in name:
        return "opencode"
    return "kiro"


# ── kiro session ─────────────────────────────────────────────────────────────

# pending kiro approvals: session_id -> {"issue": dict, "prompt": str, "worktree": str}
_pending_kiro: dict = {}

# repo label mapping
REPO_LABELS = {
    "aed5a241-2c72-44ca-a56a-9e5eabb0644a": "/Users/kokayi/Dev/opensaas",  # opensaas
    "341245ac-397b-422c-b4b7-ea63b7f683fc": "/Users/kokayi/Dev/consuelo_on_call_coaching",  # web
}
OPENSAAS_LABEL_ID = "aed5a241-2c72-44ca-a56a-9e5eabb0644a"
WEB_LABEL_ID = "341245ac-397b-422c-b4b7-ea63b7f683fc"
BUG_LABEL_ID = "5676a5f9-e064-48eb-b04d-6813d7aa96b0"
DEFAULT_REPO = "/Users/kokayi/Dev/claude-agent-workflow"


def _get_work_dir(issue: dict):
    """
    determine working directory based on issue labels.
    returns (work_dir, linked_pr) where linked_pr is set for [bug] with existing PR.
    """
    labels = issue.get("labels", {}).get("nodes", [])
    label_ids = {l.get("id") for l in labels}
    label_names = [l.get("name", "") for l in labels]
    
    # check for bracket labels (indicates actual work)
    has_bracket_label = any(n.startswith("[") and n.endswith("]") for n in label_names)
    has_bug_label = BUG_LABEL_ID in label_ids
    
    identifier = issue.get("identifier", "unknown").lower()
    
    # check for linked PR (only matters for [bug] label)
    linked_pr = None
    if has_bug_label:
        linked_pr = _get_linked_pr(issue)
    
    # web label → always worktree (unless bug with linked PR)
    if WEB_LABEL_ID in label_ids:
        base = REPO_LABELS[WEB_LABEL_ID]
        if linked_pr:
            return _checkout_pr_branch(base, linked_pr), linked_pr
        return _create_worktree(base, identifier), None
    
    # opensaas label → worktree only if has bracket label
    if OPENSAAS_LABEL_ID in label_ids:
        base = REPO_LABELS[OPENSAAS_LABEL_ID]
        if linked_pr:
            return _checkout_pr_branch(base, linked_pr), linked_pr
        if has_bracket_label:
            return _create_worktree(base, identifier), None
        return base, None  # just talk, no worktree
    
    # anything else → default repo, no worktree
    return DEFAULT_REPO, None


def _checkout_pr_branch(base: str, pr: dict) -> str:
    """checkout the branch for an existing PR"""
    # fetch and checkout the PR branch
    subprocess.run(["gh", "pr", "checkout", str(pr["number"])], cwd=base, capture_output=True)
    print(f"[work_dir] checked out PR #{pr['number']} in {base}", flush=True)
    return base


def _create_worktree(base: str, identifier: str) -> str:
    """create a git worktree for this task"""
    worktrees_dir = os.path.join(base, ".worktrees")
    worktree_path = os.path.join(worktrees_dir, identifier)
    
    os.makedirs(worktrees_dir, exist_ok=True)
    
    if os.path.exists(worktree_path):
        return worktree_path
    
    branch = f"agent/{identifier}"
    subprocess.run(["git", "branch", branch, "main"], cwd=base, capture_output=True)
    subprocess.run(["git", "worktree", "add", worktree_path, branch], cwd=base, capture_output=True)
    return worktree_path


def spawn_kiro(session_id: str, issue: dict, prompt_context: str):
    """phase 1: analyze task, show plan, ask for approval"""
    def _run():
        try:
            identifier = issue.get("identifier", "UNKNOWN")
            title = issue.get("title", "untitled")
            desc = issue.get("description", "")

            send_thought(session_id, f"analyzing {identifier}: {title}", "kiro")

            # inject soul/memory for context
            soul_memory = _load_soul_memory()
            task_prompt = _get_task_prompt(issue)
            prompt = f"Linear task {identifier}: {title}\n\n{desc}"
            if prompt_context:
                prompt += f"\n\n{prompt_context}"
            if task_prompt:
                prompt += f"\n\n## instructions\n{task_prompt}"
            if soul_memory:
                prompt = f"# context\n\n{soul_memory}\n\n---\n\n# task\n\n{prompt}"

            # get working directory based on labels
            cwd, linked_pr = _get_work_dir(issue)

            plan_prompt = f"""Analyze this coding task and create a brief implementation plan.
Do NOT implement yet — just outline what files you'd change and what approach you'd take.

{prompt}"""

            send_action(session_id, "analyzing task", f"working dir: {cwd}", agent="kiro")

            result = _run_kiro(plan_prompt, cwd, timeout=300)

            plan = [
                {"content": "analyze task", "status": "completed"},
                {"content": "await approval", "status": "inProgress"},
                {"content": "implement changes", "status": "pending"},
                {"content": "commit & push", "status": "pending"},
            ]
            update_plan(session_id, plan, "kiro")

            _pending_kiro[session_id] = {
                "issue": issue,
                "prompt": prompt,
                "worktree": cwd,
                "linked_pr": linked_pr,
            }

            plan_summary = result[:2000] if result else "could not generate plan"
            pr_note = f"\n\n*will push to existing PR #{linked_pr['number']}*" if linked_pr else ""
            send_elicitation(
                session_id,
                f"**plan for {identifier}:**\n\n{plan_summary}{pr_note}\n\n"
                f"reply **go** to proceed, or give me feedback.",
                "kiro",
            )

        except Exception as e:
            send_error(session_id, f"kiro analysis failed: {e}", "kiro")

    t = threading.Thread(target=_run, daemon=True)
    _sessions[session_id] = {"agent": "kiro", "thread": t}
    t.start()


def handle_kiro_prompt(session_id: str, message: str):
    """phase 2: user replied — approve or feedback"""
    pending = _pending_kiro.get(session_id)
    if not pending:
        send_thought(session_id, "processing your message...", "kiro")
        cwd = "/Users/kokayi/Dev/claude-agent-workflow"
        result = _run_kiro(message, cwd, timeout=300)
        send_response(session_id, (result or "done")[:3000], "kiro")
        return

    issue = pending["issue"]
    identifier = issue.get("identifier", "UNKNOWN")
    cwd = pending["worktree"]

    msg_lower = message.strip().lower()
    if msg_lower in ("go", "yes", "approve", "proceed", "do it", "lgtm", "👍"):
        _execute_kiro(session_id, pending)
    else:
        send_thought(session_id, "adjusting plan based on feedback...", "kiro")
        new_prompt = f"{pending['prompt']}\n\n## feedback\n{message}"
        result = _run_kiro(
            f"revise the plan based on this feedback. do NOT implement yet.\n\n{new_prompt}",
            cwd, timeout=300,
        )
        pending["prompt"] = new_prompt
        plan_summary = result[:2000] if result else "could not revise plan"
        send_elicitation(
            session_id,
            f"**revised plan for {identifier}:**\n\n{plan_summary}\n\n"
            f"reply **go** to proceed, or give more feedback.",
            "kiro",
        )


def _execute_kiro(session_id: str, pending: dict):
    """phase 3: approved — implement"""
    def _run():
        try:
            issue = pending["issue"]
            identifier = issue.get("identifier", "UNKNOWN")
            prompt = pending["prompt"]
            cwd = pending["worktree"]
            linked_pr = pending.get("linked_pr")

            _pending_kiro.pop(session_id, None)

            plan = [
                {"content": "analyze task", "status": "completed"},
                {"content": "await approval", "status": "completed"},
                {"content": "implement changes", "status": "inProgress"},
                {"content": "commit & push", "status": "pending"},
            ]
            update_plan(session_id, plan, "kiro")
            send_thought(session_id, "implementing...", "kiro")

            if linked_pr:
                # push to existing PR
                impl_prompt = f"""Implement this task fully:
1. Make the code changes
2. Commit with a descriptive message (use --author="suelo-kiro[bot] <260422584+suelo-kiro[bot]@users.noreply.github.com>")
3. Push to the existing PR branch: git push

You are on the branch for PR #{linked_pr['number']}. Do NOT create a new PR — just push your commits.

{prompt}

IMPORTANT: After pushing, confirm the push succeeded."""
            else:
                # create new PR
                impl_prompt = f"""Implement this task fully:
1. Make the code changes
2. Commit with a descriptive message (use --author="suelo-kiro[bot] <260422584+suelo-kiro[bot]@users.noreply.github.com>")
3. Push the branch: git push -u origin HEAD
4. Create a PR with: gh pr create --title "{identifier}: {issue.get('title', 'task')}" --body "Implements {identifier}"

You are in a git worktree at {cwd}.

{prompt}

IMPORTANT: After creating the PR, output the PR URL so I can share it."""

            result = _run_kiro(impl_prompt, cwd, timeout=1800)

            plan[2]["status"] = "completed"
            plan[3]["status"] = "completed"
            update_plan(session_id, plan, "kiro")

            send_response(session_id, (result or "done")[:3000], "kiro")

        except Exception as e:
            send_error(session_id, f"kiro failed: {e}", "kiro")
        finally:
            _sessions.pop(session_id, None)

    t = threading.Thread(target=_run, daemon=True)
    _sessions[session_id] = {"agent": "kiro", "thread": t}
    t.start()


def _strip_ansi(text: str) -> str:
    """remove ANSI escape codes from text"""
    ansi_escape = re.compile(r'''
        \x1B
        (?:
            [@-Z\\-_]
        |
            \[
            [0-?]*
            [ -/]*
            [@-~]
        )
    ''', re.VERBOSE)
    return ansi_escape.sub('', text)


def _extract_response(output: str) -> str:
    """extract just the AI response from kiro-cli output"""
    clean = _strip_ansi(output)
    lines = clean.split('\n')
    response_lines = []
    in_response = False
    for line in lines:
        stripped = line.lstrip()
        if stripped.startswith('> '):
            response_lines.append(stripped[2:])
            in_response = True
        elif in_response:
            if '▸ Credits:' in line or 'Credits:' in line:
                break
            response_lines.append(line)
    return '\n'.join(response_lines).strip() if response_lines else clean[-3000:]


def _run_kiro(prompt: str, cwd: str, timeout: int = 1800) -> str:
    """run kiro-cli chat --trust-all-tools --no-interactive"""
    try:
        result = subprocess.run(
            ["kiro-cli", "chat", "--trust-all-tools", "--no-interactive", prompt],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        raw = result.stdout or result.stderr or "no output"
        return _extract_response(raw)
    except subprocess.TimeoutExpired:
        return f"kiro timed out after {timeout}s"
    except Exception as e:
        return f"kiro error: {e}"


# ── opencode session ─────────────────────────────────────────────────────────

# pending approvals: session_id -> {"issue": dict, "prompt": str, "plan_prompt": str}
_pending_approval: dict = {}


def spawn_opencode(session_id: str, issue: dict, prompt_context: str):
    """phase 1: analyze task, show plan, ask for approval"""
    def _run():
        try:
            identifier = issue.get("identifier", "UNKNOWN")
            title = issue.get("title", "untitled")
            desc = issue.get("description", "")

            send_thought(session_id, f"analyzing {identifier}: {title}", "opencode")

            # inject soul/memory for context
            soul_memory = _load_soul_memory()
            task_prompt = _get_task_prompt(issue)
            prompt = f"Linear task {identifier}: {title}\n\n{desc}"
            if prompt_context:
                prompt += f"\n\n{prompt_context}"
            if task_prompt:
                prompt += f"\n\n## instructions\n{task_prompt}"
            if soul_memory:
                prompt = f"# context\n\n{soul_memory}\n\n---\n\n# task\n\n{prompt}"

            # get working directory based on labels
            cwd, linked_pr = _get_work_dir(issue)

            # store cwd in session for fallback if pending approval is lost
            if session_id in _sessions:
                _sessions[session_id]["cwd"] = cwd

            # phase 1: ask opencode to analyze and create a plan (no implementation)
            plan_prompt = f"""You are a versatile agent with access to:
- web_search, browser, exec tools
- skills in .opencode/skills/ and ~/.openclaw/workspace/skills/
- AGENTS.md, SOUL.md, MEMORY.md for context
- nocodb, mem0, slack, email capabilities
- full coding capabilities if needed

Analyze this task and create a brief plan. Do NOT implement yet — just outline what you would do.

{prompt}"""

            send_action(session_id, "analyzing task", f"worktree: {cwd}", agent="opencode")

            result = _run_opencode(plan_prompt, cwd, timeout=300)  # 5 min for planning

            plan = [
                {"content": "analyze task", "status": "completed"},
                {"content": "await approval", "status": "inProgress"},
                {"content": "implement solution", "status": "pending"},
                {"content": "commit & push", "status": "pending"},
            ]
            update_plan(session_id, plan, "opencode")

            # store for when approval comes
            _pending_approval[session_id] = {
                "issue": issue,
                "prompt": prompt,
                "worktree": cwd,
                "linked_pr": linked_pr,
            }

            # show plan and ask for approval
            plan_summary = result[:2000] if result else "could not generate plan"
            pr_note = f"\n\n*will push to existing PR #{linked_pr['number']}*" if linked_pr else ""
            send_elicitation(
                session_id,
                f"**plan for {identifier}:**\n\n{plan_summary}{pr_note}\n\n"
                f"reply **go** to proceed, or give me feedback to adjust.",
                "opencode",
            )

        except Exception as e:
            send_error(session_id, f"opencode analysis failed: {e}", "opencode")

    t = threading.Thread(target=_run, daemon=True)
    _sessions[session_id] = {"agent": "opencode", "thread": t, "cwd": None}  # cwd set inside _run
    t.start()


def handle_opencode_prompt(session_id: str, message: str):
    """phase 2: user replied — either approve or give feedback"""
    pending = _pending_approval.get(session_id)
    if not pending:
        # no pending approval — try to use session's stored cwd, fall back to default
        session = _sessions.get(session_id, {})
        cwd = session.get("cwd", "/Users/kokayi/Dev/claude-agent-workflow")
        send_thought(session_id, "processing your message...", "opencode")
        result = _run_opencode(message, cwd, timeout=300)
        send_response(session_id, (result or "done")[:3000], "opencode")
        return

    issue = pending["issue"]
    identifier = issue.get("identifier", "UNKNOWN")
    cwd = pending["worktree"]

    # check if approved
    msg_lower = message.strip().lower()
    if msg_lower in ("go", "yes", "approve", "proceed", "do it", "lgtm", "👍"):
        _execute_opencode(session_id, pending)
    else:
        # feedback — re-plan with their input
        send_thought(session_id, "adjusting plan based on your feedback...", "opencode")
        new_prompt = f"{pending['prompt']}\n\n## feedback\n{message}"
        result = _run_opencode(
            f"revise the plan based on this feedback. do NOT implement yet.\n\n{new_prompt}",
            cwd, timeout=300,  # 5 min for re-planning
        )
        pending["prompt"] = new_prompt
        plan_summary = result[:2000] if result else "could not revise plan"
        send_elicitation(
            session_id,
            f"**revised plan for {identifier}:**\n\n{plan_summary}\n\n"
            f"reply **go** to proceed, or give more feedback.",
            "opencode",
        )


def _execute_opencode(session_id: str, pending: dict):
    """phase 3: approved — run the actual implementation"""
    def _run():
        try:
            issue = pending["issue"]
            identifier = issue.get("identifier", "UNKNOWN")
            cwd = pending["worktree"]
            prompt = pending["prompt"]
            linked_pr = pending.get("linked_pr")

            _pending_approval.pop(session_id, None)

            plan = [
                {"content": "analyze task", "status": "completed"},
                {"content": "await approval", "status": "completed"},
                {"content": "execute task", "status": "inProgress"},
            ]
            update_plan(session_id, plan, "opencode")
            send_thought(session_id, "executing...", "opencode")

            if linked_pr:
                impl_prompt = f"""Execute this task fully. When done, summarize what you accomplished.

IMPORTANT: You are on the branch for PR #{linked_pr['number']}. 
- Make your changes and commit (use --author="suelo-kiro[bot] <260422584+suelo-kiro[bot]@users.noreply.github.com>")
- Push with: git push
- Do NOT create a new PR — just push to the existing one.

{prompt}"""
            else:
                impl_prompt = (
                    f"Execute this task fully. When done, summarize what you accomplished.\n\n{prompt}"
                )

            result = _run_opencode(impl_prompt, cwd, timeout=1800)  # 30 min for execution

            plan[2]["status"] = "completed"
            update_plan(session_id, plan, "opencode")

            summary = result[:3000] if result else "task completed"
            send_response(session_id, f"**done:**\n\n{summary}", "opencode")

        except Exception as e:
            send_error(session_id, f"opencode failed: {e}", "opencode")
        finally:
            _sessions.pop(session_id, None)

    t = threading.Thread(target=_run, daemon=True)
    _sessions[session_id] = {"agent": "opencode", "thread": t}
    t.start()


def _run_opencode(prompt: str, cwd: str, timeout: int = 1800) -> str:
    """run kiro ACP client (opencode CLI is broken/hanging)"""
    try:
        result = subprocess.run(
            ["python3", os.path.join(SKILLS_ROOT, "kiro-acp", "client.py"), prompt],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        raw = result.stdout or result.stderr or "no output"
        # skip the "starting kiro acp session..." and "session:" lines
        lines = raw.strip().split('\n')
        output_lines = []
        for line in lines:
            if line.startswith('starting kiro') or line.startswith('session:') or line.startswith('session ended'):
                continue
            output_lines.append(line)
        return _strip_ansi('\n'.join(output_lines).strip())
    except subprocess.TimeoutExpired:
        return f"opencode timed out after {timeout}s"
    except Exception as e:
        return f"opencode error: {e}"


# ── HTTP handler ─────────────────────────────────────────────────────────────

class Handler(BaseHTTPRequestHandler):

    def do_GET(self):
        p = urllib.parse.urlparse(self.path)

        if p.path == "/health":
            self._json(200, {
                "status": "ok",
                "active_sessions": len(_sessions),
                "agents": list(AGENTS.keys()),
            })

        elif p.path == "/oauth/callback":
            qs = urllib.parse.parse_qs(p.query)
            code = qs.get("code", [None])[0]
            state = qs.get("state", ["kiro"])[0]  # state param tells us which agent

            if not code:
                self._json(400, {"error": "missing code"})
                return

            # detect agent from state or client_id
            agent = state if state in AGENTS else "kiro"

            try:
                token = self._exchange_code(code, agent)
                cfg = AGENTS[agent]
                with open(cfg["token_file"], "w") as f:
                    json.dump(token, f, indent=2)
                self._json(200, {"status": "authorized", "agent": agent, "scope": token.get("scope", "")})
                print(f"[oauth] {agent} token saved", flush=True)
            except Exception as e:
                self._json(500, {"error": str(e)})
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/webhook/linear":
            self._json(404, {"error": "not found"})
            return

        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))

        if not verify_sig(body, self.headers.get("Linear-Signature", "")):
            self._json(401, {"error": "bad signature"})
            return

        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            self._json(400, {"error": "bad json"})
            return

        action = payload.get("action", "")
        ptype = payload.get("type", "")
        agent = detect_agent(payload)
        print(f"[webhook] type={ptype} action={action} agent={agent}", flush=True)

        # respond fast — linear requires <5s
        self._json(200, {"status": "accepted"})

        if ptype != "AgentSessionEvent":
            return

        sid = (payload.get("agentSession") or {}).get("id") or payload.get("agentSessionId")
        issue = (payload.get("agentSession") or {}).get("issue") or payload.get("issue") or {}
        prompt_context = payload.get("promptContext", "")
        
        # debug: log issue labels from webhook
        labels = issue.get("labels", {}).get("nodes", [])
        print(f"[webhook] issue={issue.get('identifier')} webhook_labels={[l.get('name') for l in labels]}", flush=True)
        
        # fetch full issue with labels if we have an identifier but no labels
        if issue.get("identifier") and not labels:
            issue = _fetch_issue_with_labels(issue.get("identifier"), agent)
            labels = issue.get("labels", {}).get("nodes", [])
            print(f"[webhook] fetched labels={[l.get('name') for l in labels]}", flush=True)

        if not sid:
            print(f"[webhook] no session id", flush=True)
            return

        if action == "created":
            if agent == "opencode":
                spawn_opencode(sid, issue, prompt_context)
            else:
                spawn_kiro(sid, issue, prompt_context)

        elif action == "prompted":
            msg = (payload.get("agentActivity") or {}).get("body") or prompt_context
            if agent == "opencode":
                handle_opencode_prompt(sid, msg)
            else:
                handle_kiro_prompt(sid, msg)

        elif action == "stopped":
            _sessions.pop(sid, None)
            _pending_kiro.pop(sid, None)
            _pending_approval.pop(sid, None)

    def _json(self, code, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _exchange_code(self, code, agent="kiro"):
        cfg = AGENTS[agent]
        data = urllib.parse.urlencode({
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": OAUTH_CALLBACK_URL,
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"],
        }).encode()
        req = urllib.request.Request(
            "https://api.linear.app/oauth/token", data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read())

    def log_message(self, fmt, *args):
        print(f"[http] {args[0]}", flush=True)


def main():
    server = HTTPServer(("0.0.0.0", PORT), Handler)
    print(f"[webhook-receiver] listening on :{PORT}", flush=True)
    print(f"  agents: {list(AGENTS.keys())}", flush=True)
    print(f"  POST /webhook/linear", flush=True)
    print(f"  GET  /oauth/callback", flush=True)
    print(f"  GET  /health", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[webhook-receiver] shutting down", flush=True)
        server.shutdown()


if __name__ == "__main__":
    main()
