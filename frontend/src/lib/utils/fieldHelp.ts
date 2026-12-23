/** Field types in words (release 2): the customizer's type names and Field Help's type badges. */
import { m } from '#lib/paraglide/messages.js';
import type { FieldType } from './formSchema.ts';

export function typeLabel(type: FieldType | 'link'): string {
	switch (type) {
		case 'text':
			return m.ft_text();
		case 'textarea':
			return m.ft_textarea();
		case 'number':
			return m.ft_number();
		case 'select':
			return m.ft_select();
		case 'multi-select':
			return m.ft_multiselect();
		case 'date':
			return m.ft_date();
		case 'toggle':
			return m.ft_toggle();
		case 'url':
			return m.ft_url();
		case 'email':
			return m.ft_email();
		case 'file':
			return m.ft_file();
		default:
			return m.ft_link();
	}
}
