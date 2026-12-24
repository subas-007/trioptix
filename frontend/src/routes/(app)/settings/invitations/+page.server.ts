import { error, fail } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import { holdsAnywhere } from '#lib/utils/crud.ts';
import type { ApiErrors, Page, Ref } from '#lib/types.ts';
import type { Actions, PageServerLoad } from './$types';

/** R2-2: invitations into groups (administrators; domain managers for their own domain's groups). */
export interface Invitation {
	id: string;
	email: string;
	user_group: Ref;
	invited_by: Ref | null;
	state: 'pending' | 'accepted' | 'expired';
	expires_at: string;
	accepted_at: string | null;
	created_at: string;
}
interface Created {
	invitation: Invitation;
	accept_url: string;
	emailed: boolean;
}

const ID = /^[0-9a-f-]{36}$/i;

export const load: PageServerLoad = async (event) => {
	const perms = event.locals.user!.permissions;
	if (!holdsAnywhere(perms, 'view_invitation')) error(403, m.error_403_title());
	const list = await api(event, '/iam/invitations/?limit=200');
	const body = list.ok ? await readJson<Page<Invitation> | Invitation[]>(list) : null;
	return {
		title: m.inv_title(),
		crumbs: [{ label: m.settings_title(), href: '/settings' }, { label: m.inv_title() }],
		invitations: Array.isArray(body) ? body : (body?.results ?? []),
		canInvite: holdsAnywhere(perms, 'add_invitation'),
		loadError: list.ok ? null : m.load_failed()
	};
};

/** The link is returned once, to this response only. */
function shown(created: Created | null) {
	return created
		? { link: created.accept_url, linkEmail: created.invitation.email, emailed: created.emailed }
		: { link: '', linkEmail: '', emailed: false };
}

export const actions: Actions = {
	create: async (event) => {
		const data = await event.request.formData();
		const values = {
			email: String(data.get('email') ?? '').trim(),
			user_group: String(data.get('user_group') ?? '')
		};
		const errors: Record<string, string[]> = {};
		if (!values.email) errors.email = [m.required()];
		if (!values.user_group) errors.user_group = [m.required()];
		if (Object.keys(errors).length) return fail(400, { values, errors });
		const res = await api(event, '/iam/invitations/', { method: 'POST', json: values });
		if (!res.ok) {
			const { fieldErrors, formErrors } = splitErrors(await readJson<ApiErrors>(res));
			const status = res.status >= 500 ? 502 : res.status === 403 ? 403 : 400;
			return fail(status, {
				values,
				errors: fieldErrors,
				error: formErrors.join(' ') || (status === 403 ? m.error_403_body() : undefined)
			});
		}
		return shown(await readJson<Created>(res));
	},
	resend: async (event) => {
		const id = String((await event.request.formData()).get('id') ?? '');
		if (!ID.test(id)) return fail(400, { error: m.non_field_error() });
		const res = await api(event, `/iam/invitations/${id}/resend/`, { method: 'POST' });
		if (!res.ok) {
			const { formErrors } = splitErrors(await readJson<ApiErrors>(res));
			return fail(res.status, { error: formErrors.join(' ') || m.error_403_body() });
		}
		return shown(await readJson<Created>(res));
	},
	delete: async (event) => {
		const id = String((await event.request.formData()).get('id') ?? '');
		if (!ID.test(id)) return fail(400, { deleteError: m.non_field_error() });
		const res = await api(event, `/iam/invitations/${id}/`, { method: 'DELETE' });
		return res.ok ? { deleted: true } : fail(res.status, { deleteError: m.error_403_body() });
	}
};
