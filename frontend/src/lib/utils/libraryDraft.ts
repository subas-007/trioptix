/**
 * R3-6 library builder: the draft's document (the structure of a library file) and the pure
 * operations of its requirement tree. Nodes are kept in document order with each node after its
 * parent, so the list is always valid as written (`parent_urn` before its children).
 */

export interface DraftNode {
	urn: string;
	parent_urn?: string;
	assessable: boolean;
	ref_id?: string;
	name?: string;
	description?: string;
	implementation_groups?: string[];
	reference_controls?: string[];
	threats?: string[];
	depth?: number;
	[key: string]: unknown;
}

export interface DraftObject {
	urn: string;
	ref_id?: string;
	name: string;
	description?: string;
	[key: string]: unknown;
}

export interface ScaleItem {
	id: number;
	name: string;
	abbreviation?: string;
	description?: string;
	hexcolor?: string;
}

export interface DraftMatrix {
	urn: string;
	ref_id?: string;
	name: string;
	probability: ScaleItem[];
	impact: ScaleItem[];
	risk: ScaleItem[];
	grid: number[][];
	[key: string]: unknown;
}

export interface DraftFramework {
	urn: string;
	ref_id?: string;
	name: string;
	description?: string;
	implementation_groups_definition?: { ref_id: string; name: string; description?: string }[];
	requirement_nodes: DraftNode[];
	[key: string]: unknown;
}

export interface DraftContent {
	urn: string;
	locale: string;
	ref_id: string;
	name: string;
	description?: string;
	copyright?: string;
	version: number;
	provider?: string;
	packager?: string;
	objects: {
		framework?: DraftFramework;
		reference_controls?: DraftObject[];
		threats?: DraftObject[];
		risk_matrix?: DraftMatrix[];
		[key: string]: unknown;
	};
	[key: string]: unknown;
}

export interface LibraryDraft {
	id: string;
	name: string;
	content: DraftContent;
	based_on: { id: string; str: string } | null;
	errors: string[];
	next_version: number | null;
	published: { id: string; version: number; created_at: string }[];
	updated_at: string;
}

const parentOf = (n: DraftNode) => n.parent_urn ?? null;

/** The index after the last descendant of the node at `i`. */
export function subtreeEnd(nodes: DraftNode[], i: number): number {
	const inside = new Set([nodes[i]!.urn]);
	let j = i + 1;
	while (j < nodes.length && inside.has(parentOf(nodes[j]!) ?? '')) {
		inside.add(nodes[j]!.urn);
		j += 1;
	}
	return j;
}

/** Each node with its depth (1 for a top-level node), in document order. */
export function withDepth(nodes: DraftNode[]): { node: DraftNode; depth: number; index: number }[] {
	const depth = new Map<string, number>();
	return nodes.map((node, index) => {
		const parent = parentOf(node);
		const d = parent ? (depth.get(parent) ?? 0) + 1 : 1;
		depth.set(node.urn, d);
		return { node, depth: d, index };
	});
}

function siblings(nodes: DraftNode[], i: number): number[] {
	const parent = parentOf(nodes[i]!);
	return nodes.flatMap((n, j) => (parentOf(n) === parent ? [j] : []));
}

/** A new node's URN: the framework's, as a requirement node, with the next free number. */
export function nextUrn(frameworkUrn: string, nodes: DraftNode[]): string {
	const base = frameworkUrn.replace(':risk:framework:', ':risk:req_node:');
	const used = new Set(nodes.map((n) => n.urn));
	let n = nodes.length + 1;
	while (used.has(`${base}:${n}`)) n += 1;
	return `${base}:${n}`;
}

/** A child at the end of `parentUrn`'s children (or at the end of the top level). */
export function addChild(nodes: DraftNode[], parentUrn: string | null, node: DraftNode): DraftNode[] {
	const child = { ...node, ...(parentUrn ? { parent_urn: parentUrn } : {}) };
	if (!parentUrn) delete child.parent_urn;
	if (!parentUrn) return [...nodes, child];
	const i = nodes.findIndex((n) => n.urn === parentUrn);
	if (i < 0) return nodes;
	const end = subtreeEnd(nodes, i);
	return [...nodes.slice(0, end), child, ...nodes.slice(end)];
}

/** A sibling right after `urn` and its descendants. */
export function addAfter(nodes: DraftNode[], urn: string, node: DraftNode): DraftNode[] {
	const i = nodes.findIndex((n) => n.urn === urn);
	if (i < 0) return nodes;
	const sibling: DraftNode = { ...node };
	const parent = parentOf(nodes[i]!);
	if (parent) sibling.parent_urn = parent;
	else delete sibling.parent_urn;
	const end = subtreeEnd(nodes, i);
	return [...nodes.slice(0, end), sibling, ...nodes.slice(end)];
}

/** The node and everything under it. */
export function remove(nodes: DraftNode[], urn: string): DraftNode[] {
	const i = nodes.findIndex((n) => n.urn === urn);
	if (i < 0) return nodes;
	return [...nodes.slice(0, i), ...nodes.slice(subtreeEnd(nodes, i))];
}

/** Swap the node (with its descendants) with the previous or next sibling (with theirs). */
export function move(nodes: DraftNode[], urn: string, by: -1 | 1): DraftNode[] {
	const i = nodes.findIndex((n) => n.urn === urn);
	if (i < 0) return nodes;
	const sibs = siblings(nodes, i);
	const k = sibs.indexOf(i) + by;
	if (k < 0 || k >= sibs.length) return nodes;
	const [first, second] = by < 0 ? [sibs[k]!, i] : [i, sibs[k]!];
	const firstEnd = subtreeEnd(nodes, first);
	const secondEnd = subtreeEnd(nodes, second);
	return [
		...nodes.slice(0, first),
		...nodes.slice(second, secondEnd),
		...nodes.slice(firstEnd, second),
		...nodes.slice(first, firstEnd),
		...nodes.slice(secondEnd)
	];
}

/** Make the node the last child of its previous sibling. */
export function indent(nodes: DraftNode[], urn: string): DraftNode[] {
	const i = nodes.findIndex((n) => n.urn === urn);
	if (i < 0) return nodes;
	const sibs = siblings(nodes, i);
	const k = sibs.indexOf(i);
	if (k <= 0) return nodes;
	// The node already follows its previous sibling's subtree, so only its parent changes.
	return nodes.map((n, j) => (j === i ? { ...n, parent_urn: nodes[sibs[k - 1]!]!.urn } : n));
}

/** Make the node a sibling of its parent, right after it (and after the parent's other children). */
export function outdent(nodes: DraftNode[], urn: string): DraftNode[] {
	const i = nodes.findIndex((n) => n.urn === urn);
	const parentUrn = i >= 0 ? parentOf(nodes[i]!) : null;
	if (i < 0 || !parentUrn) return nodes;
	const p = nodes.findIndex((n) => n.urn === parentUrn);
	const moved = nodes.slice(i, subtreeEnd(nodes, i));
	const rest = [...nodes.slice(0, i), ...nodes.slice(subtreeEnd(nodes, i))];
	const grand = parentOf(nodes[p]!);
	const head = { ...moved[0]!, ...(grand ? { parent_urn: grand } : {}) };
	if (!grand) delete head.parent_urn;
	const pAt = rest.findIndex((n) => n.urn === parentUrn);
	const end = subtreeEnd(rest, pAt);
	return [...rest.slice(0, end), head, ...moved.slice(1), ...rest.slice(end)];
}

/** An object URN for the library: `urn:<org>:risk:<kind>:<library id>:<key>`. */
export function objectUrn(libraryUrn: string, kind: 'reference_control' | 'threat', key: string): string {
	const base = libraryUrn.replace(':risk:library:', `:risk:${kind}:`);
	const clean =
		key
			.toLowerCase()
			.replace(/[^a-z0-9._-]+/g, '-')
			.replace(/^-+|-+$/g, '') || 'item';
	return `${base}:${clean}`;
}

const LEVELS = ['Very low', 'Low', 'Medium', 'High', 'Very high'];

/**
 * The document as it is saved: text left empty is left out, as a file written by hand would, so
 * a blank optional field is not saved as "" and a blank required one is named as missing.
 */
export function compact<T>(value: T): T {
	if (Array.isArray(value)) return value.map((v) => compact(v)) as T;
	if (value && typeof value === 'object') {
		const out: Record<string, unknown> = {};
		for (const [k, v] of Object.entries(value)) if (v !== '' && v !== undefined) out[k] = compact(v);
		return out as T;
	}
	return value;
}

/** A square risk matrix of `size` steps: risk follows the sum of probability and impact. */
export function defaultMatrix(libraryUrn: string, name: string, size: 3 | 4 | 5): DraftMatrix {
	const names =
		size === 3 ? ['Low', 'Medium', 'High'] : size === 4 ? ['Low', 'Medium', 'High', 'Very high'] : LEVELS;
	const scale = () => names.map((n, id) => ({ id, name: n }));
	return {
		urn: libraryUrn.replace(':risk:library:', ':risk:matrix:'),
		ref_id: `${size}x${size}`,
		name,
		probability: scale(),
		impact: scale(),
		risk: scale(),
		grid: names.map((_, p) => names.map((_, i) => Math.floor((p + i) / 2)))
	};
}
