import type { UrlModel } from '#lib/utils/crud.ts';

/** R3-3: the parts of an EBIOS RM study, in workshop order; `key` names the study page's create action. */
export const PARTS = [
	{ key: 'fe', urlModel: 'feared-events', model: 'fearedevent', workshop: 1 },
	{ key: 'ro', urlModel: 'ro-to', model: 'roto', workshop: 2 },
	{ key: 'sh', urlModel: 'stakeholders', model: 'stakeholder', workshop: 3 },
	{ key: 'ss', urlModel: 'strategic-scenarios', model: 'strategicscenario', workshop: 3 },
	{ key: 'os', urlModel: 'operational-scenarios', model: 'operationalscenario', workshop: 4 }
] as const satisfies readonly { key: string; urlModel: UrlModel; model: string; workshop: number }[];

export type PartKey = (typeof PARTS)[number]['key'];
