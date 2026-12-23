import { describe, expect, it } from 'vitest';
import { shouldAutoStart, stepsFor, TOUR_STEPS, TOUR_STORAGE } from '../src/lib/utils/tour.ts';

function storage(values: Record<string, string> = {}): Storage {
	return {
		getItem: (k: string) => values[k] ?? null,
		setItem: (k: string, v: string) => void (values[k] = v),
		removeItem: (k: string) => void delete values[k],
		clear: () => undefined,
		key: () => null,
		length: 0
	};
}

describe('product tour', () => {
	it('has 6 to 8 steps and covers the requested areas', () => {
		expect(TOUR_STEPS.length).toBeGreaterThanOrEqual(6);
		expect(TOUR_STEPS.length).toBeLessThanOrEqual(8);
		expect(TOUR_STEPS.map((s) => s.id)).toEqual([
			'welcome',
			'nav',
			'add',
			'field-help',
			'customizer',
			'api-hub',
			'third-party',
			'dashboard'
		]);
	});

	it('leaves out the admin-only steps for other roles', () => {
		const admin = stepsFor({
			permissions: { change_formschema: ['r'], view_connection: ['r'], view_vendor: ['d'] }
		});
		expect(admin.map((s) => s.id)).toContain('customizer');
		const reader = stepsFor({ permissions: { view_vendor: ['d'] } });
		expect(reader.map((s) => s.id)).not.toContain('customizer');
		expect(reader.map((s) => s.id)).not.toContain('api-hub');
		expect(reader.map((s) => s.id)).toContain('third-party');
		expect(stepsFor({ permissions: {} }).length).toBe(5);
	});

	it('starts by itself only until it was completed, here or on the server', () => {
		expect(shouldAutoStart({ preferences: {} }, storage())).toBe(true);
		expect(shouldAutoStart({ preferences: { tour_completed: true } }, storage())).toBe(false);
		expect(shouldAutoStart({ preferences: {} }, storage({ [TOUR_STORAGE]: '1' }))).toBe(false);
	});
});
