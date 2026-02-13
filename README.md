# OpenSaaS

Open-source sales infrastructure SDK. Extract of Consuelo's core platform into modular, composable packages.

## Deploy

### Railway (Recommended)

[![Deploy on Railway](https://railway.app/button.svg)](https://railway.app/new/template?template=https://github.com/consuelohq/opensaas&plugins=postgresql&envs=TWILIO_ACCOUNT_SID,TWILIO_AUTH_TOKEN,GROQ_API_KEY&envDescription=Credentials%20for%20Twilio%20dialer%20and%20Groq%20AI%20coaching)

Click the button above to deploy OpenSaaS to Railway. PostgreSQL is auto-provisioned. You'll be prompted for:
- `TWILIO_ACCOUNT_SID` / `TWILIO_AUTH_TOKEN` — from your [Twilio console](https://console.twilio.com)
- `GROQ_API_KEY` — from [Groq Cloud](https://console.groq.com)

### Vercel

[![Deploy with Vercel](https://vercel.com/button)](https://vercel.com/new/clone?repository-url=https://github.com/consuelohq/opensaas&env=DATABASE_URL,TWILIO_ACCOUNT_SID,TWILIO_AUTH_TOKEN,GROQ_API_KEY&envDescription=Database%20URL%20and%20API%20credentials%20for%20OpenSaaS&envLink=https://github.com/consuelohq/opensaas/blob/main/.env.example)

> **Note:** Vercel is serverless — you must provision your own PostgreSQL database. Recommended: [Neon](https://neon.tech), [Supabase](https://supabase.com), or [Vercel Postgres](https://vercel.com/docs/storage/vercel-postgres). Twenty CRM must be deployed separately.

### Cloudflare Workers

[![Deploy to Cloudflare Workers](https://deploy.workers.cloudflare.com/button)](https://deploy.workers.cloudflare.com/?url=https://github.com/consuelohq/opensaas)

After deploy, add secrets via Wrangler CLI:
```bash
wrangler secret put TWILIO_ACCOUNT_SID
wrangler secret put TWILIO_AUTH_TOKEN
wrangler secret put GROQ_API_KEY
wrangler secret put DATABASE_URL
```

### AWS (SAM)

[![Launch Stack](https://s3.amazonaws.com/cloudformation-examples/cloudformation-launch-stack.png)](https://console.aws.amazon.com/cloudformation/home#/stacks/new?stackName=opensaas&templateURL=https://raw.githubusercontent.com/consuelohq/opensaas/main/template.yaml)

Uses AWS SAM with Lambda + API Gateway + RDS PostgreSQL. You'll be prompted for Twilio and Groq credentials.

### Self-Hosted (Docker)

```bash
git clone https://github.com/consuelohq/opensaas.git
cd opensaas
cp .env.example .env
# Edit .env — at minimum set DB_PASSWORD, TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, GROQ_API_KEY
docker-compose up -d
```

Verify it's running:
```bash
curl http://localhost:8000/health   # API
curl http://localhost:3000          # Twenty CRM
```

## Packages

| Package | Description |
|---------|-------------|
| `@consuelo/dialer` | Programmable dialer with Twilio, local presence, caller ID locking |
| `@consuelo/coaching` | AI coaching engine with Groq/OpenAI, playbook management |
| `@consuelo/analytics` | Call analytics, transcription processing, metrics aggregation |
| `@consuelo/contacts` | Contact management, CSV import, queue system |
| `@consuelo/api` | Framework-agnostic REST API layer with auth + rate limiting |
| `@consuelo/cli` | CLI tool — init, call, coach, contacts, analytics, status |
| `@consuelo/sdk` | Unified package re-exporting all modules |
| `@consuelo/metering` | API key management, usage tracking, billing |
| `@consuelo/workspace` | Structured data store for research, projects, decisions |

## Quick Start

```bash
curl -fsSL https://raw.githubusercontent.com/consuelohq/OpenSaaS/main/scripts/install.sh | bash
```

Or install directly:

```bash
npm install @consuelo/sdk
```

## Architecture

Every package follows the same pattern:
- A main class wrapping a **pluggable store/provider interface**
- External deps (Twilio, OpenAI) as **optional peer dependencies**
- Barrel exports from `src/index.ts`
- Zero hard dependencies on infrastructure

```
@consuelo/sdk
├── dialer      → TwilioProvider (or bring your own)
├── coaching    → GroqProvider / OpenAIProvider (or bring your own)
├── analytics   → AnalyticsStore interface
├── contacts    → StorageProvider interface
├── metering    → MeteringStore interface
└── workspace   → WorkspaceStore interface
```

## Development

```bash
npm install
npx tsc --noEmit -p packages/<package>/tsconfig.json
```

## Contributors

<!-- ALL-CONTRIBUTORS-LIST:START -->
| <a href="https://github.com/kokayicobb"><img src="https://github.com/kokayicobb.png" width="60"/><br/><b>Ko</b></a> | <a href="https://github.com/apps/suelo-kiro"><img src="https://avatars.githubusercontent.com/in/2827865?v=4" width="60"/><br/><b>Kiro</b></a> | <a href="https://github.com/apps/linear"><img src="https://avatars.githubusercontent.com/in/20150?v=4" width="60"/><br/><b>Linear</b></a> |
|:---:|:---:|:---:|
| 💡 📋 | 💻 📖 🚇 | 📋 |
<!-- ALL-CONTRIBUTORS-LIST:END -->

## License

MIT
