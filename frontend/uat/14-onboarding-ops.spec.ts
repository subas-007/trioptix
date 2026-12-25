/** N. Onboarding & demo (F-22, ONB-02/03; ONB-01 is in 00-fresh) and O. Operations & security (F-23). */
import {
	ADMIN,
	BASE,
	COMPOSE,
	RUN,
	apiAs,
	anon,
	demo,
	evidence,
	expect,
	forget,
	list,
	login,
	method,
	ok,
	sh,
	test
} from './lib.ts';

test.describe.configure({ mode: 'serial' });

const OPS = `Ops ${RUN}`;
let opsDomain = '';

function seedCounts(output: string): string {
	return output.match(/Demo data loaded: (.*)/)?.[1]?.trim() ?? output.trim();
}

test.beforeAll(async () => {
	const admin = await apiAs(ADMIN.email);
	const d = await ok<{ id: string }>(await admin.post('/api/folders/', { data: { name: OPS } }));
	opsDomain = d.id;
});

test('UAT-ONB-02 Seed idempotent', async () => {
	method('shell+API', '`make seed` = seed_demo --reset, run twice');
	const admin = await apiAs(ADMIN.email);
	const control = await ok<{ id: string }>(
		await admin.post('/api/applied-controls/', { data: { folder: opsDomain, name: `Not demo ${RUN}` } })
	);
	const first = seedCounts(sh(`${COMPOSE} exec -T backend python manage.py seed_demo --reset`));
	const second = seedCounts(sh(`${COMPOSE} exec -T backend python manage.py seed_demo --reset`));
	for (const u of Object.values(demo)) forget(u);
	expect(second).toBe(first);
	const kept = await admin.get(`/api/applied-controls/${control.id}/`);
	expect(kept.status()).toBe(200);
	const plain = sh(`${COMPOSE} exec -T backend python manage.py seed_demo`);
	evidence(
		`Run 1: ${first}. Run 2: ${second}. "Not demo ${RUN}" in ${OPS} still there (${kept.status()}). Without --reset: "${plain.trim()}"`
	);
});

test('UAT-ONB-03 Demo disabled', async ({ page }) => {
	method('UI+API+shell', 'backend restarted with uat/demo-off.yml (DEMO_DATA_ENABLED=False), then restored');
	test.setTimeout(240_000);
	const off = `${COMPOSE} -f uat/demo-off.yml`;
	sh(`${off} up -d --wait backend`);
	try {
		forget(ADMIN.email);
		await login(page, ADMIN.email);
		await page.goto('/first-run?step=3');
		await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
		await expect(page.getByRole('button', { name: 'Load demo data' })).toHaveCount(0);
		const text = (await page.getByRole('main').textContent())?.replace(/\s+/g, ' ').trim();
		const res = await (await apiAs(ADMIN.email)).post('/api/settings/demo-data/');
		expect(res.status()).toBe(403);
		evidence(
			`Demo step without a Load button ("${text?.slice(0, 160)}"); POST /api/settings/demo-data/ → ${res.status()} ${await res.text()}`
		);
	} finally {
		sh(`${COMPOSE} up -d --wait backend`);
		forget(ADMIN.email);
	}
});

test('UAT-OPS-01 15-minute setup', async () => {
	method('manual', 'needs a clean machine; timed by a person following README only');
	test.skip(true, 'Manual: run on a clean machine with Docker and record the time.');
});

test('UAT-OPS-02 Security headers', async () => {
	method('API');
	const out: string[] = [];
	for (const path of ['/', '/login', '/api/health/']) {
		const res = await anon().then((c) => c.get(path, { maxRedirects: 0 }));
		const h = res.headers();
		expect(h['strict-transport-security'] ?? '').toContain('max-age=');
		expect(h['x-content-type-options']).toBe('nosniff');
		expect(h['referrer-policy']).toBe('same-origin');
		expect(h['x-frame-options']).toBe('DENY');
		const csp = h['content-security-policy'] ?? '';
		expect(csp).not.toBe('');
		if (path.startsWith('/api/')) {
			// The API serves no page: nothing at all may load.
			expect(csp).toContain("default-src 'none'");
		} else {
			// P3-3: no inline script runs unless SvelteKit put its nonce on it.
			const scriptSrc = csp.split(';').find((d) => d.trim().startsWith('script-src')) ?? '';
			expect(scriptSrc).toContain("'self'");
			expect(scriptSrc).not.toContain('unsafe-inline');
			expect(csp).toContain("object-src 'none'");
			if (path === '/login') expect(scriptSrc).toMatch(/'nonce-[^']+'/);
		}
		out.push(
			`${path} (${res.status()}): HSTS "${h['strict-transport-security']}", nosniff, Referrer-Policy ${h['referrer-policy']}, X-Frame-Options ${h['x-frame-options']}, CSP "${h['content-security-policy']?.slice(0, 80)}…"`
		);
	}
	evidence(out.join(' | '));
});

test('UAT-OPS-03 Persistence', async ({ page }) => {
	method('UI+API+shell', 'docker compose restart (every service)');
	test.setTimeout(300_000);
	const admin = await apiAs(ADMIN.email);
	const ev = await ok<{ id: string }>(
		await admin.post('/api/evidences/', { data: { folder: opsDomain, name: `Kept ${RUN}` } })
	);
	const body = Buffer.from(`%PDF-1.4\n% persistence ${RUN}\n%%EOF\n`);
	const rev = await ok<{ id: string }>(
		await admin.post('/api/evidence-revisions/', {
			multipart: {
				evidence: ev.id,
				attachment: { name: 'kept.pdf', mimeType: 'application/pdf', buffer: body }
			}
		})
	);
	sh(`${COMPOSE} restart`);
	sh(`${COMPOSE} up -d --wait`);
	forget(ADMIN.email);
	const again = await apiAs(ADMIN.email);
	const file = await again.get(`/api/evidence-revisions/${rev.id}/attachment/`);
	expect(file.status()).toBe(200);
	expect(Buffer.compare(await file.body(), body)).toBe(0);
	const controls = await list(again, `/api/applied-controls/?folder=${opsDomain}`);
	await login(page, ADMIN.email);
	await page.goto(`/evidences/${ev.id}`);
	await expect(page.getByRole('main')).toContainText('kept.pdf');
	evidence(
		`After restart: evidence "Kept ${RUN}" and its file (same ${body.length} bytes) are there; ${controls.length} control(s) in ${OPS}; the page shows kept.pdf.`
	);
});

test('UAT-OPS-04 Production config', async () => {
	method('shell+API');
	let failed = '';
	try {
		sh(
			`${COMPOSE} run --rm --no-deps -e DJANGO_SECRET_KEY= -e DJANGO_DEBUG=False backend python manage.py check`
		);
	} catch (e) {
		failed = String((e as { stderr?: Buffer; message?: string }).stderr ?? (e as Error).message);
	}
	expect(failed).toMatch(/SECRET_KEY/);
	const swagger = await (await anon()).get('/api/schema/swagger/');
	expect(swagger.status()).toBe(404);
	const line = failed
		.split('\n')
		.filter((l) => /SECRET_KEY/.test(l))
		.pop()
		?.trim();
	evidence(
		`Without DJANGO_SECRET_KEY: start refused — "${line}". ${BASE}/api/schema/swagger/ with DEBUG=False → ${swagger.status()}.`
	);
});
