<script lang="ts">
	import Compass from '@lucide/svelte/icons/compass';
	import Download from '@lucide/svelte/icons/download';
	import { page } from '$app/state';
	import { m } from '#lib/paraglide/messages.js';
	import type { CurrentUser } from '#lib/types.ts';
	import { startTour } from '#lib/utils/tour.ts';

	let { data } = $props();
	const user = $derived(page.data.user as CurrentUser);
</script>

<div class="flex max-w-2xl flex-col gap-4">
	<section class="card p-6" aria-labelledby="help-tour-heading">
		<h2 id="help-tour-heading" class="text-base font-semibold text-text">{m.tour_help_title()}</h2>
		<p class="mt-1 text-sm text-text-muted">{m.tour_help_body()}</p>
		<button type="button" class="btn-secondary mt-4" onclick={() => void startTour(user)}>
			<Compass aria-hidden="true" class="size-4" />
			{m.tour_restart()}
		</button>
	</section>

	<section class="card p-6" aria-labelledby="help-guide-heading">
		<h2 id="help-guide-heading" class="text-base font-semibold text-text">{m.help_guide_title()}</h2>
		<p class="mt-1 text-sm text-text-muted">{m.help_guide_body()}</p>
		<a class="btn-secondary mt-4" href="/docs/trioptix-user-guide.pdf" download>
			<Download aria-hidden="true" class="size-4" />
			{m.help_guide_download()}
		</a>
	</section>

	<section class="card p-6">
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
</div>
