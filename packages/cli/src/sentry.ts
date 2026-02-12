import * as Sentry from '@sentry/node';
import { loadConfig } from './config.js';

let initialized = false;

export function initSentry(): void {
  const dsn = process.env.SENTRY_DSN;
  if (!dsn || process.argv.includes('--no-telemetry')) return;

  const config = loadConfig();

  Sentry.init({
    dsn,
    release: process.env.npm_package_version ?? '0.0.1',
    environment: process.env.NODE_ENV ?? 'production',
    beforeSend(event) {
      // scrub sensitive data from extras/contexts
      if (event.extra) {
        delete event.extra['twilioAuthToken'];
        delete event.extra['llmApiKey'];
        delete event.extra['twilioAccountSid'];
      }
      return event;
    },
  });

  Sentry.setTag('managed', String(config.managed ?? false));
  initialized = true;
}

export function captureError(err: unknown, context?: { command?: string; category?: string }): void {
  if (!initialized) return;
  Sentry.captureException(err, {
    tags: {
      command: context?.command ?? 'unknown',
      category: context?.category ?? categorize(err),
    },
  });
}

function categorize(err: unknown): string {
  if (!(err instanceof Error)) return 'unknown';
  const msg = err.message.toLowerCase();
  if (msg.includes('not configured') || msg.includes('missing') || msg.includes('invalid')) return 'config';
  if (msg.includes('timeout') || msg.includes('econnrefused') || msg.includes('fetch')) return 'network';
  if (msg.includes('validation') || msg.includes('format') || msg.includes('phone')) return 'validation';
  return 'unknown';
}
