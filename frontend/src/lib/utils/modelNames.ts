/** API model names → the words the interface uses (translated through the registry). */
import { m } from '#lib/paraglide/messages.js';
import { REGISTRY, URL_MODELS } from './crud.ts';

/** Internal rows a user never manages (the folder closure table). */
const HIDDEN = new Set(['folder ancestors', 'folderancestor']);

const EXTRA: Record<string, () => string> = {
	personalaccesstoken: () => m.tokens_title(),
	'personal access tokens': () => m.tokens_title(),
	globalsettings: () => m.settings_general(),
	featureflags: () => m.settings_feature_flags(),
	storedlibrary: () => m.nav_libraries(),
	'stored libraries': () => m.nav_libraries(),
	loadedlibrary: () => m.model_loadedlibrary_plural(),
	'loaded libraries': () => m.model_loadedlibrary_plural(),
	requirementnode: () => m.model_requirementnode_plural(),
	'requirement nodes': () => m.model_requirementnode_plural()
};

function key(name: string): string {
	return name.toLowerCase().replace(/[\s_-]/g, '');
}

/** `perimeter`, `perimeters`, `role assignments` … → "Perimeters", "Role assignments". */
export function modelLabel(name: string): string | null {
	if (HIDDEN.has(name.toLowerCase())) return null;
	const k = key(name);
	for (const u of URL_MODELS) {
		const def = REGISTRY[u];
		if (k === def.model || k === `${def.model}s` || k === key(u)) return def.plural();
	}
	return EXTRA[name.toLowerCase()]?.() ?? EXTRA[k]?.() ?? name;
}

const ACTIONS: Record<string, () => string> = {
	create: () => m.audit_create(),
	update: () => m.audit_update(),
	delete: () => m.audit_delete(),
	access: () => m.audit_access()
};

export function auditAction(action: string): string {
	return ACTIONS[action.toLowerCase()]?.() ?? action;
}
