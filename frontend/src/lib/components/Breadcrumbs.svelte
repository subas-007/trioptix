<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';

	import type { Crumb } from '#lib/types.ts';

	let { items }: { items: Crumb[] } = $props();
</script>

{#if items.length}
	<nav aria-label={m.nav_breadcrumb()}>
		<ol class="flex flex-wrap items-center gap-1 text-sm text-text-muted">
			{#each items as crumb, i (i)}
				<li class="flex items-center gap-1">
					{#if i > 0}<span aria-hidden="true">/</span>{/if}
					{#if crumb.href && i < items.length - 1}
						<a class="link text-text-muted" href={crumb.href}>{crumb.label}</a>
					{:else}
						<span aria-current={i === items.length - 1 ? 'page' : undefined}>{crumb.label}</span>
					{/if}
				</li>
			{/each}
		</ol>
	</nav>
{/if}
