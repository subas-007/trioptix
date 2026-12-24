import { fail, redirect, type RequestEvent } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import { holdsAnywhere } from '#lib/utils/crud.ts';
import type { ApiErrors, Page } from '#lib/types.ts';
import type { Actions, PageServerLoad } from './$types';

export interface StoredLibrary {
	id: string;
	urn: string;
	ref_id: string;
	name: string;
	provider: string;
	version: number;
	objects_meta: Record<string, number>;
	is_loaded: boolean;
	builtin: boolean;
}

/** R2-5: what updating a loaded library to a newer stored version would do. */
export interface UpdatePlan {
	from_version: number;
	to_version: number;
	requirements: Record<'added' | 'changed' | 'removed', { urn: string; ref_id: string; name: string }[]>;
	reference_controls: Record<'added' | 'changed' | 'removed', number>;
	threats: Record<'added' | 'changed' | 'removed', number>;
	risk_matrices: Record<'added' | 'changed' | 'removed', number>;
	audits: { id: string; name: string; added: number; archived: number; kept: number }[];
	blockers: string[];
}

/** A structure-only workbook for a framework whose text cannot be bundled (Spec §2.5). */
export interface LibraryTemplate {
	key: string;
	title: string;
	edition: string;
	provider: string;
	requirements: number;
	note: string;
}

/** R3-6: a library draft as the list shows it. */
export interface DraftRow {
	id: string;
	name: string;
	errors: string[];
	next_version: number | null;
	based_on: { id: string; str: string } | null;
	updated_at: string;
}

const UUID = /^[0-9a-f-]{36}$/i;
const MAX_BYTES = 10 * 1024 * 1024;

/** The library API answers `{errors: [...]}`; anything else falls back to DRF's shapes. */
async function reasons(res: Response): Promise<string[]> {
	const body = await readJson<ApiErrors & { errors?: string[] }>(res);
	if (Array.isArray(body?.errors) && body.errors.length) return body.errors.map(String);
	const { formErrors, fieldErrors } = splitErrors(body);
	const all = [...formErrors, ...Object.values(fieldErrors).flat()];
	return all.length ? all : [res.status === 403 ? m.error_403_body() : m.non_field_error()];
}

function idFrom(data: FormData): string | null {
	const id = String(data.get('id') ?? '');
	return UUID.test(id) ? id : null;
}

export const load: PageServerLoad = async (event) => {
	const user = event.locals.user!;
	const canUpload = holdsAnywhere(user.permissions, 'add_storedlibrary');
	// R3-6: the library builder's drafts, for those who write libraries (administrators).
	const canBuild = holdsAnywhere(user.permissions, 'add_librarydraft');
	const [stored, loaded, templates, drafts] = await Promise.all([
		api(event, '/stored-libraries/?limit=500&ordering=name'),
		api(event, '/loaded-libraries/?limit=500'),
		canUpload ? api(event, '/stored-libraries/templates/') : null,
		canBuild ? api(event, '/library-drafts/?limit=200&ordering=name') : null
	]);
	const storedPage = stored.ok ? await readJson<Page<StoredLibrary>>(stored) : null;
	const loadedPage = loaded.ok
		? await readJson<Page<{ id: string; urn: string; version: number }>>(loaded)
		: null;
	return {
		title: m.nav_libraries(),
		crumbs: [{ label: m.nav_libraries() }],
		libraries: storedPage?.results ?? [],
		// Unloading targets the loaded library, which shares the stored one's URN.
		loadedIds: Object.fromEntries((loadedPage?.results ?? []).map((l) => [l.urn, l.id])),
		// R2-5: a newer stored version of a loaded library is updated to, not loaded.
		loadedVersions: Object.fromEntries((loadedPage?.results ?? []).map((l) => [l.urn, l.version])),
		templates: templates?.ok ? ((await readJson<LibraryTemplate[]>(templates)) ?? []) : [],
		drafts: drafts?.ok ? ((await readJson<Page<DraftRow>>(drafts))?.results ?? []) : [],
		loadError: stored.ok && loaded.ok ? null : m.load_failed(),
		can: {
			upload: canUpload,
			load: holdsAnywhere(user.permissions, 'add_loadedlibrary'),
			unload: holdsAnywhere(user.permissions, 'delete_loadedlibrary'),
			update: holdsAnywhere(user.permissions, 'change_loadedlibrary'),
			remove: holdsAnywhere(user.permissions, 'delete_storedlibrary'),
			build: canBuild
		}
	};
};

async function remove(event: RequestEvent, endpoint: string) {
	const id = idFrom(await event.request.formData());
	if (!id) return fail(400, { deleteError: [m.non_field_error()] });
	const res = await api(event, `/${endpoint}/${id}/`, { method: 'DELETE' });
	// The shared confirm dialog reads deleteError and lists every reason.
	return res.ok
		? { deleted: true }
		: fail(res.status >= 500 ? 502 : res.status, { deleteError: await reasons(res) });
}

export const actions: Actions = {
	upload: async (event) => {
		const data = await event.request.formData();
		const file = data.get('file');
		if (!(file instanceof File) || file.size === 0) {
			return fail(400, { fileErrors: [m.library_choose_file()] });
		}
		if (file.size > MAX_BYTES) return fail(400, { fileErrors: [m.library_too_large()] });
		const body = new FormData();
		body.set('file', file, file.name);
		const res = await api(event, '/stored-libraries/upload/', { method: 'POST', body });
		if (!res.ok) return fail(res.status >= 500 ? 502 : 400, { uploadErrors: await reasons(res) });
		const created = await readJson<{ name: string }>(res);
		return { stored: created?.name ?? file.name };
	},
	load: async (event) => {
		const data = await event.request.formData();
		const id = idFrom(data);
		if (!id) return fail(400, { actionErrors: [m.non_field_error()] });
		const res = await api(event, `/stored-libraries/${id}/import/`, { method: 'POST' });
		if (!res.ok) return fail(res.status >= 500 ? 502 : 400, { actionErrors: await reasons(res) });
		return { loaded: String(data.get('name') ?? '') };
	},
	preview: async (event) => {
		const id = idFrom(await event.request.formData());
		if (!id) return fail(400, { actionErrors: [m.non_field_error()] });
		const res = await api(event, `/stored-libraries/${id}/update-preview/`);
		if (!res.ok) return fail(res.status >= 500 ? 502 : 400, { actionErrors: await reasons(res) });
		return { preview: await readJson<UpdatePlan>(res), previewId: id };
	},
	update: async (event) => {
		const data = await event.request.formData();
		const id = idFrom(data);
		if (!id) return fail(400, { updateErrors: [m.non_field_error()] });
		const res = await api(event, `/stored-libraries/${id}/update/`, { method: 'POST' });
		if (!res.ok) return fail(res.status >= 500 ? 502 : 400, { updateErrors: await reasons(res) });
		return { updated: String(data.get('name') ?? '') };
	},
	// R3-6: a new draft, blank or a copy of a stored library, edited on its own page.
	newDraft: async (event) => {
		const data = await event.request.formData();
		const library = idFrom(data);
		const json = {
			name: String(data.get('name') ?? '').trim(),
			provider: String(data.get('provider') ?? '').trim(),
			...(library ? { library } : {})
		};
		const res = await api(event, '/library-drafts/', { method: 'POST', json });
		if (!res.ok) return fail(res.status >= 500 ? 502 : 400, { draftErrors: await reasons(res) });
		const made = await readJson<{ id: string }>(res);
		redirect(303, `/libraries/drafts/${made!.id}`);
	},
	unload: (event) => remove(event, 'loaded-libraries'),
	delete: (event) => remove(event, 'stored-libraries')
};
