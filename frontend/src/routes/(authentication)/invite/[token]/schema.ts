import { z } from 'zod';
import { m } from '#lib/paraglide/messages.js';

export const inviteSchema = z.object({
	first_name: z.string().max(150).default(''),
	last_name: z.string().max(150).default(''),
	password: z.string().min(12, { error: () => m.password_too_short() })
});
