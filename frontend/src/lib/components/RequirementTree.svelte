<script lang="ts" module>
	export interface TreeNode {
		id: string;
		urn: string;
		ref_id: string;
		name: string;
		description: string;
		assessable: boolean;
		depth: number;
		implementation_groups: string[] | null;
		children: TreeNode[];
	}
</script>

<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	import RequirementTree from './RequirementTree.svelte';

	/** A framework's requirement nodes in file order (FR-LIB-09): sections, then their requirements. */
	let {
		nodes,
		groups = {},
		level = 0
	}: {
		nodes: TreeNode[];
		/** Implementation group ref_id → its display name. */
		groups?: Record<string, string>;
		level?: number;
	} = $props();

	/** Long text (a law's article, a control statement) shows three lines until it is opened. */
	const LONG = 280;
	let open = $state<Record<string, boolean>>({});

	const title = (node: TreeNode) => [node.ref_id, node.name].filter(Boolean).join(' ');
	const groupNames = (node: TreeNode) => (node.implementation_groups ?? []).map((g) => groups[g] ?? g);
</script>

<ul class={level > 0 ? 'pl-4' : ''}>
	{#each nodes as node (node.id)}
		<li class="border-b border-border last:border-0">
			{#if !node.assessable && level === 0}
				<h3 class="bg-page px-4 py-3 text-sm font-semibold text-text">{title(node)}</h3>
			{:else}
				<div class="flex flex-col gap-1 px-4 py-3 sm:flex-row sm:items-start sm:gap-3">
					<div class="min-w-0 flex-1">
						<p class="text-sm text-text {node.assessable ? '' : 'font-semibold'}">
							{#if node.ref_id}<span class="font-medium">{node.ref_id}</span>{/if}
							{node.name}
						</p>
						{#if node.description}
							{const long = $derived(node.description.length > LONG)}
							<p
								id="desc-{node.id}"
								class="mt-1 text-sm whitespace-pre-line text-text-muted {long && !open[node.id]
									? 'line-clamp-3'
									: ''}"
							>
								{node.description}
							</p>
							{#if long}
								<button
									type="button"
									class="link mt-1 text-sm"
									aria-expanded={!!open[node.id]}
									aria-controls="desc-{node.id}"
									onclick={() => (open[node.id] = !open[node.id])}
								>
									{open[node.id] ? m.req_show_less() : m.req_show_more()}
								</button>
							{/if}
						{/if}
					</div>
					{#if groupNames(node).length}
						<p class="sr-only">{m.ig_label({ groups: groupNames(node).join(', ') })}</p>
						<ul class="flex flex-wrap gap-1" aria-hidden="true">
							{#each groupNames(node) as group (group)}
								<li
									class="inline-flex h-7 items-center rounded-sm bg-primary-subtle px-2 text-sm text-primary-hover"
								>
									{group}
								</li>
							{/each}
						</ul>
					{/if}
				</div>
			{/if}
			{#if node.children.length}
				<RequirementTree nodes={node.children} {groups} level={level + 1} />
			{/if}
		</li>
	{/each}
</ul>
