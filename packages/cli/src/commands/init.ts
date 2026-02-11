import inquirer from 'inquirer';
import open from 'open';
import { printBanner, spinner, success, error, info } from '../utils/ui.js';
import { validateTwilio, validateGroq, validateDatabase } from '../validators/index.js';
import { generateEnv, type EnvConfig } from '../generators/env.js';

export async function initCommand(opts: { managed?: boolean }): Promise<void> {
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
        { name: 'Hosted (Consuelo Cloud) - We handle infrastructure', value: 'hosted' },
        { name: 'Self-hosted - You control everything', value: 'self-hosted' },
      ],
    },
  ]);

  if (deploymentType === 'hosted') {
    await handleHostedSetup();
  } else {
    await handleSelfHostedSetup();
  }

  printNextSteps(deploymentType);
}

async function handleHostedSetup(): Promise<void> {
  info('Opening browser for authentication...');
  await open('https://console.opensaas.dev/auth/cli');

  const { apiKey } = await inquirer.prompt<{ apiKey: string }>([
    {
      type: 'password',
      name: 'apiKey',
      message: 'Paste your API key from the browser:',
      mask: '*',
      validate: (v) => v.length > 10 || 'Invalid API key',
    },
  ]);

  generateEnv({ deploymentType: 'hosted', apiKey });
  success('Configuration saved to .env');
}

async function handleSelfHostedSetup(): Promise<void> {
  const credentials = await inquirer.prompt<{
    twilioAccountSid: string;
    twilioAuthToken: string;
    twilioPhoneNumber: string;
    groqApiKey: string;
    databaseUrl: string;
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
    {
      type: 'input',
      name: 'databaseUrl',
      message: 'Database URL (postgres://...):',
      validate: (v) => v.startsWith('postgres') || 'Must be a postgres URL',
    },
  ]);

  // Validate credentials
  const spin = spinner('Validating credentials...').start();

  const twilioValid = await validateTwilio(credentials.twilioAccountSid, credentials.twilioAuthToken);
  if (!twilioValid) {
    spin.fail('Invalid Twilio credentials');
    error('Check your Account SID and Auth Token at https://console.twilio.com');
    process.exit(1);
  }
  spin.text = 'Twilio ✓ Validating Groq...';

  const groqValid = await validateGroq(credentials.groqApiKey);
  if (!groqValid) {
    spin.fail('Invalid Groq API key');
    error('Get your API key at https://console.groq.com');
    process.exit(1);
  }
  spin.text = 'Groq ✓ Validating database...';

  const dbValid = await validateDatabase(credentials.databaseUrl);
  if (!dbValid) {
    spin.fail('Invalid database URL');
    error('Must be a valid postgres:// URL');
    process.exit(1);
  }
  spin.succeed('All credentials validated');

  generateEnv({ deploymentType: 'self-hosted', ...credentials });
  success('Configuration saved to .env');
}

function printNextSteps(deploymentType: 'hosted' | 'self-hosted'): void {
  console.log('\n' + '─'.repeat(50) + '\n');
  console.log('Next steps:\n');
  if (deploymentType === 'hosted') {
    console.log('  1. Run: npx @consuelo/cli status');
    console.log('  2. Start building: https://opensaas.dev/docs');
  } else {
    console.log('  1. Run: docker-compose up');
    console.log('  2. Open: http://localhost:3000');
    console.log('  3. Docs: https://opensaas.dev/docs');
  }
  console.log('');
}
