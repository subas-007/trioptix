import { z } from 'zod';
import { m } from '#lib/paraglide/messages.js';

/** The probability and impact fields of each stage (Spec §7.8), held as text like the options. */
export const LEVEL_FIELDS = [
	'inherent_proba',
	'inherent_impact',
	'current_proba',
	'current_impact',
	'residual_proba',
	'residual_impact'
] as const;

const level = z
	.string()
	.regex(/^-?\d+$/)
	.default('-1');
const ids = z.array(z.string()).default([]);

/** The scenario editor (Spec §11.3 item 7). Ranges and the matrix are checked by the API. */
export const scenarioSchema = z.object({
	name: z
		.string()
		.trim()
		.min(1, { error: () => m.required() })
		.max(200, { error: () => m.too_long({ max: 200 }) }),
	description: z.string().default(''),
	assets: ids,
	threats: ids,
	vulnerabilities: ids,
	existing_applied_controls: ids,
	applied_controls: ids,
	inherent_proba: level,
	inherent_impact: level,
	current_proba: level,
	current_impact: level,
	residual_proba: level,
	residual_impact: level,
	treatment: z.string().min(1, { error: () => m.required() }),
	strength_of_knowledge: z.string().default('-1'),
	justification: z.string().default(''),
	owner: ids,
	target_treatment_date: z.union([z.literal(''), z.string().regex(/^\d{4}-\d{2}-\d{2}$/)]).default(''),
	qualifications: ids
});

export type ScenarioForm = z.infer<typeof scenarioSchema>;

/** Form → API: levels and knowledge as integers, an empty date as null. */
export function scenarioPayload(data: ScenarioForm): Record<string, unknown> {
	const payload: Record<string, unknown> = { ...data };
	for (const field of LEVEL_FIELDS) payload[field] = Number(data[field]);
	payload.strength_of_knowledge = Number(data.strength_of_knowledge);
	payload.target_treatment_date = data.target_treatment_date || null;
	return payload;
}
