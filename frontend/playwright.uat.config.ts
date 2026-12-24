import { defineConfig, devices } from '@playwright/test';

const BASE_URL = process.env.E2E_BASE_URL ?? 'https://localhost:8443';

/**
 * UAT dry run (docs/10, WBS 4.2) against a FRESH stack: `make uat` starts one, runs this, writes the
 * log and removes the stack. The files run in name order: 00 creates the administrator and loads
 * the demo data, the others use the demo accounts. One worker: the cases share one database.
 */
export default defineConfig({
	testDir: './uat',
	fullyParallel: false,
	workers: 1,
	retries: 0,
	timeout: 90_000,
	expect: { timeout: 10_000 },
	reporter: [['list'], ['json', { outputFile: 'uat/.results.json' }]],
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
