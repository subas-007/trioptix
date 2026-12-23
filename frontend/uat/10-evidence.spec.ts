/** J. Evidence (F-16). */
import type { APIRequestContext } from '@playwright/test';
import { corp } from './fixtures.ts';
import { RUN, apiAs, demo, evidence, expect, feApi, list, login, method, ok, test } from './lib.ts';

test.describe.configure({ mode: 'serial' });

const PDF = (text: string) => Buffer.from(`%PDF-1.4\n% ${text}\n1 0 obj <<>> endobj\ntrailer <<>>\n%%EOF\n`);
let evId = '';
let v1 = '';

async function newEvidence(api: APIRequestContext, name: string) {
	const c = await corp(api);
	return ok<{ id: string }>(await api.post('/api/evidences/', { data: { name, folder: c.id } }));
}

function revision(
	api: APIRequestContext,
	evidenceId: string,
	file?: { name: string; mimeType: string; buffer: Buffer },
	link?: string
) {
	const multipart: Record<string, string | { name: string; mimeType: string; buffer: Buffer }> = {
		evidence: evidenceId
	};
	if (file) multipart.attachment = file;
	if (link !== undefined) multipart.link = link;
	return api.post('/api/evidence-revisions/', { multipart });
}

test('UAT-EVD-01 Upload PDF evidence', async ({ page }) => {
	method('UI+API');
	const api = await apiAs(demo.analyst);
	evId = (await newEvidence(api, `Signed policy ${RUN}`)).id; // ASG-06 already made "Policy …"
	await login(page, demo.analyst);
	await page.goto(`/evidences/${evId}`);
	await page
		.getByLabel('File')
		.setInputFiles({ name: 'policy.pdf', mimeType: 'application/pdf', buffer: PDF('v1') });
	await page.getByRole('button', { name: 'Upload' }).click();
	await expect(page.getByText('Evidence uploaded.')).toBeVisible();
	const table = page.getByRole('region', { name: 'Revisions' }).getByRole('table');
	await expect(table.getByRole('row').filter({ hasText: 'policy.pdf' })).toHaveCount(1);
	const rev = (await list(api, `/api/evidence-revisions/?evidence=${evId}`))[0]!;
	v1 = String(rev.id);
	expect(rev.version).toBe(1);
	expect(rev.content_type).toBe('application/pdf');
	expect(String(rev.hash)).toMatch(/^[0-9a-f]{64}$/);
	evidence(
		`v${rev.version}: ${rev.filename}, ${rev.size} bytes, ${rev.content_type}, sha256 ${String(rev.hash).slice(0, 16)}…; listed under Revisions.`
	);
});

test('UAT-EVD-02 New revision', async () => {
	method('API');
	const api = await apiAs(demo.analyst);
	const second = await ok<{ version: number; hash: string }>(
		await revision(api, evId, { name: 'policy-2.pdf', mimeType: 'application/pdf', buffer: PDF('v2') })
	);
	expect(second.version).toBe(2);
	const first = await ok<{ version: number; hash: string; filename: string }>(
		await api.get(`/api/evidence-revisions/${v1}/`)
	);
	const dl = await api.get(`/api/evidence-revisions/${v1}/attachment/`);
	expect(dl.status()).toBe(200);
	expect((await dl.body()).toString()).toContain('v1');
	const edit = await api.patch(`/api/evidence-revisions/${v1}/`, { data: { observation: 'changed' } });
	evidence(
		`v2 created (hash ${second.hash.slice(0, 12)}…); v1 still ${first.filename}, hash ${first.hash.slice(0, 12)}…, downloads 200 with the v1 content; editing v1 → ${edit.status()}.`
	);
});

test('UAT-EVD-03 Disguised HTML rejected', async () => {
	method('API');
	const api = await apiAs(demo.analyst);
	const res = await revision(api, evId, {
		name: 'report.pdf',
		mimeType: 'application/pdf',
		buffer: Buffer.from('<!DOCTYPE html><html><script>alert(1)</script></html>')
	});
	expect(res.status()).toBe(400);
	evidence(`HTML named report.pdf → ${res.status()} ${await res.text()}`);
});

test('UAT-EVD-04 SVG / exe / oversize rejected', async () => {
	method('API');
	const api = await apiAs(demo.analyst);
	const svg = await revision(api, evId, {
		name: 'logo.svg',
		mimeType: 'image/svg+xml',
		buffer: Buffer.from('<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>')
	});
	const exe = await revision(api, evId, {
		name: 'tool.pdf',
		mimeType: 'application/pdf',
		buffer: Buffer.concat([Buffer.from('MZ'), Buffer.alloc(1024, 0x90)])
	});
	const big = await revision(api, evId, {
		name: 'big.pdf',
		mimeType: 'application/pdf',
		buffer: Buffer.concat([PDF('big'), Buffer.alloc(26 * 1024 * 1024, 0x20)])
	});
	const out = [];
	for (const [what, r] of [
		['SVG', svg],
		['executable', exe],
		['26 MB', big]
	] as const) {
		expect([400, 413]).toContain(r.status());
		out.push(`${what} → ${r.status()} ${(await r.text()).slice(0, 140)}`);
	}
	evidence(out.join(' | '));
});

test('UAT-EVD-05 Link-only evidence', async () => {
	method('API');
	const api = await apiAs(demo.analyst);
	const good = await revision(api, evId, undefined, 'https://intranet.example/policy');
	const bad = await revision(api, evId, undefined, 'javascript:alert(1)');
	const none = await revision(api, evId);
	expect(good.status()).toBe(201);
	expect(bad.status()).toBe(400);
	expect(none.status()).toBe(400);
	evidence(
		`https link → ${good.status()}; javascript: → ${bad.status()} ${await bad.text()}; neither → ${none.status()} ${await none.text()}.`
	);
});

test('UAT-EVD-06 Download headers', async () => {
	method('API');
	const api = await apiAs(demo.analyst);
	const rev = await ok<{ id: string; filename: string }>(
		await revision(api, evId, {
			name: '../../Q1 report <final>.pdf',
			mimeType: 'application/pdf',
			buffer: PDF('headers')
		})
	);
	const res = await api.get(`/api/evidence-revisions/${rev.id}/attachment/`);
	const h = res.headers();
	expect(h['content-disposition']).toMatch(/^attachment;/);
	expect(h['x-content-type-options']).toBe('nosniff');
	expect(h['content-security-policy'] ?? '').toContain('sandbox');
	expect(rev.filename).not.toContain('/');
	evidence(
		`Stored filename "${rev.filename}". Content-Disposition: ${h['content-disposition']}; X-Content-Type-Options: ${h['x-content-type-options']}; CSP: ${h['content-security-policy']}; Content-Type: ${h['content-type']}.`
	);
});

test('UAT-EVD-07 No download without permission', async ({ page }) => {
	method('UI(BFF)+API');
	await login(page, demo.reader);
	const res = await feApi(page, `/evidence-revisions/${v1}/attachment/`);
	expect(res.status()).toBe(404);
	const media = await page.request.get(`/media/`);
	const guess = await page.request.get(`/media/evidence/policy.pdf`);
	expect(guess.status()).not.toBe(200);
	evidence(
		`Reader (Cloud) GET /fe-api/evidence-revisions/<Corp v1>/attachment/ → ${res.status()}. /media/ → ${media.status()}, /media/evidence/policy.pdf → ${guess.status()}: files are not served from a public path.`
	);
});

test('UAT-EVD-08 Expired evidence', async ({ page }) => {
	method('UI');
	const api = await apiAs(demo.analyst);
	const expired = await list(api, '/api/evidences/?expired=true');
	await login(page, demo.analyst);
	await page.goto('/evidences?expired=true');
	const rows = page.getByRole('table').getByRole('row').filter({ hasText: 'Expired' });
	await expect(rows).toHaveCount(expired.length);
	expect(expired.length).toBe(2);
	evidence(`Filter expired: ${expired.map((e) => e.name).join(', ')} — both shown as Expired.`);
});
