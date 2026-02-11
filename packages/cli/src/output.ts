/** Simple output helpers — no external deps */

declare global {
  // eslint-disable-next-line no-var
  var __consuelo_quiet: boolean | undefined;
  // eslint-disable-next-line no-var
  var __consuelo_json: boolean | undefined;
}

export function log(msg: string): void {
  if (!globalThis.__consuelo_quiet) console.log(msg);
}

export function error(msg: string): void {
  console.error(`error: ${msg}`);
}

export function json(data: unknown): void {
  console.log(JSON.stringify(data, null, 2));
}

export function isJson(): boolean {
  return !!globalThis.__consuelo_json;
}
