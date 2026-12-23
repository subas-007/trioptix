/** Objects several areas rely on, created once and found again on a rerun. */
import type { APIRequestContext, Locator, Page } from '@playwright/test';
import { ADMIN, CORP, PASSWORD, apiAs, list, ok } from './lib.ts';

export type Ref = { id: string; name: string };

export async function folder(api: APIRequestContext, name: string): Promise<Ref> {
	const rows = await list(api, `/api/folders/?content_type=DO&search=${encodeURIComponent(name)}`);
	const row = rows.find((r) => r.name === name);
	if (!row) throw new Error(`no domain ${name}`);
	return { id: row.id, name };
}

export async function group(api: APIRequestContext, name: string): Promise<Ref> {
	const rows = await list(api, `/api/user-groups/?search=${encodeURIComponent(name)}`);
	const row = rows.find((r) => r.name === name);
	if (!row) throw new Error(`no group ${name}`);
	return { id: row.id, name };
}

/** A domain, created by the administrator if missing. */
export async function ensureDomain(name: string): Promise<Ref> {
	const admin = await apiAs(ADMIN.email);
	const rows = await list(admin, `/api/folders/?content_type=DO&search=${encodeURIComponent(name)}`);
	const row = rows.find((r) => r.name === name);
	if (row) return { id: row.id, name };
	const made = await ok<{ id: string }>(await admin.post('/api/folders/', { data: { name } }));
	return { id: made.id, name };
}

/** A user in the given group (by group name), created by the administrator if missing. */
export async function ensureUser(email: string, groupName: string): Promise<Ref> {
	const admin = await apiAs(ADMIN.email);
	const rows = await list(admin, `/api/users/?search=${encodeURIComponent(email)}`);
	let id = rows.find((r) => r.email === email)?.id;
	if (!id) {
		id = (
			await ok<{ id: string }>(
				await admin.post('/api/users/', { data: { email, password: PASSWORD, first_name: 'New' } })
			)
		).id;
	}
	const g = await group(admin, groupName);
	await ok(await admin.post(`/api/user-groups/${g.id}/members/`, { data: { add: [id], remove: [] } }));
	return { id, name: email };
}

/** The Finance domain and its Finance-only analyst (ORG-06, RBAC-05/06). */
export const FINANCE = 'Finance';
export const NEW_ANALYST = 'newanalyst@demo.local';
export async function financeAnalyst(): Promise<{ finance: Ref; user: Ref }> {
	const finance = await ensureDomain(FINANCE);
	const user = await ensureUser(NEW_ANALYST, `${FINANCE} - Analyst`);
	return { finance, user };
}

export async function corp(api: APIRequestContext): Promise<Ref> {
	return folder(api, CORP);
}

/** Pick `option` in the shared AutocompleteSelect labelled `label`, inside `scope`. */
export async function pick(scope: Page | Locator, label: string, search: string, option: RegExp | string) {
	const box = scope.getByRole('combobox', { name: label, exact: true });
	await box.click();
	await box.fill(search);
	await scope.getByRole('option', { name: option }).first().click();
}

/** The requirement assessment `ref` (e.g. GOV-1) of an audit. */
export async function ra(
	api: APIRequestContext,
	auditId: string,
	ref: string
): Promise<{ id: string; [k: string]: unknown }> {
	const rows = await list(api, `/api/requirement-assessments/?compliance_assessment=${auditId}`);
	const row = rows.find((r) => r.ref_id === ref);
	if (!row) throw new Error(`no ${ref} in audit ${auditId}`);
	return row;
}
