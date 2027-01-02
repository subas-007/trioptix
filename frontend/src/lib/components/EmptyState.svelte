<script lang="ts">
	import type { Snippet } from 'svelte';

	/**
	 * An empty list: what it is, why, and the next action where the user may take it (§11.4). Its
	 * heading sits one level under the section it is in: 2 for a page, 3 inside a titled card.
	 */
	let {
		title,
		body,
		action,
		level = 2
	}: { title: string; body: string; action?: Snippet; level?: 2 | 3 } = $props();
</script>

<div class="flex flex-col items-center gap-2 px-6 py-12 text-center">
	<svelte:element this={`h${level}`} class="text-base font-semibold text-text">{title}</svelte:element>
	<p class="max-w-md text-sm text-text-muted">{body}</p>
	{#if action}
		<div class="mt-2">{@render action()}</div>
	{/if}
</div>
