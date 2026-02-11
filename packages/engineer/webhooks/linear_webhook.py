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

# soul/memory files to inject into prompts (configurable via env)
SOUL_FILE = os.environ.get("SOUL_FILE", "/Users/kokayi/Dev/claude-agent-workflow/.kiro/steering/SOUL.md")
MEMORY_FILE = os.environ.get("MEMORY_FILE", "/Users/kokayi/.kiro/steering/MEMORY.md")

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

def _get_token(agent: str) -> str:
    cfg = AGENTS.get(agent, AGENTS["kiro"])
    if os.path.exists(cfg["token_file"]):
        with open(cfg["token_file"]) as f:
            t = json.load(f).get("access_token")
            if t: return t
    return _c("LINEAR_API_KEY")


def _gql(query: str, variables: dict = None, agent: str = "kiro") -> dict:
    token = _get_token(agent)
    if not token:
        raise RuntimeError(f"no linear token for {agent}")
    payload = json.dumps({"query": query, "variables": variables or {}}).encode()
    auth = f"Bearer {token}" if "oauth" in token else token
    req = urllib.request.Request(
        "https://api.linear.app/graphql", data=payload,
        headers={"Authorization": auth, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read())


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
WORKTREES_BASE = os.environ.get("WORKTREES_BASE", "/Users/kokayi/Dev/claude-agent-workflow/.worktrees")
PROJECT_BASE = os.environ.get("PROJECT_BASE", "/Users/kokayi/Dev/claude-agent-workflow")


def _get_or_create_worktree(identifier: str) -> str:
    """create a git worktree for this task"""
    base = PROJECT_BASE
    worktree_path = f"{WORKTREES_BASE}/{identifier.lower()}"
    
    os.makedirs(WORKTREES_BASE, exist_ok=True)
    
    if os.path.exists(worktree_path):
        return worktree_path
    
    branch = f"kiro/{identifier.lower()}"
    # create branch if needed, then worktree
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

            # create worktree for this task
            cwd = _get_or_create_worktree(identifier)

            plan_prompt = f"""Analyze this coding task and create a brief implementation plan.
Do NOT implement yet — just outline what files you'd change and what approach you'd take.

{prompt}"""

            send_action(session_id, "analyzing task", f"worktree: {cwd}", agent="kiro")

            result = _run_kiro(plan_prompt, cwd, timeout=300)

            plan = [
                {"content": "analyze task", "status": "completed"},
                {"content": "await approval", "status": "inProgress"},
                {"content": "implement changes", "status": "pending"},
                {"content": "commit & create PR", "status": "pending"},
            ]
            update_plan(session_id, plan, "kiro")

            _pending_kiro[session_id] = {
                "issue": issue,
                "prompt": prompt,
                "worktree": cwd,
            }

            plan_summary = result[:2000] if result else "could not generate plan"
            send_elicitation(
                session_id,
                f"**plan for {identifier}:**\n\n{plan_summary}\n\n"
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
        cwd = PROJECT_BASE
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

            _pending_kiro.pop(session_id, None)

            plan = [
                {"content": "analyze task", "status": "completed"},
                {"content": "await approval", "status": "completed"},
                {"content": "implement changes", "status": "inProgress"},
                {"content": "commit & create PR", "status": "pending"},
            ]
            update_plan(session_id, plan, "kiro")
            send_thought(session_id, "implementing...", "kiro")

            impl_prompt = f"""Implement this task fully:
1. Make the code changes
2. Commit with a descriptive message
3. Push the branch: git push -u origin kiro/{identifier.lower()}
4. Create a PR with: gh pr create --title "{identifier}: {issue.get('title', 'task')}" --body "Implements {identifier}"

You are in a git worktree at {cwd} on branch kiro/{identifier.lower()}.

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


def _run_kiro(prompt: str, cwd: str, timeout: int = 300) -> str:
    """run kiro-cli chat --trust-all-tools"""
    try:
        result = subprocess.run(
            ["kiro-cli", "chat", "--trust-all-tools", prompt],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return result.stdout or result.stderr or "no output"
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

            # opencode always runs from claude-agent-workflow
            cwd = _resolve_cwd(issue)

            # phase 1: ask opencode to analyze and create a plan (no implementation)
            plan_prompt = f"""You are a GTM/research/automation agent with access to:
- web_search, browser, exec tools
- skills in .opencode/skills/ and ~/.openclaw/workspace/skills/
- AGENTS.md for operational context
- nocodb, mem0, slack, email capabilities

Analyze this task and create a brief plan. Do NOT implement yet — just outline what you would do.

{prompt}"""

            send_action(session_id, "analyzing task", f"cwd: {cwd}", agent="opencode")

            result = _run_opencode(plan_prompt, cwd, timeout=300)  # 5 min for planning

            plan = [
                {"content": "analyze task", "status": "completed"},
                {"content": "await approval", "status": "inProgress"},
                {"content": "implement solution", "status": "pending"},
                {"content": "create PR", "status": "pending"},
            ]
            update_plan(session_id, plan, "opencode")

            # store for when approval comes
            _pending_approval[session_id] = {
                "issue": issue,
                "prompt": prompt,
                "cwd": cwd,
            }

            # show plan and ask for approval
            plan_summary = result[:2000] if result else "could not generate plan"
            send_elicitation(
                session_id,
                f"**plan for {identifier}:**\n\n{plan_summary}\n\n"
                f"reply **go** to proceed, or give me feedback to adjust.",
                "opencode",
            )

        except Exception as e:
            send_error(session_id, f"opencode analysis failed: {e}", "opencode")

    t = threading.Thread(target=_run, daemon=True)
    _sessions[session_id] = {"agent": "opencode", "thread": t}
    t.start()


def handle_opencode_prompt(session_id: str, message: str):
    """phase 2: user replied — either approve or give feedback"""
    pending = _pending_approval.get(session_id)
    if not pending:
        # no pending approval — treat as new conversation
        send_thought(session_id, "processing your message...", "opencode")
        cwd = _c("DEFAULT_CWD") or "/Users/kokayi/Dev/consuelo_on_call_coaching"
        result = _run_opencode(message, cwd, timeout=300)
        send_response(session_id, (result or "done")[:3000], "opencode")
        return

    issue = pending["issue"]
    identifier = issue.get("identifier", "UNKNOWN")
    cwd = pending["cwd"]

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
            cwd = pending["cwd"]
            prompt = pending["prompt"]

            _pending_approval.pop(session_id, None)

            plan = [
                {"content": "analyze task", "status": "completed"},
                {"content": "await approval", "status": "completed"},
                {"content": "execute task", "status": "inProgress"},
            ]
            update_plan(session_id, plan, "opencode")
            send_thought(session_id, "executing...", "opencode")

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


def _resolve_cwd(issue: dict) -> str:
    """resolve working directory from issue labels
    
    opencode always runs from claude-agent-workflow — this gives it access to
    AGENTS.md, skills, powers, and all the GTM/research/automation capabilities.
    
    for coding tasks that need a specific repo, use kiro instead.
    """
    # opencode = GTM/research agent, always rooted in the agent workflow folder
    return "/Users/kokayi/Dev/claude-agent-workflow"


def _run_opencode(prompt: str, cwd: str, timeout: int = 300) -> str:
    """run opencode CLI and return output"""
    try:
        result = subprocess.run(
            ["opencode", "run", "--format", "json", prompt],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        # parse json lines output — extract text from events
        output = result.stdout
        texts = []
        for line in output.strip().splitlines():
            try:
                evt = json.loads(line)
                # text events have type="text" and part.text
                if evt.get("type") == "text":
                    part = evt.get("part", {})
                    if part.get("type") == "text" and part.get("text"):
                        texts.append(part["text"])
            except (json.JSONDecodeError, AttributeError, KeyError):
                continue
        return "".join(texts) if texts else output[-3000:]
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
