<script lang="ts">
	import '../app.css';
	import { Toaster } from 'svelte-sonner';
	import { m } from '#lib/paraglide/messages.js';

	let { children } = $props();
</script>

<svelte:head>
	<title>{m.product_name()}</title>
</svelte:head>

{@render children()}
<Toaster position="bottom-right" richColors closeButton />
