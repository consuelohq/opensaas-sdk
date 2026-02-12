import chalk from 'chalk';
import ora, { type Ora } from 'ora';
import { createLogger } from '@consuelo/logger';

const logger = createLogger('CLI:UI');

export const BANNER = `
  ██████╗ ██████╗ ███████╗███╗   ██╗███████╗ █████╗ ███████╗
 ██╔═══██╗██╔══██╗██╔════╝████╗  ██║██╔════╝██╔══██╗██╔════╝
 ██║   ██║██████╔╝█████╗  ██╔██╗ ██║███████╗███████║███████╗
 ██║   ██║██╔═══╝ ██╔══╝  ██║╚██╗██║╚════██║██╔══██║╚════██║
 ╚██████╔╝██║     ███████╗██║ ╚████║███████║██║  ██║███████║
  ╚═════╝ ╚═╝     ╚══════╝╚═╝  ╚═══╝╚══════╝╚═╝  ╚═╝╚══════╝
                                                    v0.1.0
`;

export function printBanner(): void {
  logger.info(chalk.cyan(BANNER));
  logger.info(chalk.dim('Welcome to OpenSaaS! Let\'s get you set up.\n'));
}

export function spinner(text: string): Ora {
  return ora({ text, color: 'cyan' });
}

export function success(msg: string): void {
  logger.info(`${chalk.green('✓')} ${msg}`);
}

export function error(msg: string): void {
  logger.error(`${chalk.red('✗')} ${msg}`);
}

export function info(msg: string): void {
  logger.info(`${chalk.blue('ℹ')} ${msg}`);
}
