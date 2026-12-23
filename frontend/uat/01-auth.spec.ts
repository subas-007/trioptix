/** A. Authentication & access tokens (F-01, F-02). */
import {
	ADMIN,
	BASE,
	PASSWORD,
	RUN,
	anon,
	apiAs,
	demo,
	evidence,
	expect,
	forget,
	login,
	method,
	ok,
	request,
	test
} from './lib.ts';

test.describe.configure({ mode: 'serial' });

/** A throwaway user (rate limiting, password change and deactivation must not touch demo accounts). */
async function makeUser(
	prefix: string,
	groupName = 'Demo – Corp IT - Analyst'
): Promise<{ id: string; email: string }> {
	const admin = await apiAs(ADMIN.email);
	const email = `${prefix}-${RUN}@uat.test`;
	const user = await ok<{ id: string }>(
		await admin.post('/api/users/', { data: { email, password: PASSWORD, first_name: prefix } })
	);
	const groups = await ok<{ results: { id: string; name: string }[] }>(
		await admin.get(`/api/user-groups/?search=${encodeURIComponent(groupName)}&limit=50`)
	);
	const group = groups.results.find((g) => g.name === groupName);
	if (!group) throw new Error(`no group ${groupName}`);
	await ok(
		await admin.post(`/api/user-groups/${group.id}/members/`, { data: { add: [user.id], remove: [] } })
	);
	return { id: user.id, email };
}

test('UAT-AUTH-01 Successful login', async ({ page }) => {
	method('UI');
	await page.context().clearCookies();
	await page.goto('/');
	await expect(page).toHaveURL(/\/login/);
	await page.getByLabel('Email').fill(demo.analyst);
	await page.getByLabel('Password').fill(process.env.UAT_DEMO_PASSWORD ?? '');
	await page.getByRole('button', { name: 'Sign in' }).click();
	await expect(page).toHaveURL(/\/analytics/);
	await page.getByRole('button', { name: 'Account menu' }).click();
	await expect(page.getByRole('menu')).toContainText('Ana');
	evidence('/ → /login → /analytics; the account menu shows "Ana Analyst".');
});

test('UAT-AUTH-02 Wrong password, generic message', async ({ page }) => {
	method('UI');
	await page.context().clearCookies();
	await page.goto('/login');
	await page.getByLabel('Email').fill(demo.analyst);
	await page.getByLabel('Password').fill('Wrong-password-123');
	await page.getByRole('button', { name: 'Sign in' }).click();
	await expect(page.getByText('Invalid credentials.')).toBeVisible();
	evidence('"Invalid credentials." shown; nothing says which part was wrong.');
});

test('UAT-AUTH-03 Unknown email, same message', async ({ page }) => {
	method('UI+API');
	await page.context().clearCookies();
	await page.goto('/login');
	await page.getByLabel('Email').fill('nobody@demo.local');
	await page.getByLabel('Password').fill('Wrong-password-123');
	await page.getByRole('button', { name: 'Sign in' }).click();
	await expect(page.getByText('Invalid credentials.')).toBeVisible();
	const a = await anon();
	const r1 = await a.post('/api/iam/login/', {
		data: { email: 'nobody@demo.local', password: 'x-Wrong-123456' }
	});
	const r2 = await a.post('/api/iam/login/', { data: { email: demo.reader, password: 'x-Wrong-123456' } });
	expect(r1.status()).toBe(r2.status());
	expect(await r1.text()).toBe(await r2.text());
	evidence(
		`Same page message; API: unknown email and wrong password both ${r1.status()} with an identical body.`
	);
});

test('UAT-AUTH-04 Rate limiting', async ({ page }) => {
	method('UI');
	const u = await makeUser('throttle');
	await page.context().clearCookies();
	await page.goto('/login');
	for (let i = 1; i <= 6; i++) {
		await page.getByLabel('Email').fill(u.email);
		await page.getByLabel('Password').fill(`Wrong-pass-${i}-xx`);
		await page.getByRole('button', { name: 'Sign in' }).click();
		if (i < 6) await expect(page.getByText('Invalid credentials.')).toBeVisible();
	}
	await expect(page.getByText(/Too many failed attempts/)).toBeVisible();
	await page.getByLabel('Email').fill(u.email);
	await page.getByLabel('Password').fill(PASSWORD);
	await page.getByRole('button', { name: 'Sign in' }).click();
	await expect(page.getByText(/Too many failed attempts/)).toBeVisible();
	await expect(page).toHaveURL(/\/login/);
	evidence('6th wrong attempt: "Too many failed attempts…"; the correct password is then refused too.');
});

test('UAT-AUTH-05 Token not exposed to JS', async ({ page }) => {
	method('UI');
	await login(page, demo.analyst);
	const cookie = (await page.context().cookies()).find((c) => c.name === 'token');
	expect(cookie).toBeTruthy();
	expect(cookie?.httpOnly).toBe(true);
	expect(cookie?.secure).toBe(true);
	expect(cookie?.sameSite).toBe('Lax');
	const js = await page.evaluate(() => document.cookie);
	expect(js).not.toContain('token=');
	evidence(
		`Cookie "token": HttpOnly=${cookie?.httpOnly}, Secure=${cookie?.secure}, SameSite=${cookie?.sameSite}; document.cookie has no token.`
	);
});

test('UAT-AUTH-06 Logout revokes', async ({ page }) => {
	method('UI+API');
	await login(page, demo.analyst);
	const token = (await page.context().cookies()).find((c) => c.name === 'token')?.value ?? '';
	await page.getByRole('button', { name: 'Account menu' }).click();
	await page.getByRole('menuitem', { name: 'Log out' }).click();
	await expect(page).toHaveURL(/\/login/);
	const ctx = await request.newContext({ baseURL: BASE, ignoreHTTPSErrors: true });
	const res = await ctx.get('/api/iam/current-user/', { headers: { Authorization: `Token ${token}` } });
	expect(res.status()).toBe(401);
	evidence(`Logged out to /login; the old token replayed against /api/iam/current-user/ → ${res.status()}.`);
});

test('UAT-AUTH-09 Password policy & change', async ({ page }) => {
	method('UI');
	const u = await makeUser('pwchange');
	await login(page, u.email, PASSWORD);
	await page.goto('/settings/password');
	await page.getByLabel('Current password').fill(PASSWORD);
	await page.getByLabel('New password').fill('short');
	await page.getByRole('button', { name: 'Change password' }).click();
	await expect(page.getByText('Use at least 12 characters.')).toBeVisible();
	const next = 'Brand-New-Pass-2026!';
	await page.getByLabel('Current password').fill(PASSWORD);
	await page.getByLabel('New password').fill(next);
	await page.getByRole('button', { name: 'Change password' }).click();
	await expect(page.getByText(/Password changed/)).toBeVisible();
	await login(page, u.email, next);
	await expect(page).toHaveURL(/\/analytics/);
	evidence('"short" refused ("Use at least 12 characters."); a valid one accepted; signed in again with it.');
});

let pat = '';
let patUser = { id: '', email: '' };

test('UAT-AUTH-10 Create & use PAT', async ({ page }) => {
	method('UI+API');
	patUser = await makeUser('patuser');
	await login(page, patUser.email, PASSWORD);
	await page.goto('/settings/tokens');
	await page.getByLabel('Name').fill('ci');
	await page.getByLabel('Valid for (days)').fill('30');
	await page.getByRole('button', { name: 'New token' }).click();
	const secret = page.getByLabel('New token value');
	await expect(secret).toBeVisible();
	pat = await secret.inputValue();
	expect(pat.length).toBeGreaterThan(20);
	const ctx = await request.newContext({ baseURL: BASE, ignoreHTTPSErrors: true });
	const res = await ctx.get('/api/applied-controls/', { headers: { Authorization: `Token ${pat}` } });
	expect(res.status()).toBe(200);
	const body = (await res.json()) as { results: { folder: { str: string } }[] };
	expect(body.results.every((r) => r.folder.str.includes('Corp IT'))).toBe(true);
	await page.reload();
	await expect(page.getByLabel('New token value')).toHaveCount(0);
	const row = page.getByRole('row', { name: /^ci / });
	await expect(row).not.toContainText(/Never|—$/);
	evidence(
		`Secret shown once (gone after reload); curl with the PAT → 200, ${body.results.length} controls, all in Corp IT; "Last used" filled.`
	);
});

test('UAT-AUTH-11 Revoke PAT & deactivate user', async ({ page }) => {
	method('UI+API');
	await login(page, patUser.email, PASSWORD);
	await page.goto('/settings/tokens');
	await page.getByRole('button', { name: 'Revoke ci' }).click();
	await page.getByRole('dialog').getByRole('button', { name: 'Revoke' }).click();
	await expect(page.getByText('Token revoked.')).toBeVisible();
	const ctx = await request.newContext({ baseURL: BASE, ignoreHTTPSErrors: true });
	const r1 = await ctx.get('/api/applied-controls/', { headers: { Authorization: `Token ${pat}` } });
	expect(r1.status()).toBe(401);
	// A second PAT, to show deactivation stops every token.
	const own = await apiAs(patUser.email);
	const second = await ok<{ token: string }>(
		await own.post('/api/iam/auth-tokens/', { data: { name: 'two', expiry_days: 5 } })
	);
	const admin = await apiAs(ADMIN.email);
	await ok(await admin.post(`/api/users/${patUser.id}/deactivate/`));
	const r2 = await ctx.get('/api/applied-controls/', { headers: { Authorization: `Token ${second.token}` } });
	expect(r2.status()).toBe(401);
	forget(patUser.email);
	await page.context().clearCookies();
	await page.goto('/login');
	await page.getByLabel('Email').fill(patUser.email);
	await page.getByLabel('Password').fill(PASSWORD);
	await page.getByRole('button', { name: 'Sign in' }).click();
	await expect(page.getByText('Invalid credentials.')).toBeVisible();
	evidence(
		`Revoked PAT → ${r1.status()}; after deactivation another PAT → ${r2.status()} and login shows "Invalid credentials.".`
	);
});

test('UAT-AUTH-12 Safe next redirect', async ({ page }) => {
	method('UI');
	await page.context().clearCookies();
	await page.goto('/login?next=https://evil.example');
	await page.getByLabel('Email').fill(demo.reader);
	await page.getByLabel('Password').fill(process.env.UAT_DEMO_PASSWORD ?? '');
	await page.getByRole('button', { name: 'Sign in' }).click();
	await page.waitForURL((u) => !u.pathname.startsWith('/login'));
	expect(new URL(page.url()).origin).toBe(BASE);
	for (const next of ['//evil.example', '/\\evil.example', 'javascript:alert(1)']) {
		await page.context().clearCookies();
		await page.goto(`/login?next=${encodeURIComponent(next)}`);
		await page.getByLabel('Email').fill(demo.reader);
		await page.getByLabel('Password').fill(process.env.UAT_DEMO_PASSWORD ?? '');
		await page.getByRole('button', { name: 'Sign in' }).click();
		await page.waitForURL((u) => !u.pathname.startsWith('/login'));
		expect(new URL(page.url()).origin).toBe(BASE);
	}
	evidence(
		`next=https://evil.example, //evil.example, /\\evil.example and javascript: all land on ${new URL(page.url()).pathname}.`
	);
});
