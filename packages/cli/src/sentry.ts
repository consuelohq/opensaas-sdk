import * as Sentry from '@sentry/node';

const EXPECTED_ERRORS = ['missing config', 'invalid input', 'not authenticated', 'ENOENT'];

function isExpectedError(err: unknown): boolean {
  const msg = err instanceof Error ? err.message : String(err);
  return EXPECTED_ERRORS.some((e) => msg.toLowerCase().includes(e));
}

export function initCliSentry(): void {
  const dsn = process.env.SENTRY_DSN;
  if (!dsn) return;

  Sentry.init({
    dsn,
    environment: process.env.NODE_ENV ?? 'development',
  });
}

export function captureCliError(err: unknown): void {
  if (isExpectedError(err)) return;
  Sentry.captureException(err instanceof Error ? err : new Error(String(err)));
}

export { Sentry };
