<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';

	let { children } = $props();
</script>

<main id="content" class="flex min-h-screen flex-col items-center justify-center bg-page px-4 py-12">
	<h1 class="mb-8 flex">
		<span aria-hidden="true" class="brand-logo h-8"></span>
		<span class="sr-only">{m.product_name()}</span>
	</h1>
	<div class="card w-full max-w-md p-8">
		{@render children()}
	</div>
</main>
