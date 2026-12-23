import { fail } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import { getJson } from '#lib/server/crud.ts';
import { holdsAnywhere } from '#lib/utils/crud.ts';
import type { ApiErrors } from '#lib/types.ts';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async (event) => {
	const { value } = await getJson<{ value: Record<string, boolean> }>(event, '/settings/feature-flags/');
	return {
		title: m.settings_feature_flags(),
		crumbs: [{ label: m.settings_title(), href: '/settings' }, { label: m.settings_feature_flags() }],
		flags: value,
		canChange: holdsAnywhere(event.locals.user!.permissions, 'change_featureflags')
	};
};

export const actions: Actions = {
	default: async (event) => {
		const current = await getJson<{ value: Record<string, boolean> }>(event, '/settings/feature-flags/');
		const data = await event.request.formData();
		// An unticked box sends nothing: every known flag is set from the form.
		const value = Object.fromEntries(Object.keys(current.value).map((k) => [k, data.has(k)]));
		const res = await api(event, '/settings/feature-flags/', { method: 'PATCH', json: { value } });
		if (res.ok) return { saved: true };
		const { fieldErrors, formErrors } = splitErrors(await readJson<ApiErrors>(res));
		return fail(res.status >= 500 ? 502 : 400, {
			error: [...formErrors, ...Object.values(fieldErrors).flat()].join(' ') || m.error_403_body()
		});
	}
};
