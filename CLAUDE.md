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

## git

- commit as `suelo-kiro[bot] <260422584+suelo-kiro[bot]@users.noreply.github.com>`
- commit format: `type(scope): description`
- one PR per feature
