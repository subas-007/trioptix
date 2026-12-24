/** R3-1: how people sign in (administrators): two-factor policy, single sign-on, SCIM tokens. */
import { error, fail } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import type { ApiErrors, Page } from '#lib/types.ts';
import type { Actions, PageServerLoad } from './$types';

export interface SignInSettings {
	require_two_factor: boolean;
	password_sign_in: 'everyone' | 'administrators';
	oidc_enabled: boolean;
	oidc_label: string;
	oidc_issuer: string;
	oidc_client_id: string;
	oidc_scopes: string;
	oidc_secret_set: string;
	saml_enabled: boolean;
	saml_label: string;
	saml_idp_entity_id: string;
	saml_idp_sso_url: string;
	saml_idp_certificate: string;
	saml_email_attribute: string;
	sso_create_users: boolean;
	sso_default_group: string | null;
	scim_team_folder: string | null;
	oidc_redirect_uri: string;
	saml_entity_id: string;
	saml_acs_url: string;
}

interface ScimToken {
	id: string;
	name: string;
	created_at: string;
	created_by: string | null;
	last_used_at: string | null;
}

const UUID = /^[0-9a-f-]{36}$/i;
const TEXT = [
	'oidc_label',
	'oidc_issuer',
	'oidc_client_id',
	'oidc_scopes',
	'saml_label',
	'saml_idp_entity_id',
	'saml_idp_sso_url',
	'saml_idp_certificate',
	'saml_email_attribute'
] as const;
const FLAGS = ['require_two_factor', 'oidc_enabled', 'saml_enabled', 'sso_create_users'] as const;

async function choices(event: Parameters<PageServerLoad>[0], path: string) {
	const res = await api(event, path);
	const body = res.ok ? await readJson<Page<{ id: string; name: string }>>(res) : null;
	return (body?.results ?? []).map((r) => ({ value: r.id, label: r.name }));
}

export const load: PageServerLoad = async (event) => {
	if (!event.locals.user?.is_admin) error(403, m.error_403_body());
	const [settingsRes, tokensRes, groups, folders] = await Promise.all([
		api(event, '/iam/sign-in-settings/'),
		api(event, '/iam/scim-tokens/'),
		choices(event, '/user-groups/?limit=500'),
		choices(event, '/folders/?limit=500')
	]);
	return {
		title: m.si_title(),
		crumbs: [{ label: m.settings_title(), href: '/settings' }, { label: m.si_title() }],
		settings: settingsRes.ok ? await readJson<SignInSettings>(settingsRes) : null,
		tokens: tokensRes.ok ? ((await readJson<ScimToken[]>(tokensRes)) ?? []) : [],
		groups,
		folders,
		scimUrl: `${event.url.origin}/api/scim/v2/`,
		loadError: settingsRes.ok ? null : m.load_failed()
	};
};

export const actions: Actions = {
	save: async (event) => {
		const data = await event.request.formData();
		const json: Record<string, unknown> = {};
		for (const field of TEXT) json[field] = String(data.get(field) ?? '').trim();
		for (const field of FLAGS) json[field] = data.get(field) === 'on';
		json.password_sign_in = data.get('password_sign_in') === 'administrators' ? 'administrators' : 'everyone';
		json.sso_default_group = String(data.get('sso_default_group') ?? '') || null;
		json.scim_team_folder = String(data.get('scim_team_folder') ?? '') || null;
		// The secret is only sent when typed: left empty, the stored one stays.
		const secret = String(data.get('oidc_client_secret') ?? '');
		if (secret) json.oidc_client_secret = secret;
		const res = await api(event, '/iam/sign-in-settings/', { method: 'PATCH', json });
		if (res.ok) return { saved: true };
		const { fieldErrors, formErrors } = splitErrors(await readJson<ApiErrors>(res));
		return fail(res.status >= 500 ? 502 : 400, {
			values: json,
			errors: fieldErrors,
			error:
				formErrors.join(' ') || (Object.keys(fieldErrors).length ? m.si_check_fields() : m.error_403_body())
		});
	},
	createToken: async (event) => {
		const name = String((await event.request.formData()).get('name') ?? '').trim();
		if (!name) return fail(400, { tokenErrors: { name: [m.required()] } as Record<string, string[]> });
		const res = await api(event, '/iam/scim-tokens/', { method: 'POST', json: { name } });
		const body = await readJson<{ token?: string; name?: string } & ApiErrors>(res);
		if (res.ok && body?.token) return { secret: body.token, secretName: body.name ?? name };
		const { fieldErrors, formErrors } = splitErrors(body);
		return fail(400, { tokenErrors: fieldErrors, tokenError: formErrors.join(' ') || undefined });
	},
	revoke: async (event) => {
		const id = String((await event.request.formData()).get('id') ?? '');
		if (!UUID.test(id)) return fail(400, { deleteError: m.non_field_error() });
		const res = await api(event, `/iam/scim-tokens/${id}/`, { method: 'DELETE' });
		return res.ok ? { revoked: true } : fail(res.status, { deleteError: m.error_403_body() });
	}
};
