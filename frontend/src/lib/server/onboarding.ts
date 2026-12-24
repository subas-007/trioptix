/** R2-2: public onboarding calls (no session): reset availability and invitation previews. */
import { backend, readJson } from '#lib/server/backend.ts';

/** Reset by email needs outgoing mail; the backend says whether it is set up. */
export async function resetAvailable(fetchFn: typeof fetch): Promise<boolean> {
	try {
		const res = await backend(null, '/iam/password-reset/', {}, fetchFn);
		return res.ok && Boolean((await readJson<{ available: boolean }>(res))?.available);
	} catch {
		return false;
	}
}

export interface InvitationPreview {
	email: string;
	group: string;
	expires_at: string;
}

/** What an invitation link is for, or null when it is invalid, used or expired. */
export async function previewInvitation(
	token: string,
	fetchFn: typeof fetch
): Promise<InvitationPreview | null | 'unreachable'> {
	try {
		const res = await backend(null, '/iam/invitation/preview/', { method: 'POST', json: { token } }, fetchFn);
		if (res.status === 404 || res.status === 400) return null;
		if (!res.ok) return 'unreachable';
		return await readJson<InvitationPreview>(res);
	} catch {
		return 'unreachable';
	}
}
