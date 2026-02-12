import { Dialer } from '@consuelo/dialer';
import { loadConfig } from '../config.js';
import { log, error, json, isJson } from '../output.js';

const E164_RE = /^\+[1-9]\d{1,14}$/;

export async function callCommand(number: string): Promise<void> {
  if (!number) {
    error('phone number required — usage: consuelo call <number>');
    process.exit(1);
  }

  if (!E164_RE.test(number)) {
    error(`invalid phone number "${number}" — must be E.164 format (e.g. +15551234567)`);
    process.exit(1);
  }

  const config = loadConfig();

  if (!config.twilioAccountSid || !config.twilioAuthToken) {
    if (!config.managed) {
      error('not configured — run `consuelo init` first');
      process.exit(1);
    }
  }

  const dialer = new Dialer({
    credentials: {
      accountSid: config.twilioAccountSid!,
      authToken: config.twilioAuthToken!,
    },
    defaultNumber: config.twilioPhoneNumber,
  });

  log(`calling ${number}...`);

  let result;
  try {
    result = await dialer.dial({
      to: number,
      from: config.twilioPhoneNumber ?? '',
      userId: 'cli',
    });
  } catch (err: unknown) {
    const msg = err instanceof Error ? err.message : String(err);
    if (isJson()) {
      json({ success: false, error: msg });
    } else {
      error(msg);
    }
    process.exit(1);
  }

  if (!result.success) {
    if (isJson()) {
      json({ success: false, error: result.error });
    } else {
      error(result.error ?? 'call failed');
    }
    process.exit(1);
  }

  if (isJson()) {
    json({ success: true, callSid: result.callSid, selectionMethod: result.selectionMethod });
  } else {
    log(`connected — callSid: ${result.callSid}`);
  }
}
