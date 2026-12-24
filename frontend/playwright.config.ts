import { defineConfig, devices } from '@playwright/test';

const BASE_URL = process.env.E2E_BASE_URL ?? 'https://localhost:8443';

/**
 * E2E against a running stack (Spec §14): `docker compose up`, then `pnpm test:e2e`.
 * E2E_BASE_URL defaults to the local Caddy origin; E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD
 * name an administrator. Each run builds its own domain and users, so runs do not collide.
 */
export default defineConfig({
	testDir: './e2e',
	globalSetup: './e2e/global-setup.ts',
	fullyParallel: false,
	workers: 1,
	retries: process.env.CI ? 1 : 0,
	timeout: 60_000,
	reporter: process.env.CI ? 'github' : 'list',
	use: {
		baseURL: BASE_URL,
		ignoreHTTPSErrors: true,
		// The product tour (release 2) would cover the pages under test: marked as seen. Its own
		// spec starts from an empty storage.
		storageState: {
			cookies: [],
			origins: [
				{ origin: new URL(BASE_URL).origin, localStorage: [{ name: 'trioptix.tourDone', value: '1' }] }
			]
		},
		trace: 'retain-on-failure'
	},
	projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }]
});
