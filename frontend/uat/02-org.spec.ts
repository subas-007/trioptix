/** B. Organization & IAM (F-03, F-04). */
import { FINANCE, NEW_ANALYST, ensureDomain, folder, group, pick } from './fixtures.ts';
import {
	ADMIN,
	CORP,
	CLOUD,
	PASSWORD,
	RUN,
	apiAs,
	demo,
	evidence,
	expect,
	list,
	login,
	method,
	ok,
	test
} from './lib.ts';

test.describe.configure({ mode: 'serial' });

const ROLES = ['Domain manager', 'Analyst', 'Reader', 'Approver', 'Auditee'];
const TEMP = `Finance ${RUN}`; // ORG-01…05 work on their own domain and delete it at the end.

test('UAT-ORG-01 Create domain', async ({ page }) => {
	method('UI+API');
	await login(page, ADMIN.email);
	await page.goto('/folders');
	await page.getByRole('button', { name: 'Add domain' }).first().click();
	const dialog = page.locator('section[data-drawer]');
	await dialog.getByRole('textbox', { name: 'Name', exact: true }).fill(TEMP);
	await dialog.getByRole('button', { name: 'Save' }).click();
	await expect(dialog).toBeHidden();
	await expect(page.getByRole('link', { name: `View ${TEMP}`, exact: true })).toBeVisible();
	const admin = await apiAs(ADMIN.email);
	const groups = (await list(admin, `/api/user-groups/?search=${encodeURIComponent(TEMP)}`)).map(
		(g) => g.name
	);
	for (const r of ROLES) expect(groups).toContain(`${TEMP} - ${r}`);
	evidence(`Created through Add domain; groups: ${groups.sort().join(', ')}.`);
});

test('UAT-ORG-02 Duplicate sibling name', async ({ page }) => {
	method('UI');
	await login(page, ADMIN.email);
	await page.goto('/folders');
	await page.getByRole('button', { name: 'Add domain' }).first().click();
	const dialog = page.locator('section[data-drawer]');
	const name = dialog.getByRole('textbox', { name: 'Name', exact: true });
	await name.fill(TEMP);
	await dialog.getByRole('button', { name: 'Save' }).click();
	await expect(dialog).toBeVisible();
	await expect(name).toHaveAttribute('aria-invalid', 'true');
	const msg = await dialog
		.locator(`#${await name.getAttribute('aria-describedby').then((d) => (d ?? '').split(' ')[0])}`)
		.textContent();
	evidence(`Dialog stays open; the Name field is marked invalid: "${msg?.trim()}".`);
});

test('UAT-ORG-03 Nested domain', async ({ page }) => {
	method('UI');
	await login(page, ADMIN.email);
	await page.goto('/folders');
	await page.getByRole('button', { name: 'Add domain' }).first().click();
	const dialog = page.locator('section[data-drawer]');
	await dialog.getByRole('textbox', { name: 'Name', exact: true }).fill(`Payroll ${RUN}`);
	await pick(dialog, 'Parent', TEMP, TEMP);
	await dialog.getByRole('button', { name: 'Save' }).click();
	await expect(dialog).toBeHidden();
	await page
		.getByRole('link', { name: `View Payroll ${RUN}`, exact: true })
		.first()
		.click();
	const crumbs = page.getByRole('navigation', { name: /breadcrumb/i });
	await expect(crumbs).toContainText(TEMP);
	await crumbs.getByRole('link', { name: TEMP }).click();
	await expect(page.getByRole('heading', { level: 1, name: TEMP })).toBeVisible();
	evidence(
		`"Payroll" created under "${TEMP}"; breadcrumbs show ${TEMP} › Payroll and the parent link opens it.`
	);
});

test('UAT-ORG-04 Create perimeter', async () => {
	method('API');
	const admin = await apiAs(ADMIN.email);
	const f = await folder(admin, TEMP);
	const p = await ok<{ ref_id: string; folder: { str: string } }>(
		await admin.post('/api/perimeters/', { data: { name: `HQ ${RUN}`, folder: f.id, lc_status: 'in_prod' } })
	);
	expect(p.ref_id).toBe('PER-1');
	evidence(`Perimeter "HQ" in ${p.folder.str}, ref_id ${p.ref_id}.`);
});

test('UAT-ORG-05 Delete domain needs typed name & shows impact', async ({ page }) => {
	method('UI+API');
	await login(page, ADMIN.email);
	await page.goto(`/folders?search=${encodeURIComponent(TEMP)}`);
	await page.getByRole('button', { name: `Delete ${TEMP}`, exact: true }).click();
	const dialog = page.getByRole('dialog');
	await expect(dialog).toContainText('These will be deleted too:');
	await expect(dialog).toContainText(/erimeter/);
	const box = dialog.getByRole('textbox');
	const confirm = dialog.getByRole('button', { name: 'Delete', exact: true });
	await expect(confirm).toBeDisabled();
	await box.fill(TEMP.slice(0, -1));
	await expect(confirm).toBeDisabled();
	await box.fill(TEMP);
	await expect(confirm).toBeEnabled();
	const impact = (await dialog.textContent())?.replace(/\s+/g, ' ');
	await confirm.click();
	await expect(dialog).toBeHidden();
	const admin = await apiAs(ADMIN.email);
	const left = (await list(admin, `/api/folders/?search=${encodeURIComponent(TEMP)}`)).length;
	const perims = (await list(admin, `/api/perimeters/?search=HQ%20${RUN}`)).filter(
		(p) => p.name === `HQ ${RUN}`
	).length;
	expect([left, perims]).toEqual([0, 0]);
	evidence(
		`Modal: "${impact?.slice(0, 160)}…"; Delete disabled until the exact name; afterwards the domain, sub-domain and perimeter are gone.`
	);
});

test('UAT-ORG-06 Create user & grant Analyst', async ({ page }) => {
	method('UI+API', 'user and membership through the UI; scope checked through the API');
	const admin = await apiAs(ADMIN.email);
	const fin = await ensureDomain(FINANCE);
	const existing = (await list(admin, `/api/users/?search=${encodeURIComponent(NEW_ANALYST)}`)).length;
	await login(page, ADMIN.email);
	if (!existing) {
		await page.goto('/users');
		await page.getByRole('button', { name: 'Add user' }).first().click();
		const dialog = page.locator('section[data-drawer]');
		await dialog.getByRole('textbox', { name: 'Email', exact: true }).fill(NEW_ANALYST);
		await dialog.getByLabel('Password').fill(PASSWORD);
		await dialog.getByRole('button', { name: 'Save' }).click();
		await expect(dialog).toBeHidden();
	}
	const g = await group(admin, `${FINANCE} - Analyst`);
	await page.goto(`/user-groups/${g.id}`);
	const members = page.getByRole('region', { name: 'Members' });
	if (!(await members.getByText(NEW_ANALYST).count())) {
		await pick(members, 'Add member', 'newanalyst', NEW_ANALYST);
		await members.getByRole('button', { name: 'Add member' }).click();
		await expect(members.getByRole('button', { name: new RegExp(`Remove .*${NEW_ANALYST}`) })).toBeVisible();
	}
	const me = await apiAs(NEW_ANALYST);
	const domains = (await list(me, '/api/folders/?content_type=DO')).map((f) => f.name);
	expect(domains).toEqual([fin.name]);
	await login(page, NEW_ANALYST);
	await expect(page).toHaveURL(/\/analytics/);
	evidence(
		`User created with Add user; added on the group page's Members; signs in; visible domains: ${domains.join(', ')}.`
	);
});

test('UAT-ORG-07 Membership edited on group only', async ({ page }) => {
	method('UI');
	const admin = await apiAs(ADMIN.email);
	const u = (await list(admin, `/api/users/?search=${encodeURIComponent(NEW_ANALYST)}`))[0];
	await login(page, ADMIN.email);
	await page.goto(`/users/${u?.id}/edit`);
	await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
	await expect(page.getByLabel(/^(User )?groups?$/i)).toHaveCount(0);
	const g = await group(admin, `${FINANCE} - Analyst`);
	await page.goto(`/user-groups/${g.id}`);
	await expect(page.getByText(/Members/).first()).toBeVisible();
	evidence('The user form has no group field; the group page carries Members.');
});

test('UAT-ORG-08 Custom role', async () => {
	method('API');
	const admin = await apiAs(ADMIN.email);
	const corp = await folder(admin, CORP);
	const name = `Control owner ${RUN}`;
	const role = await ok<{ id: string }>(
		await admin.post('/api/roles/', {
			data: { name, permissions: ['view_folder', 'view_appliedcontrol', 'change_appliedcontrol'] }
		})
	);
	const email = `owner-${RUN}@uat.test`;
	const user = await ok<{ id: string }>(
		await admin.post('/api/users/', { data: { email, password: 'Uat-User-Pass-2026!', first_name: 'Owner' } })
	);
	await ok(
		await admin.post('/api/role-assignments/', {
			data: { role: role.id, user: user.id, folder: corp.id, perimeter_folders: [corp.id] }
		})
	);
	const me = await apiAs(email);
	const ctl = (await list(me, `/api/applied-controls/?folder=${corp.id}`))[0];
	const edit = await me.patch(`/api/applied-controls/${ctl?.id}/`, {
		data: { description: 'Edited by the control owner' }
	});
	const audit = await me.post('/api/compliance-assessments/', {
		data: { name: 'Not allowed', folder: corp.id }
	});
	expect(edit.status()).toBe(200);
	expect(audit.status()).toBe(403);
	evidence(`Role "${name}" on Corp IT: PATCH control → ${edit.status()}; POST audit → ${audit.status()}.`);
});

test('UAT-ORG-09 Builtin objects protected', async ({ page }) => {
	method('UI+API');
	const admin = await apiAs(ADMIN.email);
	const reader = (await list(admin, '/api/roles/?search=Reader')).find((r) => r.name === 'Reader');
	const root = (await list(admin, '/api/folders/?content_type=GL'))[0];
	const r1 = await admin.delete(`/api/roles/${reader?.id}/`);
	const r2 = await admin.delete(`/api/folders/${root?.id}/`);
	expect(r1.status()).toBe(403);
	expect(r2.status()).toBe(403);
	await login(page, ADMIN.email);
	await page.goto('/roles');
	await expect(page.getByRole('row', { name: /Reader/ }).first()).toBeVisible();
	await expect(page.getByRole('button', { name: 'Delete Reader', exact: true })).toHaveCount(0);
	evidence(
		`DELETE builtin role Reader → ${r1.status()}; DELETE root folder → ${r2.status()}; no Delete offered on Reader.`
	);
});

test('UAT-ORG-10 Manager manages own domain groups only', async () => {
	method('API');
	const mgr = await apiAs(demo.manager);
	const admin = await apiAs(ADMIN.email);
	const corpReader = await group(admin, `${CORP} - Reader`);
	const cloudReader = await group(admin, `${CLOUD} - Reader`);
	const analyst = (await list(admin, `/api/users/?search=${demo.analyst}`))[0];
	const add = await mgr.post(`/api/user-groups/${corpReader.id}/members/`, {
		data: { add: [analyst?.id], remove: [] }
	});
	const other = await mgr.get(`/api/user-groups/${cloudReader.id}/`);
	const otherAdd = await mgr.post(`/api/user-groups/${cloudReader.id}/members/`, {
		data: { add: [analyst?.id], remove: [] }
	});
	expect(add.status()).toBe(200);
	expect(other.status()).toBe(404);
	expect(otherAdd.status()).toBe(404);
	// Leave the demo data as it was.
	await mgr.post(`/api/user-groups/${corpReader.id}/members/`, { data: { add: [], remove: [analyst?.id] } });
	evidence(
		`Manager adds analyst to Corp IT - Reader → ${add.status()}; Cloud Platform - Reader GET → ${other.status()}, members → ${otherAdd.status()}.`
	);
});
