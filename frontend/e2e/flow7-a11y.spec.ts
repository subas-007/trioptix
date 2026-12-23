/**
 * The a11y suite (Spec §14, NFR-A11Y-01): axe WCAG 2.1 A/AA on the main screens, in the light and the
 * dark scheme. Runs after E2E-1, so the demo data fills the pages it checks.
 */
import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

const STATIC = [
	'/analytics',
	'/my-assignments',
	'/compliance-assessments',
	'/requirement-assignments',
	'/evidences',
	'/risk-assessments',
	'/risk-scenarios',
	'/vulnerabilities',
	'/applied-controls',
	'/assets',
	'/libraries',
	'/risk-matrices',
	'/settings/general',
	'/settings/preferences'
];

/** The first object of a list, opened from its "View" link. */
const DETAIL = [
	'/compliance-assessments',
	'/risk-assessments',
	'/risk-scenarios',
	'/assets',
	'/vulnerabilities'
];

async function signIn(page: Page) {
	await page.goto('/login');
	await page.getByLabel('Email').fill(process.env.E2E_ADMIN_EMAIL ?? '');
	await page.getByLabel('Password').fill(process.env.E2E_ADMIN_PASSWORD ?? '');
	await page.getByRole('button', { name: 'Sign in' }).click();
	await page.waitForURL((url) => !url.pathname.startsWith('/login'));
}

async function check(page: Page, path: string) {
	await page.goto(path);
	await page.waitForLoadState('networkidle');
	const { violations } = await new AxeBuilder({ page })
		.withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
		.analyze();
	const summary = violations.map(
		(v) => `${v.id} (${v.impact}): ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`
	);
	expect.soft(summary, `${path}`).toEqual([]);
}

for (const theme of ['light', 'dark'] as const) {
	test.describe(`${theme} scheme`, () => {
		test.beforeEach(async ({ page, baseURL }) => {
			await page
				.context()
				.addCookies([{ name: 'theme', value: theme, url: baseURL ?? 'https://localhost:8443' }]);
		});

		test('sign-in page', async ({ page }) => {
			await check(page, '/login');
		});

		test('main screens', async ({ page }) => {
			test.setTimeout(180_000);
			await signIn(page);
			for (const path of STATIC) await check(page, path);
			for (const list of DETAIL) {
				await page.goto(list);
				const href = await page
					.getByRole('link', { name: /^View / })
					.first()
					.getAttribute('href');
				if (href) await check(page, href);
			}
			await page.goto('/compliance-assessments');
			await page.getByRole('link', { name: /^View Demo – Baseline audit/ }).click();
			const requirement = await page
				.locator('a[href^="/requirement-assessments/"]')
				.first()
				.getAttribute('href');
			if (requirement) await check(page, requirement);
		});
	});
}
