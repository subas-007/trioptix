import { z } from 'zod';
import { m } from '#lib/paraglide/messages.js';

export const loginSchema = z.object({
	email: z.email({ error: () => m.invalid_email() }),
	password: z.string().min(1, { error: () => m.required() })
});
