# OpenSaaS

Open-source sales infrastructure SDK. Extract of Consuelo's core platform into modular, composable packages.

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
| <img src="https://github.com/kokayicobb.png" width="60" alt="Ko"/> | <img src="https://img.icons8.com/fluency/96/bot.png" width="60" alt="Kiro"/> | <img src="https://img.icons8.com/fluency/96/task.png" width="60" alt="Linear Agent"/> |
|:---:|:---:|:---:|
| **[Ko](https://github.com/kokayicobb)** | **[Kiro](https://kiro.dev)** | **[Linear Agent](https://linear.app)** |
| 💡 📋 | 💻 📖 🚇 | 📋 |
<!-- ALL-CONTRIBUTORS-LIST:END -->

## License

MIT
