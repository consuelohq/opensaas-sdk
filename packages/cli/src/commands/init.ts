import inquirer from 'inquirer';
import { createLogger } from '@consuelo/logger';
import { printBanner, printEnd, spinner, success, info } from '../utils/ui.js';
import { saveConfig } from '../config.js';
import { captureError } from '../sentry.js';
import { validateTwilio, validateGroq } from '../validators/index.js';
import { generateEnv } from '../generators/env.js';
import { generateDockerCompose } from '../generators/docker.js';
import { authenticateHosted } from '../auth.js';
import { provisionDockerPostgres, validateConnectionStringFormat } from '../provisioning/database.js';
import { setupWhisper, type WhisperModelSize } from '../provisioning/whisper.js';

const logger = createLogger('CLI:Init');

export async function initCommand(opts: { managed?: boolean }): Promise<void> {
  try {
  printBanner();

  // Quick path for --managed flag
  if (opts.managed) {
    generateEnv({ deploymentType: 'hosted' });
    success('Configured for hosted mode');
    info('Run: npx @consuelo/cli status');
    return;
  }

  // Deployment type selection
  const { deploymentType } = await inquirer.prompt<{ deploymentType: 'hosted' | 'self-hosted' }>([
    {
      type: 'list',
      name: 'deploymentType',
      message: 'Choose deployment type:',
      choices: [
        { name: 'Hosted (Mercury) — we handle infrastructure', value: 'hosted' },
        { name: 'Self-hosted — you control everything', value: 'self-hosted' },
      ],
    },
  ]);

  if (deploymentType === 'hosted') {
    await handleHostedSetup();
  } else {
    await handleSelfHostedSetup();
  }

  printNextSteps(deploymentType);
  printEnd();
  } catch (err: unknown) {
    captureError(err, { command: 'init' });
    throw err;
  }
}

async function handleHostedSetup(): Promise<void> {
  const spin = spinner('Waiting for authentication...').start();

  try {
    const { apiKey, email } = await authenticateHosted();
    spin.succeed(`Authenticated as ${email}`);

    generateEnv({ deploymentType: 'hosted', apiKey });
    success('API key saved to .env');
  } catch (err: unknown) {
    spin.fail(err instanceof Error ? err.message : 'authentication failed');
    captureError(err, { command: 'init' });
    throw err;
  }
}

async function handleSelfHostedSetup(): Promise<void> {
  try {
  // Database setup first
  const { dbChoice } = await inquirer.prompt<{ dbChoice: 'docker' | 'connection' }>([
    {
      type: 'list',
      name: 'dbChoice',
      message: 'Database setup:',
      choices: [
        { name: 'Use Docker (recommended)', value: 'docker' },
        { name: 'Provide connection string', value: 'connection' },
      ],
    },
  ]);

  let databaseUrl: string;
  if (dbChoice === 'docker') {
    databaseUrl = await provisionDockerPostgres();
    success(`Database ready at ${databaseUrl.replace(/:[^:@]+@/, ':****@')}`);
  } else {
    const { url } = await inquirer.prompt<{ url: string }>([
      {
        type: 'input',
        name: 'url',
        message: 'Database URL (postgres://...):',
        validate: (v) => v.startsWith('postgres') || 'Must be a postgres URL',
      },
    ]);
    const valid = validateConnectionStringFormat(url);
    if (!valid) {
      throw new Error('Invalid database connection string');
    }
    databaseUrl = url;
  }

  // Twilio + Groq credentials
  const credentials = await inquirer.prompt<{
    twilioAccountSid: string;
    twilioAuthToken: string;
    twilioPhoneNumber: string;
    groqApiKey: string;
  }>([
    {
      type: 'input',
      name: 'twilioAccountSid',
      message: 'Twilio Account SID:',
      validate: (v) => v.startsWith('AC') || 'Must start with AC',
    },
    {
      type: 'password',
      name: 'twilioAuthToken',
      message: 'Twilio Auth Token:',
      mask: '*',
    },
    {
      type: 'input',
      name: 'twilioPhoneNumber',
      message: 'Twilio Phone Number (E.164):',
      validate: (v) => /^\+\d{10,15}$/.test(v) || 'Must be E.164 format (+1234567890)',
    },
    {
      type: 'password',
      name: 'groqApiKey',
      message: 'Groq API Key:',
      mask: '*',
      validate: (v) => v.startsWith('gsk_') || 'Must start with gsk_',
    },
  ]);

  // Validate credentials
  const spin = spinner('Validating credentials...').start();

  const twilioValid = await validateTwilio(credentials.twilioAccountSid, credentials.twilioAuthToken);
  if (!twilioValid) {
    spin.fail('Invalid Twilio credentials');
    throw new Error('Check your Account SID and Auth Token at https://console.twilio.com');
  }
  spin.text = 'Twilio ✓ Validating Groq...';

  const groqValid = await validateGroq(credentials.groqApiKey);
  if (!groqValid) {
    spin.fail('Invalid Groq API key');
    throw new Error('Get your API key at https://console.groq.com');
  }
  spin.succeed('All credentials validated');

  saveConfig({
    twilioAccountSid: credentials.twilioAccountSid,
    twilioAuthToken: credentials.twilioAuthToken,
    twilioPhoneNumber: credentials.twilioPhoneNumber,
    llmProvider: 'groq',
    llmApiKey: credentials.groqApiKey,
  });

  // Optional: Local Whisper STT
  const { setupStt } = await inquirer.prompt<{ setupStt: boolean }>([
    {
      type: 'confirm',
      name: 'setupStt',
      message: 'Would you like local speech-to-text? (optional, ~75MB download)',
      default: false,
    },
  ]);

  let whisperModelPath: string | undefined;
  if (setupStt) {
    const { modelSize } = await inquirer.prompt<{ modelSize: WhisperModelSize }>([
      {
        type: 'list',
        name: 'modelSize',
        message: 'Choose model size:',
        choices: [
          { name: 'tiny (~75MB) - fastest, good for voice commands', value: 'tiny' },
          { name: 'base (~150MB) - better accuracy', value: 'base' },
        ],
      },
    ]);
    whisperModelPath = await setupWhisper(modelSize);
  }

  generateEnv({ deploymentType: 'self-hosted', databaseUrl, ...credentials, whisperModelPath });
  success('Configuration saved to .env');

  // Generate docker-compose.yml and .env.example
  generateDockerCompose();
  success('Docker files generated');
  } catch (err: unknown) {
    captureError(err, { command: 'init' });
    throw err;
  }
}

function printNextSteps(deploymentType: 'hosted' | 'self-hosted'): void {
  logger.info('\n' + '─'.repeat(50) + '\n');
  logger.info('Next steps:\n');
  if (deploymentType === 'hosted') {
    logger.info('  1. Run: npx @consuelo/cli status');
    logger.info('  2. Start building: https://opensaas.dev/docs');
  } else {
    logger.info('  1. Run: docker-compose up');
    logger.info('  2. Open: http://localhost:3000');
    logger.info('  3. Docs: https://opensaas.dev/docs');
  }
  logger.info('');
}
