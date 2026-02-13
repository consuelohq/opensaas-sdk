import chalk from 'chalk';
import ora, { type Ora } from 'ora';

// use console.log directly for UI output — the structured logger
// adds timestamps and tags that break the clean document layout
function print(msg = ''): void {
  // eslint-disable-next-line no-console -- intentional: UI output must be clean
  console.log(msg);
}

export function printBanner(): void {
  const rule = chalk.dim('─'.repeat(41));
  print();
  print(`            ${chalk.bold.white('O P E N S A A S')}`);
  print(`            ${chalk.dim('made by consuelo')}`);
  print();
  print(`            ${chalk.white('make more sales.')}`);
  print();
  print(`  ${rule}`);
  print();
}

export function printRule(): void {
  print();
  print(`  ${chalk.dim('─'.repeat(41))}`);
  print();
}

export function printEnd(): void {
  print();
  print(`  ${chalk.dim('─'.repeat(41))}`);
  print();
  print(`            ${chalk.white('win the day!')}`);
  print();
}

export function spinner(text: string): Ora {
  return ora({ text, color: 'cyan' });
}

export function success(msg: string): void {
  print(`${chalk.green('✓')} ${msg}`);
}

export function info(msg: string): void {
  print(`${chalk.blue('ℹ')} ${msg}`);
}
