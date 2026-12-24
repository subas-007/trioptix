import { error, fail } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import { getJson } from '#lib/server/crud.ts';
import type { ApiErrors } from '#lib/types.ts';
import { holdsAnywhere } from '#lib/utils/crud.ts';
import type { Actions, PageServerLoad } from './$types';

interface AssistantSettings {
	enabled: boolean;
	model: string;
	effort: string;
	api_key_set: string;
}

/** R3-7: the assistant's settings (administrators): on or off, the model, and the API key. */
export const load: PageServerLoad = async (event) => {
	if (!holdsAnywhere(event.locals.user!.permissions, 'view_assistantsettings'))
		error(403, m.error_403_body());
	const settings = await getJson<AssistantSettings>(event, '/assistant/settings/');
	return {
		settings,
		title: m.as_settings_title(),
		crumbs: [{ label: m.settings_title(), href: '/settings' }, { label: m.as_settings_title() }]
	};
};

export const actions: Actions = {
	default: async (event) => {
		const data = await event.request.formData();
		const json: Record<string, unknown> = {
			enabled: data.has('enabled'),
			model: String(data.get('model') ?? ''),
			effort: String(data.get('effort') ?? '')
		};
		const key = String(data.get('api_key') ?? '').trim();
		if (data.has('remove_key')) json.api_key = '';
		else if (key) json.api_key = key;
		const res = await api(event, '/assistant/settings/', { method: 'PATCH', json });
		if (res.ok) return { saved: true };
		const { fieldErrors, formErrors } = splitErrors(await readJson<ApiErrors>(res));
		return fail(res.status >= 500 ? 502 : 400, {
			errors: [...formErrors, ...Object.values(fieldErrors).flat()].filter(Boolean)
		});
	}
};
