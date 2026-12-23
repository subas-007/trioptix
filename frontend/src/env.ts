import { defineEnvVars } from '@sveltejs/kit/env';

/** Kit 3 environment declarations (Spec §15.2). All private: the browser never sees the API URL. */
export const variables = defineEnvVars({
	PUBLIC_BACKEND_API_URL: {
		description: 'Internal URL of the Django API, e.g. http://backend:8000/api',
		schema: (value) => {
			const url = value ?? 'http://localhost:8000/api';
			new URL(url);
			return url.replace(/\/$/, '');
		}
	}
});
