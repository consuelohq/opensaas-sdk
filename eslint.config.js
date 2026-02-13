import eslint from '@eslint/js';
import tseslint from 'typescript-eslint';

export default tseslint.config(
  eslint.configs.recommended,
  ...tseslint.configs.recommendedTypeChecked,
  {
    ignores: ['**/dist/**', '**/node_modules/**', '**/.turbo/**'],
  },
  // type-checked config — point at each package's tsconfig
  {
    languageOptions: {
      parserOptions: {
        projectService: true,
        tsconfigRootDir: import.meta.dirname,
      },
    },
  },
  // root rules — all packages
  {
    files: ['packages/*/src/**/*.ts'],
    rules: {
      // LOGGING: no console.* — use structured logger
      'no-console': 'error',

      // CATCH_TYPING: catch params must be typed as : unknown
      'no-restricted-syntax': [
        'error',
        {
          selector: 'CallExpression[callee.property.name="query"] TemplateLiteral',
          message: 'No template literals in SQL queries — use parameterized queries ($1, $2).',
        },
        {
          selector: 'CatchClause > Identifier:not([typeAnnotation])',
          message: 'Untyped catch param — use catch (err: unknown) with type guards.',
        },
      ],

      // TYPE_SAFETY: no explicit any — use unknown + type guards
      '@typescript-eslint/no-explicit-any': 'error',

      // ERROR_HANDLING: no floating promises — must await or void
      '@typescript-eslint/no-floating-promises': 'error',

      // loosen rules that are noisy in this codebase
      '@typescript-eslint/no-unsafe-assignment': 'off',
      '@typescript-eslint/no-unsafe-member-access': 'off',
      '@typescript-eslint/no-unsafe-call': 'off',
      '@typescript-eslint/no-unsafe-argument': 'off',
      '@typescript-eslint/no-unsafe-return': 'off',
      '@typescript-eslint/require-await': 'off',
      '@typescript-eslint/no-redundant-type-constituents': 'off',
      '@typescript-eslint/no-base-to-string': 'off',
      '@typescript-eslint/restrict-template-expressions': 'off',
      '@typescript-eslint/unbound-method': 'off',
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
