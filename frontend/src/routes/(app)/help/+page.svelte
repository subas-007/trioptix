<script lang="ts">
	import { m } from '#lib/paraglide/messages.js';

	let { data } = $props();
</script>

<section class="card max-w-2xl p-6">
	<h2 class="text-base font-semibold text-text">{m.help_api_title()}</h2>
	<p class="mt-1 text-sm text-text-muted">{m.help_api_body()}</p>
	<p class="mt-3 text-sm"><a class="link" href="/fe-api/schema/">{m.help_api_schema()}</a></p>
	{#if data.build}
		<dl class="mt-6 grid grid-cols-[10rem_1fr] gap-y-2 text-sm">
			<dt class="text-text-muted">{m.help_version()}</dt>
			<dd class="text-text">{data.build.version}</dd>
			<dt class="text-text-muted">{m.help_commit()}</dt>
			<dd class="font-mono text-text">{data.build.commit}</dd>
		</dl>
	{/if}
</section>
