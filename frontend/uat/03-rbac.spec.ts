/** C. Scoped access (F-05). */
import { FINANCE, NEW_ANALYST, folder, ra } from './fixtures.ts';
import {
	ADMIN,
	CLOUD,
	CORP,
	RUN,
	apiAs,
	demo,
	evidence,
	expect,
	feApi,
	list,
	login,
	method,
	ok,
	test
} from './lib.ts';

test('UAT-RBAC-01 Domain isolation in UI & API', async ({ page }) => {
	method('UI+API');
	await login(page, demo.reader);
	for (const path of ['perimeters', 'applied-controls', 'compliance-assessments']) {
		const res = await feApi(page, `/${path}/?limit=500`);
		const body = (await res.json()) as { count: number; results: { folder: { str: string } }[] };
		expect(body.results.every((r) => r.folder.str === CLOUD)).toBe(true);
		await page.goto(`/${path}`);
		await expect(page.getByRole('table')).toBeVisible();
		const rows = await page.getByRole('table').locator('tbody tr').count();
		expect(rows).toBe(Math.min(body.count, 25));
		await expect(page.getByRole('table')).not.toContainText(CORP);
		evidence(
			`${path}: API count ${body.count}, all ${CLOUD}; the list shows ${rows} rows, none from ${CORP}.`
		);
	}
});

test('UAT-RBAC-02 Out-of-scope URL = 404', async ({ page }) => {
	method('UI');
	const admin = await apiAs(ADMIN.email);
	const corp = await folder(admin, CORP);
	const ctl = (await list(admin, `/api/applied-controls/?folder=${corp.id}`))[0];
	await login(page, demo.reader);
	const res = await page.goto(`/applied-controls/${ctl?.id}`);
	expect(res?.status()).toBe(404);
	await expect(page.getByRole('heading', { level: 1 })).toContainText(/not found/i);
	await expect(page.getByText(/forbidden|permission/i)).toHaveCount(0);
	evidence(
		`Reader opens a Corp IT control: HTTP ${res?.status()}, "${(await page.getByRole('heading', { level: 1 }).textContent())?.trim()}".`
	);
});

test('UAT-RBAC-03 No edit buttons for reader', async ({ page }) => {
	method('UI');
	await login(page, demo.reader);
	const res = await feApi(page, '/applied-controls/?limit=1');
	const ctl = ((await res.json()) as { results: { id: string; name: string }[] }).results[0];
	await page.goto(`/applied-controls/${ctl?.id}`);
	await expect(page.getByRole('heading', { level: 1, name: ctl?.name })).toBeVisible();
	await expect(page.getByRole('link', { name: /^Edit/ })).toHaveCount(0);
	await expect(page.getByRole('button', { name: /^(Edit|Delete)/ })).toHaveCount(0);
	evidence(`"${ctl?.name}" (Cloud Platform) shows no Edit or Delete.`);
});

test('UAT-RBAC-04 Direct PATCH blocked', async ({ page }) => {
	method('UI', 'dev-tools fetch through /fe-api with the reader session');
	await login(page, demo.reader);
	const ctl = (
		(await (await feApi(page, '/applied-controls/?limit=1')).json()) as { results: { id: string }[] }
	).results[0];
	const status = await page.evaluate(async (id) => {
		const r = await fetch(`/fe-api/applied-controls/${id}/`, {
			method: 'PATCH',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ name: 'Hacked' })
		});
		return r.status;
	}, ctl?.id);
	expect(status).toBe(403);
	evidence(`fetch PATCH from the page → ${status}.`);
});

test('UAT-RBAC-05 Cannot create in other folder', async () => {
	method('API');
	const admin = await apiAs(ADMIN.email);
	const corp = await folder(admin, CORP);
	const me = await apiAs(NEW_ANALYST);
	const res = await me.post('/api/applied-controls/', { data: { name: `Sneaky ${RUN}`, folder: corp.id } });
	expect(res.status()).toBe(403);
	const body = await res.text();
	expect(body).toContain('You do not have permission to create this object in this folder.');
	evidence(`Finance-only analyst POSTs a control into Corp IT → ${res.status()} ${body}`);
});

test('UAT-RBAC-06 Cannot link unseen objects', async () => {
	method('API');
	const admin = await apiAs(ADMIN.email);
	const fin = await folder(admin, FINANCE);
	const corp = await folder(admin, CORP);
	const fw = (await list(admin, '/api/frameworks/'))[0];
	let perim = (await list(admin, `/api/perimeters/?folder=${fin.id}`))[0];
	if (!perim)
		perim = await ok(
			await admin.post('/api/perimeters/', { data: { name: 'Finance office', folder: fin.id } })
		);
	const audit = await ok<{ id: string }>(
		await admin.post('/api/compliance-assessments/', {
			data: { name: `Finance audit ${RUN}`, folder: fin.id, perimeter: perim.id, framework: fw?.id }
		})
	);
	const gov1 = await ra(admin, audit.id, 'GOV-1');
	const corpCtl = (await list(admin, `/api/applied-controls/?folder=${corp.id}`))[0];
	const me = await apiAs(NEW_ANALYST);
	const res = await me.patch(`/api/requirement-assessments/${gov1.id}/`, {
		data: { applied_controls: [corpCtl?.id] }
	});
	expect(res.status()).toBe(400);
	const body = await res.text();
	expect(body).toContain('Object not found or not accessible.');
	evidence(`PATCH a Finance requirement linking a Corp IT control → ${res.status()} ${body}`);
});

test('UAT-RBAC-07 Global catalog readable by all', async ({ page }) => {
	method('UI');
	await login(page, demo.reader);
	for (const path of ['frameworks', 'reference-controls']) {
		await page.goto(`/${path}`);
		await expect(page.getByRole('table').locator('tbody tr').first()).toBeVisible();
		await expect(page.getByRole('button', { name: /^Add/ })).toHaveCount(0);
		await expect(page.getByRole('link', { name: /^Edit/ })).toHaveCount(0);
	}
	evidence('Reader sees Frameworks and Reference controls, with no Add or Edit.');
});

test('UAT-RBAC-08 Cross-origin write rejected', async ({ page }) => {
	method('UI', 'a write through /fe-api with the session cookie and a foreign Origin');
	await login(page, demo.analyst);
	const res = await feApi(page, '/applied-controls/', {
		method: 'POST',
		data: { name: 'From elsewhere' },
		origin: 'https://evil.example'
	});
	expect(res.status()).toBe(403);
	const same = await feApi(page, '/applied-controls/?limit=1');
	expect(same.status()).toBe(200);
	evidence(`POST with Origin https://evil.example → ${res.status()}; same-origin GET → ${same.status()}.`);
});
