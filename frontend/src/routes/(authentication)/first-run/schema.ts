import { z } from 'zod';
import { m } from '#lib/paraglide/messages.js';

export const adminSchema = z.object({
	first_name: z.string().max(150).default(''),
	last_name: z.string().max(150).default(''),
	email: z.email({ error: () => m.invalid_email() }),
	password: z.string().min(12, { error: () => m.password_too_short() })
});

export const domainSchema = z.object({
	domain: z
		.string()
		.trim()
		.min(1, { error: () => m.required() })
		.max(200),
	perimeter: z
		.string()
		.trim()
		.min(1, { error: () => m.required() })
		.max(200)
});
