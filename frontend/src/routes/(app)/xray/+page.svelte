<script lang="ts">
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { m } from '#lib/paraglide/messages.js';
	import ErrorBanner from '#lib/components/ErrorBanner.svelte';
	import EmptyState from '#lib/components/EmptyState.svelte';
	import type { XRayCheck } from './+page.server';

	/** R2-7: each check lists what it found; every finding links to the object to fix. */
	let { data } = $props();
	const CHECK: Record<XRayCheck['key'], { title: () => string; body: () => string }> = {
		requirements_without_evidence: {
			title: () => m.xray_requirements_title(),
			body: () => m.xray_requirements_body()
		},
		controls_without_owner: { title: () => m.xray_owner_title(), body: () => m.xray_owner_body() },
		controls_without_eta: { title: () => m.xray_eta_title(), body: () => m.xray_eta_body() },
		scenarios_without_treatment: {
			title: () => m.xray_treatment_title(),
			body: () => m.xray_treatment_body()
		}
	};
	const total = $derived(data.checks.reduce((n, c) => n + c.count, 0));
</script>

<div class="flex flex-col gap-6">
	<p class="text-sm text-text-muted">{m.xray_hint()}</p>

	{#if data.loadError}
		<ErrorBanner messages={data.loadError} onretry={() => goto(page.url.href, { refreshAll: true })} />
	{:else if total === 0}
		<div class="card">
			<EmptyState title={m.xray_clean_title()} body={m.xray_clean_body()} />
		</div>
	{:else}
		<div class="grid grid-cols-1 gap-6 xl:grid-cols-2">
			{#each data.checks as check (check.key)}
				<section aria-labelledby="xray-{check.key}" class="card">
					<div class="border-b border-border px-4 py-3">
						<h2 id="xray-{check.key}" class="flex items-center gap-2 text-base font-semibold text-text">
							<span class="flex-1">{CHECK[check.key].title()}</span>
							<span class="text-text-muted">{check.count}</span>
						</h2>
						<p class="mt-1 text-sm text-text-muted">{CHECK[check.key].body()}</p>
					</div>
					{#if check.count === 0}
						<p class="px-4 py-3 text-sm text-text-muted">{m.xray_none()}</p>
					{:else}
						<ul class="divide-y divide-border">
							{#each check.items as item (item.id)}
								<li class="px-4 py-2 text-sm">
									<a class="link" href="/{item.model}/{item.id}">
										{#if item.ref_id}<span class="text-text-muted">{item.ref_id}</span>{/if}
										{item.name}
									</a>
									{#if item.context}<span class="block text-xs text-text-muted">{item.context}</span>{/if}
								</li>
							{/each}
						</ul>
						{#if check.count > check.items.length}
							<p class="border-t border-border px-4 py-3 text-sm text-text-muted">
								{m.xray_more({ shown: check.items.length, total: check.count })}
							</p>
						{/if}
					{/if}
				</section>
			{/each}
		</div>
	{/if}
</div>
