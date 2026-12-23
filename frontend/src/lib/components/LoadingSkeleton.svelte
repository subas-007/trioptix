<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';

	let { rows = 5 }: { rows?: number } = $props();
</script>

<div aria-busy="true" class="flex flex-col gap-2 p-4">
	<span class="sr-only" role="status">{m.loading()}</span>
	{#each { length: rows }, i (i)}
		<div class="h-9 animate-pulse rounded-md bg-border motion-reduce:animate-none"></div>
	{/each}
</div>
