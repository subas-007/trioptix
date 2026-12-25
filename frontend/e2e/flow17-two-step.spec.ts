/**
 * R3-1 (docs/14 exit gate): a person turns on two-step sign-in with an authenticator app, signs in
 * with a code and with a recovery code; with the policy on, a new account sets one up at sign-in.
 */
import { createHmac } from 'node:crypto';
import { expect, request, test, type APIRequestContext, type Page } from '@playwright/test';
import { PASSWORD, world } from './world.ts';

const BASE = process.env.E2E_BASE_URL ?? 'https://localhost:8443';

/** RFC 6238 code for a base32 secret, `ahead` steps of 30 seconds from now. */
function totp(secret: string, ahead = 0): string {
	const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
	let bits = '';
	for (const ch of secret.replace(/=+$/, '')) bits += alphabet.indexOf(ch).toString(2).padStart(5, '0');
	const key = Buffer.from(bits.match(/.{8}/g)!.map((b) => parseInt(b, 2)));
	const counter = Buffer.alloc(8);
	counter.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000) + ahead));
	const mac = createHmac('sha1', key).update(counter).digest();
	const offset = mac[mac.length - 1]! & 0xf;
	return String((mac.readUInt32BE(offset) & 0x7fffffff) % 1_000_000).padStart(6, '0');
}

async function admin(): Promise<APIRequestContext> {
	const anon = await request.newContext({ baseURL: BASE, ignoreHTTPSErrors: true });
	const res = await anon.post('/api/iam/login/', {
		data: { email: process.env.E2E_ADMIN_EMAIL, password: process.env.E2E_ADMIN_PASSWORD }
	});
	const { token } = (await res.json()) as { token: string };
	await anon.dispose();
	return request.newContext({
		baseURL: BASE,
		ignoreHTTPSErrors: true,
		extraHTTPHeaders: { Authorization: `Token ${token}` }
	});
}

async function newUser(api: APIRequestContext, email: string): Promise<string> {
	const res = await api.post('/api/users/', { data: { email, password: PASSWORD, first_name: 'Secure' } });
	expect(res.ok()).toBeTruthy();
	return ((await res.json()) as { id: string }).id;
}

async function password(page: Page, email: string) {
	await page.context().clearCookies();
	await page.goto('/login');
	await page.getByLabel('Email').fill(email);
	await page.getByLabel('Password').fill(PASSWORD);
	await page.getByRole('button', { name: 'Sign in' }).click();
}

test('two-step sign-in with an app code and a recovery code', async ({ page }) => {
	const w = world();
	const email = `secure-${w.run}@e2e.test`;
	const api = await admin();
	const id = await newUser(api, email);
	try {
		await password(page, email);
		await page.waitForURL((url) => !url.pathname.startsWith('/login'));
		await page.goto('/settings/security');
		await page.getByRole('button', { name: 'Set up' }).click();
		const secret = (await page.locator('code.select-all').textContent())!.trim();
		await page.getByRole('textbox', { name: 'Code', exact: true }).fill(totp(secret));
		await page.getByRole('button', { name: 'Turn on' }).click();
		await expect(page.getByRole('heading', { name: 'Two-step sign-in is on' })).toBeVisible();
		const codes = await page
			.getByRole('group', { name: 'Recovery codes' })
			.getByRole('listitem')
			.allTextContents();
		expect(codes).toHaveLength(10);
		await expect(page.getByText('On. Sign-in asks for a code from your app.')).toBeVisible();

		// The password alone is no longer enough; a wrong code is refused, the next step's code works.
		await password(page, email);
		await page.waitForURL(/\/login\/two-factor$/);
		await page.getByRole('textbox', { name: 'Code', exact: true }).fill('000000');
		await page.getByRole('button', { name: 'Verify' }).click();
		await expect(page.getByText(/code is not/)).toBeVisible();
		await page.getByRole('textbox', { name: 'Code', exact: true }).fill(totp(secret, 1));
		await page.getByRole('button', { name: 'Verify' }).click();
		await page.waitForURL((url) => !url.pathname.startsWith('/login'));

		// A recovery code works once.
		await password(page, email);
		await page.waitForURL(/\/login\/two-factor$/);
		await page.getByRole('button', { name: 'Use a recovery code' }).click();
		await page.getByRole('textbox', { name: 'Recovery code', exact: true }).fill(codes[0]!);
		await page.getByRole('button', { name: 'Verify' }).click();
		await page.waitForURL((url) => !url.pathname.startsWith('/login'));
		await page.goto('/settings/security');
		await expect(page.getByText('Unused codes left: 9')).toBeVisible();
	} finally {
		await api.post(`/api/users/${id}/deactivate/`);
		await api.dispose();
	}
});

test('with the policy on, a new account sets up two-step sign-in when it signs in', async ({ page }) => {
	const w = world();
	const email = `enrol-${w.run}@e2e.test`;
	const api = await admin();
	const id = await newUser(api, email);
	const on = await api.patch('/api/iam/sign-in-settings/', { data: { require_two_factor: true } });
	expect(on.ok()).toBeTruthy();
	try {
		await password(page, email);
		await page.waitForURL(/\/login\/enroll$/);
		const secret = (await page.locator('code.select-all').textContent())!.trim();
		await page.getByRole('textbox', { name: 'Code', exact: true }).fill(totp(secret));
		await page.getByRole('button', { name: 'Turn on' }).click();
		await expect(page.getByRole('group', { name: 'Recovery codes' }).getByRole('listitem')).toHaveCount(10);
		await page.getByRole('link', { name: 'Continue' }).click();
		await page.waitForURL((url) => !url.pathname.startsWith('/login'));
	} finally {
		await api.patch('/api/iam/sign-in-settings/', { data: { require_two_factor: false } });
		await api.post(`/api/users/${id}/deactivate/`);
		await api.dispose();
	}
});
