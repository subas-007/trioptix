import { describe, expect, it } from 'vitest';
import {
	autoMap,
	bodyLines,
	connectionStatus,
	draftOf,
	highlight,
	payloadOf,
	sampleText,
	ticketConfigOf,
	type Connection,
	type TargetField
} from '../src/lib/utils/integrations.ts';

const FIELDS: TargetField[] = [
	{ id: 'folder', label: 'Domain', kind: 'related', required: true, custom: false },
	{ id: 'name', label: 'Name', kind: 'text', required: true, custom: false },
	{ id: 'cvss_score', label: 'CVSS score', kind: 'number', required: false, custom: false },
	{ id: 'detected_at', label: 'Detected', kind: 'date', required: false, custom: false },
	{ id: 'custom_fields.scanner_id', label: 'Scanner ID', kind: 'text', required: false, custom: true }
];

const CONN: Connection = {
	id: 'c1',
	name: ' Scanner ',
	kind: 'import',
	ticket_config: {},
	module: 'vulnerabilities',
	target_folder: { id: 'd1', str: 'Corp' },
	enabled: true,
	base_url: 'https://api.example.com/v1 ',
	method: 'GET',
	auth_type: 'api_key',
	auth_config: { header_name: 'X-Key', username: 'stale' },
	headers: [
		{ name: 'X-Tenant', value: 'acme', secret: false },
		{ name: ' ', value: '', secret: false }
	],
	body: 'ignored for GET',
	polling_minutes: 60,
	verify_tls: true,
	records_path: 'data',
	mapping: [{ source: 'title', target: 'name', transform: 'none', default: '' }],
	match_on: 'name',
	secrets_set: { api_key: '••••abcd' },
	last_test: null,
	last_import: null
};

describe('integration hub helpers', () => {
	it('derives the list status from the last dry run', () => {
		expect(connectionStatus({ enabled: true, last_test: null })).toBe('untested');
		expect(connectionStatus({ enabled: false, last_test: null })).toBe('disabled');
		const at = '2026-12-23T10:00:00Z';
		expect(connectionStatus({ enabled: true, last_test: { at, ok: true, status: 200, latency_ms: 5 } })).toBe(
			'ok'
		);
		expect(
			connectionStatus({ enabled: true, last_test: { at, ok: false, status: 401, latency_ms: 5 } })
		).toBe('failing');
	});

	it('auto-maps keys by field id or label, on the last part of the path, once per field', () => {
		const rules = autoMap(['host.name', 'cvss-score', 'Detected', 'scanner_id', 'folder'], FIELDS, [
			{ source: 'title', target: 'name', transform: 'none', default: '' }
		]);
		expect(rules.map((r) => [r.source, r.target, r.transform])).toEqual([
			['title', 'name', 'none'],
			['cvss-score', 'cvss_score', 'number'],
			['Detected', 'detected_at', 'date'],
			['scanner_id', 'custom_fields.scanner_id', 'none']
		]);
	});

	it('sends only what the chosen authentication uses, and drops empty rows', () => {
		const draft = draftOf(CONN);
		draft.mapping.push({ source: 'x', target: '', transform: 'none', default: '' });
		draft.secrets.api_key = 'new-key';
		const body = payloadOf(draft);
		expect(body.name).toBe('Scanner');
		expect(body.base_url).toBe('https://api.example.com/v1');
		expect(body.auth_config).toEqual({ header_name: 'X-Key' });
		expect(body.headers).toEqual([{ name: 'X-Tenant', value: 'acme', secret: false }]);
		expect(body.mapping).toHaveLength(1);
		expect(body.body).toBe('');
		expect(body.secrets).toEqual({ api_key: 'new-key' });
		expect(body).not.toHaveProperty('secrets_set');
	});

	it('pretty-prints JSON and highlights matches, case ignored', () => {
		expect(bodyLines('{"a":[1]}', true)).toEqual(['{', '  "a": [', '    1', '  ]', '}']);
		expect(bodyLines('not json', true)).toEqual(['not json']);
		expect(bodyLines('', true)).toEqual([]);
		expect(highlight('Severity: HIGH, high', 'high')).toEqual([
			{ text: 'Severity: ', hit: false },
			{ text: 'HIGH', hit: true },
			{ text: ', ', hit: false },
			{ text: 'high', hit: true }
		]);
		expect(highlight('abc', '')).toEqual([{ text: 'abc', hit: false }]);
	});

	it('sends ticket settings for ticket connections only (R3-4)', () => {
		expect(payloadOf(draftOf(CONN))).not.toHaveProperty('ticket_config');
		expect(payloadOf(draftOf(CONN))).not.toHaveProperty('ticket');
		const jira = draftOf({ ...CONN, kind: 'jira', ticket_config: { project_key: 'SEC' } });
		expect(jira.ticket.issue_type).toBe('Task');
		jira.ticket.project_key = ' OPS ';
		expect(payloadOf(jira, 'jira').ticket_config).toEqual({
			project_key: 'OPS',
			issue_type: 'Task',
			activate_control: false
		});
		const sn = draftOf({ ...CONN, kind: 'servicenow', ticket_config: { table: 'incident' } });
		sn.ticket.done = 'Resolved, , Closed ';
		sn.ticket.activate_control = true;
		expect(ticketConfigOf('servicenow', sn.ticket)).toEqual({
			table: 'incident',
			done_statuses: ['Resolved', 'Closed'],
			activate_control: true
		});
	});

	it('shortens sample values', () => {
		expect(sampleText(null)).toBe('—');
		expect(sampleText({ a: 1 })).toBe('{"a":1}');
		expect(sampleText('x'.repeat(80))).toHaveLength(58);
	});
});
