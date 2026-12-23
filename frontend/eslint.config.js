import js from '@eslint/js';
import svelte from 'eslint-plugin-svelte';
import globals from 'globals';
import ts from 'typescript-eslint';

export default ts.config(
	js.configs.recommended,
	...ts.configs.recommended,
	...svelte.configs.recommended,
	{ languageOptions: { globals: { ...globals.browser, ...globals.node } } },
	{
		files: ['**/*.svelte', '**/*.svelte.ts'],
		languageOptions: {
			parserOptions: { projectService: true, extraFileExtensions: ['.svelte'], parser: ts.parser }
		}
	},
	{
		rules: {
			// Spec §8.6: no unsanitised HTML.
			'svelte/no-at-html-tags': 'error',
			// No `paths.base` is configured (the app is served at /), so resolve() would add nothing.
			'svelte/no-navigation-without-resolve': 'off'
		}
	},
	{ ignores: ['.svelte-kit/', 'build/', 'src/lib/paraglide/', 'test-results/', 'playwright-report/'] }
);
