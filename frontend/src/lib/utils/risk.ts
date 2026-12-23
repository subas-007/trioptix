/**
 * Risk levels in the browser (Spec §7.8, LG-20). The preview uses the same rule as the server; the
 * saved level is always the one the API returns.
 */
import type { MatrixDefinition, ScaleItem } from '#lib/components/RiskMatrixGrid.svelte';

export const NOT_RATED = -1;
export const STAGES = ['inherent', 'current', 'residual'] as const;
export type Stage = (typeof STAGES)[number];

/** A level as the API names it (`risk_levels.<stage>`). */
export interface RiskLevel {
	id: number;
	name: string;
	abbreviation?: string | null;
	hexcolor?: string | null;
	levels_count: number;
}

/** level(p, i) = −1 when either side is not rated, else grid[p][i]. */
export function levelId(definition: MatrixDefinition, p: number, i: number): number {
	if (p < 0 || i < 0) return NOT_RATED;
	const value = definition.grid[p]?.[i];
	return typeof value === 'number' ? value : NOT_RATED;
}

export function levelOf(definition: MatrixDefinition, p: number, i: number): RiskLevel | null {
	const id = levelId(definition, p, i);
	return levelItem(definition, id);
}

export function levelItem(definition: MatrixDefinition, id: number): RiskLevel | null {
	if (id === NOT_RATED) return null;
	const item: ScaleItem | undefined = definition.risk.find((r) => r.id === id);
	return item ? { ...item, levels_count: definition.risk.length } : null;
}

export const TONES = ['low', 'medium', 'high', 'critical'] as const;
export type Tone = (typeof TONES)[number] | 'none';

/**
 * The theme's colour pair for a level, by its place on its own matrix (docs/12: Low … Critical).
 * A matrix with more or fewer levels is spread over the four pairs; the label is always shown.
 */
export function toneOf(level: Pick<RiskLevel, 'id' | 'levels_count'> | null | undefined): Tone {
	if (!level || level.id < 0) return 'none';
	const n = level.levels_count;
	if (n <= 1) return 'low';
	const index = Math.round((level.id / (n - 1)) * (TONES.length - 1));
	return TONES[Math.min(Math.max(index, 0), TONES.length - 1)] ?? 'none';
}

export const TONE_CLASS: Record<Tone, string> = {
	low: 'bg-low-bg text-low-fg',
	medium: 'bg-medium-bg text-medium-fg',
	high: 'bg-high-bg text-high-fg',
	critical: 'bg-critical-bg text-critical-fg',
	none: 'bg-page text-text-muted'
};

/** WARN_RESIDUAL (LG-20): residual above current, both rated. */
export function residualAboveCurrent(current: number, residual: number): boolean {
	return current !== NOT_RATED && residual !== NOT_RATED && residual > current;
}
