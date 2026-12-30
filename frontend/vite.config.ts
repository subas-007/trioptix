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
			// English only (owner's decision, 2026-12-24).
			strategy: ['baseLocale']
		}),
		sveltekit({
			adapter: adapter(),
			// Form actions keep SvelteKit's origin check (Spec §4.1); no cross-origin form posts trusted.
			csrf: { trustedOrigins: [] },
			// P3-3: the page's CSP, sent by SvelteKit with a fresh nonce for its own inline scripts, so
			// no other inline script runs ('unsafe-inline' is gone from script-src). Styles keep
			// 'unsafe-inline': Svelte and the charts set style attributes. Caddy adds the same policy,
			// without the nonce, only to responses that carry none.
			csp: {
				mode: 'auto',
				directives: {
					'default-src': ['self'],
					'script-src': ['self'],
					'style-src': ['self', 'unsafe-inline'],
					'img-src': ['self', 'data:'],
					'object-src': ['none'],
					'frame-ancestors': ['none'],
					'base-uri': ['self'],
					'form-action': ['self']
				}
			}
		})
	],
	test: {
		include: ['tests/**/*.test.ts'],
		environment: 'jsdom'
	}
});
