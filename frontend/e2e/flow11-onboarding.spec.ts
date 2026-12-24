/**
 * R2-2 (docs/13 exit gate): a domain manager invites someone into a group; the invitee opens the
 * link, chooses a password and is signed in; the used link is refused. With Mailpit beside the
 * stack, the invitee then resets the password from the emailed link, signs in with the new one,
 * and the used reset link is refused.
 */
import { expect, request, test, type Page } from '@playwright/test';
import { login, pick, world } from './world.ts';

const MAILPIT = process.env.E2E_MAILPIT_URL ?? 'http://localhost:8025';
const FIRST = 'Invited-Pass-2026!x';
const SECOND = 'Reset-Pass-2027!yz';

async function signIn(page: Page, email: string, password: string) {
	await page.context().clearCookies();
	await page.goto('/login');
	await page.getByLabel('Email').fill(email);
	await page.getByLabel('Password').fill(password);
	await page.getByRole('button', { name: 'Sign in' }).click();
}

test('an invitation creates the account; a reset link sets a new password once', async ({ page }) => {
	const w = world();
	const email = `invitee-${w.run}@e2e.test`;
	const group = `${w.domain.name} - Analyst`;

	await login(page, w.users.manager);
	await page.goto('/settings/invitations');
	await page.getByLabel('Email').fill(email);
	await pick(page, 'Group', group, group);
	await page.getByRole('button', { name: 'Invite someone' }).click();
	const link = page.getByRole('textbox', { name: 'Invitation link' });
	await expect(link).toBeVisible();
	const url = new URL(await link.inputValue());
	await expect(page.getByRole('row', { name: new RegExp(email) })).toContainText('Pending');

	// The invitee: a name, a password, and straight in.
	await page.context().clearCookies();
	await page.goto(url.pathname);
	await expect(page.getByText(`You are invited into the group ${group} as ${email}`)).toBeVisible();
	await page.getByLabel('First name').fill('Ivy');
	await page.getByLabel('Password').fill(FIRST);
	await page.getByRole('button', { name: 'Create account' }).click();
	await page.waitForURL((u) => !u.pathname.startsWith('/invite'));
	await expect(page.getByRole('button', { name: /^Notifications/ })).toBeVisible();

	// Used: the same link is refused.
	await page.context().clearCookies();
	await page.goto(url.pathname);
	await expect(page.getByRole('heading', { name: 'This link is invalid or has expired.' })).toBeVisible();

	// Reset by email needs Mailpit (CI runs it; a plain `make up` sends no mail).
	const mailpit = await request.newContext({ baseURL: MAILPIT });
	const up = await mailpit.get('/api/v1/info').catch(() => null);
	if (!up?.ok()) {
		test.info().annotations.push({ type: 'skipped', description: 'Mailpit not running: reset not checked' });
		await mailpit.dispose();
		return;
	}
	await page.goto('/login');
	await page.getByRole('link', { name: 'Forgot your password?' }).click();
	await expect(page.getByRole('heading', { name: 'Reset your password' })).toBeVisible();
	await page.getByLabel('Email').fill(email);
	await page.getByRole('button', { name: 'Send link' }).click();
	await expect(page.getByRole('status').filter({ hasText: 'a link is on its way' })).toBeVisible();

	let resetPath = '';
	await expect
		.poll(
			async () => {
				const res = await mailpit.get('/api/v1/search', {
					params: { query: `to:"${email}" subject:"Reset your password"` }
				});
				const found = (await res.json()) as { messages: { ID: string }[] };
				if (!found.messages.length) return '';
				const msg = await mailpit.get(`/api/v1/message/${found.messages[0]!.ID}`);
				const text = ((await msg.json()) as { Text: string }).Text;
				resetPath = /\/reset-password\/[^\s]+/.exec(text)?.[0] ?? '';
				return resetPath;
			},
			{ timeout: 30_000 }
		)
		.not.toBe('');
	await mailpit.dispose();

	await page.goto(resetPath);
	await page.getByLabel('New password').fill(SECOND);
	await page.getByRole('button', { name: 'Save password' }).click();
	await expect(page.getByRole('status')).toContainText('Password saved');

	await signIn(page, email, FIRST);
	await expect(page.getByText('Invalid credentials')).toBeVisible();
	await signIn(page, email, SECOND);
	await page.waitForURL((u) => !u.pathname.startsWith('/login'));

	// Used: the reset link no longer works.
	await page.context().clearCookies();
	await page.goto(resetPath);
	await page.getByLabel('New password').fill('Third-Pass-2028!zz');
	await page.getByRole('button', { name: 'Save password' }).click();
	await expect(page.getByRole('heading', { name: 'This link is invalid or has expired.' })).toBeVisible();
});
