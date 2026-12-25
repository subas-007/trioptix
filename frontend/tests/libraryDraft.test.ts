import { describe, expect, it } from 'vitest';
import {
	addAfter,
	addChild,
	compact,
	defaultMatrix,
	indent,
	move,
	nextUrn,
	objectUrn,
	outdent,
	remove,
	withDepth,
	type DraftNode
} from '../src/lib/utils/libraryDraft.ts';

const n = (urn: string, parent?: string): DraftNode => ({
	urn,
	assessable: true,
	...(parent ? { parent_urn: parent } : {})
});

// a
//   a1
//     a1x
//   a2
// b
const TREE = [n('a'), n('a1', 'a'), n('a1x', 'a1'), n('a2', 'a'), n('b')];
const order = (nodes: DraftNode[]) => nodes.map((x) => x.urn);
const shape = (nodes: DraftNode[]) => withDepth(nodes).map(({ node, depth }) => `${depth}:${node.urn}`);

/** Every node after its parent: the rule the upload checks. */
function valid(nodes: DraftNode[]): boolean {
	const seen = new Set<string>();
	return nodes.every((x) => {
		const ok = !x.parent_urn || seen.has(x.parent_urn);
		seen.add(x.urn);
		return ok;
	});
}

describe('library draft tree (R3-6)', () => {
	it('adds children at the end of their parent, and siblings after a whole subtree', () => {
		expect(order(addChild(TREE, 'a', n('a3')))).toEqual(['a', 'a1', 'a1x', 'a2', 'a3', 'b']);
		expect(order(addChild(TREE, null, n('c')))).toEqual(['a', 'a1', 'a1x', 'a2', 'b', 'c']);
		const after = addAfter(TREE, 'a1', n('new'));
		expect(order(after)).toEqual(['a', 'a1', 'a1x', 'new', 'a2', 'b']);
		expect(after[3]!.parent_urn).toBe('a');
	});

	it('moves a node with its descendants among its siblings', () => {
		expect(order(move(TREE, 'a2', -1))).toEqual(['a', 'a2', 'a1', 'a1x', 'b']);
		expect(order(move(TREE, 'a', 1))).toEqual(['b', 'a', 'a1', 'a1x', 'a2']);
		expect(move(TREE, 'a', -1)).toBe(TREE);
		expect(move(TREE, 'a2', 1)).toBe(TREE);
	});

	it('indents under the previous sibling and outdents after the parent', () => {
		const indented = indent(TREE, 'a2');
		expect(shape(indented)).toEqual(['1:a', '2:a1', '3:a1x', '3:a2', '1:b']);
		expect(indent(TREE, 'a1')).toBe(TREE);
		const out = outdent(TREE, 'a1');
		expect(shape(out)).toEqual(['1:a', '2:a2', '1:a1', '2:a1x', '1:b']);
		expect(outdent(TREE, 'a')).toBe(TREE);
		for (const t of [indented, out, move(TREE, 'a', 1), addAfter(TREE, 'a1x', n('z'))])
			expect(valid(t)).toBe(true);
	});

	it('removes a node with everything under it', () => {
		expect(order(remove(TREE, 'a1'))).toEqual(['a', 'a2', 'b']);
		expect(order(remove(TREE, 'a'))).toEqual(['b']);
	});

	it('names new objects within the library', () => {
		expect(nextUrn('urn:custom:risk:framework:sb', [n('urn:custom:risk:req_node:sb:2')])).toBe(
			'urn:custom:risk:req_node:sb:3'
		);
		expect(objectUrn('urn:custom:risk:library:sb', 'reference_control', 'MFA / 2FA')).toBe(
			'urn:custom:risk:reference_control:sb:mfa-2fa'
		);
		const matrix = defaultMatrix('urn:custom:risk:library:sb', 'Matrix', 3);
		expect(matrix.urn).toBe('urn:custom:risk:matrix:sb');
		expect(matrix.grid).toEqual([
			[0, 0, 1],
			[0, 1, 1],
			[1, 1, 2]
		]);
	});
});

describe('compact', () => {
	it('leaves out empty text at every level and keeps the rest', () => {
		const doc = {
			name: 'L',
			description: '',
			objects: { framework: { requirement_nodes: [{ urn: 'u', name: '', assessable: false }] } }
		};
		expect(compact(doc)).toEqual({
			name: 'L',
			objects: { framework: { requirement_nodes: [{ urn: 'u', assessable: false }] } }
		});
	});
});
