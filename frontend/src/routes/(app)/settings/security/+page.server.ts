/** R3-1: your own second factors: an authenticator app, security keys and recovery codes. */
import { fail } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import type { ApiErrors } from '#lib/types.ts';
import type { Actions, PageServerLoad, RequestEvent } from './$types';

interface Status {
	totp: boolean;
	recovery_codes_left: number;
	required: boolean;
	security_keys: { id: string; name: string; created_at: string; last_used_at: string | null }[];
}

interface Authenticator {
	secret: string;
	qr_svg: string;
}

const UUID = /^[0-9a-f-]{36}$/i;

export const load: PageServerLoad = async (event) => {
	const res = await api(event, '/iam/two-factor/');
	return {
		title: m.tf_security_title(),
		crumbs: [{ label: m.settings_title(), href: '/settings' }, { label: m.tf_security_title() }],
		status: res.ok ? await readJson<Status>(res) : null,
		loadError: res.ok ? null : m.load_failed()
	};
};

/** The API's errors as one sentence for the dialog or banner that asked. */
async function errorText(res: Response): Promise<string> {
	const { formErrors, fieldErrors } = splitErrors(await readJson<ApiErrors>(res));
	return [...formErrors, ...Object.values(fieldErrors).flat()].join(' ') || m.error_403_body();
}

async function withPassword(event: RequestEvent, path: string, method: 'POST' | 'DELETE') {
	const password = String((await event.request.formData()).get('password') ?? '');
	if (!password) return { password: null };
	return { password, res: await api(event, path, { method, json: { password } }) };
}

export const actions: Actions = {
	startApp: async (event) => {
		const res = await api(event, '/iam/two-factor/totp/', { method: 'POST' });
		const app = res.ok ? await readJson<Authenticator>(res) : null;
		if (!app) return fail(400, { actionError: await errorText(res) });
		return {
			app: {
				secret: app.secret,
				qr: `data:image/svg+xml;base64,${Buffer.from(app.qr_svg).toString('base64')}`
			}
		};
	},
	confirmApp: async (event) => {
		const data = await event.request.formData();
		const code = String(data.get('code') ?? '').trim();
		// The pending app is shown again if the code is wrong, so the person can try once more.
		const app = { secret: String(data.get('secret') ?? ''), qr: String(data.get('qr') ?? '') };
		if (!/^[A-Z2-7]+$/.test(app.secret) || !app.qr.startsWith('data:image/svg+xml;base64,')) {
			return fail(400, { actionError: m.tf_expired() });
		}
		if (!code) return fail(400, { app, codeError: m.tf_code_required() });
		const res = await api(event, '/iam/two-factor/totp/confirm/', { method: 'POST', json: { code } });
		if (!res.ok) return fail(400, { app, codeError: m.tf_code_invalid() });
		const body = await readJson<{ recovery_codes: string[] }>(res);
		return { added: 'app', codes: body?.recovery_codes ?? [] };
	},
	removeApp: async (event) => {
		const { password, res } = await withPassword(event, '/iam/two-factor/totp/', 'DELETE');
		if (!password) return fail(400, { passwordError: m.required() });
		return res!.ok ? { removed: true } : fail(400, { passwordError: await errorText(res!) });
	},
	newCodes: async (event) => {
		const { password, res } = await withPassword(event, '/iam/two-factor/recovery-codes/', 'POST');
		if (!password) return fail(400, { passwordError: m.required() });
		if (!res!.ok) return fail(400, { passwordError: await errorText(res!) });
		const body = await readJson<{ recovery_codes: string[] }>(res!);
		return { added: 'codes', codes: body?.recovery_codes ?? [] };
	},
	addKey: async (event) => {
		const data = await event.request.formData();
		const name = String(data.get('name') ?? '').trim();
		if (!name) return fail(400, { keyErrors: { name: [m.required()] } as Record<string, string[]> });
		let credential: unknown;
		try {
			credential = JSON.parse(String(data.get('credential') ?? ''));
		} catch {
			return fail(400, { keyError: m.tf_key_failed() });
		}
		const res = await api(event, '/iam/two-factor/security-keys/', {
			method: 'POST',
			json: { name, credential }
		});
		if (!res.ok) return fail(400, { keyError: await errorText(res) });
		const body = await readJson<{ recovery_codes: string[] }>(res);
		return { added: 'key', codes: body?.recovery_codes ?? [] };
	},
	removeKey: async (event) => {
		const data = await event.request.formData();
		const id = String(data.get('id') ?? '');
		const password = String(data.get('password') ?? '');
		if (!UUID.test(id)) return fail(400, { passwordError: m.non_field_error() });
		if (!password) return fail(400, { passwordError: m.required() });
		const res = await api(event, `/iam/two-factor/security-keys/${id}/`, {
			method: 'DELETE',
			json: { password }
		});
		return res.ok ? { removed: true } : fail(400, { passwordError: await errorText(res) });
	}
};
