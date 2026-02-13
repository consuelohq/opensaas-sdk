import chalk from 'chalk';
import ora, { type Ora } from 'ora';
import { createLogger } from '@consuelo/logger';

const logger = createLogger('CLI:UI');

export function printBanner(): void {
  const rule = chalk.dim('─'.repeat(41));
  logger.info('');
  logger.info(`            ${chalk.bold.white('O P E N S A A S')}`);
  logger.info(`            ${chalk.dim('made by consuelo')}`);
  logger.info('');
  logger.info(`            ${chalk.white('make more sales.')}`);
  logger.info('');
  logger.info(`  ${rule}`);
  logger.info('');
}

export function printRule(): void {
  logger.info('');
  logger.info(`  ${chalk.dim('─'.repeat(41))}`);
  logger.info('');
}

export function printEnd(): void {
  logger.info('');
  logger.info(`  ${chalk.dim('─'.repeat(41))}`);
  logger.info('');
  logger.info(`            ${chalk.white('win the day!')}`);
  logger.info('');
}

export function spinner(text: string): Ora {
  return ora({ text, color: 'cyan' });
}

export function success(msg: string): void {
  logger.info(`${chalk.green('✓')} ${msg}`);
}

export function info(msg: string): void {
  logger.info(`${chalk.blue('ℹ')} ${msg}`);
}
