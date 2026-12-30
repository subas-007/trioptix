/** Loads and actions shared by the generic list / detail / edit routes (Spec §11.2). */
import { error, fail, type RequestEvent } from '@sveltejs/kit';
import { setError, superValidate, message } from 'sveltekit-superforms';
import { zod as zod4 } from 'sveltekit-superforms/adapters/zod4';
import { m } from '#lib/paraglide/messages.js';
import { asLabel } from '#lib/utils/case.ts';
import { formFields, getModel, labelOf, type ModelDef } from '#lib/utils/crud.ts';
import { schemaFor, toPayload } from '#lib/utils/schema.ts';
import { applySchema, CUSTOM_PREFIX, isCustomizable, type FormSchema } from '#lib/utils/formSchema.ts';
import type { ApiErrors, ApiObject, Choice, Page } from '#lib/types.ts';
import { api, readJson, splitErrors } from './backend.ts';

export function modelOr404(urlModel: string): ModelDef {
	const def = getModel(urlModel);
	if (!def) error(404, m.error_404_title());
	return def;
}

/**
 * The module's form definition (release 2, request 2), read on every request so an administrator's
 * change applies at once. Null for a module that is not customisable or when it cannot be read.
 */
export async function loadFormSchema(event: RequestEvent, urlModel: string): Promise<FormSchema | null> {
	if (!isCustomizable(urlModel)) return null;
	const res = await api(event, `/form-schemas/${urlModel}/`);
	return res.ok ? await readJson<FormSchema>(res) : null;
}

/** The registry entry with its form definition applied, and the definition itself. */
export async function effectiveModel(
	event: RequestEvent,
	urlModel: string
): Promise<{ def: ModelDef; schema: FormSchema | null }> {
	const base = modelOr404(urlModel);
	const schema = await loadFormSchema(event, urlModel);
	return { def: applySchema(base, schema), schema };
}

/** Maps an API status to the error page (403/404) or a generic failure. */
export function failFrom(status: number): never {
	if (status === 401) error(401, m.error_403_title());
	if (status === 403) error(403, m.error_403_title());
	if (status === 404) error(404, m.error_404_title());
	error(status >= 500 ? 502 : status, m.error_500_title());
}

export async function getJson<T>(event: RequestEvent, path: string): Promise<T> {
	const res = await api(event, path);
	if (!res.ok) failFrom(res.status);
	return (await readJson<T>(res)) as T;
}

/** Choice lists for every `choice` column / `select` field of a model, keyed by endpoint. */
export async function loadChoices(event: RequestEvent, def: ModelDef): Promise<Record<string, Choice[]>> {
	const keys = new Set<string>();
	for (const c of [...def.columns, ...def.detail]) if (c.choices) keys.add(c.choices);
	for (const f of def.fields) if (f.choices) keys.add(f.choices);
	for (const f of def.filters) if (f.choices) keys.add(f.choices);
	const entries = await Promise.all(
		[...keys].map(async (key) => {
			const res = await api(event, `/${key}/`);
			return [key, res.ok ? ((await readJson<Choice[]>(res)) ?? []) : []] as const;
		})
	);
	return Object.fromEntries(entries);
}

/** Validates, sends, and maps the API's field errors back onto the form. */
export async function saveAction(event: RequestEvent, def: ModelDef, mode: 'create' | 'edit', id?: string) {
	const form = await superValidate(event.request, zod4(schemaFor(def, mode)));
	if (!form.valid) return fail(400, { form });

	const path = mode === 'create' ? `/${def.endpoint}/` : `/${def.endpoint}/${id}/`;
	const res = await api(event, path, {
		method: mode === 'create' ? 'POST' : 'PATCH',
		json: { ...toPayload(def, mode, form.data), ...(mode === 'create' ? def.fixed : {}) }
	});
	if (res.ok) {
		const saved = await readJson<ApiObject>(res);
		return message(form, {
			type: 'success',
			text: mode === 'create' ? m.created({ name: asLabel(def.singular()) }) : m.updated(),
			id: saved?.id
		});
	}
	const body = await readJson<ApiErrors>(res);
	// Custom field errors arrive as {custom_fields: {id: [messages]}} and land on their inputs.
	const nested = body && typeof body === 'object' ? (body as Record<string, unknown>).custom_fields : null;
	if (nested && typeof nested === 'object' && !Array.isArray(nested)) {
		delete (body as Record<string, unknown>).custom_fields;
		for (const [id, messages] of Object.entries(nested as Record<string, unknown>)) {
			const list = (Array.isArray(messages) ? messages : [messages]).map(String);
			const name = `${CUSTOM_PREFIX}${id}`;
			if (name in form.data) setError(form, name as never, list);
			else body!.non_field_errors = [...((body!.non_field_errors as string[]) ?? []), ...list];
		}
	}
	const { fieldErrors, formErrors } = splitErrors(body);
	for (const [field, messages] of Object.entries(fieldErrors)) {
		// An error on a JSON field lands on its first member's input (security_objectives → obj_confidentiality).
		const member = formFields(def, mode).find((f) => f.path?.[0] === field)?.name;
		const target = field in form.data ? field : member;
		if (target) setError(form, target as never, messages);
		else formErrors.push(...messages);
	}
	if (res.status === 403 && formErrors.length === 0) formErrors.push(m.error_403_body());
	return message(
		form,
		{ type: 'error', text: formErrors.length ? formErrors.join(' ') : m.non_field_error() },
		{ status: res.status >= 500 ? 502 : (res.status as 400) }
	);
}

/** `?/delete` — id in the form body. */
export async function deleteAction(event: RequestEvent, def: ModelDef) {
	const data = await event.request.formData();
	const id = String(data.get('id') ?? '');
	if (!/^[0-9a-f-]{36}$/i.test(id)) return fail(400, { deleteError: m.non_field_error() });
	const res = await api(event, `/${def.endpoint}/${id}/`, { method: 'DELETE' });
	if (res.ok) return { deleted: true };
	const { formErrors, fieldErrors } = splitErrors(await readJson<ApiErrors>(res));
	const text = [...formErrors, ...Object.values(fieldErrors).flat()].join(' ') || m.error_403_body();
	return fail(res.status >= 500 ? 502 : res.status, { deleteError: text });
}

/** Options for the FK filters of a list (first 200 by name). */
export async function loadFilterOptions(
	event: RequestEvent,
	def: ModelDef
): Promise<Record<string, Choice[]>> {
	const out: Record<string, Choice[]> = {};
	await Promise.all(
		def.filters
			.filter((f) => f.kind === 'fk' && (f.target || f.endpoint))
			.map(async (f) => {
				if (f.endpoint) {
					const res = await api(event, `/${f.endpoint}/?limit=200`);
					const page = res.ok ? await readJson<Page<ApiObject>>(res) : null;
					out[f.field] = (page?.results ?? []).map((o) => ({ value: o.id, label: String(o.name ?? o.id) }));
					return;
				}
				const target = getModel(f.target ?? '');
				if (!target) return;
				const res = await api(event, `/${target.endpoint}/?limit=200`);
				const page = res.ok ? await readJson<Page<ApiObject>>(res) : null;
				out[f.field] = (page?.results ?? []).map((o) => ({ value: o.id, label: labelOf(target, o) }));
			})
	);
	return out;
}

/** Every permission codename, for the role form. */
export async function loadPermissionOptions(event: RequestEvent): Promise<Choice[]> {
	const res = await api(event, '/permissions/');
	const list = res.ok ? ((await readJson<{ codename: string; name: string }[]>(res)) ?? []) : [];
	return list.map((p) => ({ value: p.codename, label: `${p.codename} — ${p.name}` }));
}

/**
 * The domain trail for breadcrumbs (UAT-ORG-03, UAT-UI-04): `folder` and its ancestors, outermost
 * first, each linking to its domain page. The root is left out. A domain the user cannot view
 * ends the trail there, so the crumbs never link to a page that would answer 404.
 */
export async function domainTrail(
	event: RequestEvent,
	folder: { id: string; str?: string } | null | undefined
) {
	const trail: { label: string; href: string }[] = [];
	let id = folder?.id;
	for (let depth = 0; id && depth < 10; depth++) {
		const res = await api(event, `/folders/${id}/`);
		if (!res.ok) break;
		const f = await readJson<{
			id: string;
			name: string;
			content_type: string;
			parent_folder: { id: string } | null;
		}>(res);
		if (!f || f.content_type === 'GL') break;
		trail.unshift({ label: f.name, href: `/folders/${f.id}` });
		id = f.parent_folder?.id;
	}
	return trail;
}
