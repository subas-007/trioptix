/**
 * Model names are written once (`model_*`), some with a capital and some without. These two give
 * each place the case it needs: a label on its own starts with a capital; a name inside a sentence
 * ("Add {name}") starts lowercase, unless it opens with an acronym ("EBIOS RM study").
 */

/** "asset" → "Asset"; a label shown on its own. */
export function asLabel(text: string): string {
	return text.charAt(0).toUpperCase() + text.slice(1);
}

/** "Team" → "team", "EBIOS RM study" stays; a name inside a sentence. */
export function inSentence(text: string): string {
	const second = text.charAt(1);
	if (second && second === second.toUpperCase() && second !== second.toLowerCase()) return text;
	return text.charAt(0).toLowerCase() + text.slice(1);
}
