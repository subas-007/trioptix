/** Evidences (FR-EVD-01…05): registry entry and the display of sizes. */
import { describe, expect, it } from 'vitest';
import { REGISTRY } from '../src/lib/utils/crud.ts';
import { formatBytes } from '../src/lib/utils/format.ts';

describe('evidences', () => {
	it('shows the computed status, flagged when expired, and has the revisions section', () => {
		const def = REGISTRY.evidences;
		const status = def.columns.find((c) => c.field === 'effective_status');
		expect(status?.danger?.field).toBe('is_expired');
		expect(def.revisions).toBe(true);
		expect(def.filters.map((f) => f.field)).toEqual(['folder', 'status', 'expired', 'expiring']);
		expect(REGISTRY['applied-controls'].fields.some((f) => f.name === 'evidences')).toBe(true);
	});

	it('formats file sizes', () => {
		expect(formatBytes(512)).toMatch(/512/);
		expect(formatBytes(2048)).toMatch(/2/);
		expect(formatBytes(5 * 1024 * 1024)).toMatch(/5/);
		expect(formatBytes(null)).toBe('—');
	});
});
