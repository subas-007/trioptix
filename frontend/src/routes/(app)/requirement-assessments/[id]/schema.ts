import { z } from 'zod';
import { m } from '#lib/paraglide/messages.js';

/** The requirement form (Spec §11.3 item 3). Score range is the audit's and is checked by the API. */
export const requirementSchema = z
	.object({
		result: z.string().min(1, { error: () => m.required() }),
		status: z.string().min(1, { error: () => m.required() }),
		is_scored: z.boolean().default(false),
		score: z.number().int().nullable().default(null),
		observation: z.string().default(''),
		applied_controls: z.array(z.string()).default([]),
		evidences: z.array(z.string()).default([]),
		review_state: z.string().default(''),
		review_observation: z.string().default(''),
		/** R2-4: the answers to the questions, as JSON (`{question id: choice id | [ids] | text}`). */
		answers_json: z.string().default('{}')
	})
	.superRefine((value, ctx) => {
		// LG-12, mirrored here so the message shows before a round trip.
		if (value.result === 'not_applicable' && !value.observation.trim()) {
			ctx.addIssue({ code: 'custom', path: ['observation'], message: m.ca_na_justification() });
		}
		if (value.is_scored && value.score === null) {
			ctx.addIssue({ code: 'custom', path: ['score'], message: m.required() });
		}
	});

export type RequirementForm = z.infer<typeof requirementSchema>;
