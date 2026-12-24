/** Shapes returned by the Django API (docs/04, Spec §9). */

export type Theme = 'light' | 'dark' | 'system';
export type Lang = 'en' | 'fr';

export interface CurrentUser {
	id: string;
	email: string;
	first_name: string;
	last_name: string;
	is_admin: boolean;
	roles: string[];
	/** LG-23: `{codename: [folder_ids]}` — the same rule the API applies. */
	permissions: Record<string, string[]>;
	preferences: { lang?: Lang; theme?: Theme; field_help?: boolean; tour_completed?: boolean };
	first_login: boolean;
}

/** A related object as the API writes it: `{id, str}`. */
export interface Ref {
	id: string;
	str: string;
}

export interface Page<T> {
	count: number;
	next: string | null;
	previous: string | null;
	results: T[];
}

export interface Choice {
	value: string;
	label: string;
}

export type ApiObject = Record<string, unknown> & {
	id: string;
	permissions?: { change: boolean; delete: boolean };
};

/** DRF error body: field → messages, plus `non_field_errors` / `detail`. */
export type ApiErrors = Record<string, string[] | string>;

export interface Crumb {
	label: string;
	href?: string;
}
