import { z } from 'zod';
import { m } from '#lib/paraglide/messages.js';

export const generalSchema = z.object({
	currency: z
		.string()
		.trim()
		.min(1, { error: () => m.required() })
		.max(5, { error: () => m.too_long({ max: 5 }) }),
	default_language: z.enum(['en', 'fr']),
	security_objective_scale: z.enum(['0-3', '1-4', '0-4', '1-5', 'FIPS-199'], { error: () => m.required() })
});

/** FR-AST-05: how the stored objective values 0-4 are shown. */
export const SCALE_OPTIONS = [
	{ value: '0-3', label: () => m.scale_0_3() },
	{ value: '1-4', label: () => m.scale_1_4() },
	{ value: '0-4', label: () => m.scale_0_4() },
	{ value: '1-5', label: () => m.scale_1_5() },
	{ value: 'FIPS-199', label: () => m.scale_fips() }
] as const;
