/** Simple output helpers — routes through structured logger */

import { createLogger } from '@consuelo/logger';

const logger = createLogger('CLI');

declare global {
  // eslint-disable-next-line no-var
  var __consuelo_quiet: boolean | undefined;
  // eslint-disable-next-line no-var
  var __consuelo_json: boolean | undefined;
}

export function log(msg: string): void {
  if (!globalThis.__consuelo_quiet) logger.info(msg);
}

export function error(msg: string): void {
  logger.error(msg);
}

export function json(data: unknown): void {
  logger.info(JSON.stringify(data, null, 2));
}

export function isJson(): boolean {
  return !!globalThis.__consuelo_json;
}
