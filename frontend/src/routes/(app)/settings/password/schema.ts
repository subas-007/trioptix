import { z } from 'zod';
import { m } from '#lib/paraglide/messages.js';

export const passwordSchema = z.object({
	old_password: z.string().min(1, { error: () => m.required() }),
	new_password: z.string().min(12, { error: () => m.password_too_short() })
});
