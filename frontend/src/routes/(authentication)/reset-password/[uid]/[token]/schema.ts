import { z } from 'zod';
import { m } from '#lib/paraglide/messages.js';

export const resetSchema = z.object({
	new_password: z.string().min(12, { error: () => m.password_too_short() })
});
