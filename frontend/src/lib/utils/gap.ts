import { z } from 'zod';
import { m } from '#lib/paraglide/messages.js';

/** Gap → remediation (Spec §7.10): `{name, owner[], eta?, priority?}`. The API stays authoritative. */
export const gapSchema = z.object({
	name: z
		.string()
		.trim()
		.min(1, { error: () => m.required() })
		.max(200, { error: () => m.too_long({ max: 200 }) }),
	owner: z.array(z.string()).default([]),
	eta: z
		.union([z.literal(''), z.string().regex(/^\d{4}-\d{2}-\d{2}$/, { error: () => m.invalid_date() })])
		.default(''),
	priority: z.string().default('')
});

export type GapForm = z.infer<typeof gapSchema>;
export type GapMessage = { type: 'success' | 'error'; text: string; id?: string; str?: string };
