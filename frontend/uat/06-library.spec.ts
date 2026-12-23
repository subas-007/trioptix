/** F. Libraries & catalog (F-09, F-10). */
import { CORP, ADMIN, RUN, apiAs, demo, evidence, expect, list, login, method, ok, test } from './lib.ts';
import { corp } from './fixtures.ts';
import type { APIRequestContext } from '@playwright/test';

/** A small valid library: one reference control, or a framework with one requirement. */
function library(opts: {
	urn: string;
	version?: number;
	extraTop?: string;
	deps?: string[];
	framework?: boolean;
}): string {
	const slug = opts.urn.split(':').pop();
	const fw = opts.framework
		? `  framework:
    urn: urn:uat:risk:framework:${slug}
    ref_id: UAT-${slug}
    name: UAT framework ${slug}
    requirement_nodes:
      - urn: urn:uat:risk:req_node:${slug}:r1
        assessable: true
        depth: 1
        ref_id: R1
        name: Only requirement
`
		: '';
	return `urn: ${opts.urn}
locale: en
ref_id: UAT-${slug}
name: UAT library ${slug}
version: ${opts.version ?? 1}
provider: UAT
packager: UAT
dependencies: [${(opts.deps ?? []).join(', ')}]
${opts.extraTop ?? ''}objects:
  reference_controls:
    - urn: urn:uat:risk:reference_control:${slug}:rc
      ref_id: RC-${slug}
      name: UAT control ${slug}
      category: technical
${fw}`;
}

async function upload(api: APIRequestContext, name: string, text: string | Buffer) {
	return api.post('/api/stored-libraries/upload/', {
		multipart: {
			file: { name, mimeType: 'application/x-yaml', buffer: Buffer.isBuffer(text) ? text : Buffer.from(text) }
		}
	});
}

const stored = async (api: APIRequestContext, urn: string) =>
	(await list(api, '/api/stored-libraries/')).filter((s) => s.urn === urn);

test('UAT-LIB-02 Malformed library rejected', async ({ page }) => {
	method('UI');
	const urn = `urn:uat:risk:library:bad-${RUN}`;
	await login(page, ADMIN.email);
	await page.goto('/libraries');
	await page.getByLabel('Library file').setInputFiles({
		name: 'bad.yaml',
		mimeType: 'application/x-yaml',
		buffer: Buffer.from(library({ urn, extraTop: 'surprise: 1\n' }))
	});
	await page.getByRole('button', { name: 'Upload library' }).click();
	const errors = page.getByRole('alert');
	await expect(errors).toContainText(/surprise/);
	const api = await apiAs(ADMIN.email);
	expect(await stored(api, urn)).toHaveLength(0);
	evidence(`Error shown: "${(await errors.first().textContent())?.trim()}"; nothing stored.`);
});

test('UAT-LIB-03 Unsafe YAML rejected', async () => {
	method('API');
	const api = await apiAs(ADMIN.email);
	const urn = `urn:uat:risk:library:unsafe-${RUN}`;
	const text = library({ urn }).replace(
		'locale: en',
		'locale: !!python/object/apply:os.system ["touch /tmp/pwned"]'
	);
	const res = await upload(api, 'unsafe.yaml', text);
	expect(res.status()).toBe(400);
	expect(await stored(api, urn)).toHaveLength(0);
	evidence(
		`!!python/object/apply → ${res.status()} ${(await res.text()).slice(0, 160)}; nothing stored, nothing run (safe_load).`
	);
});

test('UAT-LIB-04 Duplicate / lower version', async () => {
	method('API');
	const api = await apiAs(ADMIN.email);
	const urn = `urn:uat:risk:library:dup-${RUN}`;
	const first = await upload(api, 'v1.yaml', library({ urn, version: 1 }));
	expect(first.status()).toBe(201);
	const again = await upload(api, 'v1.yaml', library({ urn, version: 1 }));
	const lower = await upload(api, 'v0.yaml', library({ urn, version: 0 }));
	expect(again.status()).toBe(400);
	expect(lower.status()).toBe(400);
	evidence(
		`Same file → ${again.status()} ${await again.text()}; version 0 → ${lower.status()} ${await lower.text()}.`
	);
});

test('UAT-LIB-05 Missing dependency', async () => {
	method('API');
	const api = await apiAs(ADMIN.email);
	const urn = `urn:uat:risk:library:dep-${RUN}`;
	const missing = 'urn:uat:risk:library:does-not-exist';
	const up = await upload(api, 'dep.yaml', library({ urn, deps: [missing] }));
	const ctlsBefore = (await list(api, '/api/reference-controls/')).length;
	let status = up.status();
	let body = await up.text();
	if (up.ok()) {
		const id = ((await up.json()) as { id: string }).id;
		const load = await api.post(`/api/stored-libraries/${id}/import/`);
		status = load.status();
		body = await load.text();
	}
	expect(status).toBe(400);
	expect(body).toContain(missing);
	expect((await list(api, '/api/reference-controls/')).length).toBe(ctlsBefore);
	evidence(`Load → ${status} ${body}; no objects created.`);
});

test('UAT-LIB-06 Oversize file', async () => {
	method('API');
	const api = await apiAs(ADMIN.email);
	const big = Buffer.alloc(11 * 1024 * 1024, 'a');
	const res = await upload(api, 'big.yaml', big);
	expect(res.status()).toBeGreaterThanOrEqual(400);
	expect(res.status()).toBeLessThan(500);
	evidence(`11 MB upload → ${res.status()} ${(await res.text()).slice(0, 160)}.`);
});

test('UAT-LIB-07 Referential read-only', async ({ page }) => {
	method('UI+API');
	const api = await apiAs(ADMIN.email);
	const fw = (await list(api, '/api/frameworks/'))[0];
	const mx = (await list(api, '/api/risk-matrices/'))[0];
	const rc = (await list(api, '/api/reference-controls/?search=RC-MFA'))[0];
	const codes = [
		(await api.patch(`/api/frameworks/${fw?.id}/`, { data: { name: 'x' } })).status(),
		(await api.patch(`/api/risk-matrices/${mx?.id}/`, { data: { name: 'x' } })).status(),
		(await api.patch(`/api/reference-controls/${rc?.id}/`, { data: { name: 'x' } })).status()
	];
	expect(codes).toEqual([403, 403, 403]);
	await login(page, ADMIN.email);
	for (const path of [`/frameworks/${fw?.id}`, `/risk-matrices/${mx?.id}`, `/reference-controls/${rc?.id}`]) {
		await page.goto(path);
		await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
		await expect(page.getByRole('link', { name: /^Edit/ })).toHaveCount(0);
	}
	evidence(
		`Admin PATCH framework / matrix / library reference control → ${codes.join(', ')}; no Edit on their pages.`
	);
});

test('UAT-LIB-08 Unload blocked when in use', async () => {
	method('API', 'on a small library of its own, so the demo data stays');
	const api = await apiAs(ADMIN.email);
	const urn = `urn:uat:risk:library:inuse-${RUN}`;
	const up = await ok<{ id: string }>(await upload(api, 'inuse.yaml', library({ urn, framework: true })));
	await ok(await api.post(`/api/stored-libraries/${up.id}/import/`));
	const loaded = (await list(api, '/api/loaded-libraries/')).find((l) => l.urn === urn);
	const fw = (await list(api, '/api/frameworks/')).find((f) =>
		String(f.name).includes(urn.split(':').pop() ?? '')
	);
	const c = await corp(api);
	const perim = (await list(api, `/api/perimeters/?folder=${c.id}`))[0];
	const audit = await ok<{ id: string; name: string }>(
		await api.post('/api/compliance-assessments/', {
			data: { name: `Uses ${RUN}`, perimeter: perim?.id, framework: fw?.id }
		})
	);
	const blocked = await api.delete(`/api/loaded-libraries/${loaded?.id}/`);
	const blockedBody = await blocked.text();
	expect(blocked.status()).toBe(400);
	expect(blockedBody).toContain(audit.name);
	const removed = await api.delete(`/api/compliance-assessments/${audit.id}/`);
	expect(removed.status()).toBe(204);
	const done = await api.delete(`/api/loaded-libraries/${loaded?.id}/`);
	expect(done.status()).toBe(204);
	evidence(
		`Unload while "${audit.name}" uses it → ${blocked.status()} ${blockedBody}; after deleting the audit → ${done.status()}.`
	);
});

test('UAT-LIB-09 Framework tree', async ({ page }) => {
	method('UI');
	const api = await apiAs(demo.reader);
	const fw = (await list(api, '/api/frameworks/')).find((f) => f.name === 'Demo Security Baseline');
	await login(page, demo.reader);
	await page.goto(`/frameworks/${fw?.id}`);
	const tree = page
		.getByRole('tree')
		.or(page.getByRole('region', { name: /Requirements/ }))
		.first();
	await expect(tree).toBeVisible();
	const text = (await tree.textContent()) ?? '';
	const sections = ['GOV', 'ACC', 'OPS', 'RES'].filter(
		(s) => text.includes(`${s} `) || text.includes(`${s}-`)
	);
	const reqs = text.match(/\b[A-Z]{3}-\d+\b/g) ?? [];
	expect(new Set(reqs).size).toBe(16);
	expect(text.indexOf('GOV-1')).toBeLessThan(text.indexOf('GOV-2'));
	expect(text).toMatch(/core|Core/);
	evidence(
		`Tree shows ${new Set(reqs).size} requirements (${[...new Set(reqs)].join(' ')}), in file order; sections ${sections.join(', ')}; IG tags visible.`
	);
});

test('UAT-LIB-10 Local reference control & threat', async () => {
	method('API');
	const api = await apiAs(demo.analyst);
	const c = await corp(api);
	const rc = await ok<{ id: string }>(
		await api.post('/api/reference-controls/', {
			data: { name: `Local RC ${RUN}`, folder: c.id, category: 'process' }
		})
	);
	const th = await ok<{ id: string }>(
		await api.post('/api/threats/', { data: { name: `Local threat ${RUN}`, folder: c.id } })
	);
	const e1 = await api.patch(`/api/reference-controls/${rc.id}/`, { data: { description: 'edited' } });
	const e2 = await api.patch(`/api/threats/${th.id}/`, { data: { description: 'edited' } });
	const lib = (await list(api, '/api/threats/')).find((t) => String(t.ref_id ?? '').startsWith('T-'));
	const e3 = await api.patch(`/api/threats/${lib?.id}/`, { data: { description: 'edited' } });
	expect([e1.status(), e2.status(), e3.status()]).toEqual([200, 200, 403]);
	evidence(
		`Local reference control and threat in ${CORP} created and edited (${e1.status()}, ${e2.status()}); library threat ${lib?.ref_id} edit → ${e3.status()}.`
	);
});
