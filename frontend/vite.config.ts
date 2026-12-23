import { paraglideVitePlugin } from '@inlang/paraglide-js';
import adapter from '@sveltejs/adapter-node';
import { sveltekit } from '@sveltejs/kit/vite';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'vitest/config';

export default defineConfig({
	plugins: [
		tailwindcss(),
		paraglideVitePlugin({
			project: './project.inlang',
			outdir: './src/lib/paraglide',
			strategy: ['cookie', 'preferredLanguage', 'baseLocale']
		}),
		sveltekit({
			adapter: adapter(),
			// Form actions keep SvelteKit's origin check (Spec §4.1); no cross-origin form posts trusted.
			csrf: { trustedOrigins: [] }
		})
	],
	test: {
		include: ['tests/**/*.test.ts'],
		environment: 'jsdom'
	}
});
