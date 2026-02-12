import chalk from 'chalk';
import ora, { type Ora } from 'ora';
import { createLogger } from '@consuelo/logger';

const logger = createLogger('CLI:UI');

export function printBanner(): void {
  const pipe = chalk.dim('│');
  logger.info('');
  logger.info(`  ${pipe}`);
  logger.info(`  ${chalk.white('◆')}  ${chalk.bold.white('┏━┓ ┏━┓ ┏━╸ ┏┓╻ ┏━┓ ┏━┓ ┏━┓ ┏━┓')}`);
  logger.info(`  ${pipe}  ${chalk.bold.white('┃ ┃ ┣━┛ ┣╸  ┃┗┫ ┗━┓ ┣━┫ ┣━┫ ┗━┓')}`);
  logger.info(`  ${pipe}  ${chalk.bold.white('┗━┛ ╹   ┗━╸ ╹ ╹ ┗━┛ ╹ ╹ ╹ ╹ ┗━┛')}`);
  logger.info(`  ${pipe}  ${chalk.dim('made by consuelo')}`);
  logger.info(`  ${pipe}`);
  logger.info(`  ${pipe}  ${chalk.white('make more sales.')}`);
  logger.info(`  ${pipe}`);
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
