/**
 * API integration hub (release 2, request 4): the shapes the API returns, and the pure helpers the
 * hub's pages use (auto-mapping, the JSON viewer's search, the payload a save sends).
 */
import type { Choice, Ref } from '#lib/types.ts';

export type AuthType = 'none' | 'bearer' | 'api_key' | 'basic' | 'oauth2';
/** R3-4: a connection imports records, or opens tickets in Jira or ServiceNow. */
export type ConnectionKind = 'import' | 'jira' | 'servicenow';
export const TICKET_KINDS: ConnectionKind[] = ['jira', 'servicenow'];

/** What the API keeps for a ticket connection (Jira: project and issue type; ServiceNow: table). */
export interface TicketConfig {
	project_key?: string;
	issue_type?: string;
	table?: string;
	done_statuses?: string[];
	activate_control?: boolean;
}

/** The check of a ticket connection: can tickets be opened with these settings? */
export interface TicketCheck {
	ok: boolean;
	message: string;
}
export const AUTH_TYPES: AuthType[] = ['none', 'bearer', 'api_key', 'basic', 'oauth2'];
export const TRANSFORMS = [
	'none',
	'trim',
	'lowercase',
	'uppercase',
	'number',
	'date',
	'boolean',
	'default'
] as const;
export type Transform = (typeof TRANSFORMS)[number];
/** Minutes; 0 = manual only. Stored for a scheduler; this release imports on demand. */
export const POLLING = [0, 15, 60, 360, 1440] as const;

export interface Header {
	name: string;
	value: string;
	secret: boolean;
}

export interface Rule {
	source: string;
	target: string;
	transform: Transform;
	default: string;
}

export interface LastTest {
	at: string;
	ok: boolean;
	status: number | null;
	latency_ms: number | null;
}

export interface ImportResult {
	at: string;
	total: number;
	skipped: number;
	created: number;
	updated: number;
	failed: number;
	errors: { row: number; key: unknown; errors: unknown }[];
}

export interface Connection {
	id: string;
	name: string;
	kind: ConnectionKind;
	ticket_config: TicketConfig;
	module: string;
	target_folder: Ref;
	enabled: boolean;
	base_url: string;
	method: 'GET' | 'POST';
	auth_type: AuthType;
	auth_config: Record<string, string>;
	headers: Header[];
	body: string;
	polling_minutes: number;
	verify_tls: boolean;
	records_path: string;
	mapping: Rule[];
	match_on: string;
	secrets_set: Record<string, string>;
	last_test: LastTest | null;
	last_import: ImportResult | null;
}

export interface TargetField {
	id: string;
	label: string;
	kind: string;
	required: boolean;
	custom: boolean;
	options?: Choice[];
}

export interface Targets {
	categories: { key: string; module: string }[];
	modules: { module: string; fields: TargetField[] }[];
	transforms: string[];
	max_records: number;
}

export interface Diagnostic {
	level: 'error' | 'warning' | 'info' | 'ok';
	code: string;
	message: string;
}

export interface TestReport {
	ok: boolean;
	status: number | null;
	latency_ms: number | null;
	request: { method?: string; url?: string; headers?: Record<string, string> };
	response_headers: Record<string, string>;
	body: string;
	body_truncated: boolean;
	is_json: boolean;
	diagnostics: Diagnostic[];
	records: number | null;
	sample_keys: string[];
	mapping_check: { source: string; target: string; found: boolean; sample: unknown }[];
	preview: Record<string, unknown>[];
}

/** The status a connection shows in lists: from its last dry run. */
export function connectionStatus(
	c: Pick<Connection, 'enabled' | 'last_test'>
): 'disabled' | 'untested' | 'ok' | 'failing' {
	if (!c.enabled) return 'disabled';
	if (!c.last_test) return 'untested';
	return c.last_test.ok ? 'ok' : 'failing';
}

/** The secret each authentication type needs, by its key in `secrets`. */
export function secretKeyOf(auth: AuthType): string | null {
	return { none: null, bearer: 'token', api_key: 'api_key', basic: 'password', oauth2: 'client_secret' }[
		auth
	];
}

const norm = (s: string) => s.toLowerCase().replace(/[^a-z0-9]/g, '');

/**
 * A rule for each target field the sample has a key for: by id or label, on the key's last part
 * (`host.ip_address` → `ip_address`). Rules already there are kept; a target is used once.
 */
export function autoMap(keys: string[], fields: TargetField[], current: Rule[]): Rule[] {
	const used = new Set(current.map((r) => r.target));
	const out = [...current];
	for (const field of fields) {
		if (used.has(field.id) || field.id === 'folder') continue;
		const names = new Set([norm(field.id.replace(/^custom_fields\./, '')), norm(field.label)]);
		const key = keys.find((k) => names.has(norm(k.split('.').pop() ?? k)));
		if (!key) continue;
		const transform: Transform =
			field.kind === 'date' || field.kind === 'datetime'
				? 'date'
				: field.kind === 'number'
					? 'number'
					: 'none';
		out.push({ source: key, target: field.id, transform, default: '' });
		used.add(field.id);
	}
	return out;
}

/** The body as numbered, pretty-printed lines (JSON indented, anything else as sent). */
export function bodyLines(body: string, isJson: boolean): string[] {
	if (!body) return [];
	if (isJson) {
		try {
			return JSON.stringify(JSON.parse(body), null, 2).split('\n');
		} catch {
			/* shown as sent */
		}
	}
	return body.split('\n');
}

/** Pieces of a line, with the matches of `query` (case ignored) marked, for highlighting. */
export function highlight(line: string, query: string): { text: string; hit: boolean }[] {
	if (!query) return [{ text: line, hit: false }];
	const lower = line.toLowerCase();
	const q = query.toLowerCase();
	const out: { text: string; hit: boolean }[] = [];
	let from = 0;
	for (let at = lower.indexOf(q); at !== -1; at = lower.indexOf(q, from)) {
		if (at > from) out.push({ text: line.slice(from, at), hit: false });
		out.push({ text: line.slice(at, at + q.length), hit: true });
		from = at + q.length;
	}
	if (from < line.length) out.push({ text: line.slice(from), hit: false });
	return out;
}

export interface Draft {
	name: string;
	enabled: boolean;
	target_folder: string;
	base_url: string;
	method: 'GET' | 'POST';
	body: string;
	auth_type: AuthType;
	auth_config: Record<string, string>;
	headers: Header[];
	polling_minutes: number;
	verify_tls: boolean;
	records_path: string;
	mapping: Rule[];
	match_on: string;
	/** Ticket connections only; done states as typed, one list separated by commas. */
	ticket: { project_key: string; issue_type: string; table: string; done: string; activate_control: boolean };
	/** Typed in this session only: a value sets the secret, null clears it, absent keeps it. */
	secrets: Record<string, string | null>;
}

export function draftOf(c: Connection): Draft {
	return {
		name: c.name,
		enabled: c.enabled,
		target_folder: c.target_folder.id,
		base_url: c.base_url,
		method: c.method,
		body: c.body,
		auth_type: c.auth_type,
		auth_config: { ...c.auth_config },
		headers: c.headers.map((h) => ({ ...h })),
		polling_minutes: c.polling_minutes,
		verify_tls: c.verify_tls,
		records_path: c.records_path,
		mapping: c.mapping.map((r) => ({ ...r })),
		match_on: c.match_on,
		ticket: {
			project_key: c.ticket_config?.project_key ?? '',
			issue_type: c.ticket_config?.issue_type ?? 'Task',
			table: c.ticket_config?.table ?? 'incident',
			done: (c.ticket_config?.done_statuses ?? []).join(', '),
			activate_control: Boolean(c.ticket_config?.activate_control)
		},
		secrets: {}
	};
}

/** What a save or a dry run sends: the draft without empty rows, and only the secrets typed. */
export function payloadOf(d: Draft, kind: ConnectionKind = 'import'): Record<string, unknown> {
	const keep = new Set(AUTH_KEYS[d.auth_type]);
	const { ticket, ...rest } = d;
	return {
		...rest,
		...(kind === 'import' ? {} : { ticket_config: ticketConfigOf(kind, ticket) }),
		name: d.name.trim(),
		base_url: d.base_url.trim(),
		auth_config: Object.fromEntries(
			Object.entries(d.auth_config).filter(([k, v]) => keep.has(k) && v.trim())
		),
		headers: d.headers.filter((h) => h.name.trim()),
		mapping: d.mapping.filter((r) => r.target),
		body: d.method === 'POST' ? d.body : ''
	};
}

/** A ticket connection's settings as the API takes them. */
export function ticketConfigOf(kind: ConnectionKind, t: Draft['ticket']): TicketConfig {
	if (kind === 'jira')
		return {
			project_key: t.project_key.trim(),
			issue_type: t.issue_type.trim() || 'Task',
			activate_control: t.activate_control
		};
	return {
		table: t.table.trim() || 'incident',
		done_statuses: t.done
			.split(',')
			.map((s) => s.trim())
			.filter(Boolean),
		activate_control: t.activate_control
	};
}

/** The non-secret settings each authentication type uses. */
export const AUTH_KEYS: Record<AuthType, string[]> = {
	none: [],
	bearer: [],
	api_key: ['header_name'],
	basic: ['username'],
	oauth2: ['token_url', 'client_id', 'scope']
};

/** A sample value as one short line for the mapper. */
export function sampleText(value: unknown): string {
	if (value === null || value === undefined) return '—';
	const text = typeof value === 'string' ? value : JSON.stringify(value);
	return text.length > 60 ? `${text.slice(0, 57)}…` : text;
}
