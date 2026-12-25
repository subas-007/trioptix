<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';

	let { data } = $props();
</script>

<svelte:head><title>{m.sso_title()} · {m.product_name()}</title></svelte:head>

<h2 class="mb-4 text-xl font-semibold text-text">{m.sso_title()}</h2>
<ErrorBanner messages={data.error} />
<a class="btn-primary mt-6 w-full" href="/login">{m.back_to_sign_in()}</a>
