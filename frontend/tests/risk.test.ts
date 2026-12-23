/** AT-FE-RISKPREVIEW (LG-20): the live preview uses the server's rule, on the same 30-row fixture. */
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import type { MatrixDefinition } from '../src/lib/components/RiskMatrixGrid.svelte';
import { levelId, levelOf, residualAboveCurrent, toneOf } from '../src/lib/utils/risk.ts';

const fixture = JSON.parse(
	// Vitest runs from frontend/; the fixture is the backend's (docs/05 LG-20).
	readFileSync(resolve(process.cwd(), '../backend/core/tests/fixtures/risk_lg20.json'), 'utf-8')
) as {
	definition: MatrixDefinition;
	rows: { p: number; i: number; level?: number; valid?: boolean }[];
};

describe('risk preview', () => {
	const valid = fixture.rows.filter((r) => r.valid !== false);

	it('matches the 25 cells and the not-rated rows of the shared fixture', () => {
		expect(fixture.rows).toHaveLength(30);
		for (const row of valid) expect(levelId(fixture.definition, row.p, row.i)).toBe(row.level);
	});

	it('names the level from the matrix', () => {
		expect(levelOf(fixture.definition, 4, 4)?.name).toBe('Critical');
		expect(levelOf(fixture.definition, 2, 3)?.name).toBe('High');
		expect(levelOf(fixture.definition, -1, 3)).toBeNull();
	});

	it('spreads levels over the four colour pairs', () => {
		expect([0, 1, 2, 3].map((id) => toneOf({ id, levels_count: 4 }))).toEqual([
			'low',
			'medium',
			'high',
			'critical'
		]);
		expect([0, 1, 2].map((id) => toneOf({ id, levels_count: 3 }))).toEqual(['low', 'high', 'critical']);
		expect(toneOf(null)).toBe('none');
	});

	it('warns only when residual is above current and both are rated', () => {
		expect(residualAboveCurrent(1, 3)).toBe(true);
		expect(residualAboveCurrent(3, 1)).toBe(false);
		expect(residualAboveCurrent(-1, 3)).toBe(false);
	});
});
