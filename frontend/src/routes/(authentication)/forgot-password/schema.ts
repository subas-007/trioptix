import { z } from 'zod';
import { m } from '#lib/paraglide/messages.js';

export const forgotSchema = z.object({
	email: z.email({ error: () => m.invalid_email() })
});
