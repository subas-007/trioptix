/**
 * R2-5 (docs/13 exit gate): updating a loaded library keeps every audit result, and the preview
 * shows what the update does; an audit infers results from another one, marked as inferred.
 */
import { expect, test, type Page } from '@playwright/test';
import { adminApi } from './helpers.ts';
import { world } from './world.ts';

function library(run: string, version: number, keys: string[]) {
	const id = `up-${run.toLowerCase().replace(/[^a-z0-9]/g, '')}`;
	return {
		urn: `urn:e2e:risk:library:${id}`,
		locale: 'en',
		ref_id: id.toUpperCase(),
		name: `Update check ${run}`,
		version,
		copyright: 'CC0',
		provider: 'E2E',
		objects: {
			framework: {
				urn: `urn:e2e:risk:framework:${id}`,
				name: `Update check ${run}`,
				requirement_nodes: [
					{ urn: `urn:e2e:risk:req_node:${id}:s`, assessable: false, ref_id: 'S', name: 'Section' },
					...keys.map((k) => ({
						urn: `urn:e2e:risk:req_node:${id}:${k}`,
						parent_urn: `urn:e2e:risk:req_node:${id}:s`,
						assessable: true,
						ref_id: k.toUpperCase(),
						name: `Requirement ${k}`
					}))
				]
			}
		}
	};
}

async function adminLogin(page: Page) {
	await page.context().clearCookies();
	await page.goto('/login');
	await page.getByLabel('Email').fill(process.env.E2E_ADMIN_EMAIL ?? '');
	await page.getByLabel('Password').fill(process.env.E2E_ADMIN_PASSWORD ?? '');
	await page.getByRole('button', { name: 'Sign in' }).click();
	await page.waitForURL((url) => !url.pathname.startsWith('/login'));
}

test('a library update keeps results; another audit infers them', async ({ page }) => {
	const w = world();
	const api = await adminApi();
	const upload = async (doc: object) => {
		const res = await api.post('/api/stored-libraries/upload/', {
			multipart: {
				file: { name: 'lib.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(doc)) }
			}
		});
		expect(res.status(), await res.text()).toBe(201);
		return (await res.json()) as { id: string };
	};
	const v1 = await upload(library(w.run, 1, ['r1', 'r2', 'r3']));
	expect((await api.post(`/api/stored-libraries/${v1.id}/import/`)).status()).toBe(201);
	const framework = (
		(await (
			await api.get(`/api/frameworks/?search=${encodeURIComponent(`Update check ${w.run}`)}`)
		).json()) as {
			results: { id: string }[];
		}
	).results[0]!;
	const makeAudit = async (name: string) => {
		const res = await api.post('/api/compliance-assessments/', {
			data: { name, perimeter: w.perimeter.id, framework: framework.id }
		});
		expect(res.status(), await res.text()).toBe(201);
		return (await res.json()) as { id: string };
	};
	const source = await makeAudit(`Update source ${w.run}`);
	const rows = (
		(await (
			await api.get(
				`/api/requirement-assessments/?compliance_assessment=${source.id}&ordering=requirement__order_id`
			)
		).json()) as { results: { id: string; ref_id: string }[] }
	).results;
	for (const [ref, result] of [
		['R1', 'compliant'],
		['R3', 'non_compliant']
	]) {
		const ra = rows.find((r) => r.ref_id === ref)!;
		const res = await api.patch(`/api/requirement-assessments/${ra.id}/`, {
			data: { result, observation: 'Checked' }
		});
		expect(res.status(), await res.text()).toBe(200);
	}
	// Version 2 drops R2 and adds R4.
	await upload(library(w.run, 2, ['r1', 'r3', 'r4']));
	const target = await makeAudit(`Update target ${w.run}`);
	await api.dispose();

	await adminLogin(page);
	await page.goto('/libraries');
	await page.getByRole('button', { name: `Update Update check ${w.run}` }).click();
	const dialog = page.getByRole('dialog');
	await expect(dialog.getByRole('heading', { name: /from version 1 to 2/ })).toBeVisible();
	await expect(dialog.getByText('Added')).toBeVisible();
	await expect(dialog.getByText('R4 Requirement r4')).toBeVisible();
	await expect(dialog.getByRole('row', { name: new RegExp(`Update source ${w.run}`) })).toContainText('1');
	await dialog.getByRole('button', { name: 'Update', exact: true }).click();
	await expect(page.getByText(`Update check ${w.run} updated.`)).toBeVisible();

	// The results are kept; the removed requirement is gone from the audit, the new one is there.
	await page.goto(`/compliance-assessments/${source.id}`);
	await expect(page.getByLabel('Result for R1 Requirement r1')).toHaveValue('compliant');
	await expect(page.getByLabel('Result for R3 Requirement r3')).toHaveValue('non_compliant');
	await expect(page.getByLabel('Result for R4 Requirement r4')).toHaveValue('not_assessed');
	await expect(page.getByText('R2 Requirement r2')).toHaveCount(0);

	// Another audit takes the results, previewed first and marked as inferred.
	await page.goto(`/compliance-assessments/${target.id}`);
	await page.getByRole('button', { name: 'Infer results' }).click();
	await dialog.getByLabel('Take results from').selectOption(source.id);
	await dialog.getByRole('button', { name: 'Preview' }).click();
	await expect(dialog.getByText('2 requirements would be filled')).toBeVisible();
	await dialog.getByRole('button', { name: 'Fill 2 requirements' }).click();
	await expect(page.getByText('2 results inferred.')).toBeVisible();
	await expect(page.getByLabel('Result for R1 Requirement r1')).toHaveValue('compliant');
	await expect(page.getByRole('row', { name: /R1 Requirement r1/ })).toContainText('Inferred');
});
