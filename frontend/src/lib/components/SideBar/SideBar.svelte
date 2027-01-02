<script lang="ts">
	import ChevronRight from '@lucide/svelte/icons/chevron-right';
	import PanelLeftClose from '@lucide/svelte/icons/panel-left-close';
	import PanelLeftOpen from '@lucide/svelte/icons/panel-left-open';
	import { m } from '#lib/paraglide/messages.js';
	import { groupOpen, type GroupState, type NavGroup, type NavItem } from '#lib/utils/navData.ts';
	import SideBarItem from './SideBarItem.svelte';

	/**
	 * Group names are labels, not headings: the page h1 stays the first heading. Library and
	 * Administration fold away (their button says whether they are open). `mini` shows icons only,
	 * each link still named by its text.
	 */
	let {
		groups,
		footer,
		pathname,
		idPrefix = 'nav',
		mini = false,
		groupState = {},
		onmini,
		ongroup
	}: {
		groups: NavGroup[];
		footer: NavItem[];
		pathname: string;
		idPrefix?: string;
		mini?: boolean;
		groupState?: GroupState;
		/** Absent in the drawer, which has no icons-only mode. */
		onmini?: () => void;
		ongroup: (id: string) => void;
	} = $props();

	const isOpen = (group: NavGroup) => mini || groupOpen(group, groupState, pathname);
</script>

<nav aria-label={m.nav_main()} class="flex h-full flex-col bg-surface" data-tour="nav">
	<a
		href="/analytics"
		class={['flex h-14 shrink-0 items-center border-b border-border', mini ? 'justify-center' : 'px-5']}
	>
		{#if mini}
			<img src="/favicon-32.png" alt="" class="size-6" />
		{:else}
			<span aria-hidden="true" class="brand-logo h-5"></span>
		{/if}
		<span class="sr-only">{m.product_name()}</span>
	</a>

	<div class={['flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto py-4', mini ? 'px-2' : 'px-3']}>
		{#each groups as group (group.id)}
			<section aria-labelledby="{idPrefix}-{group.id}">
				{#if mini}
					<span id="{idPrefix}-{group.id}" class="sr-only">{group.label()}</span>
				{:else if group.collapsible}
					<button
						type="button"
						id="{idPrefix}-{group.id}"
						aria-expanded={isOpen(group)}
						aria-controls="{idPrefix}-{group.id}-items"
						data-tour="nav-group-{group.id}"
						onclick={() => ongroup(group.id)}
						class="group-label flex w-full cursor-pointer items-center justify-between rounded-md hover:text-text"
					>
						{group.label()}
						<ChevronRight
							aria-hidden="true"
							class={['size-3.5 transition-transform', isOpen(group) && 'rotate-90']}
						/>
					</button>
				{:else}
					<span id="{idPrefix}-{group.id}" class="group-label block">{group.label()}</span>
				{/if}
				{#if isOpen(group)}
					<ul id="{idPrefix}-{group.id}-items" class="mt-1 flex flex-col gap-0.5">
						{#each group.items as item, index (item.href)}
							{#if item.section && item.section() !== group.items[index - 1]?.section?.()}
								{#if mini}
									{#if index > 0}<li aria-hidden="true" class="mx-2 my-1 border-t border-border"></li>{/if}
								{:else}
									<li class="px-3 pt-2 pb-0.5 text-xs font-medium text-text-muted">{item.section()}</li>
								{/if}
							{/if}
							<SideBarItem {item} {pathname} {mini} />
						{/each}
					</ul>
				{/if}
			</section>
		{/each}
	</div>

	<ul class={['flex shrink-0 flex-col gap-0.5 border-t border-border py-2', mini ? 'px-2' : 'px-3']}>
		{#each footer as item (item.href)}
			<SideBarItem {item} {pathname} {mini} />
		{/each}
		{#if onmini}
			<li>
				<button
					type="button"
					onclick={onmini}
					title={mini ? m.nav_expand() : undefined}
					class={['nav-link w-full cursor-pointer', mini && 'justify-center px-0']}
				>
					{#if mini}
						<PanelLeftOpen aria-hidden="true" class="size-4 shrink-0" />
						<span class="sr-only">{m.nav_expand()}</span>
					{:else}
						<PanelLeftClose aria-hidden="true" class="size-4 shrink-0" />
						{m.nav_collapse()}
					{/if}
				</button>
			</li>
		{/if}
	</ul>
</nav>
