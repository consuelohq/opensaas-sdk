#!/usr/bin/env node

import { Command } from 'commander';
import { initCommand } from './commands/init.js';
import { callCommand } from './commands/call.js';
import { coachCommand } from './commands/coach.js';
import { contactsCommand } from './commands/contacts.js';
import { analyticsCommand } from './commands/analytics.js';
import { statusCommand } from './commands/status.js';
import './output.js';

const program = new Command();

program
  .name('consuelo')
  .description('AI-powered sales toolkit')
  .version('0.0.1')
  .option('--json', 'machine-readable output')
  .option('--quiet', 'suppress output')
  .hook('preAction', (_thisCommand, actionCommand) => {
    const opts = actionCommand.optsWithGlobals();
    if (opts.json) globalThis.__consuelo_json = true;
    if (opts.quiet) globalThis.__consuelo_quiet = true;
  });

program
  .command('init')
  .description('interactive setup wizard')
  .option('--managed', 'use hosted infrastructure')
  .action(async (opts) => {
    await initCommand({ managed: opts.managed });
  });

program
  .command('call')
  .description('make a call with AI coaching')
  .argument('<number>', 'phone number to call')
  .action(async (number) => {
    await callCommand(number);
  });

program
  .command('coach')
  .description('analyze a call transcript')
  .option('--transcript <file>', 'path to transcript file')
  .action(async (opts) => {
    await coachCommand({ transcript: opts.transcript });
  });

program
  .command('contacts')
  .description('manage contacts (list|add|import)')
  .argument('[action]', 'action to perform', 'list')
  .argument('[args...]', 'additional arguments')
  .action(async (action, args) => {
    await contactsCommand(action, args);
  });

program
  .command('analytics')
  .description('get call analytics')
  .argument('[callSid]', 'call SID to analyze', '')
  .action(async (callSid) => {
    await analyticsCommand(callSid);
  });

program
  .command('status')
  .description('show config and account status')
  .action(async () => {
    await statusCommand();
  });

program.parseAsync().catch((err) => {
  console.error(`error: ${err.message}`);
  process.exit(1);
});
