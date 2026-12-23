import type { CurrentUser, Theme } from '#lib/types.ts';

declare global {
	namespace App {
		interface Locals {
			user: CurrentUser | null;
			token: string | null;
			theme: Theme;
			/** The API could not be asked who this is (down, or a 5xx): not the same as signed out. */
			unreachable: boolean;
		}
		interface Error {
			message: string;
		}
	}
}

export {};
