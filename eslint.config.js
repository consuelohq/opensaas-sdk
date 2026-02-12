import eslint from '@eslint/js';
import tseslint from 'typescript-eslint';

export default tseslint.config(
  eslint.configs.recommended,
  ...tseslint.configs.recommended,
  {
    ignores: ['**/dist/**', '**/node_modules/**', '**/.turbo/**'],
  },
  // root rules — all packages
  {
    files: ['packages/*/src/**/*.ts'],
    rules: {
      // LOGGING: no console.* — use structured logger
      'no-console': 'error',

      // SQL_PARAM: ban template literals in query-like calls
      'no-restricted-syntax': [
        'error',
        {
          selector: 'CallExpression[callee.property.name="query"] TemplateLiteral',
          message: 'No template literals in SQL queries — use parameterized queries ($1, $2).',
        },
      ],

      // TYPE_SAFETY: no explicit any without HACK comment
      '@typescript-eslint/no-explicit-any': 'warn',

      // ERROR_HANDLING: no floating promises
      '@typescript-eslint/no-floating-promises': 'off', // needs type-checked — enable when tsconfig wired
    },
  },
  // cli/output.ts exception — this file IS the console wrapper
  {
    files: ['packages/cli/src/output.ts'],
    rules: {
      'no-console': 'off',
    },
  },
  // logger internals — needs console for dev output
  {
    files: ['packages/logger/src/**/*.ts'],
    rules: {
      'no-console': 'off',
    },
  },
);
