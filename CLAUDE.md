# CLAUDE.md — opensaas agent instructions

## first things first

read `CODING-STANDARDS.md` before writing any code. every rule in that file is mandatory.

## project overview

opensaas is an open-source sales infrastructure SDK. monorepo with 9 packages:

- `packages/dialer` — twilio-based calling (local presence, caller ID locking)
- `packages/coaching` — AI coaching via groq/openai (real-time + post-call analysis)
- `packages/analytics` — call analytics and metrics
- `packages/contacts` — contact management, CSV import, phone normalization
- `packages/api` — REST API layer (framework-agnostic route definitions)
- `packages/cli` — `consuelo` CLI tool
- `packages/sdk` — unified SDK entry point
- `packages/metering` — usage tracking and rate limiting
- `packages/workspace` — workspace/org management

## tech stack

- typescript throughout (strict mode)
- turbo for monorepo builds
- postgres for persistence (via `DATABASE_URL`)
- twilio for telephony
- groq/openai for AI (via openai SDK)
- deployed via docker, railway, or AWS SAM (`template.yaml`)

## critical rules

1. **read CODING-STANDARDS.md** — contains all error tracking, logging, SQL, phone normalization, and code review rules
2. **never use `console.log/error/warn`** — use structured logger
3. **never interpolate user input into SQL** — parameterized queries only
4. **always normalize phone numbers** — use `normalizePhone()` from `@consuelo/contacts`
5. **all CLI commands support `--json` and `--quiet`** — check `isJson()` and the global quiet flag
6. **config lives at `~/.consuelo/config.json`** — loaded via `loadConfig()` from `packages/cli/src/config.ts`
7. **error format is consistent** — API: `{ error: { code, message } }`, CLI: `error()` + `process.exit(1)`

## route ordering

literal routes MUST come before param routes in the same prefix group. the framework registers routes in array order — first match wins.

```typescript
// ✅ correct — literal before param
{ path: '/v1/contacts/search', ... },
{ path: '/v1/contacts/import', ... },
{ path: '/v1/contacts/:id', ... },

// ❌ wrong — /:id catches "search" and "import" as id values
{ path: '/v1/contacts/:id', ... },
{ path: '/v1/contacts/search', ... },
```

the pre-push `ROUTE_ORDER` check enforces this automatically.

## shared instances

don't create new service instances per request. instantiate once at module level or in the route factory function, then share across handlers.

```typescript
// ✅ correct — shared instance
export function callRoutes(): RouteDefinition[] {
  const dialer = new Dialer();
  return [
    { handler: async (req, res) => { await dialer.call(...); } },
  ];
}

// ❌ wrong — new instance per request
{ handler: async (req, res) => { const dialer = new Dialer(); ... } }
```

## Dockerfile — copy all workspace deps

when building a package that depends on other workspace packages, the Dockerfile must COPY all of them. check `package.json` dependencies for `@consuelo/*` packages.

```dockerfile
# if api depends on coaching, contacts, dialer, logger:
COPY packages/api/ packages/api/
COPY packages/coaching/ packages/coaching/
COPY packages/contacts/ packages/contacts/
COPY packages/dialer/ packages/dialer/
COPY packages/logger/ packages/logger/
```

## dependencies vs devDependencies vs peerDependencies

- **dependencies** — used at runtime, bundled with the package
- **devDependencies** — only needed for building/testing (types, test frameworks, build tools)
- **peerDependencies** — used at runtime but provided by the consuming app (e.g. `groq-sdk` in contacts — the app provides it)

if a package `import`s something in its source code (not just types), it must be in `dependencies` or `peerDependencies`, never only in `devDependencies`.

## catch typing

always use `catch (err: unknown)` with type guards, never `catch (err: any)`:

```typescript
// ✅ correct
catch (err: unknown) {
  const message = err instanceof Error ? err.message : 'unknown error';
}

// ❌ wrong
catch (err: any) {
  error(err.message);
}
```

## git hooks (husky)

three hooks run automatically — your code must pass all of them:

| hook | when | what it does |
|------|------|-------------|
| `commit-msg` | every commit | enforces `type(scope): description` format |
| `pre-commit` | every commit | runs eslint + `turbo typecheck` on staged .ts files |
| `pre-push` | every push | runs `scripts/code-review.sh` (11 checks) |

**if a hook blocks you:**
- commit-msg → fix your commit message format
- pre-commit → fix lint/type errors before committing
- pre-push → fix code review violations before pushing

**allowed commit scopes:** cli, api, dialer, coaching, contacts, analytics, sdk, metering, workspace, logger

**do not skip hooks** with `--no-verify`. fix the issue instead.

## git

- commit as `suelo-kiro[bot] <260422584+suelo-kiro[bot]@users.noreply.github.com>`
- commit format: `type(scope): description`
- one PR per feature
