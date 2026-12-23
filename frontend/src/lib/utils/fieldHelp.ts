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

/** What Field Help shows for one field (release 2, request 3). */
export interface FieldGuide {
	/** The expected data type, as a short badge: "Text", "Number 0–10", "Date", "IPv4 / CIDR". */
	badge: string;
	/** How to write the value: "YYYY-MM-DD", "name@example.com". */
	format?: string;
	/** An example, from the field's placeholder or the type. */
	example?: string;
	/** The checks the value must pass before Save: length, range, pattern, choices. */
	rules: string[];
}

interface GuideInput {
	name: string;
	kind: string;
	required?: boolean;
	maxLength?: number;
	placeholder?: string;
	rule?: { regex?: string; min?: number; max?: number; message?: string };
	custom?: { id: string; type: string };
}

const fmt = (n: number) => String(n);

/** Names that tell more than the type (CVSS scores, IP ranges, CVE ids) get their own badge. */
function special(name: string): FieldGuide | null {
	const id = name.toLowerCase();
	if (/(^|_)cvss/.test(id))
		return { badge: m.fh_cvss(), format: m.fh_cvss_format(), example: '7.5', rules: [] };
	if (/(^|_)(ip|ipv4|cidr|subnet)(_|$)/.test(id))
		return { badge: m.fh_ipv4(), format: m.fh_ipv4_format(), example: '192.0.2.10 · 10.0.0.0/24', rules: [] };
	if (/(^|_)(fqdn|hostname|host)(_|$)/.test(id))
		return {
			badge: m.fh_hostname(),
			format: m.fh_hostname_format(),
			example: 'app01.example.com',
			rules: []
		};
	return null;
}

export function fieldGuide(field: GuideInput): FieldGuide {
	const rule = field.rule ?? {};
	const rules: string[] = [];
	const base = special(field.custom?.id ?? field.name);
	let guide: FieldGuide;
	switch (field.kind) {
		case 'number': {
			const range =
				rule.min !== undefined && rule.max !== undefined
					? ` ${fmt(rule.min)}–${fmt(rule.max)}`
					: rule.min !== undefined
						? ` ≥ ${fmt(rule.min)}`
						: rule.max !== undefined
							? ` ≤ ${fmt(rule.max)}`
							: '';
			guide = base ?? { badge: `${m.ft_number()}${range}`, format: m.fh_number_format(), rules };
			if (base && range && !base.badge.includes('–')) guide.badge += range;
			break;
		}
		case 'date':
			guide = { badge: m.ft_date(), format: 'YYYY-MM-DD', example: '2026-12-31', rules };
			break;
		case 'email':
			guide = { badge: m.ft_email(), format: m.fh_email_format(), example: 'name@example.com', rules };
			break;
		case 'url':
			guide = { badge: m.ft_url(), format: m.fh_url_format(), example: 'https://example.com/page', rules };
			break;
		case 'textarea':
			guide = { badge: m.ft_textarea(), rules };
			break;
		case 'select':
			guide = { badge: m.ft_select(), format: m.fh_select_format(), rules };
			break;
		case 'multiselect':
		case 'm2m':
		case 'codenames':
			guide = { badge: m.ft_multiselect(), format: m.fh_multi_format(), rules };
			break;
		case 'fk':
			guide =
				field.custom?.type === 'file'
					? { badge: m.ft_file(), format: m.fh_file_format(), rules }
					: { badge: m.ft_link(), format: m.fh_link_format(), rules };
			break;
		case 'checkbox':
			guide = { badge: m.ft_toggle(), rules };
			break;
		case 'references':
			guide = { badge: m.fh_references(), format: 'CVE-YYYY-NNNN', example: 'CVE-2026-12345', rules };
			break;
		case 'evidenceRefs':
			guide = { badge: m.fh_evidence_refs(), format: m.fh_evidence_refs_format(), rules };
			break;
		case 'password':
			guide = { badge: m.fh_password(), format: m.fh_password_format(), rules };
			break;
		default:
			guide = base ?? { badge: m.fh_string(), rules };
	}
	guide.rules = rules;
	if (field.required) rules.push(m.fh_required());
	const lengthy = ['text', 'textarea', 'email', 'url', 'password'].includes(field.kind);
	const counted = ['multiselect', 'm2m'].includes(field.kind);
	if (lengthy || counted) {
		const max = rule.max ?? (lengthy ? field.maxLength : undefined);
		if (rule.min !== undefined && max !== undefined)
			rules.push(
				counted ? m.fh_count_between({ min: rule.min, max }) : m.fh_length_between({ min: rule.min, max })
			);
		else if (rule.min !== undefined)
			rules.push(counted ? m.fh_count_min({ min: rule.min }) : m.fh_length_min({ min: rule.min }));
		else if (max !== undefined) rules.push(counted ? m.fh_count_max({ max }) : m.fh_length_max({ max }));
	}
	if (rule.regex) rules.push(rule.message || m.fh_pattern({ pattern: rule.regex }));
	else if (rule.message && field.kind === 'number') rules.push(rule.message);
	if (field.placeholder) guide.example = field.placeholder;
	return guide;
}
