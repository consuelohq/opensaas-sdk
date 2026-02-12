---
description: opensaas workspace rules — coding standards, git hooks, and quality enforcement. read before writing any code.
inclusion: auto
---

# opensaas workspace rules

## repo structure

monorepo with 9 packages: cli, api, dialer, coaching, contacts, analytics, sdk, metering, workspace, logger.
branch: `phase2-code-quality` is the active dev branch. PR #4 on github.

## coding standards — MANDATORY

read `CODING-STANDARDS.md` at repo root for full details. these are the 6 rules enforced by automated hooks:

1. **LOGGING** — never use `console.*`. use structured logger. exceptions: `packages/cli/src/output.ts` and `packages/logger/src/**/*.ts`
2. **SENTRY** — every HTTP error (4xx/5xx) and caught exception must have `Sentry.captureException()` or `Sentry.captureMessage()` within 10 lines
3. **PHONE_NORM** — all `.phone ===` or `.phoneNumber ===` comparisons must use `normalizePhone()` from `@consuelo/contacts`
4. **SQL_PARAM** — never use template literals in `.query()` calls. always parameterized: `$1, $2`
5. **ERROR_HANDLING** — every `async` function must have `try/catch` within 30 lines
6. **TYPE_SAFETY** — no `: any`, `as any`, or `<any>` without a `// HACK:` comment on the same or previous line

## git hooks (husky)

### pre-commit (`.husky/pre-commit`)
runs `npx eslint` on staged `.ts` files. catches console usage, sql injection patterns, and explicit any.

### pre-push (`.husky/pre-push`)
runs `scripts/code-review.sh` — all 6 mandatory checks above against changed files vs `origin/main`. blocks push on any violation.

## eslint config (`eslint.config.js`)

flat config with `typescript-eslint`. key rules:
- `no-console: 'error'` (off for output.ts and logger)
- `no-restricted-syntax` blocks template literals in `.query()` calls
- `@typescript-eslint/no-explicit-any: 'warn'`

## when writing code in this repo

- always use the structured logger, never console
- parameterize all sql queries
- wrap async functions in try/catch with sentry tracking
- normalize phone numbers before comparison or storage
- annotate any `any` type with `// HACK:` explaining why
- run `./scripts/code-review.sh` before pushing if unsure
- commit with: `--author="suelo-kiro[bot] <260422584+suelo-kiro[bot]@users.noreply.github.com>"`

## commit format

```
type(scope): description
```
types: feat, fix, refactor, docs, test, chore
scopes: cli, api, dialer, coaching, contacts, analytics, sdk, metering, workspace, logger
