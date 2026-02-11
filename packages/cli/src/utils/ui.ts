import chalk from 'chalk';
import ora, { type Ora } from 'ora';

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
  console.log(chalk.cyan(BANNER));
  console.log(chalk.dim('Welcome to OpenSaaS! Let\'s get you set up.\n'));
}

export function spinner(text: string): Ora {
  return ora({ text, color: 'cyan' });
}

export function success(msg: string): void {
  console.log(chalk.green('✓'), msg);
}

export function error(msg: string): void {
  console.log(chalk.red('✗'), msg);
}

export function info(msg: string): void {
  console.log(chalk.blue('ℹ'), msg);
}
