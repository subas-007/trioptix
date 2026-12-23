<script lang="ts">
	import type { Snippet } from 'svelte';

	/** An empty list: what it is, why, and the next action where the user may take it (§11.4). */
	let { title, body, action }: { title: string; body: string; action?: Snippet } = $props();
</script>

<div class="flex flex-col items-center gap-2 px-6 py-12 text-center">
	<h2 class="text-base font-semibold text-text">{title}</h2>
	<p class="max-w-md text-sm text-text-muted">{body}</p>
	{#if action}
		<div class="mt-2">{@render action()}</div>
	{/if}
</div>
