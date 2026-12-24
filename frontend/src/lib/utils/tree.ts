/** The audit requirement tree as `GET /compliance-assessments/{id}/tree/` returns it (FR-CMP-10). */
export interface AuditTreeNode {
	id: string;
	ref_id: string;
	name: string;
	assessable: boolean;
	depth: number;
	implementation_groups: string[] | null;
	assessment: {
		id: string;
		result: string;
		status: string;
		score: number | null;
		is_scored: boolean;
		selected: boolean;
		review_state: string;
		/** R2-5: the result was inferred from another audit and not yet set by hand. */
		inferred?: boolean;
	} | null;
	children: AuditTreeNode[];
}

/** A top-level section and every node under it, in file order, with its nesting level. */
export interface AuditSection {
	node: AuditTreeNode;
	rows: { node: AuditTreeNode; level: number }[];
}

export function sections(roots: AuditTreeNode[]): AuditSection[] {
	return roots.map((root) => {
		const rows: AuditSection['rows'] = [];
		const walk = (nodes: AuditTreeNode[], level: number) => {
			for (const node of nodes) {
				rows.push({ node, level });
				walk(node.children, level + 1);
			}
		};
		walk(root.children, 0);
		return { node: root, rows };
	});
}
