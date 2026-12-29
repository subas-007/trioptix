import { fail, type RequestEvent } from '@sveltejs/kit';
import { m } from '#lib/paraglide/messages.js';
import { api, readJson, splitErrors } from '#lib/server/backend.ts';
import { getJson } from '#lib/server/crud.ts';
import type { ApiErrors, ApiObject, Choice, Page } from '#lib/types.ts';

/** An assessment's reviews (Spec §6.9): audits (R2-4) and risk assessments (P1-1). */
export interface ReviewsData {
	/** Newest first. */
	reviews: ApiObject[];
	reviewsFailed: boolean;
	reviewStates: Choice[];
	/** The signed-in user's review waiting for a verdict, if any. */
	myReview: { id: string } | null;
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** `endpoint`: `compliance-assessment-reviews` or `risk-assessment-reviews`; `field`: the filter. */
export async function loadReviews(
	event: RequestEvent,
	endpoint: string,
	field: string,
	id: string
): Promise<ReviewsData> {
	const [res, statesRes] = await Promise.all([
		api(event, `/${endpoint}/?${field}=${id}&limit=100`),
		api(event, `/${endpoint}/state/`)
	]);
	const page = res.ok ? await readJson<Page<ApiObject>>(res) : null;
	const reviews = page?.results ?? [];
	// Each review says what its user may do with it: only the detail carries the permissions.
	const mine = reviews.filter((r) => (r.reviewer as { id: string } | null)?.id === event.locals.user?.id);
	const details = await Promise.all(
		mine.map((r) => getJson<ApiObject>(event, `/${endpoint}/${String(r.id)}/`))
	);
	const open = details.find(
		(r) =>
			(((r.permissions as Record<string, unknown> | undefined)?.actions as string[] | undefined) ?? []).length
	);
	return {
		reviews,
		reviewsFailed: !res.ok,
		reviewStates: statesRes.ok ? ((await readJson<Choice[]>(statesRes)) ?? []) : [],
		myReview: open ? { id: String(open.id) } : null
	};
}

/** The `review` form action: the reviewer validates or asks for changes, saying what. */
export async function reviewAction(event: RequestEvent, endpoint: string) {
	const data = await event.request.formData();
	const id = String(data.get('id') ?? '');
	const verdict = String(data.get('verdict') ?? '');
	if (!UUID.test(id) || !['validate', 'request-changes'].includes(verdict)) {
		return fail(400, { actionError: m.non_field_error() });
	}
	const observation = String(data.get('observation') ?? '').trim();
	if (verdict === 'request-changes' && !observation) {
		return fail(400, { reviewError: m.rv_note_required() });
	}
	const res = await api(event, `/${endpoint}/${id}/${verdict}/`, { method: 'POST', json: { observation } });
	if (res.ok) return { reviewed: true };
	const { formErrors, fieldErrors } = splitErrors(await readJson<ApiErrors>(res));
	return fail(res.status >= 500 ? 502 : res.status, {
		reviewError: [...formErrors, ...Object.values(fieldErrors).flat()].join(' ') || m.error_403_body()
	});
}
