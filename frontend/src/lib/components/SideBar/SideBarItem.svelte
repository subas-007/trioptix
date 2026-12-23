<script lang="ts">
	import { isCurrent, type NavItem } from '#lib/utils/navData.ts';
	import { NAV_ICONS } from './icons.ts';

	let { item, pathname, mini = false }: { item: NavItem; pathname: string; mini?: boolean } = $props();
	const current = $derived(isCurrent(item.href, pathname));
	const Icon = $derived(NAV_ICONS[item.href]);
</script>

<li>
	<!-- In the icons-only menu the text stays as the link's name; the tooltip shows it on hover. -->
	<a
		href={item.href}
		aria-current={current ? 'page' : undefined}
		title={mini ? item.label() : undefined}
		class={['nav-link', current && 'nav-link-current', mini && 'justify-center px-0']}
	>
		{#if Icon}
			<Icon aria-hidden="true" class="size-4 shrink-0" />
		{:else}
			<span aria-hidden="true" class="size-4 shrink-0"></span>
		{/if}
		<span class={mini ? 'sr-only' : 'truncate'}>{item.label()}</span>
	</a>
</li>
