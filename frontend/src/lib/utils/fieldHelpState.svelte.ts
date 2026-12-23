/**
 * Field Help ON / OFF (release 2, request 3), shared through context so every form on the page
 * follows the switch in the top bar. Remembered in the user's preferences and in localStorage.
 */
import { getContext, setContext } from 'svelte';

const KEY = Symbol('field-help');
export const FIELD_HELP_STORAGE = 'trioptix.fieldHelp';

export class FieldHelpState {
	on = $state(true);
	constructor(on: boolean) {
		this.on = on;
	}
}

export function provideFieldHelp(state: FieldHelpState): FieldHelpState {
	return setContext(KEY, state);
}

/** Outside the app layout (sign-in, first run) help is on: those forms are for new users. */
export function useFieldHelp(): FieldHelpState {
	return getContext<FieldHelpState | undefined>(KEY) ?? new FieldHelpState(true);
}
